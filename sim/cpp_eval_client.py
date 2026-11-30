"""One isolated GPU evaluation worker at a time. No model/training writes."""
import json
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

PROTO=Path(__file__).resolve().parent.parent/'prototype'
sys.path.insert(0,str(PROTO))
from rl_duel.guardian import read,write

PROTOCOL='cpp-wall4-cuda-v1'
LEGACY_PROTOCOL='python-wall4-cpu-v1'
# 2026-11-27 (user: 「我想把正式驗證跟固定量尺的對手換成當前地獄」): the opponent is the shipped Hell network (a checkpoint,
# argmax on the GPU, every choice checked on the CPU, as the learner), HP 10, standard openings. No search clock.
NEURAL_PROTOCOL='cpp-hellnet-cuda-v1'
PROTOCOLS=(PROTOCOL,NEURAL_PROTOCOL)


def validate_result(record,expected,protocol=PROTOCOL):
    if (record['seed'],record['learner_seat'])!=(expected['seed'],expected['seat']):raise RuntimeError('Evaluation case identity changed')
    if protocol==PROTOCOL:
        qualifiers=(record.get('evaluation_protocol')==PROTOCOL and record.get('engine')=='cpp' and
            record.get('inference_device')=='cuda' and record.get('formal_budget') is True and
            record.get('baseline_budget')==4 and record.get('reaction_budget')==1.6 and
            record.get('baseline_clock')=='wall' and record.get('start_kind')=='standard_opening')
        if not qualifiers or record.get('error') or record.get('unfinished'):raise RuntimeError('Non-formal/incomplete result rejected')
    elif protocol==NEURAL_PROTOCOL:
        qualifiers=(record.get('evaluation_protocol')==NEURAL_PROTOCOL and record.get('engine')=='cpp' and
            record.get('inference_device')=='cuda' and record.get('formal_budget') is True and
            bool(record.get('opponent_sha256')) and record.get('start_kind')=='standard_opening')
        if not qualifiers or record.get('error') or record.get('unfinished'):raise RuntimeError('Non-formal/incomplete result rejected')


def restore_results(source,destination,job):
    """Carry every committed outcome, including losses, without re-sampling it."""
    source=Path(source);old=read(source/'job.json')
    if any(old.get(k)!=job.get(k) for k in ('protocol','cases','checkpoint_sha256','rules_dir','build','clock','budget','device','verify_cpu','opponent_sha256')):
        raise RuntimeError('Recovery job differs from the interrupted evaluation')
    carried={}
    for path in sorted(source.glob('result-*.json')):
        index=int(path.stem.split('-')[1])
        if not 0<=index<len(job['cases']):raise RuntimeError('Invalid recovered case index')
        record=read(path);validate_result(record,job['cases'][index],job['protocol'])
        trace=source/f'private-trace-{index:03d}.json'
        if not trace.is_file() or read(trace).get('result')!=record:raise RuntimeError('Recovered result/trace mismatch')
        shutil.copy2(path,destination/path.name);shutil.copy2(trace,destination/trace.name)
        carried[str(index)]=hashlib.sha256(path.read_bytes()).hexdigest()
    return carried


class CppEvaluationClient:
    def __init__(self,run,threads=3,concurrent=12,memory_fraction=.12,opponent=None):
        """opponent (2026-11-27): a Hell network checkpoint -> NEURAL_PROTOCOL; None -> the frozen old Hell, PROTOCOL."""
        self.run=Path(run);self.threads=threads;self.concurrent=concurrent;self.fraction=memory_fraction
        self.opponent=str(Path(opponent).resolve()) if opponent else None
        self.opponent_sha256=hashlib.sha256(Path(opponent).read_bytes()).hexdigest() if opponent else None
        self.protocol=NEURAL_PROTOCOL if opponent else PROTOCOL
        self.process=None;self.folder=None;self.seen=set();self.label=None

    def submit(self,label,cases,metadata,resume_from=None):
        if self.process is not None:
            if read(self.folder/'state.json',{}).get('status')=='complete':
                self.process.wait(timeout=10);self.process=None
            else:raise RuntimeError('An evaluation is already active')
        if not re.fullmatch('[a-z0-9-]+',label):raise ValueError('Invalid evaluation label')
        self.label=label;self.seen=set()
        self.folder=self.run/'cpp_evaluations'/label/str(time.time_ns());self.folder.mkdir(parents=True)
        job=dict(protocol=self.protocol,cases=cases,metadata=metadata,threads=self.threads,concurrent=self.concurrent,
            gpu_memory_fraction=self.fraction,clock='wall' if self.opponent is None else 'none',budget=4. if self.opponent is None else 0.,
            device='cuda',verify_cpu=True,
            rules_dir=os.environ['XUANZHAN_RULES_DIR'],build=os.environ['XZ_ENGINE_BUILD'],
            stop_files=[str(self.run/name) for name in ('pause.request','stop.request')])
        if self.opponent is not None:job.update(opponent=self.opponent,opponent_sha256=self.opponent_sha256,opponent_hp=10)
        job['checkpoint_sha256']=hashlib.sha256(Path(cases[0]['checkpoint']).read_bytes()).hexdigest()
        if resume_from:
            job['carried_results']=restore_results(resume_from,self.folder,job)
            job['resume_from']=str(resume_from)
        write(self.folder/'job.json',job)
        env=dict(os.environ);env['__PYVENV_LAUNCHER__']=sys.executable
        executable=sys._base_executable if os.name=='nt' else sys.executable
        with (self.folder/'stdout.log').open('ab') as out,(self.folder/'stderr.log').open('ab') as err:
            self.process=subprocess.Popen([executable,'-X','utf8',str(Path(__file__).with_name('cpp_eval_worker.py')),
                '--job',str(self.folder/'job.json')],cwd=PROTO.parent,env=env,stdout=out,stderr=err,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        write(self.folder/'process.json',dict(pid=self.process.pid,started=time.time()))

    def poll(self):
        if self.process is None:return []
        job=read(self.folder/'job.json');done=[]
        for path in sorted(self.folder.glob('result-*.json')):
            index=int(path.stem.split('-')[1])
            if index in self.seen:continue
            record=read(path);expected=job['cases'][index]
            validate_result(record,expected,job.get('protocol'))
            self.seen.add(index);done.append((self.label,record))
        state=read(self.folder/'state.json',{})
        if len(self.seen)==len(job['cases']) and state.get('status')=='running':
            until=time.monotonic()+2
            while state.get('status')=='running' and time.monotonic()<until:
                time.sleep(.01);state=read(self.folder/'state.json',{})
            if state.get('status')=='running':raise RuntimeError('Worker did not commit final evaluation state')
        if state.get('status')=='error':raise RuntimeError('C++/GPU evaluation failed: '+str(state.get('error'))+'; '+str(self.folder))
        stopped=any(Path(p).exists() for p in job['stop_files'])
        code=self.process.poll()
        if state.get('status')=='cancelled' and not stopped:raise RuntimeError('Evaluation cancelled unexpectedly: '+str(self.folder))
        if code is not None and not stopped:
            if code!=0 or state.get('status')!='complete' or len(self.seen)!=len(job['cases']):
                raise RuntimeError('Evaluation worker exited incompletely: '+str(self.folder))
        if code is not None and state.get('status')=='complete':self.process=None
        return done

    def close(self):
        if self.process is None:return
        write(self.folder/'stop.json',dict(reason='Trainer shutdown',at=time.time()))
        try:self.process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.process.terminate();self.process.wait(timeout=10)
        self.process=None
