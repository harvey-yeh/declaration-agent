"""Preserve the committed training state while adopting the domain-cost fix."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM/'tools'),str(PROTO)]
os.environ.setdefault('XZ_ENGINE_BUILD',str(SIM/'build_rules1121'))
import torch
from migrate_rules1120 import fingerprints,sha,arguments
from rl_duel.checkpoint import write_json,engine_hashes,learner_hashes
from rl_duel.rules import snapshot,activate
from rl_duel.locking import RunLock
from rl_duel.rollout import BASELINE_ADAPTER_VERSION


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--version',default='v1.12.1');parser.add_argument('--build',default='build_rules1121')
    parser.add_argument('--archive',default='domain-cost-1121');parser.add_argument('--reason',default='Optional domain entry blast cannot start if an inserted HP payment leaves only one HP; diagnostic seed 6004554974')
    args=parser.parse_args();os.environ['XZ_ENGINE_BUILD']=str(SIM/args.build)
    run=SIM/'runs/ygo04-rules1120';archive=run/'repairs'/args.archive
    if archive.exists():raise RuntimeError('Repair already prepared; inspect the evidence and preflight instead')
    if any((run/n).exists() for n in ('pause.request','stop.request')):raise RuntimeError('Pause/stop request present')
    with RunLock(run.parent/f'{run.name}.lock'):
        archive.mkdir(parents=True);before=fingerprints(run)
        for name in ('latest.pt','critic.pt','ema.pt','status.json','preflight.json'):
            shutil.copy2(run/name,archive/name)
        shutil.copy2(SIM/'RULES.json',archive/'RULES.before.json')
        state=torch.load(run/'latest.pt',map_location='cpu',weights_only=True);p=state['progress'];old=p['rules']
        rules=snapshot(run)
        if rules['version']!=args.version:raise RuntimeError('Expected '+args.version)
        activate(rules)
        p['rules']=rules
        p.setdefault('rules_migrations',[]).append(dict(at=time.time(),update=p['updates'],before=old,after=rules,
            reason=args.reason,full_state_preserved=True,baseline_adapter=BASELINE_ADAPTER_VERSION))
        if args.version!='v1.12.1':
            write_json(archive/'previous-evaluation-records.json',dict(validations=p.get('validations',[]),ruler=p.get('ruler',[])))
            p['validations']=[];p['ruler']=[]
        p['evaluation_queue']=['validation','ruler']
        p['curriculum_streak']=dict(hp=p['current_hp'],passes=0,needed=p['target']['curriculum_consecutive_passes'])
        state.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes());torch.save(state,run/'latest.pt')
        for name in ('ema.pt',):
            data=torch.load(run/name,map_location='cpu',weights_only=True)
            data.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes());torch.save(data,run/name)
        # Keep immutable originals, then change only rule metadata on the exact
        # current-update evaluation snapshots (start_evaluation reuses these).
        for stem in ('policy','ema'):
            path=run/'checkpoints'/f'{stem}-{p["updates"]:06d}.pt'
            if path.exists():
                shutil.copy2(path,archive/path.name)
                data=torch.load(path,map_location='cpu',weights_only=True)
                data.update(engine_hashes=engine_hashes(),learner_hashes=learner_hashes());torch.save(data,path)
        status=json.loads((run/'status.json').read_text(encoding='utf-8'))
        pending=status.get('pending_validation')
        if pending:
            write_json(run/'validations'/f'interrupted-{pending["label"]}.json',dict(pending,interrupted=True,
                accepted=False,reason='Rules repair pause; incomplete games are not a completed validation',rules=old['version']))
        status.update(rules=rules,pending_validation=None,status='paused_for_rules_repair',curriculum_streak=p['curriculum_streak'])
        if args.version!='v1.12.1':status.update(last_validation=None,ruler=[])
        status.pop('error',None);write_json(run/'status.json',status)
        launch=json.loads((run/'launch.json').read_text(encoding='utf-8'));launch['env']['XZ_ENGINE_BUILD']=str(SIM/args.build)
        # Preserve the CURRENT committed recipe, including changes authorized
        # through another local trainer controller after the original migration.
        launch['argv']=arguments(run.name,p['recipe'])
        write_json(run/'launch.json',launch)
        after=fingerprints(run)
        if before!=after:raise AssertionError('Model/optimizer/critic/EMA/RNG changed during repair')
        manifest=PROTO/'artifacts'/args.version/'RULES.new.json'
        if not manifest.exists():manifest=PROTO/'artifacts/v1.12.0/RULES.new.json'
        shutil.copy2(manifest,SIM/'RULES.json')
        proof=dict(passed=True,at=time.time(),update=p['updates'],hp=p['current_hp'],before=before,after=after,
            old_rules=old,new_rules=rules,originals=str(archive),interrupted_validation=pending,
            next_seed=p['next_seed'],evaluation_count=p['evaluation_count'],acceptance_unchanged=True,recipe=p['recipe'],baseline_adapter=BASELINE_ADAPTER_VERSION)
        write_json(archive/'repair.json',proof);print(json.dumps(dict(passed=True,update=p['updates'],hp=p['current_hp'],rules=rules['version'])))


if __name__=='__main__':main()
