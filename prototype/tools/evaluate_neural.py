"""Read-only model evaluation against the frozen original Hell opponent."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import multiprocessing
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.checkpoint import load,write_json,weight_hash
from rl_duel.rollout import episode
from rl_duel.training import summarize


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--name',required=True)
    p.add_argument('--seeds',type=int,default=2);p.add_argument('--seed-start',type=int,default=960000)
    p.add_argument('--workers',type=int,default=2);p.add_argument('--baseline-budget',type=float,default=4)
    p.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args=p.parse_args();run=args.run.resolve();model,payload=load(run/'latest.pt');hp=payload['progress']['current_hp']
    if Path(args.name).name!=args.name:p.error('Use a folder name for --name')
    out=run/'evaluations'/args.name;out.mkdir(parents=True,exist_ok=False)
    cases=[dict(seed=seed,seat=seat,hp=hp,mode='baseline',checkpoint=str(run/'latest.pt'),
                baseline_budget=args.baseline_budget,evaluation=True,deterministic=True,shaping=0,inference_device=args.device,
                trace_path=str(out/f's{seed}-seat{seat}.json.gz'))
           for seed in range(args.seed_start,args.seed_start+args.seeds) for seat in (0,1)]
    # Snapshot the evaluated weights so a concurrently running trainer cannot
    # change the model halfway through this independent comparison.
    from rl_duel.checkpoint import save
    snapshot=out/'evaluated-policy.pt';save(snapshot,model,progress=payload['progress'])
    for case in cases:case['checkpoint']=str(snapshot)
    results=[]
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        for future in as_completed([pool.submit(episode,case) for case in cases]):
            results.append(future.result()['result'])
            report=dict(hp=hp,old_hp=10,weight_hash=weight_hash(model),baseline_budget=args.baseline_budget,
                        formal_budget=args.baseline_budget==4,summary=summarize(results),games=results,
                        changes_curriculum=False)
            write_json(out/'results.json',report)
    print(report['summary'])


if __name__=='__main__':main()
