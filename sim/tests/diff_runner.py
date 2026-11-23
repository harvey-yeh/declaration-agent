"""Parity of training rows: xz_engine.Runner vs rl_duel.rollout.episode (self-play, greedy policy, CPU net).

Both sides run the same checkpoint greedily, one decision at a time; every row's state, candidates,
choice, logp, value, potential, version and decision_steps, and the game result, must match.
Usage: python -X utf8 diff_runner.py <prototype dir> <rules dir> <checkpoint> [games] [first seed] [opponent hp]
(opponent hp: the other seat's starting HP, default 10; XZ_ENGINE_BUILD selects the build folder)"""
import os
import sys
from pathlib import Path

proto,rules,checkpoint=sys.argv[1:4];games=int(sys.argv[4]) if len(sys.argv)>4 else 4;first=int(sys.argv[5]) if len(sys.argv)>5 else 7900001
opponent_hp=int(sys.argv[6]) if len(sys.argv)>6 else 10
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
import numpy as np
import torch
import xz_engine
from rl_duel.checkpoint import load
from rl_duel.rollout import episode

torch.set_num_threads(1)
model,_=load(checkpoint,strict_engine=False);model.eval()


def cpp_game(seed,hp,seat):
    runner=xz_engine.Runner(1);runner.start([seed],[hp],[seat],[False],.05,4000,opponent_hps=[opponent_hp])
    while runner.active():
        batch=runner.batch();offset=0;choices=[];logps=[];values=[]
        for n,count in enumerate(batch['counts']):
            actions=batch['actions'][offset:offset+count];offset+=count
            with torch.no_grad():
                distribution,value=model.distribution(batch['states'][n],actions)
                index=distribution.logits.argmax()
                choices.append(int(index));logps.append(float(distribution.log_prob(index)));values.append(float(value))
        runner.act(choices,logps,values)
    return runner.collect()[0]


def main():
    failures=0;rows_checked=0;global worst;worst=[0.]
    for n in range(games):
        seed=first+2*n;hp=(10,8,6,5)[n%4];seat=n%2
        py=episode(dict(seed=seed,seat=seat,hp=hp,mode='self',checkpoint=checkpoint,deterministic=True,shaping=.05,max_decisions=4000,opponent_hp=opponent_hp))
        cpp=cpp_game(seed,hp,seat);problems=[]
        for key in ('winner','learner_win','turns','decisions','engine_actions','hp','truncated','error','opponent_start_hp'):
            if py['result'][key]!=cpp['result'][key]:problems.append(f'result.{key} {py["result"][key]} != {cpp["result"][key]}')
        for actor in (0,1):
            mine=[r for r in py['rows'] if r is not None and r.get('_actor',None) is None]  # rows are actor-0 trajectory then actor-1
        # rollout.episode concatenates the trajectories of learning actors in set order {0,1}
        offset=0
        for actor in sorted(cpp['seats']):
            seat_rows=cpp['seats'][actor];count=len(seat_rows['choices']);py_rows=py['rows'][offset:offset+count];offset+=count
            if len(py_rows)!=count:problems.append(f'actor {actor}: {len(py_rows)} python rows vs {count}');continue
            cand=0
            for j,row in enumerate(py_rows):
                k=seat_rows['counts'][j]
                checks=[('state',np.array_equal(row['state'],seat_rows['states'][j])),('actions',np.array_equal(row['actions'],seat_rows['actions'][cand:cand+k])),
                        ('choice',row['choice']==seat_rows['choices'][j]),('logp',abs(row['logp']-seat_rows['logps'][j])<1e-5),
                        ('value',abs(row['value']-seat_rows['values'][j])<1e-5),('potential',abs(row['potential']-seat_rows['potentials'][j])<=1e-12),
                        ('version',row['version']==seat_rows['versions'][j]),('decision_steps',row['decision_steps']==seat_rows['decision_steps'][j])]
                cand+=k;bad=[name for name,ok in checks if not ok]
                if bad:problems.append(f'actor {actor} row {j}: {bad}');break
                rows_checked+=1;worst[0]=max(worst[0],abs(row['potential']-seat_rows['potentials'][j]))
        if offset!=len(py['rows']):problems.append(f'{len(py["rows"])} python rows vs {offset}')
        if problems:failures+=1;print(f'DIFF seed={seed}',problems[:4],flush=True)
        else:print(f'ok   seed={seed} rows={offset} winner={cpp["result"]["winner"]} guess_rejected={cpp["guess_rejected"]}',flush=True)
    print(f'games={games} failures={failures} rows={rows_checked} worst_potential_gap={worst[0]:.3g}')
    sys.exit(1 if failures else 0)


if __name__=='__main__':main()
