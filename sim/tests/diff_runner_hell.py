"""Runner "hell" games (2026-11-07): a C++ Runner game against the C++ old Hell must give the same learner rows and
result as rl_duel.rollout.episode against the Python Hell (both Hells on the same virtual clock, ordered observe;
see hell/reference.py), with the same greedy CPU network on the learner seat.
Usage: python -X utf8 tests/diff_runner_hell.py <rules dir> <checkpoint> [games] [first seed] [build dir]"""
import importlib.util
import os
from pathlib import Path
import sys

rules, checkpoint = sys.argv[1:3]; games = int(sys.argv[3]) if len(sys.argv) > 3 else 4; first = int(sys.argv[4]) if len(sys.argv) > 4 else 7_700_000_001
build = Path(sys.argv[5]) if len(sys.argv) > 5 else Path(__file__).resolve().parents[1] / 'build_next'
BUDGET = .5; STEP = .00089
os.environ['XUANZHAN_RULES_DIR'] = rules
SIM = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(SIM / 'hell'))
spec = importlib.util.spec_from_file_location('xz_engine', next(build.glob('xz_engine*.pyd')))
xz = importlib.util.module_from_spec(spec); spec.loader.exec_module(xz)
import numpy as np
import torch
import reference as ref
from rl_duel.checkpoint import load
from rl_duel.rollout import episode

torch.set_num_threads(4)
ref.install_ordered_observe()
model, _ = load(checkpoint, strict_engine=False); model.eval()


def cpp_game(seed, hp, seat):
    runner = xz.Runner(1); runner.set_hell(ref.knowledge(), BUDGET, STEP)
    runner.start([seed], [hp], [seat], [False], .05, 4000, [True])
    while runner.active():
        batch = runner.batch(); offset = 0; choices = []; logps = []; values = []
        for n, count in enumerate(batch['counts']):
            actions = batch['actions'][offset:offset + count]; offset += count
            with torch.no_grad():
                distribution, value = model.distribution(batch['states'][n], actions); index = distribution.logits.argmax()
                choices.append(int(index)); logps.append(float(distribution.log_prob(index))); values.append(float(value))
        runner.act(choices, logps, values)
    return runner.collect()[0]


failures = 0; rows_checked = 0
for n in range(games):
    seed = first + 2 * n; hp = (10, 8, 6, 5)[n % 4]; seat = n % 2
    ref.install_clock(ref.VirtualClock(STEP))
    py = episode(dict(seed=seed, seat=seat, hp=hp, mode='baseline', checkpoint=checkpoint, baseline_budget=BUDGET, deterministic=True,
                      shaping=.05, max_decisions=4000, inference_device='cpu', max_seconds=10**9))
    cpp = cpp_game(seed, hp, seat); problems = []
    for key in ('winner', 'learner_win', 'turns', 'decisions', 'engine_actions', 'hp', 'truncated', 'error'):
        if py['result'][key] != cpp['result'][key]: problems.append(f'result.{key} {py["result"][key]} != {cpp["result"][key]}')
    seat_rows = cpp['seats'][seat]; count = len(seat_rows['choices']); py_rows = py['rows']
    if len(py_rows) != count: problems.append(f'{len(py_rows)} python rows vs {count}')
    cand = 0
    for j, row in enumerate(py_rows[:count]):
        k = seat_rows['counts'][j]
        checks = [('state', np.array_equal(row['state'], seat_rows['states'][j])), ('actions', np.array_equal(row['actions'], seat_rows['actions'][cand:cand + k])),
                  ('choice', row['choice'] == seat_rows['choices'][j]), ('logp', abs(row['logp'] - seat_rows['logps'][j]) < 1e-5),
                  ('value', abs(row['value'] - seat_rows['values'][j]) < 1e-5), ('potential', abs(row['potential'] - seat_rows['potentials'][j]) <= 1e-12),
                  ('version', row['version'] == seat_rows['versions'][j]), ('decision_steps', row['decision_steps'] == seat_rows['decision_steps'][j])]
        cand += k; bad = [name for name, ok in checks if not ok]
        if bad: problems.append(f'row {j}: {bad}'); break
        rows_checked += 1
    if problems: failures += 1; print(f'DIFF seed={seed} seat={seat} hp={hp}', problems[:4], flush=True)
    else: print(f'ok   seed={seed} seat={seat} hp={hp} rows={count} hell_decisions={cpp["hell_decisions"]} winner={cpp["result"]["winner"]} '
                f'hell_seconds={cpp["hell_seconds"]:.2f}', flush=True)
print(f'games={games} failures={failures} rows={rows_checked}')
sys.exit(1 if failures else 0)
