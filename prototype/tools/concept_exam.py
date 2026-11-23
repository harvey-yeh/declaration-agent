"""Build or run the read-only concept exam; scheduled execution is handled by concept_exam_watch.py."""
import argparse
from datetime import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
os.environ.setdefault('OMP_NUM_THREADS','1');os.environ.setdefault('MKL_NUM_THREADS','1')
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('build','evaluate'))
    p.add_argument('--suite',type=Path,required=True);p.add_argument('--checkpoint',type=Path);p.add_argument('--output',type=Path)
    p.add_argument('--trigger',choices=('manual','checkpoint','ruler'),default='manual')
    p.add_argument('--audit',type=Path,default=ROOT/'ai_lab/human-strategy-review/20261109/audit.json')
    p.add_argument('--directory',type=Path,default=ROOT.parent/'牌譜')
    p.add_argument('--synthetic-only',action='store_true',help='Build only the six engine-built cases (no human replays needed)')
    a=p.parse_args()
    if a.action=='evaluate' and a.checkpoint:
        # Exams play with the rules the checkpoint was trained on: the run's frozen copy (2026-11-13; the live game
        # files may have moved on). Must be set before rl_duel is imported.
        status=a.checkpoint.resolve().parent.parent/'status.json'
        if status.exists():
            directory=(json.loads(status.read_text(encoding='utf-8-sig')).get('rules') or {}).get('directory')
            if directory and Path(directory).exists():os.environ['XUANZHAN_RULES_DIR']=directory
    from rl_duel.concepts import build_suite,run_case,PROTOCOL
    if a.action=='build':
        if a.suite.exists():raise ValueError('Keep suites immutable; use a new suite path')
        suite=build_suite(a.audit,a.directory,synthetic_only=a.synthetic_only);a.suite.parent.mkdir(parents=True,exist_ok=True)
        a.suite.write_bytes(gzip.compress(json.dumps(suite,ensure_ascii=False).encode()))
        print(json.dumps(dict(cases=len(suite['cases']),sha256=hashlib.sha256(a.suite.read_bytes()).hexdigest())));return
    if not(a.checkpoint and a.output):p.error('evaluate requires --checkpoint and --output')
    import torch
    from rl_duel.checkpoint import load
    from rl_duel.ppo import candidate_probabilities
    from rl_duel.compound_cases import controlled_opponent
    from rl_duel.midgame_pool import active_rule_hashes
    torch.set_num_threads(1);suite=json.loads(gzip.decompress(a.suite.read_bytes()))
    if suite['protocol']!=PROTOCOL or suite['rules']!=active_rule_hashes():raise ValueError('Concept protocol/rules mismatch')
    model,payload=load(a.checkpoint);model.eval();results=[]
    def choose(obs):
        if getattr(model,'memory',0):  # memory network (2026-11-13): the case's memory starts empty and follows its decisions
            with torch.no_grad():distribution,_=model.distribution(obs.state,obs.actions,advance=True)
            return int(distribution.logits.argmax())
        probabilities=candidate_probabilities(model,[dict(state=obs.state,actions=obs.actions,choice=0)])
        return int(probabilities.argmax())
    for case in suite['cases']:
        if getattr(model,'memory',0):model.begin_session()
        result=run_case(case,choose,opponent=controlled_opponent(case))
        result.update(title=case.get('title'),group=case.get('group','basic'));results.append(result)
        print(json.dumps({k:v for k,v in result.items() if k!='actions'},ensure_ascii=False),flush=True)
    report=dict(protocol=PROTOCOL,rules=suite['rules'],time=datetime.now().isoformat(),update=payload['progress']['updates'],
                checkpoint=str(a.checkpoint.resolve()),weight_hash=payload['weight_hash'],suite_sha256=hashlib.sha256(a.suite.read_bytes()).hexdigest(),
                passed=sum(r['passed'] for r in results),total=len(results),errors=sum(bool(r['error']) for r in results),
                changes_curriculum=False,not_formal_win_rate=True,trigger=a.trigger,results=results)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    if a.output.exists():raise ValueError('Do not overwrite an exam result')
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='results'},ensure_ascii=False))


if __name__=='__main__':main()
