"""DJ 截落天機 lineage: the C++ engine must knock down exactly the cards engine.py does (2026-11-25).

engine.py collects the derived cards with
    lineage.update(u for u,c in self.cards.items() if set(c.get('lineage',[]))&lineage)
CPython adds every yielded card to the set before the generator tests the next one, so a card whose lineage
names a card added earlier in the same pass (card creation order) is knocked down too. The C++ port tested
every card against the set as it was before the pass. validation-0315 (u14040, seed 5000630033 seat 0) hit it:
Hell drew 4, the model chained DJ, Hell chained S2 paying two of the new cards and took S4 (c4) back; Python
then also knocked down c98, whose lineage was ['c4'] from an earlier turn, C++ kept it and Hell summoned it.

The game commands of a preserved reproduction (analysis-failure-*.json, C++ trace) are replayed on DuelEnv and
on an xz_engine.Game of the same seed; after every command both players' snapshots must agree, up to the first
command the reference itself rejects (where the old C++ game had already parted).

  set XZ_ENGINE_BUILD=<repo>\\sim\\build_<folder>
  python -X utf8 tests/test_dj_lineage_parity.py <analysis-failure json> [...]
Default input: the validation-0315 reproduction. Exit 0 when every file agrees up to its end or its first
Python rejection and that rejection is also rejected by C++.
"""
import json
import os
from pathlib import Path
import sys
import types

SIM = Path(__file__).resolve().parents[1]; PROTO = SIM.parent / 'prototype'
DEFAULT = SIM / 'runs/ygo04-rules1120/cpp_evaluations/validation-0315/1795590020454407200/analysis-failure-032.json'


def setup(job):
    rules = os.environ.get('XUANZHAN_RULES_DIR') or job['rules_dir']
    os.environ['XUANZHAN_RULES_DIR'] = rules
    build = os.environ.get('XZ_ENGINE_BUILD') or job['build']
    sys.path[:0] = [rules, build, str(PROTO), str(SIM / 'tests')]
    return rules, build


CLOCK = ('deadline', 'server_time', 'remaining', 'grave_reveal_until')  # as tests/diff_engine.py (it parses argv on import)


class Divergence(Exception): pass


def normalize(value):
    if isinstance(value, dict): return {k: normalize(v) for k, v in value.items() if k not in CLOCK}
    if isinstance(value, (list, tuple)): return [normalize(v) for v in value]
    return value


def difference(a, b, path='$'):
    if isinstance(a, dict) and isinstance(b, dict):
        for key in list(a) + [k for k in b if k not in a]:
            if key not in a or key not in b: return f'{path}.{key}: missing on {"python" if key not in a else "c++"} side'
            found = difference(a[key], b[key], f'{path}.{key}')
            if found: return found
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b): return f'{path}: length {len(a)} != {len(b)} :: {a!r} vs {b!r}'[:600]
        for n, (x, y) in enumerate(zip(a, b)):
            found = difference(x, y, f'{path}[{n}]')
            if found: return found
        return None
    if a != b or type(a) is bool and type(b) is not bool and b is not None: return f'{path}: {a!r} != {b!r}'[:600]
    return None


def check_snapshots(env, cpp, where):
    for viewer in (0, 1):
        found = difference(normalize(env.game.snapshot(viewer)), normalize(cpp.snapshot(viewer)))
        if found: raise Divergence(f'{where}: snapshot({viewer}) {found}')


def check(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    case, trace = data['case'], data['game']['trace']
    import xz_engine
    from rl_duel.environment import DuelEnv, Game
    engine = sys.modules[Game.__module__]; engine.time = types.SimpleNamespace(time=lambda: 0.)
    env = DuelEnv(case['seed'], case['hp'], case['seat'], max_decisions=case.get('max_decisions', 4000))
    cpp = xz_engine.Game(case['seed']); cpp.add_player('A', 'rl-simulation-a'); cpp.add_player('B', 'rl-simulation-b')
    cpp.set_hp(case['seat'], case['hp']); cpp.set_hp(1 - case['seat'], 10)
    check_snapshots(env, cpp, 'start'); dj = 0
    for n, item in enumerate(trace):
        if item['type'] == 'guess_rejected': continue
        if item['type'] == 'timer':
            if not env.game.stack or env.game.stack[-1]['id'] != item['frame']:
                return f'{path}: step {n}: reference stack top differs from the trace (trace parted earlier)', False
            top = cpp.stack[-1]['id'] if cpp.stack else None
            if top != item['frame']: return f'{path}: step {n}: timer {item["frame"]} but C++ top {top}', False
            dj += any(f['id'] == item['frame'] and f.get('kind') == 'play' and env.game.cards.get(f.get('card'), {}).get('base') == 'DJ'
                      for f in env.game.stack)
            env.game.timer(env.game.stack[-1]['deadline'] + .001); env.observe_all(); cpp.resolve_top()
        elif item['type'] == 'pass': continue  # a declined response window: environment bookkeeping, no engine command
        else:
            try: env.execute(item['actor'], item['action'])
            except engine.RuleError as exc:
                try: cpp.transact(item['actor'], item['action'])
                except Exception: return f'{path}: agree through step {n - 1}; both reject step {n} ({exc}); DJ resolutions {dj}', True
                return f'{path}: step {n}: Python rejects ({exc}) but C++ accepts', False
            cpp.transact(item['actor'], item['action'])
        try: check_snapshots(env, cpp, f'step {n} {item}')
        except Divergence as exc: return f'{path}: {exc}', False
    return f'{path}: agree through all {len(trace)} commands; DJ resolutions {dj}', True


def main(paths):
    paths = paths or [str(DEFAULT)]
    job = json.loads((Path(paths[0]).parent / 'job.json').read_text(encoding='utf-8'))
    rules, build = setup(job); print('rules', rules, 'build', build, flush=True)
    ok = True
    for p in paths:
        line, good = check(p); print(('ok   ' if good else 'FAIL ') + line, flush=True); ok = ok and good
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__': main(sys.argv[1:])
