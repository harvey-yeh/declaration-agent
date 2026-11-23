"""Start the verified continuation once, with a same-conversation fault watch."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype';sys.path.insert(0,str(PROTO))
from rl_duel.guardian import read,write,busy
from rl_duel.locking import RunLock
from rl_duel.rules import file_hashes


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    run=SIM/'runs/ygo04-rules1120';folder=run/'guardian';folder.mkdir(exist_ok=True)
    with RunLock(run/'launch.lock'):
        if busy(run.parent/f'{run.name}.lock'):raise RuntimeError('This run is already training')
        if busy(folder/'runner.lock'):raise RuntimeError('A supervisor already owns this run; inspect it first')
        if any((run/name).exists() for name in ('pause.request','stop.request')):raise RuntimeError('User pause/stop wins; not starting')
        proof=read(run/'preflight.json');migration=read(run/'migration.json');launch=read(run/'launch.json')
        if not proof.get('passed') or proof['update']!=read(run/'status.json')['updates']:raise RuntimeError('Current full-state preflight required')
        if sha(next(Path(launch['env']['XZ_ENGINE_BUILD']).glob('xz_engine*.pyd')))!=proof['cpp_sha256']:raise RuntimeError('C++ changed after preflight')
        if file_hashes(PROTO)!=proof['rules']['hashes']:raise RuntimeError('Rules changed after preflight')
        if sha(PROTO/'ai_lab/target.json')!=migration['target_sha256']:raise RuntimeError('Acceptance changed')
        for name,digest in migration['source_files'].items():
            if sha(Path(migration['source'])/name)!=digest:raise RuntimeError('Source checkpoint changed')
        route=read(PROTO/'ai_lab/reporting/inspection/config.json')
        if route['thread']!=os.environ.get('CODEX_THREAD_ID'):raise RuntimeError('Fault watch must use this conversation')
        if not Path(route['codex']).is_file() or not Path(route['skill']).is_file():raise RuntimeError('Notification route missing')
        check=subprocess.run([route['codex'],'queue','--help'],capture_output=True,timeout=30,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if check.returncode:raise RuntimeError('Same-thread queue CLI unavailable')
        write(folder/'config.json',dict(route,enabled=True,startup_grace_until=time.time()+120))
        write(folder/'state.json',dict(status='starting',updated=time.time(),thread=route['thread']))
        state=read(run/'status.json');state.update(status='starting',updated=time.strftime('%Y-%m-%d %H:%M:%S'));write(run/'status.json',state)
        env=dict(os.environ,**launch['env']);flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
        with (run/'launcher.log').open('ab') as output:
            process=subprocess.Popen([launch['python'],'-X','utf8',launch['script'],*launch['argv']],cwd=SIM,env=env,
                stdout=output,stderr=output,creationflags=flags)
        with (folder/'stdout.log').open('ab') as output:
            guard=subprocess.Popen([sys.executable,'-X','utf8',str(PROTO/'tools/ygo_training_watch.py'),'--run',str(run)],
                cwd=PROTO,stdout=output,stderr=output,creationflags=flags)
        result=dict(started=time.time(),pid=process.pid,guardian_pid=guard.pid,thread=route['thread'],
            notification_cli_verified=True,run=str(run),rules=proof['rules']['version'],source_update=proof['update'])
        history=run/'resume-history';history.mkdir(exist_ok=True)
        write(history/f'{time.time_ns()}.json',result);write(run/'resume.json',result);print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
