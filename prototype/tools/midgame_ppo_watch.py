"""Lightweight same-conversation fault supervisor for the isolated PPO pilot.

Never starts training. User pause disables the pilot; errors/orphaned processes
queue one bounded repair request to the already configured conversation.
"""
import argparse
from datetime import datetime,timezone,timedelta
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

PROTO=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PROTO))
from rl_duel.locking import RunLock
from rl_duel.guardian import notify


def read(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:return default


def write(path,data):
    path=Path(path);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)


def busy(path):
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def stamp():return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')


def once(folder,config,orphan_since=None):
    plan=read(folder/'plan.json',{});status=read(folder/'status.json',{})
    main=Path(plan['source_run']);main_status=read(main/'status.json',{})
    running=busy(folder/'runner.lock');control=read(folder/'config.json',{})
    view=dict(status='watching',updated=stamp(),running=running,pid=os.getpid())
    if main_status.get('status') in ('paused_by_user','stopped_by_user') or any((main/p).exists() for p in ('pause.request','stop.request')):
        control.update(enabled=False,reload_pending=False);write(folder/'config.json',control);view['status']='stopped_by_user';return view,None
    # A one-off implementation reload waits for a committed arm checkpoint.
    # No unfinished trajectories are trained; each arm resumes its own saved RNG.
    if control.get('reload_after_a') and (status.get('arms',{}).get('A',{}).get('round',0)>=control['reload_after_a']):
        control.update(enabled=False,reload_pending=True);control.pop('reload_after_a',None)
        write(folder/'config.json',control);view['status']='reloading';return view,None
    if control.get('reload_pending'):
        if running:view['status']='reloading';return view,None
        control.update(enabled=True,reload_pending=False,reload_grace_until=time.time()+60);write(folder/'config.json',control)
        python=read(PROTO/'ai_lab/concepts/config.json')['python']
        with (folder/'reload.log').open('a',encoding='utf-8') as output:
            process=subprocess.Popen([python,'-X','utf8',str(PROTO.parent/'sim/midgame_ppo.py'),'start','--folder',str(folder)],
                cwd=PROTO.parent,stdout=output,stderr=output,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        write(folder/'reload-event.json',dict(time=stamp(),source_round=status.get('round'),arms=status.get('arms'),launcher_pid=process.pid))
        view['status']='reload_started';return view,None
    if control.get('reload_grace_until',0)>time.time() and status.get('status')=='paused_by_user':
        view['status']='reloading';return view,None
    if not control.get('enabled') or status.get('status') in ('complete','needs_user'):
        phase=status.get('status')
        view['status']=phase if phase in ('complete','paused_by_user','paused_low_memory','paused_vram','needs_user') else 'disabled';return view,None
    if not running and status.get('status') not in ('prepared','error'):
        orphan_since=orphan_since or time.time()
    else:orphan_since=None
    error=status.get('error') if status.get('status')=='error' else ('Pilot process exited unexpectedly' if orphan_since and time.time()-orphan_since>30 else None)
    if error:
        key=hashlib.sha256(json.dumps([error,status.get('current_arm'),status.get('current_round')],ensure_ascii=False).encode()).hexdigest()[:20]
        incident=folder/'interventions'/key/'incident.json';incident.parent.mkdir(parents=True,exist_ok=True)
        if not incident.exists():write(incident,dict(protocol='midgame-ppo-ab-v1',id=key,status='open',created=stamp(),
            experiment=str(folder),source_run=plan['source_run'],error=error,snapshot=status))
        delivery=incident.with_name('delivery.json');previous=read(delivery,{})
        if previous.get('sent'):view['status']='repair_notified';return view,orphan_since
        if previous.get('attempts',0)>=3:view['status']='notification_failed';return view,orphan_since
        if time.time()-previous.get('attempted_at',0)<60:return view,orphan_since
        record=dict(attempts=previous.get('attempts',0)+1,attempted_at=time.time())
        try:record.update(sent=True,result=notify(config,incident));view['status']='repair_notified'
        except Exception as exc:record.update(sent=False,error=repr(exc));view['status']='notification_failed'
        write(delivery,record)
    return view,orphan_since


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('start','watch','status'))
    parser.add_argument('--folder',type=Path,required=True);args=parser.parse_args();folder=args.folder.resolve()
    folder.relative_to((PROTO/'ai_lab/midgame').resolve())
    if args.action=='status':print(json.dumps(dict(running=busy(folder/'supervisor.lock'),state=read(folder/'supervisor.json')),ensure_ascii=False));return
    if args.action=='start':
        with RunLock(folder/'supervisor-start.lock'):
            if busy(folder/'supervisor.lock'):print('already_running');return
            with (folder/'supervisor-stdout.log').open('a',encoding='utf-8') as out,(folder/'supervisor-stderr.log').open('a',encoding='utf-8') as err:
                process=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'watch','--folder',str(folder)],
                    cwd=PROTO,stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            print(process.pid);return
    config=read(PROTO/'ai_lab/reporting/inspection/config.json',{})
    if not all(config.get(k) for k in ('thread','codex','skill')):raise ValueError('Existing same-thread repair route required')
    with RunLock(folder/'supervisor.lock'):
        orphan=None
        while True:
            view,orphan=once(folder,config,orphan);write(folder/'supervisor.json',view)
            if view['status'] in ('complete','paused_by_user','paused_low_memory','paused_vram','stopped_by_user','needs_user','disabled'):return
            time.sleep(15)


if __name__=='__main__':main()
