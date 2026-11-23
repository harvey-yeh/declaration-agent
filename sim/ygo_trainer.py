"""ygo-agent style training for 宣戰 (user decision 2026-11-06). Started through train_ygo.py, which stays light
because spawned old-Hell workers re-import the main script.

* Self-play and past-self ("versus") games run in the C++ engine (xz_engine.Runner): hundreds of games at once,
  one GPU forward per batch of pending decisions. Rows match rl_duel.rollout.episode (tests/diff_runner.py).
* Asynchronous collection (P2, 2026-11-07, default; --sync restores the old loop): a background thread keeps playing
  C++ games with a copy of the learner refreshed after every update while the learner trains on finished games.
  Games are never cut at an update. Each row keeps the log-probability it was sampled with, so PPO's ratio covers
  the policy lag of about one update (the old-Hell games always had a lag of one or two).
* Games against the frozen old Hell AI keep running in background worker processes (Python engine,
  rl_duel.rollout.episode, cheap 0.5 s training budget); each update takes whatever finished. --baseline-workers-day
  adds workers while the CPU budget is full (cpu.share() == 1, i.e. outside weekday evenings).
  --hell-share gives the old-Hell rows that share of the policy-gradient weight (P1, capped by --hell-weight-cap).
* Reward: win/loss plus the 0.05 potential shaping; no player-tip shaping. Player tips (2026-11-08, optional):
  --guided-tries sometimes makes the learner carry out a play the tips recommend and lets the result judge it,
  --advice-weight adds a fading loss against options the tips rule out; --entropy-floor raises the entropy bonus.
* Formal validation is unchanged: 96 games vs the old Hell at 4 s, deterministic, standard openings;
  an HP level needs target.json curriculum_consecutive_passes formal passes in a row (80 %, no errors).
  The fixed ruler (48 seeds x 2 seats, 10 v 10 HP, 4 s) tracks long-term progress. Evaluation workers run above
  normal priority so the 4-second search is never starved by training threads.
Run with <repo>\\prototype\\.rl-cuda-venv. Stop with a stop.request file in the run folder."""
import argparse
import collections
from concurrent.futures import ProcessPoolExecutor,ThreadPoolExecutor
import contextlib
import copy
import json
import math
import multiprocessing
import os
from pathlib import Path
import random
import re
import sys
import threading
import time
import traceback

SIM=Path(__file__).resolve().parent;PROTO=SIM.parent/'prototype'
# XZ_ENGINE_BUILD: another build folder of the C++ extension (tests of a staged build); default sim/build.
sys.path.insert(0,str(PROTO));sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(SIM/'build'))
os.environ['PYTHONPATH']=str(PROTO)+os.pathsep+os.environ.get('PYTHONPATH','')  # spawned workers import rl_duel

import numpy as np
import torch
from rl_duel.rules import snapshot as rules_snapshot,activate as activate_rules,file_hashes
from rl_duel.checkpoint import save,load,write_json,weight_hash,restore
from rl_duel.ppo import PPO,advantages,candidate_probabilities,agreement
from rl_duel.network import build
from rl_duel.protocol import discount_steps
from rl_duel.rollout import episode,BASELINE_ADAPTER_VERSION
from rl_duel.training import summarize,advance,reserve_holdout,passes
from rl_duel.tips import RECOMMEND_RULES,ENCOURAGE_ONLY
from rl_duel.hoarder import CODES as HOARD_CODES
from rl_duel import cpu
from rl_duel.locking import RunLock
import xz_engine
from full_critic import FullCritic,CriticStep,frozen_copy
from human_course import HumanCourse,PROTOCOL as HUMAN_PROTOCOL
from cpp_eval_client import CppEvaluationClient,PROTOCOL as CPP_EVAL_PROTOCOL,LEGACY_PROTOCOL

RUNS=SIM/'runs'
TRAIN_SEED=6_000_000_000;VALIDATION_SEED=5_000_000_001;RULER_SEED=3_000_000_001;RULER_SEEDS=48
GAMMA=.999;LAMBDA=.99;CLOCK='decision'


def now():return time.strftime('%Y-%m-%d %H:%M:%S')


def parse_hours(text):
    """'19-2' -> (19, 2): train from 19:00 until 02:00 (wraps past midnight)."""
    start,end=(int(x) for x in text.split('-'));return start%24,end%24


def in_window(hours,t=None):
    if not hours:return True
    start,end=hours;h=time.localtime(t).tm_hour
    return start<=h<end if start<end else (h>=start or h<end)


def minutes_left(hours,t=None):
    """Minutes until the window closes (inf without a window)."""
    if not hours:return math.inf
    lt=time.localtime(t);start,end=hours;minutes=lt.tm_hour*60+lt.tm_min
    return (end*60-minutes)%(24*60)


# ---------------------------------------------------------------- inference
@torch.no_grad()
def infer(net,states,actions,counts,deterministic=False,allowed=None,memory=None):
    """Sample one candidate per decision (Gumbel-max over each ragged group); returns choice, logp, value.
    allowed (bool per candidate, optional): a decision with any allowed candidate samples among those only, by the
    policy's own probabilities restricted to them (guided tries); logp stays the unrestricted log-probability.
    memory (2026-11-13): a memory network's (h, c) per decision; the new memories are then returned as a 4th value."""
    device=next(net.parameters()).device
    counts_t=torch.as_tensor(counts,dtype=torch.long,device=device);b=len(counts)
    owners=torch.repeat_interleave(torch.arange(b,device=device),counts_t)
    out=net(torch.as_tensor(states,device=device),torch.as_tensor(actions,device=device),owners,counts=np.asarray(counts),memory=memory)
    logits,values=out[:2];new_memory=out[2] if len(out)>2 else None
    maxima=torch.full((b,),-torch.inf,device=device).scatter_reduce(0,owners,logits,'amax',include_self=True)
    shifted=logits-maxima[owners]
    norm=torch.zeros(b,device=device).scatter_add(0,owners,shifted.exp())
    logprobs=shifted-norm.log()[owners]
    score=logprobs if deterministic else logprobs-torch.log(-torch.log(torch.rand_like(logprobs).clamp_min(1e-20)))
    if allowed is not None:
        allowed_t=torch.as_tensor(np.asarray(allowed,dtype=bool),device=device)
        restricted=torch.zeros(b,device=device).scatter_reduce(0,owners,allowed_t.float(),'amax',include_self=True)>0
        score=score.masked_fill(restricted[owners]&~allowed_t,-torch.inf)
    best=torch.full((b,),-torch.inf,device=device).scatter_reduce(0,owners,score,'amax',include_self=True)
    m=len(score);positions=torch.arange(m,device=device)
    first=torch.full((b,),m,device=device,dtype=torch.long).scatter_reduce(0,owners,torch.where(score==best[owners],positions,m),'amin',include_self=True)
    offsets=torch.cumsum(counts_t,0)-counts_t
    result=(first-offsets).cpu().numpy(),logprobs[first].float().cpu().numpy(),values.float().cpu().numpy()
    return result+(new_memory,) if new_memory is not None else result


class MemoryBank:
    """The memories of memory networks across a runner's games (2026-11-13). Keyed by (network index, game seed,
    actor): batch()['seeds'] names the game (slot ids change when collect() drops finished games). infer_batch()
    fetches each pending decision's memory, infers with it and stores the new one; the learner's (network 0) memories
    are also recorded in decision order, so finish() can hand each finished game's learning seats their rows'
    memories (seat['memories'], the (h, c) before each decision, as game_trajectories expects). A stateless network
    in `nets` gets no entries. One bank per runner; its games' seeds must be unique."""
    def __init__(self,nets,previous=None,record=True):
        """previous: the bank of the same runner with other networks (a new past-self opponent): the learner's live
        memories and recordings carry over, the old opponent's are dropped. record=False (evaluations): memories are
        carried but not recorded for rows."""
        self.sizes=[getattr(net,'memory',0) or 0 for net in nets];self.ids=[id(net) for net in nets];self.state={};self.recorded={}
        self.active=any(self.sizes);self.record=record
        if previous is not None:
            self.state={key:value for key,value in previous.state.items() if key[0]==0};self.recorded=previous.recorded
    def serves(self,nets):return self.ids==[id(net) for net in nets]
    def fetch(self,network,seeds,actors,device):
        size=self.sizes[network];h=torch.zeros(len(seeds),size,device=device);c=torch.zeros(len(seeds),size,device=device)
        for n,(seed,actor) in enumerate(zip(seeds,actors)):
            saved=self.state.get((network,int(seed),int(actor)))
            if saved is not None:h[n]=saved[0];c[n]=saved[1]
        return h,c
    def finish(self,games):
        """Attach the recorded memories to finished games' learning seats and forget those games."""
        if not self.active:return games
        for game in games:
            seed=int(game['result']['seed'])
            for actor,seat in (game['seats'].items() if self.record else ()):
                rows=self.recorded.pop((seed,int(actor)),[])
                n=len(seat['counts'])
                if len(rows)!=n:raise RuntimeError(f'Memory bank recorded {len(rows)} decisions for seat {actor} of game {seed} with {n} rows')
                if n:seat['memories']=np.stack(rows)
            for network in range(len(self.sizes)):
                for actor in (0,1):self.state.pop((network,seed,actor),None)
        return games


def run_batch(runner,nets,bank=None):
    runner.act(*infer_batch(runner.batch(),nets,bank=bank))


def infer_batch(batch,nets,rng=None,try_rate=0.,rule_rates=None,bank=None):
    """One forward per network over a runner's pending decisions; returns lists for Runner.act: choices, logps,
    values and forced. Guided tries (Runner.advice, 2026-11-08): a learner decision (network 0) that is offered
    recommended plays (the first chance of each rule in a game, or in a turn for Runner.per_turn_rules) is made to
    choose among them with probability try_rate - or rule_rates[rule id] (the largest among the offered rules) - and
    always when it continues a forced try (follow); infer() keeps its logp the unrestricted one.
    bank (MemoryBank): required when any net is a memory network; it supplies and keeps the decisions' memories."""
    counts=batch['counts'];n=len(counts)
    if bank is None and any(getattr(net,'memory',0) for net in nets):raise ValueError('A memory network needs a MemoryBank')
    choices=np.zeros(n,dtype=np.int64);logps=np.zeros(n,dtype=np.float32);values=np.zeros(n,dtype=np.float32)
    forced=np.zeros(n,dtype=np.int64);starts=np.concatenate(([0],np.cumsum(counts)));allowed_all=None
    if rng is not None and (try_rate>0 or rule_rates) and 'recommend_counts' in batch:
        offer_counts=batch['recommend_counts'];offer_at=np.concatenate(([0],np.cumsum(offer_counts)))
        for k in np.flatnonzero(offer_counts):
            if batch['networks'][k]!=0:continue
            rate=max(rule_rates[r] for r in batch['recommend_rule'][offer_at[k]:offer_at[k+1]]) if rule_rates else try_rate
            if batch['follow'][k] or rng.random()<rate:forced[k]=1
        if forced.any():
            allowed_all=np.zeros(int(starts[-1]),dtype=bool)
            for k in np.flatnonzero(forced):allowed_all[starts[k]+batch['recommend_index'][offer_at[k]:offer_at[k+1]]]=True
    restricted=forced.astype(bool)
    # A hoarding opponent (GameSpec.hoard, 2026-11-17): its network chooses among the options its habit leaves open.
    # Never a learner decision (network 0): the runner only reports blocked options for the other seat of versus games.
    blocked_counts=batch.get('blocked_counts')
    if blocked_counts is not None and blocked_counts.any():
        blocked_at=np.concatenate(([0],np.cumsum(blocked_counts)))
        if allowed_all is None:allowed_all=np.zeros(int(starts[-1]),dtype=bool)
        for k in np.flatnonzero(blocked_counts):
            if batch['networks'][k]==0:raise RuntimeError('The hoarding habit reported blocked options for a learner decision')
            allowed_all[starts[k]:starts[k+1]]=True
            allowed_all[starts[k]+batch['blocked_index'][blocked_at[k]:blocked_at[k+1]]]=False
            restricted[k]=True
    for network,net in enumerate(nets):
        idx=np.flatnonzero(batch['networks']==network)
        if not len(idx):continue
        whole=len(idx)==n
        acts=batch['actions'] if whole else np.concatenate([batch['actions'][starts[k]:starts[k+1]] for k in idx])
        allowed=None
        if allowed_all is not None and restricted[idx].any():
            allowed=allowed_all if whole else np.concatenate([allowed_all[starts[k]:starts[k+1]] for k in idx])
        if bank is not None and bank.sizes[network]:
            seeds=batch['seeds'][idx];actors=batch['actors'][idx];device=next(net.parameters()).device
            memory=bank.fetch(network,seeds,actors,device)
            # The rows record the memory BEFORE the decision (what the trainer feeds the sequence); store() keeps the
            # memory after it for the seat's next decision.
            c,l,v,new_memory=infer(net,batch['states'][idx],acts,counts[idx],allowed=allowed,memory=memory)
            if network==0 and bank.record:
                record=torch.cat(memory,-1).half().cpu().numpy()
                for k,(seed,actor) in enumerate(zip(seeds,actors)):bank.recorded.setdefault((int(seed),int(actor)),[]).append(record[k])
            h,cc=new_memory[0].detach(),new_memory[1].detach()
            for k,(seed,actor) in enumerate(zip(seeds,actors)):bank.state[(network,int(seed),int(actor))]=(h[k],cc[k])
        else:c,l,v=infer(net,batch['states'][idx],acts,counts[idx],allowed=allowed)
        choices[idx]=c;logps[idx]=l;values[idx]=v
    return choices.tolist(),logps.tolist(),values.tolist(),forced.tolist()


# ---------------------------------------------------------------- rows
def with_memory(checkpoint,memory):
    """A stateless card network's checkpoint as a memory network (rl_duel.network.CardNet(memory=...)): the saved
    weights plus a fresh LSTM whose read-out is zero. Returns (model, payload); the payload's optimizer state is
    upgraded for the added parameters (registered last) by rl_duel.checkpoint.upgrade_optimizer when a trainer loads it."""
    from rl_duel.checkpoint import restore
    payload=torch.load(Path(checkpoint),map_location='cpu',weights_only=True)
    config=dict(payload['network']);old=config.pop('memory',0)
    if old and old!=memory:raise ValueError(f'The checkpoint already has a memory of {old}')
    model=build(payload['architecture'],dict(config,memory=memory));added=restore(model,payload['model'])
    if old==0 and not any(name.startswith('lstm.') for name in added):raise RuntimeError('The memory was not added')
    return model,payload


def game_rows(game,learner,shaping_used=True):
    """rollout.episode's rows of one finished C++ game, rewards and advantages included."""
    return [row for traj,_ in game_trajectories(game,learner) for row in traj]


def game_trajectories(game,learner):
    """rollout.episode's reward and advantage pass over one finished C++ game: [(one learning seat's rows,
    bootstrap)]. Rows carry 'opp_state' (the other player's own view; training-only critic input) when the runner
    recorded opponent states."""
    out=[];winner=game['result']['winner']
    for actor,seat in sorted(game['seats'].items()):
        n=len(seat['choices']);traj=[];offset=0;opponent=seat.get('opp_states');memories=seat.get('memories')  # MemoryBank.finish
        # Player tips (Runner.advice): avoided options (PPO's advice loss), forced tries and the rule of a recommended play.
        advice=seat.get('avoid_counts');avoid_at=np.concatenate(([0],np.cumsum(advice))) if advice is not None else None
        rec_at=np.concatenate(([0],np.cumsum(seat['recommend_counts']))) if advice is not None and 'recommend_counts' in seat else None
        for j in range(n):
            k=int(seat['counts'][j])
            traj.append(dict(state=seat['states'][j],actions=seat['actions'][offset:offset+k],choice=int(seat['choices'][j]),logp=float(seat['logps'][j]),
                             value=float(seat['values'][j]),potential=float(seat['potentials'][j]),version=int(seat['versions'][j]),
                             decision_steps=int(seat['decision_steps'][j]),reward=0.,terminal=False,elapsed=0))
            if opponent is not None:traj[-1]['opp_state']=opponent[j]
            if memories is not None:traj[-1]['memory']=memories[j]
            if j==0:traj[-1]['first']=True  # a trajectory's first decision (PackedRows cuts memory segments here)
            if advice is not None:
                if avoid_at[j+1]>avoid_at[j]:traj[-1]['advice']=[int(x) for x in seat['avoid'][avoid_at[j]:avoid_at[j+1]]]
                if seat['forced'][j]:traj[-1]['forced']=1
                if seat['rules'][j]:traj[-1]['rule']=int(seat['rules'][j])
                # Every recommended option here with its rule id (the encouragement loss picks its rules from these).
                if rec_at is not None and rec_at[j+1]>rec_at[j]:
                    traj[-1]['recommend']=[(int(i),int(r)) for i,r in zip(seat['recommend_index'][rec_at[j]:rec_at[j+1]],seat['recommend_rule'][rec_at[j]:rec_at[j+1]])]
            offset+=k
        if not traj:continue
        bootstrap=0.
        if winner is None:
            with torch.no_grad():bootstrap=float(learner.value(seat['end_state']))
        for idx,row in enumerate(traj):
            last=idx==n-1;following=traj[idx+1] if not last else None
            version=following['version'] if following else game['final_version']
            row['elapsed']=max(0,version-row['version']);row['terminal']=last and winner is not None
            next_potential=following['potential'] if following else 0. if winner is not None else float(seat['end_potential'])
            discount=0. if row['terminal'] else GAMMA**discount_steps(row,CLOCK)
            row['reward']=discount*next_potential-row['potential']
            if row['terminal']:row['reward']+=1. if winner==actor else 0. if winner=='draw' else -1.
        advantages(traj,bootstrap,GAMMA,LAMBDA,CLOCK,upgo=True)
        out.append((traj,bootstrap))
    return out


def recipe_changes(entry):
    """What one recipe_history entry changed, {key: [before, after]}: the report's version list (status.json)."""
    old=entry.get('previous') or {};new=entry.get('recipe') or {}
    return {k:[old.get(k),new.get(k)] for k in sorted(set(old)|set(new)) if old.get(k)!=new.get(k)} if old else {}


def value_fit(rows):
    """How well the sampling-time value predicted the returns of rows it has not been trained on: explained
    variance 1 - Var(return - value) / Var(return), and the mean squared error (comparable to PPO's value_loss)."""
    if len(rows)<2:return None
    value=np.fromiter((r['value'] for r in rows),dtype=np.float64,count=len(rows))
    target=np.fromiter((r['return'] for r in rows),dtype=np.float64,count=len(rows))
    spread=target.var();error=target-value
    return dict(explained_variance=round(float(1-error.var()/spread),4) if spread>0 else None,mse=round(float((error**2).mean()),4),rows=len(rows))


# ---------------------------------------------------------------- background Python games (old Hell)
class Workers:
    """Old-Hell games in spawned processes. Training games run on their own pool, plus an extra pool used only while
    the CPU budget is full (daytime); formal evaluations (validation, ruler, holdout at the 4-second budget) run on a
    separate pool at above-normal priority, so training games never stop while an evaluation runs and never slow its
    search. With eval_count 0 evaluations share the training pool (old behaviour). python: interpreter for the
    workers (the CPU-only venv needs about half the memory of the CUDA build)."""
    def __init__(self,count,eval_count=0,extra=0,python=None,eval_priority=True):
        context=multiprocessing.get_context('spawn')
        if python:
            python=Path(python)
            if (python.parent.parent/'pyvenv.cfg').exists():
                # A venv's Scripts\python.exe is a redirector that starts the base interpreter as a second process; the
                # pool's inherited pipe and semaphore handles are then invalid there (WinError 6). Start the base
                # interpreter directly and name the venv through __PYVENV_LAUNCHER__, as multiprocessing itself does
                # for the trainer's own venv (bpo-35797). train_ygo.py then puts that venv's site-packages first.
                context.set_executable(sys._base_executable);os.environ['__PYVENV_LAUNCHER__']=str(python)
            else:context.set_executable(str(python))
        self.count=count;self.extra=extra;self.eval_count=eval_count
        if count<=0 and eval_count<=0:raise ValueError('Workers needs training or evaluation processes')
        # count 0: no Python old-Hell training games (the C++ Hell plays them), only the evaluation pool.
        self.pool=ProcessPoolExecutor(max_workers=count,mp_context=context) if count>0 else None
        self.extra_pool=ProcessPoolExecutor(max_workers=extra,mp_context=context) if extra>0 and count>0 else None
        initializer=cpu.raise_priority if eval_priority else None
        self.eval_pool=ProcessPoolExecutor(max_workers=eval_count,mp_context=context,initializer=initializer) if eval_count>0 else self.pool
        self.training={};self.evaluations={}   # future -> (case, pool) / (label, case)
    def active(self,day):return max(0,self.count)+(self.extra if day and self.extra_pool else 0)
    def in_flight(self,pool=None):
        pool=pool or self.pool
        return sum(1 for _,owner in self.training.values() if owner is pool)+(len(self.evaluations) if self.eval_pool is pool else 0)
    def top_up(self,make_case,day):
        """Keep two cases per worker queued on the training pool, and on the extra pool during the day."""
        for pool,size in ((self.pool,self.count),(self.extra_pool,self.extra if day else 0)):
            if pool is None or size<=0:continue
            while self.in_flight(pool)<2*size:
                case=make_case();self.training[pool.submit(episode,case)]=(case,pool)
    def submit_evaluation(self,label,case):self.evaluations[self.eval_pool.submit(episode,case)]=(label,case)
    def harvest(self):
        done_training=[];done_eval=[]
        for future in [f for f in self.training if f.done()]:
            case,_=self.training.pop(future)
            try:done_training.append(future.result())
            except Exception as exc:
                # Counted as an errored game (summarize needs the result fields), and logged with its traceback.
                print(f'[{now()}] old-Hell training worker failed on seed {case["seed"]}:\n'+''.join(traceback.format_exception(exc))[-3000:],file=sys.stderr,flush=True)
                done_training.append(dict(result=dict(error='worker: '+repr(exc)[:300],mode='baseline',seed=case['seed'],learner_seat=case['seat'],
                                                      learner_win=False,winner=None,unfinished=True),rows=[]))
        for future in [f for f in self.evaluations if f.done()]:
            label,case=self.evaluations.pop(future)
            try:done_eval.append((label,future.result()['result']))
            except Exception as exc:done_eval.append((label,dict(error='worker: '+repr(exc)[:300],seed=case['seed'],learner_seat=case['seat'],learner_win=False,unfinished=True)))
        return done_training,done_eval
    def shutdown(self):
        for pool in {self.pool,self.extra_pool,self.eval_pool}-{None}:pool.shutdown(wait=False,cancel_futures=True)


# ---------------------------------------------------------------- C++ games in the background
class Collector:
    """C++ self-play and past-self games in a background thread (P2, 2026-11-07). The learner trains on finished games
    while new ones keep being played; games are never cut at an update, an unfinished game simply continues with the
    newest weights. Inference uses `actor`, a copy of the learner refreshed after every update; every row keeps the
    log-probability it was sampled with. When a full next batch of finished games is already waiting the collector
    pauses, so no game waits for more than about one update."""
    def __init__(self,trainer):
        self.trainer=trainer;self.args=trainer.args;self.device=trainer.device
        self.actor=copy.deepcopy(trainer.model).eval()
        for parameter in self.actor.parameters():parameter.requires_grad_(False)
        self.actor_state=self.actor.state_dict()
        self.opponent=None;self.version=trainer.progress['updates']
        self.lock=threading.Lock()            # held for inference and weight swaps
        self.ready=threading.Condition()      # finished games waiting for the learner
        self.finished=[];self.started={}      # seed -> weights version at the game's start
        self.human_starts={}
        self.stop_event=threading.Event();self.error=None
        self.rng=random.Random(trainer.rng.getrandbits(64))
        self.stream=torch.cuda.Stream(self.device) if self.device.type=='cuda' else None
        self.thread=threading.Thread(target=self.run,name='ygo-collector',daemon=True)
        self.paused_seconds=0.
        # Games against the C++ old Hell (2026-11-07): a second thread with its own runner; the learner takes whatever
        # finished at each update (take_hell), as it does with the Python old-Hell workers.
        self.finished_hell=[];self.hell_error=None;self.hell_paused_seconds=0.
        self.hell_rng=random.Random(trainer.rng.getrandbits(64))
        self.hell_thread=threading.Thread(target=self.run_hell,name='ygo-hell',daemon=True) if self.args.cpp_hell_threads>0 else None
        self.hell_stream=torch.cuda.Stream(self.device) if self.hell_thread and self.device.type=='cuda' else None
    def start(self):
        self.thread.start()
        if self.hell_thread:self.hell_thread.start()
        return self
    def publish(self,model,version):
        """The learner's new weights, copied between two inference calls."""
        with self.lock,torch.no_grad():
            for name,tensor in model.state_dict().items():self.actor_state[name].copy_(tensor)
            if self.device.type=='cuda':torch.cuda.synchronize(self.device)
            self.version=version
    def set_opponent(self,net):
        with self.lock:
            # The learner copied the net to the GPU on its own stream: finish that copy before this thread reads it.
            if self.device.type=='cuda':torch.cuda.synchronize(self.device)
            self.opponent=net
    def take(self,count):
        """The oldest `count` finished games (blocks until they exist)."""
        with self.ready:
            while len(self.finished)<count:
                if self.error is not None:raise RuntimeError('C++ collector failed: '+repr(self.error)[:300]) from self.error
                if not self.thread.is_alive():raise RuntimeError('C++ collector stopped')
                self.ready.wait(1.)
            games=self.finished[:count];del self.finished[:count];self.ready.notify_all();return games
    def take_hell(self,limit):
        """Finished games against the C++ Hell (does not wait)."""
        with self.ready:
            if self.hell_error is not None:raise RuntimeError('C++ Hell collector failed: '+repr(self.hell_error)[:300]) from self.hell_error
            if self.hell_thread is not None and not self.hell_thread.is_alive() and not self.stop_event.is_set():raise RuntimeError('C++ Hell collector stopped')
            games=self.finished_hell[:limit];del self.finished_hell[:limit];self.ready.notify_all();return games
    def stop(self):
        self.stop_event.set()
        with self.ready:self.ready.notify_all()
        self.thread.join(timeout=900)
        if self.hell_thread:self.hell_thread.join(timeout=900)
    def run_hell(self):
        try:
            with torch.cuda.stream(self.hell_stream) if self.hell_stream is not None else contextlib.nullcontext():self.hell_loop()
        except BaseException as exc:  # handed to the learner by take_hell()
            self.hell_error=exc
            with self.ready:self.ready.notify_all()
    def hell_loop(self):
        """One runner of learner-vs-C++-Hell games: the Hell's searches run inside Runner.act on the Hell threads."""
        a=self.args;t=self.trainer
        knowledge=json.loads((PROTO/'baselines'/'hell_v1_9_1'/'knowledge.json').read_text(encoding='utf-8'))
        runner=xz_engine.Runner(t.hell_threads());runner.set_hell(knowledge,a.cpp_hell_budget,a.cpp_hell_step)
        runner.opponent_states=a.critic=='full';runner.advice=t.advice_on;runner.offer_rules=t.offer_rules;runner.per_turn_rules=t.per_turn_rules
        held=t.hold_bases   # the hold table this runner uses (set between act() calls only)
        if held:runner.hold_bases=list(held)
        bank=MemoryBank([self.actor,self.actor])
        def launch(count):
            if count<=0:return
            seeds=[t.allocate_seed() for _ in range(count)];seats=[self.hell_rng.randrange(2) for _ in seeds]
            runner.start(seeds,[t.progress['current_hp']]*count,seats,[False]*count,a.shaping,4000,[True]*count,t.opponent_hps(count,self.hell_rng))
            for seed in seeds:self.started[seed]=self.version
        launch(a.cpp_hell_concurrent)
        while not self.stop_event.is_set():
            with self.ready:
                if len(self.finished_hell)>=a.cpp_hell_backlog:  # the learner is behind: wait
                    started=time.time();self.ready.wait(1.);self.hell_paused_seconds+=time.time()-started;continue
            done=bank.finish(runner.collect())
            if done:self.deliver(done,hell=True);launch(len(done))
            runner.threads=t.hell_threads()
            if t.hold_bases!=held:held=t.hold_bases;runner.hold_bases=list(held)
            if not runner.active():launch(a.cpp_hell_concurrent);continue
            with self.lock:choices,logps,values,forced=infer_batch(runner.batch(),[self.actor,self.actor],self.hell_rng,a.guided_tries,t.rule_rates,bank=bank)
            runner.act(choices,logps,values,forced)  # releases the GIL while the Hell thinks
    def run(self):
        try:
            with torch.cuda.stream(self.stream) if self.stream is not None else contextlib.nullcontext():self.loop()
        except BaseException as exc:  # handed to the learner by take()
            self.error=exc
            with self.ready:self.ready.notify_all()
    def loop(self):
        a=self.args;t=self.trainer;half=max(1,a.concurrent//2)
        runners=[xz_engine.Runner(t.threads()) for _ in range(2)];acting=[None,None];banks=[None,None]
        held=[t.hold_bases,t.hold_bases]   # the hold table each runner uses (set between act() calls only)
        for runner in runners:
            runner.opponent_states=a.critic=='full';runner.advice=t.advice_on;runner.offer_rules=t.offer_rules;runner.per_turn_rules=t.per_turn_rules
            if t.hold_bases:runner.hold_bases=list(t.hold_bases)
            if t.human_course:
                runner.record_trace=True
                runner.set_hell(json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8')),a.cpp_hell_budget,a.cpp_hell_step)
        stepper=ThreadPoolExecutor(max_workers=2,thread_name_prefix='ygo-act')  # Runner.act releases the GIL
        def launch(runner,count):
            if count<=0:return
            seeds=[t.allocate_seed() for _ in range(count)]
            seats=[self.rng.randrange(2) for _ in seeds];versus=[self.rng.random()<a.versus_share for _ in seeds]
            enemy_hps=t.opponent_hps(count,self.rng)
            # --hoard-share (2026-11-17): that share of the versus games gives the opponent network the hoarding habit
            # (rl_duel/hoarder.py), with random thresholds. Without it no random number is drawn and start() is unchanged.
            hoard=[self.rng.choice(HOARD_CODES) if versus[n] and self.rng.random()<a.hoard_share else 0 for n in range(count)] if a.hoard_share>0 else None
            positions={n:p for n,seed in enumerate(seeds) if t.human_course and (p:=t.human_course.choose(seed)) is not None}
            normal=[n for n in range(count) if n not in positions]
            if normal:runner.start([seeds[n] for n in normal],[t.progress['current_hp']]*len(normal),[seats[n] for n in normal],
                [versus[n] for n in normal],a.shaping,4000,[],[enemy_hps[n] for n in normal] if enemy_hps else [],  # [] without --enemy-hp-share
                **(dict(hoard=[hoard[n] for n in normal]) if hoard else {}))
            for n,position in positions.items():
                self.human_starts[seeds[n]]=position
                # --human-opponent (2026-11-16): 'hell' the frozen C++ old Hell (original course), 'self' the learner on
                # both seats (both seats' rows train), 'versus' the past-self / fixed opponent network on the other seat.
                runner.start_positions([position],[seeds[n]],[position['actor']],hell=a.human_opponent=='hell',versus=a.human_opponent!='self',
                                       shaping=a.shaping,max_decisions=4000)
            for seed in seeds:self.started[seed]=self.version
        try:
            for runner in runners:launch(runner,half)
            while not self.stop_event.is_set():
                with self.ready:
                    if len(self.finished)>=a.games_per_update:  # a whole next batch is waiting: let the learner catch up
                        started=time.time();self.ready.wait(1.);self.paused_seconds+=time.time()-started;continue
                threads=t.threads()
                for k,runner in enumerate(runners):
                    if acting[k] is not None:acting[k].result();acting[k]=None
                    done=runner.collect()  # only between act() and the next batch(): collect drops finished slots
                    if banks[k] is not None:banks[k].finish(done)
                    if done:self.deliver(done);launch(runner,len(done))
                    runner.threads=threads
                    if t.hold_bases!=held[k]:held[k]=t.hold_bases;runner.hold_bases=list(held[k])
                    if not runner.active():continue
                    with self.lock:
                        nets=[self.actor,self.opponent if self.opponent is not None else self.actor]
                        # One bank per runner, rebuilt when the past-self opponent changes (its memories, if any, are its own).
                        if banks[k] is None or not banks[k].serves(nets):banks[k]=MemoryBank(nets,banks[k])
                        choices,logps,values,forced=infer_batch(runner.batch(),nets,self.rng,a.guided_tries,t.rule_rates,bank=banks[k])
                    acting[k]=stepper.submit(runner.act,choices,logps,values,forced)
        finally:
            for future in acting:
                if future is not None:
                    with contextlib.suppress(Exception):future.result()
            stepper.shutdown(wait=True)
    def deliver(self,games,hell=False):
        items=[]
        for game in games:
            if game['failure'] or game['result'].get('error'):
                folder=self.trainer.out/'failures';folder.mkdir(exist_ok=True)
                path=folder/f'cpp-{game["result"]["seed"]}-{time.time_ns()}.json'
                evidence={k:game.get(k) for k in ('result','failure','trace','final_state','failure_observation','hell','hell_rejected')}
                evidence['human_start']=self.human_starts.get(game['result']['seed'])
                write_json(path,evidence)
                raise RuntimeError('C++ game failed; preserved private reproduction at '+str(path)+': '+str(game['failure'] or game['result'].get('error')))
            position=self.human_starts.pop(game['result']['seed'],None)
            if position is not None:game['human_course']=self.trainer.human_course.finish(game,position)
            for key in ('trace','final_state','decision_audit'):game.pop(key,None)
            start=self.started.pop(game['result']['seed'],self.version);trajs=[]
            if not game['failure']:
                with self.lock:trajs=game_trajectories(game,self.actor)
            items.append(dict(game=game,rows=[row for traj,_ in trajs for row in traj],trajs=trajs,lag=self.version-start))
        with self.ready:(self.finished_hell if hell else self.finished).extend(items);self.ready.notify_all()


# ---------------------------------------------------------------- trainer
class Trainer:
    def __init__(self,args):
        self.args=args;self.out=RUNS/args.name;self.out.mkdir(parents=True,exist_ok=True)
        (self.out/'checkpoints').mkdir(exist_ok=True);(self.out/'actor').mkdir(exist_ok=True);(self.out/'validations').mkdir(exist_ok=True)
        requested=getattr(args,'device','auto')
        self.device=torch.device(('cuda' if torch.cuda.is_available() and torch.cuda.device_count()>0 else 'cpu') if requested=='auto' else requested)
        if self.device.type=='cuda':torch.cuda.set_per_process_memory_fraction(args.gpu_memory_fraction)  # never spill into shared system memory
        self.target=json.loads((PROTO/'ai_lab/target.json').read_text(encoding='utf-8'))
        self.seed_lock=threading.Lock();self.async_mode=not args.sync;self.collector=None;self.last_update_end=None
        latest=self.out/'latest.pt'
        resume_torch_rng=resume_cuda_rng=None
        if latest.exists():
            payload=torch.load(latest,map_location='cpu',weights_only=True);self.rules=payload['progress']['rules']
        else:self.rules=rules_snapshot(self.out)
        ported=json.loads((SIM/'RULES.json').read_text(encoding='utf-8'))
        if getattr(xz_engine,'RULES_VERSION',None) is not None and (xz_engine.RULES_VERSION!=ported['version'] or xz_engine.RULES_HASHES!=ported['hashes']):
            raise RuntimeError('Loaded C++ engine does not match the declared rules; select the verified XZ_ENGINE_BUILD')
        if file_hashes(self.rules['directory'])!=ported['hashes']:
            raise SystemExit(f'Rules {self.rules["version"]} differ from the C++ port ({ported["version"]}): re-port and re-verify sim/src first')
        activate_rules(self.rules)
        self.human_course=None
        self.rng=random.Random(args.seed)
        fresh=not latest.exists()
        if latest.exists():
            self.model,payload=load(latest,strict_engine=False);self.model.to(self.device)
            resume_torch_rng=payload.get('torch_rng');resume_cuda_rng=payload.get('cuda_rng')
            self.ppo=self.make_ppo();load(latest,self.ppo,restore_rng=False,strict_engine=False)
            for group in self.ppo.optimizer.param_groups:group['lr']=args.learning_rate  # the saved Adam state carries the old rate
            self.progress=payload['progress']
            if payload.get('python_rng'):self.rng.setstate(tuple(tuple(x) if isinstance(x,list) else x for x in payload['python_rng']))
        else:
            distillation=None
            if args.width:
                # A wider/deeper card network: distilled from --init-from (any architecture), else random (benchmarks).
                self.model=build('card_attention',dict(width=args.width,layers=args.layers,heads=args.heads)).to(self.device)
                parent=None
                if args.init_from:
                    teacher,parent=load(args.init_from,strict_engine=False);teacher.to(self.device).eval()
                    self.progress=dict(next_seed=TRAIN_SEED,current_hp=self.target['curriculum_hp'][0])
                    distillation=self.distill(teacher);del teacher
                    if self.device.type=='cuda':torch.cuda.empty_cache()
            elif args.memory:
                # --memory (2026-11-13): the --init-from network plus an LSTM memory; the memory read-out starts at zero,
                # so this network plays exactly as its parent until trained (no distillation needed).
                self.model,parent=with_memory(args.init_from,args.memory);self.model.to(self.device)
            else:
                self.model,parent=load(args.init_from,strict_engine=False);self.model.to(self.device)
            self.ppo=self.make_ppo()
            config=self.model.config
            self.progress=dict(method='ygo_selfplay_ppo',name=args.name,started=time.time(),init_from=str(Path(args.init_from).resolve()) if args.init_from else None,
                               init_weight_hash=parent['weight_hash'] if parent else None,rules=self.rules,target=self.target,current_hp=self.target['curriculum_hp'][0],
                               completed_stage_hps=[],evaluation_games=2*args.eval_seeds,validations=[],updates=0,games=dict(selfplay=0,versus=0,baseline=0),
                               samples=0,next_seed=getattr(self,'progress',{}).get('next_seed',TRAIN_SEED),evaluation_count=0,ruler=[],certified=False,
                               network=dict(architecture=self.model.architecture,**config,parameters=sum(p.numel() for p in self.model.parameters())),
                               distillation=distillation)
            self.save_snapshot(policy=True)
        # Training-only full-information critic (2026-11-07, full_critic.py): advantages from both players' views;
        # the policy network and its inputs are unchanged.
        self.full_critic=None;self.critic_optimizer=None;self.hell_critic=None;self.hell_critic_optimizer=None
        self.critic_replay=collections.deque(maxlen=args.critic_replay);self.critic_encoder=None
        if args.critic=='full':
            saved=self.out/'critic.pt'
            payload=torch.load(saved,map_location=self.device,weights_only=True) if saved.exists() else None
            if payload is not None and 'encoder' not in payload:
                print(f'[{now()}] {saved.name} predates the frozen feature network: the full critic starts over',flush=True);payload=None
            # The critic's feature network: a frozen copy of the policy network, kept with the critic (critic.pt).
            self.critic_encoder=frozen_copy(self.model)
            # restore, not load_state_dict: a memory network's encoder copy has LSTM parameters the saved (stateless)
            # encoder lacks; only features() is used, which never touches them.
            if payload is not None:restore(self.critic_encoder,payload['encoder'])
            self.full_critic=FullCritic.fresh(self.critic_encoder) if args.critic_init=='fresh' else FullCritic.from_policy(self.critic_encoder)
            self.critic_optimizer=torch.optim.AdamW(self.full_critic.parameters(),lr=args.critic_lr,weight_decay=args.critic_weight_decay)
            if payload is not None:
                self.full_critic.load_state_dict(payload['model']);self.critic_optimizer.load_state_dict(payload['optimizer'])
                for group in self.critic_optimizer.param_groups:group['lr']=args.critic_lr;group['weight_decay']=args.critic_weight_decay
            self.full_critic.eval()
            # --critic-hell separate (2026-11-12, isolated pilots only until verified): old-Hell rows get their own critic,
            # a copy of the shared one at first (full_critic.CriticStep explains why).
            self.hell_critic=None;self.hell_critic_optimizer=None
            if getattr(args,'critic_hell','shared')=='separate':
                self.hell_critic=copy.deepcopy(self.full_critic)
                self.hell_critic_optimizer=torch.optim.AdamW(self.hell_critic.parameters(),lr=args.critic_lr,weight_decay=args.critic_weight_decay)
                if payload is not None and payload.get('hell_model') is not None:
                    self.hell_critic.load_state_dict(payload['hell_model']);self.hell_critic_optimizer.load_state_dict(payload['hell_optimizer'])
                    for group in self.hell_critic_optimizer.param_groups:group['lr']=args.critic_lr;group['weight_decay']=args.critic_weight_decay
                self.hell_critic.eval()
        # Exponential moving average of the weights (2026-11-07, user-approved item 1): what formal evaluations judge
        # (and what would be deployed); training, the past-self pool and the actor keep the raw weights.
        self.ema=None
        if args.ema>0:
            self.ema=copy.deepcopy(self.model).eval()
            for parameter in self.ema.parameters():parameter.requires_grad_(False)
            start=self.out/'ema.pt' if (self.out/'ema.pt').exists() else args.ema_init
            if start:
                net,_=load(start,strict_engine=False);self.ema.load_state_dict(net.state_dict());del net
                print(f'[{now()}] moving average starts from {start}',flush=True)
        # Player tips (2026-11-08): guided tries of the recommended plays and the fading advice loss need the C++ tips
        # (Runner.advice); the entropy floor keeps its current bonus in progress['entropy_coef'] across restarts.
        self.hold_bases=();self.hold_bases=self.read_hold_table()
        if self.hold_bases and not hasattr(xz_engine.Runner,'hold_bases'):raise RuntimeError('--hold-table needs an engine build with Runner.hold_bases')
        self.advice_on=args.guided_tries>0 or args.advice_weight>0 or args.encourage_weight>0
        self.encourage_ids={RECOMMEND_RULES.index(name)+1 for name in args.encourage_rules}  # rule ids (tips.RECOMMEND_RULES, from 1)
        self.offer_rules=sum(1<<(RECOMMEND_RULES.index(name)+1) for name in args.guided_rules)  # Runner.offer_rules (bit = rule id)
        self.per_turn_rules=sum(1<<(RECOMMEND_RULES.index(name)+1) for name in args.per_turn_rules)
        # Forcing probability by rule id (index 0 unused); None: every rule uses --guided-tries.
        self.rule_rates=[args.rule_rates.get(name,args.guided_tries) for name in ('',)+RECOMMEND_RULES] if args.rule_rates else None
        self.ppo.entropy=self.progress.get('entropy_coef',args.entropy) if args.entropy_floor>0 else args.entropy
        recipe=self.recipe();history=self.progress.setdefault('recipe_history',[])
        if self.progress.get('recipe')!=recipe:
            history.append(dict(update=self.progress['updates'],at=now(),recipe=recipe,previous=self.progress.get('recipe')))
        self.progress['recipe']=recipe
        if args.human_share>0:
            self.human_course=HumanCourse(args.human_pool,args.human_share,args.human_stage,self.out/'human-learning',cap=1. if args.versus_fixed else .2)
            if fresh and not self.progress.get('human_learning'):
                # A new side run (an exploiter, a pilot) opens its own course record; a continuing run needs the audited migration.
                self.progress['human_learning']=dict(protocol=HUMAN_PROTOCOL,scope='side-run',pool=str(self.human_course.path),
                    pool_sha256=self.human_course.sha256,share=args.human_share,stage=args.human_stage,opponent_mode=args.human_opponent,
                    start_update=0,forced_human_actions=0,imitation_weight=0.,hidden_sampling=self.human_course.pool.manifest['sampling_protocol'])
            configured=self.progress.get('human_learning') or {}
            if (configured.get('protocol')!=HUMAN_PROTOCOL or configured.get('pool_sha256')!=self.human_course.sha256 or
                configured.get('share')!=args.human_share or configured.get('stage')!=args.human_stage or
                configured.get('opponent_mode','hell')!=args.human_opponent):
                raise RuntimeError('Human curriculum requires an audited training migration')
        self.workers=None;self.cpp_evaluator=None
        cpp_evaluation=args.eval_backend=='cpp-cuda' and args.eval_workers>0
        if cpp_evaluation:
            if not torch.cuda.is_available():raise RuntimeError('C++/GPU evaluation requires CUDA')
            self.cpp_evaluator=CppEvaluationClient(self.out,args.eval_workers,args.eval_concurrent,args.eval_gpu_memory_fraction)
        if args.baseline_workers>0 or args.eval_workers>0 and not cpp_evaluation:
            # Spawned workers commit about cpu.WORKER_GB each (less with the CPU-only interpreter); the extra daytime
            # workers are only started if the machine's commit headroom covers every worker (2026-11-05 exhaustion).
            extra=max(0,args.baseline_workers_day-args.baseline_workers)
            room=cpu.affordable_workers()-args.baseline_workers-args.eval_workers
            if extra>max(0,room):
                print(f'[{now()}] memory commit leaves room for {max(0,room)} extra old-Hell workers, not {extra}',flush=True);extra=max(0,room)
            self.workers=Workers(args.baseline_workers,0 if cpp_evaluation else args.eval_workers,extra,args.worker_python,not args.no_eval_priority)
        self.stepper=ThreadPoolExecutor(max_workers=2)  # C++ Runner.act in the background (double buffering, --sync)
        self.pending_eval=None;self.baseline_buffer=[];self.history_net=None
        self.metrics_path=self.out/'metrics.jsonl'
        self.hours=parse_hours(args.active_hours) if args.active_hours else None
        if latest.exists():
            if resume_torch_rng is not None:torch.set_rng_state(resume_torch_rng)
            if resume_cuda_rng is not None and self.device.type=='cuda':torch.cuda.set_rng_state_all(resume_cuda_rng)

    def recipe(self):
        a=self.args
        return dict(learning_rate=a.learning_rate,entropy=a.entropy,epochs=a.epochs,minibatch=a.minibatch,clip=a.clip,dual_clip=a.dual_clip,
                    max_grad_norm=a.max_grad_norm,value_weight=a.value_weight,value_epochs=a.value_epochs,gamma=GAMMA,gae_lambda=LAMBDA,upgo=True,
                    shaping=a.shaping,games_per_update=a.games_per_update,concurrent=a.concurrent,versus_share=a.versus_share,
                    baseline_workers=a.baseline_workers,baseline_workers_day=max(a.baseline_workers,a.baseline_workers_day),eval_workers=a.eval_workers,
                    baseline_budget=a.baseline_budget,eval_every=a.eval_every,ruler_every=a.ruler_every,eval_seeds=a.eval_seeds,tips=0,advice=a.advice_weight,
                    advice_fade=a.advice_fade if a.advice_weight>0 else None,
                    encourage=a.encourage_weight or None,encourage_rules=','.join(a.encourage_rules) if a.encourage_weight>0 else None,
                    encourage_fade=a.encourage_fade if a.encourage_weight>0 else None,guided_tries=a.guided_tries or None,
                    guided_rules=','.join(a.guided_rules) if a.guided_tries>0 else None,
                    per_turn_rules=','.join(a.per_turn_rules) or None,rule_rates=','.join(f'{k}={v}' for k,v in a.rule_rates.items()) or None,
                    entropy_floor=a.entropy_floor or None,entropy_max=a.entropy_max if a.entropy_floor>0 else None,
                    entropy_rate=a.entropy_rate if a.entropy_floor>0 else None,
                    collection='sync' if a.sync else 'async',amp=a.amp,hell_share=a.hell_share,hell_weight_cap=a.hell_weight_cap,
                    decoupled_ppo=not a.no_decoupled,cpp_hell_threads=a.cpp_hell_threads,cpp_hell_concurrent=a.cpp_hell_concurrent,
                    cpp_hell_budget=a.cpp_hell_budget,cpp_hell_step=a.cpp_hell_step,
                    history_window=a.history_window,eval_priority=not a.no_eval_priority,eval_backend=a.eval_backend,
                    eval_concurrent=a.eval_concurrent if a.eval_backend=='cpp-cuda' else None,
                    eval_gpu_memory_fraction=a.eval_gpu_memory_fraction if a.eval_backend=='cpp-cuda' else None,
                    evaluation_protocol=CPP_EVAL_PROTOCOL if a.eval_backend=='cpp-cuda' else LEGACY_PROTOCOL,
                    critic=a.critic,ema=a.ema or None,enemy_hp_share=a.enemy_hp_share or None,enemy_hp_extra=(a.enemy_hp_extra or 'auto') if a.enemy_hp_share>0 else None,
                    **(dict(human_pool=str(a.human_pool.resolve()),human_share=a.human_share,human_stage=a.human_stage) if a.human_share>0 else {}),
                    # Recorded only when used (2026-11-16), so earlier recipes and their version history stay unchanged.
                    **(dict(human_opponent=a.human_opponent) if a.human_share>0 and a.human_opponent!='hell' else {}),
                    **(dict(versus_fixed=str(Path(a.versus_fixed).resolve())) if a.versus_fixed else {}),
                    **(dict(league=str(Path(a.league).resolve()),league_share=a.league_share) if a.league and a.league_share>0 else {}),
                    # 2026-11-17: the hoarding opponent and the measured hold table (recorded only when used).
                    **(dict(hoard_share=a.hoard_share) if a.hoard_share>0 else {}),
                    **(dict(hold_bases=','.join(self.hold_bases)) if getattr(self,'hold_bases',None) else {}),
                    **(dict(critic_init=a.critic_init,critic_lr=a.critic_lr,critic_weight_decay=a.critic_weight_decay,critic_epochs=a.critic_epochs,
                            critic_minibatch=a.critic_minibatch,critic_replay=a.critic_replay) if a.critic=='full' else {}),
                    # Recorded only when used, so a run without it keeps its recipe (and its version history) unchanged.
                    **(dict(critic_hell='separate',critic_hell_minibatch=a.critic_hell_minibatch) if a.critic=='full' and a.critic_hell=='separate' else {}),
                    **(dict(memory=self.model.memory,memory_segment=a.memory_segment) if getattr(self.model,'memory',0) else {}))

    def read_hold_table(self):
        """--hold-table: the cards the hold_wait encouragement keeps until the opponent acts, as sorted base codes.
        A missing file is an empty table; an unreadable or invalid one keeps the table in use (and says so)."""
        path=self.args.hold_table
        if not path or not Path(path).exists():return ()
        try:
            bases=json.loads(Path(path).read_text(encoding='utf-8-sig')).get('bases') or []
            if not isinstance(bases,list) or any(not isinstance(b,str) or not re.fullmatch(r'[SHCD](A|[2-9]|10|J|Q|K)',b) or b=='C6' for b in bases):
                raise ValueError('bases must be card codes (the club six has its own rule)')
        except (OSError,ValueError,AttributeError) as exc:
            print(f'[{now()}] hold table {path} ignored ({exc}); keeping {",".join(self.hold_bases) or "none"}',flush=True);return self.hold_bases
        return tuple(sorted(set(bases)))

    def refresh_hold_table(self):
        """Pick up a changed hold table between updates; the change is a recipe change (recipe_history)."""
        new=self.read_hold_table()
        if new==self.hold_bases:return
        if new and not hasattr(xz_engine.Runner,'hold_bases'):
            print(f'[{now()}] hold table {",".join(new)} ignored: this engine build has no Runner.hold_bases',flush=True);return
        old=self.hold_bases;self.hold_bases=new;recipe=self.recipe()
        self.progress.setdefault('recipe_history',[]).append(dict(update=self.progress['updates'],at=now(),recipe=recipe,previous=self.progress.get('recipe')))
        self.progress['recipe']=recipe
        print(f'[{now()}] hold table: {",".join(old) or "none"} -> {",".join(new) or "none"}',flush=True)

    def distill(self,teacher):
        """Kickstart a new architecture: the teacher plays C++ self-play games; the student matches its full
        candidate distributions and the games' returns (rl_duel.ppo.PPO.distill). 10% of games are held out."""
        a=self.args;started=time.time();runner=xz_engine.Runner(self.threads());games=[];launched=0
        def launch(count):
            nonlocal launched
            count=min(count,a.distill_games-launched)
            if count<=0:return
            seeds=[];seats=[]
            for _ in range(count):
                seeds.append(self.progress['next_seed']);self.progress['next_seed']+=2;seats.append(self.rng.randrange(2))
            runner.start(seeds,[self.progress['current_hp']]*count,seats,[False]*count,a.shaping,4000);launched+=count
        launch(a.concurrent)
        while runner.active():
            run_batch(runner,[teacher,teacher])
            finished=runner.collect()
            if finished:games.extend(finished);launch(len(finished))
        split=max(1,len(games)//10);train_rows=[];held_rows=[]
        for n,game in enumerate(games):
            if game['failure']:continue
            (held_rows if n<split else train_rows).extend(game_rows(game,teacher))
        for rows in (train_rows,held_rows):
            for start in range(0,len(rows),512):
                chunk=rows[start:start+512];probs=candidate_probabilities(teacher,chunk).cpu().numpy();offset=0
                for row in chunk:k=len(row['actions']);row['teacher']=probs[offset:offset+k];offset+=k
        trainer=PPO(self.model,lr=a.distill_lr,minibatch=a.minibatch,value_weight=a.value_weight,max_grad_norm=a.max_grad_norm)
        before=agreement(self.model,held_rows)
        stats=trainer.distill(train_rows,epochs=a.distill_epochs)
        result=dict(teacher=str(Path(a.init_from).resolve()),games=len(games),samples=len(train_rows),held_out_samples=len(held_rows),
                    epochs=a.distill_epochs,learning_rate=a.distill_lr,agreement_before=before,held_out_agreement=agreement(self.model,held_rows),
                    train_agreement=agreement(self.model,train_rows[:20000]),policy_cross_entropy=stats.get('policy_cross_entropy'),
                    value_loss=stats.get('value_loss'),minutes=round((time.time()-started)/60,1),finished=now())
        print(f'[{now()}] distilled {a.width}x{a.layers}: held-out agreement {before:.1%} -> {result["held_out_agreement"]:.1%}',flush=True)
        return result

    def make_ppo(self):
        a=self.args
        ppo=PPO(self.model,lr=a.learning_rate,clip=a.clip,entropy=a.entropy,value_weight=a.value_weight,epochs=a.epochs,minibatch=a.minibatch,
                dual_clip=a.dual_clip,max_grad_norm=a.max_grad_norm)
        ppo.value_epochs=a.value_epochs;ppo.segment=a.memory_segment
        for group in ppo.optimizer.param_groups:group['lr']=a.learning_rate
        return ppo

    def allocate_seed(self):
        with self.seed_lock:
            seed=self.progress['next_seed'];self.progress['next_seed']+=2;return seed

    def enemy_hp_extra(self):
        """Largest extra starting HP of the enemy in a harder training game: --enemy-hp-extra, or by default as many
        points as the HP ladder still has to go (current HP - 5, at least 2)."""
        return self.args.enemy_hp_extra or max(2,self.progress['current_hp']-4)

    def advice_weight(self):
        """Weight of the decision-time advice loss now: --advice-weight fading linearly to 0 over --advice-fade updates
        from the update where it began (progress['advice_start'], kept across restarts)."""
        a=self.args
        if a.advice_weight<=0:return 0.
        start=self.progress.setdefault('advice_start',self.progress['updates'])
        return a.advice_weight*max(0.,1-(self.progress['updates']-start)/a.advice_fade)

    def encourage_weight(self):
        """Weight of the encouragement loss now (2026-11-09, user: "梅花6用鼓勵的方式讓他使用禁攻效果"): --encourage-weight
        fading linearly to 0 over --encourage-fade updates from the update where it began (progress['encourage_start'])."""
        a=self.args
        if a.encourage_weight<=0 or not self.encourage_ids:return 0.
        start=self.progress.setdefault('encourage_start',self.progress['updates'])
        # --encourage-fade 0 (2026-11-11, user: 「加回來，但不再遞減」): a constant weight. The faded encouragement ended at
        # u7236 and within ~150 updates the S5/SK finishers vanished again (concept exam 8/11 -> 2/11, S5 plays per 8-HP
        # validation game 0.22 -> 0.05) while the formal win rate held, so win/loss alone does not keep them.
        if a.encourage_fade<=0:return a.encourage_weight
        return a.encourage_weight*max(0.,1-(self.progress['updates']-start)/a.encourage_fade)

    def adapt_entropy(self,entropy):
        """Entropy floor (--entropy-floor): after each update the entropy bonus is multiplied by
        exp(--entropy-rate x (floor - entropy) / floor), kept between --entropy and --entropy-max: it rises while the
        policy's entropy is under the floor and falls back to --entropy above it. Returns the bonus for the next update."""
        a=self.args
        if a.entropy_floor<=0 or entropy is None or not math.isfinite(entropy):return self.ppo.entropy
        coef=self.progress.get('entropy_coef',a.entropy)*math.exp(a.entropy_rate*(a.entropy_floor-entropy)/a.entropy_floor)
        coef=min(a.entropy_max,max(a.entropy,coef));self.progress['entropy_coef']=coef;self.ppo.entropy=coef
        return coef

    def guided_stats(self,rows,hell_rows):
        """The player tips in this batch, read after learn() (advantages as trained on): per recommended rule the forced
        tries and the free picks with their mean advantage (the game results' verdict on each tip; > 0: better than the
        critic expected from that position), and how often an option the tips rule out was chosen where one existed."""
        if not self.advice_on:return None
        out={}
        for name,items in (('cpp',rows),('hell',hell_rows)):
            rules={};advised=chose_avoided=0
            for row in items:
                if row.get('advice'):advised+=1;chose_avoided+=row['choice'] in row['advice']
                if row.get('rule'):
                    entry=rules.setdefault(RECOMMEND_RULES[row['rule']-1],dict(forced=0,forced_advantage=0.,free=0,free_advantage=0.))
                    key='forced' if row.get('forced') else 'free'
                    entry[key]+=1;entry[key+'_advantage']+=float(row['advantage'])
            for entry in rules.values():
                for key in ('forced','free'):entry[key+'_advantage']=round(entry[key+'_advantage']/entry[key],4) if entry[key] else None
            out[name]=dict(rules=rules,advised_rows=advised,chose_avoided=chose_avoided)
        out['forced']=sum(e['forced'] for part in ('cpp','hell') for e in out[part]['rules'].values())
        return out

    def opponent_hps(self,count,rng):
        """Starting HP of the other seat for `count` new training games (2026-11-07, user decision): a share
        --enemy-hp-share of the games gives the enemy 1..enemy_hp_extra() extra HP while the learner keeps the HP of
        the current ladder level; the rest are the ladder's own condition (enemy 10). Formal evaluations never change."""
        if self.args.enemy_hp_share<=0:return []
        top=self.enemy_hp_extra()
        return [10+rng.randint(1,top) if rng.random()<self.args.enemy_hp_share else 10 for _ in range(count)]

    # --- files
    def save_snapshot(self,policy=False):
        update=self.progress['updates']
        with self.seed_lock:save(self.out/'latest.pt',self.model,self.ppo,self.progress,self.rng)
        actor=self.out/'actor'/f'actor-{update%8}.pt';save(actor,self.model,progress=dict(updates=update))
        if policy:save(self.out/'checkpoints'/f'policy-{update:06d}.pt',self.model,progress=dict(updates=update,current_hp=self.progress['current_hp']))
        if getattr(self,'full_critic',None) is not None:  # (a new run saves once before the critic exists)
            temp=self.out/'critic.tmp'
            extra=dict(hell_model=self.hell_critic.state_dict(),hell_optimizer=self.hell_critic_optimizer.state_dict()) if getattr(self,'hell_critic',None) is not None else {}
            torch.save(dict(model=self.full_critic.state_dict(),optimizer=self.critic_optimizer.state_dict(),encoder=self.critic_encoder.state_dict(),
                            updates=update,**extra),temp);os.replace(temp,self.out/'critic.pt')
        if getattr(self,'ema',None) is not None:
            save(self.out/'ema.pt',self.ema,progress=dict(updates=update,ema=self.args.ema))
            if policy:save(self.out/'checkpoints'/f'ema-{update:06d}.pt',self.ema,progress=dict(updates=update,current_hp=self.progress['current_hp'],ema=self.args.ema))
        return actor

    def update_ema(self):
        if self.ema is None:return
        with torch.no_grad():
            for average,current in zip(self.ema.parameters(),self.model.parameters()):average.lerp_(current,1-self.args.ema)
            for average,current in zip(self.ema.buffers(),self.model.buffers()):average.copy_(current)

    def write_status(self,state,extra=None):
        p=self.progress;last=p['validations'][-1] if p['validations'] else None
        status=dict(name=self.args.name,status=state,updated=now(),updates=p['updates'],games=p['games'],samples=p['samples'],
                    current_hp=p['current_hp'],completed_stage_hps=p['completed_stage_hps'],curriculum_streak=p.get('curriculum_streak'),
                    last_validation=last and {k:last.get(k) for k in ('number','update','hp','summary','passed','evaluation_protocol')},ruler=p['ruler'][-12:],
                    rules=dict(version=self.rules['version'],directory=self.rules['directory']),recipe=p['recipe'],init_from=p['init_from'],
                    network=p.get('network'),distillation=p.get('distillation'),
                    recipe_history=[dict(update=h['update'],at=h['at'],changes=recipe_changes(h)) for h in p.get('recipe_history',[])],
                    started=p['started'],certified=p['certified'],pending_validation=self.pending_eval and dict(label=self.pending_eval['label'],
                    done=len(self.pending_eval['results']),total=self.pending_eval['total'],
                    evaluation_protocol=self.pending_eval.get('evaluation_protocol'),worker_directory=self.pending_eval.get('worker_directory')))
        if p.get('human_learning'):status['human_learning']=p['human_learning']
        if extra:status.update(extra)
        write_json(self.out/'status.json',status)

    # --- evaluations on the worker pool
    def restore_evaluation(self,folder):
        """Resume the interrupted exam with its original seeds and frozen EMA."""
        if not self.cpp_evaluator or self.pending_eval:raise RuntimeError('Cannot restore this evaluation')
        folder=Path(folder);job=json.loads((folder/'job.json').read_text(encoding='utf-8'))
        if job['protocol']!=CPP_EVAL_PROTOCOL:raise RuntimeError('Unsupported recovery protocol')
        metadata=dict(job['metadata']);metadata.update(results=[],started=time.time(),resumed_from=str(folder))
        self.cpp_evaluator.submit(metadata['label'],job['cases'],job['metadata'],resume_from=folder)
        metadata['worker_directory']=str(self.cpp_evaluator.folder);self.pending_eval=metadata

    def start_evaluation(self,kind):
        if not(self.workers or self.cpp_evaluator) or self.pending_eval:return
        # A validation takes up to about an hour: none starts late in the training window, so 02:00 never cuts one off.
        if kind!='holdout' and minutes_left(self.hours)<self.args.no_eval_before_close:return
        update=self.progress['updates'];weights='ema' if self.ema is not None else 'raw'
        if self.ema is not None:
            policy=self.out/'checkpoints'/f'ema-{update:06d}.pt'
            if not policy.exists():save(policy,self.ema,progress=dict(updates=update,current_hp=self.progress['current_hp'],ema=self.args.ema))
        else:
            policy=self.out/'checkpoints'/f'policy-{update:06d}.pt'
            if not policy.exists():save(policy,self.model,progress=dict(updates=update,current_hp=self.progress['current_hp']))
        if kind=='validation':
            number=self.progress['evaluation_count'];self.progress['evaluation_count']+=1
            start=VALIDATION_SEED+number*2000;seeds=[start+2*n for n in range(self.args.eval_seeds)];hp=self.progress['current_hp'];label=f'validation-{number:04d}'
        elif kind=='ruler':
            seeds=[RULER_SEED+2*n for n in range(RULER_SEEDS)];hp=10;label=f'ruler-u{update:06d}';number=None;start=RULER_SEED
        else:  # holdout
            start=reserve_holdout(self.out,self.target);seeds=list(range(start,start+self.target['holdout_seed_count']));hp=self.target['new_start_hp']
            label=f'holdout-u{update:06d}';number=None
        cases=[dict(seed=s,seat=seat,hp=hp,mode='baseline',checkpoint=str(policy),baseline_budget=4,evaluation=True,deterministic=True,shaping=0,
                    gae_clock=CLOCK,gae_lambda=LAMBDA,gamma=GAMMA,max_decisions=4000,inference_device='cuda' if self.cpp_evaluator else 'cpu')
               for s in seeds for seat in (0,1)]
        self.pending_eval=dict(kind=kind,label=label,number=number,update=update,hp=hp,seed_start=start,total=len(cases),results=[],started=time.time(),
                               weights=weights,checkpoint=str(policy),evaluation_protocol=CPP_EVAL_PROTOCOL if self.cpp_evaluator else LEGACY_PROTOCOL)
        if self.cpp_evaluator:
            self.cpp_evaluator.submit(label,cases,{k:v for k,v in self.pending_eval.items() if k!='results'})
            self.pending_eval['worker_directory']=str(self.cpp_evaluator.folder)
        else:
            for case in cases:self.workers.submit_evaluation(label,case)

    def finish_evaluation(self):
        e=self.pending_eval;summary=summarize(e['results']);self.pending_eval=None
        record=dict(kind=e['kind'],label=e['label'],number=e['number'],update=e['update'],hp=e['hp'],seed_start=e['seed_start'],seeds=e['total']//2,
                    seed_stride=2 if e['kind']!='holdout' else 1,baseline_budget=4,formal_budget=True,interrupted=False,summary=summary,
                               minutes=round((time.time()-e['started'])/60,1),finished=now(),weights=e.get('weights','raw'),checkpoint=e.get('checkpoint'),rules=self.rules['version'],baseline_adapter=BASELINE_ADAPTER_VERSION,
                               evaluation_protocol=e.get('evaluation_protocol',LEGACY_PROTOCOL),worker_directory=e.get('worker_directory'),
                               resumed_from=e.get('resumed_from'))
        if self.cpp_evaluator:
            record['backend_stats']=json.loads((self.cpp_evaluator.folder/'state.json').read_text(encoding='utf-8'))
        write_json(self.out/'validations'/f'{e["label"]}.json',dict(record,games=e['results']))
        if e['kind']=='ruler':
            self.progress['ruler'].append(dict(update=e['update'],wins=summary['wins'],games=summary['games'],win_rate=summary['win_rate'],
                                               wilson95=summary['wilson95'],errors=summary['errors'],rules=self.rules['version'],weights=e.get('weights','raw'),
                                               evaluation_protocol=e.get('evaluation_protocol',LEGACY_PROTOCOL)))
            return
        if e['kind']=='holdout':
            self.progress['holdout']=record
            if passes(summary,self.target['holdout_games'],self.target['target_win_rate']):self.progress['certified']=True
            return
        before=self.progress['current_hp']
        self.progress['validations'].append(record)
        record['passed']=passes(summary,self.progress['evaluation_games'],self.target.get('curriculum_win_rate',self.target['target_win_rate']))
        advanced=advance(self.progress,summary,self.target)
        record['advanced']=advanced;record['hp_after']=self.progress['current_hp']
        write_json(self.out/'validations'/f'{e["label"]}.json',dict(record,games=e['results']))
        if advanced and self.progress['completed_stage_hps']==self.target['curriculum_hp']:self.start_evaluation('holdout')
        elif advanced:print(f'[{now()}] HP {before} passed, next {self.progress["current_hp"]}',flush=True)

    # --- one update
    def training_case(self,actor):
        return dict(seed=self.allocate_seed(),seat=self.rng.randrange(2),hp=self.progress['current_hp'],mode='baseline',checkpoint=str(actor),
                    baseline_budget=self.args.baseline_budget,shaping=self.args.shaping,gae_clock=CLOCK,gae_lambda=LAMBDA,gamma=GAMMA,upgo=True,
                    tips=0.,hold=0.,max_decisions=4000,inference_device='cpu')

    def opponent_net(self):
        """The network on the other seat of the versus games of the next update. 2026-11-16 (human/model gap study,
        user-approved): --versus-fixed always plays one frozen checkpoint (an exploiter run against the main model);
        --league DIR --league-share P plays a checkpoint from DIR (exploiter snapshots) in that share of the updates,
        the run's own recent history otherwise. An empty or missing DIR changes nothing, random stream included."""
        a=self.args
        if a.versus_fixed:
            if getattr(self,'fixed_opponent',None) is None:
                net,_=load(a.versus_fixed,strict_engine=False);net.to(self.device).eval();self.fixed_opponent=net
            self.versus_opponent='fixed:'+Path(a.versus_fixed).name;return self.fixed_opponent
        league=sorted(Path(a.league).glob('*.pt')) if a.league and a.league_share>0 else []
        if league and self.rng.random()<a.league_share:path=self.rng.choice(league);self.versus_opponent='league:'+path.name
        else:
            pool=sorted((self.out/'checkpoints').glob('policy-*.pt'))
            if not pool:self.versus_opponent=None;return self.model
            path=self.rng.choice(pool[-a.history_window:]);self.versus_opponent=path.name
        net,_=load(path,strict_engine=False);net.to(self.device).eval();return net

    def day(self):return cpu.share()>=1

    def hell_threads(self):
        """C++ threads for games against the C++ old Hell: --cpp-hell-threads, scaled by the CPU budget (half on weekday evenings)."""
        a=self.args
        return max(1,int(round(a.cpp_hell_threads*cpu.share()))) if a.cpp_hell_threads>0 else 0

    def threads(self):
        if self.args.cpp_threads:return self.args.cpp_threads
        share=cpu.share();total=os.cpu_count() or 8
        workers=getattr(self,'workers',None)
        background=(workers.active(share>=1) if workers else 0)+(self.args.eval_workers if workers or self.cpp_evaluator else 0)
        reserve=1 if getattr(self,'async_mode',False) else 0  # the learner thread runs beside the collector
        return max(2,int(total*share)-background-reserve-self.hell_threads())

    def hell_weight(self,cpp_rows,hell_rows):
        """Policy weight of each old-Hell row so that they carry --hell-share of the batch's policy weight."""
        a=self.args
        if a.hell_share<=0 or not hell_rows or not cpp_rows:return 1.
        return float(min(a.hell_weight_cap,max(1.,a.hell_share/(1-a.hell_share)*cpp_rows/hell_rows)))

    def harvest_workers(self):
        """Finished old-Hell training games (rows, results) and evaluation results."""
        rows=[];baseline=[]
        if not(self.workers or self.cpp_evaluator):return rows,baseline
        done_training,done_eval=self.workers.harvest() if self.workers else ([],[])
        if self.cpp_evaluator:done_eval.extend(self.cpp_evaluator.poll())
        for item in done_training:
            if item['rows']:rows.extend(item['rows'])
            baseline.append(item['result'])
        for label,result in done_eval:
            if self.pending_eval and label==self.pending_eval['label']:self.pending_eval['results'].append(result)
        if self.pending_eval and len(self.pending_eval['results'])>=self.pending_eval['total']:self.finish_evaluation()
        return rows,baseline

    def learn(self,rows,hell_rows,trajs=(),hell_trajs=()):
        """PPO on the C++ rows plus the old-Hell rows (weighted); returns metrics, the value fit on fresh rows and
        the full critic's metrics (None without --critic full). trajs/hell_trajs: (rows, bootstrap) of the same rows."""
        if getattr(self.model,'memory',0):
            # Rows without a recorded memory (Python old-Hell workers, a bank that was not used) cannot train a memory
            # network; they are dropped and counted, never silently trained as if the memory were zero.
            dropped=sum(1 for row in rows+hell_rows if row.get('memory') is None)
            rows=[row for row in rows if row.get('memory') is not None];hell_rows=[row for row in hell_rows if row.get('memory') is not None]
            trajs=[t for t in trajs if all(row.get('memory') is not None for row in t[0])];hell_trajs=[t for t in hell_trajs if all(row.get('memory') is not None for row in t[0])]
            if dropped:print(f'[{now()}] {dropped} rows without memory dropped from the update',flush=True)
        weight=self.hell_weight(len(rows),len(hell_rows))
        for row in hell_rows:row['weight']=weight
        fit=dict(cpp=value_fit(rows),hell=value_fit(hell_rows))
        amp=None if self.args.amp=='fp32' else self.args.amp
        critic=step=None
        if self.full_critic is not None:
            # Trajectories without opponent states (Python old-Hell workers) keep their sampling-time advantages.
            usable=lambda items:[t for t in items if all('opp_state' in row for row in t[0])]
            autocast=(lambda:torch.autocast(device_type=self.device.type,dtype=torch.bfloat16)) if amp=='bf16' else contextlib.nullcontext
            step=CriticStep(self.critic_encoder,self.full_critic,self.critic_optimizer,autocast,GAMMA,LAMBDA,CLOCK,advantages,discount_steps,
                            epochs=self.args.critic_epochs,minibatch=self.args.critic_minibatch,max_grad_norm=self.args.max_grad_norm,
                            replay=self.critic_replay,
                            separate=dict(hell=(self.hell_critic,self.hell_critic_optimizer,self.args.critic_hell_minibatch)) if self.hell_critic is not None else None)
            critic=step.before(dict(cpp=usable(trajs),hell=usable(hell_trajs)))
        batch=rows+hell_rows
        self.model.train()
        self.ppo.advice=self.advice_weight()
        self.ppo.encourage=self.encourage_weight()
        for row in batch:
            row.pop('encourage',None)
            if self.ppo.encourage and row.get('recommend'):
                good=[i for i,r in row['recommend'] if r in self.encourage_ids]
                if good:row['encourage']=good
        metrics=self.ppo.update_packed(batch,amp=amp,decoupled=not self.args.no_decoupled) if batch else {}
        if step is not None:critic=step.after(critic)
        total=len(rows)+weight*len(hell_rows)
        metrics=dict(metrics,hell_rows=len(hell_rows),hell_weight=round(weight,3),hell_policy_share=round(weight*len(hell_rows)/total,4) if total else 0.)
        return metrics,fit,critic

    def update(self,actor):
        """Synchronous update (--sync, the original loop): play a fresh batch of C++ games, then train on it."""
        a=self.args;started=time.time()
        if self.workers:self.workers.top_up(lambda:self.training_case(actor),self.day())
        threads=self.threads();self.model.eval()
        opponent=self.opponent_net() if a.versus_share>0 else self.model
        nets=[self.model,opponent];games=[];started_games=0
        # Double buffering: two runners alternate, so the GPU infers one half's decisions while the other half's
        # games advance in C++ (Runner.act releases the GIL). Same games and rows, less idle GPU and CPU.
        runners=[xz_engine.Runner(threads) for _ in range(2)]
        for runner in runners:
            runner.opponent_states=a.critic=='full';runner.advice=self.advice_on;runner.offer_rules=self.offer_rules;runner.per_turn_rules=self.per_turn_rules
        def launch(runner,count):
            nonlocal started_games
            count=min(count,a.games_per_update-started_games)
            if count<=0:return
            seeds=[];hps=[];seats=[];versus=[]
            for _ in range(count):
                seeds.append(self.allocate_seed())
                hps.append(self.progress['current_hp']);seats.append(self.rng.randrange(2));versus.append(self.rng.random()<a.versus_share)
            runner.start(seeds,hps,seats,versus,a.shaping,4000,[],self.opponent_hps(count,self.rng));started_games+=count
        half=max(1,min(a.concurrent,a.games_per_update)//2)
        for runner in runners:launch(runner,half)
        acting=[None,None];banks=[MemoryBank(nets) for _ in runners]
        while True:
            busy=False
            for k,runner in enumerate(runners):
                if acting[k] is not None:acting[k].result();acting[k]=None
                finished=banks[k].finish(runner.collect())
                if finished:games.extend(finished);launch(runner,len(finished))
                if not runner.active():continue
                busy=True
                choices,logps,values,forced=infer_batch(runner.batch(),nets,self.rng,a.guided_tries,self.rule_rates,bank=banks[k])
                acting[k]=self.stepper.submit(runner.act,choices,logps,values,forced)
            if not busy:break
        items=[]
        for g in games:
            trajs=game_trajectories(g,self.model) if not g['failure'] else []
            items.append(dict(game=g,rows=[row for traj,_ in trajs for row in traj],trajs=trajs,lag=0))
        return self.finish_update(items,started,time.time(),threads)

    def update_async(self,actor):
        """Asynchronous update: take the oldest finished games from the collector, train, publish the new weights."""
        a=self.args;started=self.last_update_end or time.time();waiting=time.time()
        if self.workers:self.workers.top_up(lambda:self.training_case(actor),self.day())
        if a.hold_table:self.refresh_hold_table()
        if a.versus_share>0:self.collector.set_opponent(self.opponent_net())
        items=self.collector.take(a.games_per_update)
        hell_items=self.collector.take_hell(a.cpp_hell_backlog) if self.collector.hell_thread else []
        return self.finish_update(items,started,waiting,self.threads(),waited=time.time()-waiting,hell_items=hell_items)

    def finish_update(self,items,started,collected,threads,waited=None,hell_items=()):
        a=self.args;p=self.progress
        rows=[];trajs=[];hell_trajs=[];failures=0;versus_wins=versus_games=0;guess=0;lags=[]
        # Games with extra enemy HP (--enemy-hp-share) are counted apart: the reported win rates stay the ladder's condition.
        extra=lambda game:game['result'].get('opponent_start_hp',10)!=10
        enemy_hp_games=0;versus_extra=[0,0];hoard=[0,0]
        for item in items:
            game=item['game']
            if game['failure']:failures+=1;continue
            rows.extend(item['rows']);trajs.extend(item.get('trajs') or ());guess+=game['guess_rejected'];lags.append(item['lag'])
            if game.get('human_course'):continue  # course results never enter standard-opening win-rate series
            enemy_hp_games+=extra(game)
            if game['versus']:
                # Games against the hoarding opponent (--hoard-share) are counted apart: the past-self series stays comparable.
                if game.get('hoard'):hoard[0]+=1;hoard[1]+=bool(game['result']['learner_win'])
                elif extra(game):versus_extra[0]+=1;versus_extra[1]+=bool(game['result']['learner_win'])
                else:versus_games+=1;versus_wins+=bool(game['result']['learner_win'])
        learning=time.time()
        hell_rows,baseline=self.harvest_workers()
        # Games against the C++ old Hell: their rows are old-Hell rows (same --hell-share weighting as the Python ones).
        cpp_hell=dict(games=0,wins=0,failures=0,rows=0,decisions=0,seconds=0.,rejected=0,extra_games=0,extra_wins=0)
        for item in hell_items:
            game=item['game']
            if game['failure']:cpp_hell['failures']+=1;continue
            hell_rows.extend(item['rows']);hell_trajs.extend(item.get('trajs') or ())
            if extra(game):cpp_hell['extra_games']+=1;cpp_hell['extra_wins']+=bool(game['result']['learner_win'])
            else:cpp_hell['games']+=1;cpp_hell['wins']+=bool(game['result']['learner_win'])
            cpp_hell['rows']+=len(item['rows']);cpp_hell['decisions']+=game['hell_decisions'];cpp_hell['seconds']+=game['hell_seconds']
            cpp_hell['rejected']+=game['hell_rejected']
        p['games']['cpp_hell']=p['games'].get('cpp_hell',0)+cpp_hell['games']+cpp_hell['extra_games']
        metrics,fit,critic=self.learn(rows,hell_rows,trajs,hell_trajs)
        guided=self.guided_stats(rows,hell_rows)
        if metrics.get('entropy') is not None:self.adapt_entropy(metrics['entropy'])  # the bonus for the next update
        self.update_ema()
        p['updates']+=1;p['samples']+=len(rows)+len(hell_rows)
        human=self.human_course.commit(items,p) if self.human_course else None
        if self.collector:self.collector.publish(self.model,p['updates'])
        if self.device.type=='cuda':torch.cuda.empty_cache()
        all_versus=versus_games+versus_extra[0]+hoard[0]
        course_count=human['games'] if human else 0
        p['games']['selfplay']+=len(items)-all_versus-course_count;p['games']['versus']+=all_versus;p['games']['baseline']+=len(baseline)
        if course_count:p['games']['human_midgame']=p['games'].get('human_midgame',0)+course_count
        b_summary=summarize(baseline) if baseline else None
        end=time.time();cycle=end-started;self.last_update_end=end
        record=dict(update=p['updates'],time=now(),current_hp=p['current_hp'],games=len(items),versus_games=versus_games,
                    versus_win_rate=versus_wins/versus_games if versus_games else None,versus_opponent=getattr(self,'versus_opponent',None),
                    # The report's old-Hell series: Python workers (real 0.5 s Hell) plus the C++ port (same Hell, virtual clock).
                    baseline_games=len(baseline)+cpp_hell['games'],
                    baseline_win_rate=((b_summary['wins'] if b_summary else 0)+cpp_hell['wins'])/(len(baseline)+cpp_hell['games']) if len(baseline)+cpp_hell['games'] else None,
                    baseline_errors=(b_summary['errors'] if b_summary else 0)+cpp_hell['failures'],
                    python_hell_games=len(baseline),python_hell_win_rate=b_summary['win_rate'] if b_summary else None,
                    failures=failures,guess_rejected=guess,rows=len(rows)+len(hell_rows),hell_rows=len(hell_rows),threads=threads,
                    collection='async' if self.collector else 'sync',
                    collection_seconds=round((waited if waited is not None else collected-started),1),
                    update_seconds=round(end-learning,1),batch_seconds=round(cycle,1),
                    selfplay_games_per_hour=round(3600*len(items)/max(1e-6,cycle)),
                    policy_lag=round(float(np.mean(lags)),2) if lags else 0.,
                    collector_paused_seconds=round(self.collector.paused_seconds,1) if self.collector else 0.,
                    cpp_hell_games=cpp_hell['games'],cpp_hell_win_rate=cpp_hell['wins']/cpp_hell['games'] if cpp_hell['games'] else None,
                    cpp_hell_failures=cpp_hell['failures'],cpp_hell_rows=cpp_hell['rows'],cpp_hell_rejected=cpp_hell['rejected'],
                    cpp_hell_ms_per_decision=round(1000*cpp_hell['seconds']/cpp_hell['decisions'],1) if cpp_hell['decisions'] else None,
                    hell_collector_paused_seconds=round(self.collector.hell_paused_seconds,1) if self.collector else 0.,
                    enemy_hp_games=enemy_hp_games,enemy_hp_extra=self.enemy_hp_extra() if a.enemy_hp_share>0 else 0,
                    versus_extra_games=versus_extra[0],versus_extra_win_rate=versus_extra[1]/versus_extra[0] if versus_extra[0] else None,
                    hoard_games=hoard[0],hoard_win_rate=hoard[1]/hoard[0] if hoard[0] else None,
                    hold_bases=','.join(self.hold_bases) or None,
                    cpp_hell_extra_games=cpp_hell['extra_games'],
                    cpp_hell_extra_win_rate=cpp_hell['extra_wins']/cpp_hell['extra_games'] if cpp_hell['extra_games'] else None,
                    value_fit=fit,full_critic=critic,ema=self.args.ema or None,
                    guided=guided,human_learning=human,entropy_bonus=round(self.ppo.entropy,5) if a.entropy_floor>0 else None,
                    metrics={k:v for k,v in metrics.items() if isinstance(v,(int,float))})
        with self.metrics_path.open('a',encoding='utf-8') as handle:handle.write(json.dumps(record,ensure_ascii=False)+'\n')
        return record

    def run(self):
        a=self.args;stop=self.out/'stop.request';pause=self.out/'pause.request';paused=False;user_pause=False
        print(f'[{now()}] {a.name}: rules {self.rules["version"]}, device {self.device}, starting at update {self.progress["updates"]}, '
              f'{"async" if self.async_mode else "sync"} collection, amp {a.amp}, hell share {a.hell_share}',flush=True)
        queue=self.progress.setdefault('evaluation_queue',[])
        # Catch up a ruler that fell due but never ran (e.g. skipped by the old collision rule or cut off by a restart).
        last_ruler=max([r['update'] for r in self.progress['ruler']],default=0)
        if (self.workers or self.cpp_evaluator) and self.progress['updates']//a.ruler_every*a.ruler_every>last_ruler and 'ruler' not in queue:queue.append('ruler')
        try:
            if self.progress.get('evaluation_resume'):
                self.restore_evaluation(self.progress['evaluation_resume'])
                self.progress.pop('evaluation_resume')
            if self.async_mode:self.collector=Collector(self).start()
            while not self.progress['certified']:
                if stop.exists():break
                if pause.exists():user_pause=True;break  # one-off pause: removed below, the next scheduled start runs normally
                if not in_window(self.hours):paused=True;break
                u=self.progress['updates']
                policy=u%a.save_every==0
                actor=self.save_snapshot(policy=policy)
                if self.workers or self.cpp_evaluator:
                    # Evaluations that fall due while another one runs wait in a queue (a ruler at a multiple of both
                    # eval_every and ruler_every used to be skipped).
                    if u and u%a.eval_every==0 and 'validation' not in queue:queue.append('validation')
                    if u and u%a.ruler_every==0 and 'ruler' not in queue:queue.append('ruler')
                    if queue and not self.pending_eval:self.start_evaluation(queue.pop(0))
                record=self.update_async(actor) if self.async_mode else self.update(actor)
                self.write_status('training',dict(last_update=record))
                fit=(record['value_fit'] or {}).get('cpp') or {};full=((record.get('full_critic') or {}).get('cpp')) or {}
                critic_text=f', full critic EV {full.get("own_ev")} -> {full.get("full_ev")}' if full else ''
                if record.get('guided'):critic_text+=f', tries {record["guided"]["forced"]}'
                if record.get('entropy_bonus') is not None:critic_text+=f', entropy bonus {record["entropy_bonus"]}'
                print(f'[{now()}] update {record["update"]}: {record["games"]} c++ games ({record["selfplay_games_per_hour"]}/h), '
                      f'{record["python_hell_games"]} hell games, {record["cpp_hell_games"]} c++ hell games, rows {record["rows"]}, {record["batch_seconds"]}s '
                      f'(wait {record["collection_seconds"]}s, learn {record["update_seconds"]}s, lag {record["policy_lag"]}, value EV {fit.get("explained_variance")}{critic_text})',flush=True)
                if a.max_updates and self.progress['updates']>=a.max_updates:break
            if self.collector:self.collector.stop();self.collector=None
            self.save_snapshot(policy=True)
            state='certified' if self.progress['certified'] else 'scheduled_pause' if paused else 'paused_by_user' if user_pause else 'stopped'
            pause.unlink(missing_ok=True)
            self.write_status(state,dict(active_hours=a.active_hours) if paused else None)
            print(f'[{now()}] {state}',flush=True)
        finally:
            if self.collector:self.collector.stop()
            self.stepper.shutdown(wait=True)
            if self.workers:self.workers.shutdown()
            if self.cpp_evaluator:self.cpp_evaluator.close()


def parse_arguments(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',required=True);parser.add_argument('--init-from',help='Checkpoint for a new run (weights only; optimizer starts fresh); with --width it is the distillation teacher')
    parser.add_argument('--device',choices=('auto','cpu','cuda'),default='auto')
    parser.add_argument('--human-pool',type=Path)
    parser.add_argument('--human-share',type=float,default=0.)
    parser.add_argument('--human-stage',type=int,choices=(0,1,2),default=0)
    parser.add_argument('--human-opponent',choices=('hell','self','versus'),default='hell',help="Who plays the other seat of the human-start games: "
                        "'hell' the frozen C++ old Hell (the original course), 'self' the learner on both seats, 'versus' the versus opponent network (2026-11-16)")
    parser.add_argument('--versus-fixed',type=Path,help='Versus games always play this frozen checkpoint (an exploiter run against one model; 2026-11-16)')
    parser.add_argument('--league',type=Path,help='Folder of extra opponent checkpoints (*.pt, e.g. exploiter snapshots) for the versus games; empty: no effect')
    parser.add_argument('--league-share',type=float,default=0.,help='Share of the updates whose versus opponent comes from --league instead of the own history')
    parser.add_argument('--hoard-share',type=float,default=0.,help='Share of the versus games in which the opponent network plays with the hoarding '
                        'habit (rl_duel/hoarder.py: keeps its finishing cards for one wave and the club six for the attack; 2026-11-17)')
    parser.add_argument('--hold-table',type=Path,help='JSON file {"bases": [...]}: cards the hold_wait encouragement keeps until the opponent acts '
                        '(written by tools/hold_probe.py from paired measurements; re-read every update; 2026-11-17)')
    parser.add_argument('--width',type=int,help='New run only: card network width (distilled from --init-from)')
    parser.add_argument('--layers',type=int,default=2);parser.add_argument('--heads',type=int,default=4)
    parser.add_argument('--distill-games',type=int,default=384);parser.add_argument('--distill-epochs',type=int,default=4)
    parser.add_argument('--distill-lr',type=float,default=3e-4)
    parser.add_argument('--gpu-memory-fraction',type=float,default=.8,help='Cap on the share of GPU memory this run may allocate')
    parser.add_argument('--games-per-update',type=int,default=256);parser.add_argument('--concurrent',type=int,default=192)
    parser.add_argument('--versus-share',type=float,default=.35,help='Share of C++ games against a past checkpoint')
    parser.add_argument('--history-window',type=int,default=20,help='How many recent saved policies the past self is drawn from')
    parser.add_argument('--baseline-workers',type=int,default=4,help='Old-Hell training workers (always)')
    parser.add_argument('--baseline-workers-day',type=int,default=0,help='Old-Hell training workers while the CPU budget is full (adds workers beyond --baseline-workers)')
    parser.add_argument('--baseline-budget',type=float,default=.5)
    parser.add_argument('--worker-python',type=Path,help='Interpreter for spawned workers (e.g. the CPU-only .rl-venv: about half the memory)')
    parser.add_argument('--eval-workers',type=int,default=3,help='Processes dedicated to formal evaluations (0: share the training pool)')
    parser.add_argument('--eval-backend',choices=('python','cpp-cuda'),default='python',help='Legacy Python/CPU or C++ wall-clock-4s / CUDA verified against CPU greedy')
    parser.add_argument('--eval-concurrent',type=int,default=12)
    parser.add_argument('--eval-gpu-memory-fraction',type=float,default=.12)
    parser.add_argument('--no-eval-priority',action='store_true',help='Leave evaluation workers at normal priority')
    parser.add_argument('--hell-share',type=float,default=0.,help='Share of the policy-gradient weight given to old-Hell rows (0: plain rows)')
    parser.add_argument('--hell-weight-cap',type=float,default=8.,help='Largest weight of one old-Hell row')
    parser.add_argument('--sync',action='store_true',help='Original loop: collect a batch, then train (no background collection)')
    parser.add_argument('--cpp-threads',type=int,default=0,help='Fixed C++ thread count (0: from the CPU budget minus background workers)')
    parser.add_argument('--cpp-hell-threads',type=int,default=0,help='C++ threads for games against the C++ port of the old Hell (0: none; '
                        'halved on weekday evenings with the CPU budget). Formal evaluation uses --eval-backend.')
    parser.add_argument('--cpp-hell-concurrent',type=int,default=48,help='Concurrent games against the C++ Hell')
    parser.add_argument('--cpp-hell-budget',type=float,default=.5,help='Search budget of the C++ Hell (seconds of its virtual clock)')
    parser.add_argument('--cpp-hell-step',type=float,default=.00089,help='Virtual seconds per clock read (sim/hell/calibration.json)')
    parser.add_argument('--cpp-hell-backlog',type=int,default=256,help='Finished C++ Hell games kept waiting before that collector pauses')
    parser.add_argument('--amp',choices=('fp32','bf16'),default='fp32',help='Precision of the PPO update forward/backward')
    parser.add_argument('--no-decoupled',action='store_true',help='Clip around the sampling policy (original PPO) instead of the policy at the '
                        'start of the update with an importance correction for the collection lag (decoupled PPO)')
    parser.add_argument('--critic',choices=('own','full'),default='own',help="'full': advantages from a training-only critic that also reads the "
                        "other player's own view (full_critic.py; user-approved 2026-11-07). The policy network and its inputs are unchanged.")
    parser.add_argument('--critic-init',choices=('fresh','own'),default='fresh',help="New full critic: 'fresh' starts at a constant 0, "
                        "'own' copies the own-view value head (measured 2026-11-07: overconfident on fresh games)")
    parser.add_argument('--critic-lr',type=float,default=3e-4);parser.add_argument('--critic-weight-decay',type=float,default=0.)
    parser.add_argument('--critic-epochs',type=int,default=1);parser.add_argument('--critic-minibatch',type=int,default=1024)
    parser.add_argument('--critic-replay',type=int,default=0,help='Previous updates whose summaries and returns the full critic also fits on')
    parser.add_argument('--critic-hell',choices=('shared','separate'),default='shared',help="'separate': rows of games against the old Hell are valued by "
                        "their own full critic (starts as a copy of the shared one); the shared critic cannot tell the opponent and sits ~0.35 below "
                        "the outcome there (tools/critic_study.py, 2026-11-12). Isolated pilots only until verified.")
    parser.add_argument('--critic-hell-minibatch',type=int,default=256)
    parser.add_argument('--memory',type=int,default=0,help='New run only (2026-11-13): add an LSTM memory of this size to the --init-from network; '
                        'its read-out starts at zero, so play is unchanged at first (rl_duel.network.CardNet). Isolated pilots only until verified.')
    parser.add_argument('--memory-segment',type=int,default=32,help='Memory networks: decisions per training sequence segment')
    parser.add_argument('--ema',type=float,default=0.,help='Decay per update of a moving average of the weights that formal evaluations judge '
                        '(0: evaluate the raw weights). 0.99 averages over about the last 200 updates.')
    parser.add_argument('--ema-init',type=Path,help='Checkpoint the moving average starts from when the run has no ema.pt yet (default: current weights)')
    parser.add_argument('--enemy-hp-share',type=float,default=0.,help='Share of training games (self-play, past self, C++ old Hell) in which '
                        'the enemy starts with extra HP while the learner keeps the ladder HP (user decision 2026-11-07). Formal evaluations never change.')
    parser.add_argument('--enemy-hp-extra',type=int,default=0,help='Largest extra enemy HP in those games (0: the HP the ladder still has to go, '
                        'current HP - 5, at least 2)')
    # Player tips (2026-11-08, user: "用你推薦的方法直接執行"; rl_duel/tips.py, C++ port src/advice.cpp).
    parser.add_argument('--guided-tries',type=float,default=0.,help='Probability that the first chance in a game to carry out a play the '
                        'player tips recommend (tips.RECOMMEND_RULES) is forced; only the game result judges it (0: off)')
    parser.add_argument('--guided-rules',default=','.join(r for r in RECOMMEND_RULES if r not in ENCOURAGE_ONLY),help='Comma-separated rules whose plays may be forced '
                        f'({", ".join(RECOMMEND_RULES)}); the others are still recognised and their free picks recorded')
    parser.add_argument('--per-turn-rules',default='',help='Comma-separated rules that get a guided-try draw at their first chance in '
                        'every turn instead of once per game (2026-11-08: hold)')
    parser.add_argument('--rule-rates',default='',help='Per-rule forcing probability overriding --guided-tries, e.g. hold=0.15')
    parser.add_argument('--advice-weight',type=float,default=0.,help="Weight of the decision-time advice loss against options the player's "
                        'tips rule out (setting a hard-to-open card, needless buff, shake on <2 enemies, discarding a stronger tier); fades to 0')
    parser.add_argument('--advice-fade',type=int,default=2000,help='Updates over which --advice-weight fades linearly to 0')
    parser.add_argument('--encourage-rules',default='',help='Comma-separated recommended plays (tips.RECOMMEND_RULES) the encouragement loss '
                        'pushes up wherever they are available (2026-11-09: club_six, the C6 attack ban)')
    parser.add_argument('--encourage-weight',type=float,default=0.,help='Weight of the encouragement loss -log P(encouraged options); fades to 0')
    parser.add_argument('--encourage-fade',type=int,default=2000,help='Updates over which --encourage-weight fades linearly to 0 (0: constant, never fades)')
    parser.add_argument('--entropy-floor',type=float,default=0.,help='While the policy entropy is below this, the entropy bonus rises from '
                        '--entropy up to --entropy-max (and falls back above it); 0: fixed --entropy')
    parser.add_argument('--entropy-max',type=float,default=.05);parser.add_argument('--entropy-rate',type=float,default=.03,
                        help='Largest relative change of the entropy bonus per update, scaled by the gap to the floor')
    parser.add_argument('--learning-rate',type=float,default=2.925e-4);parser.add_argument('--entropy',type=float,default=.02)
    parser.add_argument('--epochs',type=int,default=2);parser.add_argument('--minibatch',type=int,default=512)
    parser.add_argument('--clip',type=float,default=.2);parser.add_argument('--dual-clip',type=float,default=3.)
    parser.add_argument('--max-grad-norm',type=float,default=1.);parser.add_argument('--value-weight',type=float,default=.5)
    parser.add_argument('--value-epochs',type=int,default=1);parser.add_argument('--shaping',type=float,default=.05)
    parser.add_argument('--eval-every',type=int,default=40);parser.add_argument('--ruler-every',type=int,default=100)
    parser.add_argument('--eval-seeds',type=int,default=48);parser.add_argument('--save-every',type=int,default=10)
    parser.add_argument('--seed',type=int,default=2026);parser.add_argument('--max-updates',type=int,default=0)
    parser.add_argument('--active-hours',help='Daily training window, e.g. 19-2 (19:00 to 02:00); outside it the run saves and exits')
    parser.add_argument('--no-eval-before-close',type=int,default=90,help='No new validation within this many minutes of the window closing')
    parser.add_argument('--log',type=Path,help='Append stdout/stderr to this file (UTF-8) and <name>.err.log beside it')
    args=parser.parse_args(argv)
    if not 0<=args.human_share<=(1. if args.versus_fixed else .2) or args.human_share>0 and (not args.human_pool or args.sync):
        parser.error('Human starts require --human-pool, async collection and share in [0, .2] (up to 1 for a --versus-fixed side run)')
    if not 0<=args.league_share<=1 or args.versus_fixed and not Path(args.versus_fixed).exists():
        parser.error('--league-share must be in [0, 1] and --versus-fixed must be an existing checkpoint')
    if not 0<=args.hoard_share<=1 or args.hoard_share>0 and args.sync:parser.error('--hoard-share must be in [0, 1] and needs async collection')
    if args.eval_backend=='cpp-cuda' and (args.eval_workers<1 or args.eval_concurrent<1 or not 0<args.eval_gpu_memory_fraction<=1):
        parser.error('cpp-cuda requires positive --eval-workers, --eval-concurrent and GPU memory fraction in (0, 1]')
    if not (RUNS/args.name/'latest.pt').exists() and not args.init_from and not args.width:parser.error('--init-from (or --width for a random benchmark net) is required for a new run')
    if args.width and args.width%args.heads:parser.error('--width must be a multiple of --heads')
    if not 0<=args.hell_share<1:parser.error('--hell-share must be in [0, 1)')
    if not 0<=args.enemy_hp_share<=1 or args.enemy_hp_extra<0:parser.error('--enemy-hp-share must be in [0, 1] and --enemy-hp-extra >= 0')
    if not 0<=args.guided_tries<=1 or args.advice_weight<0 or args.advice_fade<=0:
        parser.error('--guided-tries must be in [0, 1], --advice-weight >= 0 and --advice-fade > 0')
    args.guided_rules=[name.strip() for name in args.guided_rules.split(',') if name.strip()]
    if any(name not in RECOMMEND_RULES or name in ENCOURAGE_ONLY for name in args.guided_rules):
        parser.error(f'--guided-rules: choose from {", ".join(r for r in RECOMMEND_RULES if r not in ENCOURAGE_ONLY)} ({", ".join(ENCOURAGE_ONLY)}: encouragement only)')
    args.per_turn_rules=[name.strip() for name in args.per_turn_rules.split(',') if name.strip()]
    args.encourage_rules=[name.strip() for name in args.encourage_rules.split(',') if name.strip()]
    if any(name not in RECOMMEND_RULES for name in args.encourage_rules) or args.encourage_weight<0 or args.encourage_fade<0:
        parser.error(f'--encourage-rules: rules from {", ".join(RECOMMEND_RULES)}; --encourage-weight >= 0, --encourage-fade >= 0 (0: constant)')
    try:args.rule_rates={name.strip():float(rate) for name,rate in (item.split('=') for item in args.rule_rates.split(',') if item.strip())}
    except ValueError:parser.error('--rule-rates: name=probability, comma-separated')
    if any(name not in RECOMMEND_RULES for name in args.per_turn_rules+list(args.rule_rates)) or any(not 0<=r<=1 for r in args.rule_rates.values()):
        parser.error(f'--per-turn-rules / --rule-rates: rules from {", ".join(RECOMMEND_RULES)}, probabilities in [0, 1]')
    if args.entropy_floor<0 or (args.entropy_floor>0 and (args.entropy_max<args.entropy or args.entropy_rate<=0)):
        parser.error('--entropy-floor needs --entropy-max >= --entropy and --entropy-rate > 0')
    return args


def main():
    args=parse_arguments()
    if args.log:
        sys.stdout=open(args.log,'a',encoding='utf-8',buffering=1)
        sys.stderr=open(args.log.with_name(args.log.stem+'.err.log'),'a',encoding='utf-8',buffering=1)
    RUNS.mkdir(parents=True,exist_ok=True)
    if args.active_hours and not in_window(parse_hours(args.active_hours)):
        print(f'[{now()}] outside the training window {args.active_hours}; nothing to do',flush=True);return
    if (RUNS/args.name/'stop.request').exists():print(f'[{now()}] stop.request present; not starting',flush=True);return
    try:lock=RunLock(RUNS/f'{args.name}.lock');lock.__enter__()
    except RuntimeError:print(f'[{now()}] {args.name} is already running',flush=True);return
    trainer=None
    try:
        trainer=Trainer(args);trainer.run()
    except Exception as exc:
        if trainer is not None:trainer.write_status('error',dict(error=repr(exc),checkpoint_authoritative=True))
        raise
    finally:lock.__exit__(None,None,None)
