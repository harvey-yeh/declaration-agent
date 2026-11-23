"""Give a paused run's policy an LSTM memory in place (2026-11-13, user: 「LSTM直接接入主訓練並恢復主訓練」).

latest.pt and ema.pt become memory networks (ygo_trainer.with_memory: same weights, a fresh LSTM whose read-out is
zero, so play is unchanged at first); Adam gains empty moments for the new parameters (rl_duel.checkpoint
upgrade_optimizer); progress['network'] records the new configuration and parameter count. critic.pt is left alone
(the trainer loads its frozen encoder with restore). The originals are backed up first and a record is written.
The run must be paused (status paused_by_user) and no trainer may hold it.

python -X utf8 tools/add_memory_to_run.py --run runs/ygo04-rules1120 --memory 512 [--clone runs/ygo04-memdry]
--clone: instead of changing the run, write the converted files plus what a trainer needs into a new run folder
(a dry run of the asynchronous trainer before the real run is touched)."""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run',type=Path,required=True);p.add_argument('--memory',type=int,default=512);p.add_argument('--clone',type=Path)
    a=p.parse_args();run=a.run.resolve()
    status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
    if status.get('status')!='paused_by_user':raise SystemExit('The run must be paused by the user first')
    launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig'))
    os.environ['XUANZHAN_RULES_DIR']=status['rules']['directory'];os.environ['XZ_ENGINE_BUILD']=launch['env']['XZ_ENGINE_BUILD']
    sys.path.insert(0,str(SIM));sys.path.insert(0,str(SIM.parent/'prototype'))
    import torch
    import ygo_trainer as yt
    from rl_duel.checkpoint import weight_hash,upgrade_optimizer
    payloads={name:torch.load(run/name,map_location='cpu',weights_only=True) for name in ('latest.pt','ema.pt')}
    update=payloads['latest.pt']['progress']['updates']
    if payloads['ema.pt']['progress']['updates']!=update:raise SystemExit('latest.pt and ema.pt are of different generations')
    converted={}
    for name,payload in payloads.items():
        model,_=yt.with_memory(run/name,a.memory)
        new=dict(payload,network=model.config,model=model.state_dict(),weight_hash=weight_hash(model),optimizer=upgrade_optimizer(payload.get('optimizer'),model))
        new['progress']=dict(payload['progress'])
        new['progress']['network']=dict(architecture=model.architecture,**model.config,parameters=sum(x.numel() for x in model.parameters()))
        new['progress'].setdefault('memory_added',dict(update=update,memory=a.memory,at=time.strftime('%Y-%m-%d %H:%M:%S'),
                                                          previous_weight_hash=payload['weight_hash'],read_out='zero'))
        converted[name]=new
    if a.clone:
        clone=a.clone.resolve();clone.mkdir(parents=True,exist_ok=False);(clone/'checkpoints').mkdir()
        for name,new in converted.items():
            new['progress']['name']=clone.name;torch.save(new,clone/name)
        shutil.copyfile(run/'critic.pt',clone/'critic.pt')
        for path in sorted((run/'checkpoints').glob('policy-*.pt'))[-20:]:shutil.copyfile(path,clone/'checkpoints'/path.name)
        if (run/'human-learning').exists():shutil.copytree(run/'human-learning',clone/'human-learning')
        print(json.dumps(dict(clone=str(clone),update=update,memory=a.memory,network=converted['latest.pt']['progress']['network']),ensure_ascii=False))
        return
    backup=run/'diagnostics';backup.mkdir(exist_ok=True)
    for name in payloads:shutil.copyfile(run/name,backup/f'pre-memory-u{update:06d}-{name}')
    for name,new in converted.items():
        temp=run/(name+'.tmp');torch.save(new,temp);os.replace(temp,run/name)
    record=dict(at=time.strftime('%Y-%m-%d %H:%M:%S'),update=update,memory=a.memory,read_out='zero (play unchanged at first)',
                backups={name:str(backup/f'pre-memory-u{update:06d}-{name}') for name in payloads},
                previous={name:payloads[name]['weight_hash'] for name in payloads},now={name:converted[name]['weight_hash'] for name in payloads},
                network=converted['latest.pt']['progress']['network'],critic_untouched=True)
    (run/f'memory-added-u{update:06d}.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(record,ensure_ascii=False))


if __name__=='__main__':main()
