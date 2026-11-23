"""Runner.collect() drops collected slots (2026-11-07, for the asynchronous trainer). Games collected while other
games are still live must not disturb them: every game played in a busy runner (collected as it finishes, new games
launched in its place) must give the same rows as the same game played alone.

Usage: python -X utf8 test_runner_compaction.py <rules dir> <checkpoint> [build dir] [games]"""
import importlib.util
import os
from pathlib import Path
import sys

rules, checkpoint = sys.argv[1:3]
build = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).resolve().parents[1] / 'build'
total = int(sys.argv[4]) if len(sys.argv) > 4 else 16
os.environ['XUANZHAN_RULES_DIR'] = rules
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'prototype'))
spec = importlib.util.spec_from_file_location('xz_engine', next(build.glob('xz_engine*.pyd')))
xz_engine = importlib.util.module_from_spec(spec); spec.loader.exec_module(xz_engine); sys.modules['xz_engine'] = xz_engine
import numpy as np
import torch
from rl_duel.checkpoint import load

torch.set_num_threads(4)
model, _ = load(checkpoint, strict_engine=False); model.eval()


@torch.no_grad()
def greedy(batch):
    counts = batch['counts']; owners = torch.repeat_interleave(torch.arange(len(counts)), torch.as_tensor(counts, dtype=torch.long))
    logits, values = model(torch.as_tensor(batch['states']), torch.as_tensor(batch['actions']), owners, max_count=int(counts.max()))
    choices = []; logps = []; offset = 0
    for count in counts:
        part = torch.log_softmax(logits[offset:offset + count], 0); k = int(part.argmax()); choices.append(k); logps.append(float(part[k])); offset += count
    return choices, logps, values.tolist()


class key:
    """Game identity: result, every seat's choices, states and candidates bit for bit; log-probabilities within 1e-4
    (a batch of several decisions rounds differently from a batch of one)."""
    def __init__(self, game):
        self.result = (game['result']['winner'], game['result']['decisions'], tuple(game['result']['hp']))
        self.seats = {a: (s['choices'].copy(), s['states'].copy(), s['actions'].copy(), s['logps'].copy()) for a, s in game['seats'].items()}
    def __eq__(self, other):
        if not isinstance(other, key) or self.result != other.result or self.seats.keys() != other.seats.keys(): return False
        for a, (c, s, x, l) in self.seats.items():
            c2, s2, x2, l2 = other.seats[a]
            if not (np.array_equal(c, c2) and np.array_equal(s, s2) and np.array_equal(x, x2) and np.allclose(l, l2, atol=1e-4)): return False
        return True
    def __getitem__(self, item): return list(self.result)[item]


seeds = [9_100_000_001 + 2 * n for n in range(total)]
specs = {s: (10, n % 2, n % 3 == 0) for n, s in enumerate(seeds)}  # hp, seat, versus (network 1 = same model here)

alone = {}
for s in seeds:
    hp, seat, versus = specs[s]; r = xz_engine.Runner(2); r.start([s], [hp], [seat], [versus], .05, 4000)
    while r.active(): r.act(*greedy(r.batch()))
    (game,) = r.collect(); alone[s] = key(game)

if os.environ.get('XZ_TEST_TOGETHER'):
    # Control: all games in one runner from the start, collected only at the end (no slot is dropped mid-run).
    runner = xz_engine.Runner(4)
    runner.start(seeds, [specs[s][0] for s in seeds], [specs[s][1] for s in seeds], [specs[s][2] for s in seeds], .05, 4000)
    while runner.active(): runner.act(*greedy(runner.batch()))
    together = {g['result']['seed']: key(g) for g in runner.collect()}
    bad = [s for s in seeds if together[s] != alone[s]]
    print(f'together: {len(bad)} of {len(seeds)} differ from alone')
    for s in bad[:3]:
        a, b = alone[s], together[s]
        print(' seed', s, 'alone winner/decisions', a[:2], 'together', b[:2])
    raise SystemExit(0)

busy = {}; runner = xz_engine.Runner(4); queue = list(seeds); width = 5; peak = 0
def launch(count):
    take = [queue.pop(0) for _ in range(min(count, len(queue)))]
    if take: runner.start(take, [specs[s][0] for s in take], [specs[s][1] for s in take], [specs[s][2] for s in take], .05, 4000)
    return take
launched = launch(width); seed_of = {}
while runner.active() or queue:
    if runner.active(): runner.act(*greedy(runner.batch()))
    peak = max(peak, runner.size())
    for game in runner.collect():
        busy[game['result']['seed']] = key(game)
    if runner.size() < width: launch(width - runner.size())
mismatch = [s for s in seeds if busy.get(s) != alone[s]]
print(f'{len(seeds)} games, busy runner peak {peak} slots, final size {runner.size()}; mismatches: {len(mismatch)}')
if mismatch or runner.size() != 0: raise SystemExit(f'FAILED: {mismatch[:5]}')
print('OK')
