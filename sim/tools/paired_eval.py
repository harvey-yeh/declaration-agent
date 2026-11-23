"""Paired evaluation against the C++ old Hell (2026-11-07).

Every model plays the same games: --seeds seeds x both seats, 10 v 10 HP by default, argmax moves, the old Hell
on the virtual clock (bit-identical to the frozen Hell, same strength as the real 0.5 s Hell; sim/hell/PORT.md).
The Hell and the moves are deterministic, so two models differ only in games where their play differs: a paired
comparison (exact McNemar test on the discordant games) separates models with far fewer games than independent
96-game evaluations. This is a diagnostic, not a formal validation (those stay on the Python Hell at 4 s).
The process runs below normal priority: training keeps its CPU and the virtual clock keeps the results unchanged.

python -X utf8 tools/paired_eval.py --out runs/ygo03/diagnostics/paired.json A.pt B.pt ...
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SIM))
import ygo_trainer as yt  # puts rl_duel and the C++ build on sys.path
import numpy as np
import torch
from rl_duel.checkpoint import load
import xz_engine

SEED_START=4_000_000_001  # apart from training (6e9+), validation (5e9+) and ruler (3e9+) seeds


def lower_priority():
    if os.name!='nt':return
    import ctypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_uint32];kernel.SetPriorityClass.restype=ctypes.c_int
    kernel.SetPriorityClass(kernel.GetCurrentProcess(),0x4000)  # BELOW_NORMAL_PRIORITY_CLASS


def wilson(wins,n,z=1.96):
    if not n:return [0.,1.]
    p=wins/n;d=1+z*z/n;c=p+z*z/(2*n);r=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))
    return [(c-r)/d,(c+r)/d]


def mcnemar(only_a,only_b):
    """Two-sided exact binomial p-value of the discordant games."""
    n=only_a+only_b
    if not n:return 1.
    k=min(only_a,only_b);tail=sum(math.comb(n,i) for i in range(k+1))/2**n
    return min(1.,2*tail)


def play(net,games,threads,knowledge,budget,step,hp,concurrent):
    """{(seed, seat): learner won} for every game, the learner moving by argmax."""
    runner=xz_engine.Runner(threads);runner.set_hell(knowledge,budget,step)
    queue=list(games);results={};errors=0;bank=yt.MemoryBank([net,net],record=False)  # a memory network's memories per game (2026-11-13)
    def launch(count):
        nonlocal queue
        part,queue=queue[:count],queue[count:]
        if part:runner.start([s for s,_ in part],[hp]*len(part),[seat for _,seat in part],[False]*len(part),0.,4000,[True]*len(part))
    def harvest():
        nonlocal errors
        done=bank.finish(runner.collect())
        for game in done:
            r=game['result']
            if game['failure'] or r.get('error'):errors+=1
            results[(int(r['seed']),int(r['learner_seat']))]=bool(r['learner_win'])
        return len(done)
    launch(concurrent)
    while True:
        finished=harvest()
        if finished:launch(finished)
        if not runner.active():
            if not queue:break
            launch(concurrent);continue
        batch=runner.batch()
        if bank.active:
            memory=bank.fetch(0,batch['seeds'],batch['actors'],next(net.parameters()).device)
            choices,logps,values,new_memory=yt.infer(net,batch['states'],batch['actions'],batch['counts'],deterministic=True,memory=memory)
            for k,(seed,actor) in enumerate(zip(batch['seeds'],batch['actors'])):bank.state[(0,int(seed),int(actor))]=(new_memory[0][k],new_memory[1][k])
        else:choices,logps,values=yt.infer(net,batch['states'],batch['actions'],batch['counts'],deterministic=True)
        runner.act(choices.tolist(),logps.tolist(),values.tolist())
    return results,errors


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkpoints',nargs='+');parser.add_argument('--out',required=True)
    parser.add_argument('--seeds',type=int,default=192);parser.add_argument('--seed-start',type=int,default=SEED_START)
    parser.add_argument('--hp',type=int,default=10);parser.add_argument('--threads',type=int,default=4)
    parser.add_argument('--concurrent',type=int,default=384);parser.add_argument('--budget',type=float,default=.5)
    parser.add_argument('--step',type=float,default=.00089);parser.add_argument('--normal-priority',action='store_true')
    a=parser.parse_args()
    if not a.normal_priority:lower_priority()
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    knowledge=json.loads((yt.PROTO/'baselines'/'hell_v1_9_1'/'knowledge.json').read_text(encoding='utf-8'))
    games=[(a.seed_start+2*n,seat) for n in range(a.seeds) for seat in (0,1)]
    out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True)
    report=dict(seeds=a.seeds,seed_start=a.seed_start,hp=a.hp,budget=a.budget,step=a.step,games_per_model=len(games),models={},pairs=[])
    if out.exists():report=json.loads(out.read_text(encoding='utf-8'))  # resume: models already played are kept
    outcomes={name:{tuple(map(int,k.split(':'))):v for k,v in m['outcomes'].items()} for name,m in report['models'].items()}
    for path in a.checkpoints:
        name=Path(path).stem
        if name in report['models']:continue
        started=time.time()
        net,_=load(path,strict_engine=False);net.to(device).eval()
        results,errors=play(net,games,a.threads,knowledge,a.budget,a.step,a.hp,a.concurrent)
        wins=sum(results.values());n=len(results)
        outcomes[name]=results
        report['models'][name]=dict(path=str(Path(path).resolve()),wins=wins,games=n,win_rate=wins/n,wilson95=wilson(wins,n),errors=errors,
                                    minutes=round((time.time()-started)/60,1),
                                    outcomes={f'{s}:{seat}':v for (s,seat),v in sorted(results.items())})  # 'seed:seat' -> learner won
        print(f'{name}: {wins}/{n} ({wins/n:.1%}) errors {errors}, {report["models"][name]["minutes"]} min',flush=True)
        del net
        if device.type=='cuda':torch.cuda.empty_cache()
        out.write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
    names=list(report['models']);report['pairs']=[]
    for i,x in enumerate(names):
        for y in names[i+1:]:
            common=outcomes[x].keys()&outcomes[y].keys()
            only_x=sum(outcomes[x][k] and not outcomes[y][k] for k in common);only_y=sum(outcomes[y][k] and not outcomes[x][k] for k in common)
            report['pairs'].append(dict(a=x,b=y,games=len(common),a_only=only_x,b_only=only_y,difference=(only_x-only_y)/len(common) if common else 0.,
                                        p_value=round(mcnemar(only_x,only_y),4)))
    out.write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
    for pair in report['pairs']:
        print(f'{pair["a"]} vs {pair["b"]}: {pair["a_only"]} vs {pair["b_only"]} discordant of {pair["games"]}, '
              f'difference {pair["difference"]:+.1%}, p={pair["p_value"]}')


if __name__=='__main__':
    main()
