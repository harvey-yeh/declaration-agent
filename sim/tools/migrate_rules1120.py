"""Audited full-state continuation across the v1.12.0 rules boundary.

Never starts training or edits the parent. A separate preflight loads the actual
Trainer and checks both optimizers, critic, EMA and RNG before a launch.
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

SIM=Path(__file__).resolve().parents[1]; PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(PROTO),str(SIM)]
os.environ.setdefault('XZ_ENGINE_BUILD',str(SIM/'build_rules1120'))
import torch
from rl_duel.checkpoint import learner_hashes,write_json,engine_hashes
from rl_duel.rules import snapshot,activate,file_hashes
from rl_duel.locking import RunLock


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    h=hashlib.sha256()
    def add(v):
        if isinstance(v,torch.Tensor):
            t=v.detach().cpu().contiguous();h.update(str((t.dtype,tuple(t.shape))).encode());h.update(t.numpy().tobytes())
        elif isinstance(v,dict):
            for k in sorted(v,key=str):h.update(repr(k).encode());add(v[k])
        elif isinstance(v,(tuple,list)):
            h.update(type(v).__name__.encode())
            for x in v:add(x)
        else:h.update(repr(v).encode())
    add(value);return h.hexdigest()


def fingerprints(folder):
    p=torch.load(folder/'latest.pt',map_location='cpu',weights_only=True)
    c=torch.load(folder/'critic.pt',map_location='cpu',weights_only=True)
    e=torch.load(folder/'ema.pt',map_location='cpu',weights_only=True)
    return dict(policy=digest(p['model']),adam=digest(p['optimizer']),torch_rng=digest(p['torch_rng']),
        cuda_rng=digest(p['cuda_rng']),python_rng=digest(p['python_rng']),critic=digest(c['model']),
        critic_adam=digest(c['optimizer']),frozen_encoder=digest(c['encoder']),ema=digest(e['model']))


def arguments(name,recipe):
    args=['--name',name,'--device','cuda','--worker-python',str(PROTO/'.rl-venv/Scripts/python.exe'),
          '--log',str(SIM/'runs'/name/'train.log'),'--guided-tries','0']
    ignored={'gamma','gae_lambda','upgo','tips','collection','decoupled_ppo','eval_priority','guided_tries','evaluation_protocol'}
    aliases={'advice':'advice-weight','encourage':'encourage-weight'}
    for key,value in recipe.items():
        if key in ignored or value is None:continue
        if key=='enemy_hp_extra' and value=='auto':value=0
        args.extend(['--'+aliases.get(key,key.replace('_','-')),str(value)])
    if recipe['collection']=='sync':args.append('--sync')
    if not recipe['decoupled_ppo']:args.append('--no-decoupled')
    if not recipe['eval_priority']:args.append('--no-eval-priority')
    return args


def prepare(source,destination):
    if destination.exists():raise ValueError('Destination exists: use preflight, never overwrite a run')
    with RunLock(SIM/'runs'/f'{source.name}.lock'):
        parent_sha={n:sha(source/n) for n in ('latest.pt','critic.pt','ema.pt')}
        manifest=json.loads((PROTO/'artifacts/v1.12.0/RULES.new.json').read_text(encoding='utf-8'))
        if manifest['version']!='v1.12.0' or manifest['hashes']!=file_hashes(PROTO):raise ValueError('Verified live manifest differs')
        destination.mkdir(parents=True)
        rules=snapshot(destination);activate(rules)
        payload=torch.load(source/'latest.pt',map_location='cpu',weights_only=True)
        p=payload['progress'];old=copy.deepcopy(p);before=fingerprints(source)
        archive=destination/'prior-protocol';archive.mkdir()
        write_json(archive/'progress.json',old)
        shutil.copy2(source/'status.json',archive/'status.json')
        migration=dict(protocol='rules1120-full-state-v1',created=time.time(),source=str(source),source_update=p['updates'],
            source_files=parent_sha,old_rules=old['rules'],new_rules=rules,baseline_adapter=5,
            reset='new-protocol validation/ruler/holdout and consecutive-pass streak only; HP and prior completed stages retained',
            feature_compatibility='same dimensions and card encoder; new action modes mapped to existing mode coordinates',
            course='no old pool-v3 trajectories or starts consumed; source main-course share was zero')
        p.update(name=destination.name,rules=rules,validations=[],ruler=[],certified=False,
            curriculum_streak=dict(hp=p['current_hp'],passes=0,needed=p['target']['curriculum_consecutive_passes']),
            evaluation_queue=['validation','ruler'])
        p.pop('holdout',None)
        p.setdefault('rules_migrations',[]).append(migration)
        payload.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes())
        torch.save(payload,destination/'latest.pt')
        # Critic contains no rule metadata: preserve its complete bytes.
        shutil.copy2(source/'critic.pt',destination/'critic.pt')
        ema=torch.load(source/'ema.pt',map_location='cpu',weights_only=True)
        ema.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes())
        torch.save(ema,destination/'ema.pt')
        (destination/'checkpoints').mkdir();(destination/'actor').mkdir();(destination/'validations').mkdir()
        for path in sorted((source/'checkpoints').glob('policy-*.pt'))[-old['recipe']['history_window']:]:
            shutil.copy2(path,destination/'checkpoints'/path.name)
        # An EMA at the migration update is also an independently evaluable policy.
        shutil.copy2(destination/'ema.pt',destination/'checkpoints'/f'ema-{p["updates"]:06d}.pt')
        if fingerprints(destination)!=before:raise AssertionError('Training state changed during migration')
        if parent_sha!={n:sha(source/n) for n in parent_sha}:raise AssertionError('Parent changed during migration')
        args=arguments(destination.name,old['recipe'])
        write_json(destination/'launch.json',dict(python=str(PROTO/'.rl-cuda-venv/Scripts/python.exe'),
            script=str(SIM/'train_ygo.py'),argv=args,env={'XZ_ENGINE_BUILD':str(SIM/'build_rules1120')}))
        write_json(destination/'migration.json',dict(migration,verified=True,preserved=before,
            target_sha256=sha(PROTO/'ai_lab/target.json'),parent_untouched=True))
        status=copy.deepcopy(json.loads((source/'status.json').read_text(encoding='utf-8')))
        status.update(name=destination.name,status='prepared',rules=rules,last_validation=None,ruler=[],
            curriculum_streak=p['curriculum_streak'],pending_validation=None,updated=time.strftime('%Y-%m-%d %H:%M:%S'))
        status.pop('last_update',None);write_json(destination/'status.json',status)
        shutil.copy2(PROTO/'artifacts/v1.12.0/RULES.new.json',SIM/'RULES.json')
        print(json.dumps(dict(run=str(destination),updates=p['updates'],hp=p['current_hp'],preserved=True)))


def preflight(destination):
    from ygo_trainer import Trainer,parse_arguments
    from unittest.mock import patch
    launch=json.loads((destination/'launch.json').read_text(encoding='utf-8'))
    proof=json.loads((destination/'migration.json').read_text(encoding='utf-8'))
    before=fingerprints(destination)
    with RunLock(SIM/'runs'/f'{destination.name}.lock'):
        update=read_update(destination)
        if update<proof['source_update']:raise ValueError('Checkpoint progress went backwards')
        for filename in ('latest.pt','ema.pt'):
            metadata=torch.load(destination/filename,map_location='cpu',weights_only=True)
            metadata['learner_hashes']=learner_hashes();torch.save(metadata,destination/filename)
        # Constructor state audit only: do not launch evaluation subprocesses.
        with patch('ygo_trainer.Workers'):
            trainer=Trainer(parse_arguments(launch['argv']))
        try:
            p=torch.load(destination/'latest.pt',map_location='cpu',weights_only=True)
            expected=p['progress']['recipe']
            actual=dict(policy=digest(trainer.model.state_dict()),adam=digest(trainer.ppo.optimizer.state_dict()),
                critic=digest(trainer.full_critic.state_dict()),critic_adam=digest(trainer.critic_optimizer.state_dict()),
                frozen_encoder=digest(trainer.critic_encoder.state_dict()),ema=digest(trainer.ema.state_dict()),
                torch_rng=digest(torch.get_rng_state()),cuda_rng=digest(torch.cuda.get_rng_state_all()),python_rng=digest(trainer.rng.getstate()))
            if actual!=before:raise AssertionError({k:(before[k],actual[k]) for k in before if before[k]!=actual[k]})
            if trainer.recipe()!=expected:raise AssertionError('Recipe changed')
            if update==proof['source_update'] and before!=proof['preserved']:raise AssertionError('Migration evidence changed')
            import xz_engine
            result=dict(passed=True,at=time.time(),preserved=actual,recipe_unchanged=True,device=str(trainer.device),
                rules=trainer.rules,cpp_version=xz_engine.RULES_VERSION,cpp_hashes=xz_engine.RULES_HASHES,
                cpp_sha256=sha(next(Path(os.environ['XZ_ENGINE_BUILD']).glob('xz_engine*.pyd'))),
                learner_hashes=learner_hashes(),
                update=trainer.progress['updates'],hp=trainer.progress['current_hp'])
            write_json(destination/'preflight.json',result);print(json.dumps(dict(passed=True,update=result['update'],hp=result['hp'],device=result['device'])))
        finally:
            trainer.stepper.shutdown(wait=True)
            if trainer.workers:trainer.workers.shutdown()


def read_update(folder):
    return torch.load(folder/'latest.pt',map_location='cpu',weights_only=True)['progress']['updates']


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('prepare','preflight'))
    parser.add_argument('--source',default='ygo03');parser.add_argument('--name',default='ygo04-rules1120');a=parser.parse_args()
    destination=SIM/'runs'/a.name
    if a.action=='prepare':prepare(SIM/'runs'/a.source,destination)
    else:preflight(destination)
