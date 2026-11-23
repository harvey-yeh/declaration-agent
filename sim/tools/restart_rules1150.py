"""Start the migrated ygo04-rules1120 run once (after migrate_rules1150.py prepare + preflight), then re-enable the
guardian and the concept-exam watcher. Refuses to start when the preflight is stale or a pause/stop request exists.

  python -X utf8 tools/restart_rules1150.py
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype';sys.path.insert(0,str(PROTO))
from rl_duel.guardian import read,write,busy
from rl_duel.locking import RunLock
RUN=SIM/'runs/ygo04-rules1120';ANACONDA=Path(os.environ.get('ANACONDA_PYTHON','python'))  # the Anaconda python that runs the report and watchers
FLAGS=getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'DETACHED_PROCESS',0)


def main():
    folder=RUN/'guardian';folder.mkdir(exist_ok=True)
    with RunLock(RUN/'launch.lock'):
        if busy(RUN.parent/f'{RUN.name}.lock'):raise RuntimeError('This run is already training')
        if any((RUN/name).exists() for name in ('pause.request','stop.request')):raise RuntimeError('User pause/stop wins; not starting')
        proof=read(RUN/'preflight.json');status=read(RUN/'status.json');launch=read(RUN/'launch.json')
        if not proof.get('passed') or proof['update']!=status['updates'] or status.get('status')!='prepared_rules1150':raise RuntimeError('Current preflight of the prepared run required')
        pyd=next(Path(launch['env']['XZ_ENGINE_BUILD']).glob('xz_engine*.pyd'))
        import hashlib
        if hashlib.sha256(pyd.read_bytes()).hexdigest()!=proof['cpp_sha256']:raise RuntimeError('C++ changed after preflight')
        env=dict(os.environ,**launch['env'])
        log=SIM/'runs'/f'{RUN.name}.stdout-{time.strftime("%Y%m%d")}-rules1150.log'
        with log.open('ab') as output:
            process=subprocess.Popen([launch['python'],'-X','utf8',launch['script'],*launch['argv']],cwd=SIM,env=env,stdout=output,stderr=subprocess.STDOUT,creationflags=FLAGS)
        started=time.time();state=None
        while time.time()-started<1200:
            time.sleep(10);state=read(RUN/'status.json',{})
            if process.poll() is not None:raise RuntimeError(f'Trainer exited with {process.returncode}; see {log}')
            if state.get('status')=='training' and state.get('updates',0)>proof['update']:break
        else:raise RuntimeError('Trainer did not report a new update within 20 minutes; see '+str(log))
        route=read(folder/'config.json');write(folder/'config.json',dict(route,enabled=True,startup_grace_until=time.time()+180))
        with (folder/'stdout.log').open('ab') as output:
            guard=subprocess.Popen([str(ANACONDA),'-X','utf8',str(PROTO/'tools/ygo_training_watch.py'),'watch','--run',str(RUN)],cwd=PROTO,stdout=output,stderr=subprocess.STDOUT,creationflags=FLAGS)
        exam=subprocess.run([str(ANACONDA),'-X','utf8',str(PROTO/'tools/concept_exam_watch.py'),'start'],cwd=PROTO,capture_output=True,text=True,encoding='utf-8',timeout=120)
        result=dict(started=started,pid=process.pid,guardian_pid=guard.pid,rules=proof['rules']['version'],source_update=proof['update'],first_update=state.get('updates'),
                    log=str(log),concept_watch=(exam.stdout+exam.stderr).strip()[-400:],at=time.strftime('%Y-%m-%d %H:%M:%S'))
        history=RUN/'resume-history';history.mkdir(exist_ok=True)
        write(history/f'{time.time_ns()}.json',result);write(RUN/'resume.json',result);print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
