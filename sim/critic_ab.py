"""Isolated A/B pilot for the learning signal (critic / lambda), 2026-11-12 (user: 「第 1 點做隔離對照試驗，確認有效再進主訓練」).
Never promotes a model and never changes the main run.

Both arms start from one consistent snapshot of the main run (policy, Adam, EMA, critic, past-self pool) and play
exactly the same games each update (same seeds, seats, opponents, enemy HP; synchronous collection): standard openings
only, --games main games (self-play and past selves, as the recipe says) plus --hell-games against the C++ old Hell at
0.5 s. The arms differ only in plan['arms'][name]['overrides']:
  args        trainer arguments (e.g. critic_epochs, critic_replay, critic_lr)
  gae_lambda  lambda of GAE/UPGO (ygo_trainer.LAMBDA)
  critic_file a critic.pt to start from (e.g. a re-frozen encoder with a pre-fitted critic)
Every --eval-every updates both arms' EMA weights play the same --eval-seeds x 2 seats against the C++ old Hell
(argmax, virtual clock: deterministic, so the comparison is paired; exact McNemar test). This is a development
comparison, not the formal validation. The arms run one after the other in blocks (one model on the GPU at a time),
below normal priority; the pilot waits during weekday evenings (the CPU limit) and while the main run is paused by the user.
"""
import argparse
import copy
from datetime import datetime,timedelta,timezone
import gc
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

SIM=Path(__file__).resolve().parent;PROTO=SIM.parent/'prototype'
os.environ.setdefault('OMP_NUM_THREADS','2');os.environ.setdefault('MKL_NUM_THREADS','2')
sys.path.insert(0,str(SIM));sys.path.insert(0,str(PROTO))

PROTOCOL='critic-ab-v1'
TRAIN_SEED=8_410_000_000
EVAL_SEED=9_410_000_001
EXAM_SEED=9_420_000_001


def stamp():return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')


def read(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:return default


def write(path,data):
    path=Path(path);temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf-8');temporary.replace(path)


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Paused(RuntimeError):pass


def engine_environment(source):
    """Rules and C++ build of the source run (launch.json), before ygo_trainer is imported."""
    status=read(Path(source)/'status.json',{});launch=read(Path(source)/'launch.json',{})
    os.environ['XUANZHAN_RULES_DIR']=status['rules']['directory']
    os.environ['XZ_ENGINE_BUILD']=str((launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build')


def prepare(folder,source,arms,updates,block,games,hell_games,eval_every,eval_seeds,exam_seeds,threads,prefix,seed_offset=0,note=None,study=None,build=None):
    folder=Path(folder).resolve();source=Path(source).resolve()
    if (folder/'plan.json').exists():return read(folder/'plan.json')
    if folder.exists() and any(folder.iterdir()):raise ValueError('Use a new empty pilot folder')
    if read(source/'status.json',{}).get('status') not in ('training','paused_by_user'):raise Paused('Main training is neither running nor paused by the user')
    engine_environment(source)
    if build:os.environ['XZ_ENGINE_BUILD']=str(Path(build).resolve())  # e.g. build_lstm (batch()['seeds'] for memory networks)
    import torch
    import ygo_trainer as yt
    import xz_engine
    folder.mkdir(parents=True,exist_ok=True);snapshot=folder/'source';snapshot.mkdir()
    for name in ('updates','eval','failures'):(folder/name).mkdir()
    for attempt in range(6):
        for name in ('latest.pt','ema.pt','critic.pt'):shutil.copyfile(source/name,snapshot/name)
        payloads={name:torch.load(snapshot/name,map_location='cpu',weights_only=True) for name in ('latest.pt','ema.pt','critic.pt')}
        versions=[payloads[n]['progress']['updates'] for n in ('latest.pt','ema.pt')]+[payloads['critic.pt']['updates']]
        if len(set(versions))==1:break
        if attempt==5:raise RuntimeError('Could not capture one consistent policy/EMA/critic generation')
        time.sleep(2)
    base=payloads['latest.pt'];recipe=base['progress']['recipe']
    plan=dict(protocol=PROTOCOL,created=stamp(),source_run=str(source),source_update=versions[0],source_weight_hash=base['weight_hash'],
              source_files={n:digest(snapshot/n) for n in payloads},source_recipe=recipe,hp=base['progress']['current_hp'],
              rules_directory=os.environ['XUANZHAN_RULES_DIR'],engine_build=os.environ['XZ_ENGINE_BUILD'],engine_sha256=digest(xz_engine.__file__),
              note=note,study=str(Path(study).resolve()) if study else None,updates=updates,block=block,games_per_update=games,hell_games_per_update=hell_games,concurrent=games+hell_games,threads=threads,
              eval_every=eval_every,eval_seeds=eval_seeds,exam_seeds=exam_seeds,exam_budget=4.,
              train_seed_start=TRAIN_SEED+seed_offset,eval_seed_start=EVAL_SEED+seed_offset,exam_seed_start=EXAM_SEED+seed_offset,
              collection='paired_sync_standard_openings',human_course=False,main_run_unchanged=True,formal_gates_unchanged=True,auto_promote=False,arms={})
    history=sorted((source/'checkpoints').glob('policy-*.pt'))[-recipe.get('history_window',20):]
    for arm,overrides in arms.items():
        name=f'{prefix}-{arm}';destination=yt.RUNS/name
        if destination.exists():raise ValueError('Pilot arm already exists: '+str(destination))
        (destination/'checkpoints').mkdir(parents=True)
        cloned=copy.deepcopy(base);cloned['progress']['name']=name
        cloned['progress']['pilot']=dict(protocol=PROTOCOL,arm=arm,completed_updates=0,source_update=versions[0],overrides=overrides)
        for key in ('evaluation_queue','evaluation_resume','pending_validation','human_learning'):cloned['progress'].pop(key,None)
        ema_payload=payloads['ema.pt']
        if (overrides.get('model') or {}).get('memory'):
            # overrides['model']['memory'] (2026-11-13): this arm's policy and EMA become memory networks (yt.with_memory):
            # the same weights plus an LSTM whose read-out starts at zero, so the arm starts playing exactly as the source.
            from rl_duel.checkpoint import weight_hash,upgrade_optimizer
            memory=overrides['model']['memory'];converted={}
            for label,payload in (('latest.pt',cloned),('ema.pt',ema_payload)):
                model,_=yt.with_memory(snapshot/label,memory)
                converted[label]=dict(payload,network=model.config,model=model.state_dict(),weight_hash=weight_hash(model),
                                      optimizer=upgrade_optimizer(payload.get('optimizer'),model))
            cloned=converted['latest.pt'];ema_payload=converted['ema.pt'];cloned['progress']['pilot']['memory']=memory
        torch.save(cloned,destination/'latest.pt');torch.save(ema_payload,destination/'ema.pt')
        if overrides.get('critic_file'):
            critic=torch.load(overrides['critic_file'],map_location='cpu',weights_only=True);critic['updates']=versions[0]
            torch.save(critic,destination/'critic.pt')
        else:shutil.copyfile(snapshot/'critic.pt',destination/'critic.pt')
        for path in history:shutil.copyfile(path,destination/'checkpoints'/path.name)
        plan['arms'][arm]=dict(name=name,run=str(destination),overrides=overrides)
    write(folder/'plan.json',plan);write(folder/'config.json',dict(enabled=True))
    write(folder/'status.json',dict(protocol=PROTOCOL,status='prepared',updated=stamp(),arms={}))
    return plan


def waiting_reason(folder,plan):
    """Why the pilot must not use the machine now (None: go on). stop.request / disabled config raise Paused."""
    from rl_duel import cpu
    config=read(folder/'config.json',{})
    if (folder/'stop.request').exists() or not config.get('enabled'):raise Paused('stop requested')
    source=Path(plan['source_run']);main=read(source/'status.json',{})
    # config.json run_while_main_paused (2026-11-12, user: 「暫停主訓練跑」): the main run was paused to give the pilot the machine.
    if not config.get('run_while_main_paused') and (main.get('status') in ('paused_by_user','stopped_by_user') or
                                                    any((source/n).exists() for n in ('pause.request','stop.request'))):return 'main_paused_by_user'
    if cpu.share()<1 and not config.get('run_in_evenings'):return 'weekday_evening_cpu_limit'
    return None


def threads_now(folder,plan):
    """C++ threads right now: config.json 'threads' (else the plan's), halved on weekday evenings (the CPU limit)."""
    from rl_duel import cpu
    return max(1,round((read(folder/'config.json',{}).get('threads') or plan['threads'])*cpu.share()))


def wait_until_allowed(folder,plan,status):
    reason=waiting_reason(folder,plan);announced=None
    while reason:
        if reason!=announced:status.update(status='waiting',waiting_for=reason);publish(folder,status);announced=reason
        time.sleep(60);reason=waiting_reason(folder,plan)
    status.pop('waiting_for',None)


def publish(folder,status):
    status.update(protocol=PROTOCOL,updated=stamp(),pid=os.getpid());write(folder/'status.json',status)


def trainer_arguments(yt,name,recipe,overrides,threads):
    """The real trainer parser (as midgame_ppo.trainer_arguments), then the arm's argument overrides."""
    mapping={'advice':'advice-weight','encourage':'encourage-weight'}
    flags=['--name',name,'--sync','--eval-workers','0','--baseline-workers','0','--baseline-workers-day','0','--cpp-threads',str(threads),'--gpu-memory-fraction','0.35']
    excluded={'collection','tips','guided_tries','guided_rules','per_turn_rules','rule_rates','baseline_workers','baseline_workers_day','eval_workers','gamma',
              'gae_lambda','upgo','decoupled_ppo','eval_priority','evaluation_protocol','eval_backend','eval_concurrent','eval_gpu_memory_fraction',
              'human_pool','human_share','human_stage'}
    for key,value in recipe.items():
        if key in excluded or value is None:continue
        if key=='enemy_hp_extra' and value=='auto':value=0
        flags.extend(['--'+mapping.get(key,key.replace('_','-')),str(value)])
    flags+=['--guided-tries','0','--concurrent','64']
    if not recipe.get('decoupled_ppo',True):flags+=['--no-decoupled']
    args=yt.parse_arguments(flags)
    if (overrides.get('model') or {}).get('memory_segment'):setattr(args,'memory_segment',overrides['model']['memory_segment'])
    for key,value in (overrides.get('args') or {}).items():
        if not hasattr(args,key):raise ValueError('Unknown trainer argument: '+key)
        setattr(args,key,value)
    return args


def collect(yt,xz_engine,trainer,plan,round_number,folder,threads,check):
    """One update's fresh games: identical specifications in every arm (drawn from the seed only)."""
    a=trainer.args;n=plan['games_per_update'];total=n+plan['hell_games_per_update']
    seed_base=plan['train_seed_start']+round_number*10000;rng=random.Random(seed_base)
    opponent=trainer.opponent_net() if a.versus_share>0 else trainer.model
    # Two runners side by side (2026-11-12): in one runner every step of the 256 cheap games waited for the slowest
    # old-Hell search of the 64 Hell games (155 s per update on an idle machine, 25% CPU).
    from concurrent.futures import ThreadPoolExecutor
    # The old-Hell games are spread over several small runners as well: within one runner a step waits for the slowest
    # search among all its games (64 games in one runner: 108 s per update, 24% CPU).
    knowledge=read(PROTO/'baselines/hell_v1_9_1/knowledge.json')
    # Measured with 3 + 7x2 threads: the Hell runners finished after 46 s, the one main runner after 106 s (25 s of it inference).
    # Two main runners with 4 threads each were slower (120 s): every inference call costs ~40 ms whatever its size, and
    # twice the calls saturated the one Python thread. So: ONE main runner with 4/9 of the threads, few Hell runners.
    main_threads=max(2,threads*4//9);hell_total=max(1,threads-main_threads);per=2 if hell_total>=8 else 1;hell_runners=max(1,hell_total//per)
    MAIN=1;runners=[xz_engine.Runner(max(1,main_threads//MAIN)) for _ in range(MAIN)]+[xz_engine.Runner(per) for _ in range(hell_runners)]
    for runner in runners:
        runner.opponent_states=True;runner.advice=trainer.advice_on;runner.offer_rules=trainer.offer_rules;runner.per_turn_rules=trainer.per_turn_rules
    for runner in runners[MAIN:]:runner.set_hell(knowledge,a.cpp_hell_budget,a.cpp_hell_step)
    specs=[]
    for i in range(total):
        seed=seed_base+2*i;seat=rng.randrange(2);versus=rng.random()<a.versus_share
        enemy_hp=10+(rng.randint(1,trainer.enemy_hp_extra()) if rng.random()<a.enemy_hp_share else 0)
        specs.append(dict(index=i,seed=seed,seat=seat,versus=versus and i<n,enemy_hp=enemy_hp,hell=i>=n))
    by_seed={s['seed']:s for s in specs};finished=[];started=time.time();decisions=0
    hell_specs=[s for s in specs if s['hell']];main_specs=[s for s in specs if not s['hell']]
    parts=[main_specs[k::MAIN] for k in range(MAIN)]+[hell_specs[k::len(runners)-MAIN] for k in range(len(runners)-MAIN)]
    nets=[trainer.model,opponent];banks=[yt.MemoryBank(nets) for _ in runners]  # memory networks' memories per runner (2026-11-13)
    for runner,part in zip(runners,parts):
        if part:runner.start([s['seed'] for s in part],[plan['hp']]*len(part),[s['seat'] for s in part],[s['versus'] for s in part],a.shaping,4000,
                             [s['hell'] for s in part],[s['enemy_hp'] for s in part])
    acting=[None]*len(runners);infer_seconds=[0.]*len(runners);calls=[0]*len(runners);last_active=[0.]*len(runners);idle=0.
    with ThreadPoolExecutor(len(runners)) as pool:
        while True:
            busy=progressed=False
            for k,runner in enumerate(runners):
                if acting[k] is not None:
                    if not acting[k].done():busy=True;continue
                    acting[k].result();acting[k]=None
                done=banks[k].finish(runner.collect())
                for game in done:
                    spec=by_seed[game['result']['seed']];result=game['result']
                    if game['failure'] or result.get('error') or result.get('unfinished'):
                        write(folder/'failures'/f'r{round_number:04d}-s{spec["seed"]}.json',dict(result=result,failure=game['failure']))
                        raise RuntimeError('Pilot game failed: '+str(result.get('error') or game['failure'] or 'unfinished'))
                    game['_hell']=spec['hell'];finished.append(game)
                if done:check()
                if not runner.active():continue
                busy=progressed=True;tick=time.time()
                batch=runner.batch();choice,logp,value,forced=yt.infer_batch(batch,nets,trainer.rng,0.,None,bank=banks[k])
                acting[k]=pool.submit(runner.act,choice,logp,value,forced);decisions+=len(choice)  # Runner.act releases the GIL
                infer_seconds[k]+=time.time()-tick;calls[k]+=1;last_active[k]=time.time()-started
            if not busy:break
            if not progressed:time.sleep(.001);idle+=.001
    timing=dict(threads=threads,runners=len(runners),main_infer_seconds=round(sum(infer_seconds[:MAIN]),1),main_calls=sum(calls[:MAIN]),
                main_finished=round(max(last_active[:MAIN]),1),hell_infer_seconds=round(sum(infer_seconds[MAIN:]),1),hell_calls=sum(calls[MAIN:]),
                hell_finished=round(max(last_active[MAIN:] or [0.]),1),idle_seconds=round(idle,1))
    if len(finished)!=total:raise RuntimeError('Pilot collection did not complete its exact budget')
    items=[];hell_items=[]
    for game in sorted(finished,key=lambda g:g['result']['seed']):
        trajectories=yt.game_trajectories(game,trainer.model);rows=[r for trajectory,_ in trajectories for r in trajectory]
        (hell_items if game['_hell'] else items).append(dict(game=game,rows=rows,trajs=trajectories,lag=0))
    return items,hell_items,dict(games=total,decisions=decisions,collection_seconds=round(time.time()-started,1),timing=timing)


def evaluate(yt,xz_engine,checkpoint,plan,threads,seeds,seed_start,budget):
    """EMA weights, argmax, the C++ old Hell on the virtual clock: {seed:seat -> won}."""
    import torch
    from rl_duel.checkpoint import load
    from tools.paired_eval import play
    net,_=load(checkpoint,strict_engine=False);net.to('cuda').eval()
    games=[(seed_start+2*n,seat) for n in range(seeds) for seat in (0,1)];started=time.time()
    results,errors=play(net,games,threads,read(PROTO/'baselines/hell_v1_9_1/knowledge.json'),budget,.00089,plan['hp'],192)
    del net;gc.collect();torch.cuda.empty_cache()
    wins=sum(results.values())
    return dict(wins=wins,games=len(results),win_rate=wins/len(results),errors=errors,budget=budget,minutes=round((time.time()-started)/60,1),
                outcomes={f'{s}:{seat}':v for (s,seat),v in sorted(results.items())})


def compare(folder,plan,status):
    """Paired comparisons of every arm against A at each evaluated update."""
    from tools.paired_eval import mcnemar,wilson
    arms=list(plan['arms']);table=[]
    for path in sorted((folder/'eval').glob(f'{arms[0]}-*.json')):
        tag=path.stem.split('-',1)[1];base=read(path);row=dict(tag=tag,arms={arms[0]:dict(wins=base['wins'],games=base['games'],wilson95=wilson(base['wins'],base['games']))})
        for arm in arms[1:]:
            other=read(folder/'eval'/f'{arm}-{tag}.json')
            if not other:continue
            common=set(base['outcomes'])&set(other['outcomes'])
            only_a=sum(base['outcomes'][k] and not other['outcomes'][k] for k in common);only_b=sum(other['outcomes'][k] and not base['outcomes'][k] for k in common)
            row['arms'][arm]=dict(wins=other['wins'],games=other['games'],wilson95=wilson(other['wins'],other['games']),a_only=only_a,b_only=only_b,
                                  difference=(only_b-only_a)/len(common) if common else 0.,p_value=round(mcnemar(only_a,only_b),4))
        table.append(row)
    status['comparison']=table
    # Training games against the old Hell (sampled moves; the same seeds in every arm), per window of eval_every updates.
    training={}
    for arm in arms:
        windows={}
        for path in sorted((folder/'updates').glob(f'{arm}-*.json')):
            r=read(path);w=windows.setdefault((r['round']-1)//plan['eval_every'],dict(updates=0,hell_games=0,hell_wins=0.,extra_games=0,extra_wins=0.,versus_games=0,versus_wins=0.,seconds=0.))
            w['updates']+=1;w['seconds']+=r['seconds']
            for games,rate,g,x in (('cpp_hell_games','cpp_hell_win_rate','hell_games','hell_wins'),('cpp_hell_extra_games','cpp_hell_extra_win_rate','extra_games','extra_wins'),
                                   ('versus_games','versus_win_rate','versus_games','versus_wins')):
                w[g]+=r.get(games) or 0;w[x]+=(r.get(rate) or 0)*(r.get(games) or 0)
        training[arm]=[dict(first=k*plan['eval_every']+1,last=k*plan['eval_every']+w['updates'],**{key:round(value,1) for key,value in w.items()}) for k,w in sorted(windows.items())]
    status['training']=training


def run(folder):
    folder=Path(folder).resolve();plan=read(folder/'plan.json')
    if not plan or plan.get('protocol')!=PROTOCOL:raise ValueError('Unknown pilot plan')
    os.environ['XUANZHAN_RULES_DIR']=plan['rules_directory'];os.environ['XZ_ENGINE_BUILD']=plan['engine_build']
    import torch
    import ygo_trainer as yt
    import xz_engine
    from rl_duel import cpu
    from rl_duel.checkpoint import weight_hash
    from rl_duel.locking import RunLock
    from tools.paired_eval import lower_priority
    from pilot_resources import ResourceGuard
    if digest(xz_engine.__file__)!=plan['engine_sha256']:raise ValueError('Loaded C++ build differs from the plan')
    lower_priority();torch.set_num_threads(2);default_lambda=yt.LAMBDA
    with RunLock(folder/'runner.lock'):
        status=read(folder/'status.json',{});status.setdefault('arms',{})
        for key in ('error','traceback','pause_reason','waiting_for'):status.pop(key,None)
        guard=ResourceGuard(folder,torch.cuda);guard.start()
        def check():
            if guard.pause.is_set():raise Paused('low memory')
            if (folder/'stop.request').exists() or not read(folder/'config.json',{}).get('enabled'):raise Paused('stop requested')
        def completed(arm):
            payload=torch.load(Path(plan['arms'][arm]['run'])/'latest.pt',map_location='cpu',weights_only=True)
            return int(payload['progress']['pilot']['completed_updates'])
        def evaluation(arm,tag,checkpoint,exam=False):
            output=folder/'eval'/f'{arm}-{tag}.json'
            if output.exists():return
            status.update(status='evaluating',current_arm=arm,current_eval=tag);publish(folder,status)
            threads=threads_now(folder,plan)
            result=evaluate(yt,xz_engine,checkpoint,plan,threads,plan['exam_seeds'] if exam else plan['eval_seeds'],
                            plan['exam_seed_start'] if exam else plan['eval_seed_start'],plan['exam_budget'] if exam else .5)
            write(output,result);compare(folder,plan,status);publish(folder,status)
        try:
            counts={arm:completed(arm) for arm in plan['arms']}
            wait_until_allowed(folder,plan,status)
            # The common starting point is evaluated once (the arms' EMA weights are the same file).
            first=next(iter(plan['arms']))
            if not (folder/'eval'/f'{first}-0000.json').exists():
                evaluation(first,'0000',folder/'source'/'ema.pt')
                for arm in list(plan['arms'])[1:]:shutil.copyfile(folder/'eval'/f'{first}-0000.json',folder/'eval'/f'{arm}-0000.json')
                compare(folder,plan,status);publish(folder,status)
            while min(counts.values())<plan['updates']:
                arm=min(plan['arms'],key=lambda name:counts[name]);overrides=plan['arms'][arm]['overrides']
                wait_until_allowed(folder,plan,status);check()
                yt.LAMBDA=overrides.get('gae_lambda') or default_lambda
                threads=threads_now(folder,plan)
                trainer=yt.Trainer(trainer_arguments(yt,plan['arms'][arm]['name'],plan['source_recipe'],overrides,threads))
                try:
                    if trainer.progress['current_hp']!=plan['hp']:raise ValueError('Pilot HP changed')
                    for _ in range(plan['block']):
                        done=counts[arm]
                        if done>=plan['updates']:break
                        if waiting_reason(folder,plan) or threads_now(folder,plan)!=threads:break  # leave the GPU / reload with the new thread budget
                        check();status.update(status='training',current_arm=arm,current_round=done+1);publish(folder,status)
                        before=weight_hash(trainer.model);trainer.model.eval();started=time.time()
                        items,hell_items,collected=collect(yt,xz_engine,trainer,plan,done,folder,threads,check)
                        record=trainer.finish_update(items,started,started,threads,hell_items=hell_items)
                        if not record['metrics'].get('optimizer_steps') or before==weight_hash(trainer.model):raise RuntimeError('PPO did not change the weights')
                        trainer.progress['pilot']['completed_updates']=done+1
                        trainer.save_snapshot(policy=(done+1)%10==0);trainer.write_status('pilot_training',dict(pilot=collected))
                        result=dict(arm=arm,round=done+1,update=trainer.progress['updates'],gae_lambda=yt.LAMBDA,**collected,seconds=round(time.time()-started,1),
                                    cpp_hell_games=record['cpp_hell_games'],cpp_hell_win_rate=record['cpp_hell_win_rate'],
                                    cpp_hell_extra_games=record['cpp_hell_extra_games'],cpp_hell_extra_win_rate=record['cpp_hell_extra_win_rate'],
                                    versus_games=record['versus_games'],versus_win_rate=record['versus_win_rate'],rows=record['rows'],
                                    value_fit=record['value_fit'],full_critic=record['full_critic'],metrics=record['metrics'])
                        write(folder/'updates'/f'{arm}-{done+1:04d}.json',result);counts[arm]=done+1
                        status['arms'][arm]={k:v for k,v in result.items() if k not in ('metrics','value_fit','full_critic')}
                        status['round']=min(counts.values());status['completed']=dict(counts);compare(folder,plan,status);publish(folder,status)
                        if counts[arm]%plan['eval_every']==0 or counts[arm]==plan['updates']:
                            shutil.copyfile(trainer.out/'ema.pt',folder/'eval'/f'{arm}-{counts[arm]:04d}.pt')
                finally:
                    trainer.stepper.shutdown(wait=True);trainer=None;yt.LAMBDA=default_lambda;gc.collect()
                    if torch.cuda.is_initialized():torch.cuda.synchronize();torch.cuda.empty_cache()
                for path in sorted((folder/'eval').glob(f'{arm}-*.pt')):
                    wait_until_allowed(folder,plan,status);check();evaluation(arm,path.stem.split('-',1)[1],path)
            # Exam-like final check: the same Hell with the formal 4-second budget on the virtual clock.
            for arm in plan['arms']:
                wait_until_allowed(folder,plan,status);check()
                evaluation(arm,f'exam{plan["updates"]:04d}',Path(plan['arms'][arm]['run'])/'ema.pt',exam=True)
            status['status']='complete';publish(folder,status)
        except Paused as pause:
            status.update(status='paused',pause_reason=str(pause));publish(folder,status)
        except Exception as error:
            status.update(status='error',error=repr(error),traceback=traceback.format_exc());publish(folder,status);raise
        finally:
            guard.stop()


def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action',choices=('prepare','run','start','status','stop'))
    parser.add_argument('--folder',type=Path,required=True);parser.add_argument('--source',type=Path,default=SIM/'runs/ygo04-rules1120')
    parser.add_argument('--arms',help='JSON: {"A": {}, "B": {"gae_lambda": 0.95, "args": {"critic_epochs": 2}, "critic_file": "..."}}')
    parser.add_argument('--updates',type=int,default=200);parser.add_argument('--block',type=int,default=10)
    parser.add_argument('--games',type=int,default=256);parser.add_argument('--hell-games',type=int,default=64)
    parser.add_argument('--eval-every',type=int,default=50);parser.add_argument('--eval-seeds',type=int,default=400);parser.add_argument('--exam-seeds',type=int,default=200)
    parser.add_argument('--threads',type=int,default=6);parser.add_argument('--prefix',default='critic-ab01');parser.add_argument('--seed-offset',type=int,default=0)
    parser.add_argument('--arms-file',type=Path,help='The --arms JSON in a file (each arm may carry a "label" for the report)')
    parser.add_argument('--note',help='Plain-language reason for this pilot (shown in the training report)')
    parser.add_argument('--study',type=Path,help="The offline study's study.json (tools/critic_study.py) this pilot follows")
    parser.add_argument('--build',type=Path,help="C++ build for this pilot (default: the source run's); memory arms need one whose batch() carries 'seeds'")
    a=parser.parse_args();folder=a.folder.resolve()
    if a.action=='prepare':
        arms=json.loads(a.arms_file.read_text(encoding='utf-8-sig')) if a.arms_file else json.loads(a.arms)
        plan=prepare(folder,a.source,arms,a.updates,a.block,a.games,a.hell_games,a.eval_every,a.eval_seeds,a.exam_seeds,a.threads,a.prefix,a.seed_offset,a.note,a.study,a.build)
        print(json.dumps({k:v for k,v in plan.items() if k!='source_recipe'},ensure_ascii=False));return
    if a.action=='status':print(json.dumps(read(folder/'status.json'),ensure_ascii=False));return
    if a.action=='stop':(folder/'stop.request').write_text(stamp(),encoding='utf-8');return
    if a.action=='run':
        engine_environment(read(folder/'plan.json')['source_run']);run(folder);return
    stop=folder/'stop.request'
    if stop.exists():stop.unlink()
    with (folder/'stdout.log').open('a',encoding='utf-8') as out,(folder/'stderr.log').open('a',encoding='utf-8') as err:
        process=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'run','--folder',str(folder)],cwd=SIM,stdout=out,stderr=err,
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    print(process.pid)


if __name__=='__main__':main()
