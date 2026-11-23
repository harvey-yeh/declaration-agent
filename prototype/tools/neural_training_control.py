"""Small standard-library entry point for Windows training controls."""
import argparse
from datetime import datetime,timezone,timedelta
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rl_duel.locking import RunLock
from tools.training_report import ensure_running as ensure_reporter,NAME as REPORT_NAME


def latest():
    pointer=ROOT/'ai_lab/neural/latest-run.json'
    if not pointer.exists():return None,None
    run=Path(json.loads(pointer.read_text(encoding='utf-8'))['directory']).resolve()
    run.relative_to((ROOT/'ai_lab/neural').resolve())
    return run,json.loads((run/'status.json').read_text(encoding='utf-8'))


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('start','auto','batch','stop','status','report'))
    p.add_argument('--device',choices=('cpu','cuda','auto'));p.add_argument('--minibatch',type=int)
    p.add_argument('--updates',type=int,default=100,help='Updates for an explicit one-shot batch')
    p.add_argument('--updates-per-cycle',type=int,default=10);p.add_argument('--cycles',type=int,default=0)
    p.add_argument('--allow-runtime-migration',action='store_true');p.add_argument('--allow-training-migration',action='store_true')
    p.add_argument('--episodes-per-update',type=int);p.add_argument('--workers',type=int)
    p.add_argument('--gae-clock',choices=('engine','decision'));p.add_argument('--gae-lambda',type=float);p.add_argument('--gamma',type=float)
    p.add_argument('--human-dataset');p.add_argument('--human-start-ratio',type=float);p.add_argument('--human-bc-weight',type=float)
    p.add_argument('--human-bc-decay-updates',type=int);p.add_argument('--human-pretrain-epochs',type=int)
    args=p.parse_args()
    run,status=latest()
    if args.action=='report':
        if not run:
            print('尚無自動分析報告，請先執行自動訓練與分析。');return
        ensure_reporter(ROOT)
        report=ROOT.parent/REPORT_NAME;print('最新訓練報告：',report)
        if os.name=='nt':os.startfile(report)
        return
    if args.action=='status':
        if not run:print('尚無神經網路訓練紀錄');return
        try:
            with RunLock(run/'run.lock'):running=False
        except RuntimeError:running=True
        print('資料夾：',run);print('狀態：',status['status']);print('目前血量：',status['current_hp'])
        print('程序執行中：',running)
        if (run/'automation/state.json').exists():
            automation=json.loads((run/'automation/state.json').read_text(encoding='utf-8'))
            try:
                with RunLock(run/'automation/runner.lock'):automatic=False
            except RuntimeError:automatic=True
            print('自動流程執行中：',automatic);print('自動流程階段：',automation['status'])
            print('分析報告：',run/'automation/latest.md')
            guardian_path=run/'automation/guardian/state.json'
            if guardian_path.exists():
                guardian=json.loads(guardian_path.read_text(encoding='utf-8'))
                print('AI 錯誤介入監控：',guardian['status'])
        print('模型更新裝置：',status.get('runtime',{}).get('device','cpu'))
        if status.get('runtime',{}).get('gpu'):print('顯示卡：',status['runtime']['gpu'])
        print('對局推論裝置：',status.get('rollout_device','cpu'))
        print('已通過級別：',status['completed_stage_hps']);print('PPO 批次：',status['updates'])
        print('實際對局：',status['episodes']);print('PPO 樣本：',status['training_samples']);print('PPO 梯度更新：',status['optimizer_steps'])
        if status.get('training_protocol'):print('信用分配配方：',json.dumps(status['training_protocol'],ensure_ascii=False))
        if status.get('collection_protocol'):print('收集設定：',json.dumps(status['collection_protocol'],ensure_ascii=False))
        if status['validations']:
            recent=status['validations'][-1]
            if recent.get('interrupted'):print('最近獨立驗證：使用者中止，不計完整勝率或通過門檻。')
            else:print('最近獨立驗證：',json.dumps(recent,ensure_ascii=False))
        print('通過最終驗收：',status['certified']);return
    if args.action=='stop':
        if not run:print('尚無訓練程序');return
        (run/'stop.request').write_text('user stop requested',encoding='utf-8')
        if (run/'automation').exists():(run/'automation/stop.request').write_text('user stop requested',encoding='utf-8')
        print('已要求保存並停止；請稍後查看狀態。');return
    if run:ensure_reporter(ROOT)
    requested=args.device or (status.get('runtime',{}).get('device','cpu') if status else 'cpu')
    cuda_python=ROOT/'.rl-cuda-venv/Scripts/python.exe'
    python=cuda_python if requested=='cuda' or requested=='auto' and cuda_python.exists() else ROOT/'.rl-venv/Scripts/python.exe'
    if not python.exists():raise RuntimeError('請先安裝對應的 CPU／CUDA 訓練環境')
    if run:
        if (run/'automation').exists():
            try:
                with RunLock(run/'automation/runner.lock'):pass
            except RuntimeError:
                print('自動訓練與分析已在執行，請查看進度或先保存並停止。');return
        try:
            with RunLock(run/'run.lock'):pass
        except RuntimeError:
            print('這批訓練已在執行，請使用「查看AI訓練進度.cmd」，或先保存並停止。');return
    if args.action in ('start','auto'):
        if status and status.get('certified'):
            print('此模型已通過最終驗收；不自動建立新實驗或部署。');return
        if not run:
            name='neural-'+datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
            initialized=subprocess.call([str(python),'-X','utf8',str(ROOT/'tools/train_neural.py'),'--name',name,'--device',requested,'--updates','1'],cwd=ROOT)
            if initialized:raise SystemExit(initialized)
            run,status=latest()
        if args.minibatch is not None:raise ValueError('Automatic mode preserves the run minibatch; configure a separate one-shot batch explicitly')
        command=[str(python),'-X','utf8',str(ROOT/'tools/automate_neural_training.py'),'--run',str(run),
                 '--device',requested,'--updates-per-cycle',str(args.updates_per_cycle),'--cycles',str(args.cycles)]
        if args.allow_runtime_migration:command.append('--allow-runtime-migration')
        if args.allow_training_migration:command.append('--allow-training-migration')
        for key in ('episodes_per_update','workers','gae_clock','gae_lambda','gamma','human_dataset','human_start_ratio','human_bc_weight','human_bc_decay_updates','human_pretrain_epochs'):
            value=getattr(args,key)
            if value is not None:command.extend(['--'+key.replace('_','-'),str(value)])
        raise SystemExit(subprocess.call(command,cwd=ROOT))
    command=[str(python),'-X','utf8',str(ROOT/'tools/train_neural.py')]
    command+=['--device',requested,'--updates',str(args.updates)]
    if args.minibatch is not None:command+=['--minibatch',str(args.minibatch)]
    elif run and (run/'settings.json').exists():
        previous=json.loads((run/'settings.json').read_text(encoding='utf-8'));command+=['--minibatch',str(previous.get('minibatch',32))]
    if args.allow_runtime_migration:command+=['--allow-runtime-migration']
    if args.allow_training_migration:command.append('--allow-training-migration')
    for key in ('episodes_per_update','workers','gae_clock','gae_lambda','gamma','human_dataset','human_start_ratio','human_bc_weight','human_bc_decay_updates','human_pretrain_epochs'):
        value=getattr(args,key)
        if value is not None:command.extend(['--'+key.replace('_','-'),str(value)])
    if run and not status.get('certified'):command+=['--resume',str(run)]
    else:command+=['--name','neural-'+datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')]
    raise SystemExit(subprocess.call(command,cwd=ROOT))


if __name__=='__main__':main()
