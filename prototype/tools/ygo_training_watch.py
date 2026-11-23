"""Same-thread fault watch for a single C++ PPO run; never starts training."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

PROTO=Path(__file__).resolve().parents[1];sys.path.insert(0,str(PROTO))
from rl_duel.guardian import read,write,busy,notify
from rl_duel.locking import RunLock


def inspect(run,config,orphan_since=None):
    status=read(run/'status.json',{});phase=status.get('status')
    live=busy(run.parent/f'{run.name}.lock')
    state=dict(status='watching',updated=time.time(),running=live,updates=status.get('updates'),pid=os.getpid())
    if any((run/name).exists() for name in ('pause.request','stop.request')) or phase in ('paused_by_user','stopped_by_user','stopped'):
        state['status']='stopped_by_user';return state,None,None
    if not config.get('enabled') or phase in ('certified','needs_user'):
        state['status']=phase if phase in ('certified','needs_user') else 'disabled';return state,None,None
    if time.time()<config.get('startup_grace_until',0):return state,None,None
    orphan_since=(orphan_since or time.time()) if not live else None
    error=status.get('error') if phase=='error' else None
    if phase=='error' and not error:error='Trainer reports error; inspect stderr and checkpoint'
    # A failed trainer normally releases its lock. That is a symptom of the
    # already reported error, not a second incident after the 60-second grace.
    if not error and orphan_since and time.time()-orphan_since>=60:
        error='Trainer lock released without user pause or normal completion'
    return state,orphan_since,error


def poll(run,folder,config,orphan_since=None):
    state,orphan_since,error=inspect(run,config,orphan_since)
    if state['status']=='stopped_by_user':
        config.update(enabled=False);write(folder/'config.json',config)
    if error:
        snapshot=read(run/'status.json',{})
        identifier=hashlib.sha256(json.dumps([error,snapshot.get('updates'),snapshot.get('updated')]).encode()).hexdigest()[:20]
        path=folder/'interventions'/identifier/'incident.json';path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():write(path,dict(id=identifier,status='open',created=time.time(),run=str(run),
            error=error,snapshot=snapshot,protocol='ygo-rules1120-watch-v1'))
        receipt=path.with_name('notification.json');delivery=read(receipt,{})
        if delivery.get('delivered'):state['status']='awaiting_agent'
        elif delivery.get('attempts',0)>=3:state['status']='notification_failed'
        elif time.time()-delivery.get('attempted_at',0)>=60:
            delivery.update(attempts=delivery.get('attempts',0)+1,attempted_at=time.time())
            try:delivery.update(delivered=True,response=notify(config,path));state['status']='awaiting_agent'
            except (OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
                delivery.update(delivered=False,error=str(exc));state['status']='retrying_notification'
            write(receipt,delivery)
        state['incident']=str(path)
    write(folder/'state.json',state)
    return state,orphan_since


def watch(run):
    folder=run/'guardian'
    with RunLock(folder/'runner.lock'):
        orphan_since=None
        while True:
            config=read(folder/'config.json',{})
            if read(folder/'state.json',{}).get('status')=='needs_user':return
            state,orphan_since=poll(run,folder,config,orphan_since)
            if state['status'] in ('disabled','stopped_by_user','certified','needs_user','notification_failed'):return
            time.sleep(15)


def resolve(run,incident_path,evidence_path):
    """Acknowledge an audited repair without starting processes or certifying it."""
    incident_path=Path(incident_path).resolve();evidence_path=Path(evidence_path).resolve()
    incident_path.relative_to((run/'guardian/interventions').resolve())
    if busy(run.parent/f'{run.name}.lock') or busy(run/'guardian/runner.lock'):
        raise RuntimeError('Stop writers and the fault watcher before resolving')
    if any((run/n).exists() for n in ('pause.request','stop.request')):raise RuntimeError('User stop wins')
    incident=read(incident_path);status=read(run/'status.json');proof=read(evidence_path)
    if incident_path.with_name('resolution.json').exists():raise RuntimeError('Already resolved')
    if incident['run']!=str(run) or status.get('error')!=incident['error'] or status['updates']!=incident['snapshot']['updates']:
        raise RuntimeError('Incident no longer matches the current failure')
    if not proof.get('root_cause') or not proof.get('changes') or proof.get('reproduction',{}).get('passed') is not True:
        raise ValueError('Root cause, changes and original reproduction required')
    checks=proof.get('checks')
    if not checks or any(c.get('exit_code')!=0 or not c.get('command') or not c.get('result') for c in checks):
        raise ValueError('Every verification check must pass')
    sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    preservation=proof['preservation']
    if not preservation['before'] or preservation['before']!=preservation['after']:raise ValueError('Training state changed')
    if proof['checkpoint_sha256']!=sha(run/'latest.pt'):raise ValueError('Evidence checkpoint changed')
    if proof['target_sha256']!=sha(PROTO/'ai_lab/target.json'):raise ValueError('Acceptance changed')
    for path,digest in proof['code_hashes'].items():
        if sha(path)!=digest:raise ValueError('Repair code changed after verification')
    frozen=read(PROTO/'baselines/hell_v1_9_1/policy-manifest.json')['frozen_hashes']
    if proof['frozen_baseline_hashes']!=frozen:raise ValueError('Frozen baseline manifest changed')
    for name,digest in frozen.items():
        if sha(PROTO/'baselines/hell_v1_9_1'/name)!=digest:raise ValueError('Frozen baseline changed')
    record=dict(verified=True,created=time.time(),incident=str(incident_path),incident_sha256=sha(incident_path),
        evidence=str(evidence_path),evidence_sha256=sha(evidence_path),update=status['updates'],
        checkpoint_sha256=proof['checkpoint_sha256'],preservation=preservation)
    write(incident_path.with_name('resolution.json'),record);write(run/'guardian/recovery.json',record)
    status.update(status='repaired_pending_resume',updated=time.strftime('%Y-%m-%d %H:%M:%S'))
    status.pop('error',None);write(run/'status.json',status)
    write(run/'guardian/state.json',dict(status='resolved',incident=str(incident_path),updated=time.time(),running=False))
    return record


def supersede(run,incident_path,parent_path,evidence_path):
    """Close only a proven duplicate; never alter training or its current fault."""
    incident_path=Path(incident_path).resolve();parent_path=Path(parent_path).resolve();evidence_path=Path(evidence_path).resolve()
    for path in (incident_path,parent_path):path.relative_to((run/'guardian/interventions').resolve())
    if incident_path==parent_path:raise ValueError('Duplicate must refer to another incident')
    child=read(incident_path);parent=read(parent_path);resolved=read(parent_path.with_name('resolution.json'),{})
    sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    if child['run']!=str(run) or parent['run']!=str(run):raise ValueError('Different runs')
    if not resolved.get('verified') or resolved.get('incident_sha256')!=sha(parent_path):raise ValueError('Original incident has not been verified resolved')
    if resolved.get('evidence_sha256')!=sha(resolved['evidence']):raise ValueError('Original repair evidence changed')
    keys=('status','updated','updates','error')
    if any(child['snapshot'].get(k)!=parent['snapshot'].get(k) for k in keys):raise ValueError('Different failure snapshots')
    if child['error']!='Trainer lock released without user pause or normal completion' or parent['error']!=parent['snapshot'].get('error'):
        raise ValueError('Not a duplicate of a known trainer error')
    proof=read(evidence_path)
    if not proof.get('root_cause') or not proof.get('changes') or proof.get('reproduction',{}).get('passed') is not True:
        raise ValueError('Reproduction and repair evidence required')
    if not proof.get('checks') or any(c.get('exit_code')!=0 or not c.get('command') or not c.get('result') for c in proof['checks']):
        raise ValueError('Every verification check must pass')
    destination=incident_path.with_name('resolution.json')
    if destination.exists():raise RuntimeError('Already acknowledged')
    record=dict(status='superseded',verified=True,created=time.time(),incident=str(incident_path),incident_sha256=sha(incident_path),
        duplicate_of=str(parent_path),original_resolution_sha256=sha(parent_path.with_name('resolution.json')),
        evidence=str(evidence_path),evidence_sha256=sha(evidence_path),
        note='Same error snapshot; known failure was overwritten by orphan timeout. Existing training is left running.')
    write(destination,record);return record


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',nargs='?',choices=('watch','resolve','supersede'),default='watch')
    p.add_argument('--run',type=Path,required=True);p.add_argument('--incident',type=Path);p.add_argument('--evidence',type=Path)
    p.add_argument('--parent-incident',type=Path);a=p.parse_args()
    run=a.run.resolve();run.relative_to((PROTO.parent/'sim/runs').resolve())
    if a.action=='resolve':
        if not a.incident or not a.evidence:p.error('resolve requires --incident and --evidence')
        print(json.dumps(resolve(run,a.incident,a.evidence),ensure_ascii=False))
    elif a.action=='supersede':
        if not a.incident or not a.evidence or not a.parent_incident:p.error('supersede requires --incident, --parent-incident and --evidence')
        print(json.dumps(supersede(run,a.incident,a.parent_incident,a.evidence),ensure_ascii=False))
    else:watch(run)
