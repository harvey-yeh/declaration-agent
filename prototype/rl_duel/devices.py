"""Explicit compute selection; rules and rollout workers remain CPU by default."""
import torch


def resolve(request='cpu'):
    if request not in ('cpu','cuda','auto'):raise ValueError('Device must be cpu, cuda or auto')
    available=torch.cuda.is_available() if request!='cpu' else False
    if request=='cuda' and not available:
        raise RuntimeError('CUDA 無法使用；請使用 .rl-cuda-venv，並確認 NVIDIA 驅動可正常運作')
    selected='cuda' if available else 'cpu'
    if selected=='cuda':
        # Compare FP32 against CPU without introducing TF32/FP16 precision changes.
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
    return torch.device(selected)


def synchronize(device):
    if torch.device(device).type=='cuda':torch.cuda.synchronize(device)


def information(device):
    device=torch.device(device);result=dict(device=str(device),torch=str(torch.__version__),cuda_runtime=torch.version.cuda)
    if device.type=='cuda':
        props=torch.cuda.get_device_properties(device)
        result.update(gpu=props.name,total_memory_bytes=props.total_memory,capability=list(torch.cuda.get_device_capability(device)))
    return result


RUNTIME_FILES={'training.py','ppo.py','devices.py','rollout.py','analysis.py','protocol.py','human.py','replay_journal.py','tips.py'}


def runtime_changes(old_hashes,new_hashes,allow=False,also=()):
    """also: extra files a reviewed migration may cover - network.py only when the checkpoint
    gained an auxiliary head and the kept weights are verified unchanged (training.py)."""
    changed=sorted(name for name in set(old_hashes)|set(new_hashes) if old_hashes.get(name)!=new_hashes.get(name))
    if changed and (not allow or not set(changed)<=RUNTIME_FILES|set(also)):
        raise ValueError('Cannot resume changed learner files: '+', '.join(changed)+'. Use a compatible new run, or reviewed --allow-runtime-migration for runtime/configuration-only changes.')
    return changed
