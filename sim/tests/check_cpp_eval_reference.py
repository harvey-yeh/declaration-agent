"""Independent Python/CPU vs C++/GPU replay under the SAME virtual clock.
Diagnostic only: production uses the real 4-second clock.
"""
import argparse
import gzip
import json
import os
from pathlib import Path
import sys
import time
import types
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job',type=Path,required=True);a=parser.parse_args()
    job=json.loads(a.job.read_text(encoding='utf-8'));folder=a.job.parent
    if not job.get('diagnostic') or job['clock']!='virtual':raise ValueError('This test requires a virtual diagnostic job')
    os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];sys.path[:0]=[job['rules_dir'],str(PROTO),str(SIM/'hell')]
    import torch
    import engine
    import reference
    from rl_duel.rollout import episode
    torch.set_num_threads(1);reference.install_ordered_observe();engine.time=types.SimpleNamespace(time=lambda:0)
    result=[];started=time.perf_counter()
    for index,case in enumerate(job['cases']):
        reference.install_clock(reference.VirtualClock(job.get('step',.00089)))
        path=folder/f'python-reference-{index}.json.gz';begin=time.perf_counter()
        py=episode(dict(case,baseline_budget=job['budget'],inference_device='cpu',max_seconds=10**9,trace_path=str(path)))['result']
        cpp=json.loads((folder/f'private-trace-{index:03d}.json').read_text(encoding='utf-8'))
        commands=json.loads(gzip.decompress(path.read_bytes()))['commands']
        mismatches=[]
        for key in ('seed','learner_seat','winner','learner_win','decisions','engine_actions','hp','error','unfinished'):
            if py[key]!=cpp['result'][key]:mismatches.append(key)
        if commands!=cpp['commands']:mismatches.append('commands')
        if py.get('error') or py.get('unfinished'):mismatches.append('incomplete')
        differences={k:(py['tips'].get(k,0),cpp['result']['tips'].get(k,0)) for k in set(py['tips'])|set(cpp['result']['tips']) if py['tips'].get(k,0)!=cpp['result']['tips'].get(k,0)}
        row=dict(seed=case['seed'],seat=case['seat'],passed=not mismatches,mismatches=mismatches,tip_differences=differences,
            python_cpu_seconds=time.perf_counter()-begin,decisions=py['decisions'])
        result.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
    cpp=json.loads((folder/'state.json').read_text(encoding='utf-8'))
    proof=dict(passed=all(r['passed'] for r in result),diagnostic=True,formal=False,cases=result,
        python_cpu_seconds=time.perf_counter()-started,cpp_gpu_seconds=cpp['seconds'],
        cpu_corrections=cpp['cpu_corrections'],decisions=sum(r['decisions'] for r in result))
    (folder/'reference-comparison.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
    raise SystemExit(0 if proof['passed'] else 1)


if __name__=='__main__':main()
