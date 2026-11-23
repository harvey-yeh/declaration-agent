"""Offline simulation of online critic training: chunks of 256 games arrive in order; each chunk is first scored
(EV against the lambda=1 return, before the critic has seen it), then trained on. Features are cached in a .pt file."""
import sys, time, os
from pathlib import Path
SIM = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(SIM))
import numpy as np, torch
from torch import nn

cache = Path(sys.argv[1]); checkpoint = sys.argv[2] if len(sys.argv) > 2 else None
device = torch.device('cuda')
if not cache.exists():
    import ygo_trainer as yt
    from full_critic import summaries, mc_returns
    from rl_duel.checkpoint import load
    import xz_engine
    net, _ = load(checkpoint, strict_engine=False); net.to(device).eval()
    count = int(sys.argv[3]); runner = xz_engine.Runner(6); runner.opponent_states = True
    auto = lambda: torch.autocast(device_type='cuda', dtype=torch.bfloat16)
    own = []; opp = []; ret = []; val = []; gid = []; launched = 0; finished = 0; t = time.time()
    def launch(n):
        global launched
        n = min(n, count - launched)
        if n > 0:
            seeds = [7990001 + 2 * (launched + k) for k in range(n)]
            runner.start(seeds, [10] * n, [(launched + k) % 2 for k in range(n)], [False] * n, .05, 4000); launched += n
    def featurize(done):
        # Raw rows (states + opponent states, ~48 KB each) are dropped as soon as their summaries exist.
        global finished
        for g in done:
            k = finished; finished += 1
            if g['failure']: continue
            rows = []
            for traj, boot in yt.game_trajectories(g, net):
                mc_returns(traj, boot, yt.GAMMA, yt.CLOCK, yt.discount_steps); rows.extend(traj)
            own.append(summaries(net, [r['state'] for r in rows], auto).cpu()); opp.append(summaries(net, [r['opp_state'] for r in rows], auto).cpu())
            ret.extend(r['mc_return'] for r in rows); val.extend(r['value'] for r in rows); gid.extend([k] * len(rows))
    launch(256)
    while runner.active():
        b = runner.batch(); c, l, v = yt.infer(net, b['states'], b['actions'], b['counts'])
        runner.act(c.tolist(), l.tolist(), v.tolist()); done = runner.collect()
        if done: featurize(done); launch(len(done))
    featurize(runner.collect()); print(f"{finished} games {time.time()-t:.0f}s", flush=True)
    torch.save(dict(own=torch.cat(own), opp=torch.cat(opp), ret=torch.tensor(ret), val=torch.tensor(val), gid=torch.tensor(gid),
                    head={k: v.cpu() for k, v in net.critic.state_dict().items()}, width=net.width), cache)
data = torch.load(cache)
own = data['own'].to(device); opp = data['opp'].to(device); ret = data['ret'].to(device); val = data['val'].to(device); gid = data['gid']
games = int(gid.max()) + 1; chunk = 256; chunks = [torch.nonzero((gid >= s) & (gid < s + chunk)).squeeze(1).to(device) for s in range(0, games, chunk)]
def ev(p, y): return float(1 - (y - p).var() / y.var())
print("chunks", [len(c) for c in chunks], " sampling-time head EV per chunk", [round(ev(val[c], ret[c]), 3) for c in chunks])

def make(width, init_from_head):
    net = nn.Sequential(nn.Linear(2 * width, width), nn.GELU(), nn.Linear(width, width), nn.GELU(), nn.Linear(width, width), nn.GELU(), nn.Linear(width, 1)).to(device)
    if init_from_head:
        from rl_duel.network import CardNet
        lin = [m for m in net if isinstance(m, nn.Linear)]
        h = data['head']; src = [(h[f'{p}.weight'], h[f'{p}.bias']) for p in ('0.0', '0.2', '0.4', '2')]
        with torch.no_grad():
            lin[0].weight.zero_(); lin[0].weight[:, :width].copy_(src[0][0]); lin[0].bias.copy_(src[0][1])
            for (w, b), m in zip(src[1:], lin[1:]): m.weight.copy_(w); m.bias.copy_(b)
    return net

def run(name, init_from_head=False, lr=3e-4, wd=0., epochs=1, replay=0, zero_opp=False, minibatch=1024, dropout_in=0.):
    torch.manual_seed(0)
    net = make(data['width'], init_from_head); opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=wd)
    scores = []
    for k, idx in enumerate(chunks):
        x_opp = torch.zeros_like(opp) if zero_opp else opp
        with torch.no_grad(): p = net(torch.cat((own[idx], x_opp[idx]), -1)).squeeze(-1)
        scores.append(round(ev(p, ret[idx]), 3))
        train = torch.cat(chunks[max(0, k - replay):k + 1])
        for _ in range(epochs):
            order = train[torch.randperm(len(train), device=device)]
            for s in range(0, len(order), minibatch):
                i = order[s:s + minibatch]; x = torch.cat((own[i], x_opp[i]), -1)
                if dropout_in: x = nn.functional.dropout(x, dropout_in)
                loss = (net(x).squeeze(-1) - ret[i]).square().mean()
                opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 1.); opt.step()
    print(f"{name:44s} EV per chunk {scores}  mean(after first) {np.mean(scores[1:]):.3f}", flush=True)

run("A warm(head) 2ep lr5e-4 (deployed design)", True, lr=5e-4, epochs=2)
run("B fresh 1ep lr3e-4", False)
run("C fresh 1ep lr3e-4 wd1e-2 replay3", False, wd=1e-2, replay=3)
run("D = C own-only", False, wd=1e-2, replay=3, zero_opp=True)
run("E fresh 1ep lr1e-4 replay3", False, lr=1e-4, replay=3)
run("F fresh 1ep lr1e-4 replay3 own-only", False, lr=1e-4, replay=3, zero_opp=True)
run("G fresh 1ep lr3e-4 replay3 indrop0.2", False, replay=3, dropout_in=.2)
run("H warm 1ep lr1e-4 replay3", True, lr=1e-4, replay=3)
