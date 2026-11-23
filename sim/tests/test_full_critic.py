"""Training-only full-information critic (full_critic.py, 2026-11-07) on real C++ games.

* FullCritic.from_policy predicts exactly the policy's own-view value at the start (opponent half zeroed).
* CriticStep.before on games played by the same network: the critic's values equal the sampling-time values and the
  recomputed advantages/returns equal game_trajectories' (row order and trajectory plumbing are right).
* The policy network is never changed by the critic; after() fits the critic (finite loss, weights move, the
  opponent half stops being zero); rows without 'opp_state' are left alone.
* With Runner.opponent_states off, rows carry no 'opp_state'.
Usage: python -X utf8 tests/test_full_critic.py <checkpoint>   (XZ_ENGINE_BUILD: a build with Runner.opponent_states)"""
import contextlib
import copy
import json
import sys
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SIM))
import ygo_trainer as yt
import numpy as np
import torch
from full_critic import FullCritic,CriticStep,summaries
from rl_duel.checkpoint import load
import xz_engine


def play(net,games,hell=False,opponent=True,threads=4):
    runner=xz_engine.Runner(threads);runner.opponent_states=opponent
    if hell:
        knowledge=json.loads((yt.PROTO/'baselines'/'hell_v1_9_1'/'knowledge.json').read_text(encoding='utf-8'));runner.set_hell(knowledge,.5,.00089)
    seeds=[7930001+2*k for k in range(games)]
    runner.start(seeds,[10]*games,[k%2 for k in range(games)],[False]*games,.05,4000,[hell]*games)
    while runner.active():
        choices,logps,values,_=yt.infer_batch(runner.batch(),[net,net]);runner.act(choices,logps,values)
    return runner.collect()


def main():
    torch.manual_seed(0)
    net,_=load(sys.argv[1],strict_engine=False);net.eval()
    # 1. warm start
    critic=FullCritic.from_policy(net)
    own=torch.randn(64,net.width);opp=torch.randn(64,net.width)
    with torch.no_grad():gap=(critic(own,opp)-net.critic(own).squeeze(-1)).abs().max().item()
    assert gap<1e-5,f'warm start differs by {gap}'
    print(f'warm start ok (max gap {gap:.2e})')
    with torch.no_grad():assert FullCritic.fresh(net)(own,opp).abs().max().item()==0.,'a fresh critic must start at 0'
    print('fresh critic starts at 0 ok')
    from full_critic import frozen_copy
    frozen=frozen_copy(net)
    assert not any(p.requires_grad for p in frozen.parameters()) and all(torch.equal(a,b) for a,b in zip(frozen.state_dict().values(),net.state_dict().values()))
    assert all(a.data_ptr()!=b.data_ptr() for a,b in zip(frozen.parameters(),net.parameters())),'the frozen feature network must be a copy'
    print('frozen feature network ok')
    # 2. no opponent states when off
    plain=play(net,2,opponent=False)
    assert all('opp_states' not in seat for g in plain for seat in g['seats'].values()),'opp_states without opponent_states'
    assert all('opp_state' not in row for g in plain for traj,_ in yt.game_trajectories(g,net) for row in traj)
    print('opponent_states off: no opp_state ok')
    # 3. recomputation on real games (self-play and vs the C++ Hell)
    games=play(net,8)+play(net,4,hell=True)
    groups=dict(cpp=[t for g in games[:8] for t in yt.game_trajectories(g,net)],hell=[t for g in games[8:] for t in yt.game_trajectories(g,net)])
    rows=[row for trajs in groups.values() for traj,_ in trajs for row in traj]
    assert rows and all('opp_state' in row for row in rows)
    before={id(row):(row['advantage'],row['return'],row['value']) for row in rows}
    # A Python-old-Hell-like trajectory without opponent states must be left alone.
    loose=copy.deepcopy(groups['cpp'][0][0][:5]);[row.pop('opp_state') for row in loose]
    params={k:v.clone() for k,v in net.state_dict().items()}
    step=CriticStep(net,critic,torch.optim.Adam(critic.parameters(),lr=5e-4),contextlib.nullcontext,yt.GAMMA,yt.LAMBDA,yt.CLOCK,yt.advantages,yt.discount_steps)
    metrics=step.before(groups)
    worst=dict(value=0.,advantage=0.,ret=0.)
    for row in rows:
        adv,ret,value=before[id(row)]
        worst['value']=max(worst['value'],abs(row['value']-value));worst['advantage']=max(worst['advantage'],abs(row['advantage']-adv))
        worst['ret']=max(worst['ret'],abs(row['return']-ret))
        assert row['actor_value']==value
    print(f'recomputation: {len(rows)} rows, worst gaps {worst}, metrics {metrics}')
    assert worst['value']<1e-4 and worst['advantage']<1e-3 and worst['ret']<1e-3,worst
    assert metrics['cpp']['full_ev'] is not None and abs(metrics['cpp']['full_ev']-metrics['cpp']['own_ev'])<1e-3
    # 4. after(): critic fitted, policy untouched
    first=[m for m in critic.net if isinstance(m,torch.nn.Linear)][0]
    zero_before=first.weight[:,net.width:].abs().max().item()
    metrics=step.after(metrics)
    zero_after=first.weight[:,net.width:].abs().max().item()
    assert np.isfinite(metrics['loss']) and zero_before==0. and zero_after>0.,(metrics,zero_before,zero_after)
    assert all(torch.equal(v,params[k]) for k,v in net.state_dict().items()),'the critic changed the policy network'
    assert all('opp_state' not in row for row in loose)
    with torch.no_grad():
        own=summaries(net,[r['state'] for r in rows]);opp=summaries(net,[r['opp_state'] for r in rows])
        swapped=critic(own,opp)-critic(own,torch.zeros_like(opp))
    print(f'after: loss {metrics["loss"]}, opponent half max |w| {zero_after:.2e}, mean |effect of opponent view| {swapped.abs().mean().item():.4f}')
    # 5. the deployed setting: fresh critic, one epoch, a replay deque (kept across updates by the trainer)
    import collections
    fresh=FullCritic.fresh(net);replay=collections.deque(maxlen=2)
    for round_ in range(3):
        step=CriticStep(net,fresh,torch.optim.AdamW(fresh.parameters(),lr=3e-4),contextlib.nullcontext,yt.GAMMA,yt.LAMBDA,yt.CLOCK,yt.advantages,yt.discount_steps,
                        epochs=1,replay=replay)
        m=step.after(step.before(groups))
        assert m['fitted_rows']==len(rows)*min(round_+1,3),m
    assert len(replay)==2
    print(f'fresh + replay ok: {m}')
    # 6. --critic-hell separate (2026-11-12): old-Hell rows are valued by and fitted into their own critic only
    shared=FullCritic.from_policy(net);other=copy.deepcopy(shared)
    with torch.no_grad():other.net[-1].bias.add_(.25)  # recognisable
    cpp_rows=[row for traj,_ in groups['cpp'] for row in traj];hell_rows=[row for traj,_ in groups['hell'] for row in traj]
    def expected(critic,part):
        with torch.no_grad():return critic(summaries(net,[r['state'] for r in part]),summaries(net,[r['opp_state'] for r in part])).numpy()
    want_cpp=expected(shared,cpp_rows);want_hell=expected(other,hell_rows)
    step=CriticStep(net,shared,torch.optim.AdamW(shared.parameters(),lr=3e-4),contextlib.nullcontext,yt.GAMMA,yt.LAMBDA,yt.CLOCK,yt.advantages,yt.discount_steps,
                    epochs=1,separate=dict(hell=(other,torch.optim.AdamW(other.parameters(),lr=3e-4),256)))
    m=step.before(groups)
    gaps=(max(abs(r['value']-v) for r,v in zip(cpp_rows,want_cpp)),max(abs(r['value']-v) for r,v in zip(hell_rows,want_hell)))
    assert max(gaps)<1e-3,gaps  # the two critics differ by 0.25; batching alone moves values by ~5e-5
    assert m['hell']['separate'] and not m['cpp']['separate'] and 'offset' in m['hell']
    shared_before=copy.deepcopy(shared.state_dict());other_before=copy.deepcopy(other.state_dict())
    m=step.after(m)
    assert m['fitted_rows']==len(cpp_rows) and np.isfinite(m['hell_loss']),m
    assert any(not torch.equal(v,shared_before[k]) for k,v in shared.state_dict().items()) and any(not torch.equal(v,other_before[k]) for k,v in other.state_dict().items())
    # Only old-Hell rows: the shared critic must stay exactly as it was.
    step=CriticStep(net,shared,torch.optim.AdamW(shared.parameters(),lr=3e-4),contextlib.nullcontext,yt.GAMMA,yt.LAMBDA,yt.CLOCK,yt.advantages,yt.discount_steps,
                    epochs=1,separate=dict(hell=(other,torch.optim.AdamW(other.parameters(),lr=3e-4),256)))
    kept=copy.deepcopy(shared.state_dict());m=step.after(step.before(dict(cpp=[],hell=groups['hell'])))
    assert m['fitted_rows']==0 and all(torch.equal(v,kept[k]) for k,v in shared.state_dict().items())
    print(f'separate old-Hell critic ok: {m}')
    print('ALL OK')


if __name__=='__main__':main()
