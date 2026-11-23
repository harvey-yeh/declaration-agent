"""Differential test of the decision layer: xz_engine.DuelEnv vs rl_duel.environment.DuelEnv.

Same seed, hp, seat and the same seeded random choices; at every decision the actor, options
(meta included), context, encode_state and every action_vector row must be identical (float32 bits).
Usage: python -X utf8 diff_decision.py <prototype dir> <rules dir> [games] [first seed]"""
import os
import random
import sys
import time
from pathlib import Path

proto,rules=sys.argv[1:3];games=int(sys.argv[3]) if len(sys.argv)>3 else 20;first=int(sys.argv[4]) if len(sys.argv)>4 else 7300001
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
import numpy as np
import xz_engine
from rl_duel.environment import DuelEnv
from diff_engine import difference,normalize


class Divergence(Exception):pass


def compare(step,obs,mine,env):
    if mine is None:raise Divergence(f'step {step}: c++ episode ended, python actor {obs.actor}')
    if obs.actor!=mine['actor']:raise Divergence(f'step {step}: actor {obs.actor} != {mine["actor"]}')
    for name,a,b in (('options',obs.options,mine['options']),('context',obs.context,mine['context'])):
        found=difference(normalize(a),normalize(b),name)
        if found:raise Divergence(f'step {step}: {found}')
    if not np.array_equal(obs.state.view(np.uint32),mine['state'].view(np.uint32)):
        bad=np.flatnonzero(obs.state!=mine['state'])
        raise Divergence(f'step {step}: state differs at {bad[:8].tolist()} py={obs.state[bad[:4]].tolist()} c++={mine["state"][bad[:4]].tolist()}')
    if obs.actions.shape!=mine['actions'].shape or not np.array_equal(obs.actions.view(np.uint32),mine['actions'].view(np.uint32)):
        rows,cols=np.nonzero(obs.actions!=mine['actions']) if obs.actions.shape==mine['actions'].shape else ([],[])
        raise Divergence(f'step {step}: actions {obs.actions.shape} vs {mine["actions"].shape} first cells {list(zip(rows[:4],cols[:4]))}')


def play(seed,hp,seat,stats):
    env=DuelEnv(seed,hp,seat,max_decisions=1200);cpp=xz_engine.DuelEnv(seed,hp,seat,1200)
    policy=random.Random(seed*17+seat);step=0;timing=[0.,0.]
    t=time.perf_counter();obs=env.observation();timing[0]+=time.perf_counter()-t
    t=time.perf_counter();mine=cpp.observation();timing[1]+=time.perf_counter()-t
    while obs is not None:
        try:compare(step,obs,mine,env)
        except Divergence:
            if any('截落天機' in line for line in env.game.log):return None,step,timing  # DJ set order (random in python itself)
            raise
        index=policy.randrange(len(obs.options))
        t=time.perf_counter();obs=env.step(index,obs);timing[0]+=time.perf_counter()-t
        t=time.perf_counter();mine=cpp.step(index);timing[1]+=time.perf_counter()-t
        step+=1
    if mine is not None:raise Divergence(f'step {step}: python episode ended, c++ continues')
    found=difference(normalize(env.result()),normalize(cpp.result()),'result')
    if found:raise Divergence(found)
    return env.result(),step,timing


def main():
    failures=0;unordered=0;steps=0;py_seconds=0.;cpp_seconds=0.;started=time.time()
    for n in range(games):
        seed=first+2*n;hp=(10,9,8,7,6,5)[n%6];seat=n%2
        try:
            result,count,timing=play(seed,hp,seat,{})
            steps+=count;py_seconds+=timing[0];cpp_seconds+=timing[1]
            if result is None:unordered+=1;print(f'set  seed={seed} stopped at step {count}: DJ grave order',flush=True)
            else:print(f'ok   seed={seed} decisions={count} winner={result["winner"]} py={timing[0]:.1f}s c++={timing[1]:.2f}s',flush=True)
        except Divergence as exc:
            failures+=1;print(f'DIFF seed={seed} hp={hp} seat={seat} {exc}',flush=True)
    print(f'games={games} failures={failures} unordered={unordered} decisions={steps} python={py_seconds:.0f}s c++={cpp_seconds:.1f}s '
          f'speedup={py_seconds/max(cpp_seconds,1e-9):.1f}x minutes={(time.time()-started)/60:.1f}')
    sys.exit(1 if failures else 0)


if __name__=='__main__':main()
