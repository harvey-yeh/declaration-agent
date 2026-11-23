"""Hell-gap diagnostic (P0, 2026-11-07).

Why: training games (sampled moves, old Hell at 0.5 s) win about 38 %, formal validations
(argmax moves, old Hell at 4 s) about 58 %. This plays one checkpoint on the fixed ruler seeds
(48 seeds x both seats, 10 v 10 HP) in four arms to separate the two causes:

    G4   argmax, Hell 4 s   (= the ruler; repeated to measure how reproducible a 4 s game is)
    G0.5 argmax, Hell 0.5 s
    S0.5 sampled, Hell 0.5 s (= training games)
    S4   sampled, Hell 4 s

Games run in evaluation mode (rl_duel.rollout.episode, no training rows, standard openings).
While the trainer runs a formal evaluation (status.json pending_validation) no new game starts,
so formal validations never share the CPU with this tool. Results are appended to
runs/<run>/diagnostics/hell-gap-u<update>.json after every game; a rerun resumes.

Run with the CPU-only venv (smaller worker memory):
  <repo>\\prototype\\.rl-venv\\Scripts\\python.exe -X utf8 tools\\diag_hell_gap.py --update 600
"""
import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import json
import math
import multiprocessing
import os
from pathlib import Path
import sys
import time

SIM = Path(__file__).resolve().parents[1]
PROTO = SIM.parent / 'prototype'
sys.path.insert(0, str(PROTO))
os.environ['PYTHONPATH'] = str(PROTO) + os.pathsep + os.environ.get('PYTHONPATH', '')

RULER_SEED = 3_000_000_001  # train_ygo.RULER_SEED
ARMS = {'G4': (True, 4.0), 'G0.5': (True, .5), 'S0.5': (False, .5), 'S4': (False, 4.0)}


def now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def wilson(wins, games, z=1.96):
    if not games:
        return [0., 0.]
    p = wins / games
    centre = (p + z * z / (2 * games)) / (1 + z * z / games)
    half = z * math.sqrt(p * (1 - p) / games + z * z / (4 * games * games)) / (1 + z * z / games)
    return [round(centre - half, 4), round(centre + half, 4)]


def formal_evaluation_running(run):
    try:
        status = json.loads((run / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return True  # being rewritten: assume busy, look again shortly
    return bool(status.get('pending_validation'))


def summary(record):
    out = {}
    for arm in record['arms']:
        games = [g for g in record['games'] if g['arm'] == arm]
        wins = sum(bool(g['learner_win']) for g in games)
        out[arm] = dict(games=len(games), wins=wins, win_rate=round(wins / len(games), 4) if games else None,
                        wilson95=wilson(wins, len(games)), errors=sum(bool(g.get('error')) for g in games),
                        unfinished=sum(bool(g.get('unfinished')) for g in games),
                        mean_seconds=round(sum(g.get('seconds', 0) for g in games) / len(games), 1) if games else None)
    return out


def paired(record, run, update):
    """G4 against the trainer's own ruler of the same checkpoint: same seeds, seats and budget."""
    path = run / 'validations' / f'ruler-u{update:06d}.json'
    if not path.exists():
        return None
    ruler = {(g['seed'], g['learner_seat']): bool(g['learner_win']) for g in json.loads(path.read_text(encoding='utf-8'))['games']}
    mine = {(g['seed'], g['learner_seat']): bool(g['learner_win']) for g in record['games'] if g['arm'] == 'G4'}
    keys = sorted(set(ruler) & set(mine))
    return dict(games=len(keys), same=sum(ruler[k] == mine[k] for k in keys),
                ruler_only=sum(ruler[k] and not mine[k] for k in keys), rerun_only=sum(mine[k] and not ruler[k] for k in keys))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--run', default='ygo03')
    parser.add_argument('--update', type=int, required=True, help='Checkpoint checkpoints/policy-<update>.pt')
    parser.add_argument('--arms', default='G0.5,S0.5,S4,G4')
    parser.add_argument('--seeds', type=int, default=48)
    parser.add_argument('--workers', type=int, default=3)
    parser.add_argument('--no-yield', action='store_true', help='Also run during formal evaluations (not recommended)')
    args = parser.parse_args()
    run = SIM / 'runs' / args.run
    status = json.loads((run / 'status.json').read_text(encoding='utf-8'))
    os.environ['XUANZHAN_RULES_DIR'] = status['rules']['directory']  # the rules copy the trainer's workers import
    from rl_duel.rollout import episode

    policy = run / 'checkpoints' / f'policy-{args.update:06d}.pt'
    if not policy.exists():
        raise SystemExit(f'missing {policy}')
    arms = [a for a in args.arms.split(',') if a]
    unknown = [a for a in arms if a not in ARMS]
    if unknown:
        raise SystemExit(f'unknown arms {unknown}; choose from {list(ARMS)}')
    out = run / 'diagnostics' / f'hell-gap-u{args.update:06d}.json'
    out.parent.mkdir(exist_ok=True)
    if out.exists():
        record = json.loads(out.read_text(encoding='utf-8'))
        record['arms'] = list(dict.fromkeys(record['arms'] + arms))
    else:
        record = dict(tool='sim/tools/diag_hell_gap.py', run=args.run, update=args.update, checkpoint=str(policy),
                      rules=status['rules'], arms=arms, seed_start=RULER_SEED, seeds=args.seeds, hp=10,
                      started=now(), games=[])
    done = {(g['arm'], g['seed'], g['learner_seat']) for g in record['games']}
    # Interleave arms seed by seed, so a partial run is still balanced.
    todo = [(arm, RULER_SEED + 2 * n, seat) for n in range(args.seeds) for seat in (0, 1) for arm in arms
            if (arm, RULER_SEED + 2 * n, seat) not in done]

    def case(arm, seed, seat):
        deterministic, budget = ARMS[arm]
        return dict(seed=seed, seat=seat, hp=10, mode='baseline', checkpoint=str(policy), baseline_budget=budget,
                    evaluation=True, deterministic=deterministic, shaping=0, gae_clock='decision', gae_lambda=.99,
                    gamma=.999, max_decisions=4000, inference_device='cpu')

    def write():
        record['summary'] = summary(record)
        record['g4_vs_ruler'] = paired(record, run, args.update)
        record['updated'] = now()
        temp = out.with_suffix('.tmp')
        temp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
        temp.replace(out)

    print(f'[{now()}] {len(todo)} games to play ({len(done)} already recorded) -> {out}', flush=True)
    waited = False
    with ProcessPoolExecutor(max_workers=args.workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        inflight = {}
        while todo or inflight:
            busy = not args.no_yield and formal_evaluation_running(run)
            if busy and not waited:
                print(f'[{now()}] formal evaluation running: waiting', flush=True)
            waited = busy
            while not busy and todo and len(inflight) < args.workers:
                item = todo.pop(0)
                inflight[pool.submit(episode, case(*item))] = item
            if not inflight:
                time.sleep(15)
                continue
            finished, _ = wait(list(inflight), timeout=15, return_when=FIRST_COMPLETED)
            for future in finished:
                arm, seed, seat = inflight.pop(future)
                try:
                    result = future.result()['result']
                except Exception as exc:  # recorded, never silently dropped
                    result = dict(seed=seed, learner_seat=seat, learner_win=False, unfinished=True, error='worker: ' + repr(exc)[:300])
                keep = {k: result.get(k) for k in ('seed', 'learner_seat', 'learner_win', 'winner', 'unfinished', 'truncated', 'error',
                                                   'turns', 'decisions', 'hp', 'seconds')}
                record['games'].append(dict(keep, arm=arm))
                write()
            if finished:
                s = record['summary']
                print(f'[{now()}] ' + '  '.join(f'{a} {s[a]["wins"]}/{s[a]["games"]}' for a in record['arms'] if a in s), flush=True)
    record['finished'] = now()
    write()
    print(json.dumps(dict(summary=record['summary'], g4_vs_ruler=record['g4_vs_ruler']), ensure_ascii=False, indent=1), flush=True)


if __name__ == '__main__':
    main()
