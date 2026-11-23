"""Replay one diff_engine game up to a step and print a card's raw dict on both engines.
Usage: python -X utf8 probe_card.py <prototype> <rules> <seed> <hp> <seat> <step> <uid>..."""
import os
import random
import sys
from pathlib import Path
proto,rules,seed,hp,seat,stop=sys.argv[1:7];uids=sys.argv[7:];seed,hp,seat,stop=int(seed),int(hp),int(seat),int(stop)
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'build'))
import xz_engine
from rl_duel.environment import DuelEnv

env=DuelEnv(seed,hp,seat,max_decisions=1200)
cpp=xz_engine.Game(seed);cpp.add_player('A','rl-simulation-a');cpp.add_player('B','rl-simulation-b');cpp.set_hp(seat,hp);cpp.set_hp(1-seat,10)
policy=random.Random(seed*13+seat);applied=0


def sync():
    global applied
    for entry in env.trace[applied:]:
        if entry['type']=='timer':cpp.resolve_top()
        elif entry['type']=='action':cpp.transact(entry['actor'],entry['action'])
    applied=len(env.trace)


def show(label):
    print('==',label)
    for uid in uids:
        print('  py ',uid,{k:v for k,v in env.game.cards.get(uid,{}).items() if k!='lineage'})
        try:print('  c++',uid,{k:v for k,v in cpp.card(uid).items() if k!='lineage'})
        except Exception as exc:print('  c++',uid,'missing',exc)


obs=env.observation();sync();step=0
while obs is not None and step<stop:
    index=policy.randrange(len(obs.options));obs=env.step(index,obs);step+=1;sync()
    if step>=stop-3:show(f'after step {step}: {env.trace[-1]}')
for i in (0,1):
    for zone in ('front','grave','hand'):
        print(f'  p{i} {zone:5s} py ',[(u,env.game.cards[u]['base']) for u in env.game.players[i][zone]][-6:])
        print(f'  p{i} {zone:5s} c++',[(u,cpp.card(u)['base']) for u in cpp.zone(i,zone)][-6:])
