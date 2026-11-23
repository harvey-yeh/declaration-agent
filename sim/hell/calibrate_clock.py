"""How many clock reads does the frozen Hell's search make per second of real search? (2026-11-07)

Plays games of a checkpoint (sampled moves, as in training) against the Python Hell at a real-time budget, counting
f191_hell_ai's perf_counter calls per search. The result sets the virtual clock step of the C++ port:
step = real seconds / clock reads, so a virtual budget of `budget` seconds allows about as many reads as the real
Hell makes in that time. Writes sim/hell/calibration.json.
Usage (CPU venv): python -X utf8 hell/calibrate_clock.py <rules dir> <checkpoint> [games] [budget] [first seed]"""
import json
import os
from pathlib import Path
import statistics as st
import sys
import time

rules, checkpoint = sys.argv[1:3]
games = int(sys.argv[3]) if len(sys.argv) > 3 else 6; budget = float(sys.argv[4]) if len(sys.argv) > 4 else .5
first = int(sys.argv[5]) if len(sys.argv) > 5 else 7_300_000_001
os.environ['XUANZHAN_RULES_DIR'] = rules
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference as ref
import torch
from rl_duel.checkpoint import load

torch.set_num_threads(1)
model, _ = load(checkpoint); model.eval()
clock = ref.CountingClock(); ref.install_clock(clock)
_, hell = ref.baseline_modules()
original = hell.search; records = []


def timed(bot, g, v):
    ticks, started = clock.ticks, time.perf_counter()
    out = original(bot, g, v)
    stats = getattr(bot, 'search_stats', {}) or {}
    records.append(dict(ticks=clock.ticks - ticks, seconds=time.perf_counter() - started, reaction=bool(v['stack']),
                        nodes=stats.get('nodes'), depth=stats.get('depth'), budget=min(bot.profile['search_seconds'], bot.profile.get('reaction_seconds', 1.3)) if v['stack'] else bot.profile['search_seconds']))
    return out


hell.search = timed
results = []
for n in range(games):
    seed = first + 2 * n; seat = n % 2; torch.manual_seed(seed * 2 + seat)
    result, actions = ref.play(seed, seat, 10, lambda obs: model.act(obs)[0], budget)
    results.append(dict(seed=seed, seat=seat, learner_win=result['learner_win'], hell_actions=len(actions)))
    print(f'game {n + 1}/{games}: seed {seed} learner_win {result["learner_win"]} hell actions {len(actions)} searches so far {len(records)}', flush=True)
total_ticks = sum(r['ticks'] for r in records); total_seconds = sum(r['seconds'] for r in records)
bounded = [r for r in records if r['seconds'] >= .8 * r['budget']]
summary = dict(budget=budget, games=games, searches=len(records), ticks_per_second=total_ticks / total_seconds,
               step=total_seconds / total_ticks, median_ticks=st.median(r['ticks'] for r in records),
               median_seconds=st.median(r['seconds'] for r in records), bounded_share=len(bounded) / len(records),
               bounded_ticks_median=st.median(r['ticks'] for r in bounded) if bounded else None,
               reaction_share=sum(r['reaction'] for r in records) / len(records), results=results)
print(json.dumps({k: v for k, v in summary.items() if k != 'results'}, indent=1), flush=True)
(Path(__file__).resolve().parent / 'calibration.json').write_text(json.dumps(dict(summary, searches_detail=records), indent=1), encoding='utf-8')
