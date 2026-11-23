"""Resume a paused run from earlier weights (2026-11-08, user: "123都做").

Replaces the policy weights in latest.pt with those of a checkpoint (e.g. an EMA checkpoint the paired evaluation found
strongest) and makes it the moving average's start (ema.pt). Everything else in latest.pt is kept: the update count,
curriculum progress, Adam state, RNG and queued evaluations; critic.pt is untouched. The trainer must be stopped.
Backups of latest.pt and ema.pt go to diagnostics/, and diagnostics/rollback-u<update>.json records what was done.

    python tools/rollback_weights.py runs/ygo03 runs/ygo03/checkpoints/ema-004700.pt
"""
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import torch


def state_hash(state):  # same as rl_duel.checkpoint.state_hash
    digest = hashlib.sha256()
    for key, value in sorted(state.items()):
        digest.update(key.encode()); digest.update(value.detach().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def main():
    run, source = Path(sys.argv[1]), Path(sys.argv[2])
    latest, ema = run / 'latest.pt', run / 'ema.pt'
    status = json.loads((run / 'status.json').read_text(encoding='utf-8')).get('status')
    if status not in ('paused_by_user', 'paused', 'stopped'):raise SystemExit(f'stop the trainer first (status {status})')
    payload = torch.load(latest, map_location='cpu', weights_only=True)
    donor = torch.load(source, map_location='cpu', weights_only=True)
    if donor.get('architecture') != payload.get('architecture') or donor.get('network') != payload.get('network'):
        raise SystemExit(f'network differs: {donor.get("network")} vs {payload.get("network")}')
    old, new = payload['model'], donor['model']
    if old.keys() != new.keys() or any(old[k].shape != new[k].shape or old[k].dtype != new[k].dtype for k in old):
        raise SystemExit('state dict keys/shapes differ')
    if state_hash(new) != donor['weight_hash']:raise SystemExit('source checksum mismatch')
    update = payload['progress'].get('updates')
    stamp = time.strftime('%Y%m%d-%H%M%S')
    backup = run / 'diagnostics'
    shutil.copy2(latest, backup / f'pre-rollback-u{update:06d}-latest.pt')
    if ema.exists():shutil.copy2(ema, backup / f'pre-rollback-u{update:06d}-ema.pt')
    record = dict(at=stamp, update=update, source=str(source), source_updates=(donor.get('progress') or {}).get('updates'),
                  replaced_weight_hash=payload['weight_hash'], new_weight_hash=donor['weight_hash'])
    payload['model'] = {k: v.clone() for k, v in new.items()}
    payload['weight_hash'] = donor['weight_hash']
    payload['progress'].setdefault('rollbacks', []).append(record)
    temp = latest.with_suffix('.tmp'); torch.save(payload, temp); os.replace(temp, latest)
    shutil.copy2(source, ema)
    check = torch.load(latest, map_location='cpu', weights_only=True)
    assert state_hash(check['model']) == check['weight_hash'] == donor['weight_hash']
    (backup / f'rollback-u{update:06d}.json').write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(record, ensure_ascii=False))


if __name__ == '__main__':
    main()
