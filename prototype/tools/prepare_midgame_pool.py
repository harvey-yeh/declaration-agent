"""Prepare a new, immutable midgame pool excluding all known human concept-exam sources."""
import argparse
from collections import Counter,defaultdict
import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from replay_journal import replay_frames,engine_state,rule_hashes
from rl_duel.features import PublicMemory
from rl_duel.concepts import memory_dump,HUMAN_CASES
from rl_duel.midgame import PROTOCOL


def source_roles(eligible,plan=None,previous=None):
    if plan is None:return {s:('validation' if n%4==0 else 'train') for n,s in enumerate(sorted(eligible))}
    roles=plan['roles']
    if any(roles.get(s) not in ('train','validation','concept') for s in eligible):raise ValueError('Every source needs an explicit role')
    if previous:
        for old in previous['sources']:
            if roles.get(old['source'])!=old['split']:raise ValueError('Previous source split changed')
    return {s:roles[s] for s in eligible}


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--audit',type=Path,default=ROOT/'ai_lab/human-strategy-review/20261109/audit.json')
    p.add_argument('--directory',type=Path,default=ROOT.parent/'牌譜');p.add_argument('--source-plan',type=Path);a=p.parse_args()
    if a.output.exists():raise ValueError('Choose a new immutable pool directory')
    audit=json.loads(a.audit.read_text(encoding='utf-8'));positions=[];sources=[]
    eligible=sorted(e['source'] for e in audit['games'] if e['passed'] and e['journal']=='matching' and
                    e['mode']=='solo' and e['difficulty']=='hell' and e['winner']==0 and e['source'] not in HUMAN_CASES)
    plan=json.loads(a.source_plan.read_text(encoding='utf-8')) if a.source_plan else None
    previous=None
    if plan:
        raw=(Path(plan['previous_pool'])/'manifest.json').read_bytes()
        if hashlib.sha256(raw).hexdigest()!=plan['previous_pool_sha256']:raise ValueError('Previous immutable pool changed')
        previous=json.loads(raw)
    roles=source_roles(eligible,plan,previous)
    excluded=set(HUMAN_CASES)|{s for s,r in roles.items() if r=='concept'}
    for entry in audit['games']:
        source=entry['source']
        if not(entry['passed'] and entry['journal']=='matching' and entry['mode']=='solo' and entry['difficulty']=='hell' and entry['winner']==0):continue
        if source in excluded:continue
        raw=(a.directory/entry['filename']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=entry['source_sha256']:raise ValueError('Source changed')
        record=json.loads(gzip.decompress(raw));journal=json.loads(gzip.decompress((a.directory/'訓練重播'/(record['id']+'.training.json.gz')).read_bytes()))
        meaningful=[i for i,f in enumerate(record['frames']) if f.get('actor')==0 and (f.get('action') or {}).get('type') in ('play','attack','summon')]
        memories=[PublicMemory(),PublicMemory()];candidates=defaultdict(list)
        split=roles[source]
        for ev in replay_frames(record,journal):
            with patch('engine.time.time',return_value=record['frames'][ev['index']]['at']):
                if ev['before'] is not None and ev['action'] and ev['actor'] in (0,1):memories[ev['actor']].own_action(ev['before'].snapshot(ev['actor']),ev['action'])
                g=ev['game']
                for i in (0,1):memories[i].update(g.snapshot(i))
                if g.winner is None and g.turn==0 and not(g.stack or g.prompt or g.operation):
                    remaining=sum(i>ev['index'] for i in meaningful)
                    if remaining<=0:continue
                    stage=0 if remaining<=5 else 1 if remaining<=15 else 2
                    candidates[stage].append(dict(id=f'{source}:{ev["index"]}',actor=0,source_group=source,frame=ev['index'],stage=stage,
                        split=split,remaining_recorded_actions=remaining,world=engine_state(g),memories=[memory_dump(m) for m in memories]))
        selected=[]
        for stage,pool in candidates.items():
            # At most three well-separated positions per source/stage; sample sources uniformly later.
            indices=sorted({0,len(pool)//2,len(pool)-1})
            selected.extend(pool[i] for i in indices)
        positions.extend(selected);sources.append(dict(source=source,sha256=entry['source_sha256'],split=split,positions=len(selected)))
        print(json.dumps(sources[-1]),flush=True)
    if not any(p['split']=='train' for p in positions) or not any(p['split']=='validation' for p in positions):raise ValueError('Need source-disjoint training and validation games')
    a.output.mkdir(parents=True);blob=gzip.compress(json.dumps(positions,ensure_ascii=False).encode())
    (a.output/'positions.private.json.gz').write_bytes(blob)
    manifest=dict(schema=1,rules=rule_hashes(),sampling_protocol=PROTOCOL,excluded_concept_sources=sorted(excluded),
                  sources=sources,positions=len(positions),counts=dict(Counter(p['split'] for p in positions)),
                  positions_sha256=hashlib.sha256(blob).hexdigest(),training_enabled=False,default_share=0,
                  suggested_pilot_share=.1,source_game_split=True,no_imitation=True,no_forced_actions=True)
    if plan:manifest.update(source_plan_sha256=hashlib.sha256(a.source_plan.read_bytes()).hexdigest(),previous_pool=plan['previous_pool'],previous_pool_sha256=plan['previous_pool_sha256'])
    (a.output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ('rules','sources')},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
