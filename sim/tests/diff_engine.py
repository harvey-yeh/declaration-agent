"""Differential test: the C++ engine must track the authoritative Python engine command by command.

Python's DuelEnv plays seeded random games; every engine command it issues (timer resolution,
action, rejected action) is replayed on xz_engine.Game. After each command both players'
snapshots must match (wall-clock fields aside), and at each root decision every card control of
the deciding player must match.
Usage: python -X utf8 diff_engine.py <prototype dir> <rules dir> [games] [first seed]"""
import os
import random
import sys
import time
from pathlib import Path

proto,rules=sys.argv[1:3];games=int(sys.argv[3]) if len(sys.argv)>3 else 20;first=int(sys.argv[4]) if len(sys.argv)>4 else 7100001
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
import xz_engine
from card_controls import controls as py_controls
from engine import RuleError
from rl_duel.environment import DuelEnv

CLOCK=('deadline','server_time','remaining','grave_reveal_until')


def normalize(value):
    if isinstance(value,dict):return {k:normalize(v) for k,v in value.items() if k not in CLOCK}
    if isinstance(value,(list,tuple)):return [normalize(v) for v in value]
    return value


def difference(a,b,path='$'):
    if isinstance(a,dict) and isinstance(b,dict):
        for key in list(a)+[k for k in b if k not in a]:
            if key not in a or key not in b:return f'{path}.{key}: missing on {"python" if key not in a else "c++"} side'
            found=difference(a[key],b[key],f'{path}.{key}')
            if found:return found
        return None
    if isinstance(a,list) and isinstance(b,list):
        if len(a)!=len(b):return f'{path}: length {len(a)} != {len(b)} :: {a!r} vs {b!r}'[:600]
        for n,(x,y) in enumerate(zip(a,b)):
            found=difference(x,y,f'{path}[{n}]')
            if found:return found
        return None
    if a!=b or type(a) is bool and type(b) is not bool and b is not None:
        return f'{path}: {a!r} != {b!r}'[:600]
    return None


class Divergence(Exception):pass


class Unordered(Exception):
    """Same cards, different grave order: engine.py moves a DJ lineage (a Python set) in hash order,
    which PYTHONHASHSEED randomises per process; the reference itself has no fixed order there."""


def check_snapshots(env,cpp,where):
    for viewer in (0,1):
        mine=normalize(env.game.snapshot(viewer));theirs=normalize(cpp.snapshot(viewer))
        found=difference(mine,theirs)
        if found:
            graves=lambda s:[sorted(c['id'] for c in p['grave'] or []) for p in s['players']]
            if '.grave[' in found and graves(mine)==graves(theirs) and any('截落天機' in line for line in env.game.log[-12:]):
                raise Unordered(f'{where}: {found}')
            raise Divergence(f'{where}: snapshot({viewer}) {found}')


def check_controls(env,cpp,actor,where):
    person=env.game.players[actor]
    for uid in person['hand']+person['front']+person['back']:
        mine=py_controls(env.game,actor,uid);theirs=cpp.controls(actor,uid)
        for key in ('actions','cost_count','cost_cards'):
            found=difference(normalize(mine[key]),normalize(theirs[key]),f'controls({uid}).{key}')
            if found:raise Divergence(f'{where}: {found}')


def play(seed,hp,seat,stats):
    env=DuelEnv(seed,hp,seat,max_decisions=1200)
    cpp=xz_engine.Game(seed);cpp.add_player('A','rl-simulation-a');cpp.add_player('B','rl-simulation-b')
    cpp.set_hp(seat,hp);cpp.set_hp(1-seat,10)
    policy=random.Random(seed*13+seat);applied=0;step=0
    check_snapshots(env,cpp,'start')

    def sync():
        nonlocal applied
        for entry in env.trace[applied:]:
            kind=entry['type'];stats[kind]=stats.get(kind,0)+1
            if kind=='timer':
                top=cpp.stack[-1]['id'] if cpp.stack else None
                if top!=entry['frame']:raise Divergence(f'step {step}: timer on {entry["frame"]} but c++ top is {top}')
                cpp.resolve_top()
            elif kind=='action':
                started=time.perf_counter()
                try:cpp.transact(entry['actor'],entry['action'])
                except Exception as exc:raise Divergence(f'step {step}: c++ rejected {entry["action"]}: {exc}')
                stats['cpp_seconds']=stats.get('cpp_seconds',0)+time.perf_counter()-started
            elif kind=='rejected':
                try:cpp.transact(entry['actor'],entry['action'])
                except Exception:pass
                else:raise Divergence(f'step {step}: c++ accepted an action python rejected: {entry}')
        if len(env.trace)>applied:
            last=env.trace[-1]
            check_snapshots(env,cpp,f'step {step} after {len(env.trace)-applied} commands, last {last["type"]} {last.get("action") or last.get("frame")}')
        applied=len(env.trace)

    try:
        obs=env.observation();sync()
        while obs is not None:
            if obs.context['phase']=='root':check_controls(env,cpp,obs.actor,f'step {step}')
            index=policy.randrange(len(obs.options))
            obs=env.step(index,obs);step+=1;sync()
    except Divergence as exc:
        exc.trace=env.trace[-10:];exc.log=env.game.log[-12:];raise
    return env.result(),step


def main():
    stats={};started=time.time();failures=0
    for n in range(games):
        seed=first+2*n;hp=(10,9,8,7,6,5)[n%6];seat=n%2
        try:
            result,steps=play(seed,hp,seat,stats)
            print(f'ok   seed={seed} steps={steps} winner={result["winner"]} error={result["error"]}',flush=True)
        except Unordered as exc:
            stats['unordered_games']=stats.get('unordered_games',0)+1
            print(f'set  seed={seed} DJ grave order (random in Python itself), stopped: {exc}',flush=True)
        except Divergence as exc:
            failures+=1;print(f'DIFF seed={seed} {exc}',flush=True)
            if os.environ.get('DIFF_VERBOSE'):
                for entry in exc.trace:print('   trace',entry)
                for line in exc.log:print('   py log',line)
    print(f'games={games} failures={failures} commands={ {k:v for k,v in stats.items() if k!="cpp_seconds"} } minutes={(time.time()-started)/60:.1f}')
    sys.exit(1 if failures else 0)


if __name__=='__main__':main()
