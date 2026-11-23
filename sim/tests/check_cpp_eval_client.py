"""Actual CUDA subprocess startup and cancellation; never touches main training."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
SIM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SIM))
from cpp_eval_client import CppEvaluationClient


def main():
    root=SIM.parent/'prototype/artifacts/cpp-gpu-evaluation'
    job=json.loads((root/'wall-smoke/job.json').read_text(encoding='utf-8'))
    os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];os.environ['XZ_ENGINE_BUILD']=job['build']
    run=root/'client-cancel';run.mkdir(exist_ok=True)
    checkpoint=Path(job['cases'][0]['checkpoint']);before=hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    client=CppEvaluationClient(run,threads=3,concurrent=2)
    client.submit('cancel-test',job['cases'],dict(kind='validation'))
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        path=client.folder/'state.json'
        state=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        if state.get('status')=='error':raise RuntimeError(state)
        if state.get('status')=='running':break
        time.sleep(.1)
    else:raise RuntimeError('GPU subprocess did not start')
    started=time.monotonic();process=client.process;client.close();seconds=time.monotonic()-started
    state=json.loads((client.folder/'state.json').read_text(encoding='utf-8'))
    assert process.poll() is not None and state['status']=='cancelled' and seconds<15
    assert before==hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    proof=dict(passed=True,worker_directory=str(client.folder),shutdown_seconds=seconds,
        gpu_worker_exited=True,checkpoint_unchanged=True,state=state)
    (root/'client-cancellation.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(proof,ensure_ascii=False))


if __name__=='__main__':main()
