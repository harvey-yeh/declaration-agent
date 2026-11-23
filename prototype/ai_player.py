"""Rule-based opponents driven by SQLite knowledge and redacted player views.

Scoring and planning receive snapshots only. The authoritative game is consulted
solely to validate a proposed action, never to score its hidden information.
"""
import copy
import itertools
import json
import random
import re
import time
from cards import natural,describe
from engine import RuleError

def code_in(text):
    match=re.search(r'([SHCD](?:10|[A2-9JQK]))(?:\s|$)',text)
    return match.group(1) if match else None

class Opponent:
    def __init__(self,difficulty,store,match_id,player=1,seed=None,memory=None):
        if difficulty not in ('easy','hard','hell'):raise ValueError('難度不合法')
        self.difficulty=difficulty;self.store=store;self.match_id=match_id;self.player=player
        self.cards,self.tactics,profiles=store.knowledge();self.profile=profiles[difficulty]
        # Experimental policy is enabled explicitly by the isolated arena until certified.
        if difficulty=='hell':self.profile=dict(self.profile)
        self.learned_lines=store.combo_priors()
        self.rng=random.Random(seed if seed is not None else match_id)
        self.memory=memory or dict(known={},possible_grave=[],previous_front=[],log_seen=[],decisions=0)
        self.version=None;self.next_at=0;self.declined=None;self.turn_key=None;self.turn_actions=0

    def value(self,c):
        if isinstance(c,str):return self.cards.get(c,{}).get('value',4)
        return self.cards.get(c.get('base'),{}).get('value',4)+(2 if c.get('fusion') or c.get('ritual') else 0)

    def observe(self,v):
        i=v['you'];enemy=v['players'][1-i]
        visible={c['id']:c for p in v['players'] for zone in ('hand','front','back','grave') for c in p.get(zone) or [] if c.get('base')}
        for uid,c in visible.items():
            self.memory['known'][uid]=c['base'];self.memory.setdefault('known_owner',{})[uid]=c['owner']
            self.memory.setdefault('known_virtual',{})[uid]=bool(c.get('virtual'))
        for frame in v['stack']:
            for target in frame.get('effect_targets',[]):
                if target.get('id') and target.get('base'):
                    self.memory['known'][target['id']]=target['base'];self.memory.setdefault('known_owner',{})[target['id']]=self.memory.get('known_owner',{}).get(target['id'],target['owner'])
        own_front={c['id'] for c in v['players'][i]['front']}
        current={c['id'] for c in enemy['front']}
        publicly_present={c['base'] for c in visible.values() if c['owner']==1-i and any(c['id']==t['id'] for p in v['players'] for z in ('front','hand') for t in p.get(z) or [])}
        self.memory['possible_grave']=[code for code in self.memory['possible_grave'] if code not in publicly_present]
        for uid in self.memory.get('previous_front',[]):
            if uid not in current and uid not in own_front:
                code=self.memory['known'].get(uid)
                if code and code not in self.memory['possible_grave']:self.memory['possible_grave'].append(code)
        self.memory['previous_front']=list(current)
        for line in v.get('log',[]):
            if line in self.memory['log_seen']:continue
            self.memory['log_seen'].append(line)
            if line.startswith(enemy['name']+' 發動 '):
                code=code_in(line)
                if code and natural(code) not in ('monster',) and code not in self.memory['possible_grave']:self.memory['possible_grave'].append(code)
        self.memory['log_seen']=self.memory['log_seen'][-120:]

    def cost_cards(self,p,source,n):
        hand=[c for c in p['hand'] if c['id']!=source]
        def price(c):
            value=self.value(c)
            if c['base']=='H2' and p['hp']>2:value+=4
            if c['base'] in ('S5','SK') and p['hp']<=2:value-=5
            if c['base'] in ('H5','D5') and p['front']:value+=3
            if c['base']=='DA' and p['hp']<=3:value+=4
            if self.profile.get('resource_planning'):
                from combo_book import commitment
                value+=commitment(p,c)
            return value
        return [c['id'] for c in sorted(hand,key=price)[:n]]

    def candidates(self,v,limit=120):
        i=v['you'];p=v['players'][i];q=v['players'][1-i];hand=p['hand'];front=p['front'];top=v['stack'][-1] if v['stack'] else None
        out=[];known={c['id']:c for c in hand+front+p['back']+(p['grave'] or [])};hard=self.difficulty!='easy'
        domain=any(c.get('base')=='HQ' and c.get('active') and not c.get('negated') for c in q['back'])
        def add(a):
            if len(out)<limit:out.append(a)
        if not top and i==v['turn']:
            for c in hand:
                uid=c['id']
                if c['category']=='monster':
                    if c.get('restricted') or domain and int(c['rank'])>=9:continue
                    special=len(hand)==1 and int(c['rank'])>=9
                    if not special and p['normal']:continue
                    n=0 if special or int(c['rank'])<=8 else int(c['rank'])-8
                    if len(front)-n>=3:continue
                    low=sorted(front,key=lambda c:c['attack']+self.value(c)*.3)
                    if len(low)>=n:add(dict(type='summon',card=uid,materials=[c['id'] for c in low[:n]]))
                elif len(p['back'])<5:
                    if self.profile.get('resource_planning'):
                        from combo_book import purposeful_stash
                        if not purposeful_stash(p,c):continue
                    add(dict(type='set',card=uid))
            for c in front:
                if c.get('passive') or c.get('no_attack') or c['used']>=c['attacks']:continue
                for t in q['front'] or [None]:
                    if not t or c['attack']>=t['attack']:add(dict(type='attack',card=c['id'],target=t['id'] if t else None))
            for c in p['back']:
                if c.get('base')=='HQ' and c.get('active'):add(dict(type='release_domain',card=c['id']))
        for uid in v['available']:
            c=known[uid];base=c['base'];a=dict(type='play',card=uid);hp=p['hp']
            if c['category']=='monster' and base!='C6':
                add(dict(a,mode='builtin',cost=self.cost_cards(p,uid,1)));continue
            hp_cost=2 if base in ('H2','S5','SK') else 1 if base in ('S4','C4','DQ','HK','DK') else 0
            if hp_cost>=hp:continue
            if base in ('HK','DK') and top and top['actor']==i:continue
            if base in ('S2','C2','DJ'):a['cost']=self.cost_cards(p,uid,2)
            if base in ('HA','C5'):a['cost']=self.cost_cards(p,uid,1)
            if base in ('H5','D5','C5'):
                for t in sorted(front,key=lambda c:c['attack'],reverse=True)[:3]:
                    for mode in ('spear','shield') if base!='C5' else ('',):add(dict(a,target=t['id'],mode=mode))
                continue
            if base in ('S4','C4'):
                for t in q['front']:
                    if not(t.get('fusion') and t['suit']=='S'):add(dict(a,target=t['id']))
                continue
            if base in ('H4','D4','S2','C2'):
                for t in p['grave']:
                    eligible=t['category']=='monster' if base in ('H4','D4') else t['category'] not in ('monster','trap','counter')
                    if eligible and not(base=='H4' and domain and int(t['rank'])>=9):add(dict(a,target=t['id']))
                if hard:
                    present={c['id'] for person in (p,q) for z in ('hand','front','back') for c in person.get(z) or []}
                    remembered=list(self.memory['possible_grave'])
                    for known_id,code in self.memory['known'].items():
                        if self.memory.get('known_owner',{}).get(known_id)==1-i and known_id not in present and code not in remembered:remembered.append(code)
                    for code in remembered[-12:]:
                        eligible=natural(code)=='monster' if base in ('H4','D4') else natural(code) not in ('monster','trap','counter')
                        if eligible:add(dict(a,target_player=1-i,target_zone='grave',name=code))
                continue
            if base in ('H2','HK','DK'):
                if top and top['actor']!=i:add(dict(a,frame=top['id']))
                if hard:
                    for t in q['back']:
                        if base=='H2' or t.get('active'):add(dict(a,target=t['id']))
                    if base=='H2':
                        for t in q['front']:
                            add(dict(a,target=t['id']))
                        for t in front:
                            if (t.get('fusion') or t.get('ritual')) and t.get('used',0):add(dict(a,target=t['id']))
                        for effect in v.get('effects',[]):
                            if effect.get('source') and effect.get('actor')==i and effect['kind']=='blocked':add(dict(a,target=effect['source']))
                continue
            if base in ('S3','C3'):
                if top and top['kind']=='fusion' and top['actor']!=i:add(dict(a,mode='split',frame=top['id']))
                for t in front+q['front']:
                    if t.get('fusion'):add(dict(a,mode='split',target=t['id']))
                if not domain:
                    pool=[c for c in hand+front if c['category']=='monster']
                    for suit in ('S','H'):
                        for n in (2,3):
                            tribe=[c for c in pool if c['suit']==suit and int(c['rank']) in ((6,7,8) if n==2 else (6,7,8,9))]
                            for combo in itertools.combinations(tribe,n):
                                if not any(c in front for c in combo) or n==3 and len(set(c['rank'] for c in combo))<3:continue
                                if len(front)-sum(c in front for c in combo)>=3:continue
                                result=suit+('9' if n==2 else '10')
                                for arrival in ('front','back','hand') if hard and n==3 else ('front',):add(dict(a,result=result,materials=[c['id'] for c in combo],arrival=arrival))
                continue
            if base=='D2':
                if len(front)<3:
                    for rank in ('8','7','6'):add(dict(a,mode='deck',result='D'+rank))
                    diamond=[c['id'] for c in hand if c['category']=='monster' and c['suit']=='D' and not(domain and int(c['rank'])>=9)]
                    if diamond:add(dict(a,mode='hand',materials=diamond[:3-len(front)]))
                mats=[c['id'] for c in front if c['suit']=='D' and c['rank'] in ('6','7','8','9')]
                if len(mats)==3 and not domain:add(dict(a,mode='ritual',materials=mats))
                continue
            if base=='DA':
                targets=sorted(front+p['back'],key=lambda c:self.value(c)+(c.get('attack',0) if c in front else 0)-(9 if c.get('attacked') and c.get('mode')=='spear' else 0)-(5 if c in front and c.get('used',0)>=c.get('attacks',1) else 0))
                targets=[c for c in targets if c['id']!=uid]
                for n in (2,4):
                    if len(targets)>=n:add(dict(a,materials=[c['id'] for c in targets[:n]],heal=i))
                if hard and len(targets)<=7:
                    for pair in itertools.combinations(targets,2):
                        if any(c.get('attacked') or c in front and c.get('used',0)>=c.get('attacks',1) for c in pair):add(dict(a,materials=[c['id'] for c in pair],heal=i))
                continue
            if base=='DQ':
                if domain:continue
                for sac in sorted(front,key=lambda c:c['attack'])[:2]:
                    for result in ('C10','C9','D9'):add(dict(a,target=sac['id'],result=result))
                continue
            if base=='CQ':
                if not hard:continue
                # Own true nine/ten + black-three is the database's definition/fission plan.
                has_split=any(t['base'] in ('S3','C3') for t in hand+p['back'])
                for t in front:
                    if t['rank'] in ('9','10') and has_split and t['suit'] not in ('S','H') and hp>2:
                        add(dict(a,target=t['id'],suit='S',payment='hp'))
                    if t['rank']=='10' and t['suit'] not in ('S','D'):
                        add(dict(a,target=t['id'],suit='D',payment='hp' if hp>4 else 'hand'))
                for t in q['front']:
                    if t.get('fusion') and t['suit']=='H' and hp>2:add(dict(a,target=t['id'],suit='C',payment='hp'))
                for t in hand:
                    if t['id']==uid or t['category'] not in ('spell','upper'):continue
                    if t['base'] in ('H3','SQ','SK','H4','S3','C3'):
                        add(dict(a,target=t['id'],category='special',payment='hp' if hp>5 else 'hand'))
                for t in p['back']:
                    if t.get('base')=='HQ' and t.get('active') and len(front)<3:add(dict(a,target=t['id'],category='monster',payment='hand'))
                    if t.get('base')=='SQ':add(dict(a,target=t['id'],category='special',payment='hand'))
                if q['hand_count'] and any(f.get('base') in ('S4','C4') and f['actor']==i for f in v['stack']):
                    add(dict(a,name='C6',target_player=1-i,target_zone='hand',category='spell',payment='hand'))
                continue
            if base=='HQ':
                add(a)
                if hard and hp>2:
                    for t in q['front']+q['back']:
                        if t.get('active') or t in q['front']:add(dict(a,blast=t['id']))
                continue
            if c['category']=='monster' and base!='C6':a.update(mode='builtin',cost=self.cost_cards(p,uid,1))
            if base=='HA':a['heal']=i
            add(a)
        # End is intentionally always considered, so a low-value legal move never forces a loop.
        if not top and i==v['turn']:out.append(dict(type='end'))
        return out

    def unit(self,base,uid='forecast',**extra):
        c=describe(dict(id=uid,base=base,owner=self.player))
        rank=int(c['rank']) if c['category']=='monster' else 0
        return dict(c,attack=rank+(5 if base in ('H9','H10','D10') else 0),used=0,attacks=1,**extra)

    def project(self,v,a):
        """Two-step forecast from visible facts; no deck order or hidden cards are materialized."""
        w=copy.deepcopy(v);i=w['you'];p=w['players'][i];q=w['players'][1-i]
        uid=a.get('card');c=next((c for z in ('hand','front','back','grave') for c in p.get(z,[]) if c['id']==uid),None)
        base=c['base'] if c else '';kind=a['type'];target=a.get('target')
        if a.get('mode')=='builtin':base='C5'
        def remove(person,u):
            for z in ('hand','front','back','grave'):
                found=next((x for x in person.get(z) or [] if x['id']==u),None)
                if found:person[z].remove(found);return found
        def remove_own(u):return remove(p,u)
        def draw(person,n):person['hand_count']+=n;person['deck']-=n
        def add_front(code,c=None):
            entry=c or self.unit(code)
            p['front'].append(copy.deepcopy(entry));return p['front'][-1]
        if kind=='summon' and c:
            for m in a.get('materials',[]):remove_own(m)
            remove_own(uid);add_front(base,self.unit(base,uid));p['normal']=not(len(p['hand'])==0 and int(c['rank'])>=9)
        elif kind=='set' and c:
            remove_own(uid);p['back'].append(dict(c,ready=False,active=False))
        elif kind=='attack' and c:
            c['used']+=1
            t=next((t for t in q['front'] if t['id']==target),None)
            if t:
                q['front'].remove(t)
                if c['attack']==t['attack']:remove_own(uid)
            elif not q['front']:q['hp']-=1
        elif kind=='play' and c:
            if c in p['hand'] or c in p['back']:remove_own(uid)
            for u in a.get('cost',[]):remove_own(u)
            if base in ('H2','S5','SK') or base=='CQ' and a.get('payment')=='hp':p['hp']-=2
            elif base in ('S4','C4','HK','DK','DQ'):p['hp']-=1
            if base=='H3':draw(p,2)
            elif base=='D3':draw(p,1)
            elif base=='CA':draw(p,max(0,4-len(p['hand'])));draw(q,max(0,4-q['hand_count']))
            elif base=='HA':p['hp']+=1;draw(q,1)
            elif base=='DA':
                for m in a['materials']:remove_own(m)
                n=len(a['materials'])//2;p['hp']+=n
                if n>=2:draw(q,n)
            elif base in ('H5','D5'):
                t=next((x for x in p['front'] if x['id']==target),None)
                mode=a.get('mode','spear')
                if t and (mode!='shield' or v['turn']!=i):t['attack']+=5
                p['back'].append(dict(c,active=True,mode=mode))
            elif base in ('S3','C3') and a.get('mode')!='split':
                for m in a.get('materials',[]):remove_own(m)
                result=a['result'];f=add_front(result,self.unit(result,fusion=True));p['hp']+=1
                if result.endswith('10'):
                    if a.get('arrival')=='front':q['front']=[]
                    elif a.get('arrival')=='back':q['back']=q['back'][2:]
                    else:q['hand_count']=0
            elif base in ('S3','C3') and target:
                person=p if any(x['id']==target for x in p['front']) else q
                t=remove(person,target)
                if t:
                    ranks=[6,6] if t['rank']=='9' else [6,7,8]
                    tribe=t['base'][0] if t['base'] in ('S9','S10','H9','H10','D10') else t['suit']
                    for index,n in enumerate(ranks[:max(0,3-len(person['front']))]):person['front'].append(self.unit(tribe+str(n),uid=f'forecast-{target}-{index}',virtual=True))
            elif base in ('H4','D4','S2','C2'):
                t=next((x for x in p['grave'] if x['id']==target),None)
                if t:
                    remove_own(target)
                    if base=='H4':add_front(t['base'],self.unit(t['base'],t['id'],fusion=t['base'] in ('S9','S10','H9','H10')))
                    else:p['hand'].append(t)
            elif base=='D2':
                if a.get('mode')=='ritual':
                    for m in a['materials']:remove_own(m)
                    add_front('D10',self.unit('D10',ritual=True));p['hp']+=1;q['front']=[];q['back']=[]
                elif a.get('mode')=='deck':
                    f=add_front(a['result']);f['no_attack']=True;p['deck']-=1
                else:
                    for m in a.get('materials',[]):
                        t=remove_own(m)
                        if t:f=add_front(t['base'],self.unit(t['base'],t['id']));f['no_attack']=True
            elif base in ('S4','C4'):
                t=remove(q,target)
                if t:t['used']=0;p['front'].append(t)
                draw(q,2)
            elif base in ('H2','HK','DK') and target:
                person=p if any(t['id']==target for t in p['front']+p['back']) else q
                t=remove(person,target)
                if t and base=='H2' and (t.get('fusion') or t.get('ritual')):
                    ranks=[6,6] if t['rank']=='9' else [6,7,8]
                    for index,rank in enumerate(ranks[:max(0,3-len(person['front']))]):
                        tribe=t['base'][0] if t['base'] in ('S9','S10','H9','H10','D10') else t['suit']
                        unit=self.unit(tribe+str(rank),uid=f'restored-{target}-{index}',virtual=True)
                        unit['attacks']=max([x['attacks'] for x in person['front']] or [1]);person['front'].append(unit)
            elif base in ('SJ','CJ'):
                p['back']=[x for x in p['back'] if not(x.get('active') and x.get('base') in ('SJ','CJ') and x.get('category')!='monster')]
                p['back'].append(dict(c,active=True,enemy_turns=2))
            elif base=='S5':
                for t in p['front']:t['attacks']+=1
            elif base=='SK':
                for t in p['front']:t['used']=0
                p['normal']=False;draw(p,1)
            elif base=='HJ':q['front']=[]
            elif base=='HQ':
                draw(q,2);p['back'].append(dict(c,active=True))
                for t in q['front']:
                    if t['rank'] in ('9','10'):t['passive']=True
                if a.get('blast'):remove(q,a['blast']);p['hp']-=1;draw(q,2)
            elif base=='CQ':
                if a.get('payment')=='hand':p['hand']=[t for t in p['hand'] if t['id']==target]
                t=next((t for person in (p,q) for z in ('front','hand','back') for t in person[z] or [] if t['id']==target),None)
                if t:
                    if a.get('suit'):
                        t['suit']=a['suit']
                        if t['category']=='monster' and t['rank'] in ('9','10'):
                            t['fusion']=a['suit'] in ('S','H');t['attack']=int(t['rank'])+(5 if a['suit']=='H' else 0)
                    if a.get('category'):t['category']=a['category']
            elif base=='CK':draw(p,len(p['hand']));draw(q,q['hand_count'])
        # Known-card effects do not manufacture the identities of unseen draws.
        p['hand_count']=max(len(p['hand']),p['hand_count']-(1 if kind in ('play','set','summon') and c and c in v['players'][i]['hand'] else 0)-len(a.get('cost',[])))
        w['stack']=[];w['available']=[u for u in v['available'] if any(c['id']==u for c in p['hand']+p['back']+p['front'])]
        return w

    def position(self,v):
        if self.profile.get('efficient_trades'):
            from hell_strategy import position
            return position(self,v)
        i=v['you'];p=v['players'][i];q=v['players'][1-i];weights=self.profile['weights']
        if p['hp']<=0:return -10000
        if q['hp']<=0:return 10000
        def board(person):return sum(3+c.get('attack',0)*.35+self.value(c)*.15 for c in person['front'])+sum(1.0+self.value(c)*.12 for c in person['back'] if c.get('base'))
        return weights['board']*(board(p)-board(q))+weights['life']*(p['hp']-q['hp'])*1.2+weights['hand']*(p['hand_count']-q['hand_count'])*1.1

    def tactic_weight(self,key):return self.tactics[key]['weight']

    def assess(self,v,a):
        i=v['you'];p=v['players'][i];q=v['players'][1-i];top=v['stack'][-1] if v['stack'] else None
        known={c['id']:c for person in (p,q) for z in ('hand','front','back','grave') for c in person.get(z) or [] if c.get('base')}
        c=known.get(a.get('card'),{});base=c.get('base','');kind=a['type'];target=known.get(a.get('target'),{})
        if a.get('mode')=='builtin':base='C5'
        score=self.position(self.project(v,a))-self.position(v);reason='建立場面與資源';weight=self.profile['weights']
        if kind=='end':return .1,'保留資源，結束回合'
        if kind=='set':
            score=2.5 if c['category'] in ('trap','counter') else -.8
            score-=max(0,len(p['back'])-2)*2
            if len(p['hand'])>6:score+=2
            if c['category'] not in ('trap','counter') and any(t['base']=='CA' for t in p['hand']) and len(p['hand'])<=5 and len(p['back'])<4:
                score+=self.tactic_weight('stash_before_refill')*.6
            reason='蓋伏防禦／調整手牌'
        elif kind=='summon':
            score+=2
            mats=a.get('materials',[])
            score-=sum(self.value(known[u])*.5 for u in mats if u in known)
            if any(t['base'] in ('S3','C3') for t in p['hand']) and any(t['suit']==c['suit'] and t['category']=='monster' and t['id']!=c['id'] for t in p['hand']):score+=self.tactic_weight('fusion_setup')*weight['combo']*.35
            reason='通常召喚／祭品與合體素材評估'
            if q['front'] and any(t.get('ready') for t in q['back']):score-=self.tactic_weight('coffin_starvation')*.35
        elif kind=='attack':
            if not target:
                score+=3
                if q['hp']==1:score+=self.tactic_weight('direct_lethal')
                reason='直接攻擊削減血量'
            else:
                score+=2
                if len(q['front'])==1:score+=self.tactic_weight('clear_before_direct')*.4
                if len(q['front'])==1 and any(t.get('ready') for t in q['back']) and any(t['category']=='monster' for t in p['hand']):score+=self.tactic_weight('coffin_starvation')*.4
                if c.get('attack')==target.get('attack'):score-=self.value(c)*.25
                reason='清除守軍，開啟後續直攻'
            if any(t.get('ready') and not t.get('active') for t in q['back']):score+=self.tactic_weight('avoid_reflect')*weight['risk']
        elif kind=='release_domain':score=-8 if any(t['rank'] in ('9','10') for t in q['front']) else -1;reason='停止資敵抽牌'
        elif kind=='play':
            score-=sum(self.value(known[u])*.35 for u in a.get('cost',[]) if u in known)
            if base in ('H2','HK','DK'):
                if top and top['actor']==i and not a.get('target'):return -1000,'不反制己方效果'
                if a.get('target'):
                    own_target=any(t['id']==a['target'] for t in p['front']+p['back'])
                    if own_target:
                        if base=='H2' and target.get('used') and (target.get('fusion') or target.get('ritual')):
                            return score+18,'自宣已用合體，還原素材與攻擊權'
                        return -1000,'保留己方場上資源'
                    score+=8 if target.get('hidden') else 0
                threat={'attack':3,'arrival':24,'fusion':20,'summon':8,'draw':6,'play':10}.get(top['kind'],5) if top else 8
                if top and top.get('base') in ('HJ','HK','DK','H2','S4','C4','S5','SK'):threat+=10
                if top and top['kind']=='attack' and p['hp']==1:threat+=100
                if top and top.get('base') in ('HK','DK','H2') and any(f['actor']==i and f['kind'] in ('play','arrival','fusion') for f in v['stack'][:-1]):threat+=10
                score+=threat*self.tactic_weight('counter_threat')/18;reason='反制敵方威脅，保留血量預算'
            elif base=='C6':
                if not top or top['kind']!='attack':return -20,'等待真正的攻擊威脅'
                score+=5+len(q['front'])*2+(100 if p['hp']==1 else 0);reason='中止攻擊以保護血量'
            elif base=='HJ':score+=len(q['front'])*3+5;reason='反噬清場並結束敵方攻擊'
            elif base=='DJ':
                n=top.get('count',2) if top else 2;score+=n*4-3;reason='截落整批新手牌'
            elif base=='DQ':score+=14-self.value(target)*.5;reason='以低價祭品交換敵方新戰靈'
            elif base=='H3':score+=3 if p['deck']>=2 else -1000;reason='抽牌補充可用資源'
            elif base=='D3':score+=2 if p['deck']>=3 else -1000;reason='先抽後捨，保留關鍵牌'
            elif base=='CA':score+=max(0,4-len(p['hand'])+1)-max(0,4-q['hand_count']);reason='比較雙方補牌收益'
            elif base=='HA':score+=5 if p['hp']<=3 else -3;reason='回血以重新開啟反制代價'
            elif base=='DA':
                score+=5 if p['hp']<=3 else -5;reason='破壞己牌換取血量'
                if any(known.get(u,{}).get('attacked') for u in a.get('materials',[])):
                    score+=self.tactic_weight('used_equipment_heal')*.4;reason='將已用矛轉為回血，保留未攻擊戰力'
            elif base=='S5':
                immediate=sum(not t.get('no_attack') and not t.get('passive') for t in p['front'])
                if not immediate:return -30,'沒有可使用的額外攻擊'
                score+=immediate*4-2;reason='連擊提供立即可用的攻擊權'
            elif base=='SK':score+=len(p['front'])*3-4;reason='以血量換取新回合與重置攻擊權'
            elif base in ('S3','C3'):
                if a.get('mode')=='split':
                    if target in p['front']:score+=7 if target.get('used',0)>0 else -8
                    elif any(t['base'] in ('H4','S2','C2') for t in p['hand']+p['back']) and target.get('base') in ('S9','S10'):
                        score+=self.tactic_weight('revive_enemy_fusion')*.6
                    else:score-=10
                    reason='解除合體、比較還原素材與新攻擊權'
                else:
                    score+=self.tactic_weight('fusion_arrival')*.4;reason='合體提升場面並選擇登場效果'
                    incoming=next((f for f in reversed(v['stack']) if f.get('base') in ('S4','C4') and f['actor']!=i),None)
                    if incoming and incoming.get('target') in a.get('materials',[]) and a.get('result','').startswith('S'):
                        score+=self.tactic_weight('fusion_escape_steal');reason='洗腦結算前合體原目標，回血並取得忠誠免疫'
            elif base=='D2':score+=10 if a.get('mode')=='ritual' else 3;reason='儀式清場／特殊召喚鋪場'
            elif base in ('H5','D5'):
                enemy_max=max([t['attack'] for t in q['front']] or [0])
                if a.get('mode')=='shield' and v['turn']==i:
                    score+=1 if target and enemy_max>=target.get('attack',0) else -2;reason='盾保留至敵回合防守，己回合不加攻'
                else:
                    score+=5 if target and target.get('attack',0)<=enemy_max<target.get('attack',0)+5 else -1;reason='裝備跨越敵方攻擊力門檻'
            elif base=='C5' or a.get('mode')=='builtin':score+=len(q['front'])*4-2;reason='震盪節省清場所需攻擊權'
            elif base in ('H4','D4','S2','C2'):
                if a.get('name'):
                    # A remembered public discard is a probabilistic target, never a peek at the grave.
                    guessed=a['name'];score+=self.value(guessed)*.8-2
                    if base=='H4' and natural(guessed)=='monster':score+=int(guessed[1:])*.6+3
                if target.get('base')=='C6' and base=='D4':score+=4
                if base in ('S2','C2') and target.get('base')=='CQ' and any(f.get('base') in ('S4','C4') and f['actor']!=i for f in v['stack']) and any(t.get('base')=='HQ' and t.get('active') for t in p['back']):
                    score+=self.tactic_weight('covered_recovery')
                reason='回收戰靈／引擎或防禦資源'
            elif base in ('SJ','CJ'):score+=3 if q['front'] else 0;reason='屏障保護兩回合'
            elif base=='HQ':score+=sum(t['rank'] in ('9','10') for t in q['front'])*5-3;reason='域封鎖敵方高階戰靈'
            elif base=='CQ':
                score+=self.tactic_weight('definition_fission')*.25 if a.get('suit') else -2;reason='定義改變種族／速度，準備後續連段'
                if a.get('category')=='monster' and target.get('base')=='HQ':
                    score+=self.tactic_weight('covered_recovery');reason='以空手定義域為十，補上洗腦後的防線'
            elif base=='SQ':score+=3;reason='亮牌取得關鍵資源'
            elif base=='SA':score+=5;reason='複製公開紀錄中的有效卷軸'
            elif base=='CK':
                score+=15 if q['hand_count']>q['deck'] and len(p['hand'])-1<=p['deck'] else -4;reason='重置手牌並評估抽乾風險'
        # No difficulty knowingly spends its final life point or draws past its own deck.
        forecast=self.project(v,a)
        if forecast['players'][i]['hp']<=0 or forecast['players'][i]['deck']<0:score=-10000
        if self.profile.get('resource_planning') and score>-1000:
            from combo_book import action_adjustment,action_token
            from collections import Counter
            score+=action_adjustment(v,a)
            token=action_token(v,a);pool=Counter(c['base'] for z in ('hand','front','back','grave') for c in p.get(z) or [] if c.get('base'))
            for line in self.learned_lines:
                first=line['steps'][0]
                if all(token.get(k)==first.get(k) for k in ('type','base','mode','result')) and all(pool[b]>=n for b,n in line['requirements'].items()):
                    score+=min(2,line['wins']/max(1,line['uses'])*2);reason+='；參考已記錄組合';break
        if self.profile.get('efficient_trades') and score>-1000:
            from hell_strategy import adjustment,learned_adjustment
            change=adjustment(self,v,a)+learned_adjustment(v,a);score+=change
            if change:reason+='；整段資源交換與生命預算'
        return score,reason

    def record_combination(self,v,action):
        if self.difficulty!='hell' or action['type'] not in ('play','set','summon','attack'):return
        from combo_book import action_token
        from collections import Counter
        old=self.memory.get('combo_turn');turn=(v['round'],v['turn']);trace=self.memory.get('combo_trace',[])
        carried=old and old[1]==turn[1] and trace and trace[-1].get('base')=='SK'
        if list(turn)!=old and not carried:
            self.memory['combo_trace']=[];self.memory['combo_initial']=dict(Counter(c['base'] for z in ('hand','front','back','grave') for c in v['players'][v['you']].get(z) or [] if c.get('base')))
            self.memory['combo_start']=v['round']
        self.memory['combo_turn']=list(turn);trace=self.memory.setdefault('combo_trace',[])
        if len(trace)<128:trace.append(action_token(v,action))
        self.store.record_combo(self.match_id,self.player,self.memory.get('combo_start',v['round']),trace,self.memory.get('combo_initial',{}))

    def choose_prompt(self,v):
        q=v['prompt'];opts=q['options'];minimum=q['minimum'];maximum=q['maximum'];text=q['text']
        if any(o['value']=='whole_domain' for o in opts):return ['whole_domain']
        by_id={c['id']:c for p in v['players'] for z in ('hand','front','back','grave') for c in p.get(z) or [] if c.get('base')}
        def value(o):return self.value(by_id.get(o['value'],code_in(o['label']) or ''))
        if '儀式代價' in text:
            p=v['players'][v['you']];n=min(2,max(0,p['deck']-5));return [str(n)]
        if '天降奇兵' in text:return [opts[0]['value']] if opts else []
        if '同意對手' in text:return ['oppose'] if self.difficulty!='easy' else ['agree']
        if '是否令域' in text or '是否連域整張' in text:return [opts[0]['value']]
        if '域離場' in text:return []
        if '域對惑心' in text:return ['block']
        if '免於破壞' in text:
            return [min(opts,key=value)['value']] if self.difficulty!='easy' and opts else []
        if '放棄一種' in text:return ['H'] if any(o['value']=='H' for o in opts) else [opts[0]['value']]
        if minimum==0:return []
        low='捨棄' in text or '捨二' in text or '捨棄' in text or '輪迴持有者' in text
        ranked=sorted(opts,key=value,reverse=not low)
        return [o['value'] for o in ranked[:minimum]]

    def select(self,g,v):
        if self.difficulty=='hell':
            if self.profile.get('efficient_trades'):
                from hell_strategy import emergency
                saved=emergency(self,g,v)
                if saved is not None:return saved
            from hell_ai import search,cached_combination
            chosen=cached_combination(self,g,v)
            if chosen is not None:return chosen
            chosen=search(self,g,v)
            self.memory['continuation']=copy.deepcopy(getattr(self,'search_stats',{}).get('continuation',[]))
            return chosen
        if self.difficulty=='hard' and self.profile.get('combo_depth'):
            p=v['players'][v['you']];top=v['stack'][-1] if v['stack'] else None
            bases={c['base'] for c in p['hand']+p['back']}
            escape=bool(top and top.get('base') in ('S4','C4') and top['actor']!=v['you'] and bases&{'S3','C3'})
            reset=bool(not top and bases&{'H2','S3','C3'} and (
                'CQ' in bases and any(c['rank'] in ('9','10') for c in p['front']) or
                any(c.get('used') and c.get('fusion') for c in p['front'])))
            covered=bool(not top and 'H2' in bases and p['front'] and v['players'][1-v['you']]['hp']<=3 and
                         any(t.get('ready') for t in v['players'][1-v['you']]['back']))
            tactical=escape or reset or covered
            if tactical:
                from hell_ai import search
                planner=copy.copy(self);planner.profile=dict(self.profile,lookahead=self.profile['combo_depth'],beam=6,worlds=2,
                    search_seconds=self.profile['combo_seconds'],reaction_seconds=.3)
                selected=search(planner,g,v);self.search_stats=getattr(planner,'search_stats',{})
                if selected is not None:return selected
        proposals=self.candidates(v);ranked=[]
        for a in proposals:
            score,reason=self.assess(v,a)
            if score<=-1000:continue
            # Validation is isolated from scoring and exposes only legal/illegal, just as the player API.
            probe=copy.deepcopy(g)
            try:probe.transact(self.player,a)
            except RuleError:continue
            noise=self.rng.uniform(-self.profile['noise'],self.profile['noise'])
            ranked.append([score+noise,a,reason])
        ranked.sort(key=lambda item:item[0],reverse=True)
        if not ranked:return None
        if self.difficulty=='hard' and not v['stack']:
            for row in ranked[:self.profile['beam']]:
                if row[1]['type']=='end':continue
                forecast=self.project(v,row[1]);future=[]
                for next_action in self.candidates(forecast,limit=45):
                    if next_action['type']=='end':continue
                    try:future.append(self.assess(forecast,next_action)[0])
                    except (KeyError,ValueError,TypeError):continue
                row[0]+=max(0,max(future,default=0))*self.profile['weights']['future']
            ranked.sort(key=lambda item:item[0],reverse=True)
        # During another player's action, declining a low-value response is always legal.
        if v['stack'] and ranked[0][0]<2:return None
        return ranked[0]

    def step(self,g,now=None):
        if not g.started or g.winner is not None:return False
        if g.operation and not(g.prompt and g.prompt['actor']==self.player):return False
        now=time.monotonic() if now is None else now
        if self.version!=g.version:
            self.version=g.version;self.next_at=now+self.profile['delay'];self.declined=None
            return False
        if now<self.next_at or self.declined==g.version:return False
        v=g.snapshot(self.player);self.observe(v)
        if v['prompt']:
            if v['prompt']['actor']!=self.player:return False
            values=self.choose_prompt(v)
            action=dict(type='choose',prompt=v['prompt']['id'],values=values)
            g.transact(self.player,action);score=0;reason='完成強制選擇'
        else:
            if not v['stack'] and v['turn']!=self.player:return False
            key=(v['round'],v['turn'])
            if self.turn_key!=key:self.turn_key=key;self.turn_actions=0
            chosen=self.select(g,v)
            if chosen is None:self.declined=g.version;return False
            score,action,reason=chosen
            if self.turn_actions>=(80 if self.difficulty=='hell' else 28) and not v['stack'] and v['turn']==self.player:action=dict(type='end');reason='完成回合規劃';score=0
            g.transact(self.player,action);self.turn_actions+=1
        self.record_combination(v,action)
        self.memory['decisions']+=1
        self.last_action=copy.deepcopy(action)
        self.store.decision(self.match_id,g.round,getattr(self,'record_as',self.difficulty),action,score,reason)
        self.next_at=now+self.profile['delay']
        return True

    def commit_plan(self,g,chosen,now=None):
        """Apply a background result only after the service has checked its version."""
        if chosen is None:self.declined=g.version;return False
        score,action,reason=chosen;key=(g.round,g.turn);before=g.snapshot(self.player);planned=copy.deepcopy(action)
        if self.turn_key!=key:self.turn_key=key;self.turn_actions=0
        if self.turn_actions>=80 and not g.stack and g.turn==self.player:action=dict(type='end');reason='完成回合規劃'
        try:g.transact(self.player,action)
        except RuleError:
            alternatives=[];view=g.snapshot(self.player)
            for candidate in self.candidates(view):
                try:value,why=self.assess(view,candidate)
                except (ValueError,KeyError,TypeError):continue
                if value>-1000:alternatives.append((value,candidate,why))
            for value,candidate,why in sorted(alternatives,key=lambda row:row[0],reverse=True):
                try:g.transact(self.player,candidate)
                except RuleError:continue
                score,action,reason=value,candidate,'依目前合法狀態調整：'+why;break
            else:self.declined=g.version;return False
        self.turn_actions+=1;self.memory['decisions']+=1;self.last_action=copy.deepcopy(action)
        self.record_combination(before,action)
        self.memory['continuation']=copy.deepcopy(self.search_stats.get('continuation',[])) if action==planned else []
        self.store.decision(self.match_id,g.round,getattr(self,'record_as',self.difficulty),action,score,reason)
        self.next_at=(time.monotonic() if now is None else now)+self.profile['delay'];return True
