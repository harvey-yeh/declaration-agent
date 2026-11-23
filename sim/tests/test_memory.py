"""Recurrent memory (rl_duel.network.CardNet(memory=...), ygo_trainer.MemoryBank, PackedRows segments; 2026-11-13).

1. A stateless checkpoint converted with yt.with_memory plays exactly as before: same logits and values on a real
   batch (zero read-out), and the LSTM state actually changes across decisions.
2. Real C++ games through infer_batch with a MemoryBank: every learning seat's rows carry the memory the actor had
   before that decision (first row: zeros), bank entries are gone after finish(), and the memories recorded are the
   ones the network produced (replaying the seat's decisions one by one from zero gives the same (h, c)).
3. Training sequences: CardNet.forward(lengths=..., memory=(h0, c0)) on segments equals the step-by-step forward with
   the carried memories, and PPO.update_packed on memory rows runs, moves the LSTM/read-out weights, and refuses rows
   without memory. A mixed batch (memory network vs a stateless past self) infers both.
Usage: python -X utf8 tests/test_memory.py <rules dir> <checkpoint>   (XZ_ENGINE_BUILD: a build with batch()['seeds'])"""
import copy
import os
import sys
from pathlib import Path

rules,checkpoint=sys.argv[1:3]
os.environ['XUANZHAN_RULES_DIR']=rules
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ygo_trainer as yt
import numpy as np
import torch
import xz_engine
from rl_duel.checkpoint import load,weight_hash
from rl_duel.ppo import PPO,PackedRows

torch.set_num_threads(8);torch.manual_seed(0)
plain,_=load(checkpoint,strict_engine=False);plain.eval()
net,payload=yt.with_memory(checkpoint,64);net.eval()
assert net.memory==64 and net.config['memory']==64 and 'memory' not in plain.config
assert float(net.recall.weight.abs().max())==0. and float(net.recall.bias.abs().max())==0.


def play(nets,games,hell=False,threads=4,seed0=9_500_000_001):
    runner=xz_engine.Runner(threads)
    if hell:
        import json
        runner.set_hell(json.loads((yt.PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8')),.5,.00089)
    seeds=[seed0+2*k for k in range(games)]
    runner.start(seeds,[8]*games,[k%2 for k in range(games)],[not hell and k%3==0 for k in range(games)],.05,4000,[hell]*games)
    bank=yt.MemoryBank(nets);finished=[];batches=[]
    while runner.active():
        batch=runner.batch();batches.append({k:np.array(v) for k,v in batch.items()})
        choices,logps,values,forced=yt.infer_batch(batch,nets,bank=bank);runner.act(choices,logps,values,forced)
        finished+=bank.finish(runner.collect())
    finished+=bank.finish(runner.collect())
    return finished,batches,bank


# 1. identical play at the start
games,batches,bank=play([net,net],4)
with torch.no_grad():
    for b in batches[:6]:
        counts=b['counts'];owners=torch.repeat_interleave(torch.arange(len(counts)),torch.as_tensor(counts))
        l0,v0=plain(torch.as_tensor(b['states']),torch.as_tensor(b['actions']),owners,counts=counts)
        memory=(torch.randn(len(counts),64),torch.randn(len(counts),64))
        l1,v1,new=net(torch.as_tensor(b['states']),torch.as_tensor(b['actions']),owners,counts=counts,memory=memory)
        assert torch.allclose(l0,l1,atol=1e-5) and torch.allclose(v0,v1,atol=1e-5),'zero read-out must not change play'
        assert not torch.allclose(new[0],memory[0]),'the LSTM state must move'
print('1. converted network plays as the stateless one; memory state moves: ok')

# 2. rows carry memories; recordings match a replay
rows=[r for g in games for traj,_ in yt.game_trajectories(g,net) for r in traj]
assert rows and all(r.get('memory') is not None and r['memory'].shape==(128,) for r in rows)
assert sum(1 for r in rows if r.get('first'))==sum(len(g['seats']) for g in games)
assert not bank.state and not bank.recorded,'finish() must forget finished games'
for g in games:
    for actor,seat in g['seats'].items():
        memories=seat['memories'];assert np.abs(memories[0]).max()==0.,'the first decision starts from zero memory'
        h=torch.zeros(1,64);c=torch.zeros(1,64);offset=0
        with torch.no_grad():
            for j in range(len(seat['counts'])):
                expected=np.concatenate((h[0].numpy(),c[0].numpy())).astype(np.float16)
                assert np.allclose(memories[j],expected,atol=2e-3),(j,np.abs(memories[j]-expected).max())
                k=int(seat['counts'][j]);actions=torch.as_tensor(seat['actions'][offset:offset+k]);offset+=k
                _,_,(h,c)=net(torch.as_tensor(seat['states'][j:j+1]),actions,torch.zeros(k,dtype=torch.long),counts=np.array([k]),memory=(h,c))
print(f'2. {len(rows)} rows with memories, recordings replay exactly: ok')

# 3a. sequence forward == step-by-step forward
net.train();torch.manual_seed(1)
batch=PackedRows(rows,segment=16);assert batch.segments is not None and len(batch.segments)>=len(games)
chosen=np.arange(min(5,len(batch.segments)));mb=batch.minibatch_segments(chosen,torch.device('cpu'))
with torch.no_grad():
    seq_logits,seq_values=net(mb['states'],mb['actions'],mb['owners'],counts=mb['counts'],memory=mb['memory'],lengths=mb['lengths'])
    at=0;step_logits=[];step_values=[];offset=0
    for s,(h,c) in enumerate(zip(mb['memory'][0],mb['memory'][1])):
        h=h[None];c=c[None]
        for t in range(int(mb['lengths'][s])):
            k=int(mb['counts'][at]);owners=torch.zeros(k,dtype=torch.long)
            l,v,(h,c)=net(mb['states'][at:at+1],mb['actions'][offset:offset+k],owners,counts=np.array([k]),memory=(h,c))
            step_logits.append(l);step_values.append(v);at+=1;offset+=k
    assert torch.allclose(seq_logits,torch.cat(step_logits),atol=1e-4) and torch.allclose(seq_values,torch.cat(step_values),atol=1e-4)
print('3a. sequence forward equals the step-by-step forward: ok')

# 3b. PPO on memory rows
ppo=PPO(net,lr=1e-3,minibatch=64,epochs=1);ppo.segment=16
before=weight_hash(net);lstm_before=net.lstm.weight_hh.detach().clone();recall_before=net.recall.weight.detach().clone()
metrics=ppo.update_packed(rows,decoupled=True)
assert metrics['optimizer_steps']>0 and metrics['memory_segments']==len(batch.segments) and np.isfinite(metrics['policy_loss'])
assert weight_hash(net)!=before and not torch.equal(net.lstm.weight_hh,lstm_before) and not torch.equal(net.recall.weight,recall_before)
try:ppo.update_packed([{k:v for k,v in r.items() if k!='memory'} for r in rows]);raise AssertionError('rows without memory were accepted')
except ValueError:pass
stateless_ppo=PPO(plain,lr=1e-3,minibatch=64,epochs=1)
try:stateless_ppo.update_packed(rows);raise AssertionError('memory rows were accepted by a stateless network')
except ValueError:pass
print(f'3b. PPO update on memory rows: {metrics["optimizer_steps"]} steps, {metrics["memory_segments"]} segments: ok')

# 3c. mixed networks: memory learner vs stateless past self; old-Hell games through a bank
net.eval();mixed,_,bank=play([net,plain],6,seed0=9_600_000_001)
assert all(r.get('memory') is not None for g in mixed for traj,_ in yt.game_trajectories(g,net) for r in traj)
hell_games,_,_=play([net,net],2,hell=True,seed0=9_700_000_001)
assert all(r.get('memory') is not None for g in hell_games for traj,_ in yt.game_trajectories(g,net) for r in traj)
try:yt.infer_batch(batches[0],[net,net]);raise AssertionError('a memory network inferred without a bank')
except ValueError:pass
print('3c. mixed networks and old-Hell games through the bank: ok')
print('ALL OK')
