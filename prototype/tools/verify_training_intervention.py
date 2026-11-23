"""Verify the preserved failing board, then complete full-budget baseline games."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import copy
import json
import multiprocessing
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai_lab import LabStore,load_policy,verify_policy
from engine import RuleError
from tools.reproduce_training_failure import restore
from rl_duel.checkpoint import ROOT,write_json
from rl_duel.rollout import legacy_legal_choice,episode


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();run=args.run.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    trace=run/'evaluations/validation-0013/s2000026023-seat0.json.gz';game,record=restore(trace)
    baseline=ROOT/'baselines/hell_v1_9_1';manifest=verify_policy(baseline)
    knowledge=json.loads((baseline/'knowledge.json').read_text(encoding='utf-8'))
    bot=load_policy(baseline)('hell',LabStore(knowledge),'repair-reproduction',player=1,seed=4000052047)
    view=game.snapshot(1);bot.observe(view)
    originals=[a for a in bot.candidates(view,limit=100) if a.get('result')=='C10']
    if not originals:raise AssertionError('Expected frozen original DQ C10 proposal')
    rejected=originals[0];reason=None
    try:copy.deepcopy(game).transact(1,rejected)
    except RuleError as exc:reason=str(exc)
    if reason!='典籍無指定九十':raise AssertionError('Original failure was not reproduced')
    repaired=legacy_legal_choice(type('Env',(),dict(game=game))(),bot,view,rejected)
    if repaired.get('result') not in ('C9','D9'):raise AssertionError('Must retain an original legal DQ response')
    trial=copy.deepcopy(game);trial.transact(1,repaired)
    report=dict(reproduction=dict(passed=True,error=reason,rejected=rejected,repaired=repaired,original_trace=str(trace)),
                frozen_manifest_unchanged=verify_policy(baseline)==manifest,games=[])
    checkpoint=run/'checkpoints/policy-000130.pt'
    cases=[dict(seed=seed,seat=seat,hp=10,mode='baseline',checkpoint=str(checkpoint),baseline_budget=4,evaluation=True,
                deterministic=True,shaping=0,max_seconds=240,trace_path=str(out/f's{seed}-seat{seat}.json.gz'))
           for seed in (2000026023,4050000001) for seat in (0,1)]
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn')) as pool:
        for future in [pool.submit(episode,case) for case in cases]:
            report['games'].append(future.result()['result']);write_json(out/'verification.json',report)
    report['passed']=report['frozen_manifest_unchanged'] and all(not r['error'] and not r['unfinished'] for r in report['games'])
    write_json(out/'verification.json',report);print(json.dumps(report,ensure_ascii=False),flush=True)
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':main()
