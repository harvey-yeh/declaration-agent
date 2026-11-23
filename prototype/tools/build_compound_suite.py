"""Build a new immutable suite from current rules and explicitly reserved games.

--rules <dir> (2026-11-13): build with a training run's frozen rules copy instead of the live game files (the live
engine may have moved on while the run keeps its snapshot); the exam then checks the suite against the same copy.
--human-cases <json>: extra human lethal cases, a list of {"source","name","title","frame"} (frame = the human's first
action of the turn) or {"source","name","title","start_frame"} (the turn-start frame from turn_plan_eval; the first
human action after it is used).
2026-11-14: a human case may also name seat (examinee = seat 1 of the replay), goal keep_card / board_target with
board + stop, until_frame, an explicit reference_steps witness and opponent (see human_spec); a case may start in a
response window of the opponent's turn; several cases may share one source; --cases a,b builds a subset of
--human-cases."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
RULES=None
if '--rules' in sys.argv:
    RULES=Path(sys.argv[sys.argv.index('--rules')+1]).resolve()
    if not (RULES/'engine.py').exists():raise SystemExit(f'No engine.py in {RULES}')
    os.environ['XUANZHAN_RULES_DIR']=str(RULES);sys.path.insert(0,str(RULES))
    import engine  # noqa: F401
    if Path(engine.__file__).resolve().parent!=RULES:raise SystemExit('The live engine shadowed the rules copy')
import rules_identity
from replay_journal import replay_frames
from rl_duel.concepts import PROTOCOL,synthetic_cases,position,memory_dump,BOARD_GOALS,BOARD_STOPS
from rl_duel.features import PublicMemory
from rl_duel.compound_cases import compound_cases,verify_reference


def rule_hashes():
    return rules_identity.rule_hashes(RULES or ROOT)


if RULES:
    import replay_journal
    replay_journal.rule_hashes=rule_hashes  # replay_frames verifies the journal against the rules copy, not the live files


HUMAN={
    'ba745297991b':(235,'human_recover_counter_borrow','黑二取回神宣、解除禁攻再洗腦斬殺'),
    '109c86260d6c':(232,'human_negate_sacrifice_resummon','解除禁攻、獻祭騰格與重新召喚收尾'),
}


def semantic_action(game,action):
    step={k:v for k,v in action.items() if k in ('type','mode','result','name','payment','category','suit','heal')}
    if action.get('card'):step['base']=game.base(action['card'])
    if action.get('target'):step['target_base']=game.base(action['target'])
    if action.get('frame'):step['frame_base']=next(f['base'] for f in game.stack if f['id']==action['frame'])
    if action.get('materials'):step['material_codes']=[game.base(u) for u in action['materials']]
    if action.get('cost'):step['cost_codes']=[game.base(u) for u in action['cost']]
    for key in ('sacrifice','new_monster'):
        if action.get(key):step[key+'_base']=game.base(action[key])
    return step


def human_spec(item):
    """One human case. Old form: {source,name,title,frame|start_frame} = a lethal exam of seat 0's own turn whose witness
    is the recorded line to the end of the game. Added 2026-11-14 (all optional):
    seat            the examinee's seat in the source replay (default 0);
    goal            lethal (default) | keep_card | board_target, the last two with board={...} and
                    stop=stack_settled|enemy_turn_ended|own_turn_ended (rl_duel.concepts.board_passed / board_stop);
    until_frame     last recorded frame of the witness line (needed when the game goes on after the exam);
    reference_steps an explicit witness (semantic steps) instead of the recorded line, e.g. for a better answer than
                    the one the human played; frame is then the start state (any event of the examinee with a state
                    before it, e.g. the response window in the opponent's turn);
    opponent        decline (default) | attack_only | reflect_first_attack."""
    spec=dict(seat=0,goal='lethal',frame=None,start_frame=None,until_frame=None,reference_steps=None,opponent='decline')
    unknown=set(item)-set(spec)-{'source','name','title','board','stop','replay','evidence','note','vetting'}  # vetting: measured admission record
    if unknown:raise ValueError(f'Unknown human case fields: {sorted(unknown)}')
    spec.update(item)
    if spec['frame'] is None and spec['start_frame'] is None:raise ValueError('Human case needs frame or start_frame')
    if spec['seat'] not in (0,1):raise ValueError('Human case seat must be 0 or 1')
    if spec['goal'] in BOARD_GOALS:
        if spec.get('stop') not in BOARD_STOPS or not isinstance(spec.get('board'),dict) or not spec['board']:
            raise ValueError(f'{spec["name"]}: board goals need board={{...}} and stop in {BOARD_STOPS}')
        if spec['goal']=='keep_card' and not spec['board'].get('own_front'):raise ValueError('keep_card needs board.own_front')
    elif spec['goal']!='lethal':raise ValueError(f'Unsupported human case goal: {spec["goal"]}')
    return spec


def build(audit,directory,plan,human=None):
    """human: a list of case dicts (see human_spec), or the old {source: (frame or None, name, title, start_frame or
    None)}; defaults to HUMAN. A case whose frame is None starts at the examinee's first action after start_frame.
    Several cases may share one source game."""
    if human is None:human={s:(f,n,t,None) for s,(f,n,t) in HUMAN.items()}
    if isinstance(human,dict):human=[dict(source=s,frame=f,name=n,title=t,start_frame=st) for s,(f,n,t,st) in human.items()]
    specs=[human_spec(item) for item in human]
    if len({s['name'] for s in specs})!=len(specs):raise ValueError('Duplicate human case names')
    cases=synthetic_cases()+compound_cases();sources={};wanted={s['source'] for s in specs}
    for case in cases:
        case.setdefault('group','basic')
    for entry in audit['games']:
        source=entry['source']
        if source not in wanted:continue
        if plan['roles'].get(source)!='concept':raise ValueError('Human exam source was not reserved')
        if not entry['passed'] or entry['journal']!='matching':raise ValueError('Unverified human exam source')
        raw=(directory/entry['filename']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=entry['source_sha256']:raise ValueError('Source changed')
        record=json.loads(gzip.decompress(raw));journal=json.loads(gzip.decompress((directory/'訓練重播'/(record['id']+'.training.json.gz')).read_bytes()))
        mine=[dict(s,case=None) for s in specs if s['source']==source];memories=[PublicMemory(),PublicMemory()]
        for ev in replay_frames(record,journal):
            with patch('engine.time.time',return_value=record['frames'][ev['index']]['at']):
                for s in mine:
                    seat=s['seat']
                    if s['frame'] is None and ev['index']>s['start_frame'] and ev['actor']==seat and ev['action']:s['frame']=ev['index']
                    if ev['index']==s['frame']:
                        if ev['actor']!=seat or ev['before'] is None:raise ValueError(f'{s["name"]}: unexpected human start')
                        if s['goal']=='lethal' and ev['before'].turn!=seat:raise ValueError(f'{s["name"]}: a lethal exam starts in the examinee\'s own turn')
                        case=position(ev['before'],seat,s['name'],s['goal'],source,opponent=s['opponent'],allows_own_turns=1,group='human',
                                      title=s['title'],frame=s['frame'],source_sha256=entry['source_sha256'],reference_steps=[])
                        if s['goal'] in BOARD_GOALS:case.update(board=s['board'],stop=s['stop'])
                        if s['reference_steps'] is not None:case.update(reference_steps=list(s['reference_steps']),reference_source='explicit')
                        case['memories']=[memory_dump(m) for m in memories];s['case']=case
                    case=s['case']
                    if case is not None and s['reference_steps'] is None and ev['actor']==seat and ev['action'] and (s['until_frame'] is None or ev['index']<=s['until_frame']):
                        if ev['action']['type']=='choose':
                            # A recorded prompt answer (e.g. the discards of 餽贈取捨) belongs to the step that raised it.
                            values=ev['action'].get('values',[])
                            if not case['reference_steps'] or not all(v in ev['before'].cards for v in values) or 'prompt_codes' in case['reference_steps'][-1]:
                                raise ValueError('Human witness needs an explicit prompt policy')
                            case['reference_steps'][-1]['prompt_codes']=[ev['before'].base(v) for v in values]
                        else:case['reference_steps'].append(semantic_action(ev['before'],ev['action']))
                if ev['before'] is not None and ev['action'] and ev['actor'] in (0,1):memories[ev['actor']].own_action(ev['before'].snapshot(ev['actor']),ev['action'])
                for actor in (0,1):memories[actor].update(ev['game'].snapshot(actor))
        for s in mine:
            if s['case'] is None:raise ValueError(f'{s["name"]}: missing reserved frame')
            cases.append(s['case'])
        sources[source]=entry['source_sha256']
    if set(sources)!=wanted:raise ValueError('Missing reserved human sources')
    evidence=[verify_reference(c) for c in cases if c.get('reference_steps')]
    return dict(protocol=PROTOCOL,rules=rule_hashes(),sources=sources,cases=cases,reference_verification=evidence,
                diagnostic_sources_not_holdout=True,allows_equivalent_solutions=True,changes_curriculum=False,
                source_roles=plan['roles'],opponent_limit='Controlled legal reflect response for one case; other responses declined. Not a worst-case proof.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--audit',type=Path,required=True);p.add_argument('--directory',type=Path,required=True)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--rules',type=Path,help='A training run\'s frozen rules copy (applied before the imports above)')
    p.add_argument('--human-cases',type=Path,help='JSON list of extra human lethal cases (see the module docstring)')
    p.add_argument('--without-default-human',action='store_true',help='Build only the human cases named in --human-cases')
    p.add_argument('--cases',help='Comma-separated names: keep only these cases of --human-cases (the default human cases stay)');a=p.parse_args()
    if a.output.exists():raise ValueError('Keep suites immutable')
    human=[] if a.without_default_human else [dict(source=s,frame=f,name=n,title=t) for s,(f,n,t) in HUMAN.items()]
    extra=json.loads(a.human_cases.read_text(encoding='utf-8')) if a.human_cases else []
    if a.cases:
        keep=[n for n in a.cases.split(',') if n];missing=set(keep)-{c['name'] for c in extra}
        if missing:raise ValueError(f'--cases names not in --human-cases: {sorted(missing)}')
        extra=[c for c in extra if c['name'] in keep]
    suite=build(json.loads(a.audit.read_text(encoding='utf-8')),a.directory,json.loads(a.plan.read_text(encoding='utf-8')),human+extra)
    suite['rules_directory']=str(RULES) if RULES else str(ROOT)
    blob=gzip.compress(json.dumps(suite,ensure_ascii=False).encode());a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_bytes(blob)
    public=dict(protocol=suite['protocol'],rules=suite['rules'],sha256=hashlib.sha256(blob).hexdigest(),sources=suite['sources'],
        cases=[dict({k:c.get(k) for k in ('id','title','group','source_group','frame','goal','opponent')},
                    **({k:c[k] for k in ('actor','stop','board')} if c['goal'] in BOARD_GOALS else {})) for c in suite['cases']],
        reference_passed=len(suite['reference_verification']),opponent_limit=suite['opponent_limit'])
    a.output.with_name(a.output.name.replace('.private.json.gz','.manifest.json')).write_text(json.dumps(public,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(cases=len(suite['cases']),reference_passed=len(suite['reference_verification']),sha256=public['sha256'])))


if __name__=='__main__':main()
