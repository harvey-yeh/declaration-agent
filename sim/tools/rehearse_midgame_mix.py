"""Exercise a 90/10 start-state mix with a frozen policy and fresh sampled actions, zero optimizer steps."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
os.environ.setdefault('OMP_NUM_THREADS','1');os.environ.setdefault('MKL_NUM_THREADS','1')
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path.insert(0,str(PROTO));sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(SIM/'build_midgame'))  # the build must match the pool's rules
import numpy as np
import torch
import xz_engine
from rl_duel.midgame_pool import MidgamePool
from rl_duel.checkpoint import load
from rl_duel.ppo import candidate_probabilities


def main():
    p=argparse.ArgumentParser();p.add_argument('--pool',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--games',type=int,default=20);a=p.parse_args()
    if a.output.exists():raise ValueError('Keep rehearsal results immutable')
    torch.set_num_threads(1);net,payload=load(a.checkpoint);net.eval();pool=MidgamePool(a.pool)
    route=pool.route(a.games,.1,908117);runner=xz_engine.Runner(1);runner.opponent_states=True
    seeds=[7_600_000_000+i for i in range(a.games)];normal=[i for i in range(a.games) if i not in route]
    runner.start([seeds[i] for i in normal],[8]*len(normal),[i%2 for i in normal],[True]*len(normal),.05,4000)
    keys=sorted(route);runner.start_positions([route[i] for i in keys],[seeds[i] for i in keys],[route[i]['actor'] for i in keys])
    rng=np.random.default_rng(22371);finished=[];decisions=0;started=time.time()
    while runner.active():
        batch=runner.batch();rows=[];offset=0
        for i,count in enumerate(batch['counts']):
            n=int(count);rows.append(dict(state=batch['states'][i],actions=batch['actions'][offset:offset+n],choice=0));offset+=n
        with torch.no_grad():probs=candidate_probabilities(net,rows).cpu().numpy()
        choices=[];logs=[];offset=0
        for row in rows:
            n=len(row['actions']);pr=probs[offset:offset+n].astype(np.float64);pr/=pr.sum()
            choice=int(rng.choice(n,p=pr));choices.append(choice);logs.append(float(np.log(max(float(probs[offset+choice]),1e-38))));offset+=n
        runner.act(choices,logs,[0.]*len(choices));decisions+=len(choices);done=runner.collect()
        for g in done:
            r=g['result'];i=seeds.index(r['seed']);r['start_kind']='midgame' if i in route else 'standard';r['failure']=g['failure']
            r['source_group']=route[i]['source_group'] if i in route else None
            r['rows']=sum(len(v['choices']) for v in g['seats'].values());finished.append(r)
            print(json.dumps({k:r[k] for k in ('seed','start_kind','winner','error','failure','rows')},ensure_ascii=False),flush=True)
    # The final act can finish every slot before the next loop condition.
    for g in runner.collect():raise AssertionError('Unharvested rehearsal game')
    if len(finished)!=a.games or any(r['error'] or r['failure'] or r['unfinished'] for r in finished):raise AssertionError('Rehearsal game failed or did not finish')
    report=dict(protocol='midgame-mix-rehearsal-v1',update=payload['progress']['updates'],weight_hash=payload['weight_hash'],
                games=len(finished),midgame_games=sum(r['start_kind']=='midgame' for r in finished),share=.1,decisions=decisions,
                optimizer_steps=0,forced_actions=0,human_actions_inserted=0,seconds=round(time.time()-started,2),
                affects_main_training=False,changes_curriculum=False,results=finished)
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='results'},ensure_ascii=False))


if __name__=='__main__':main()
