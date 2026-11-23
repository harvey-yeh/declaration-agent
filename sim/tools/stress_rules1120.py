"""Diagnostic actual-policy games. Private failures retain their full state."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(PROTO),str(SIM),os.environ.get('XZ_ENGINE_BUILD',str(SIM/'build_rules1120_r2'))]
import torch
import xz_engine
from ygo_trainer import infer_batch
from rl_duel.checkpoint import load,write_json
from runtime_paths import APP_VERSION


def main():
    p=argparse.ArgumentParser();p.add_argument('--games',type=int,default=128);p.add_argument('--seed',type=int,default=8220000001)
    p.add_argument('--checkpoint',type=Path,default=SIM/'runs/ygo03/latest.pt');p.add_argument('--out',default='stress-before');a=p.parse_args()
    out=PROTO/'artifacts'/APP_VERSION/a.out;out.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(2);torch.cuda.set_per_process_memory_fraction(.3);torch.manual_seed(1120)
    net,_=load(a.checkpoint,strict_engine=False);net.to('cuda').eval()
    runner=xz_engine.Runner(8);runner.set_hell(json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8')))
    runner.opponent_states=True;runner.advice=True
    n=a.games;runner.start([a.seed+2*k for k in range(n)],[8]*n,[k%2 for k in range(n)],[False]*n,.05,4000,[True]*n,
        [11+k%4 if k%10<3 else 10 for k in range(n)])
    results=[];started=time.time()
    while True:
        for game in runner.collect():
            result=game['result'];results.append(dict(result,failure=game['failure']))
            if game['failure'] or result.get('error'):
                evidence={k:game.get(k) for k in ('result','failure','trace','final_state','failure_observation','hell','hell_rejected')}
                write_json(out/f'{result["seed"]}.json',evidence)
                print('FAILED',result['seed'],game['failure'],result.get('error'),flush=True)
        if not runner.active():break
        with torch.inference_mode():runner.act(*infer_batch(runner.batch(),[net,net]))
    errors=[r for r in results if r.get('failure') or r.get('error')]
    proof=dict(games=len(results),errors=errors,unfinished=sum(bool(r.get('unfinished')) for r in results),
        seconds=time.time()-started,diagnostic=True,formal=False,opponent_states=True,advice=True,mixed_enemy_hp=True,results=results)
    write_json(out/'results.json',proof);print(json.dumps({k:proof[k] for k in ('games','errors','unfinished','seconds')},ensure_ascii=False),flush=True)
    raise SystemExit(1 if errors else 0)


if __name__=='__main__':main()
