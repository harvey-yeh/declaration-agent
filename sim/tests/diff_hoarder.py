"""The hoarding habit of a training opponent: xz_engine.Runner (GameSpec.hoard, src/advice.cpp hoard_blocked) vs
rl_duel.hoarder.Hoarder on the Python engine (2026-11-17).

1. Parity: versus games (the learner on one seat, the opponent with the habit on the other) are played on both sides
   with the same choices: the checkpoint's argmax among the options the habit leaves open, a seeded random open option
   on about a third of the decisions. At every decision of the opponent the blocked options must match, the learner
   must never have blocked options, and the game results must match.
2. Behaviour: a wave card (hoarder.WAVE) is never played or set from the opponent's hand outside a burst as the
   reference tracks it; the trainer's infer_batch keeps a sampled opponent off the blocked options as well (C++ side).
Usage: python -X utf8 diff_hoarder.py <prototype dir> <rules dir> <checkpoint> [games] [first seed]
(XZ_ENGINE_BUILD selects the build folder; the checkpoint must be a stateless network with the current rule hashes)"""
from collections import Counter
import os
import random
import sys
from pathlib import Path

proto,rules,checkpoint=sys.argv[1:4];games=int(sys.argv[4]) if len(sys.argv)>4 else 24;first=int(sys.argv[5]) if len(sys.argv)>5 else 7960001
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import torch
import xz_engine
from rl_duel.checkpoint import load
from rl_duel.environment import DuelEnv
from rl_duel.rollout import advance
from rl_duel.hoarder import Hoarder,WAVE,CODES

torch.set_num_threads(1)
model,_=load(checkpoint,strict_engine=False);model.eval()


def pick(rng,state,actions,blocked):
    """The same choice on both sides: among the options left open."""
    open_options=[n for n in range(len(actions)) if n not in blocked]
    if rng.random()<.35:return open_options[rng.randrange(len(open_options))]
    with torch.no_grad():distribution,_=model.distribution(state,actions)
    logits=distribution.logits.clone()
    for n in blocked:logits[n]=-torch.inf
    return int(logits.argmax())


def py_game(seed,hp,seat,opponent_hp,code,stats):
    env=DuelEnv(seed,hp,seat,max_decisions=4000,opponent_hp=opponent_hp);habit=Hoarder(1-seat,code);rng=random.Random(seed)
    out=[];obs=env.observation()
    while obs is not None:
        blocked=habit.blocked(env.game,obs) if obs.actor==1-seat else []
        out.append((obs.actor,sorted(blocked)))
        index=pick(rng,obs.state,obs.actions,blocked)
        if obs.actor==1-seat and obs.context['phase']=='root':
            option=obs.options[index];card=option.get('card');hand=env.game.players[1-seat]['hand']
            stats['decisions']+=1;stats['blocked decisions']+=bool(blocked);stats[('holding','free release','waving')[habit.mode]+' decisions']+=1
            if habit.mode==2 and blocked:stats['wave steps forced']+=1;stats['wave attacks']+=option.get('type')=='attack'
            if isinstance(card,str) and card in hand and card in env.game.cards and option.get('type') in ('play','set'):
                base=env.game.base(card)
                if base in WAVE:
                    stats['wave cards used']+=1
                    if habit.mode==0:stats['wave card outside a burst']+=1
                if base=='C6':stats['club six discarded']+=1
        obs=advance(env,obs,index)
    return out,env.result()


def cpp_game(seed,hp,seat,opponent_hp,code):
    runner=xz_engine.Runner(1);runner.start([seed],[hp],[seat],[True],.05,4000,opponent_hps=[opponent_hp],hoard=[code])
    rng=random.Random(seed);out=[]
    while runner.active():
        batch=runner.batch();count=int(batch['counts'][0]);actor=int(batch['actors'][0])
        blocked=[int(x) for x in batch['blocked_index']]
        if len(blocked)!=int(batch['blocked_counts'][0]):raise RuntimeError('blocked_counts does not match blocked_index')
        out.append((actor,sorted(blocked)))
        runner.act([pick(rng,batch['states'][0],batch['actions'][:count],blocked)],[0.],[0.])
    return out,runner.collect()[0]


def parity():
    failures=0;decisions=0;stats=Counter()
    for n in range(games):
        seed=first+2*n;hp=(10,8,6,5)[n%4];seat=n%2;opponent_hp=(10,12)[n//4%2];code=CODES[n%len(CODES)];problems=[]
        py,py_result=py_game(seed,hp,seat,opponent_hp,code,stats);cpp,game=cpp_game(seed,hp,seat,opponent_hp,code)
        for key in ('winner','turns','decisions','hp','truncated','error'):
            if py_result[key]!=game['result'][key]:problems.append(f'result.{key} {py_result[key]} != {game["result"][key]}')
        if game.get('hoard')!=code:problems.append(f'collected hoard code {game.get("hoard")} != {code}')
        if len(py)!=len(cpp):problems.append(f'{len(py)} python decisions vs {len(cpp)}')
        for j,(want,got) in enumerate(zip(py,cpp)):
            if want!=got:problems.append(f'decision {j}: python (actor, blocked) {want} vs C++ {got}');break
            if want[0]==seat and want[1]:problems.append(f'decision {j}: blocked options for the learner');break
            decisions+=1
        if problems:failures+=1;print(f'DIFF seed={seed} code={code}',problems[:3],flush=True)
        else:print(f'ok   seed={seed} code={code} hp={hp}v{opponent_hp} decisions={len(py)}',flush=True)
    if stats['wave card outside a burst']:failures+=1;print('a wave card left the hand outside a burst',flush=True)
    print(f'parity: games={games} failures={failures} decisions={decisions} opponent root decisions: {dict(stats)}',flush=True)
    return failures


def sampled():
    """ygo_trainer.infer_batch on a runner with habit games: a sampled opponent never takes a blocked option."""
    import ygo_trainer as yt
    runner=xz_engine.Runner(2);count=min(16,max(4,games));seeds=[first+5000+2*n for n in range(count)];rng=random.Random(first)
    runner.start(seeds,[10]*count,[n%2 for n in range(count)],[True]*count,.05,4000,hoard=[CODES[n%len(CODES)] for n in range(count)])
    blocked_rows=0;taken=0;learner_blocked=0
    while runner.active():
        batch=runner.batch();choices,logps,values,forced=yt.infer_batch(batch,[model,model],rng)
        at=np.concatenate(([0],np.cumsum(batch['blocked_counts'])))
        for k in np.flatnonzero(batch['blocked_counts']):
            blocked_rows+=1;learner_blocked+=int(batch['networks'][k]==0)
            taken+=int(choices[k] in batch['blocked_index'][at[k]:at[k+1]])
        runner.act(choices,logps,values,forced)
    done=runner.collect();failed=sum(1 for g in done if g['failure'] or g['result'].get('error'))
    print(f'sampled: games={len(done)} failed={failed} decisions with blocked options={blocked_rows} blocked option taken={taken} learner rows blocked={learner_blocked}',flush=True)
    return int(bool(taken or learner_blocked or failed or not blocked_rows))


if __name__=='__main__':
    sys.exit(1 if parity()+sampled() else 0)
