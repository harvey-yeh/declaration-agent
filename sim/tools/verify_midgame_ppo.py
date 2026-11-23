"""One real GPU PPO update with 20 fresh games including two sampled human midgames.

An engineering acceptance test only; never an A/B result, formal win rate or
training checkpoint for promotion. Kept separate from both pilot arms.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
SIM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SIM))
import midgame_ppo as pilot


def main():
    folder=pilot.ROOT/'acceptance';folder.mkdir(exist_ok=True)
    if (folder/'verification.json').exists():raise ValueError('Acceptance result already exists; do not overwrite it')
    plan=copy.deepcopy(pilot.read(pilot.ROOT/'plan.json'))
    plan.update(games_per_update=16,hell_games_per_update=4,concurrent=20,threads=2,train_seed_start=8_220_000_000)
    attempt=1
    while (pilot.yt.RUNS/f'midgame-ab01-acceptance-{attempt:02d}').exists():attempt+=1
    name=f'midgame-ab01-acceptance-{attempt:02d}';run=pilot.yt.RUNS/name
    (run/'checkpoints').mkdir(parents=True)
    payload=pilot.torch.load(pilot.ROOT/'source/latest.pt',map_location='cpu',weights_only=True)
    payload['progress']['name']=name
    payload['progress']['human_learning']=dict(protocol=pilot.PROTOCOL,scope='engineering_acceptance',arm='B',
        share=.1,stage=0,pool=plan['pool'],source_update=plan['source_update'],completed_updates=0)
    pilot.torch.save(payload,run/'latest.pt')
    for filename in ('ema.pt','critic.pt'):shutil.copyfile(pilot.ROOT/'source'/filename,run/filename)
    for path in (Path(plan['arms']['A']['run'])/'checkpoints').glob('policy-*.pt'):shutil.copyfile(path,run/'checkpoints'/path.name)
    pilot.write_json(folder/'config.json',dict(enabled=True))
    pilot.lower_priority();pilot.torch.set_num_threads(2)
    args=pilot.trainer_arguments(name,plan['source_recipe']);args.device='cuda'
    trainer=pilot.yt.Trainer(args)
    trainer.args.games_per_update=16;trainer.args.concurrent=20
    assert trainer.device.type=='cuda'
    try:
        result=pilot.train_step(trainer,plan,'B',0,pilot.MidgamePool(plan['pool']),folder)
        assert result['games']==20 and result['midgame_games']==2 and result['replayed_midgames']==2
        assert result['midgame_rows']>0 and result['optimizer_steps']>0
        assert result['weight_before']!=result['weight_after']
        result.update(engineering_acceptance_only=True,changes_pilot_arms=False,changes_main_training=False,device='cuda')
        pilot.write_json(folder/'verification.json',result)
        print(json.dumps(result,ensure_ascii=True))
    finally:trainer.stepper.shutdown(wait=True)


if __name__=='__main__':main()
