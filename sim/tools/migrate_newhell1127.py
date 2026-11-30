"""2026-11-27 evaluation + Hell-opponent migration (user: 「我想把正式驗證跟固定量尺的對手換成當前地獄，原因是舊地獄已經沒有
公信力去比較當前地獄的難度了」 → asked how → 「從 10 血重新往下降，一起換」).

What changes (nothing learned is touched: policy, Adam, EMA, RNG and every other progress field stay):
  * formal validations, the fixed ruler and the holdout play the shipped Hell network (prototype/data/neural/ygo04-ema-011712.pt
    = the game's hell-neural-v2.npz source, argmax, CPU-checked, HP 10; protocol cpp-hellnet-cuda-v1) instead of the frozen old
    Hell at 4 s (cpp-wall4-cuda-v1);
  * the HP ladder starts again at 10 (completed levels emptied; target.json thresholds unchanged: 80 %, 96 games, 3 in a row);
  * the old-Hell evaluation lists in progress (validations, ruler) are archived and emptied -- their files stay in validations/;
  * a validation and a ruler are queued so the new protocol gets its starting point at once;
  * launch.json gains --eval-opponent, --hell-net (the Hell training games, --hell-share 0.25, play the same network) and
    --cpp-hell-backlog 96 (at most 96 Hell games per update: the network is much faster than the old Hell search, and
    hell_weight() only raises the weight, so more games would push their policy share above 25 %).
The trainer itself records the recipe change (recipe_history) on its next start.

usage: (.rl-cuda-venv python) migrate_newhell1127.py --run DIR [--queue validation,ruler] [--launch-only-print]"""
import argparse, copy, hashlib, json, os, shutil, sys, time
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]; PROTO = SIM.parent / 'prototype'
sys.path[:0] = [str(SIM / 'tools'), str(SIM), str(PROTO)]
import torch
from migrate_rules1120 import digest
from rl_duel.guardian import busy
from cpp_eval_client import PROTOCOL, NEURAL_PROTOCOL

HELL = PROTO / 'data' / 'neural' / 'ygo04-ema-011712.pt'


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prints(p): return {k: digest(p[k]) for k in ('model', 'optimizer', 'torch_rng', 'cuda_rng', 'python_rng') if k in p}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--queue', default='validation,ruler'); a = ap.parse_args()
    run = a.run.resolve()
    if busy(run.parent / f'{run.name}.lock'): sys.exit('a trainer holds the run lock')
    if any((run / n).exists() for n in ('pause.request', 'stop.request')): sys.exit('pause/stop request present (the trainer removes pause.request when it pauses)')
    status = json.loads((run / 'status.json').read_text(encoding='utf-8-sig'))
    if status['status'] not in ('paused_by_user', 'stopped'): sys.exit(f'unexpected status {status["status"]}')
    if status.get('pending_validation'): sys.exit(f'pending evaluation {status["pending_validation"]}')
    payload = torch.load(run / 'latest.pt', map_location='cpu', weights_only=True); p = payload['progress']
    if p['updates'] != status['updates']: sys.exit('checkpoint/status mismatch')
    if p.get('evaluation_resume'): sys.exit('an evaluation is waiting to be resumed')
    if (p.get('recipe') or {}).get('eval_opponent'): sys.exit('already migrated')
    before = prints(payload)
    aux = {n: sha(run / n) for n in ('ema.pt', 'critic.pt') if (run / n).exists()}
    files = {n: sha(run / n) for n in ('latest.pt', 'ema.pt', 'critic.pt', 'status.json', 'launch.json') if (run / n).exists()}
    archive = run / 'evaluation-migrations' / f'newhell-{time.time_ns()}'; archive.mkdir(parents=True)
    for n in files: shutil.copy2(run / n, archive / n)
    (archive / 'progress.json').write_text(json.dumps(p, ensure_ascii=False, default=str), encoding='utf-8')
    hell_sha = sha(HELL)
    migration = dict(created=time.time(), at=time.strftime('%Y-%m-%d %H:%M:%S'), update=p['updates'], kind='newhell-20261127',
                     request='「我想把正式驗證跟固定量尺的對手換成當前地獄，原因是舊地獄已經沒有公信力去比較當前地獄的難度了」 → 「從 10 血重新往下降，一起換」',
                     from_protocol=PROTOCOL, to_protocol=NEURAL_PROTOCOL, opponent=str(HELL), opponent_sha256=hell_sha, opponent_hp=10,
                     before=dict(current_hp=p['current_hp'], completed_stage_hps=p['completed_stage_hps'], curriculum_streak=p.get('curriculum_streak'),
                                 validations=len(p['validations']), ruler=len(p['ruler']), last_validation=(p['validations'] or [{}])[-1].get('number')),
                     archive=str(archive), source_files=files, preserved=before,
                     note='HP ladder restarts at 10 against the Hell network; thresholds unchanged (80 %, 96 games, 3 in a row). '
                          'Old-Hell evaluation records archived; do not mix rates across protocols. Hell training games play the same network.')
    p.update(current_hp=10, completed_stage_hps=[], validations=[], ruler=[], certified=False,
             evaluation_queue=[q for q in a.queue.split(',') if q],
             curriculum_streak=dict(hp=10, passes=0, needed=p['target']['curriculum_consecutive_passes']))
    p.pop('holdout', None)
    p.setdefault('evaluation_migrations', []).append(migration)
    p.setdefault('stage_resets', []).append(dict(update=p['updates'], at=migration['at'], from_hp=migration['before']['current_hp'],
                                                 completed_before=migration['before']['completed_stage_hps'], to_hp=10, reason='opponent changed to the Hell network'))
    tmp = run / 'latest.newhell-migration.tmp'; torch.save(payload, tmp); os.replace(tmp, run / 'latest.pt')
    after = prints(torch.load(run / 'latest.pt', map_location='cpu', weights_only=True))
    if after != before: sys.exit('policy / Adam / RNG changed -- restore from ' + str(archive))
    if any(sha(run / n) != h for n, h in aux.items()): sys.exit('EMA / critic bytes changed')
    launch = json.loads((run / 'launch.json').read_text(encoding='utf-8'))
    argv = launch['argv']
    for flag, value in (('--eval-opponent', str(HELL)), ('--hell-net', str(HELL)), ('--cpp-hell-backlog', '96')):
        if flag in argv: argv[argv.index(flag) + 1] = value
        else: argv += [flag, value]
    launch['newhell_note'] = ('2026-11-27, update %d (user: 「我想把正式驗證跟固定量尺的對手換成當前地獄」 → 「從 10 血重新往下降，一起換」): '
                              'formal evaluations (protocol %s) and the Hell training games (--hell-share 0.25, at most 96 per update) play the shipped Hell '
                              'network %s (argmax, HP 10) instead of the C++ old Hell; HP ladder restarted at 10 (thresholds unchanged). '
                              'Previous launch file and progress: %s' % (p['updates'], NEURAL_PROTOCOL, HELL.name, archive))
    (run / 'launch.json').write_text(json.dumps(launch, indent=2, ensure_ascii=False), encoding='utf-8')
    status.update(status='paused_for_evaluation_migration', current_hp=10, completed_stage_hps=[], ruler=[], last_validation=None,
                  curriculum_streak=p['curriculum_streak'], pending_validation=None, updated=time.strftime('%Y-%m-%d %H:%M:%S'))
    (run / 'status.json').write_text(json.dumps(status, indent=2, ensure_ascii=False), encoding='utf-8')
    proof = dict(migration, verified=True, after=after)
    (archive / 'preservation.json').write_text(json.dumps(proof, indent=1, ensure_ascii=False), encoding='utf-8')
    (run / 'evaluation-migration-newhell.json').write_text(json.dumps(proof, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(dict(update=p['updates'], hp=10, queue=p['evaluation_queue'], archive=str(archive), opponent_sha256=hell_sha), ensure_ascii=False))


if __name__ == '__main__':
    main()
