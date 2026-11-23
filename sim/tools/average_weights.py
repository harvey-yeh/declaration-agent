"""Uniform average of several checkpoints of one run (2026-11-07, user-approved item 1: weight averaging).

Checkpoints along one training run sit in the same basin, so their averaged weights are a valid network that
usually plays at least as well as the typical member and swings less from one evaluation to the next.

python -X utf8 tools/average_weights.py --out runs/ygo03/diagnostics/avg-002110-002300.pt runs/ygo03/checkpoints/policy-0021[1-9]0.pt ...
"""
import argparse
import sys
from pathlib import Path

SIM=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SIM))
import ygo_trainer  # noqa: F401  (puts rl_duel and the C++ build on sys.path)
import torch
from rl_duel.checkpoint import load,save


def average(paths):
    """The averaged network (architecture of the first checkpoint) and the members' update numbers."""
    total=None;model=None;updates=[]
    for path in paths:
        net,payload=load(path,strict_engine=False);state=net.state_dict()
        updates.append(payload.get('progress',{}).get('updates'))
        if total is None:
            model=net;total={k:v.detach().double().clone() if v.is_floating_point() else v.clone() for k,v in state.items()}
            continue
        if state.keys()!=total.keys():raise ValueError(f'{path}: different parameters')
        for k,v in state.items():
            if v.is_floating_point():total[k]+=v.double()
    model.load_state_dict({k:(v/len(paths)).to(model.state_dict()[k].dtype) if v.is_floating_point() else v for k,v in total.items()})
    return model,updates


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True);parser.add_argument('checkpoints',nargs='+')
    a=parser.parse_args()
    paths=sorted({str(Path(p).resolve()) for p in a.checkpoints})
    model,updates=average(paths)
    save(a.out,model,progress=dict(averaged=updates,members=len(paths)))
    print(f'averaged {len(paths)} checkpoints (updates {updates[0]}..{updates[-1]}) -> {a.out}')


if __name__=='__main__':
    main()
