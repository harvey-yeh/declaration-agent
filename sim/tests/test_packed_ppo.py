"""Equivalence checks for the 2026-11-07 speed changes (CPU, float32):
1. CardNet padded (scaled_dot_product_attention) candidate attention == the original gather attention.
2. PPO.update_packed == PPO.update on the same rows, model, Adam state and torch RNG (all row weights 1).
3. Row weights: a batch whose rows all weigh 2 equals the unweighted batch (weights are normalised to mean 1).
Usage: python -X utf8 test_packed_ppo.py <rules dir> <checkpoint> [build dir]"""
import copy
import importlib.util
import os
from pathlib import Path
import sys

rules, checkpoint = sys.argv[1:3]
build = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).resolve().parents[1] / 'build'
os.environ['XUANZHAN_RULES_DIR'] = rules
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'prototype'))
spec = importlib.util.spec_from_file_location('xz_engine', next(build.glob('xz_engine*.pyd')))
xz_engine = importlib.util.module_from_spec(spec); spec.loader.exec_module(xz_engine)
import numpy as np
import torch
from rl_duel.checkpoint import load
from rl_duel.ppo import PPO, packed

torch.set_num_threads(8)
model, _ = load(checkpoint, strict_engine=False); model.eval()

# Real decisions from a few C++ games (greedy), with log-probabilities from the model itself.
runner = xz_engine.Runner(4); runner.start([9_200_000_001 + 2 * n for n in range(6)], [10] * 6, [n % 2 for n in range(6)], [False] * 6, .05, 4000)
rows = []
with torch.no_grad():
    while runner.active():
        batch = runner.batch(); counts = batch['counts']; offset = 0; choices = []; logps = []; values = []
        owners = torch.repeat_interleave(torch.arange(len(counts)), torch.as_tensor(counts, dtype=torch.long))
        logits, value = model(torch.as_tensor(batch['states']), torch.as_tensor(batch['actions']), owners)
        for n, count in enumerate(counts):
            part = torch.log_softmax(logits[offset:offset + count], 0); k = int(part.argmax())
            rows.append(dict(state=batch['states'][n].copy(), actions=batch['actions'][offset:offset + count].copy(), choice=k, logp=float(part[k])))
            choices.append(k); logps.append(float(part[k])); values.append(float(value[n])); offset += count
        runner.act(choices, logps, values)
rng = np.random.default_rng(7)
for row in rows: row['advantage'] = float(rng.normal()); row['return'] = float(np.clip(rng.normal(0, .6), -1, 1))
rows = rows[:3000]
print(f'{len(rows)} rows, mean candidates {np.mean([len(r["actions"]) for r in rows]):.1f}, max {max(len(r["actions"]) for r in rows)}')

# 1. attention equivalence: one padded group, and groups by candidate count (with the largest decisions included)
big = sorted(range(len(rows)), key=lambda i: -len(rows[i]['actions']))[:3]
sample = [rows[i] for i in big] + rows[:509]
with torch.no_grad():
    states = torch.as_tensor(np.stack([r['state'] for r in sample])); actions = torch.as_tensor(np.concatenate([r['actions'] for r in sample]))
    counts = np.asarray([len(r['actions']) for r in sample]); owners = torch.repeat_interleave(torch.arange(len(sample)), torch.as_tensor(counts))
    model.attention_impl = 'gather'; g_logits, g_value = model(states, actions, owners)
    model.attention_impl = 'sdpa'; s_logits, s_value = model(states, actions, owners)
    b_logits, b_value = model(states, actions, owners, counts=counts)
print(f'candidates per decision in the sample: max {counts.max()}, groups {np.unique(np.searchsorted(model.BUCKETS, counts)).tolist()}')
for name, (logits, value) in (('padded', (s_logits, s_value)), ('grouped', (b_logits, b_value))):
    d_logit = float((g_logits - logits).abs().max()); d_value = float((g_value - value).abs().max())
    print(f'attention {name}: max |d logit| {d_logit:.2e}, max |d value| {d_value:.2e}')
    assert d_logit < 1e-4 and d_value < 1e-4, f'{name} attention differs from gather attention'


def run(method, weight=None, sgd=True):
    net = copy.deepcopy(model).train(); ppo = PPO(net, lr=2e-4, clip=.2, entropy=.02, value_weight=.5, epochs=2, minibatch=256, dual_clip=3., max_grad_norm=1.)
    ppo.value_epochs = 1
    # SGD keeps parameter differences proportional to gradient differences; Adam normalises near-zero gradients to
    # full-size steps, so float rounding noise alone moves such weights by up to lr per step.
    if sgd: ppo.optimizer = torch.optim.SGD(net.parameters(), lr=1e-2)
    batch = [dict(r, weight=weight) if weight is not None else dict(r) for r in rows]
    torch.manual_seed(11)
    stats = getattr(ppo, method)(batch)
    return net, stats


ref_net, ref = run('update')
new_net, new = run('update_packed')
diff = max(float((a - b).abs().max()) for a, b in zip(ref_net.parameters(), new_net.parameters()))
print('update      ', {k: round(ref[k], 5) for k in ('policy_loss', 'value_loss', 'entropy', 'approx_kl', 'clip_fraction', 'gradient_norm', 'value_refit_loss')})
print('update_packed', {k: round(new[k], 5) for k in ('policy_loss', 'value_loss', 'entropy', 'approx_kl', 'clip_fraction', 'gradient_norm', 'value_refit_loss')})
print(f'parameters after one update: max |difference| {diff:.2e}')
assert diff < 1e-4, 'update_packed diverges from update'
for k in ('policy_loss', 'value_loss', 'entropy', 'approx_kl', 'gradient_norm', 'value_refit_loss'):
    assert abs(ref[k] - new[k]) < 1e-3 * max(1, abs(ref[k])), k
adam_ref, _ = run('update', sgd=False); adam_new, _ = run('update_packed', sgd=False)
print('with Adam (lr 2e-4, 20 steps): max |difference|', f'{max(float((a - b).abs().max()) for a, b in zip(adam_ref.parameters(), adam_new.parameters())):.2e}')
dec_net = copy.deepcopy(model).train(); ppo = PPO(dec_net, lr=2e-4, clip=.2, entropy=.02, value_weight=.5, epochs=2, minibatch=256, dual_clip=3., max_grad_norm=1.)
ppo.value_epochs = 1; ppo.optimizer = torch.optim.SGD(dec_net.parameters(), lr=1e-2); torch.manual_seed(11)
dec = ppo.update_packed([dict(r) for r in rows], decoupled=True)
diff3 = max(float((a - b).abs().max()) for a, b in zip(new_net.parameters(), dec_net.parameters()))
print(f'decoupled with no sampling lag: lag_kl {dec["lag_kl"]:.2e}, importance mean {dec["importance_mean"]:.6f}; parameters vs plain: max |difference| {diff3:.2e}')
assert dec['lag_kl'] < 1e-6 and diff3 < 1e-5
two_net, _ = run('update_packed', weight=2.)
diff2 = max(float((a - b).abs().max()) for a, b in zip(new_net.parameters(), two_net.parameters()))
print(f'all weights 2 vs no weights: max |difference| {diff2:.2e}')
assert diff2 < 1e-6
print('OK')
