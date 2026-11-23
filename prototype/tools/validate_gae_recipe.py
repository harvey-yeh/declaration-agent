"""Saved-trajectory credit audit and fixed-game 4/8-worker collection comparison."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import copy
import gzip
import hashlib
import json
import multiprocessing
from pathlib import Path
import statistics
import sys
import time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.ppo import advantages
from rl_duel.rollout import episode
from rl_duel.checkpoint import write_json


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--directory',type=Path,required=True);args=parser.parse_args()
    out=args.directory.resolve();destination=out/'credit-and-workers.json'
    if destination.exists():raise RuntimeError('Preserve earlier evidence')
    trajectories=[];trajectory=[]
    with np.load(out/'before-rollout.npz',allow_pickle=False) as data:
        for n in range(len(data['reward'])):
            entry={key:data[key][n].item() for key in ('value','reward','terminal','elapsed')}
            entry['old_advantage']=data['advantage'][n].item();trajectory.append(entry)
            if entry['terminal']:trajectories.append(trajectory);trajectory=[]
    if trajectory:raise RuntimeError('Audit requires completed source trajectories with known terminal bootstrap')
    audit=[];maximum_error=0.
    for original in trajectories:
        legacy=copy.deepcopy(original);advantages(legacy,gamma=.999,lam=.95,clock='engine')
        maximum_error=max(maximum_error,max(abs(a['advantage']-a['old_advantage']) for a in legacy))
        engine_steps=sum(r['elapsed'] for r in original[:-1]);decision_steps=sum(r['elapsed']>0 for r in original[:-1])
        audit.append(dict(rows=len(original),engine_steps=engine_steps,estimated_decision_steps=decision_steps,
                          old_terminal_coefficient=(.999*.95)**engine_steps,
                          decision_lambda95_coefficient=(.999*.95)**decision_steps,
                          decision_lambda99_coefficient=(.999*.99)**decision_steps))
    if maximum_error>1e-10:raise AssertionError('Legacy formula failed to reproduce stored advantages')
    report=dict(legacy_advantage_max_error=maximum_error,trajectories=audit,
                old_decision_counts_are_estimates=True,worker_trials=[],inference_device='cpu',update_device='cuda',
                worker_timing_includes_process_startup=True,worker_timing_is_not_a_strength_comparison=True)
    write_json(destination,report)
    for workers in (4,8):
        cases=[dict(seed=5050000000+2*n,seat=n%2,hp=10,mode='self' if n%2==0 else 'teacher',
                    checkpoint=str(out/'before.pt'),gae_clock='decision',gae_lambda=.99,gamma=.999,
                    inference_device='cpu',max_seconds=180,trace_path=str(out/f'workers-{workers}'/f's{n}.json.gz')) for n in range(8)]
        tick=time.perf_counter()
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            results=list(pool.map(episode,cases))
        elapsed=time.perf_counter()-tick
        if any(item['result']['error'] or item['result']['unfinished'] for item in results):raise AssertionError('Collection error')
        hashes=[]
        for case in cases:
            with gzip.open(case['trace_path'],'rt',encoding='utf-8') as handle:trace=json.load(handle)
            hashes.append(hashlib.sha256(json.dumps(trace['commands'],sort_keys=True).encode()).hexdigest())
        row=dict(workers=workers,games=8,seconds=elapsed,games_per_hour=8/elapsed*3600,command_hashes=hashes,
                 samples=sum(len(r['rows']) for r in results),
                 artificial_selection_rows=sum(row['decision_steps']==0 for r in results for row in r['rows']))
        report['worker_trials'].append(row);write_json(destination,report)
        print(json.dumps({key:value for key,value in row.items() if key!='command_hashes'}),flush=True)
    report['identical_game_commands']=report['worker_trials'][0]['command_hashes']==report['worker_trials'][1]['command_hashes']
    report['passed']=report['identical_game_commands'] and maximum_error<=1e-10
    report['coefficient_medians']={key:statistics.median(r[key] for r in audit) for key in ('engine_steps','estimated_decision_steps','old_terminal_coefficient','decision_lambda95_coefficient','decision_lambda99_coefficient')}
    write_json(destination,report)
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':main()
