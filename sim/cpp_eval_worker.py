"""C++ rules and frozen Hell, real 4s budget; isolated CUDA greedy inference.

Every GPU choice is checked against the exact single-position CPU evaluator.
The CPU wins numerical ties/disagreements. No PPO RNG or weights are touched.

2026-11-27 (user: 「我想把正式驗證跟固定量尺的對手換成當前地獄」): protocol cpp-hellnet-cuda-v1 plays the shipped Hell network
(job['opponent'], argmax, checked on the CPU like the learner; HP 10) instead of the frozen old Hell; no search clock.
Greedy.finish now drops only the finished game's own memory (it used to wipe the sibling game's learner memory too).
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback
import types
SIM=Path(__file__).resolve().parent;PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(PROTO),str(SIM)]
ANALYSIS_PROTOCOL='cpp-logical-rule-clock-v2'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Greedy:
    def __init__(self,checkpoint,device='cuda',verify_cpu=True):
        import torch
        from rl_duel.checkpoint import load
        self.torch=torch;self.device=device;self.verify=verify_cpu
        self.model,self.payload=load(checkpoint);self.model.to(device).eval()
        self.reference=load(checkpoint)[0].eval() if verify_cpu and device=='cuda' else self.model
        self.decisions=0;self.corrections=0;self.gpu_seconds=0.;self.cpu_seconds=0.;self.max_logit_error=0.
        # Memory networks (2026-11-13): each game seat's (h, c) is carried across its decisions, keyed by the game seed
        # (batch()['seeds']); the GPU model and the CPU reference each carry their own, so the reference stays an
        # independent recomputation. finish() drops a game's memories.
        self.memory=getattr(self.model,'memory',0) or 0;self.gpu_memory={};self.cpu_memory={}

    def finish(self,games,opponent=False):
        """Drop the finished games' memories: only this network's own seat of each game (the learner's seat, or the other
        one for the opponent network).  2026-11-27 fix: it used to drop both seats' keys of the seed, which also wiped the
        learner memory of the sibling game (same seed, other seat) when that game was still running."""
        for game in games:
            seed=int(game['result']['seed']);seat=int(game['result']['learner_seat']);actor=1-seat if opponent else seat
            self.gpu_memory.pop((seed,actor),None);self.cpu_memory.pop((seed,actor),None)
        return games

    def choices(self,batch):
        import numpy as np
        torch=self.torch;counts=batch['counts'];states=batch['states'];actions=batch['actions'];size=len(counts)
        if not size:return [],[],[]
        started=time.perf_counter();keys=None
        with torch.inference_mode():
            owners=torch.repeat_interleave(torch.arange(size,device=self.device),torch.as_tensor(counts,device=self.device,dtype=torch.long))
            if self.memory:
                if 'seeds' not in batch:raise RuntimeError('Memory network evaluation needs a C++ build whose batch() carries seeds')
                keys=[(int(s),int(a)) for s,a in zip(batch['seeds'],batch['actors'])]
                h=torch.zeros(size,self.memory,device=self.device);c=torch.zeros(size,self.memory,device=self.device)
                for n,key in enumerate(keys):
                    saved=self.gpu_memory.get(key)
                    if saved is not None:h[n]=saved[0];c[n]=saved[1]
                logits,values,(h,c)=self.model(torch.as_tensor(states,device=self.device),torch.as_tensor(actions,device=self.device),owners,counts=np.asarray(counts),memory=(h,c))
                for n,key in enumerate(keys):self.gpu_memory[key]=(h[n].clone(),c[n].clone())
            else:logits,values=self.model(torch.as_tensor(states,device=self.device),torch.as_tensor(actions,device=self.device),owners,counts=np.asarray(counts))
            gpu=logits.float().cpu().numpy();values=values.float().cpu().numpy()
        if self.device=='cuda':torch.cuda.synchronize()
        self.gpu_seconds+=time.perf_counter()-started
        choices=[];offset=0;started=time.perf_counter()
        with torch.inference_mode():
            for n,count in enumerate(counts):
                part=gpu[offset:offset+count];choice=int(part.argmax())
                if self.verify and self.device=='cuda':
                    if self.memory:
                        saved=self.cpu_memory.get(keys[n]);self.reference.session=saved if saved is not None else self.reference.memory_state(1)
                        distribution,_=self.reference.distribution(states[n],actions[offset:offset+count],advance=True)
                        self.cpu_memory[keys[n]]=self.reference.session;self.reference.session=None
                    else:distribution,_=self.reference.distribution(states[n],actions[offset:offset+count])
                    cpu_choice=int(distribution.logits.argmax())
                    # Distribution logits are normalized; subtract the GPU's
                    # own normalization before measuring round-off only.
                    normalized=part-np.logaddexp.reduce(part)
                    self.max_logit_error=max(self.max_logit_error,float(np.max(np.abs(normalized-distribution.logits.numpy()))))
                    if cpu_choice!=choice:self.corrections+=1;choice=cpu_choice
                choices.append(choice);offset+=count
        self.cpu_seconds+=time.perf_counter()-started;self.decisions+=size
        return choices,[0.]*size,values.tolist()


def versus_choices(batch,learner,opponent):
    """Runner.act arguments for versus games: network 0 (the learner's seat) by `learner`, network 1 by `opponent`,
    each with its own memories (Greedy keys them by (seed, actor))."""
    import numpy as np
    counts=batch['counts'];n=len(counts)
    if not n:return [],[],[]
    starts=np.concatenate(([0],np.cumsum(counts)));choices=[0]*n;values=[0.]*n
    for network,model in ((0,learner),(1,opponent)):
        idx=np.flatnonzero(batch['networks']==network)
        if not len(idx):continue
        part=dict(counts=counts[idx],states=batch['states'][idx],seeds=batch['seeds'][idx],actors=batch['actors'][idx],
                  actions=np.concatenate([batch['actions'][starts[k]:starts[k+1]] for k in idx]))
        c,_,v=model.choices(part)
        for j,k in enumerate(idx):choices[k]=int(c[j]);values[k]=float(v[j])
    return choices,[0.]*n,values


def analyze_trace(game,case):
    """Use the same logical rule clock as the C++ game, not replay wall time.

    The frozen opponent's real search clock is untouched. Python replay is
    serial in this worker; restore the engine module clock even on failure.
    """
    from rl_duel.environment import Game
    engine=sys.modules[Game.__module__];original=engine.time
    engine.time=types.SimpleNamespace(time=lambda:0.)
    try:return _analyze_trace(game,case)
    finally:engine.time=original


def _analyze_trace(game,case):
    """Replay public decisions only for counters; C++ remains the game engine."""
    from rl_duel.environment import DuelEnv
    from rl_duel.tips import Tips,TIERS
    env=DuelEnv(case['seed'],case['hp'],case['seat'],max_decisions=case.get('max_decisions',4000))
    tips=Tips({case['seat']})
    for item in game['trace']:
        tips.observe(env.game);tips.close_turns(env.game)
        if item['type']=='timer':
            if not env.game.stack or env.game.stack[-1]['id']!=item['frame']:raise RuntimeError('Analysis replay frame mismatch')
            env.game.timer(env.game.stack[-1]['deadline']+.001);env.observe_all()
        elif item['type'] in ('action','pass'):
            actor=item['actor'];action=item.get('action') or dict(type='pass')
            pre=tips.before(env.game,actor,env.game.snapshot(actor));row={};start=len(env.trace)
            env.execute(actor,action)
            if actor==case['seat']:
                tips.acted(env.game,actor,row,env.trace[start:],action,pre);tips.spent(env.game,actor,row,env.trace[start:],pre)
        elif item['type']=='guess_rejected':continue
        else:raise RuntimeError('Unsupported analysis replay event: '+item['type'])
    tips.observe(env.game);tips.finish(env.game);tips.close_turns(env.game,final=True)
    for item in game.get('decision_audit',[]):
        if item['advice']:
            tips.counts['advice_decisions']+=1;tips.counts['advice_ignored']+=bool(item['avoided'])
        if item['phase']=='cost':
            tiers=[TIERS.get(base) for base in item['cost_bases']];chosen=tiers[item['cost_choice']]
            if chosen is not None:
                tips.counts['discards']+=1
                tips.counts['discards_too_strong']+=max((t for t in tiers if t is not None),default=chosen)>chosen
    final=game['final_state']
    if env.game.winner!=final['winner'] or [p['hp'] for p in env.game.players]!=[p['hp'] for p in final['players']]:
        raise RuntimeError('Analysis replay terminal result mismatch')
    for i in (0,1):
        for zone in ('hand','front','back','grave','deck'):
            if env.game.players[i][zone]!=final['players'][i][zone]:raise RuntimeError('Analysis replay zone mismatch: '+zone)
    return dict(tips.counts)


def analyze_record(game,case,folder,index):
    """A failed post-game analysis retains its complete private reproduction."""
    from rl_duel.guardian import write
    try:return analyze_trace(game,case)
    except Exception as exc:
        path=folder/f'analysis-failure-{index:03d}.json'
        write(path,dict(case=case,game={k:game.get(k) for k in
            ('result','failure','trace','final_state','decision_audit')},traceback=traceback.format_exc()))
        raise RuntimeError(f'Analysis replay failed: seed={case["seed"]} seat={case["seat"]}; input={path}') from exc


def run(path):
    from rl_duel.guardian import read,write
    job=read(path);folder=path.parent
    os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];os.environ['XZ_ENGINE_BUILD']=job['build']
    sys.path[:0]=[job['rules_dir'],job['build']]
    import torch
    import xz_engine
    from rl_duel import cpu
    from rl_duel.rollout import BASELINE_ADAPTER_VERSION
    from rl_duel.checkpoint import weight_hash
    torch.set_num_threads(1)
    if job['device']=='cuda':
        if not torch.cuda.is_available():raise RuntimeError('CUDA unavailable; formal evaluation will not silently fall back')
        torch.cuda.set_per_process_memory_fraction(job.get('gpu_memory_fraction',.12))
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    diagnostic=bool(job.get('diagnostic'))
    from cpp_eval_client import PROTOCOL,NEURAL_PROTOCOL
    neural=job['protocol']==NEURAL_PROTOCOL
    if job['protocol'] not in (PROTOCOL,NEURAL_PROTOCOL):raise ValueError('Unknown evaluation protocol '+str(job['protocol']))
    if not diagnostic:
        if neural:
            if job['device']!='cuda' or not job.get('verify_cpu') or not job.get('opponent') or job.get('opponent_hp')!=10:raise ValueError('Formal Hell-network protocol requires CUDA/CPU verification, an opponent and HP 10')
        elif job['clock']!='wall' or job['budget']!=4 or job['device']!='cuda' or not job.get('verify_cpu'):raise ValueError('Formal protocol requires wall4/CUDA/CPU verification')
        cpu.raise_priority()
    cases=job['cases'];mode='hellnet' if neural else 'baseline'
    if not cases or len({(c['seed'],c['seat']) for c in cases})!=len(cases):raise ValueError('Empty or duplicate evaluation cases')
    for c in cases:
        if not c.get('evaluation') or c.get('human_position') or c['mode']!=mode:raise ValueError('Only standard-opening evaluation cases allowed')
        if c['checkpoint']!=cases[0]['checkpoint']:raise ValueError('Every case must use the frozen evaluation checkpoint')
    if job.get('checkpoint_sha256') and sha(cases[0]['checkpoint'])!=job['checkpoint_sha256']:raise RuntimeError('Evaluation checkpoint changed')
    model=Greedy(cases[0]['checkpoint'],job['device'],job.get('verify_cpu',True))
    if model.payload['engine_hashes']!={k:v for k,v in xz_engine.RULES_HASHES.items()}:raise RuntimeError('Model and C++ rules differ')
    runner=xz_engine.Runner(job['threads']);runner.record_rows=False;runner.record_trace=True;runner.advice=True
    if neural:
        frozen={'opponent':job['opponent_sha256']}
        if sha(job['opponent'])!=job['opponent_sha256']:raise RuntimeError('Opponent checkpoint changed')
        opponent=Greedy(job['opponent'],job['device'],job.get('verify_cpu',True))
        if opponent.payload['engine_hashes']!={k:v for k,v in xz_engine.RULES_HASHES.items()}:raise RuntimeError('Opponent and C++ rules differ')
    else:
        baseline=PROTO/'baselines/hell_v1_9_1';frozen=read(baseline/'policy-manifest.json')['frozen_hashes']
        if any(sha(baseline/n)!=h for n,h in frozen.items()):raise RuntimeError('Frozen baseline files changed')
        runner.set_hell(read(baseline/'knowledge.json'),job['budget'],job.get('step',.00089),job['clock'])
        opponent=None
    if job.get('virtual_reveal'):
        runner.virtual_reveal=True
    carried=job.get('carried_results',{})
    from cpp_eval_client import validate_result
    for index,digest in carried.items():
        path=folder/f'result-{int(index):03d}.json'
        if sha(path)!=digest:raise RuntimeError('Recovered result checksum changed')
        result=read(path);validate_result(result,cases[int(index)],job['protocol'])
        if result['model_hash']!=model.payload['weight_hash']:raise RuntimeError('Recovered result uses a different model')
    stop=threading.Event();start=time.perf_counter();todo=[(i,c) for i,c in enumerate(cases) if str(i) not in carried];launched={};done=len(carried)
    def stopped():return (folder/'stop.json').exists() or any(Path(p).exists() for p in job.get('stop_files',[]))
    def watch():
        while not stop.wait(.2):
            if stopped():runner.cancel();return
    watcher=threading.Thread(target=watch,daemon=True);watcher.start()
    def launch(count):
        part=todo[:count];del todo[:count]
        if not part:return
        for index,c in part:launched[(c['seed'],c['seat'])]=index
        if neural:  # a versus game: network 1 (the other seat) is the Hell network
            runner.start([c['seed'] for _,c in part],[c['hp'] for _,c in part],[c['seat'] for _,c in part],
                [True]*len(part),0.,4000,[],[job['opponent_hp']]*len(part))
        else:
            runner.start([c['seed'] for _,c in part],[c['hp'] for _,c in part],[c['seat'] for _,c in part],
                [False]*len(part),0.,4000,[True]*len(part),[10]*len(part))
    write(folder/'state.json',dict(status='running',pid=os.getpid(),done=done,total=len(cases),carried=len(carried),started=time.time(),protocol=job['protocol']))
    try:
        launch(min(job['concurrent'],len(todo)))
        while True:
            finished=model.finish(runner.collect())
            if opponent is not None:opponent.finish(finished,opponent=True)
            for game in finished:
                result=game['result'];index=launched.pop((result['seed'],result['learner_seat']));case=cases[index]
                if stopped():write(folder/'state.json',dict(status='cancelled',done=done,total=len(cases)));return
                if game['failure'] or result.get('error') or result.get('unfinished'):
                    write(folder/f'failure-{index}.json',{k:game.get(k) for k in ('result','failure','trace','final_state','failure_observation')})
                    raise RuntimeError('Incomplete/errored C++ evaluation game '+str(result['seed'])+': '+str(game['failure'] or result.get('error')))
                if neural:
                    result.update(mode='hellnet',model_hash=model.payload['weight_hash'],inference_device=job['device'],engine='cpp',
                        start_kind='standard_opening',evaluation_protocol=job['protocol'],formal_budget=not diagnostic,
                        opponent=job['opponent'],opponent_sha256=job['opponent_sha256'],opponent_hash=opponent.payload['weight_hash'],
                        opponent_update=(opponent.payload.get('progress') or {}).get('updates'),opponent_hp=job['opponent_hp'],
                        opponent_policy='argmax',analysis_protocol=ANALYSIS_PROTOCOL)
                else:
                    result.update(mode='baseline',model_hash=model.payload['weight_hash'],inference_device=job['device'],engine='cpp',
                        start_kind='standard_opening',baseline_adapter_version=BASELINE_ADAPTER_VERSION,
                        evaluation_protocol=job['protocol'],baseline_budget=job['budget'],reaction_budget=job['budget']*.4,
                        baseline_clock=job['clock'],formal_budget=not diagnostic,baseline_implementation='cpp-frozen',analysis_protocol=ANALYSIS_PROTOCOL,
                        hell_seconds=game['hell_seconds'],hell_decisions=game['hell_decisions'])
                result['tips']=analyze_record(game,case,folder,index)
                write(folder/f'private-trace-{index:03d}.json',dict(result=result,commands=game['trace'],decision_audit=game.get('decision_audit',[])))
                write(folder/f'result-{index:03d}.json',result);done+=1
                write(folder/'state.json',dict(status='running',done=done,total=len(cases),carried=len(carried),seconds=time.perf_counter()-start,pid=os.getpid()))
                if todo:launch(1)
            if not runner.active():
                if not todo:break
                launch(min(job['concurrent'],len(todo)))
            if opponent is None:runner.act(*model.choices(runner.batch()))
            else:runner.act(*versus_choices(runner.batch(),model,opponent))
        if job.get('checkpoint_sha256') and sha(cases[0]['checkpoint'])!=job['checkpoint_sha256']:raise RuntimeError('Evaluation checkpoint changed while running')
        extra=dict(opponent=job['opponent'],opponent_sha256=job['opponent_sha256'],opponent_hp=job['opponent_hp'],
                   opponent_decisions=opponent.decisions,opponent_cpu_corrections=opponent.corrections,opponent_max_logit_error=opponent.max_logit_error,
                   opponent_gpu_inference_seconds=opponent.gpu_seconds,opponent_cpu_verification_seconds=opponent.cpu_seconds) if neural else {}
        write(folder/'state.json',dict(status='complete',done=done,total=len(cases),carried=len(carried),seconds=time.perf_counter()-start,
            timing_scope='current attempt only; carried outcomes exclude their original compute time',
            gpu_decisions=model.decisions,cpu_corrections=model.corrections,max_logit_error=model.max_logit_error,
            gpu_inference_seconds=model.gpu_seconds,cpu_verification_seconds=model.cpu_seconds,
            protocol=job['protocol'],analysis_protocol=ANALYSIS_PROTOCOL,engine='cpp',device=job['device'],frozen_baseline_hashes=frozen,
            cpp_sha256=sha(next(Path(job['build']).glob('xz_engine*.pyd'))),rules_version=xz_engine.RULES_VERSION,
            rules_hashes=xz_engine.RULES_HASHES,budget=job['budget'],reaction_budget=job['budget']*.4,clock=job['clock'],**extra))
    finally:stop.set();watcher.join(timeout=2)


def main():
    p=argparse.ArgumentParser();p.add_argument('--job',type=Path,required=True);a=p.parse_args()
    from rl_duel.guardian import write
    from rl_duel.locking import RunLock
    try:
        with RunLock(a.job.parent/'worker.lock'):run(a.job)
    except Exception as exc:
        write(a.job.parent/'state.json',dict(status='error',error=repr(exc),traceback=traceback.format_exc(),at=time.time()))
        raise


if __name__=='__main__':main()
