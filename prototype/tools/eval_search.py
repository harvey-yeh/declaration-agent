"""Paired check of decision-time lookahead: the same checkpoint plays the fixed-ruler seeds
against the frozen 4-second Hell, once as the bare network and once with search.
Run with .rl-cuda-venv. Diagnostic only: never advances HP or touches a training run."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import json
import math
import multiprocessing
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def play(case):
    import rl_duel.rollout as rollout
    from rl_duel.search import Searcher
    observation=rollout.DuelEnv.observation
    def attach(self):
        obs=observation(self)
        if obs is not None:obs.env=self  # the searcher needs the live environment to clone worlds
        return obs
    rollout.DuelEnv.observation=attach
    searcher=None
    if case.get('search'):
        load=rollout.load
        def searching_load(path,*args,**kwargs):
            nonlocal searcher
            model,payload=load(path,*args,**kwargs)
            plain=model.act;searcher=Searcher(model,seconds=case['search'],seed=case['seed']*2+case['seat'],act=plain)
            model.act=lambda obs,deterministic=False:(searcher.choose(obs.env,obs),0.,0.)
            return model,payload
        rollout.load=searching_load
    result=rollout.episode(case)['result'];result['search_stats']=searcher.stats if searcher else None
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--checkpoint',type=Path,required=True);parser.add_argument('--rules',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--seeds',type=int,default=48);parser.add_argument('--seed-start',type=int,default=3000000001)
    parser.add_argument('--search',type=float,default=3.);parser.add_argument('--workers',type=int,default=8);parser.add_argument('--budget',type=float,default=4.)
    parser.add_argument('--hp',type=int,default=10)
    args=parser.parse_args();os.environ['XUANZHAN_RULES_DIR']=str(args.rules)  # spawned workers use the run's frozen rules copy
    args.out.mkdir(parents=True,exist_ok=True)
    cases=[dict(seed=args.seed_start+2*n,seat=seat,hp=args.hp,mode='baseline',checkpoint=str(args.checkpoint),baseline_budget=args.budget,
                evaluation=True,deterministic=True,shaping=0,search=search,trace_path=str(args.out/f'{"search" if search else "plain"}-s{args.seed_start+2*n}-{seat}.json.gz'))
           for n in range(args.seeds) for seat in (0,1) for search in (0.,args.search)]
    results={};started=time.time()
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        futures={pool.submit(play,case):case for case in cases}
        for future in as_completed(futures):
            case=futures[future];results[(case['seed'],case['seat'],bool(case['search']))]=future.result()
            (args.out/'progress.json').write_text(json.dumps(dict(done=len(results),total=len(cases),minutes=round((time.time()-started)/60,1))),encoding='utf-8')
    keys=sorted({(s,t) for s,t,_ in results})
    win=lambda key,search:bool(results[(*key,search)]['learner_win'])
    better=sum(win(k,True) and not win(k,False) for k in keys);worse=sum(win(k,False) and not win(k,True) for k in keys)
    stats=[results[(*k,True)]['search_stats'] for k in keys]
    report=dict(checkpoint=str(args.checkpoint),seeds=args.seeds,search_seconds=args.search,budget=args.budget,hp=args.hp,games=len(keys),
                plain_wins=sum(win(k,False) for k in keys),search_wins=sum(win(k,True) for k in keys),better=better,worse=worse,
                z=(better-worse)/math.sqrt(better+worse) if better+worse else 0.,errors=sum(bool(r.get('error')) for r in results.values()),
                searched_decisions=sum(s['searched'] for s in stats if s),changed_decisions=sum(s['changed'] for s in stats if s),
                minutes=round((time.time()-started)/60,1))
    (args.out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
