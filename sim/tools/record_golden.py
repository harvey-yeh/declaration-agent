"""Golden traces from the authoritative Python stack, for step-by-step comparison with the C++ port.

Each game: DuelEnv(seed, hp, seat) driven by a seeded uniform-random policy over the legal options.
At every decision it stores the actor, context, the full option list (meta included), both
players' snapshots, encode_state and action_vector outputs (float32, base64) and the choice.

Usage: python -X utf8 record_golden.py <prototype dir> <rules dir> <out dir> [games] [first seed]"""
import base64
import gzip
import json
import os
import random
import sys
from pathlib import Path

proto,rules,out=sys.argv[1:4];games=int(sys.argv[4]) if len(sys.argv)>4 else 50;first=int(sys.argv[5]) if len(sys.argv)>5 else 7000001
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
import numpy as np
from rules_identity import rule_hashes
from rl_duel.environment import DuelEnv

pack=lambda array:base64.b64encode(np.ascontiguousarray(array,dtype=np.float32).tobytes()).decode()


def plain(value):
    return json.loads(json.dumps(value,ensure_ascii=False,default=lambda o:sorted(o) if isinstance(o,set) else str(o)))


def record(seed,hp,seat):
    env=DuelEnv(seed,hp,seat,max_decisions=1500);policy=random.Random(seed*7+seat);steps=[]
    obs=env.observation()
    while obs is not None:
        index=policy.randrange(len(obs.options))
        steps.append(dict(actor=obs.actor,context=plain(obs.context),options=plain(obs.options),
                          snapshots=[plain(env.game.snapshot(0)),plain(env.game.snapshot(1))],
                          state=pack(obs.state),actions=pack(obs.actions),choice=index,version=env.game.version))
        obs=env.step(index,obs)
    return dict(seed=seed,hp=hp,seat=seat,result=plain(env.result()),trace=plain(env.trace),steps=steps)


def main():
    folder=Path(out);folder.mkdir(parents=True,exist_ok=True)
    meta=dict(rules=rule_hashes(rules),games=games,first_seed=first,policy='uniform random, Random(seed*7+seat)')
    (folder/'meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    for n in range(games):
        seed=first+2*n;hp=(10,9,8,7,6,5)[n%6];seat=n%2
        game=record(seed,hp,seat)
        with gzip.open(folder/f'game-{seed}.json.gz','wt',encoding='utf-8') as handle:json.dump(game,handle,ensure_ascii=False)
        print(seed,len(game['steps']),game['result']['winner'],game['result']['error'],flush=True)


if __name__=='__main__':main()
