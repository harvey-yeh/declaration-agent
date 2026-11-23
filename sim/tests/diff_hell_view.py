"""Old-Hell port, view functions (2026-11-07): the C++ HellBot and the frozen Python Opponent must agree on every
position of real games: candidates (all limits the Hell uses), assess (score or exception class), project, position,
choose_prompt, cost_cards, action_token, action_adjustment, reserve_value, and the memory after observe().
Positions come from Python DuelEnv games with seeded random moves; both seats' views are checked.
Usage: python -X utf8 tests/diff_hell_view.py <rules dir> [games] [first seed] [build dir]"""
import importlib.util
import os
from pathlib import Path
import random
import sys

rules = sys.argv[1]; games = int(sys.argv[2]) if len(sys.argv) > 2 else 6; first = int(sys.argv[3]) if len(sys.argv) > 3 else 7_400_000_001
build = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(__file__).resolve().parents[1] / 'build_next'
os.environ['XUANZHAN_RULES_DIR'] = rules
SIM = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(SIM / 'hell'))
spec = importlib.util.spec_from_file_location('xz_engine', next(build.glob('xz_engine*.pyd')))
xz = importlib.util.module_from_spec(spec); spec.loader.exec_module(xz)
import reference as ref
from rl_duel.environment import DuelEnv
cls, hell = ref.baseline_modules(); ref.install_ordered_observe()
import f191_combo_book as book

LIMITS = (120, 70, 90, 100, 160, 200, 320)
checked = dict(views=0, candidates=0, assess=0, prompts=0, observe=0)
problems = []


def outcome(fn):
    try: return ('ok', fn())
    except (KeyError, ValueError, TypeError, IndexError) as exc: return ('error', type(exc).__name__)


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= 1e-9 * max(1, abs(a), abs(b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def report(what, seed, step, py_value, cpp_value):
    problems.append((what, seed, step))
    if len(problems) <= 12: print(f'MISMATCH {what} seed {seed} step {step}:\n  python {str(py_value)[:400]}\n  c++    {str(cpp_value)[:400]}', flush=True)


knowledge = ref.knowledge()
for n in range(games):
    seed = first + 2 * n; rng = random.Random(seed); env = DuelEnv(seed, 10, n % 2, max_decisions=600)
    bots = {i: ref.make_bot(1 - i, seed, .5) for i in (0, 1)}          # python bot playing seat i
    cbots = {i: xz.HellBot(knowledge, f'paired-seed-{seed}', i, seed * 2 + i, .5) for i in (0, 1)}
    obs = env.observation(); step = 0
    while obs is not None and step < 400:
        for i in (0, 1):
            view = env.game.snapshot(i); view['known_materials'] = {}
            bots[i].observe(view); cbots[i].observe(view); checked['observe'] += 1
            if not same(bots[i].memory, cbots[i].memory): report('memory', seed, step, bots[i].memory, cbots[i].memory)
            checked['views'] += 1
            for limit in LIMITS:
                p = outcome(lambda: bots[i].candidates(view, limit=limit)); c = outcome(lambda: cbots[i].candidates(view, limit))
                checked['candidates'] += 1
                if not same(p, c): report(f'candidates[{limit}]', seed, step, p, c); break
            for who in (i, 1 - i):
                p = book.reserve_value(view, who); c = xz.hell_reserve_value(view, who)
                if not same(p, c): report('reserve_value', seed, step, p, c)
            p = outcome(lambda: bots[i].position(view)); c = outcome(lambda: cbots[i].position(view))
            if not same(p, c): report('position', seed, step, p, c)
            if view.get('prompt') and view['prompt'].get('actor') == i:
                p = outcome(lambda: bots[i].choose_prompt(view)); c = outcome(lambda: cbots[i].choose_prompt(view)); checked['prompts'] += 1
                if not same(p, c): report('choose_prompt', seed, step, p, c)
            candidates = outcome(lambda: bots[i].candidates(view, limit=320))
            if candidates[0] == 'ok':
                for a in candidates[1]:
                    p = outcome(lambda: bots[i].assess(view, a)[0]); c = outcome(lambda: cbots[i].assess(view, a)); checked['assess'] += 1
                    if not same(p, c): report(f'assess {a}', seed, step, p, c); break
                    p = outcome(lambda: bots[i].project(view, a)); c = outcome(lambda: cbots[i].project(view, a))
                    if not same(p, c): report(f'project {a}', seed, step, p, c); break
                    p = book.action_token(view, a); c = xz.hell_action_token(view, a)
                    if not same(p, c): report(f'action_token {a}', seed, step, p, c); break
                    p = outcome(lambda: book.action_adjustment(view, a)); c = outcome(lambda: xz.hell_action_adjustment(view, a))
                    if not same(p, c): report(f'action_adjustment {a}', seed, step, p, c); break
            own = view['players'][i]
            for c in own['hand'][:3]:
                for k in (1, 2):
                    p = bots[i].cost_cards(own, c['id'], k); q = cbots[i].cost_cards(own, c['id'], k)
                    if not same(p, q): report('cost_cards', seed, step, p, q)
        obs = env.step(rng.randrange(len(obs.options)), obs); step += 1
    print(f'game {n + 1}/{games} seed {seed}: {step} steps; totals {checked}; mismatches {len(problems)}', flush=True)
print('OK' if not problems else f'FAILED: {len(problems)} mismatches')
sys.exit(1 if problems else 0)
