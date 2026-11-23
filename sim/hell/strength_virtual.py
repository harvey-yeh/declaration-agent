"""Strength of the virtual-clock old Hell (the C++ port's reference) against a checkpoint, on the ruler seeds.

Same games as tools/diag_hell_gap.py (rl_duel.rollout.episode, evaluation mode, argmax moves, 10 v 10 HP), but every
worker's f191_hell_ai reads a VirtualClock (each read advances `step` seconds), so the Hell's search budget is a
number of clock reads and does not depend on CPU load. Compare with the real-clock result for the same checkpoint
(P0: policy-000600 won 64/96 against the real 0.5 s Hell).
Usage (CPU venv): python -X utf8 hell/strength_virtual.py <rules dir> <checkpoint> <step> [budget] [workers] [seeds]"""
from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RULER_SEED = 3_000_000_001


def install(rules, step):
    os.environ['XUANZHAN_RULES_DIR'] = rules
    sys.path.insert(0, str(HERE))
    import reference as ref
    ref.install_clock(ref.VirtualClock(step))


def play(case):
    from rl_duel.rollout import episode
    return episode(case)['result']


def main():
    rules, checkpoint, step = sys.argv[1], sys.argv[2], float(sys.argv[3])
    budget = float(sys.argv[4]) if len(sys.argv) > 4 else .5; workers = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    seeds = int(sys.argv[6]) if len(sys.argv) > 6 else 48
    os.environ['XUANZHAN_RULES_DIR'] = rules
    cases = [dict(seed=RULER_SEED + 2 * n, seat=seat, hp=10, mode='baseline', checkpoint=checkpoint, baseline_budget=budget, evaluation=True,
                  deterministic=True, shaping=0, gae_clock='decision', gae_lambda=.99, gamma=.999, max_decisions=4000, inference_device='cpu')
             for n in range(seeds) for seat in (0, 1)]
    results = []
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context('spawn'), initializer=install, initargs=(rules, step)) as pool:
        for n, result in enumerate(pool.map(play, cases)):
            results.append({k: result.get(k) for k in ('seed', 'learner_seat', 'learner_win', 'error', 'seconds', 'decisions')})
            if (n + 1) % 12 == 0: print(f'{n + 1}/{len(cases)}: {sum(r["learner_win"] for r in results)} wins', flush=True)
    wins = sum(r['learner_win'] for r in results)
    out = dict(checkpoint=checkpoint, step=step, budget=budget, games=len(results), wins=wins, errors=sum(bool(r['error']) for r in results),
               mean_seconds=sum(r['seconds'] for r in results) / len(results), results=results)
    (HERE / f'strength-virtual-{Path(checkpoint).stem}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'results'}), flush=True)


if __name__ == '__main__':
    main()
