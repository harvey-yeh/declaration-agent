"""Move the paused ygo04-rules1120 run onto the v1.15.0 rules (2026-11-15, user: 「跟上主訓練」).

  python -X utf8 tools/migrate_rules1150.py prepare   [--build build_rules1150] [--version v1.15.0]
  python -X utf8 tools/migrate_rules1150.py preflight

prepare: full training state (policy, Adam, EMA, RNG, critic file) is kept byte for byte; only the rule metadata
changes. A new rules snapshot of the live prototype files is created in the run, the C++ build is switched, and
the evaluation records of the old rules are archived and reset (validation, ruler, streak, queue), because scores
under different rules must not be compared. Originals are archived in repairs/<archive>/.
preflight: constructs the Trainer from launch.json (no workers) and verifies the state digests, the rules version
and the C++ manifest before a launch. Never starts training.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM/'tools'),str(PROTO),str(SIM)]
import torch
from migrate_rules1120 import fingerprints,sha,digest
from rl_duel.checkpoint import write_json,engine_hashes,learner_hashes
from rl_duel.rules import snapshot,activate,file_hashes
from rl_duel.locking import RunLock
from rl_duel.rollout import BASELINE_ADAPTER_VERSION

RUN=SIM/'runs/ygo04-rules1120'


def prepare(args):
    os.environ['XZ_ENGINE_BUILD']=str(SIM/args.build)
    archive=RUN/'repairs'/args.archive
    if archive.exists():raise RuntimeError('Migration already prepared; inspect the evidence and preflight instead')
    if any((RUN/n).exists() for n in ('pause.request','stop.request')):raise RuntimeError('Pause/stop request present')
    status=json.loads((RUN/'status.json').read_text(encoding='utf-8'))
    if status.get('status')!='paused_by_user' or status.get('pending_validation'):raise RuntimeError('Run must be paused by the user with no pending validation')
    manifest=json.loads((PROTO/'artifacts'/args.version/'RULES.new.json').read_text(encoding='utf-8'))
    if manifest['version']!=args.version or manifest['hashes']!=file_hashes(PROTO):raise RuntimeError('Verified live manifest differs from the prototype rules')
    build_pyd=next((SIM/args.build).glob('xz_engine*.pyd'))
    with RunLock(RUN.parent/f'{RUN.name}.lock'):
        archive.mkdir(parents=True);before=fingerprints(RUN)
        for name in ('latest.pt','critic.pt','ema.pt','status.json','preflight.json','launch.json'):
            if (RUN/name).exists():shutil.copy2(RUN/name,archive/name)
        shutil.copy2(SIM/'RULES.json',archive/'RULES.before.json')
        state=torch.load(RUN/'latest.pt',map_location='cpu',weights_only=True);p=state['progress'];old=p['rules']
        rules=snapshot(RUN)
        if rules['version']!=args.version:raise RuntimeError('Expected '+args.version+', snapshot is '+rules['version'])
        activate(rules)
        p['rules']=rules
        p.setdefault('rules_migrations',[]).append(dict(at=time.time(),update=p['updates'],before=old,after=rules,
            reason=args.reason,full_state_preserved=True,baseline_adapter=BASELINE_ADAPTER_VERSION,build=str(SIM/args.build),cpp_sha256=sha(build_pyd)))
        write_json(archive/'previous-evaluation-records.json',dict(validations=p.get('validations',[]),ruler=p.get('ruler',[]),
            curriculum_streak=p.get('curriculum_streak'),evaluation_queue=p.get('evaluation_queue')))
        p['validations']=[];p['ruler']=[]
        p['evaluation_queue']=['validation','ruler']
        p['curriculum_streak']=dict(hp=p['current_hp'],passes=0,needed=p['target']['curriculum_consecutive_passes'])
        state.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes());torch.save(state,RUN/'latest.pt')
        data=torch.load(RUN/'ema.pt',map_location='cpu',weights_only=True)
        data.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes());torch.save(data,RUN/'ema.pt')
        for stem in ('policy','ema'):
            path=RUN/'checkpoints'/f'{stem}-{p["updates"]:06d}.pt'
            if path.exists():
                shutil.copy2(path,archive/path.name)
                data=torch.load(path,map_location='cpu',weights_only=True)
                data.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes());torch.save(data,path)
        status.update(rules=rules,pending_validation=None,status='prepared_rules1150',curriculum_streak=p['curriculum_streak'],
                      last_validation=None,ruler=[],updated=time.strftime('%Y-%m-%d %H:%M:%S'))
        status.pop('error',None);write_json(RUN/'status.json',status)
        launch=json.loads((RUN/'launch.json').read_text(encoding='utf-8'));launch['env']['XZ_ENGINE_BUILD']=str(SIM/args.build)
        launch['rules_note']=f'{time.strftime("%Y-%m-%d")}: rules {old["version"]} → {rules["version"]} at update {p["updates"]} (tools/migrate_rules1150.py); build {args.build}; evaluation records reset, HP stage kept'
        write_json(RUN/'launch.json',launch)
        after=fingerprints(RUN)
        if before!=after:raise AssertionError('Model/optimizer/critic/EMA/RNG changed during migration')
        shutil.copy2(PROTO/'artifacts'/args.version/'RULES.new.json',SIM/'RULES.json')
        proof=dict(passed=True,at=time.time(),update=p['updates'],hp=p['current_hp'],before=before,after=after,old_rules=old,new_rules=rules,
            originals=str(archive),next_seed=p.get('next_seed'),evaluation_count=p.get('evaluation_count'),acceptance_unchanged=True,
            recipe=p['recipe'],baseline_adapter=BASELINE_ADAPTER_VERSION,build=str(SIM/args.build),cpp_sha256=sha(build_pyd))
        write_json(archive/'migration.json',proof);print(json.dumps(dict(passed=True,update=p['updates'],hp=p['current_hp'],rules=rules['version'],snapshot=rules['directory']),ensure_ascii=False))


def preflight(args):
    launch=json.loads((RUN/'launch.json').read_text(encoding='utf-8'))
    os.environ.update(launch['env'])
    sys.path.insert(0,launch['env']['XZ_ENGINE_BUILD'])
    from ygo_trainer import Trainer,parse_arguments
    from unittest.mock import patch
    before=fingerprints(RUN)
    with RunLock(RUN.parent/f'{RUN.name}.lock'):
        with patch('ygo_trainer.Workers'):
            trainer=Trainer(parse_arguments(launch['argv']))
        try:
            import xz_engine
            actual=dict(policy=digest(trainer.model.state_dict()),adam=digest(trainer.ppo.optimizer.state_dict()),ema=digest(trainer.ema.state_dict()),
                        torch_rng=digest(torch.get_rng_state()),cuda_rng=digest(torch.cuda.get_rng_state_all()),python_rng=digest(trainer.rng.getstate()))
            mismatch={k:(before[k],actual[k]) for k in actual if before[k]!=actual[k]}
            if mismatch:raise AssertionError(mismatch)
            if trainer.rules['version']!=args.version or xz_engine.RULES_VERSION!=args.version:raise AssertionError((trainer.rules['version'],xz_engine.RULES_VERSION))
            result=dict(passed=True,at=time.time(),preserved=actual,device=str(trainer.device),rules=trainer.rules,cpp_version=xz_engine.RULES_VERSION,
                cpp_hashes=xz_engine.RULES_HASHES,cpp_sha256=sha(next(Path(os.environ['XZ_ENGINE_BUILD']).glob('xz_engine*.pyd'))),
                learner_hashes=learner_hashes(),update=trainer.progress['updates'],hp=trainer.progress['current_hp'],recipe=trainer.recipe())
            write_json(RUN/'preflight.json',result);print(json.dumps(dict(passed=True,update=result['update'],hp=result['hp'],rules=args.version,device=result['device'])))
        finally:
            trainer.stepper.shutdown(wait=True)
            if getattr(trainer,'workers',None):trainer.workers.shutdown()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action',choices=('prepare','preflight'))
    parser.add_argument('--version',default='v1.15.0');parser.add_argument('--build',default='build_rules1150')
    parser.add_argument('--archive',default='rules1150-20261115')
    parser.add_argument('--reason',default='2026-11-15 rulings (attack timing reopens after a counter chain, direct attack interrupted by a new monster, virtual scroll abandon, generic grave requests, emergency reveal) plus the v1.13.0 domain/consent rules; C++ port verified by parity and differential tests')
    a=parser.parse_args()
    prepare(a) if a.action=='prepare' else preflight(a)
