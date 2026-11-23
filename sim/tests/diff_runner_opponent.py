"""Parity of the training-only critic input (2026-11-07): Runner.opponent_states vs the Python engine.

For every learning row the C++ runner (opponent_states=True) also records the other player's own view at that
decision, encode_state(snapshot(other) + known_materials, memories[other], no context) -- what the cut-off
bootstrap encodes for an end position. This replays self-play games greedily in the Python DuelEnv and checks,
row by row, the state (as tests/diff_runner.py) and the opponent state, bit for bit. It also checks that rows are
unchanged with opponent_states=False (no 'opp_states' key, same states).
Usage: python -X utf8 diff_runner_opponent.py <prototype dir> <rules dir> <checkpoint> [games] [first seed]
XZ_ENGINE_BUILD selects the build folder (default sim/build)."""
import copy
import os
import sys
from pathlib import Path

proto,rules,checkpoint=sys.argv[1:4];games=int(sys.argv[4]) if len(sys.argv)>4 else 6;first=int(sys.argv[5]) if len(sys.argv)>5 else 7910001
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
import numpy as np
import torch
import xz_engine
from rl_duel.checkpoint import load
from rl_duel.environment import DuelEnv
from rl_duel.features import encode_state

torch.set_num_threads(1)
model,_=load(checkpoint,strict_engine=False);model.eval()


def greedy(state,actions):
    with torch.no_grad():
        distribution,value=model.distribution(state,actions);index=distribution.logits.argmax()
        return int(index),float(distribution.log_prob(index)),float(value)


def cpp_game(seed,hp,seat,opponent):
    runner=xz_engine.Runner(1);runner.opponent_states=opponent;runner.start([seed],[hp],[seat],[False],.05,4000)
    while runner.active():
        batch=runner.batch();offset=0;choices=[];logps=[];values=[]
        for n,count in enumerate(batch['counts']):
            c,l,v=greedy(batch['states'][n],batch['actions'][offset:offset+count]);offset+=count
            choices.append(c);logps.append(l);values.append(v)
        runner.act(choices,logps,values)
    return runner.collect()[0]


def python_game(seed,hp,seat):
    """Rows per actor: (state, opponent state), up to the first rejected blind guess (C++ then plays a fallback)."""
    env=DuelEnv(seed,hp,seat,4000);obs=env.observation();rows={0:[],1:[]}
    while obs is not None:
        other=1-obs.actor
        view=env.game.snapshot(other);view['known_materials']=copy.deepcopy(env.memories[other].fusion_materials)
        rows[obs.actor].append((obs.state,encode_state(view,env.memories[other])))
        index,_,_=greedy(obs.state,obs.actions);obs=env.step(index,obs)
        if env.error and env.error.startswith('rejected_action'):return rows,True
    return rows,False


def main():
    failures=0;checked=0;cut=0
    for n in range(games):
        seed=first+2*n;hp=(10,8,6,5)[n%4];seat=n%2
        plain=cpp_game(seed,hp,seat,False);cpp=cpp_game(seed,hp,seat,True);py,guess=python_game(seed,hp,seat);cut+=guess;problems=[]
        for actor in sorted(cpp['seats']):
            a=cpp['seats'][actor];b=plain['seats'][actor]
            if 'opp_states' in b:problems.append('opp_states present without opponent_states')
            if not np.array_equal(a['states'],b['states']):problems.append(f'actor {actor}: states changed by opponent_states')
            if 'opp_states' not in a:problems.append(f'actor {actor}: no opp_states');continue
            ref=py[actor];count=len(a['choices']) if not guess else min(len(a['choices']),len(ref))
            if not guess and len(ref)!=count:problems.append(f'actor {actor}: {len(ref)} python rows vs {count}');continue
            for j in range(count):
                state,opp=ref[j]
                if not np.array_equal(state,a['states'][j]):problems.append(f'actor {actor} row {j}: state');break
                if not np.array_equal(opp,a['opp_states'][j]):
                    diff=np.flatnonzero(opp!=a['opp_states'][j]);problems.append(f'actor {actor} row {j}: opp_state differs at {diff[:8].tolist()}');break
                if np.array_equal(opp,a['states'][j]):problems.append(f'actor {actor} row {j}: opp_state equals own state');break
                checked+=1
        if problems:failures+=1;print(f'DIFF seed={seed}',problems[:4],flush=True)
        else:print(f'ok   seed={seed} hp={hp} rows={sum(len(s["choices"]) for s in cpp["seats"].values())}{" (compared up to a rejected guess)" if guess else ""}',flush=True)
    print(f'games={games} failures={failures} rows_checked={checked} cut_at_guess={cut}')
    sys.exit(1 if failures else 0)


if __name__=='__main__':main()
