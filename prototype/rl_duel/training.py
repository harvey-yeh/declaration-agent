"""Checkpointed neural self-play and gated HP curriculum; never deploys a model."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
import copy
import gzip
import hashlib
import json
import math
import multiprocessing
import os
from pathlib import Path
import random
import shutil
import time
import numpy as np
import torch
from ai_lab import wilson,verify_policy
from .checkpoint import ROOT,save,load,weight_hash,state_hash,upgrade_optimizer,write_json,engine_hashes,learner_hashes,optimizer_hash
from .network import build,ARCHITECTURES
from .ppo import PPO,supervised_metrics,candidate_probabilities,agreement
from .human import HumanDataset
from .rollout import episode,BASELINE_ADAPTER_VERSION
from .locking import RunLock
from .devices import resolve,information,runtime_changes,synchronize
from .analysis import DEFAULT_MIX,classify_validations
from .protocol import LEGACY,resolve_protocol
from .rules import ENVIRONMENT as RULES_ENVIRONMENT,snapshot as rules_snapshot,activate as activate_rules,changed as rules_changed,label as rules_label
from . import cpu


def summarize(results):
    games=[item.get('result',item) for item in results];total=len(games)
    wins=sum(bool(g['learner_win']) for g in games)
    return dict(games=total,wins=wins,losses=sum(g['winner']==1-g['learner_seat'] for g in games),
                draws=sum(g['winner']=='draw' for g in games),unfinished=sum(g['unfinished'] for g in games),
                errors=sum(bool(g.get('error')) for g in games),win_rate=wins/total if total else 0,wilson95=wilson(wins,total))


def passes(report,required,target=.8):
    return report['games']==required and report['wins']/required>=target and report['unfinished']==0 and report['errors']==0


def consecutive_passes(progress,current,required,rate):
    """Passing formal validations in a row at the current HP, newest first. An interrupted attempt
    is skipped (it is redone on the same seeds); a failure or another HP level ends the streak."""
    count=0
    for record in reversed(progress['validations']):
        if record.get('interrupted') or not record.get('formal_budget',record.get('baseline_budget')==4):continue
        if record.get('hp')!=current or not passes(record['summary'],required,rate):break
        count+=1
    return count


def advance(progress,summary,target):
    """The persisted model and optimizer carry through every HP level. A level is passed after
    target['curriculum_consecutive_passes'] formal validations in a row (default 1) each reach the rate."""
    levels=target['curriculum_hp'];current=progress['current_hp'];index=levels.index(current)
    required=progress['evaluation_games'];rate=target.get('curriculum_win_rate',target['target_win_rate'])
    needed=target.get('curriculum_consecutive_passes',1)
    if not passes(summary,required,rate):
        # A failure ends the streak (consecutive_passes stops there); keep the reported streak in step (2026-11-07:
        # it used to keep showing the previous pass count after a failed validation).
        progress['curriculum_streak']=dict(hp=current,passes=0,needed=needed)
        return False
    # validate() appends this record to progress['validations'] before calling advance().
    streak=consecutive_passes(progress,current,required,rate) if needed>1 else 1
    progress['curriculum_streak']=dict(hp=current,passes=streak,needed=needed)
    if streak<needed:return False
    progress.setdefault('stage_history',[]).append(dict(hp=current,update=progress['updates'],consecutive_passes=streak,at=time.time()))
    if current not in progress['completed_stage_hps']:progress['completed_stage_hps'].append(current)
    if index+1<len(levels):progress['current_hp']=levels[index+1]
    return True


def adopt_curriculum(progress,target,allowed):
    """A reviewed HP-ladder change (levels, or how many validations in a row a level needs) keeps
    the model, HP and passed levels; everything else in the target is fixed."""
    same=lambda t:{k:v for k,v in t.items() if k not in ('curriculum_hp','curriculum_consecutive_passes')}
    levels=target['curriculum_hp'];current=progress['current_hp']
    if not allowed or same(progress['target'])!=same(target):raise ValueError('Target changed; start a separate experiment')
    if current not in levels or progress['completed_stage_hps']!=levels[:levels.index(current)]:
        raise ValueError('New HP ladder does not contain the current level after the levels already passed')
    progress.setdefault('target_history',[]).append(dict(update=progress['updates'],at=time.time(),before=progress['target']['curriculum_hp'],after=levels,
        consecutive_before=progress['target'].get('curriculum_consecutive_passes',1),consecutive_after=target.get('curriculum_consecutive_passes',1)))
    progress['target']=target


def save_rollout(path,rows):
    if not rows:return
    path=Path(path);temp=path.with_suffix('.tmp');offsets=np.cumsum([0]+[len(r['actions']) for r in rows])
    with temp.open('wb') as handle:
        np.savez_compressed(handle,state=np.stack([r['state'] for r in rows]),actions=np.concatenate([r['actions'] for r in rows]),
            offsets=offsets,choice=[r['choice'] for r in rows],logp=[r['logp'] for r in rows],value=[r['value'] for r in rows],
            reward=[r['reward'] for r in rows],advantage=[r.get('advantage',0) for r in rows],returns=[r.get('return',0) for r in rows],
            terminal=[r['terminal'] for r in rows],elapsed=[r['elapsed'] for r in rows],decision_steps=[r.get('decision_steps',int(r['elapsed']>0)) for r in rows])
    temp.replace(path)


def batches(pool,cases,out,label,capacity=None):
    """Feed cases lazily so CPU freed mid-batch (another experiment finished)
    joins at once: capacity() is re-read every 30 s and extra workers are added.
    Each case is seeded, so where it runs does not change the game."""
    queue=list(cases);results=[];inflight={};size=getattr(pool,'_max_workers',1)
    pools=[[pool,size]];extras=[]
    def fill():
        for entry in pools:
            while queue and sum(1 for p in inflight.values() if p is entry[0])<entry[1]:
                inflight[entry[0].submit(episode,queue.pop(0))]=entry[0]
    try:
        fill()
        while inflight:
            done,_=wait(inflight,timeout=30,return_when=FIRST_COMPLETED)
            for future in done:
                inflight.pop(future);results.append(future.result())
                write_json(out/(label+'-progress.json'),dict(completed=len(results),scheduled=len(cases),summary=summarize(results)))
            target=capacity() if capacity and queue else 0;total=sum(entry[1] for entry in pools)
            if target>total:target=min(target,total+cpu.affordable_workers())  # only as many as memory allows
            if target>total:
                extra=ProcessPoolExecutor(max_workers=target-total,mp_context=multiprocessing.get_context('spawn'))
                pools.append([extra,target-total]);extras.append(extra)
            fill()
    except KeyboardInterrupt:
        (out/'stop.request').touch()
        for future in inflight:future.cancel()
        raise
    finally:
        for extra in extras:extra.shutdown(wait=False,cancel_futures=True)
    # Stable update ordering is independent of worker scheduling.
    return sorted(results,key=lambda item:(item['result']['seed'],item['result']['learner_seat']))


class Pools:
    """One worker pool, rebuilt between updates when the rules copy or the CPU budget changes."""
    def __init__(self):self.key=None;self.pool=None;self.size=0
    def get(self,workers):
        key=(workers,os.environ.get(RULES_ENVIRONMENT));free=cpu.commit_free_gb()
        if self.pool and key==self.key and free is not None and free<cpu.RESERVE_GB/2:
            # Commit is nearly exhausted (it creeps up during a round): give some workers back before an allocation fails.
            smaller=max(1,self.size-math.ceil((cpu.RESERVE_GB/2-free)/cpu.WORKER_GB))
            if smaller<self.size:self.close();self.pool=ProcessPoolExecutor(max_workers=smaller,mp_context=multiprocessing.get_context('spawn'));self.size=smaller
        if key!=self.key:
            self.close();self.key=key
            workers=max(1,min(workers,cpu.affordable_workers()))  # the old pool is gone: its commit is free again
            self.pool=ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn'));self.size=workers
        return self.pool
    def close(self):
        if self.pool:self.pool.shutdown(wait=True);self.pool=None
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()


def busy(path):
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def reserve_holdout(out,target):
    registry=ROOT/'ai_lab/holdout-attempts';registry.mkdir(exist_ok=True)
    start=target['holdout_seed_start'];count=target['holdout_seed_count']
    while True:
        marker=registry/(str(start)+'.json')
        try:
            with marker.open('x',encoding='utf-8') as handle:json.dump(dict(experiment=out.name,start=start,seeds=count,method='neural_ppo'),handle)
            return start
        except FileExistsError:start+=count


def source_snapshot(out):
    folder=out/'source';folder.mkdir(exist_ok=True);manifest={}
    paths=list((ROOT/'rl_duel').glob('*.py'))+[ROOT/name for name in ('engine.py','cards.py','card_controls.py','ai_lab.py','runtime_paths.py','replay_journal.py')]
    for path in paths:
        relative=path.relative_to(ROOT);destination=folder/relative;destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,destination);manifest[str(relative)]=hashlib.sha256(path.read_bytes()).hexdigest()
    write_json(folder/'manifest.json',manifest)


# Optimizer-side PPO recipe per architecture; a run keeps its saved values unless overridden.
RECIPES={'mlp':dict(clip=.2,dual_clip=None,max_grad_norm=.5,value_weight=.5),
         'card_attention':dict(clip=.2,dual_clip=3.,max_grad_norm=1.,value_weight=.5)}


def apply_ppo_settings(args,trainer,progress):
    settings=dict(RECIPES[trainer.model.architecture],**{k:v for k,v in progress.get('ppo_settings',{}).items() if k in RECIPES['mlp']})
    for key in settings:
        value=getattr(args,key,None)
        if value is not None:settings[key]=None if key=='dual_clip' and value==0 else value
    for key,value in settings.items():setattr(trainer,key,value)
    trainer.epochs=args.epochs;trainer.minibatch=args.minibatch;trainer.advice=args.advice
    trainer.belief=args.belief;trainer.value_epochs=args.value_epochs
    progress['ppo_settings']=trainer.settings


def apply_hyperparameters(args,trainer,progress):
    previous=progress.get('training_hyperparameters',{})
    learning_rate=args.learning_rate if args.learning_rate is not None else trainer.optimizer.param_groups[0]['lr']
    entropy=args.entropy_coefficient if args.entropy_coefficient is not None else previous.get('entropy_coefficient',.01)
    weights=dict(zip(DEFAULT_MIX,args.opponent_weights)) if args.opponent_weights is not None else previous.get('opponent_weights',dict(DEFAULT_MIX))
    for group in trainer.optimizer.param_groups:group['lr']=learning_rate
    trainer.entropy=entropy
    progress['training_hyperparameters']=dict(learning_rate=learning_rate,entropy_coefficient=entropy,opponent_weights=weights)


def main():
    parser=argparse.ArgumentParser();identity=parser.add_mutually_exclusive_group(required=True)
    identity.add_argument('--name');identity.add_argument('--resume',type=Path)
    parser.add_argument('--init-from',type=Path,help='Compatible policy weights for a new run; optimizer starts fresh')
    parser.add_argument('--device',choices=('cpu','cuda','auto'),default='cpu')
    parser.add_argument('--rollout-device',choices=('cpu','cuda'),default='cpu',help='CPU is recommended for small per-decision inference')
    parser.add_argument('--allow-runtime-migration',action='store_true',help='Reviewed runtime-only port; preserves optimizer, progress and weights')
    parser.add_argument('--allow-training-migration',action='store_true',help='Reviewed credit-assignment change; preserve weights and Adam state, record recipe change')
    parser.add_argument('--updates',type=int,default=100,help='Additional PPO updates, also when resuming')
    parser.add_argument('--episodes-per-update',type=int,default=64);parser.add_argument('--workers',type=int,default=8)
    parser.add_argument('--warmup-episodes',type=int,default=8);parser.add_argument('--eval-every',type=int,default=10)
    parser.add_argument('--eval-seeds',type=int,default=24);parser.add_argument('--epochs',type=int,default=4)
    parser.add_argument('--minibatch',type=int,default=32);parser.add_argument('--seed',type=int,default=414)
    parser.add_argument('--learning-rate',type=float);parser.add_argument('--entropy-coefficient',type=float)
    parser.add_argument('--opponent-weights',type=float,nargs=4,metavar=('SELF','TEACHER','HISTORICAL','BASELINE'))
    parser.add_argument('--gae-clock',choices=('engine','decision'));parser.add_argument('--gae-lambda',type=float);parser.add_argument('--gamma',type=float)
    parser.add_argument('--human-dataset',type=Path)
    parser.add_argument('--human-start-ratio',type=float)
    parser.add_argument('--human-bc-weight',type=float)
    parser.add_argument('--human-bc-decay-updates',type=int)
    parser.add_argument('--human-pretrain-epochs',type=int)
    parser.add_argument('--evaluate-at-end',action='store_true',help='Fresh validation at the final update, even off the regular interval')
    parser.add_argument('--no-latest-pointer',action='store_true',help='Isolated diagnostics must not replace the production experiment pointer')
    parser.add_argument('--preserve-stop-request',action='store_true',help='Managed sessions must never clear a controller stop request')
    parser.add_argument('--max-decisions',type=int,default=4000);parser.add_argument('--baseline-budget',type=float,default=4)
    parser.add_argument('--advice',type=float,default=0.,help='Weight of the decision-time advice loss: push probability off options the player rules out')
    parser.add_argument('--tip-weights',help='JSON {item: weight} per player tip (tips.ITEMS, hold included); overrides --tips/--hold for those items')
    parser.add_argument('--tip-rewards',help='JSON {item: weight}: fixed weight of a tip bonus (+); the item penalty (-) keeps --tip-weights')
    parser.add_argument('--belief',type=float,default=0.,help='Weight of the auxiliary opponent-card guess; the true hidden cards are its training label only, never a policy input')
    parser.add_argument('--value-epochs',type=int,default=0,help='Extra critic-only passes over each batch after the PPO epochs')
    parser.add_argument('--hold',type=float,default=0.,help='Weight of the penalty for an own turn that spends hand cards without hurting the enemy')
    parser.add_argument('--tips',type=float,default=0.,help='Weight of the player-tip shaping (unused mind-steal, domain on a 9/10 summon); 0 only counts them')
    parser.add_argument('--hard-positions',type=Path,help='gzip JSON of midgame starts from lost validation games (rounds feedback)')
    parser.add_argument('--hard-start-ratio',type=float,default=0.,help='Share of each training batch started from --hard-positions (0-0.5)')
    parser.add_argument('--train-baseline-budget',type=float,help='Search seconds of the frozen Hell opponent in training games only (default --baseline-budget); validation and holdout keep --baseline-budget')
    parser.add_argument('--allow-rules-change',metavar='LABEL',help='Reviewed: start from --init-from weights trained under other rules; LABEL is recorded, e.g. "v1.9.1 → v1.9.2"')
    parser.add_argument('--cpu-schedule',action='store_true',help='Size workers before each update: weekday 18:00-02:00 half the CPU, otherwise all, shared by running experiments')
    parser.add_argument('--architecture',choices=tuple(ARCHITECTURES),help='Network for a new run without --init-from (default mlp)')
    parser.add_argument('--width',type=int,help='Card network width')
    parser.add_argument('--clip',type=float);parser.add_argument('--dual-clip',type=float,help='0 disables')
    parser.add_argument('--max-grad-norm',type=float);parser.add_argument('--value-weight',type=float)
    parser.add_argument('--upgo',action=argparse.BooleanOptionalAction,help='UPGO policy advantage; part of the credit-assignment protocol')
    parser.add_argument('--distill-from',type=Path,help='New run only: kickstart from a teacher network of any architecture')
    parser.add_argument('--distill-games',type=int,default=384);parser.add_argument('--distill-epochs',type=int,default=4)
    parser.add_argument('--validate-only',action='store_true',help='Rerun the validation at the current update (after an interrupted one); no training')
    parser.add_argument('--validation-number',type=int,help='With --validate-only: redo that interrupted seed block, so a paired arm keeps the same seeds')
    parser.add_argument('--allow-curriculum-change',action='store_true',help='Reviewed: resume under a new HP ladder in ai_lab/target.json; recorded in target_history')
    args=parser.parse_args()
    if args.allow_rules_change and not (args.init_from or args.distill_from):parser.error('--allow-rules-change only applies to --init-from or --distill-from')
    if (args.architecture or args.distill_from) and (args.resume or args.init_from):parser.error('--architecture/--distill-from start a new network; not with --resume or --init-from')
    if args.width and (args.architecture or 'mlp')=='mlp':parser.error('--width is for the card network')
    if min(args.distill_games,args.distill_epochs)<1:parser.error('Positive distillation counts required')
    for value in (args.clip,args.max_grad_norm,args.value_weight):
        if value is not None and not value>0:parser.error('PPO clip, gradient norm and value weight must be positive')
    if args.dual_clip is not None and args.dual_clip!=0 and args.dual_clip<=1:parser.error('Dual clip must exceed 1, or 0 to disable')
    resolve_protocol(clock=args.gae_clock,gamma=args.gamma,lam=args.gae_lambda,upgo=args.upgo)
    if args.validate_only and (not args.resume or args.updates!=0):parser.error('--validate-only needs --resume and --updates 0')
    if args.validation_number is not None and (not args.validate_only or args.validation_number<0):parser.error('--validation-number needs --validate-only')
    if not 0<=args.hard_start_ratio<=.5:parser.error('--hard-start-ratio must be within 0-0.5')
    if not 0<=args.tips<=.5 or not 0<=args.hold<=.5:parser.error('--tips and --hold must be within 0-0.5 (a win is worth 1)')
    try:args.tip_weights=json.loads(args.tip_weights) if args.tip_weights else {}
    except ValueError:parser.error('--tip-weights must be a JSON object')
    try:args.tip_rewards=json.loads(args.tip_rewards) if args.tip_rewards else {}
    except ValueError:parser.error('--tip-rewards must be a JSON object')
    from .tips import ITEMS
    for name,given in (('--tip-weights',args.tip_weights),('--tip-rewards',args.tip_rewards)):
        if not isinstance(given,dict) or any(k not in ITEMS or not isinstance(v,(int,float)) or not 0<=v<=.5 for k,v in given.items()):
            parser.error(name+': items from tips.ITEMS, each within 0-0.5 (a win is worth 1)')
    if not 0<=args.advice<=5:parser.error('--advice must be within 0-5')
    if not 0<=args.belief<=5 or not 0<=args.value_epochs<=4:parser.error('--belief must be within 0-5 and --value-epochs within 0-4')
    if args.hard_start_ratio and args.hard_positions and not args.hard_positions.exists():parser.error('--hard-positions file not found')
    if args.train_baseline_budget is not None and not 0<args.train_baseline_budget<=args.baseline_budget:parser.error('--train-baseline-budget must be positive and at most --baseline-budget')
    if min(args.updates+args.validate_only,args.episodes_per_update,args.workers,args.eval_every,args.eval_seeds,args.epochs,args.minibatch)<1:parser.error('Positive counts required')
    if args.eval_seeds>500:parser.error('Keep each evaluation seed block under 500')
    if args.resume and args.init_from:parser.error('Use --resume or --init-from, not both')
    import math
    for value in (args.learning_rate,args.entropy_coefficient):
        if value is not None and (not math.isfinite(value) or value<=0):parser.error('Positive finite hyperparameters required')
    if args.opponent_weights is not None and (any(not math.isfinite(v) or v<0 for v in args.opponent_weights) or sum(args.opponent_weights)<=0):parser.error('Invalid opponent weights')
    resolve(args.device)
    resolve(args.rollout_device)
    target=json.loads((ROOT/'ai_lab/target.json').read_text(encoding='utf-8'))
    if args.resume:out=args.resume.resolve()
    else:
        if Path(args.name).name!=args.name:parser.error('--name must be a folder name')
        out=ROOT/'ai_lab/neural'/args.name;out.mkdir(parents=True,exist_ok=False)
    with RunLock(out/'run.lock'):train(args,target,out)


def train(args,target,out):
    torch.set_num_threads(1);torch.manual_seed(args.seed);rng=random.Random(args.seed)
    device=resolve(args.device);runtime=information(device)
    verify_policy(ROOT/'baselines/hell_v1_9_1')
    # Workers import a per-run rules copy, so a game update cannot swap rules under a running batch.
    previous=load(out/'latest.pt',strict_engine=False)[1]['progress'].get('rules') if args.resume else None
    rules=previous if previous and Path(previous['directory']).exists() else rules_snapshot(out)
    activate_rules(rules)
    if args.resume:
        model,payload=load(out/'latest.pt')
        old_protocol=payload['progress'].get('training_protocol',dict(LEGACY))
        protocol=resolve_protocol(old_protocol,clock=args.gae_clock,gamma=args.gamma,lam=args.gae_lambda,upgo=args.upgo,resuming=True,allow_change=args.allow_training_migration)
        # A network.py change is resumable only as an added auxiliary head (old weights kept, checked below).
        changed=runtime_changes(payload.get('learner_hashes',{}),learner_hashes(),args.allow_runtime_migration or args.allow_training_migration,
                                also=('network.py',) if payload.get('added_heads') else ())
        if any(n in changed for n in ('human.py','replay_journal.py')) and not args.allow_training_migration:
            raise ValueError('Human data learning requires a reviewed --allow-training-migration')
        migrating=bool(changed or protocol!=old_protocol)
        if migrating:
            migration=out/'runtime-migrations'/str(time.time_ns());migration.mkdir(parents=True)
            shutil.copy2(out/'latest.pt',migration/'before.pt');source_snapshot(migration)
            write_json(migration/'migration.json',dict(changed_files=changed,from_hashes=payload['learner_hashes'],to_hashes=learner_hashes(),
                from_runtime=payload['progress'].get('runtime'),to_runtime=runtime,weight_hash=payload['weight_hash'],optimizer_preserved=True,
                kind='training_protocol' if args.allow_training_migration else 'runtime',training_protocol_before=old_protocol,training_protocol_after=protocol))
        model.to(device);trainer=PPO(model,epochs=args.epochs,minibatch=args.minibatch)
        load(out/'latest.pt',trainer,restore_rng=True);progress=payload['progress'];progress['rules']=rules
        apply_ppo_settings(args,trainer,progress)
        if migrating:
            cpu_reference=PPO(copy.deepcopy(model).cpu());cpu_reference.optimizer.load_state_dict(upgrade_optimizer(payload['optimizer'],cpu_reference.model))
            before_optimizer=optimizer_hash(cpu_reference.optimizer);after_optimizer=optimizer_hash(trainer.optimizer)
            # Added auxiliary heads (fixed-seed, not read by the policy) are the only weights allowed to be new.
            kept=state_hash({k:v for k,v in model.state_dict().items() if k in payload['model']})
            if before_optimizer!=after_optimizer or kept!=payload['weight_hash']:
                raise ValueError('Runtime migration changed policy weights or optimizer state')
            write_json(migration/'preservation.json',dict(weight_hash_before=payload['weight_hash'],weight_hash_after=weight_hash(model),
                added_heads=payload.get('added_heads',[]),kept_weights_hash=kept,
                optimizer_hash_before=before_optimizer,optimizer_hash_after=after_optimizer,updates=progress['updates'],current_hp=progress['current_hp'],
                training_protocol_before=old_protocol,training_protocol_after=protocol))
        if migrating:progress.setdefault('runtime_migrations',[]).append(dict(directory=str(migration),changed_files=changed,optimizer_preserved=True,
            training_protocol_before=old_protocol,training_protocol_after=protocol))
        if payload['python_rng'] is not None:rng.setstate(payload['python_rng'])
        progress['validations']=classify_validations(out,progress.get('validations',[]))
        if progress['target']!=target:adopt_curriculum(progress,target,args.allow_curriculum_change)
        if progress.get('certified'):raise ValueError('Certified run is immutable; start another experiment')
        if (out/'stop.request').exists() and not args.preserve_stop_request:(out/'stop.request').unlink()
    else:
        architecture=args.architecture or 'mlp'
        protocol=resolve_protocol(clock=args.gae_clock,gamma=args.gamma,lam=args.gae_lambda,upgo=architecture=='card_attention' if args.upgo is None else args.upgo)
        source_snapshot(out)
        model,parent=load(args.init_from,strict_engine=not args.allow_rules_change) if args.init_from else (build(architecture,dict(width=args.width) if args.width else None),None)
        model.to(device)
        trainer=PPO(model,epochs=args.epochs,minibatch=args.minibatch)
        progress=dict(method='neural_ppo',target=target,current_hp=target['curriculum_hp'][0],completed_stage_hps=[],
            updates=0,episodes=0,optimizer_steps=0,training_samples=0,warmup_completed=args.warmup_episodes==0,
            evaluation_count=0,evaluation_games=args.eval_seeds*2,next_train_seed=1000000000,certified=False,
            seed_protocol='training even >= 1e9; validation odd >= 2e9; sealed holdout independent',
            initial_weight_hash=weight_hash(model),validations=[],started=time.time(),training_protocol=protocol,rules=rules,
            network=dict(architecture=model.architecture,**model.config,parameters=sum(p.numel() for p in model.parameters())))
        apply_ppo_settings(args,trainer,progress)
        if parent and parent['engine_hashes']!=engine_hashes():
            progress['rules_inheritance']=dict(label=args.allow_rules_change,parent=str(args.init_from.resolve()),from_hashes=parent['engine_hashes'],
                                               to_hashes=engine_hashes(),to_version=rules['version'],recorded=time.time())
        save(out/'initial.pt',model,progress=progress,rng=rng)
        if parent:
            progress['parent_policy']=dict(path=str(args.init_from.resolve()),weight_hash=parent['weight_hash'],updates=parent['progress'].get('updates'),optimizer_restored=False)
            progress['next_train_seed']=max(1000000000,parent['progress'].get('next_train_seed',0))
            progress['next_train_seed']+=progress['next_train_seed']%2
            progress['evaluation_count']=parent['progress'].get('evaluation_count',0)
    apply_hyperparameters(args,trainer,progress)
    previous_human=progress.get('human_learning')
    human_path=getattr(args,'human_dataset',None) or (previous_human or {}).get('path')
    human=HumanDataset(human_path) if human_path else None
    if human:
        defaults=dict(start_ratio=.25,bc_weight=.05,bc_decay_updates=200,pretrain_epochs=2)
        recipe={k:getattr(args,'human_'+k,None) if getattr(args,'human_'+k,None) is not None else (previous_human or {}).get(k,v) for k,v in defaults.items()}
        if not 0<=recipe['start_ratio']<=.5 or not 0<=recipe['bc_weight']<=1 or recipe['bc_decay_updates']<1 or recipe['pretrain_epochs']<1:raise ValueError('Invalid human learning configuration')
        digest=hashlib.sha256((human.path/'manifest.json').read_bytes()).hexdigest()
        identity=dict(path=str(human.path),manifest_hash=digest,**recipe)
        different=not previous_human or any(previous_human.get(k)!=v for k,v in identity.items())
        if args.resume and different and not args.allow_training_migration:raise ValueError('New human data/recipe requires --allow-training-migration')
        if different:
            if args.resume and not migrating:
                migration=out/'runtime-migrations'/str(time.time_ns());migration.mkdir(parents=True)
                shutil.copy2(out/'latest.pt',migration/'before.pt');source_snapshot(migration)
                write_json(migration/'preservation.json',dict(kind='human_learning',weight_hash_before=payload['weight_hash'],weight_hash_after=weight_hash(model),
                    optimizer_hash_before=optimizer_hash(trainer.optimizer),optimizer_hash_after=optimizer_hash(trainer.optimizer),
                    from_recipe=previous_human,to_recipe=identity,updates=progress['updates']))
            if previous_human:progress.setdefault('human_learning_history',[]).append(copy.deepcopy(previous_human))
            progress['human_learning']=dict(identity,start_update=progress['updates'],stage=0,window=[],pretrain_completed=False)
    progress['training_protocol']=protocol
    # Training games may give the frozen opponent less search time; validation always uses --baseline-budget.
    train_budget=args.baseline_budget if args.train_baseline_budget is None else args.train_baseline_budget
    hard=json.loads(gzip.decompress(args.hard_positions.read_bytes())) if args.hard_positions and args.hard_start_ratio else []
    progress['collection_protocol']=dict(episodes_per_update=args.episodes_per_update,workers='cpu_schedule' if args.cpu_schedule else args.workers,
                                         train_baseline_budget=train_budget,hard_start_ratio=args.hard_start_ratio if hard else 0,
                                         hard_positions=len(hard),hard_pool=str(args.hard_positions) if hard else None)
    latest=out/'latest.pt';status_path=out/'status.json';stop=out/'stop.request';status=dict(progress,status='starting')
    progress['runtime']=runtime;progress['rollout_device']=args.rollout_device
    progress['session_id']=progress.get('session_id',0)+1
    if not args.no_latest_pointer:write_json(ROOT/'ai_lab/neural/latest-run.json',dict(directory=str(out),status_file=str(status_path)))
    configuration={k:str(v) if isinstance(v,Path) else v for k,v in vars(args).items()}
    write_json(out/'settings.json',configuration)
    write_json(out/f'settings-session-{progress["session_id"]}.json',configuration|{'torch':str(torch.__version__),'numpy':np.__version__})
    def persist(stage):
        status.update(progress);status['status']=stage;status['weight_hash']=weight_hash(model);status['updated']=time.time()
        write_json(status_path,status)
    save(latest,model,trainer,progress,rng);persist('training')
    if human and not progress['human_learning']['pretrain_completed'] and not stop.exists():
        persist('human_pretraining');save(out/f'human-before-{progress["session_id"]}.pt',model,trainer,progress,rng)
        def diagnostic():return dict(train=supervised_metrics(model,human.bc,human.value),heldout=supervised_metrics(model,human.rows('bc_validation'),human.rows('value_validation',True)))
        report=dict(before=diagnostic(),manifest_hash=progress['human_learning']['manifest_hash'],formal_strength_evidence=False)
        report['optimization']=trainer.imitate(human.bc,epochs=progress['human_learning']['pretrain_epochs'],value_rows=human.value)
        report['after']=diagnostic();progress['human_learning']['pretrain_completed']=True
        progress['human_learning']['pretraining']=report
        progress['supervised_optimizer_steps']=progress.get('supervised_optimizer_steps',0)+report['optimization']['optimizer_steps']
        write_json(out/f'human-pretraining-{progress["session_id"]}.json',report)
        save(latest,model,trainer,progress,rng);persist('training')
    def cases_for(update,count,mode=None):
        choices=[];history=sorted((out/'checkpoints').glob('policy-*.pt')) if (out/'checkpoints').exists() else []
        for n in range(count):
            seed=progress['next_train_seed'];progress['next_train_seed']+=2
            weights=progress['training_hyperparameters']['opponent_weights']
            selected=mode or rng.choices(list(weights),list(weights.values()))[0]
            if selected=='historical' and not history:selected='self'
            case=dict(seed=seed,seat=n%2,hp=progress['current_hp'],mode=selected,checkpoint=str(latest),
                      max_decisions=args.max_decisions,stop_file=str(stop),inference_device=args.rollout_device,
                      gae_clock=protocol['gae_clock'],gae_lambda=protocol['gae_lambda'],gamma=protocol['gamma'],upgo=protocol.get('upgo',False),tips=args.tips,hold=args.hold,tip_weights=args.tip_weights,tip_rewards=args.tip_rewards,
                      trace_path=str(out/'games'/f'session-{progress["session_id"]}'/f'u{update:06d}-s{seed}.json.gz'))
            if selected=='historical':case['historical']=str(rng.choice(history))
            if selected=='baseline':case['baseline_budget']=train_budget
            if human and mode is None and n<int(count*progress['human_learning']['start_ratio']):
                case.update(mode='human',human_position=human.choose_start(rng,progress['human_learning']['stage']),baseline_budget=train_budget)
                case['seat']=case['human_position']['human']
                case.pop('historical',None)
            elif hard and mode is None and n>=count-int(count*args.hard_start_ratio):
                # The tail of each batch replays the champion's own lost validation games from a late turn.
                case.update(mode='hard',human_position=rng.choice(hard),baseline_budget=train_budget)
                case['seat']=case['human_position']['human'];case.pop('historical',None)
            choices.append(case)
        return choices
    def evaluation(pool,label,start,seeds,stride=1):
        persist(label);cases=[]
        for seed in range(start,start+seeds*stride,stride):
            for seat in (0,1):
                cases.append(dict(seed=seed,seat=seat,hp=progress['current_hp'],mode='baseline',checkpoint=str(latest),
                    baseline_budget=args.baseline_budget,evaluation=True,deterministic=True,shaping=0,
                    gae_clock=protocol['gae_clock'],gae_lambda=protocol['gae_lambda'],gamma=protocol['gamma'],
                    max_decisions=args.max_decisions,stop_file=str(stop),inference_device=args.rollout_device,
                    trace_path=str(out/'evaluations'/label/f's{seed}-seat{seat}.json.gz')))
        results=batches(pool,cases,out,label,capacity);summary=summarize(results)
        record=dict(hp=progress['current_hp'],update=progress['updates'],seed_start=start,seeds=seeds,seed_stride=stride,
            baseline_budget=args.baseline_budget,formal_budget=args.baseline_budget==4,policy='argmax',weight_hash=weight_hash(model),summary=summary)
        record['interrupted']=stop.exists()
        record['baseline_adapter_version']=BASELINE_ADAPTER_VERSION
        record['training_protocol']=dict(protocol)
        record['quality_errors']=sum(bool(r['result'].get('error')) and r['result']['error']!='stop_requested' for r in results)
        write_json(out/(label+'.json'),dict(**record,games=[r['result'] for r in results]));return record
    def worker_count():
        if not args.cpu_schedule:return args.workers
        others=sum(busy(path) for path in (ROOT/'ai_lab/neural').glob('*/run.lock') if path.resolve()!=(out/'run.lock').resolve())
        return cpu.workers(running=others+1)
    # Only scheduled runs can grow mid-batch; a fixed --workers run keeps its size.
    capacity=worker_count if args.cpu_schedule else None
    def follow_rules():
        # Adopt a live game update only between updates, and record it so every result stays attributable.
        nonlocal human
        current=progress['rules']
        if not rules_changed(current):return
        before=engine_hashes();new=rules_snapshot(out);activate_rules(new);after=engine_hashes()
        record=dict(update=progress['updates'],at=time.time(),label=rules_label(current,new),from_directory=current['directory'],to_directory=new['directory'],
                    from_hashes=before,to_hashes=after,fingerprint_changed=before!=after)
        if human and human.manifest['engine_hashes']!=after:
            human=None;record['human_learning_disabled']=True
            progress['human_learning']['disabled']=record['label']+'：人類資料集依舊規則建立，重建前暫停使用'
        progress['rules']=new;progress.setdefault('rules_history',[]).append(record)
        save(latest,model,trainer,progress,rng);persist('rules_updated')
    def validate(pool,update,number=None):
        save(out/'checkpoints'/f'policy-{update:06d}.pt',model,progress=progress,rng=rng)
        if number is None:number=progress['evaluation_count'];label=f'validation-{number:04d}'
        else:label=f'validation-{number:04d}-redo-{time.time_ns()}'  # same seeds as an interrupted block; the original file stays
        progress['evaluation_count']=max(progress['evaluation_count'],number+1)
        progress['evaluation_games']=args.eval_seeds*2
        seed_base=2000000001 if args.baseline_budget==4 else 4000000001
        record=evaluation(pool,label,seed_base+number*2000,args.eval_seeds,stride=2)
        progress['validations'].append(record)
        if stop.exists():
            save(latest,model,trainer,progress,rng);return 'stopped'
        if args.baseline_budget==4 and advance(progress,record['summary'],target):
            save(latest,model,trainer,progress,rng)
            if progress['completed_stage_hps']==target['curriculum_hp']:
                holdout=evaluation(pool,f'holdout-{number:04d}',reserve_holdout(out,target),target['holdout_seed_count'])
                progress['holdout']=holdout
                if passes(holdout['summary'],target['holdout_games'],target['target_win_rate']):
                    progress['certified']=True;persist('passed_not_deployed');return 'certified'
        save(latest,model,trainer,progress,rng);persist('training')
    def distill(pool):
        # The teacher only generates self-play states and its full candidate
        # distributions; these supervised steps are recorded apart from PPO.
        teacher,source=load(args.distill_from,strict_engine=not args.allow_rules_change)
        folder=out/'distillation';folder.mkdir(exist_ok=True);copy_path=folder/'teacher.pt'
        save(copy_path,teacher,progress=dict(source=str(args.distill_from.resolve()),weight_hash=source['weight_hash']))
        cases=[]
        for n in range(args.distill_games):
            seed=progress['next_train_seed'];progress['next_train_seed']+=2
            cases.append(dict(seed=seed,seat=n%2,hp=progress['current_hp'],mode='self',checkpoint=str(copy_path),max_decisions=args.max_decisions,
                              stop_file=str(stop),inference_device=args.rollout_device,gae_clock=protocol['gae_clock'],gae_lambda=protocol['gae_lambda'],
                              gamma=protocol['gamma'],trace_path=str(folder/'games'/f's{seed}.json.gz')))
        results=batches(pool,cases,out,'distillation',capacity)
        if stop.exists():return
        bad=[r['result'] for r in results if r['result']['error'] and r['result']['error'] not in ('episode_limit','episode_time_limit')]
        if bad:write_json(out/'rejected-episodes.json',bad);raise RuntimeError('Rejected environment action during distillation; inspect rejected-episodes.json')
        teacher.to(device).eval();train_rows=[];heldout=[]
        for n,item in enumerate(results):(heldout if n%10==0 else train_rows).extend(item['rows'])
        rows=train_rows+heldout
        for start in range(0,len(rows),512):
            batch=rows[start:start+512];probabilities=candidate_probabilities(teacher,batch).cpu().numpy();offset=0
            for row in batch:row['teacher']=probabilities[offset:offset+len(row['actions'])];offset+=len(row['actions'])
        before=agreement(model,heldout);metrics=trainer.distill(train_rows,args.distill_epochs);after=agreement(model,heldout)
        progress['distillation']=dict(completed=True,teacher=str(args.distill_from.resolve()),teacher_weight_hash=source['weight_hash'],
            teacher_architecture=teacher.architecture,teacher_updates=source['progress'].get('updates'),games=len(results),samples=len(train_rows),
            heldout_samples=len(heldout),agreement_before=before,agreement_after=after,optimization=metrics,
            teacher_selfplay=summarize(results),formal_strength_evidence=False,finished=time.time())
        progress['supervised_optimizer_steps']=progress.get('supervised_optimizer_steps',0)+metrics['optimizer_steps']
        write_json(folder/'report.json',progress['distillation']);save(folder/'student.pt',model,progress=progress,rng=rng)
        save(latest,model,trainer,progress,rng);persist('training')
    try:
        with Pools() as pools:
            pool=pools.get(worker_count())
            if args.distill_from and not progress.get('distillation',{}).get('completed') and not stop.exists():
                persist('distilling');distill(pool)
                if stop.exists():persist('stopped');return
            if not stop.exists() and not progress['warmup_completed'] and args.warmup_episodes:
                persist('teacher_warmup');results=batches(pool,cases_for(0,args.warmup_episodes,'warmup'),out,'warmup')
                if stop.exists():persist('stopped');return
                rows=[row for item in results if item['result']['error'] is None for row in item['rows']]
                if not rows:raise RuntimeError('Teacher warmup produced no valid experience')
                progress['warmup_metrics']=trainer.imitate(rows,epochs=2);progress['warmup_completed']=True
                progress['episodes']+=len(results);progress['warmup_weight_hash']=weight_hash(model)
                save(out/'warmup.pt',model,progress=progress,rng=rng);save(latest,model,trainer,progress,rng)
            if args.validate_only and not stop.exists():
                # Redo an interrupted end-of-batch validation without training.
                outcome=validate(pool,progress['updates'],args.validation_number)
                if outcome!='certified':persist('stopped' if outcome=='stopped' else 'batch_complete_target_not_met')
                return
            for index in range(args.updates):
                if stop.exists():persist('stopped');break
                follow_rules();workers=worker_count();pool=pools.get(workers)
                update=progress['updates']+1;persist('collecting');batch_started=time.perf_counter()
                cases=cases_for(update,args.episodes_per_update)
                results=batches(pool,cases,out,f'update-{update:06d}',capacity)
                collection_seconds=time.perf_counter()-batch_started
                if stop.exists():persist('stopped');break
                bad=[r['result'] for r in results if r['result']['error'] and r['result']['error'] not in ('episode_limit','episode_time_limit')]
                if bad:write_json(out/'rejected-episodes.json',bad);raise RuntimeError('Rejected environment action; inspect rejected-episodes.json')
                rows=[row for item in results for row in item['rows']];save_rollout(out/'last-rollout.npz',rows)
                before=weight_hash(model);synchronize(device);update_started=time.perf_counter()
                h=progress.get('human_learning',{})
                bc_weight=h.get('bc_weight',0)*max(0.,1-(update-h.get('start_update',update))/h.get('bc_decay_updates',1))
                metrics=trainer.update(rows,human.bc if human else None,bc_weight);synchronize(device);update_seconds=time.perf_counter()-update_started;after=weight_hash(model)
                # Two arms share one 8 GB GPU; a cached peak left by one update made the other page to host memory (round 22).
                if device.type=='cuda':torch.cuda.empty_cache()
                if human:
                    branch=[r['result'] for r in results if r['result']['mode']=='human']
                    h['last_summary']=summarize(branch);h['window']=(h['window']+branch)[-64:]
                    if h['stage']<2 and len(h['window'])>=20 and passes(summarize(h['window']),len(h['window'])):
                        h.setdefault('stage_history',[]).append(dict(stage=h['stage'],update=update,summary=summarize(h['window'])))
                        h['stage']+=1;h['window']=[]
                counts=Counter()
                for item in results:counts.update(item['result'].get('tips',{}))
                metrics.update({'tip_'+key:value for key,value in counts.items()},tip_weight=args.tips,hold_weight=args.hold,advice_weight=args.advice,tip_weights=args.tip_weights,tip_rewards=args.tip_rewards,
                               belief_weight=args.belief,value_epochs=args.value_epochs,value_weight=trainer.value_weight)
                metrics.update(collection_seconds=collection_seconds,update_seconds=update_seconds,batch_seconds=time.perf_counter()-batch_started,
                               workers=workers,cpu_share=cpu.share() if args.cpu_schedule else None,rules_version=progress['rules']['version'])
                progress.update(updates=update,episodes=progress['episodes']+len(results),optimizer_steps=progress['optimizer_steps']+metrics['optimizer_steps'],
                    training_samples=progress['training_samples']+len(rows),last_metrics=metrics,last_training_summary=summarize(results),
                    weight_hash_before=before,weight_hash_after=after,weights_changed=before!=after)
                save(latest,model,trainer,progress,rng);persist('training')
                with (out/'metrics.jsonl').open('a',encoding='utf-8') as handle:
                    handle.write(json.dumps(dict(update=update,hp=progress['current_hp'],metrics=metrics,weight_before=before,weight_after=after,summary=summarize(results),
                        training_protocol=dict(protocol),collection_protocol=progress['collection_protocol'],
                        human_learning=None if not human else dict(stage=h['stage'],summary=h['last_summary'],bc_weight=bc_weight),
                        game_traces=[str(Path(case['trace_path']).relative_to(out)) for case in cases]))+'\n')
                print(json.dumps(dict(update=update,hp=progress['current_hp'],episodes=progress['episodes'],samples=len(rows),weights_changed=before!=after,metrics=metrics)),flush=True)
                if update%args.eval_every==0 or args.evaluate_at_end and index==args.updates-1:
                    outcome=validate(pool,update)
                    if outcome=='stopped':persist('stopped');break
                    if outcome=='certified':break
            else:persist('batch_complete_target_not_met')
    except KeyboardInterrupt:persist('interrupted')
    except Exception as exc:
        status['error']=type(exc).__name__+': '+str(exc);persist('error');raise
    finally:
        save(latest,model,trainer,progress,rng);status['finished']=time.time();write_json(status_path,status)
        print(json.dumps(dict(directory=str(out),status=status['status'],updates=progress['updates'],current_hp=progress['current_hp'],certified=progress['certified'])),flush=True)


if __name__=='__main__':main()
