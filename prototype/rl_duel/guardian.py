"""Low-cost local supervision: queue incidents to the same Codex conversation."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from .locking import RunLock

ROOT=Path(__file__).resolve().parents[1]


def read(path,default=None):
    path=Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def write(path,value):
    """Commit complete JSON atomically, tolerating brief Windows reader locks.

    Bounded retries apply only to Windows access/sharing violations. Permanent
    denial still raises, and the previous destination remains intact.
    """
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(value,ensure_ascii=False,indent=2)
    descriptor,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
    temp=Path(name)
    try:
        with os.fdopen(descriptor,'w',encoding='utf-8') as handle:handle.write(data)
        delays=(.005,.01,.02,.04,.08,.16,.32)
        for attempt in range(len(delays)+1):
            try:temp.replace(path);return
            except OSError as exc:
                if os.name!='nt' or getattr(exc,'winerror',None) not in (5,32,33) or attempt==len(delays):raise
                time.sleep(delays[attempt])
    finally:
        temp.unlink(missing_ok=True)


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_hashes():
    paths=list((ROOT/'rl_duel').glob('*.py'))+[ROOT/name for name in ('engine.py','cards.py','card_controls.py')]
    return {str(path.relative_to(ROOT)):sha(path) for path in sorted(paths)}


def busy(path):
    if not Path(path).exists():return False
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def location(run):
    run=Path(run).resolve();run.relative_to((ROOT/'ai_lab/neural').resolve())
    if not (run/'latest.pt').exists():raise ValueError('Existing neural run required')
    root=run/'automation';root.mkdir(exist_ok=True);return run,root


def snapshot(run):
    run,root=location(run);state=read(root/'state.json',{});status=read(run/'status.json',{})
    pointer=read(root/'latest.json',{});report=Path(pointer['report']) if pointer.get('report') else None
    if report:report.resolve().relative_to(run)
    return dict(automation=state,status=status.get('status'),updates=status.get('updates'),hp=status.get('current_hp'),
                weight_hash=status.get('weight_hash'),training_running=busy(run/'run.lock'),controller_running=busy(root/'runner.lock'),
                report=str(report) if report else None,report_sha256=sha(report) if report and report.exists() else None,
                manual_stop=(run/'stop.request').exists() or (root/'stop.request').exists())


def incident(run,observed=None):
    run,root=location(run);observed=observed or snapshot(run)
    key=dict(report=observed['report_sha256'],phase=observed['automation'].get('status'),cycle=observed['automation'].get('cycle'),
             updates=observed['updates'],error=observed['automation'].get('error'))
    identifier=hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()[:20]
    folder=root/'interventions'/identifier;folder.mkdir(parents=True,exist_ok=True)
    path=folder/'incident.json'
    if not path.exists():write(path,dict(id=identifier,created=datetime.now(timezone.utc).isoformat(),run=str(run),snapshot=observed))
    return folder


def recovery_valid(run,report_path):
    record=read(Path(run)/'automation/recovery.json')
    if not record or not report_path:return False
    run,root=location(run)
    status=read(run/'status.json',{})
    try:
        return (record['report_sha256']==sha(report_path) and record['updates']==status['updates'] and
                record['checkpoint_sha256']==sha(run/'latest.pt') and record['code_hashes']==code_hashes() and
                record['evidence_sha256']==sha(record['evidence']) and record['verified'] is True)
    except (KeyError,OSError):return False


def resolve(run,evidence_path):
    run,root=location(run)
    if busy(run/'run.lock') or busy(root/'runner.lock'):raise RuntimeError('Stop writers before acknowledging a repair')
    evidence_path=Path(evidence_path).resolve();evidence_path.relative_to(ROOT.resolve());proof=read(evidence_path)
    if not proof or not proof.get('root_cause') or not proof.get('changes'):raise ValueError('Root cause and changes required')
    checks=proof.get('checks')
    if not checks or any(c.get('exit_code')!=0 or not c.get('command') or not c.get('result') for c in checks):raise ValueError('All verification commands must have passed')
    if proof.get('reproduction',{}).get('passed') is not True:raise ValueError('Original failure must be reproduced and verified fixed')
    folder=incident(run);view=snapshot(run)
    if not view['report']:raise ValueError('A failure report is required')
    destination=folder/'repair-evidence.json';write(destination,proof)
    record=dict(verified=True,created=datetime.now(timezone.utc).isoformat(),incident=str(folder/'incident.json'),
                report=view['report'],report_sha256=view['report_sha256'],updates=view['updates'],weight_hash=view['weight_hash'],
                checkpoint_sha256=sha(run/'latest.pt'),code_hashes=code_hashes(),evidence=str(destination),evidence_sha256=sha(destination))
    write(folder/'resolution.json',record);write(root/'recovery.json',record)
    print(json.dumps(dict(resolution=str(folder/'resolution.json'),updates=view['updates']),ensure_ascii=False))


def ensure_running(run):
    config=read(Path(run)/'automation/guardian/config.json')
    if not config:return None
    run,root=location(run)
    if not config or not config.get('enabled') or busy(root/'guardian/runner.lock'):return None
    if read(root/'guardian/state.json',{}).get('status')=='needs_user':return None
    with (root/'guardian/stdout.log').open('a',encoding='utf-8') as out,(root/'guardian/stderr.log').open('a',encoding='utf-8') as err:
        return subprocess.Popen([sys.executable,'-X','utf8',str(ROOT/'tools/training_guardian.py'),'watch','--run',str(run)],
                                cwd=ROOT,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0).pid


def notify(config,path):
    prompt=(f'使用 $xuanzhan-training，先讀取 {config["skill"]}。這是已授權的宣戰訓練故障介入，'
            f'事件檔案：{path}。請核對事件仍有效，直接診斷、修復、驗證、寫修復報告並接回原訓練；'
            '不要只回報 needs_review，不另開代理，不修改凍結基準或降低驗收標準。'
            '使用者若已停止則不要重啟。確實無法解決時記錄 needs_user 再向使用者提最少必要問題。')
    result=subprocess.run([config['codex'],'queue','--thread',config['thread'],'--message',prompt],
                          cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=45,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    if result.returncode:raise RuntimeError((result.stderr or result.stdout)[-1200:])
    return result.stdout.strip()


def watch(run,once=False):
    run,root=location(run);folder=root/'guardian';folder.mkdir(exist_ok=True)
    with RunLock(folder/'runner.lock'):
        config=read(folder/'config.json');state=read(folder/'state.json',{});orphan_since=None
        if not config or not config.get('enabled'):return
        while True:
            if read(folder/'state.json',{}).get('status')=='needs_user':return
            observed=snapshot(run);phase=observed['automation'].get('status')
            if observed['manual_stop'] or phase=='stopped':
                state.update(status='stopped',updated=time.time());write(folder/'state.json',state);return
            if phase in ('passed_not_deployed','cycle_limit_reached'):
                state.update(status='complete',updated=time.time());write(folder/'state.json',state);return
            orphan=phase in ('training','analyzing','starting','between_cycles') and not observed['controller_running']
            if orphan and orphan_since is None:orphan_since=time.time()
            if not orphan:orphan_since=None
            failed=phase in ('needs_review','error') or orphan and time.time()-orphan_since>=60
            if failed:
                event=incident(run,observed);identifier=event.name
                receipt=read(event/'notification.json')
                if not receipt or not receipt.get('delivered'):
                    attempts=receipt.get('attempts',0) if receipt else 0
                    if attempts>=3:
                        state.update(status='notification_failed',incident=str(event/'incident.json'),updated=time.time())
                        write(folder/'state.json',state);return
                    try:
                        response=notify(config,event/'incident.json')
                        receipt=dict(delivered=True,attempts=attempts+1,response=response,at=time.time())
                    except (OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
                        receipt=dict(delivered=False,attempts=attempts+1,error=str(exc),at=time.time())
                    write(event/'notification.json',receipt)
                state.update(status='awaiting_agent' if receipt.get('delivered') else 'retrying_notification',incident=str(event/'incident.json'),updated=time.time())
            else:state.update(status='watching',updated=time.time())
            write(folder/'state.json',state)
            if once:return
            time.sleep(15)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('bind','watch','snapshot','resolve','needs-user'))
    parser.add_argument('--run',type=Path,required=True);parser.add_argument('--thread');parser.add_argument('--codex',type=Path)
    parser.add_argument('--skill',type=Path);parser.add_argument('--evidence',type=Path);parser.add_argument('--reason');parser.add_argument('--question')
    parser.add_argument('--once',action='store_true');args=parser.parse_args();run,root=location(args.run)
    if args.action=='snapshot':print(incident(run)/'incident.json')
    elif args.action=='resolve':resolve(run,args.evidence)
    elif args.action=='needs-user':
        if not args.reason or not args.question:parser.error('Reason and question required')
        write(root/'guardian/state.json',dict(status='needs_user',reason=args.reason,question=args.question,updated=time.time()))
    elif args.action=='bind':
        cli=args.codex or shutil.which('codex');thread=args.thread or os.getenv('CODEX_THREAD_ID')
        if not cli or not Path(cli).exists() or not thread or not args.skill or not args.skill.exists():parser.error('Local codex, same conversation UUID and installed skill are required')
        if os.getenv('CODEX_THREAD_ID') and thread!=os.getenv('CODEX_THREAD_ID'):parser.error('Bind only to the current conversation')
        write(root/'guardian/config.json',dict(enabled=True,codex=str(cli),thread=thread,skill=str(args.skill.resolve())))
        write(root/'guardian/state.json',dict(status='bound',updated=time.time()));print('Bound to the current conversation')
    else:watch(run,args.once)


if __name__=='__main__':main()
