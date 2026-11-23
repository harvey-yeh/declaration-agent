"""The numpy policy (neural_policy.py) must score candidates like the PyTorch CardNet it was exported from.

Plays real games with the Python engine (rl_duel.environment.DuelEnv), the PyTorch network choosing greedily for both
seats, and compares the numpy logits on every decision. A memory network keeps one LSTM memory per seat on every side
(advanced once per decision, as in training) and the carried (h, c) are compared too.

Every greedy choice must match the PyTorch float32 network. Precision is judged against a float64 copy of the
network: some positions are ill-conditioned (PyTorch float32 itself is off by ~3e-3 there) and the LSTM cell state
integrates over the whole game (|c| reaches the hundreds), so a fixed absolute tolerance would test float32, not the
port. The numpy port must be no less accurate than PyTorch float32: its error against float64 at most 3x PyTorch's
(plus a small floor), for the logits and for the memory (relative to the memory's size).

Needs torch: .rl-venv\\Scripts\\python.exe -X utf8 tests/neural_policy_equivalence.py [checkpoint.pt export.npz games]
"""
import copy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from rl_duel.checkpoint import load
from rl_duel.environment import DuelEnv
from neural_policy import NeuralPolicy

CHECKPOINT=ROOT/'data/neural/ygo04-ema-011712.pt';EXPORT=ROOT/'data/neural/hell-neural-v2.npz'


def relative(a,b):
    a=np.asarray(a,np.float64);b=np.asarray(b,np.float64);return float(np.abs(a-b).max()/max(1.,float(np.abs(b).max())))


def main(checkpoint=CHECKPOINT,export=EXPORT,games=6,limit=900):
    net,_=load(checkpoint,strict_engine=False);net.eval();exact=copy.deepcopy(net).double();policy=NeuralPolicy(export);games=int(games)
    memory=bool(getattr(net,'memory',0))
    if memory:exact.cell=lambda summary,h,c:exact.lstm(summary,(h,c))  # CardNet.cell forces float32; keep the reference in float64
    assert memory==bool(policy.memory_size),'export and checkpoint disagree on memory'
    decisions=same=0;err={k:0. for k in ('numpy_logit','torch_logit','numpy_memory','torch_memory','numpy_vs_torch')}
    for seed in range(games):
        env=DuelEnv(seed=9_100_000+seed,hp=10,seat=seed%2);obs=env.observation();steps=0
        mem32=[net.memory_state(1) if memory else None for _ in range(2)]
        mem64=[tuple(t.double() for t in exact.memory_state(1)) if memory else None for _ in range(2)]
        memnp=[policy.initial_memory() for _ in range(2)]
        while obs is not None and steps<limit:
            actor=obs.actor;owners=torch.zeros(len(obs.actions),dtype=torch.long)
            with torch.no_grad():
                states=torch.as_tensor(obs.state[None]);actions=torch.as_tensor(obs.actions)
                out32=net(states,actions,owners,memory=mem32[actor]) if memory else net(states,actions,owners)
                out64=exact(states.double(),actions.double(),owners,memory=mem64[actor]) if memory else exact(states.double(),actions.double(),owners)
            reference=out32[0].numpy();truth=out64[0].numpy()
            mine,memnp[actor]=policy.decide(obs.state,obs.actions,memnp[actor])
            err['numpy_logit']=max(err['numpy_logit'],float(np.abs(mine-truth).max()))
            err['torch_logit']=max(err['torch_logit'],float(np.abs(reference-truth).max()))
            err['numpy_vs_torch']=max(err['numpy_vs_torch'],float(np.abs(mine-reference).max()))
            if memory:
                mem32[actor]=out32[2];mem64[actor]=out64[2]
                for t32,t64,n in zip(mem32[actor],mem64[actor],memnp[actor]):
                    t64=t64[0].numpy()
                    err['numpy_memory']=max(err['numpy_memory'],relative(n,t64))
                    err['torch_memory']=max(err['torch_memory'],relative(t32[0].numpy(),t64))
            decisions+=1;same+=int(reference.argmax()==mine.argmax())
            obs=env.step(int(reference.argmax()),obs);steps+=1
        print(f'game {seed}: {steps} decisions, winner {env.game.winner}',flush=True)
    print(f'{decisions} decisions, argmax agreement {same}/{decisions}; errors vs float64: '+', '.join(f'{k} {v:.2e}' for k,v in err.items()))
    assert same==decisions,'a greedy choice differs from the PyTorch network'
    assert err['numpy_logit']<=3*err['torch_logit']+1e-4,'numpy logits less accurate than PyTorch float32'
    assert err['numpy_memory']<=3*err['torch_memory']+1e-5,'numpy memory less accurate than PyTorch float32'


if __name__=='__main__':main(*sys.argv[1:4])
