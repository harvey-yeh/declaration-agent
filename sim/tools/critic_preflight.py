"""Pre-flight of the training-only full-information critic (2026-11-07): how much of the outcome variance of fresh
games it can explain, against the own-view critic. Plays sampled self-play games (as training does) with
Runner.opponent_states, splits them into train/held-out games, and fits on the policy's summaries:
  own_head  the policy network's own-view critic as it is (no fitting)
  own_mlp   FullCritic.from_policy with the opponent summary zeroed (more fitting, same information)
  full      FullCritic.from_policy with both summaries (the hidden cards added)
Explained variance is measured on held-out games against the discounted outcome (lambda = 1 return).
python -X utf8 tools/critic_preflight.py <checkpoint> [games]"""
import contextlib
import json
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SIM))
import ygo_trainer as yt
import numpy as np
import torch
from full_critic import FullCritic,summaries,mc_returns,explained_variance,fit
from rl_duel.checkpoint import load
import xz_engine


def main():
    checkpoint=sys.argv[1];count=int(sys.argv[2]) if len(sys.argv)>2 else 512
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    net,_=load(checkpoint,strict_engine=False);net.to(device).eval()
    started=time.time();runner=xz_engine.Runner(6);runner.opponent_states=True
    seeds=[7950001+2*k for k in range(count)]
    runner.start(seeds,[10]*count,[k%2 for k in range(count)],[False]*count,.05,4000)
    games=[]
    while runner.active():
        choices,logps,values,_=yt.infer_batch(runner.batch(),[net,net]);runner.act(choices,logps,values)
        games.extend(runner.collect())
    games.extend(runner.collect())
    print(f'{len(games)} sampled self-play games in {time.time()-started:.0f}s',flush=True)
    split=int(len(games)*.8);parts={}
    for name,chunk in (('train',games[:split]),('held',games[split:])):
        rows=[]
        for game in chunk:
            if game['failure']:continue
            for traj,bootstrap in yt.game_trajectories(game,net):
                mc_returns(traj,bootstrap,yt.GAMMA,yt.CLOCK,yt.discount_steps);rows.extend(traj)
        autocast=lambda:torch.autocast(device_type=device.type,dtype=torch.bfloat16)
        own=summaries(net,[r['state'] for r in rows],autocast);opp=summaries(net,[r['opp_state'] for r in rows],autocast)
        target=torch.tensor([r['mc_return'] for r in rows],dtype=torch.float32,device=device)
        parts[name]=dict(rows=rows,own=own,opp=opp,target=target)
    held=parts['held'];train=parts['train']
    result=dict(checkpoint=checkpoint,games=len(games),train_rows=len(train['rows']),held_rows=len(held['rows']))
    result['own_head']=explained_variance([r['value'] for r in held['rows']],held['target'].cpu().numpy())
    for name,zero in (('own_mlp',True),('full',False)):
        critic=FullCritic.from_policy(net);optimizer=torch.optim.Adam(critic.parameters(),lr=5e-4);curve=[]
        for epoch in range(12):
            fit(critic,optimizer,train['own'],torch.zeros_like(train['opp']) if zero else train['opp'],train['target'],epochs=1,minibatch=1024)
            with torch.no_grad():prediction=critic(held['own'],torch.zeros_like(held['opp']) if zero else held['opp']).cpu().numpy()
            curve.append(explained_variance(prediction,held['target'].cpu().numpy()))
        result[name]=dict(best=max(curve),curve=curve)
        print(f'{name}: held-out EV by epoch {curve}',flush=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('own_mlp','full')}),flush=True)
    out=SIM/'runs'/'ygo03'/'diagnostics'/f'critic-preflight-{Path(checkpoint).stem}.json'
    out.write_text(json.dumps(result,indent=1),encoding='utf-8');print(f'-> {out}')


if __name__=='__main__':main()
