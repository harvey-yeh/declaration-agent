"""PPO update speed on real rows (2026-11-07; run with the GPU otherwise idle).

Plays a batch of C++ self-play games with the checkpoint (sampled moves, as in training), turns them into rows
(ygo_trainer.game_rows), then times one update from the same weights for each variant:
classic PPO.update (fp32), update_packed fp32, update_packed bf16, and bf16 with fewer, larger minibatches.
Also reports how far bf16 moves the log-probabilities PPO's ratio is built from.
Usage: python -X utf8 tools/bench_ppo.py <checkpoint> [games] [threads]"""
import copy
import json
import os
from pathlib import Path
import sys
import time

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
import numpy as np
import torch
import ygo_trainer as yt
from rl_duel.checkpoint import load
from rl_duel.ppo import PPO, PackedRows, segment_log_softmax

checkpoint = sys.argv[1]; games = int(sys.argv[2]) if len(sys.argv) > 2 else 256; threads = int(sys.argv[3]) if len(sys.argv) > 3 else 12
device = torch.device('cuda')
model, payload = load(checkpoint, strict_engine=False); model.to(device).eval()

# --- rows from real games
started = time.time(); runner = xz = yt.xz_engine.Runner(threads)
seeds = [8_300_000_001 + 2 * n for n in range(games)]
runner.start(seeds[:192], [10] * 192, [n % 2 for n in range(192)], [False] * 192, .05, 4000); launched = 192; finished = []
while runner.active():
    runner.act(*yt.infer_batch(runner.batch(), [model, model]))
    done = runner.collect()
    if done:
        finished.extend(done); take = seeds[launched:launched + len(done)]
        if take: runner.start(take, [10] * len(take), [n % 2 for n in range(len(take))], [False] * len(take), .05, 4000); launched += len(take)
rows = [r for g in finished if not g['failure'] for r in yt.game_rows(g, model)]
print(f'{len(finished)} games, {len(rows)} rows in {time.time() - started:.1f}s; mean candidates {np.mean([len(r["actions"]) for r in rows]):.2f}', flush=True)

# --- bf16 effect on the log-probabilities of the sampled moves
batch = PackedRows(rows[:4096]); diffs = []
with torch.no_grad():
    for start in range(0, batch.n, 256):
        mb = batch.minibatch(np.arange(start, min(batch.n, start + 256)), device); size = mb['size']
        logits, _ = model(mb['states'], mb['actions'], mb['owners'], counts=mb['counts'])
        with torch.autocast('cuda', dtype=torch.bfloat16): low, _ = model(mb['states'], mb['actions'], mb['owners'], counts=mb['counts'])
        a = segment_log_softmax(logits, mb['owners'], size)[mb['selected']]; b = segment_log_softmax(low, mb['owners'], size)[mb['selected']]
        diffs.append((a - b).abs().cpu().numpy())
diffs = np.concatenate(diffs)
print(f'bf16 vs fp32 |d log p| of sampled moves: mean {diffs.mean():.4f}, p99 {np.percentile(diffs, 99):.4f}, max {diffs.max():.4f}', flush=True)

# --- update timings, each from the same weights and Adam state
results = []
def bench(name, method, amp=None, epochs=2, minibatch=256):
    net = copy.deepcopy(model).train(); ppo = PPO(net, lr=2e-4, clip=.2, entropy=.02, value_weight=.5, epochs=epochs, minibatch=minibatch, dual_clip=3., max_grad_norm=1.)
    ppo.value_epochs = 1; work = [dict(r) for r in rows]
    torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats(); torch.manual_seed(5); start = time.perf_counter()
    stats = ppo.update(work) if method == 'update' else ppo.update_packed(work, amp=amp)
    torch.cuda.synchronize(); seconds = time.perf_counter() - start
    item = dict(variant=name, seconds=round(seconds, 2), per_1k_rows=round(1000 * seconds / len(rows), 3), peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2),
                steps=stats['optimizer_steps'], kl=round(stats['approx_kl'], 4), clip=round(stats['clip_fraction'], 3), value_loss=round(stats['value_loss'], 4))
    results.append(item); print(json.dumps(item), flush=True)
    del net, ppo; torch.cuda.empty_cache()

bench('classic fp32 2x256', 'update')
bench('packed fp32 2x256', 'update_packed')
bench('packed bf16 2x256', 'update_packed', 'bf16')
bench('packed bf16 2x512', 'update_packed', 'bf16', 2, 512)
bench('packed bf16 1x512', 'update_packed', 'bf16', 1, 512)
bench('packed bf16 1x1024', 'update_packed', 'bf16', 1, 1024)
(SIM / 'tools' / 'bench_ppo.json').write_text(json.dumps(dict(checkpoint=checkpoint, rows=len(rows), bf16_logp=dict(mean=float(diffs.mean()), p99=float(np.percentile(diffs, 99)), max=float(diffs.max())),
                                                              results=results), indent=1), encoding='utf-8')
