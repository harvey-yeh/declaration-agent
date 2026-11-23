"""Isolated, paired PPO curriculum pilot. Never promotes a model or changes the main run.

Both arms use the same synchronous budget. A uses standard openings in the course
slots; B uses fresh hidden-information samples from the human midgame train split.
The course opponent is the unchanged C++ old Hell in BOTH arms. The main async
run continues separately. No recorded human moves enter the PPO trajectories.
"""
import argparse
import copy
from datetime import datetime, timedelta, timezone
import gc
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
import traceback
import uuid

if __name__=='__mp_main__':
    # Validation workers use the CPU-only venv, as train_ygo.py does.
    import site
    own=site.getsitepackages()
    sys.path[:]=own+[p for p in sys.path if p not in own and 'site-packages' not in p.replace('\\','/').lower()]

SIM=Path(__file__).resolve().parent;PROTO=SIM.parent/'prototype'
os.environ.setdefault('OMP_NUM_THREADS','2');os.environ.setdefault('MKL_NUM_THREADS','2')
# The C++ build must carry the pool's rules (2026-11-11: build_rules1121 for v1.12.1); prepare() records it in the plan and
# run() refuses any other build.
os.environ.setdefault('XZ_ENGINE_BUILD',str(SIM/'build_midgame'))
sys.path.insert(0,str(SIM));sys.path.insert(0,str(PROTO))
import numpy as np
import torch
import ygo_trainer as yt
import xz_engine
from rl_duel.checkpoint import load,weight_hash,optimizer_hash,state_hash,write_json
from types import SimpleNamespace
from rl_duel.locking import RunLock
from rl_duel.midgame_pool import MidgamePool
from replay_journal import restore_state
from tools.paired_eval import lower_priority,mcnemar
from pilot_resources import ResourceGuard,MIN_RAM_GIB,CHECK_SECONDS,GPU_FRACTION

PROTOCOL='midgame-ppo-ab-v1'
ROOT=PROTO/'ai_lab/midgame/ppo-ab-01'
TRAIN_SEED=8_210_000_000
EVAL_SEED=9_310_000_001
SUITE=PROTO/'ai_lab/concepts/suite-v1.private.json.gz'
ARM_NAMES=('A','B')
RESOURCE_GUARD=None


def stamp():return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')


def read(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:return default


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def gzip_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False).encode('utf-8'),compresslevel=1));temporary.replace(path)


def stopped(folder,plan):
    source=Path(plan['source_run']);status=read(source/'status.json',{})
    return ((folder/'stop.request').exists() or not read(folder/'config.json',{}).get('enabled') or
            status.get('status') in ('paused_by_user','stopped_by_user') or
            any((source/name).exists() for name in ('stop.request','pause.request')))


class UserPaused(RuntimeError):pass
class ResourcePaused(UserPaused):pass


def check_stop(folder,plan):
    if stopped(folder,plan):raise UserPaused('User stopped or paused training')
    if (folder/'resource-pause.json').exists() or (RESOURCE_GUARD is not None and RESOURCE_GUARD.pause.is_set()):
        raise ResourcePaused('Pilot resource protection requested a pause')


def pause_control(folder,plan):
    config=read(folder/'config.json',{})
    source=Path(plan['source_run']);main=read(source/'status.json',{})
    user_stop=main.get('status') in ('paused_by_user','stopped_by_user') or any((source/n).exists() for n in ('pause.request','stop.request'))
    reloading=bool(config.get('reload_pending')) and not user_stop
    config['enabled']=False
    if not reloading:config['reload_pending']=False
    write_json(folder/'config.json',config)
    return 'reloading' if reloading else 'paused_by_user'


def course_indices(count,share,seed,total=None):
    if count<=0 or not 0<=share<=.2:raise ValueError('Invalid pilot size/share')
    return set(random.Random(seed).sample(range(count),round((total or count)*share)))


def trainer_arguments(name,recipe):
    # Reuse the actual trainer parser, so PPO defaults cannot silently drift.
    mapping={'advice':'advice-weight','encourage':'encourage-weight'}
    flags=['--name',name,'--sync','--eval-workers','0','--baseline-workers','0','--baseline-workers-day','0',
           '--cpp-threads','2','--gpu-memory-fraction','0.35']
    excluded={'collection','tips','guided_tries','guided_rules','per_turn_rules','rule_rates','baseline_workers',
              'baseline_workers_day','eval_workers','gamma','gae_lambda','upgo','decoupled_ppo','eval_priority',
              'evaluation_protocol','eval_backend','eval_concurrent','eval_gpu_memory_fraction',
              'human_pool','human_share','human_stage'}
    for key,value in recipe.items():
        if key in excluded or value is None:continue
        if key=='enemy_hp_extra' and value=='auto':value=0
        flags.extend(['--'+mapping.get(key,key.replace('_','-')),str(value)])
    flags+=['--guided-tries','0']
    flags+=['--concurrent','64']
    if not recipe.get('decoupled_ppo',True):flags+=['--no-decoupled']
    return yt.parse_arguments(flags)


def prepare(folder=ROOT,source=None,pool=None,updates=30,stage=0,share=.1,suite=None,arms_prefix=None,seed_offset=0):
    """Pilot 2 (2026-11-11) made the design explicit: --stage (0: <=5 human moves left ... 2: all positions), --share
    (course share of the main slots, <= 0.2), --suite (the concept exam, built under the pool's rules), --arms-prefix
    (run names <prefix>-A/-B), --seed-offset (fresh seeds for a new pilot). Pilot 1 was stage 0, share 0.1, 30 updates."""
    folder=Path(folder).resolve()
    if (folder/'plan.json').exists():return read(folder/'plan.json')
    if folder.exists() and any(folder.iterdir()):raise ValueError('Use a new empty pilot folder')
    if not 0<=share<=.2 or stage not in (0,1,2):raise ValueError('share in [0, 0.2], stage in 0..2')
    focus=read(PROTO/'ai_lab/reporting/focus.json',{})
    source=Path(source or focus['run']).resolve();pool=Path(pool or read(PROTO/'ai_lab/midgame/active-pool.json')['pool']).resolve()
    suite=Path(suite or SUITE).resolve();arms_prefix=arms_prefix or 'midgame-'+folder.name.replace('ppo-','').replace('-','')
    if read(source/'status.json',{}).get('status')!='training':raise UserPaused('Main training is not running')
    MidgamePool(pool)  # rules, integrity and source separation checked before cloning.
    from replay_journal import rule_hashes
    exam_suite=json.loads(gzip.decompress(suite.read_bytes()))
    if exam_suite['rules']!=rule_hashes():raise ValueError('Concept suite was built under other rules')
    if read(source/'status.json',{}).get('rules',{}).get('hashes') not in (None,rule_hashes()):raise ValueError('Main run rules differ from the current Python rules')
    folder.mkdir(parents=True,exist_ok=True);snapshot=folder/'source';snapshot.mkdir()
    for name in ('updates','concepts','private-games','private-starts','failures','interventions'):(folder/name).mkdir(exist_ok=True)
    for attempt in range(5):
        for name in ('latest.pt','ema.pt','critic.pt'):shutil.copyfile(source/name,snapshot/name)
        payloads={name:torch.load(snapshot/name,map_location='cpu',weights_only=True) for name in ('latest.pt','ema.pt','critic.pt')}
        versions=[payloads[n]['progress']['updates'] for n in ('latest.pt','ema.pt')]+[payloads['critic.pt']['updates']]
        if len(set(versions))==1:break
        if attempt==4:raise RuntimeError('Could not capture one consistent policy/EMA/critic generation')
        time.sleep(2)
    base=payloads['latest.pt'];recipe=base['progress']['recipe']
    if base.get('optimizer') is None or payloads['critic.pt'].get('optimizer') is None:raise ValueError('Saved Adam states required')
    plan=dict(protocol=PROTOCOL,created=stamp(),source_run=str(source),source_update=versions[0],source_name=source.name,
              source_files={n:digest(snapshot/n) for n in payloads},source_weight_hash=base['weight_hash'],
              source_recipe=recipe,pool=str(pool),pool_sha256=digest(pool/'manifest.json'),share=share,stage=stage,
              suite=str(suite),suite_sha256=digest(suite),engine_build=str(Path(xz_engine.__file__).resolve().parent),
              engine_sha256=digest(xz_engine.__file__),rules=rule_hashes(),arms_prefix=arms_prefix,seed_offset=seed_offset,
              updates=updates,games_per_update=256,hell_games_per_update=64,concurrent=64,threads=2,
              train_seed_start=TRAIN_SEED+seed_offset,eval_seed_start=EVAL_SEED+seed_offset,eval_seeds=48,hp=base['progress']['current_hp'],
              course_opponent='frozen_cpp_hell_0.5_seconds_both_arms',collection='paired_sync',
              main_collection_unchanged=True,formal_gates_unchanged=True,auto_promote=False,arms={})
    history=sorted((source/'checkpoints').glob('policy-*.pt'))[-recipe.get('history_window',20):]
    for arm in ARM_NAMES:
        name=f'{arms_prefix}-{arm}';destination=yt.RUNS/name
        if destination.exists():raise ValueError('Pilot arm already exists: '+str(destination))
        (destination/'checkpoints').mkdir(parents=True)
        cloned=copy.deepcopy(base);cloned['progress']['name']=name
        cloned['progress']['human_learning']=dict(protocol=PROTOCOL,scope='isolated_ab',arm=arm,
            share=share if arm=='B' else 0.,stage=stage,pool=str(pool),source_update=versions[0],completed_updates=0,
            source_next_seed=base['progress']['next_seed'],training_seed_namespace=TRAIN_SEED+seed_offset)
        torch.save(cloned,destination/'latest.pt')
        for n in ('ema.pt','critic.pt'):shutil.copyfile(snapshot/n,destination/n)
        for path in history:shutil.copyfile(path,destination/'checkpoints'/path.name)
        plan['arms'][arm]=dict(name=name,run=str(destination))
    write_json(folder/'plan.json',plan);write_json(folder/'config.json',dict(enabled=False))
    write_json(folder/'status.json',dict(protocol=PROTOCOL,status='prepared',updated=stamp(),round=0,arms={}))
    return plan


def verify_replay(record):
    """Replay executed commands in C++ without invoking any policy or reading a human move."""
    game=xz_engine.Game.from_state(record['initial_state'])
    for command in record['commands']:
        kind=command['type']
        if kind=='timer':game.timer(game.state()['stack'][-1]['deadline']+.001)
        elif kind=='action':game.transact(command['actor'],command['action'])
        elif kind in ('pass','guess_rejected'):continue
        else:raise ValueError('Rejected or unknown command in fresh game: '+kind)
    state=game.state();expected=record['final_state']
    for key in ('winner','round','turn','version','cards','players','random_state'):
        if state.get(key)!=expected.get(key):raise ValueError('Fresh midgame replay mismatch: '+key)
    if [p['hp'] for p in state['players']]!=record['result']['hp']:raise ValueError('Fresh replay HP mismatch')
    return len(record['commands'])


def collect(trainer,plan,arm,round_number,pool,folder):
    """Fresh complete games only; exactly the same counts/opponents in the two arms."""
    a=trainer.args;n=plan['games_per_update'];extra=plan['hell_games_per_update'];total=n+extra;attempt=uuid.uuid4().hex[:10]
    seed_base=plan['train_seed_start']+round_number*10000
    rng=random.Random(seed_base);course=course_indices(n,plan['share'],seed_base,total=total)
    opponent=trainer.opponent_net() if a.versus_share>0 else trainer.model
    runner=xz_engine.Runner(plan['threads']);runner.opponent_states=True;runner.record_trace=True
    runner.advice=trainer.advice_on;runner.offer_rules=trainer.offer_rules;runner.per_turn_rules=trainer.per_turn_rules
    knowledge=read(PROTO/'baselines/hell_v1_9_1/knowledge.json');runner.set_hell(knowledge,a.cpp_hell_budget,a.cpp_hell_step)
    specs=[]
    # All draws are independent of treatment and finishing order.
    for i in range(total):
        seed=seed_base+2*i;seat=rng.randrange(2);versus=rng.random()<a.versus_share
        enemy_hp=10+(rng.randint(1,trainer.enemy_hp_extra()) if rng.random()<a.enemy_hp_share else 0)
        position=pool.choose(seed,stage=plan['stage']) if i in course else None
        # Keep the recorded learner seat even in A's corresponding opening, so only the start changes.
        if position is not None:seat=position['actor']
        specs.append(dict(index=i,seed=seed,seat=seat,versus=versus,enemy_hp=enemy_hp,
                          course=i in course,hell=i in course or i>=n,position=position))
    by_seed={s['seed']:s for s in specs};queue=list(specs);finished=[];journal=[];positions={};replay_commands=0
    def launch(count):
        nonlocal queue
        part,queue=queue[:count],queue[count:]
        normal=[s for s in part if not(arm=='B' and s['course'])]
        if normal:runner.start([s['seed'] for s in normal],[plan['hp']]*len(normal),[s['seat'] for s in normal],
            [s['versus'] and not s['hell'] for s in normal],a.shaping,4000,[s['hell'] for s in normal],[s['enemy_hp'] for s in normal])
        mid=[s for s in part if arm=='B' and s['course']]
        for s in mid:
            position=s['position'];positions[s['seed']]=position
            runner.start_positions([position],[s['seed']],[s['seat']],hell=True,versus=True,shaping=a.shaping,max_decisions=4000)
    launch(plan['concurrent']);started=time.time();decisions=0
    while True:
        check_stop(folder,plan)
        done=runner.collect()
        for game in done:
            spec=by_seed[game['result']['seed']];result=game['result']
            if game['failure'] or result.get('error') or result.get('unfinished'):
                gzip_json(folder/'failures'/f'{arm}-r{round_number:03d}-s{spec["seed"]}-{attempt}.json.gz',
                          dict(result=result,failure=game['failure'],commands=game['trace'],position=spec['position'],final_state=game['final_state']))
                raise RuntimeError('Fresh pilot game failed: '+str(result.get('error') or game['failure'] or 'unfinished'))
            if arm=='B' and spec['course']:
                record=dict(protocol=PROTOCOL,initial_state=spec['position']['world'],initial_memories=spec['position']['memories'],
                            result=result,commands=game['trace'],final_state=game['final_state'],source_group=spec['position']['source_group'])
                replay_commands+=verify_replay(record)
                gzip_json(folder/'private-games'/f'{arm}-r{round_number:03d}-s{spec["seed"]}-{attempt}.json.gz',record)
            # Trace data never enters PPO inputs; the full critic's opponent views stay training-only.
            game.pop('trace',None);game.pop('final_state',None)
            if spec['course']:game['versus']=False
            game['_pilot']=dict(course=spec['course'],midgame=arm=='B' and spec['course'],background_hell=spec['index']>=n)
            finished.append(game);journal.append(dict(seed=spec['seed'],course=spec['course'],midgame=game['_pilot']['midgame'],
                learner_seat=spec['seat'],winner=result['winner'],source_group=spec['position']['source_group'] if spec['course'] else None))
        if done:launch(len(done))
        if done:
            state=read(folder/'status.json',{})
            state['collection']=dict(arm=arm,round=round_number+1,completed=len(finished),total=total,
                decisions=decisions,seconds=round(time.time()-started,1))
            publish(folder,plan,state)
        if not runner.active():
            if queue:launch(plan['concurrent']);continue
            break
        batch=runner.batch();choice,logp,value,forced=yt.infer_batch(batch,[trainer.model,opponent],trainer.rng,0.,None)
        assert not any(forced)
        runner.act(choice,logp,value,forced);decisions+=len(choice)
    if len(finished)!=total:raise RuntimeError('Pilot collection did not complete its exact budget')
    gzip_json(folder/'private-starts'/f'{arm}-r{round_number:03d}-{attempt}.json.gz',dict(positions=positions,results=journal))
    items=[];hell_items=[];mid_rows=0
    for game in sorted(finished,key=lambda g:g['result']['seed']):
        trajectories=yt.game_trajectories(game,trainer.model);rows=[r for trajectory,_ in trajectories for r in trajectory]
        if game['_pilot']['midgame']:mid_rows+=len(rows)
        item=dict(game=game,rows=rows,trajs=trajectories,lag=0)
        (hell_items if game['_pilot']['background_hell'] else items).append(item)
    return items,hell_items,dict(games=total,course_games=len(course),midgame_games=len(course) if arm=='B' else 0,
        midgame_rows=mid_rows,decisions=decisions,replayed_midgames=len(course) if arm=='B' else 0,replayed_commands=replay_commands,
        collection_seconds=round(time.time()-started,2),forced_actions=0,human_actions_inserted=0,errors=0,unfinished=0,attempt=attempt)


def restore_rng(trainer):
    payload=torch.load(trainer.out/'latest.pt',map_location='cpu',weights_only=True)
    torch.set_rng_state(payload['torch_rng'])
    if payload.get('cuda_rng') is not None and trainer.device.type=='cuda':torch.cuda.set_rng_state_all(payload['cuda_rng'])


def train_step(trainer,plan,arm,round_number,pool,folder):
    restore_rng(trainer);check_stop(folder,plan)
    before_weight=weight_hash(trainer.model);before_optimizer=optimizer_hash(trainer.ppo.optimizer)
    before_critic=optimizer_hash(trainer.critic_optimizer)
    trainer.model.eval();started=time.time()
    items,hell_items,collected=collect(trainer,plan,arm,round_number,pool,folder)
    check_stop(folder,plan)
    record=trainer.finish_update(items,started,started,plan['threads'],hell_items=hell_items)
    if not record['metrics'].get('optimizer_steps'):raise RuntimeError('No actual PPO optimizer step')
    after_weight=weight_hash(trainer.model);after_optimizer=optimizer_hash(trainer.ppo.optimizer)
    if before_weight==after_weight or before_optimizer==after_optimizer:raise RuntimeError('PPO failed to change weights and Adam')
    if before_critic==optimizer_hash(trainer.critic_optimizer):raise RuntimeError('Full critic Adam did not update')
    human=trainer.progress['human_learning'];human['completed_updates']=round_number+1
    human['actual_midgame_games']=human.get('actual_midgame_games',0)+collected['midgame_games']
    human['actual_midgame_rows']=human.get('actual_midgame_rows',0)+collected['midgame_rows']
    trainer.save_snapshot(policy=(round_number+1)%10==0)
    trainer.write_status('pilot_training',dict(pilot=collected))
    result=dict(arm=arm,round=round_number+1,update=trainer.progress['updates'],**collected,
        optimizer_steps=record['metrics']['optimizer_steps'],weight_before=before_weight,weight_after=after_weight,
        optimizer_before=before_optimizer,optimizer_after=after_optimizer,full_critic_updated=True,
        metrics=record['metrics'],seconds=round(time.time()-started,2))
    (folder/'updates').mkdir(exist_ok=True)
    write_json(folder/'updates'/f'{arm}-{round_number+1:03d}.json',result)
    return result


def publish(folder,plan,status):
    status.update(protocol=PROTOCOL,updated=stamp(),pid=os.getpid(),source_update=plan['source_update'],hp=plan['hp'],main_share=0,
                  share=plan['share'],auto_promote=False)
    write_json(folder/'status.json',status)


def exam(folder,plan,arm,round_number):
    run=Path(plan['arms'][arm]['run']);output=folder/'concepts'/f'{arm}-{round_number:03d}.json'
    if output.exists():return read(output)
    checkpoint=run/'checkpoints'/f'ema-{plan["source_update"]+round_number:06d}.pt'
    result=subprocess.run([sys.executable,'-X','utf8',str(PROTO/'tools/concept_exam.py'),'evaluate',
        '--suite',plan.get('suite',str(SUITE)),'--checkpoint',str(checkpoint),'--output',str(output)],
        cwd=PROTO,capture_output=True,text=True,encoding='utf-8',timeout=600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:raise RuntimeError('Pilot concept exam: '+result.stderr[-1400:])
    report=read(output)
    if report['errors']:raise RuntimeError('Pilot concept exam contained errors')
    return {k:report[k] for k in ('update','passed','total','errors')}


def heldout_validation(folder,plan,status):
    """Source-game held-out midgames, sampled afresh; a diagnostic separate from opening strength."""
    pool=MidgamePool(plan['pool']);knowledge=read(PROTO/'baselines/hell_v1_9_1/knowledge.json')
    for arm in ARM_NAMES:
        output=folder/f'heldout-midgames-{arm}.json'
        if output.exists():continue
        net,_=load(Path(plan['arms'][arm]['run'])/'ema.pt',strict_engine=False);net.eval()
        seeds=[plan['eval_seed_start']+1000000+2*n for n in range(24)]
        positions=[pool.choose(seed,stage=plan['stage'],validation=True) for seed in seeds]
        runner=xz_engine.Runner(2);runner.set_hell(knowledge,.5,.00089)
        runner.start_positions(positions,seeds,[p['actor'] for p in positions],hell=True,versus=True,shaping=0,max_decisions=4000)
        results=[]
        while True:
            check_stop(folder,plan)
            for game in runner.collect():
                result=game['result']
                if game['failure'] or result.get('error') or result.get('unfinished'):raise RuntimeError('Held-out midgame failed')
                i=seeds.index(result['seed']);result['source_group']=positions[i]['source_group'];results.append(result)
            if not runner.active():break
            batch=runner.batch();c,l,v=yt.infer(net,batch['states'],batch['actions'],batch['counts'],deterministic=True)
            runner.act(c.tolist(),l.tolist(),v.tolist())
        if len(results)!=24:raise RuntimeError('Held-out midgame budget incomplete')
        summary=yt.summarize(results)
        write_json(output,dict(protocol=PROTOCOL,held_out_source_games=True,sampled_hidden_cards=True,
            diagnostic_not_formal=True,cpp_hell_budget=.5,games=results,summary=summary))
        status.setdefault('heldout_midgames',{})[arm]=summary;publish(folder,plan,status)
        del net;gc.collect()


def independent_validation(folder,plan,status):
    """New standard openings, unchanged Python old Hell 4 s. Development comparison, no promotion."""
    from rl_duel.rollout import episode
    from rl_duel.training import summarize
    workers=yt.Workers(0,2,python=PROTO/'.rl-venv/Scripts/python.exe',eval_priority=True)
    try:
        outcomes={};queue=[]
        for arm in ARM_NAMES:
            saved=read(folder/f'validation-{arm}.json',{})
            outcomes[arm]={f'{r["seed"]}:{r["learner_seat"]}':r for r in saved.get('games',[])}
            for i in range(plan['eval_seeds']):
                for seat in (0,1):
                    seed=plan['eval_seed_start']+2*i
                    if f'{seed}:{seat}' in outcomes[arm]:continue
                    queue.append((arm,dict(mode='baseline',seed=seed,seat=seat,hp=plan['hp'],
                        checkpoint=str(Path(plan['arms'][arm]['run'])/'ema.pt'),baseline_budget=4.,max_decisions=4000,
                        evaluation=True,deterministic=True,shaping=0,gae_clock='decision',gae_lambda=.99,gamma=.999,
                        inference_device='cpu',upgo=True)))
        inflight=0;active_arm=None
        while queue or inflight:
            check_stop(folder,plan)
            while queue and inflight<4:
                if inflight and queue[0][0]!=active_arm:break
                arm,case=queue.pop(0);workers.submit_evaluation(arm,case);inflight+=1
                active_arm=arm
            _,done=workers.harvest()
            for arm,result in done:
                inflight-=1;outcomes[arm][f'{result["seed"]}:{result["learner_seat"]}']=result
                games=list(outcomes[arm].values());summary=yt.summarize(games)
                write_json(folder/f'validation-{arm}.json',dict(protocol=PROTOCOL,kind='independent_development',
                    standard_opening=True,python_hell_seconds=4.,never_promotes=True,games=games,summary=summary))
                status.setdefault('validation',{})[arm]=summary;publish(folder,plan,status)
                if result.get('error') or result.get('unfinished'):raise RuntimeError('Independent pilot validation failed; do not count as a win')
            time.sleep(.5)
        a,b=outcomes['A'],outcomes['B'];common=set(a)&set(b)
        if len(common)!=2*plan['eval_seeds']:raise RuntimeError('Paired validation is incomplete')
        only_a=sum(a[k]['learner_win'] and not b[k]['learner_win'] for k in common)
        only_b=sum(b[k]['learner_win'] and not a[k]['learner_win'] for k in common)
        status['comparison']=dict(games=len(common),a_only=only_a,b_only=only_b,
            difference=(only_b-only_a)/len(common),p_value=mcnemar(only_a,only_b),
            proven_improvement=only_b>only_a and mcnemar(only_a,only_b)<.05)
    finally:
        if stopped(folder,plan):
            for process in list(workers.eval_pool._processes.values()):process.terminate()
        workers.shutdown()


def completed_updates(plan):
    counts={}
    for arm in ARM_NAMES:
        payload=torch.load(Path(plan['arms'][arm]['run'])/'latest.pt',map_location='cpu',weights_only=True)
        counts[arm]=int(payload['progress']['human_learning']['completed_updates'])
        del payload
    return counts


def verify_loaded_arm(trainer,folder,plan,arm):
    done=trainer.progress['human_learning']['completed_updates'];update=trainer.progress['updates']
    if trainer.progress['current_hp']!=plan['hp']:raise ValueError('Pilot HP changed')
    last=read(folder/'updates'/f'{arm}-{done:03d}.json') if done else None
    expected=last['weight_after'] if last else plan['source_weight_hash']
    actual=weight_hash(trainer.model);adam=optimizer_hash(trainer.ppo.optimizer)
    if actual!=expected:raise ValueError('Saved arm weights were not preserved')
    if last and adam!=last['optimizer_after']:raise ValueError('Saved arm Adam was reset')
    saved_critic=torch.load(trainer.out/'critic.pt',map_location='cpu',weights_only=True)
    saved_ema=torch.load(trainer.out/'ema.pt',map_location='cpu',weights_only=True)
    if saved_critic['updates']!=update or saved_ema['progress']['updates']!=update:raise ValueError('Arm checkpoint generation mismatch')
    if weight_hash(trainer.full_critic)!=state_hash(saved_critic['model']):raise ValueError('Full critic changed during reload')
    if optimizer_hash(trainer.critic_optimizer)!=optimizer_hash(SimpleNamespace(state_dict=lambda:saved_critic['optimizer'])):
        raise ValueError('Full critic Adam changed during reload')
    if weight_hash(trainer.critic_encoder)!=state_hash(saved_critic['encoder']):raise ValueError('Frozen encoder changed during reload')
    if weight_hash(trainer.ema)!=saved_ema['weight_hash']:raise ValueError('EMA changed during reload')
    proof=dict(time=stamp(),arm=arm,completed_updates=done,update=update,model=actual,optimizer=adam,
        critic=weight_hash(trainer.full_critic),critic_optimizer=optimizer_hash(trainer.critic_optimizer),
        ema=weight_hash(trainer.ema),preserved=True)
    with (folder/'serial-loads.jsonl').open('a',encoding='utf-8') as out:out.write(json.dumps(proof)+'\n')
    return proof


def release_cuda():
    gc.collect()
    if torch.cuda.is_initialized():
        torch.cuda.synchronize();torch.cuda.empty_cache()


def execute_one_arm(folder,plan,arm,done,pool,guard):
    """Own the sole trainer here; no model reference escapes into the controller."""
    check_stop(folder,plan);guard.set_arm(arm,'loading');trainer=None
    try:
        trainer=yt.Trainer(trainer_arguments(plan['arms'][arm]['name'],plan['source_recipe']))
        verify_loaded_arm(trainer,folder,plan,arm)
        if trainer.progress['human_learning']['completed_updates']!=done:raise ValueError('Arm update counter changed')
        guard.set_arm(arm,'training')
        return train_step(trainer,plan,arm,done,pool,folder)
    finally:
        if trainer is not None:trainer.stepper.shutdown(wait=True)
        trainer=None;release_cuda();guard.set_arm(None,'released')


def resource_pause(folder,status,reason):
    config=read(folder/'config.json',{});config.update(enabled=False,pause_reason=reason,reload_pending=False)
    write_json(folder/'config.json',config)
    status.update(status='paused_vram' if reason=='vram_oom' else 'paused_low_memory',resource_pause=read(folder/'resource-pause.json',{}))


def run(folder=ROOT):
    global RESOURCE_GUARD
    folder=Path(folder).resolve();plan=read(folder/'plan.json')
    if plan.get('protocol')!=PROTOCOL:raise ValueError('Unknown PPO pilot protocol')
    if digest(Path(plan['pool'])/'manifest.json')!=plan['pool_sha256']:raise ValueError('Course pool changed')
    if plan.get('engine_sha256') and digest(xz_engine.__file__)!=plan['engine_sha256']:
        raise ValueError('Loaded C++ build differs from the plan: set XZ_ENGINE_BUILD='+plan['engine_build'])
    if plan.get('suite_sha256') and digest(plan['suite'])!=plan['suite_sha256']:raise ValueError('Concept suite changed')
    lower_priority();torch.set_num_threads(2)
    with RunLock(folder/'runner.lock'):
        check_stop(folder,plan);pool=MidgamePool(plan['pool'])
        status=read(folder/'status.json',{});status.update(status='starting',arms=status.get('arms',{}))
        status.pop('error',None);status.pop('traceback',None)
        write_json(folder/'resource-policy.json',dict(serial_arms=True,gpu_allocator_fraction=GPU_FRACTION,
            min_available_ram_gib=MIN_RAM_GIB,check_seconds=CHECK_SECONDS,automatic_restart=False))
        publish(folder,plan,status);guard=ResourceGuard(folder,torch.cuda);RESOURCE_GUARD=guard
        try:
            guard.start();check_stop(folder,plan)
            counts=completed_updates(plan)
            while min(counts.values())<plan['updates']:
                check_stop(folder,plan)
                arm=min(ARM_NAMES,key=lambda name:counts[name]);done=counts[arm]
                status.update(status='training',current_arm=arm,current_round=done+1);publish(folder,plan,status)
                result=execute_one_arm(folder,plan,arm,done,pool,guard)
                counts[arm]=done+1
                status['arms'][arm]={k:v for k,v in result.items() if k not in ('metrics','weight_before','optimizer_before','optimizer_after')}
                status['round']=min(counts.values());publish(folder,plan,status)
                check_stop(folder,plan)
                if (done+1)%10==0:
                    status.setdefault('concepts',{})[arm]=exam(folder,plan,arm,done+1);publish(folder,plan,status)
            status['status']='independent_validation';publish(folder,plan,status)
            heldout_validation(folder,plan,status);independent_validation(folder,plan,status)
            status['status']='complete';publish(folder,plan,status)
        except ResourcePaused:
            resource_pause(folder,status,read(folder/'resource-pause.json',{}).get('reason','low_ram'));publish(folder,plan,status)
        except torch.cuda.OutOfMemoryError as error:
            guard.request('vram_oom',str(error)[:1200]);resource_pause(folder,status,'vram_oom');publish(folder,plan,status)
        except UserPaused:
            # Each successful step already committed its own RNG; never save partial collection.
            status['status']=pause_control(folder,plan);publish(folder,plan,status)
        except Exception as error:
            status.update(status='error',error=repr(error),traceback=traceback.format_exc())
            publish(folder,plan,status);write_json(folder/'incident.json',dict(protocol=PROTOCOL,created=stamp(),status='open',
                experiment=str(folder),error=repr(error),traceback=traceback.format_exc(),source_run=plan['source_run']))
            cfg=read(PROTO/'ai_lab/reporting/inspection/config.json',{})
            if read(folder/'config.json',{}).get('notify_errors',True) and cfg.get('thread') and cfg.get('codex'):
                from rl_duel.guardian import notify
                try:status['notification']=notify(cfg,folder/'incident.json')
                except Exception as notification_error:status['notification_error']=repr(notification_error)
                publish(folder,plan,status)
            raise
        finally:
            guard.stop();RESOURCE_GUARD=None;release_cuda()


def busy(path):
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('prepare','start','run','status','stop'))
    parser.add_argument('--folder',type=Path,default=ROOT);parser.add_argument('--updates',type=int,default=30)
    parser.add_argument('--source',type=Path);parser.add_argument('--pool',type=Path);parser.add_argument('--suite',type=Path)
    parser.add_argument('--stage',type=int,default=0);parser.add_argument('--share',type=float,default=.1)
    parser.add_argument('--arms-prefix');parser.add_argument('--seed-offset',type=int,default=0)
    args=parser.parse_args();folder=args.folder.resolve()
    if args.action=='prepare':
        print(json.dumps(prepare(folder,source=args.source,pool=args.pool,updates=args.updates,stage=args.stage,share=args.share,
                                 suite=args.suite,arms_prefix=args.arms_prefix,seed_offset=args.seed_offset),ensure_ascii=False));return
    if args.action=='status':print(json.dumps(dict(state=read(folder/'status.json'),running=busy(folder/'runner.lock')),ensure_ascii=False));return
    if args.action=='stop':
        config=read(folder/'config.json',{});config.update(enabled=False,reload_pending=False)
        write_json(folder/'config.json',config);return
    if args.action=='run':run(folder);return
    plan=read(folder/'plan.json')
    if not plan:raise ValueError('Prepare the immutable pilot first')
    with RunLock(folder/'start.lock'):
        if busy(folder/'runner.lock'):print('already_running');return
        main_status=read(Path(plan['source_run'])/'status.json',{})
        if main_status.get('status') in ('paused_by_user','stopped_by_user') or any((Path(plan['source_run'])/p).exists() for p in ('pause.request','stop.request')):
            raise UserPaused('Main training stopped; pilot will not restart it')
        route=read(PROTO/'ai_lab/reporting/inspection/config.json',{})
        if not all(route.get(k) for k in ('thread','codex','skill')):raise ValueError('Same-conversation repair route missing')
        if os.environ.get('CODEX_THREAD_ID') and os.environ['CODEX_THREAD_ID']!=route['thread']:
            raise ValueError('Repair route does not match the current conversation')
        guard=ResourceGuard(folder);sample=guard.sample()
        if guard.pause.is_set():
            status=read(folder/'status.json',{});resource_pause(folder,status,'low_ram');publish(folder,plan,status)
            raise ResourcePaused('Available RAM below 8 GiB; trial was not started')
        marker=folder/'resource-pause.json'
        if marker.exists():
            archive=folder/'resource-pauses';archive.mkdir(exist_ok=True)
            marker.replace(archive/(datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]+'.json'))
        config=read(folder/'config.json',{});config.update(enabled=True,reload_pending=False)
        config.pop('pause_reason',None);write_json(folder/'config.json',config)
        if (folder/'stop.request').exists():(folder/'stop.request').unlink()
        with (folder/'stdout.log').open('a',encoding='utf-8') as out,(folder/'stderr.log').open('a',encoding='utf-8') as err:
            env=dict(os.environ,XZ_ENGINE_BUILD=plan.get('engine_build',os.environ['XZ_ENGINE_BUILD']))
            process=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'run','--folder',str(folder)],
                cwd=SIM,stdout=out,stderr=err,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        watcher=subprocess.run([str(PROTO/'.rl-venv/Scripts/python.exe'),'-X','utf8',str(PROTO/'tools/midgame_ppo_watch.py'),'start','--folder',str(folder)],
            cwd=PROTO,capture_output=True,text=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if watcher.returncode:
            config.update(enabled=False,reload_pending=False);write_json(folder/'config.json',config)
            raise RuntimeError('Pilot supervisor failed to start: '+watcher.stderr[-500:])
        print(process.pid)


if __name__=='__main__':main()
