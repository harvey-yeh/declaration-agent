"""Change evaluation runtime only, preserving all learned state and old evidence."""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import time

SIM=Path(__file__).resolve().parents[1]
PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM/'tools'),str(SIM),str(PROTO)]
import torch
from migrate_rules1120 import arguments, fingerprints, sha
from cpp_eval_client import PROTOCOL,LEGACY_PROTOCOL
from rl_duel.locking import RunLock
from rl_duel.checkpoint import write_json,learner_hashes


def main():
    run=Path(json.loads((PROTO/'ai_lab/reporting/focus.json').read_text(encoding='utf-8'))['run'])
    with RunLock(run.parent/f'{run.name}.lock'):
        if any((run/n).exists() for n in ('pause.request','stop.request')):
            raise RuntimeError('An active stop request wins')
        status=json.loads((run/'status.json').read_text(encoding='utf-8'))
        transition=json.loads((PROTO/'artifacts/cpp-gpu-evaluation/transition-request.json').read_text(encoding='utf-8'))
        if status['status']!='paused_by_user' or transition['before_status']['updates']>status['updates']:
            raise RuntimeError('Expected checkpoint-boundary maintenance pause')
        payload=torch.load(run/'latest.pt',map_location='cpu',weights_only=True)
        p=payload['progress']
        if p['recipe'].get('eval_backend')=='cpp-cuda':raise RuntimeError('Already migrated')
        if status['updates']!=p['updates']:raise RuntimeError('Checkpoint/status mismatch')
        before=fingerprints(run)
        files={n:sha(run/n) for n in ('latest.pt','critic.pt','ema.pt','status.json','launch.json')}
        archive=run/'evaluation-migrations'/str(time.time_ns());archive.mkdir(parents=True)
        for n in files:shutil.copy2(run/n,archive/n)
        write_json(archive/'progress.json',p)
        prior=copy.deepcopy(p['recipe']);recipe=dict(prior,eval_backend='cpp-cuda',eval_concurrent=12,
            eval_gpu_memory_fraction=.12,evaluation_protocol=PROTOCOL)
        migration=dict(created=time.time(),update=p['updates'],from_protocol=LEGACY_PROTOCOL,to_protocol=PROTOCOL,
            source_files=files,preserved=before,archive=str(archive),
            target_sha256=sha(PROTO/'ai_lab/target.json'),
            note='Runtime-only. Preserve HP/completed stages and all train state; archive evaluation history and restart current-stage streak. '
                 'Wall-clock C++ searches can be deeper: do not mix rates across protocols.',
            interrupted_pending=status.get('pending_validation'))
        p.update(recipe=recipe,validations=[],ruler=[],certified=False,evaluation_queue=['validation','ruler'],
            curriculum_streak=dict(hp=p['current_hp'],passes=0,needed=p['target']['curriculum_consecutive_passes']))
        p.pop('holdout',None)
        p.setdefault('evaluation_migrations',[]).append(migration)
        p.setdefault('recipe_history',[]).append(dict(update=p['updates'],at=time.strftime('%Y-%m-%d %H:%M:%S'),recipe=recipe,previous=prior))
        payload['learner_hashes']=learner_hashes()
        temp=run/'latest.eval-migration.tmp';torch.save(payload,temp);os.replace(temp,run/'latest.pt')
        if fingerprints(run)!=before:raise AssertionError('Learned state or RNG changed')
        if any(sha(run/n)!=files[n] for n in ('critic.pt','ema.pt')):raise AssertionError('Critic/EMA bytes changed')
        launch=json.loads((run/'launch.json').read_text(encoding='utf-8'))
        launch['argv']=arguments(run.name,recipe);launch['env']['XZ_ENGINE_BUILD']=str(SIM/'build_eval_gpu')
        write_json(run/'launch.json',launch)
        status.update(status='paused_for_evaluation_migration',recipe=recipe,last_validation=None,ruler=[],
            curriculum_streak=p['curriculum_streak'],pending_validation=None,updated=time.strftime('%Y-%m-%d %H:%M:%S'))
        status.pop('error',None);write_json(run/'status.json',status)
        write_json(archive/'preservation.json',dict(migration,verified=True,after=fingerprints(run)))
        write_json(run/'evaluation-migration.json',dict(migration,verified=True))
        print(json.dumps(dict(update=p['updates'],hp=p['current_hp'],preserved=True,archive=str(archive))))


if __name__=='__main__':main()
