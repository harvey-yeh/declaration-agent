"""Legal card controls derived from the authoritative validator, without resolving effects.

Only owned and publicly visible identities are offered. Hidden targets stay blind.
"""
import pickle
from itertools import combinations,product
from cards import SPEED,natural,describe
from engine import RuleError


def clone(g):
    # The game is plain data; a pickle round trip is a faithful deep copy and several times faster than deepcopy.
    return pickle.loads(pickle.dumps(g,pickle.HIGHEST_PROTOCOL))


def controls(g,i,uid,play_only=False):
    result=dict(card=uid,version=g.version,actions={},labels={},cost_cards=[],cost_count=0)
    owner,zone=g.locate(uid)
    if owner!=i or zone not in ('hand','front','back'):return result
    p=g.players[i];q=g.players[1-i];base=g.base(uid)
    if not g.started or g.winner is not None or g.prompt or g.operation and g.operation['actor']!=i:return result
    probe=clone(g)
    visible=set(p['hand']+p['front']+p['back']+p['grave'])
    visible.update(q['front']);visible.update(u for u in q['back'] if g.cards[u].get('active'))
    if g.revealed:visible.update(q['hand'])
    if getattr(g,'puzzle_open',False):visible.update(q['grave'])
    for u in visible:result['labels'][u]=g.choice_label(u,i)
    for u in q['back']:
        if u not in visible:result['labels'][u]=g.choice_label(u,i,False)
    for e in g.effects:
        if e.get('source'):result['labels'].setdefault(e['source'],g.choice_label(e['source'],i))
    for f in g.stack:result['labels'][f['id']]=('我方 ' if f['actor']==i else '敵方 ')+(g.label(f['card']) if f.get('card') else f.get('reason',f['kind']))
    costs=[u for u in p['hand'] if u!=uid]
    builtin=zone=='front' and g.is_monster(uid) and g.loyal(uid)
    count=1 if builtin else 2 if base in ('S2','C2','DJ') else 1 if base in ('HA','C5') else 0
    result['cost_count']=count;result['cost_cards']=costs if count else []

    def add(kind,params=None,blind=False):
        a=dict(type=kind,card=uid,**(params or {}))
        if kind=='play' and count:a['cost']=costs[:count]
        try:
            if kind=='play':probe.prepare_play(i,a,validate_only=True)
            else:
                # The trial is discarded, so transact's rollback backup is redundant; keep its IndexError mapping.
                trial=clone(g)
                try:trial.submit(i,a)
                except IndexError as exc:raise RuleError('操作參數不完整或不合法') from exc
        except (RuleError,ValueError,KeyError,TypeError):return
        # Cost identities are interchangeable; let the player choose any valid payment.
        a.pop('type');a.pop('card');a.pop('cost',None)
        if blind:a['_blind']=True
        bucket=result['actions'].setdefault(kind,[])
        if a not in bucket:bucket.append(a)

    if not play_only:
        add('set');add('release_domain',dict(blast=None));add('discard_equip');add('revert')
        if base=='HQ':
            for target in p['front']+p['back']+q['front']+q['back']:
                if target!=uid:add('release_domain',dict(blast=target))
        if g.cards[uid].get('copy'):add('discard_equip',dict(mode='copy'))
    if not play_only and zone=='hand' and g.is_monster(uid):
        n=0 if g.rank(uid)<=8 else g.rank(uid)-8
        for mats in combinations(p['front'],n):
            if not g.locked(i,uid):add('summon',dict(mode='normal',materials=list(mats)))
        if len(p['hand'])==1 and g.rank(uid)>=9 and not g.locked(i,uid):add('summon',dict(mode='special',materials=[]))
    if not play_only and zone=='front':
        for target in sorted(q['front'],key=g.attack,reverse=True) or [None]:add('attack',dict(target=target) if target else {})
    if builtin:
        add('play',dict(target=uid,mode='builtin'))
    elif base in ('S3','C3'):
        for u in p['front']+q['front']:
            if g.fusion_kind(u):add('play',dict(mode='split',target=u))
        for f in g.stack:
            if f['kind']=='fusion':add('play',dict(mode='split',frame=f['id']))
        if not g.domains(i):
            for code in ('S9','H9','S10','H10'):
                n=2 if code.endswith('9') else 3
                pool=[u for u in p['hand']+p['front'] if u!=uid and g.is_monster(u) and g.prop(u)[0]==code[0] and g.rank(u) in ((6,7,8) if n==2 else (6,7,8,9))]
                arrivals=['front'] if n==2 else ([k for k,z in (('front','front'),('back','back'),('hand','hand')) if q[z] and (k!='hand' or g.round>0)] or ['front'])
                for mats,arrival in product(combinations(pool,n),arrivals):
                    params=dict(mode='fusion',result=code,materials=list(mats))
                    if n==3:params['arrival']=arrival
                    add('play',params)
    elif base=='D2':
        if not g.domains(i):
            pool=[u for u in p['front'] if g.prop(u)[0]=='D' and g.rank(u) in (6,7,8,9)]
            for mats in combinations(pool,3):add('play',dict(mode='ritual',materials=list(mats),result='D10'))
        for code in ('D6','D7','D8'):add('play',dict(mode='deck',result=code))
        pool=[u for u in p['hand'] if u!=uid and g.is_monster(u) and g.prop(u)[0]=='D' and not g.locked(i,u)]
        for n in range(1,max(0,3-len(p['front']))+1):
            for mats in combinations(pool,n):add('play',dict(mode='hand',materials=list(mats)))
    elif base=='DA':
        pool=[u for u in p['front']+p['back'] if u!=uid]
        for n in range(2,len(pool)+1,2):
            for mats,heal in product(combinations(pool,n),(i,1-i)):add('play',dict(materials=list(mats),heal=heal))
    elif base in ('H5','D5'):
        for target,mode in product(p['front'],('spear','shield')):add('play',dict(target=target,mode=mode))
    elif base in ('S4','C4'):
        for u in q['front']:
            add('play',dict(target=u))
    elif base=='C5' or zone=='front' and g.loyal(uid):
        for u in ([uid] if zone=='front' else p['front']):add('play',dict(target=u,**(dict(mode='builtin') if zone=='front' else {})))
    elif base in ('H4','D4','S2','C2'):
        if base in ('S2','C2'):
            # Costs and the activating scroll enter the grave before resolution.
            # Select from that real post-payment grave instead of freezing the
            # choices to the cards present before activation.
            add('play',dict(target_player=i,target_zone='grave'))
        for u in p['grave']:
            if base!='H4' or not g.locked(i,u):add('play',dict(target=u,target_player=i,target_zone='grave'))
        if q['grave']:
            if getattr(g,'puzzle_open',False):
                for u in q['grave']:
                    if base!='H4' or not g.locked(i,u):add('play',dict(target=u,target_player=1-i,target_zone='grave'))
            # Never inspect the contents of an opponent's hidden grave to filter this option.
            add('play',dict(target_player=1-i,target_zone='grave'),blind=True)
    elif base in ('H2','HK','DK'):
        if base=='H2':
            add('play',dict(mode='damage_draw'));add('play',dict(mode='opening_draw'))
        for f in reversed(g.stack):add('play',dict(frame=f['id']))
        targets=visible|{e['source'] for e in g.effects if e.get('source')}
        if base=='H2':targets.update(q['back'])
        for u in sorted(targets):
            add('play',dict(target=u))
    elif base=='DQ':
        events=[f for f in reversed(g.stack) if f['kind']=='entered' and f['actor']!=i]
        if events:
            codes=sorted({g.base(u) for u in p['deck'] if g.rank(u) in (9,10)})
            for sacrifice,victim,code in product(p['front'],events[0]['cards'],codes):
                if not g.locked(i,next(u for u in p['deck'] if g.base(u)==code)):add('play',dict(sacrifice=sacrifice,new_monster=victim,result=code))
    elif base=='DJ':
        for f in reversed(g.stack):
            if f['kind']=='added' and f['actor']!=i:add('play',dict(event=f['id']))
    elif base=='CQ':
        for u,payment in product(sorted(visible),('hand','hp')):
            for suit in 'SHCD':add('play',dict(target=u,payment=payment,suit=suit))
            for category in SPEED:add('play',dict(target=u,payment=payment,category=category))
        for z in ('hand','grave'):
            if q[z] and not(z=='hand' and g.revealed):
                for payment in ('hand','hp'):
                    for suit in 'SHCD':add('play',dict(target_player=1-i,target_zone=z,payment=payment,suit=suit),blind=True)
                    for category in SPEED:add('play',dict(target_player=1-i,target_zone=z,payment=payment,category=category),blind=True)
        if any(u not in visible for u in q['back']):
            options=[dict(category=c) for c in SPEED if c!='monster']
            for payment,change in product(('hand','hp'),options):
                add('play',dict(target_player=1-i,target_zone='back',payment=payment,**change),blind=True)
    elif base=='HQ':
        add('play')
    elif base=='HA':
        for heal in (i,1-i):add('play',dict(heal=heal))
    else:add('play')
    if zone=='front' and g.loyal(uid):add('play',dict(mode='builtin',target=uid))
    result['actions']={k:v for k,v in result['actions'].items() if v}
    return result
