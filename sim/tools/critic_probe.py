"""Where does the value head fail? EV by phase, and how much linear signal own/opponent summaries carry (ridge)."""
import sys, time, json
from pathlib import Path
SIM = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(SIM))
import ygo_trainer as yt
import numpy as np, torch
from full_critic import summaries, mc_returns, explained_variance
from rl_duel.checkpoint import load
import xz_engine

checkpoint = sys.argv[1]; count = int(sys.argv[2]); greedy = len(sys.argv) > 3 and sys.argv[3] == 'greedy'
device = torch.device('cuda')
net, _ = load(checkpoint, strict_engine=False); net.to(device).eval()
runner = xz_engine.Runner(6); runner.opponent_states = True
seeds = [7970001 + 2 * k for k in range(count)]
runner.start(seeds, [10] * count, [k % 2 for k in range(count)], [False] * count, .05, 4000)
games = []; t = time.time()
while runner.active():
    b = runner.batch()
    c, l, v = yt.infer(net, b['states'], b['actions'], b['counts'], deterministic=greedy)
    runner.act(c.tolist(), l.tolist(), v.tolist()); games.extend(runner.collect())
games.extend(runner.collect())
print(f"{len(games)} {'greedy' if greedy else 'sampled'} games in {time.time()-t:.0f}s", flush=True)

def collect(chunk):
    rows = []
    for g in chunk:
        if g['failure']: continue
        for traj, boot in yt.game_trajectories(g, net):
            mc_returns(traj, boot, yt.GAMMA, yt.CLOCK, yt.discount_steps)
            n = len(traj)
            for i, r in enumerate(traj): r['remaining'] = n - i; r['frac'] = i / max(1, n - 1)
            rows.extend(traj)
    return rows
split = int(len(games) * .8); train = collect(games[:split]); held = collect(games[split:])
auto = lambda: torch.autocast(device_type='cuda', dtype=torch.bfloat16)
def feats(rows):
    own = summaries(net, [r['state'] for r in rows], auto); opp = summaries(net, [r['opp_state'] for r in rows], auto)
    with torch.no_grad():
        v_own = net.critic(own).squeeze(-1).cpu().numpy(); v_opp = net.critic(opp).squeeze(-1).cpu().numpy()
    return own.cpu().numpy().astype(np.float64), opp.cpu().numpy().astype(np.float64), v_own, v_opp
O1, P1, vo1, vp1 = feats(train); O2, P2, vo2, vp2 = feats(held)
y1 = np.array([r['mc_return'] for r in train]); y2 = np.array([r['mc_return'] for r in held])
sv = np.array([r['value'] for r in held])
print("rows train/held", len(y1), len(y2))
print("EV held: sampling-time value", explained_variance(sv, y2), " recomputed own head", explained_variance(vo2, y2),
      " corr(value, G)", round(float(np.corrcoef(sv, y2)[0, 1]), 3), " mean value", round(float(sv.mean()), 3), " mean G", round(float(y2.mean()), 3),
      " std value", round(float(sv.std()), 3))
rem = np.array([r['remaining'] for r in held]); frac = np.array([r['frac'] for r in held])
for lo, hi in ((0, .25), (.25, .5), (.5, .75), (.75, .9), (.9, 1.01)):
    m = (frac >= lo) & (frac < hi)
    print(f"  phase {lo:.2f}-{hi:.2f}: rows {m.sum():6d} EV {explained_variance(sv[m], y2[m])} corr {np.corrcoef(sv[m], y2[m])[0,1]:.3f}")
for lo, hi in ((1, 6), (6, 16), (16, 40), (40, 10000)):
    m = (rem >= lo) & (rem < hi)
    print(f"  remaining {lo}-{hi}: rows {m.sum():6d} EV {explained_variance(sv[m], y2[m])} corr {np.corrcoef(sv[m], y2[m])[0,1]:.3f}")
def lin(Xtr, Xte, lam):
    mu = Xtr.mean(0); sd = Xtr.std(0) + 1e-6; A = (Xtr - mu) / sd; B = (Xte - mu) / sd
    A = np.hstack([A, np.ones((len(A), 1))]); B = np.hstack([B, np.ones((len(B), 1))])
    w = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ y1)
    return explained_variance(B @ w, y2)
print("linear on [v_own]          ", lin(vo1[:, None], vo2[:, None], 1e-3))
print("linear on [v_own, v_opp]   ", lin(np.c_[vo1, vp1], np.c_[vo2, vp2], 1e-3))
for lam in (1e1, 1e2, 1e3, 1e4):
    print(f"ridge lam={lam:g}: own summary {lin(O1, O2, lam)}  own+opp summaries {lin(np.c_[O1, P1], np.c_[O2, P2], lam)}")
