"""Export a trained CardNet checkpoint's policy weights to the numpy file the live game loads (neural_policy.py).

Usage: .rl-venv\\Scripts\\python.exe -X utf8 tools/export_neural.py <checkpoint.pt> <out.npz> [label]
Keeps only the policy (no critic, belief head or optimizer; a memory network keeps its LSTM cell and read-out);
records the source checkpoint and its weight hash."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import torch

POLICY=('slot','card.','code.','material.','effect.','frame.','scalars.','action_base.','roles.','encoder.','norm.','summary.',
        'query.','key.','value_projection.','attended.','action_norm.','logit.','logit_out.')
MEMORY=('lstm.','recall.')


def main(source,target,label='',value=False):
    payload=torch.load(source,map_location='cpu',weights_only=False)
    if payload.get('architecture')!='card_attention':raise SystemExit('Only card_attention checkpoints are supported')
    state=payload['model'];network=payload['network'];progress=payload.get('progress') or {}
    if value and network.get('memory'):raise ValueError('Replay value export requires a stateless checkpoint')
    prefixes=POLICY+('critic.',) if value else POLICY
    # A memory network (LSTM, 2026-11-13) also needs its recurrent cell and read-out (neural_policy.NeuralPolicy.decide).
    if network.get('memory'):prefixes=prefixes+MEMORY
    weights={k:v.detach().float().numpy() for k,v in state.items() if k.startswith(prefixes)}
    meta=dict(label=label,source=str(source),source_sha256=hashlib.sha256(Path(source).read_bytes()).hexdigest(),
              weight_hash=payload.get('weight_hash'),update=progress.get('updates'),width=network['width'],layers=network['layers'],
              heads=network['heads'],state_dim=payload['state_dim'],action_dim=payload['action_dim'],engine_hashes=payload.get('engine_hashes'),
              replay_value=bool(value),calibrated=False,memory=network.get('memory',0))
    np.savez_compressed(target,meta=np.frombuffer(json.dumps(meta,ensure_ascii=False).encode('utf-8'),dtype=np.uint8),**weights)
    print(json.dumps(dict(meta,tensors=len(weights),parameters=int(sum(w.size for w in weights.values()))),ensure_ascii=False,indent=1))


if __name__=='__main__':
    args=[a for a in sys.argv[1:] if a!='--value']
    main(*args[:3],value='--value' in sys.argv)
