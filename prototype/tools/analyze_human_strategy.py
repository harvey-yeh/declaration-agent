"""Read-only human replay audit and actor-view strategy evidence; no trainer changes."""
import argparse
from collections import Counter, defaultdict
import copy
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from combo_book import action_token
from replay_journal import replay_frames, rule_hashes, engine_state


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def role(record, actor):
    return 'human' if record['mode'] == 'multi' or actor == 0 else 'computer'


def compact(view):
    return [dict(hp=p['hp'], hand=p['hand_count'], deck=p['deck'],
                 front=[dict(base=c.get('base'), attack=c.get('attack'), used=c.get('used'),
                             passive=c.get('passive')) for c in p['front']],
                 back=[dict(base=c.get('base'), ready=c.get('ready'), active=c.get('active')) for c in p['back']])
            for p in view['players']]


def turn_rows(record, source, verified):
    """Describe complete observed turns, without assigning their outcome to every action."""
    frames = record['frames']; buckets = []
    start = 0
    for end in range(1, len(frames) + 1):
        if end < len(frames) and frames[end]['states'][0]['round'] == frames[start]['states'][0]['round']:
            continue
        # The first frame of the next round includes expiry and turn-end settlement.
        endpoint = min(end, len(frames)-1)
        before = frames[start]['states'][0]; after = frames[endpoint]['states'][0]
        actor = before['turn']; moves = []; reactions = []
        for index in range(max(1, start), end):
            f = frames[index]; a = f.get('action'); who = f.get('actor')
            if not a or who not in (0, 1):
                continue
            v = frames[index-1]['states'][who]
            tok = action_token(v, a)
            if tok.get('base') or a['type'] in ('attack', 'end'):
                own = v['players'][who]
                item = dict(frame=index, actor=who, role=role(record, who), token=tok,
                            cost=[c['base'] for c in own['hand'] if c['id'] in a.get('cost', [])],
                            own_hp=own['hp'], enemy_hp=v['players'][1-who]['hp'],
                            target_frame=next((dict(base=z.get('base'),kind=z['kind'],actor=z['actor'])
                                               for z in v['stack'] if z['id']==a.get('frame')),None))
                (moves if who == actor else reactions).append(item)
        p, q = before['players'][actor], before['players'][1-actor]
        p2, q2 = after['players'][actor], after['players'][1-actor]
        buckets.append(dict(source=source, verified=verified, version=record['game_version'], mode=record['mode'],
                            difficulty=record.get('difficulty'), round=before['round']+1, actor=actor,
                            role=role(record, actor), winner=record['winner'], won=record['winner']==actor,
                            start_frame=start, end_frame=endpoint,
                            enemy_hp_lost=q['hp']-q2['hp'], own_hp_lost_net=p['hp']-p2['hp'],
                            hand_delta=p2['hand_count']-p['hand_count'],
                            own_front_delta=len(p2['front'])-len(p['front']),
                            enemy_front_delta=len(q2['front'])-len(q['front']),
                            before=compact(before), after=compact(after), moves=moves, reactions=reactions,
                            paid_cards=sum(len(m['cost']) for m in moves)))
        start = end
    return buckets


def evidence_events(record, source, verified):
    """Actor-visible, immediate observations. Candidate labels are not causal verdicts."""
    out=[]; frames=record['frames']; seen=set()
    for n, frame in enumerate(frames[1:],1):
        action=frame.get('action'); actor=frame.get('actor')
        if not action or actor not in (0,1):continue
        view=frames[n-1]['states'][actor]; token=action_token(view,action)
        p,q=view['players'][actor],view['players'][1-actor]
        base=token.get('base'); item=dict(source=source,verified=verified,frame=n,round=view['round']+1,
                actor=actor,role=role(record,actor),won=record['winner']==actor,
                version=record['game_version'],mode=record['mode'],difficulty=record.get('difficulty'),
                token=token,own_hp=p['hp'],enemy_hp=q['hp'],own_hand=p['hand_count'],enemy_hand=q['hand_count'])
        if base in ('H2','HK','DK') and action['type']=='play':
            target=next((f for f in view['stack'] if f['id']==action.get('frame')),None)
            target_card=next((c for person in view['players'] for zone in ('hand','front','back','grave')
                              for c in person.get(zone) or [] if c.get('id')==action.get('target')),None)
            item.update(kind='counter_use',target_base=target.get('base') if target else (target_card or {}).get('base'),
                        target_kind=target.get('kind') if target else 'field',target_own=target.get('actor')==actor if target else token.get('target_own'))
            out.append(item)
        if action['type']=='play' and base in ('S2','C2'):
            costs={c['id']:c['base'] for c in p['hand']}
            out.append(dict(item,kind='recovery',discarded=[costs.get(u) for u in action.get('cost',[])],
                            target_base=token.get('target_base'),named=action.get('name')))
        if action['type']=='end' and view['turn']==actor and p['hand_count']>=2:
            out.append(dict(item,kind='held_resources',unused_attackers=sum(c.get('used',0)<c.get('attacks',1) and not c.get('passive') for c in p['front'])))
    # Resolution can occur on timer frames, which have no action/actor.
    for n, frame in enumerate(frames[1:],1):
        view=frames[n-1]['states'][0]
        before_effects={e.get('target') for e in view['effects'] if e['kind']=='borrow'}
        afterview=frame['states'][0]
        for effect in afterview['effects']:
            target=effect.get('target')
            if effect['kind']!='borrow' or target in before_effects or (target,n) in seen:continue
            seen.add((target,n))
            owner=next((i for i,p in enumerate(afterview['players']) if any(c['id']==target for c in p['front'])),None)
            if owner is None:continue
            startview=frame['states'][owner]; origin=next((c for c in startview['players'][owner]['front'] if c['id']==target),None)
            returned=None;used=[];last=n
            for k in range(n+1,len(frames)):
                fv=frames[k]['states'][owner];last=k
                a=frames[k].get('action') or {}
                if frames[k].get('actor')==owner and (a.get('card')==target or target in a.get('materials',[]) or a.get('sacrifice')==target):
                    used.append(dict(frame=k,token=action_token(frames[k-1]['states'][owner],a)))
                if any(c['id']==target for c in fv['players'][1-owner]['front']):returned=k;break
                if fv['winner'] is not None or not any(e['kind']=='borrow' and e.get('target')==target for e in fv['effects']):break
            endv=frames[last]['states'][owner]
            out.append(dict(source=source,verified=verified,round=afterview['round']+1,
                            version=record['game_version'],mode=record['mode'],difficulty=record.get('difficulty'),
                            actor=owner,role=role(record,owner),won=record['winner']==owner,
                            kind='steal_resolution',frame=n,base=(origin or {}).get('base'),
                            returned=returned is not None,return_frame=returned,followup=used,
                            enemy_hp_lost=startview['players'][1-owner]['hp']-endv['players'][1-owner]['hp'],
                            terminal_winner=endv['winner']))
    return out


def audit(record,journal):
    count=0; candidates=[]; last=None
    try:
        for event in replay_frames(record,journal):
            count+=1;last=event['game']
            before=event['before']; a=event['action']; actor=event['actor']
            if before is None or actor not in (0,1):continue
            # Store a small number of concrete reaction opportunities for follow-up diagnosis.
            if before.stack and not before.prompt and not before.operation and before.stack[-1]['kind']=='attack':
                attacker=before.stack[-1]['actor']; defender=1-attacker
                if defender==actor and a and a['type']=='play':continue
                if before.players[defender]['hp']<=3:
                    legal=[u for u in before.available(defender) if before.base(u) in ('C6','HJ')]
                    if legal and (not candidates or before.stack[-1]['id']!=candidates[-1]['attack_id']):
                        candidates.append(dict(frame=event['index'],actor=defender,attack_id=before.stack[-1]['id'],
                                               defense_codes=[before.base(u) for u in legal],world=engine_state(before)))
        if last is None or last.winner!=record['winner']:raise ValueError('Final winner mismatch')
        final=record['frames'][-1]['states'][0]
        if [p['hp'] for p in last.players]!=[p['hp'] for p in final['players']]:raise ValueError('Final HP mismatch')
        return dict(passed=True,verified_frames=count,error=None),candidates[-4:]
    except Exception as exc:
        return dict(passed=False,verified_frames=count,error=type(exc).__name__+': '+str(exc)),[]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--directory',type=Path,default=ROOT.parent/'牌譜')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--observations-only',action='store_true',help='Refresh derived observations using existing audit evidence')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=args.observations_only)
    rh=rule_hashes();audits=[];turns=[];events=[];positions=[];counts=Counter()
    prior={r['source']:r for r in json.loads((args.output/'audit.json').read_text(encoding='utf-8'))['games']} if args.observations_only else {}
    for f in sorted(args.directory.glob('*.xuanwar.json.gz')):
        raw=f.read_bytes();record=json.loads(gzip.decompress(raw));counts['archives']+=1
        if record['status']!='finished':counts['incomplete_excluded']+=1;continue
        source=hashlib.sha256(raw).hexdigest()[:12]
        jp=args.directory/'訓練重播'/(record['id']+'.training.json.gz')
        journal=json.loads(gzip.decompress(jp.read_bytes())) if jp.exists() else None
        journal_status='matching' if journal and journal.get('engine_hashes')==rh else 'different' if journal else 'missing'
        if args.observations_only:
            entry=prior[source]
            if entry['source_sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Source changed since audit')
            result={k:entry[k] for k in ('passed','verified_frames','error')};cases=[]
        elif journal_status=='different':
            result=dict(passed=False,verified_frames=0,error='Private journal rules differ; not replayed under another ruleset');cases=[]
        else:result,cases=audit(record,journal)
        entry=dict(source=source,filename=f.name,version=record['game_version'],mode=record['mode'],
                   difficulty=record.get('difficulty'),winner=record['winner'],partial=bool(record.get('partial')),
                   frames=len(record['frames']),journal=journal_status,source_sha256=hashlib.sha256(raw).hexdigest(),**result)
        # Finished archives are immutable inputs: verify analysis did not change them.
        if hashlib.sha256(f.read_bytes()).hexdigest()!=entry['source_sha256']:raise RuntimeError('Source archive changed during analysis')
        audits.append(entry);counts['verified' if result['passed'] else 'excluded_from_training']+=1
        turns.extend(turn_rows(record,source,result['passed']))
        events.extend(evidence_events(record,source,result['passed']))
        if result['passed']:
            for case in cases:positions.append(dict(source=source,mode=record['mode'],version=record['game_version'],winner=record['winner'],**case))
        print(json.dumps(dict(done=len(audits),source=source,version=record['game_version'],passed=result['passed'],error=result['error']),ensure_ascii=False),flush=True)
        dump(args.output/'audit.json',dict(created=datetime.now().isoformat(),rules=rh,counts=dict(counts),games=audits))
    dump(args.output/'turns.json',turns);dump(args.output/'events.json',events)
    if args.observations_only:
        positions=json.loads(gzip.decompress((args.output/'positions.private.json.gz').read_bytes()))
    else:
        (args.output/'positions.private.json.gz').write_bytes(gzip.compress(json.dumps(positions,ensure_ascii=False).encode()))
    summary=dict(counts=dict(counts),verified_by_group=dict(Counter(str((r['mode'],r['difficulty'],r['winner'],r['version'])) for r in audits if r['passed'])),
                 observed_turns=len(turns),verified_turns=sum(t['verified'] for t in turns),
                 events=dict(Counter(e['kind'] for e in events)),positions=len(positions),
                 caveats=['archive selection bias','observational labels are not causal proof','unverified games excluded from training'])
    dump(args.output/'summary.json',summary);print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
