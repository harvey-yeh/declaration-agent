"""Repeat training, analysis, bounded adjustment and reporting under one lock."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .analysis import DEFAULT_MIX,read_json,configuration,build_report,write_report,validate_configuration
from .checkpoint import ROOT,write_json,learner_hashes
from .locking import RunLock
from .guardian import recovery_valid,ensure_running


def busy(path):
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def training_command(run,settings,config,updates,device,*,migration=False,diagnostic=False,training_migration=False):
    validate_configuration(config)
    command=[sys.executable,'-X','utf8',str(ROOT/'tools/train_neural.py'),'--resume',str(run),
             '--updates',str(updates),'--device',device,'--evaluate-at-end','--preserve-stop-request',
             '--learning-rate',str(config['learning_rate']),'--entropy-coefficient',str(config['entropy_coefficient']),
             '--opponent-weights',*[str(config['opponent_weights'][key]) for key in DEFAULT_MIX]]
    defaults=dict(episodes_per_update=64,workers=8,warmup_episodes=0,eval_every=10,eval_seeds=24,epochs=4,minibatch=32,seed=414,max_decisions=4000,baseline_budget=4,rollout_device='cpu')
    for name,default in defaults.items():
        value=settings.get(name,default)
        if name=='baseline_budget' and diagnostic:value=.02
        if name=='eval_seeds' and diagnostic:value=1
        command.extend(['--'+name.replace('_','-'),str(value)])
    if migration:command.append('--allow-runtime-migration')
    if training_migration:command.append('--allow-training-migration')
    for key in ('gae_clock','gae_lambda','gamma','human_dataset','human_start_ratio','human_bc_weight','human_bc_decay_updates','human_pretrain_epochs'):
        if settings.get(key) is not None:command.extend(['--'+key.replace('_','-'),str(settings[key])])
    if settings.get('cpu_schedule'):command.append('--cpu-schedule')
    if diagnostic:command.append('--no-latest-pointer')
    return command


def publish(root,folder,report):
    write_report(folder,report)
    write_json(root/'latest.json',dict(report=str(folder/'report.json'),markdown=str(folder/'report.md'),cycle=report['cycle']))
    temp=root/'latest.md.tmp';shutil.copyfile(folder/'report.md',temp);temp.replace(root/'latest.md')
    index=[]
    for path in sorted((root/'cycles').glob('*/report.json')):
        item=read_json(path);index.append(dict(cycle=item['cycle'],end_update=item['end_update'],outcome=item['outcome'],report=str(path),changes=item['changes'],problems=item['problems']))
    write_json(root/'index.json',dict(cycles=index))


def source_manifest():
    # Rules are not pinned here: training follows live rule updates between updates and records each switch.
    return dict(learner=learner_hashes(),controller=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                guardian=hashlib.sha256((ROOT/'rl_duel/guardian.py').read_bytes()).hexdigest())


def finish(run,root,folder,plan,outcome,previous=None):
    progress=read_json(run/'status.json');end=progress['updates']
    report=build_report(run,plan['start_update'],end,plan['configuration'],outcome,previous)
    report['cycle']=plan['cycle'];report['planned_updates']=plan['planned_updates']
    report['source_manifest']=plan['source_manifest'];report['finished']=datetime.now(timezone.utc).isoformat()
    effective=configuration(read_json(run/'settings.json',{}),progress)
    report['configuration_applied']=effective==plan['configuration']
    if outcome=='complete' and not report['configuration_applied']:
        report['problems'].append('訓練實際參數與本輪計畫不符');report['can_continue']=False
    if outcome=='complete' and end-plan['start_update']!=plan['planned_updates'] and not progress.get('certified'):
        report['problems'].append('訓練沒有完成本輪預定更新數');report['can_continue']=False
    if not report['can_continue'] and report['problems']:
        report['changes']=[];report['next_configuration']=plan['configuration'];report['conclusion']='停止自動調整，保留模型與診斷供檢查。'
    publish(root,folder,report);return report


def automate(args):
    run=args.run.resolve();run.relative_to((ROOT/'ai_lab/neural').resolve())
    if not (run/'latest.pt').exists():raise ValueError('Existing neural experiment required')
    if args.diagnostic and (not run.name.startswith('automation-smoke-') or args.cycles<1):raise ValueError('Diagnostics need an isolated automation-smoke-* run and finite cycles')
    root=run/'automation';root.mkdir(exist_ok=True);(root/'cycles').mkdir(exist_ok=True)
    with RunLock(root/'runner.lock'):
        if busy(run/'run.lock'):raise RuntimeError('Training is running; save and stop it before starting automation')
        progress=read_json(run/'status.json');settings=read_json(run/'settings.json',{})
        for key in ('episodes_per_update','workers','gae_clock','gae_lambda','gamma','human_dataset','human_start_ratio','human_bc_weight','human_bc_decay_updates','human_pretrain_epochs'):
            value=getattr(args,key,None)
            if value is not None:settings[key]=value
        if progress.get('certified'):raise ValueError('Certified experiment is immutable')
        if not args.diagnostic and (settings.get('baseline_budget',4)!=4 or settings.get('eval_seeds',24)<24):
            raise ValueError('Automatic production training requires the full old Hell budget and at least 48 validation games')
        device=args.device or progress.get('runtime',{}).get('device','cpu')
        pinned=source_manifest();state=read_json(root/'state.json',{})
        stop=root/'stop.request'
        # This explicit start is the only place that clears controller stop files.
        for path in (stop,run/'stop.request'):
            if path.exists():path.unlink()
        previous=None
        latest=read_json(root/'latest.json')
        if latest:previous=read_json(latest['report'])
        active=state.get('active_cycle')
        if active:
            folder=root/'cycles'/active
            if not (folder/'report.json').exists():
                previous=finish(run,root,folder,read_json(folder/'plan.json'),'recovered_after_interruption',previous)
        def persist(phase,**extra):
            state.update(status=phase,updated=datetime.now(timezone.utc).isoformat(),device=device,**extra)
            write_json(root/'state.json',state)
        if previous is None:
            # Analyze the last completed block before the first managed cycle.
            config=configuration(settings,progress);end=progress['updates'];start=max(0,end-args.updates_per_cycle)
            previous=build_report(run,start,end,config);previous['cycle']=0;previous['source_manifest']=pinned
            publish(root,root/'cycles'/'000000',previous)
        config=previous['next_configuration'] if previous.get('can_continue') else configuration(settings,progress)
        next_cycle=max(int(path.name) for path in (root/'cycles').iterdir() if path.is_dir() and path.name.isdigit())+1
        if previous.get('outcome')=='stopped' and previous.get('problems'):
            # Older reports counted stop_requested as an engine failure. Recheck
            # original game results; retain the original report as audit evidence.
            review=build_report(run,previous['start_update'],previous['end_update'],previous['configuration'],'stopped')
            review['cycle']=previous['cycle'];review['review_of']=latest['report']
            publish(root,root/'resume-reviews'/str(time.time_ns()),review);previous=review
        acknowledged=recovery_valid(run,latest['report']) if latest else False
        if acknowledged:state['recovery']=str(root/'recovery.json')
        if previous.get('problems') and not acknowledged:
            persist('needs_review',active_cycle=None,latest_report=str(root/'latest.md'));ensure_running(run);return
        persist('starting',active_cycle=None,updates_per_cycle=args.updates_per_cycle,cycle_limit=args.cycles,diagnostic=args.diagnostic)
        ensure_running(run)
        try:
            for repetition in range(args.cycles or sys.maxsize):
                if stop.exists():persist('stopped',active_cycle=None);break
                if source_manifest()!=pinned:raise RuntimeError('Source changed while automation was running; refusing an unreviewed cycle')
                progress=read_json(run/'status.json');cycle=next_cycle+repetition;folder=root/'cycles'/f'{cycle:06d}';folder.mkdir(exist_ok=False)
                plan=dict(cycle=cycle,start_update=progress['updates'],planned_updates=args.updates_per_cycle,
                          collection=dict(episodes_per_update=settings.get('episodes_per_update',64),workers=settings.get('workers',8)),
                          credit_assignment=dict(gae_clock=settings.get('gae_clock'),gae_lambda=settings.get('gae_lambda'),gamma=settings.get('gamma')),
                          configuration=config,source_manifest=pinned,created=datetime.now(timezone.utc).isoformat())
                command=training_command(run,settings,config,args.updates_per_cycle,device,migration=args.allow_runtime_migration and repetition==0,diagnostic=args.diagnostic,
                                         training_migration=getattr(args,'allow_training_migration',False) and repetition==0)
                plan['command']=command;write_json(folder/'plan.json',plan);persist('training',active_cycle=folder.name,cycle=cycle)
                with (folder/'training.stdout.log').open('w',encoding='utf-8') as stdout,(folder/'training.stderr.log').open('w',encoding='utf-8') as stderr:
                    child=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                    persist('training',child_pid=child.pid)
                    try:returncode=child.wait()
                    except KeyboardInterrupt:
                        stop.touch();(run/'stop.request').touch();returncode=child.wait()
                persist('analyzing',child_pid=None)
                stopped=stop.exists() or (run/'stop.request').exists()
                outcome='stopped' if stopped else 'complete' if returncode==0 else 'training_error'
                report=finish(run,root,folder,plan,outcome,previous);report['returncode']=returncode;publish(root,folder,report)
                print(json.dumps(dict(cycle=cycle,updates=report['end_update'],outcome=outcome,changes=report['changes'],problems=report['problems'],report=str(folder/'report.md')),ensure_ascii=False),flush=True)
                if stopped:persist('stopped',active_cycle=None);break
                if report['certified']:persist('passed_not_deployed',active_cycle=None);break
                if not report['can_continue']:persist('needs_review',active_cycle=None,latest_report=str(folder/'report.md'));break
                previous=report;config=report['next_configuration'];persist('between_cycles',active_cycle=None,next_configuration=config)
            else:persist('cycle_limit_reached',active_cycle=None)
        except Exception as exc:
            persist('error',error=type(exc).__name__+': '+str(exc),child_pid=None)
            error=root/'controller-error.md';error.write_text('# 自動訓練流程異常\n\n'+state['error']+'\n\n已停止自動續批；模型保留。\n',encoding='utf-8')
            raise


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--updates-per-cycle',type=int,default=10);parser.add_argument('--cycles',type=int,default=0,help='0 repeats until stopped, certified, or a quality error')
    parser.add_argument('--device',choices=('cpu','cuda','auto'));parser.add_argument('--allow-runtime-migration',action='store_true')
    parser.add_argument('--episodes-per-update',type=int);parser.add_argument('--workers',type=int)
    parser.add_argument('--gae-clock',choices=('engine','decision'));parser.add_argument('--gae-lambda',type=float);parser.add_argument('--gamma',type=float)
    parser.add_argument('--allow-training-migration',action='store_true')
    parser.add_argument('--human-dataset')
    parser.add_argument('--human-start-ratio',type=float);parser.add_argument('--human-bc-weight',type=float)
    parser.add_argument('--human-bc-decay-updates',type=int);parser.add_argument('--human-pretrain-epochs',type=int)
    parser.add_argument('--diagnostic',action='store_true',help='Finite isolated integration checks only; reduced evaluation cannot advance HP')
    args=parser.parse_args()
    if args.updates_per_cycle<1 or args.cycles<0:parser.error('Invalid cycle counts')
    if any(value is not None and value<1 for value in (args.episodes_per_update,args.workers)):parser.error('Positive collection counts required')
    automate(args)


if __name__=='__main__':main()
