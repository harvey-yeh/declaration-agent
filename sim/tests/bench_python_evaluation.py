"""CPU-only parallel reference matching an evaluation job's cases and budget."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(PROTO),str(SIM/'hell')]


def play(task):
    job,case=task
    os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];sys.path.insert(0,job['rules_dir'])
    from rl_duel import cpu
    cpu.raise_priority()
    if job['clock']=='virtual':
        import types,engine,reference
        reference.install_ordered_observe();reference.install_clock(reference.VirtualClock(job.get('step',.00089)))
        engine.time=types.SimpleNamespace(time=lambda:0)
    from rl_duel.rollout import episode
    return episode(dict(case,baseline_budget=job['budget'],inference_device='cpu',max_seconds=10**9))['result']


def main():
    p=argparse.ArgumentParser();p.add_argument('--job',type=Path,required=True);a=p.parse_args()
    job=json.loads(a.job.read_text(encoding='utf-8'));started=time.perf_counter()
    with ProcessPoolExecutor(max_workers=min(job['threads'],len(job['cases']))) as pool:
        results=list(pool.map(play,[(job,c) for c in job['cases']]))
    cpp=json.loads((a.job.parent/'state.json').read_text(encoding='utf-8'))
    proof=dict(diagnostic=True,formal=False,clock=job['clock'],budget=job['budget'],games=len(results),
        python_cpu_parallel_seconds=time.perf_counter()-started,cpp_gpu_loop_seconds=cpp['seconds'],
        errors=sum(bool(r.get('error') or r.get('unfinished')) for r in results),results=results)
    (a.job.parent/'parallel-python-benchmark.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in proof.items() if k!='results'},ensure_ascii=False))
    raise SystemExit(1 if proof['errors'] else 0)


if __name__=='__main__':main()
