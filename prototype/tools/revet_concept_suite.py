"""Re-vet an existing immutable concept suite under a training run's frozen rules copy (2026-11-15).

Human replays are bound to the engine hashes they were recorded with (replay_journal refuses another ruleset), so after
a rules change a suite cannot be rebuilt from journals. Instead each case of the old suite is re-verified under the new
rules: engine-built cases (synthetic basics, compound witnesses) are regenerated from code; cases taken from human
games keep their stored world / memories / reference line, and that line is replayed with the new engine. A case whose
reference line no longer reaches its goal is dropped and listed. The output is a new immutable suite stamped with the
new rules; its exam scores are a new series and must not be compared with the old suite's numbers.

    .rl-venv\\Scripts\\python.exe -X utf8 tools\\revet_concept_suite.py --source <old suite> --rules <run>/rules/<hash> --output <new suite>
"""
import argparse
import copy
from datetime import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
RULES=None
if '--rules' in sys.argv:
    RULES=Path(sys.argv[sys.argv.index('--rules')+1]).resolve()
    if not (RULES/'engine.py').exists():raise SystemExit(f'No engine.py in {RULES}')
    os.environ['XUANZHAN_RULES_DIR']=str(RULES);sys.path.insert(0,str(RULES))
    import engine  # noqa: F401
    if Path(engine.__file__).resolve().parent!=RULES:raise SystemExit('The live engine shadowed the rules copy')
import rules_identity
from rl_duel.concepts import PROTOCOL,synthetic_cases,BOARD_GOALS
from rl_duel.compound_cases import compound_cases,verify_reference


def rule_hashes():
    return rules_identity.rule_hashes(RULES or ROOT)


def revet(source):
    if source.get('protocol')!=PROTOCOL:raise ValueError('Unknown suite protocol')
    regenerated={c['id']:c for c in synthetic_cases()+compound_cases()}
    cases=[];evidence=[];dropped=[];kept_sources={}
    for old in source['cases']:
        if old['id'] in regenerated:
            case=regenerated[old['id']]
            for key in ('title','group'):
                if key in old and key not in case:case[key]=old[key]
            origin='regenerated'
        else:
            case=copy.deepcopy(old);origin='stored_world'
        if case.get('reference_steps'):
            try:evidence.append(dict(verify_reference(case),origin=origin))
            except (ValueError,KeyError,TypeError,AttributeError) as exc:
                dropped.append(dict(id=old['id'],title=old.get('title'),group=old.get('group'),origin=origin,error=str(exc)[:600]));continue
        case['revet_origin']=origin;cases.append(case)
        if origin=='stored_world' and old.get('source_group') in (source.get('sources') or {}):kept_sources[old['source_group']]=source['sources'][old['source_group']]
    suite=dict(protocol=PROTOCOL,rules=rule_hashes(),sources=kept_sources,cases=cases,reference_verification=evidence,
               diagnostic_sources_not_holdout=True,allows_equivalent_solutions=True,changes_curriculum=False,
               source_roles=source.get('source_roles'),opponent_limit=source.get('opponent_limit'))
    return suite,dropped


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--rules',type=Path,help='A training run\'s frozen rules copy (applied before the imports above)');a=p.parse_args()
    if a.output.exists():raise ValueError('Keep suites immutable')
    raw=a.source.read_bytes();source=json.loads(gzip.decompress(raw))
    suite,dropped=revet(source)
    suite['rules_directory']=str(RULES) if RULES else str(ROOT)
    suite['derived_from']=dict(path=str(a.source.resolve()),sha256=hashlib.sha256(raw).hexdigest(),rules=source.get('rules'))
    suite['revet']=dict(time=datetime.now().isoformat(timespec='seconds'),kept=len(suite['cases']),dropped=dropped,
                        note='Re-verified under new rules; scores are a new series, not comparable with the source suite.')
    blob=gzip.compress(json.dumps(suite,ensure_ascii=False).encode());a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_bytes(blob)
    public=dict(protocol=suite['protocol'],rules=suite['rules'],sha256=hashlib.sha256(blob).hexdigest(),sources=suite['sources'],
        cases=[dict({k:c.get(k) for k in ('id','title','group','source_group','frame','goal','opponent','revet_origin')},
                    **({k:c[k] for k in ('actor','stop','board')} if c['goal'] in BOARD_GOALS else {})) for c in suite['cases']],
        reference_passed=len(suite['reference_verification']),opponent_limit=suite['opponent_limit'],derived_from=suite['derived_from'],revet=suite['revet'])
    a.output.with_name(a.output.name.replace('.private.json.gz','.manifest.json')).write_text(json.dumps(public,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(cases=len(suite['cases']),reference_passed=len(suite['reference_verification']),dropped=[d['id'] for d in dropped],sha256=public['sha256']),ensure_ascii=False))
    for d in dropped:print('DROPPED',d['id'],d['error'][:300])


if __name__=='__main__':main()
