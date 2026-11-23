"""Atomic, weights-only-safe model/optimizer/RNG checkpoints."""
import hashlib
import json
import os
import time
from pathlib import Path
import torch
from . import SCHEMA_VERSION
from rules_identity import rule_hashes
from .rules import ENVIRONMENT as RULES_ENVIRONMENT
from .features import STATE_DIM,ACTION_DIM
from .network import build

ROOT=Path(__file__).resolve().parents[1]


def replace(temp,path):
    # Windows readers may briefly hold latest.pt/status.json open.
    for attempt in range(20):
        try:temp.replace(path);return
        except PermissionError:
            if attempt==19:raise
            time.sleep(.05)


def engine_hashes():
    # Training measures the rules copy its workers actually import, not the live game files.
    return rule_hashes(os.environ.get(RULES_ENVIRONMENT) or ROOT)


def learner_hashes():
    hashes={name:hashlib.sha256((ROOT/'rl_duel'/name).read_bytes()).hexdigest() for name in ('features.py','actions.py','environment.py','network.py','ppo.py','rollout.py','training.py','devices.py','analysis.py','protocol.py','human.py','tips.py')}
    hashes['replay_journal.py']=hashlib.sha256((ROOT/'replay_journal.py').read_bytes()).hexdigest()
    return hashes


def state_hash(state):
    digest=hashlib.sha256()
    for key,value in sorted(state.items()):digest.update(key.encode());digest.update(value.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def weight_hash(model):return state_hash(model.state_dict())


# Auxiliary heads added after a checkpoint was written start from their fixed-seed
# initialisation; every other missing or unexpected weight is still an error. lstm./recall. (2026-11-13): a stateless
# checkpoint loaded into a memory network (recall starts at zero, so the network plays as the checkpoint did).
ADDED_HEADS=('belief.','lstm.','recall.')


def restore(model,state):
    """Load saved weights; returns the names of added heads that were not in the checkpoint."""
    missing,unexpected=model.load_state_dict(state,strict=False)
    if unexpected or any(not key.startswith(ADDED_HEADS) for key in missing):
        raise RuntimeError(f'Checkpoint weights do not match the network: missing {missing}, unexpected {unexpected}')
    return list(missing)


def upgrade_optimizer(saved,model):
    """Adam state written before an added head: the head's parameters (registered last) start without moments."""
    if saved is None:return None
    count=len(list(model.parameters()));groups=saved['param_groups'];have=sum(len(g['params']) for g in groups)
    if have==count:return saved
    if len(groups)!=1 or have>count or list(groups[0]['params'])!=list(range(have)):raise ValueError('Optimizer state does not match the network')
    return dict(saved,param_groups=[dict(groups[0],params=list(range(count)))])


def optimizer_hash(optimizer):
    digest=hashlib.sha256()
    def add(value):
        if isinstance(value,torch.Tensor):
            tensor=value.detach().cpu().contiguous();digest.update(str((str(tensor.dtype),tuple(tensor.shape))).encode());digest.update(tensor.numpy().tobytes())
        elif isinstance(value,dict):
            for key in sorted(value,key=str):digest.update(str(key).encode());add(value[key])
        elif isinstance(value,(tuple,list)):
            for item in value:add(item)
        else:digest.update(repr(value).encode())
    add(optimizer.state_dict());return digest.hexdigest()


def save(path,model,trainer=None,progress=None,rng=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    payload=dict(schema=SCHEMA_VERSION,state_dim=STATE_DIM,action_dim=ACTION_DIM,hidden=model.hidden,
                 architecture=model.architecture,network=model.config,
                 model=model.state_dict(),optimizer=trainer.optimizer.state_dict() if trainer else None,
                 progress=progress or {},torch_rng=torch.get_rng_state(),python_rng=rng.getstate() if rng else None,
                 engine_hashes=engine_hashes(),learner_hashes=learner_hashes(),weight_hash=weight_hash(model))
    payload['cuda_rng']=torch.cuda.get_rng_state_all() if any(p.is_cuda for p in model.parameters()) else None
    temp=path.with_suffix('.tmp');torch.save(payload,temp);replace(temp,path)
    return payload['weight_hash']


def load(path,trainer=None,restore_rng=False,strict_engine=True,strict_learner=False):
    payload=torch.load(Path(path),map_location='cpu',weights_only=True)
    if (payload.get('schema'),payload.get('state_dim'),payload.get('action_dim'))!=(SCHEMA_VERSION,STATE_DIM,ACTION_DIM):
        raise ValueError('Checkpoint feature schema is incompatible')
    if strict_engine and payload['engine_hashes']!=engine_hashes():raise ValueError('Game rules changed since checkpoint; use a separate run')
    if strict_learner and payload.get('learner_hashes')!=learner_hashes():raise ValueError('Neural implementation changed since checkpoint; start a new run with --init-from')
    # Checkpoints before the card network carry only the MLP width.
    if state_hash(payload['model'])!=payload['weight_hash']:raise ValueError('Checkpoint weight checksum mismatch')
    model=build(payload.get('architecture','mlp'),payload.get('network',dict(hidden=payload['hidden'])));payload['added_heads']=restore(model,payload['model'])
    if trainer:
        restore(trainer.model,payload['model'])
        if payload['optimizer'] is not None:trainer.optimizer.load_state_dict(upgrade_optimizer(payload['optimizer'],trainer.model))
        model=trainer.model
    if restore_rng:
        torch.set_rng_state(payload['torch_rng'])
        if payload.get('cuda_rng') is not None and any(p.is_cuda for p in model.parameters()):torch.cuda.set_rng_state_all(payload['cuda_rng'])
    return model,payload


def write_json(path,value):
    path=Path(path);temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');replace(temp,path)
