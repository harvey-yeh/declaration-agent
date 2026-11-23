"""Authoritative 1v1 engine. Cards have immutable identities; effects use resumable frames."""
import copy
import hashlib
import json
import random
import secrets
import time
from cards import NAMES, TEXT, RESERVE, SPEED, natural, properties, describe, blank_ten, named_nonmonster, parse_spec
from runtime_paths import WINDOW_SECONDS

class RuleError(ValueError):pass

def need(ok,text):
    if not ok:raise RuleError(text)

class Game:
    def __init__(self,seed=None):
        self.cards={};self.players=[];self.turn=0;self.round=0;self.winner=None
        self.stack=[];self.effects=[];self.log=[];self.history=[[],[]];self.last=[[],[]]
        self.prompt=None;self.seq=0;self.serial=0;self.started=False;self.rng=random.Random(seed)
        self.window_seconds=WINDOW_SECONDS;self.revealed=False;self.version=0;self.audit=[];self.operation=None
        self.action_notices=[None,None]

    def uid(self,prefix='e'):
        self.serial+=1;return f'{prefix}{self.serial}'

    def add_card(self,owner,code,virtual=False,**extra):
        uid=self.uid('c');self.cards[uid]=dict(id=uid,base=code,owner=owner,virtual=virtual,used=0,equip=[],**extra)
        return uid

    def add_player(self,name,token):
        need(len(self.players)<2,'房間已滿')
        i=len(self.players)
        p=dict(name=name[:20] or '玩家',token=token,hp=10,deck=[],hand=[],grave=[],front=[],back=[],reserve=[],exile=[],staging=[],normal=False,damage=0,turns=0,mirror=False)
        self.players.append(p)
        for suit in 'SHCD':
            for rank in ['A','2','3','4','5','6','7','8','9','10','J','Q','K']:
                code=suit+rank;uid=self.add_card(i,code)
                p['reserve' if code in RESERVE else 'deck'].append(uid)
        self.rng.shuffle(p['deck'])
        if i==1:
            self.started=True
            for j in (0,1):self.raw_draw(j,5)
            self.begin_turn(0)
        self.version+=1

    def locate(self,uid):
        for i,p in enumerate(self.players):
            for zone in ('deck','hand','grave','front','back','reserve','exile','staging'):
                if uid in p[zone]:return i,zone
        return None,None

    def prop(self,uid):return properties(self.cards[uid])
    def cat(self,uid):return self.prop(uid)[2]
    def rank(self,uid):return self.prop(uid)[1]
    def base(self,uid):return self.cards[uid]['base']
    def ensure_fusion_catalog(self):
        """Old saves/custom positions may have moved the former single-copy reserve."""
        for i,p in enumerate(self.players):
            for code in ('S9','S10','H9','H10'):
                if not any(self.base(u)==code for u in p['reserve']):
                    p['reserve'].append(self.add_card(i,code,virtual=True,reserve_template=True))
    def is_monster(self,uid):return self.cat(uid)=='monster'
    def say(self,text):self.log.append(text)
    def own(self,i,zone):return self.players[i][zone]
    def source_live(self,uid):return self.locate(uid)[1]=='back' and self.cards[uid].get('active',False)
    def domains(self,against):return [u for u in self.own(1-against,'back') if self.source_live(u) and not self.cards[u].get('negated') and self.base(u)=='HQ' and self.cat(u)!='monster']
    def locked(self,i,uid):return bool(self.domains(i) and self.rank(uid) in (9,10))
    def fusion_kind(self,uid):
        c=self.cards[uid];s,r,t=self.prop(uid)
        if blank_ten(c):return False
        native=bool(c.get('fusion')) or c['base'] in ('S9','S10','H9','H10')
        return t=='monster' and r in (9,10) and (native or bool(c.get('definition')) and s in 'SH')
    def ritual_kind(self,uid):
        s,r,cat=self.prop(uid)
        if blank_ten(self.cards[uid]):return False
        return cat=='monster' and (bool(self.cards[uid].get('ritual')) or bool(self.cards[uid].get('definition')) and s=='D' and r==10)
    def tribe_abilities(self,uid):
        if self.ritual_kind(uid):return set(self.cards[uid].get('abilities',['S','H']))
        return {self.prop(uid)[0]} if self.fusion_kind(uid) else set()
    def loyal(self,uid):return 'S' in self.tribe_abilities(uid)
    def attack(self,uid):
        c=self.cards[uid];s,r,t=self.prop(uid)
        if t!='monster':return 0
        bonus=5 if 'H' in self.tribe_abilities(uid) else 0
        controller,_=self.locate(uid)
        bonus+=sum(5 for e in c.get('equip',[]) if self.source_live(e) and self.cat(e)!='monster'
                   and (self.cards[e].get('mode')!='shield' or self.turn!=controller))
        return r+bonus
    def bonus(self,i):return sum(1 for e in self.effects if e['kind']=='extra' and e['actor']==i)
    def mirror_history(self,i):
        return [h for h in self.last[1-i] if h['base']!='SA' and (h['success'] or h['base']=='H2')]
    def spell_result(self,frame,success):
        origin=(frame.get('spell_frame') or frame.get('id')) if isinstance(frame,dict) else frame
        if not origin:return
        for records in self.history+self.last:
            for item in records:
                if item.get('frame')==origin:item.update(success=bool(success),result='succeeded' if success else 'failed')
    def blocked(self,i):return any(e['kind']=='blocked' and e['actor']==i for e in self.effects)
    def shielded(self,i):return any(self.source_live(u) and self.base(u) in ('SJ','CJ') and self.cat(u)!='monster' for u in self.own(i,'back'))

    def move(self,uid,i,zone):
        old,where=self.locate(uid);c=self.cards[uid]
        if where:self.players[old][where].remove(uid)
        if where in ('front','back') and (zone not in ('front','back') or zone!=where):
            for eq in list(c.get('equip',[])):self.destroy(eq,nonphysical=False)
            c['equip']=[]
            if where=='back':
                for m in self.cards.values():
                    if uid in m.get('equip',[]):m['equip'].remove(uid)
            if c.get('active'):
                c['active']=False
                self.effects=[e for e in self.effects if e.get('source')!=uid]
            c.pop('borrowed',None)
        if zone=='grave':
            i=c['owner'];c.pop('definition',None);c.pop('restricted',None)
            if c.get('ritual'):zone='exile'
            # Keep paid materials as provenance only; splitting creates fresh virtual units.
            c.pop('fusion',None);c.pop('ritual',None);c.pop('abilities',None)
            c['used']=0;c.pop('no_attack',None)
        if zone=='front':c['used']=0
        self.players[i][zone].append(uid)

    def kill_now(self,uid):
        i,z=self.locate(uid)
        if z is None:return
        # Destruction/negation is never a voluntary release of the domain.
        self.move(uid,self.cards[uid]['owner'],'grave')

    def destroy(self,uid,nonphysical=True):
        i,z=self.locate(uid)
        if z is None:return
        c=self.cards[uid]
        if nonphysical and z=='front' and self.ritual_kind(uid) and not c.get('saved') and self.own(i,'hand'):
            self.ask(i,'儀式體免於破壞：可捨一手牌並放棄一種能力；不選則破壞。',self.options(self.own(i,'hand')),0,1,dict(kind='ritual_save',target=uid))
        else:self.kill_now(uid)

    def pay_hp(self,i,n):
        need(self.players[i]['hp']>n,'支付代價後須至少保留一點血量')
        self.players[i]['hp']-=n
        self.check_hp()
    def check_hp(self):
        dead=[p['hp']<=0 for p in self.players]
        if len(dead)==2 and any(dead):self.winner='draw' if all(dead) else int(dead[0])
        if self.winner is not None:self.stack=[];self.prompt=None;self.operation=None

    def raw_draw(self,i,n):
        p=self.players[i];got=[]
        for _ in range(min(n,len(p['deck']))):
            u=p['deck'].pop();p['hand'].append(u);got.append(u)
            self.cards[u]['lineage']=list(set(self.cards[u].get('lineage',[])+getattr(self,'resolving_lineage',[])))
        if len(got)<n:self.winner=1-i
        return got

    def raw_batch(self,counts):
        failed=[n>len(p['deck']) for p,n in zip(self.players,counts)]
        if all(failed):
            hp=[p['hp'] for p in self.players]
            self.winner='draw' if hp[0]==hp[1] else int(hp[1]>hp[0])
            return []
        events=[]
        for i,n in enumerate(counts):
            if n:
                got=self.raw_draw(i,n)
                if got:events.append(dict(actor=i,cards=got))
        return events

    def push(self,kind,actor,speed=2,**data):
        if self.winner is not None:return None
        # An exclusive hand-off belongs to that quiet window only. A new
        # declaration/effect must not leave older frames locked to its actor.
        for pending in self.stack:pending.pop('response_actor',None)
        f=dict(id=self.uid(),kind=kind,actor=actor,speed=speed,cancelled=False,lineage=list(getattr(self,'resolving_lineage',[])),immediate=bool(getattr(self,'resolving_immediate',False)),**data)
        if kind!='attack':
            params=f.get('params',{});targets=[params.get('target'),params.get('blast'),params.get('enemy_card'),f.get('target'),f.get('blast')]+list(params.get('targets') or [])
            f['target_origins']=[]
            for u in dict.fromkeys(v for v in targets if isinstance(v,str) and v in self.cards):
                owner,zone=self.locate(u)
                if owner is None:continue
                visible=zone=='front' or zone=='back' and self.cards[u].get('active') or owner==actor and f.get('base') in ('H4','D4','CQ') or any(e.get('source')==u for e in self.effects) or any(pending.get('card')==u for pending in self.stack)
                f['target_origins'].append(dict(id=u,owner=owner,zone=zone,index=self.own(owner,zone).index(u)+1,public_label=self.label(u) if visible else None))
        if kind in ('play','attack','summon','arrival','fusion','domain_blast','release_domain') and f.get('card') in self.cards:
            f.setdefault('public_source',describe(self.cards[f['card']]))
            if not hasattr(self,'action_notices'):self.action_notices=[None,None]
            self.action_notices[actor]=copy.deepcopy(f)
        self.stack.append(f)
        if f['immediate'] and any(self.can_respond(j) for j in (0,1)):
            f['immediate']=False
        self.arm();return f
    def arm(self):
        if self.stack:
            self.stack[-1]['deadline']=time.time()+(0 if self.stack[-1].get('immediate') else self.window_seconds)
            self.stack[-1]['passes']=[]

    def effect_references(self,f,viewer):
        refs=[];params=f.get('params',{})
        if f.get('base')=='H2' and params.get('mode') in ('damage_draw','opening_draw'):
            return [dict(kind='effect',frame=None,id=None,base=None,owner=1-f['actor'],zone=None,hidden=False,label='對方下次起手的'+('累傷補抽' if params['mode']=='damage_draw' else '一般抽牌'))]
        material_origins={o['id']:o for o in f.get('material_origins',[])}
        for u in params.get('materials',[]) or f.get('materials',[]):
            if u in self.cards:
                origin=material_origins.get(u)
                if origin and not origin['public'] and viewer!=origin['owner']:continue
                owner,zone=self.locate(u)
                side='' if viewer is None else ('我方 ' if (origin or {}).get('owner',owner)==viewer else '敵方 ')
                refs.append(dict(kind='material',id=u,base=self.base(u),owner=owner,zone=zone,hidden=False,label=side+'素材：'+self.label(u)))
        if params.get('result'):
            refs.append(dict(kind='result',id=None,base=params['result'],owner=f['actor'],zone=None,hidden=False,label='召喚目標：'+params['result']))
        origins=f.get('target_origins')
        if origins is None:
            origins=[]
            for u in dict.fromkeys(x for x in (params.get('target'),params.get('blast'),f.get('target')) if isinstance(x,str) and x in self.cards):
                owner,zone=self.locate(u)
                if owner is not None:origins.append(dict(id=u,owner=owner,zone=zone,index=self.own(owner,zone).index(u)+1,public_label=self.label(u) if zone=='front' or zone=='back' and self.cards[u].get('active') else None))
        for origin in origins:
            u=origin['id'];owner=origin['owner'];zone=origin['zone']
            side=self.players[owner]['name'] if viewer is None else '我方' if owner==viewer else '敵方'
            known=bool(origin.get('public_label')) or owner==viewer or bool(getattr(self,'puzzle_open',False)) or self.revealed and zone=='hand'
            label=origin.get('public_label') or (self.label(u) if known else {'hand':'手牌','grave':'輪迴','back':'後場蓋牌'}.get(zone,'牌')+'第 '+str(origin['index'])+' 張')
            refs.append(dict(kind='card',id=u if known or zone in ('front','back') else None,base=self.base(u) if known else None,owner=owner,zone=zone,hidden=not known,label=side+' '+label))
        fid=params.get('frame') or (params.get('event') if not refs else None)
        target=self.frame(fid) if fid else None
        if target:
            side=self.players[target['actor']]['name'] if viewer is None else '己方' if target['actor']==viewer else '對方'
            if target['kind']=='draw':label='抽 '+str(target['count'])+' 張的效果'
            elif target['kind']=='batch_draw':label='雙方抽牌效果'
            elif target['kind']=='added':label='新入手 '+str(len(target['cards']))+' 張的事件'
            elif target['kind']=='entered':
                for u in target['cards']:refs.append(dict(kind='effect',frame=fid,id=u,base=self.base(u),owner=target['actor'],zone='front',hidden=False,label=side+' '+self.label(u)+' 的登場召喚'))
                return refs
            elif target['kind']=='fusion':label='合體召喚 '+str(target.get('params',{}).get('result',''))
            else:label=(self.label(target['card']) if target.get('card') else target['kind'])+('的炸牌效果' if target['kind']=='domain_blast' else '的召喚宣告' if target['kind']=='summon' else '的出場效果' if target['kind']=='arrival' else '的效果')
            refs.append(dict(kind='effect',frame=fid,id=target.get('card'),base=target.get('base'),owner=target['actor'],zone=None,hidden=False,label=side+' '+label))
        if not refs and params.get('target_player') is not None:
            owner=params['target_player'];zone=params.get('target_zone','grave');side=self.players[owner]['name'] if viewer is None else '己方' if owner==viewer else '對方'
            named=params.get('name') if f.get('base') in ('S2','C2','H4','D4') else None
            refs.append(dict(kind='region',id=None,owner=owner,zone=zone,hidden=True,label=side+' '+{'hand':'手牌','grave':'輪迴','back':'後場'}.get(zone,zone)+('（籠統指定：'+str(named)+'）' if named and parse_spec(named) else '（盲指名）')))
        return refs
    def draw_event(self,i,n,reason='抽牌',**data):
        speed=8 if data.get('cost_for') else getattr(self,'resolving_speed',2)
        f=self.push('draw',i,speed,count=n,reason=reason,**data)
        parent=self.frame(data.get('cost_for'))
        if f and parent:f['lineage']=list(parent.get('lineage',[]))
        return f
    def added(self,i,cards,**data):
        if cards:
            event=self.push('added',i,2.5,cards=cards,**data)
            # Opening hands (including damage compensation) create a fresh DJ
            # response window even if the draw was resolved by end_operation.
            if event and data.get('turn_opening'):
                event['immediate']=False;self.arm()

    def options(self,uids):return [dict(value=u,label=self.label(u)) for u in uids]
    def choice_label(self,uid,viewer,known=True):
        owner,zone=self.locate(uid)
        side='我方' if owner==viewer else '敵方'
        if known:return side+' '+self.label(uid)
        index=self.own(owner,zone).index(uid)+1
        return side+' '+{'back':'後場蓋牌','hand':'手牌','grave':'輪迴'}.get(zone,'牌')+' '+str(index)
    def label(self,uid):
        if uid not in self.cards:return str(uid)
        c=describe(self.cards[uid]);return f"{c['suit']}{c['rank']} {c['name']}"+('（虛擬）' if c['virtual'] else '')
    def field_options(self,viewer=None):return [dict(value=u,label=(self.choice_label(u,viewer,z=='front' or self.cards[u].get('active') or i==viewer) if viewer is not None else f"玩家{i+1} · {self.label(u) if z=='front' or self.cards[u].get('active') else '蓋伏牌 '+str(j+1)}")) for i,p in enumerate(self.players) for z in ('front','back') for j,u in enumerate(p[z])]
    def ask(self,i,text,options,minimum,maximum,context):
        options=copy.deepcopy(options)
        for option in options:
            uid=option['value']
            if isinstance(uid,str) and uid in self.cards:
                owner,zone=self.locate(uid)
                known=owner==i or zone=='front' or zone=='back' and self.cards[uid].get('active') or self.revealed or getattr(self,'puzzle_open',False)
                option['label']=self.choice_label(uid,i,known)
        prompt=dict(id=self.uid('q'),actor=i,text=text,options=options,minimum=minimum,maximum=maximum,context=context,immediate=bool(getattr(self,'resolving_immediate',False)))
        if self.prompt:self.prompt.setdefault('after',[]).append(prompt)
        else:self.prompt=prompt

    def emergency_eligible(self,i):
        p=self.players[i]
        return (1<=p['turns']<=3 and not any(self.is_monster(u) for u in p['hand']+p['front']+p['back'])
                and any(self.base(u)=='C8' for u in p['deck']))

    def begin_turn(self,i):
        # A new turn is not part of the previous player's completed operation.
        previous=getattr(self,'resolving_immediate',False)
        self.resolving_immediate=False
        try:self.open_turn(i)
        finally:self.resolving_immediate=previous

    def open_turn(self,i):
        if self.prompt and self.prompt.get('context',{}).get('kind')=='emergency':self.prompt=None
        self.turn=i;p=self.players[i];p['turns']+=1;p['normal']=False;p['mirror']=False
        for u in p['front']:self.cards[u]['used']=0
        self.history[i]=[]
        base_count=1;domain_count=len(self.domains(i));damage=p['damage'];p['damage']=0
        bans=[e for e in self.effects if e.get('actor')==i and e.get('kind') in ('damage_draw_ban','opening_draw_ban')]
        if any(e['kind']=='damage_draw_ban' for e in bans):damage=0
        if any(e['kind']=='opening_draw_ban' for e in bans):base_count=0
        self.effects=[e for e in self.effects if e not in bans]
        # Opening draws happen before any action window. Their added-card event
        # remains interruptible (DJ, recovery, definition, etc.).
        got=self.raw_draw(i,base_count+domain_count+damage)
        self.say(f"{p['name']} 回合起手抽牌：一般 {base_count} 張、域補抽 {domain_count} 張、累傷補抽 {damage} 張")
        if self.winner is None:
            self.announce_turn_start(i)
            if got:self.added(i,got,turn_opening=True,draw_sources=dict(opening=base_count,domain=domain_count,damage=damage))
            else:self.offer_emergency(i)

    def announce_turn_start(self,i,cancelled=False):
        p=self.players[i]
        self.say(f"{p['name']} 的第 {p['turns']} 回合開始（"+('抽牌步驟結束，抽牌效果已被無效' if cancelled else '起手抽牌已完成')+'）')

    def offer_emergency(self,i):
        if self.winner is None and self.turn==i and self.emergency_eligible(i):
            uid=next((u for u in self.players[i]['deck'] if self.base(u)=='C8'),None)
            if uid:self.ask(i,'回合抽牌已完成，手牌與自己場上皆無怪獸：是否展示手牌並取得梅花八（天降奇兵）？',
                [dict(value=uid,label='展示手牌並取得梅花八')],0,1,dict(kind='emergency'))

    def response_cards(self,i):
        from card_controls import controls
        for uid in self.available(i):
            if controls(self,i,uid,play_only=True)['actions'].get('play'):yield uid

    def can_respond(self,i):return next(self.response_cards(i),None) is not None

    def response_signature(self,i,stop=None):
        """Consent expires when the legal choices or public situation change."""
        from card_controls import controls
        probe=copy.copy(self);probe.operation=None;probe.prompt=None
        probe.stack=self.stack[:self.stack.index(stop)+1] if stop is not None else self.stack[:]
        probe.stack=[dict(f) for f in probe.stack]
        if probe.stack:probe.stack[-1].pop('response_actor',None)
        choices=[]
        for uid in probe.available(i):
            menu=controls(probe,i,uid,play_only=True)
            if menu['actions'].get('play'):choices.append((uid,menu['actions']['play'],menu['cost_cards']))
        view=probe.snapshot(i)
        public=[{k:p[k] for k in ('hp','hand_count','front','back','normal','damage')} for p in view['players']]
        raw=json.dumps(dict(choices=choices,players=public,effects=view['effects'],turn=self.turn,round=self.round),sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def completed_response(self,frame,i):
        if i not in frame.get('operation_done',[]):return False
        return frame.get('operation_consents',{}).get(str(i))==self.response_signature(i)

    def close_turn(self,skip_hand=False,next_player=None):
        i=self.turn;p=self.players[i]
        if not skip_hand and len(p['hand'])>6:
            n=len(p['hand'])-6
            self.ask(i,f'回合結束：須捨棄 {n} 張手牌',self.options(p['hand']),n,n,dict(kind='end_discard',next=next_player));return
        self.finish_turn(next_player)

    def finish_turn(self,next_player=None):
        i=self.turn
        self.finish_turn_no_draw(i)
        self.round+=1;self.begin_turn(1-i if next_player is None else next_player)

    def pending_responders(self,top):
        """Players who still hold a live response to this frame: not passed, able to respond, and without a current consent."""
        return [j for j in (0,1) if j not in top.get('passes',[]) and self.can_respond(j) and not self.completed_response(top,j)]

    def timer(self,now=None):
        if self.winner is not None or self.prompt or self.operation or not self.stack:return False
        if (time.time() if now is None else now)<self.stack[-1]['deadline']:return False
        top=self.stack[-1]
        # A frame marked immediate by an earlier consent resolves only while that consent is still current.
        # After the chain above it resolved (for example a counter negating the response to an attack), the
        # timing returns to this frame and reopens for whoever can still respond (2026-11-15 ruling).
        if top.get('immediate') and top.get('response_actor') is None and self.pending_responders(top):
            top['immediate']=False;self.arm();self.version+=1;return True
        f=self.stack.pop()
        if f.get('response_actor') is not None:f['immediate']=True
        self.resolve(f)
        self.arm();self.version+=1
        return True

    def drain_immediate(self):
        # Finish this accepted operation's pending chain, stopping for required choices.
        for _ in range(200):
            if self.winner is not None or self.prompt or self.operation or not self.stack or not self.stack[-1].get('immediate'):break
            top=self.stack[-1]
            top.pop('response_actor',None)
            if self.pending_responders(top):
                top['immediate']=False;top.pop('response_actor',None);self.arm();break
            self.timer()

    def resolve_paused_recovery(self):
        """Resolve only a newly played black-two branch; keep earlier frames held."""
        if not self.operation or 'recovery_stop' not in self.operation:return
        for _ in range(200):
            if self.winner is not None or not self.operation or self.prompt:return
            stop=self.operation['recovery_stop']
            if not self.stack or self.stack[-1]['id']==stop:
                self.operation.pop('recovery_stop',None);return
            if self.stack[-1]['kind']=='added':
                self.operation.pop('recovery_stop',None);return
            frame=self.stack.pop();self.resolve(frame);self.arm()

    def lookup_target(self,actor,a,allowed=None):
        uid=a.get('target')
        if uid:
            need(uid in self.cards,'目標不存在')
            owner,zone=self.locate(uid)
            need(owner is not None,'目標已離開遊戲')
            need(owner==actor or zone in ('front','back') or self.revealed,'隱藏區域不能以內部識別碼指定；請盲指名或盲選')
        else:
            owner=int(a.get('target_player',1-actor));zone=a.get('target_zone','grave')
            need(owner in (0,1) and zone in ('hand','grave','front','back'),'目標區域不合法')
            candidates=list(self.own(owner,zone))
            if a.get('blind'):
                uid=self.rng.choice(candidates) if candidates else None
            elif a.get('name'):
                aliases={'紅五':('H5','D5'),'攻守兼備':('H5','D5'),'黑四':('S4','C4'),'惑心之術':('S4','C4'),'黑二':('S2','C2'),'秘術復蘇':('S2','C2'),'黑三':('S3','C3'),'黑J':('SJ','CJ'),'光輝屏障':('SJ','CJ')}
                aliases['紅K']=aliases['奇策封鎖']=('HK','DK')
                pair=next((codes for codes in aliases.values() if a['name'] in codes),aliases.get(a['name'],(a['name'],)))
                uid=next((u for u in candidates if self.base(u) in pair or self.label(u)==a['name']),None)
            else:return None,owner,zone
        if uid and allowed:need(allowed(uid),'目標牌種不符')
        return uid,owner,zone

    def validate_speed(self,i,speed,base,action,category):
        if category=='spell':
            need(i==self.turn,'普通卷軸只能己方回合發動')
            # An attack remains a battle timing window while faster responses
            # and their draw/added events are above it, even after cancellation.
            need(not any(f['kind']=='attack' for f in self.stack),'攻擊宣告與戰鬥結算期間不可發動普通卷軸；請等待攻擊完成')
            summoning=any(f['kind'] in ('summon','fusion','entered') or f['kind']=='arrival' and (f.get('params',{}).get('fusion') or f.get('params',{}).get('ritual')) for f in self.stack)
            need(not summoning,'召喚與登場結算期間不可發動普通卷軸；請等待召喚完成')
        if self.stack:
            top=self.stack[-1]
            need(top.get('response_actor',i)==i,'請等候對方完成操作或反應窗口')
            # HQ activation has an explicit any-time exception, including cost draws
            # and spells defined as special. Releasing an active HQ keeps normal speed.
            special=base=='H2' or base in ('HK','DK') and top.get('base') in ('HK','DK') or base=='DJ' and top['kind']=='added' or base=='HJ' and top['kind']=='attack' or base=='DQ' and top['kind']=='entered' or base=='HQ' and action=='play'
            # Ordinary same-speed actions wait until the first finishes; turn player's declaration has priority.
            same_turn_priority=speed==top['speed'] and i==self.turn and top['actor']!=i
            need(special or speed>top['speed'] or same_turn_priority,'速度不足以插入；須等目前效果結算。')
        if action in ('summon','set','attack','end'):need(i==self.turn and not self.stack,'此動作須在己方可自由行動時進行')

    def submit(self,i,a):
        need(self.started and len(self.players)==2,'等待另一位玩家')
        need(self.winner is None,'對局已結束')
        need(isinstance(a,dict),'無效操作格式')
        kind=a.get('type')
        if kind=='start_operation':
            need(self.operation is None,'已有玩家正在操作')
            need(self.stack and self.prompt is None,'只能在插入等待窗口開始操作')
            need(not self.stack[-1].get('immediate'),'目前正在結算')
            need(self.can_respond(i),'目前沒有符合發動時機的牌可操作')
            self.operation=dict(actor=i,frame=self.stack[-1]['id'],remaining=max(0,self.stack[-1]['deadline']-time.time()))
            self.say(f"{self.players[i]['name']} 開始操作，倒數暫停")
            self.version+=1;return
        if kind=='end_operation':
            need(self.operation and self.operation['actor']==i,'只有開始操作的玩家能結束操作')
            self.operation=None
            for pending in self.stack:
                pending['immediate']=True;pending.pop('response_actor',None)
                done=pending.setdefault('operation_done',[])
                if i not in done:done.append(i)
            for pending in self.stack:
                pending.setdefault('operation_consents',{})[str(i)]=self.response_signature(i,pending)
            if self.stack and self.can_respond(1-i) and not self.completed_response(self.stack[-1],1-i):
                self.stack[-1]['immediate']=False;self.stack[-1]['response_actor']=1-i
            if self.prompt:
                self.prompt['immediate']=True
                for follow in self.prompt.get('after',[]):follow['immediate']=True
            self.arm()
            self.say(f"{self.players[i]['name']} 操作結束"+('，交由對方反應' if self.stack and self.stack[-1].get('response_actor') is not None else '，繼續結算'))
            self.drain_immediate()
            self.version+=1;return
        if kind=='choose':
            immediate=bool(self.prompt and self.prompt.get('immediate'))
            self.resolving_immediate=immediate
            try:self.choose(i,a)
            finally:self.resolving_immediate=False
            self.resolve_paused_recovery();self.drain_immediate();self.version+=1;return
        need(self.operation is None or self.operation['actor']==i,'對方正在操作，請等候操作結束')
        need(self.prompt is None,'請先完成待選擇事項')
        p=self.players[i]
        if kind=='pass':
            need(self.stack,'目前沒有插入窗口')
            top=self.stack[-1]
            if i not in top['passes']:top['passes'].append(i)
            if all(j in top['passes'] or self.completed_response(top,j) for j in (0,1)):
                top['immediate']=True;top['deadline']=time.time();self.drain_immediate()
            self.version+=1;return
        if kind=='play':
            paused_recovery=bool(self.operation and self.cards.get(a.get('card'),{}).get('base') in ('S2','C2'))
            stop=self.stack[-1]['id'] if self.stack else None
            self.prepare_play(i,a)
            if paused_recovery and self.operation:
                self.operation['recovery_stop']=stop;self.resolve_paused_recovery()
        elif kind=='summon':
            self.validate_speed(i,1,'',kind,'monster')
            uid=a.get('card');need(uid in p['hand'] and self.is_monster(uid),'請選手牌戰靈')
            need(not self.cards[uid].get('restricted') and not self.cards[uid].get('definition',{}).get('hand_origin'),'此定義手牌只能以快於普通卷軸之方式使用')
            eligible_special=len(p['hand'])==1 and self.rank(uid)>=9
            mode=a.get('mode','special' if eligible_special else 'normal')
            need(mode in ('normal','special'),'請選通常召喚或特殊召喚')
            special=mode=='special';need(not special or eligible_special,'單張特殊召喚須手牌僅剩一張九／十')
            need(special or not p['normal'],'本回合通常召喚已使用')
            sacrifices=a.get('materials',[]);n=0 if special or self.rank(uid)<=8 else self.rank(uid)-8
            self.valid_list(sacrifices,p['front'],n,n)
            need(len(p['front'])-n<3,'前場已滿')
            domain_blocked=self.locked(i,uid)
            normal_before=p['normal']
            if not domain_blocked:
                for sacrifice in sacrifices:self.move(sacrifice,self.cards[sacrifice]['owner'],'grave')
                self.move(uid,i,'staging')
                if not special:p['normal']=True
            self.push('summon',i,1,card=uid,materials=sacrifices,special=special,paid=not domain_blocked,normal_before=normal_before)
        elif kind=='set':
            self.validate_speed(i,0,'',kind,'monster');uid=a.get('card')
            need(uid in p['hand'] and not self.is_monster(uid),'只能蓋伏手牌卷軸、機關')
            need(not self.cards[uid].get('restricted') and not self.cards[uid].get('definition',{}).get('hand_origin'),'此定義手牌不可蓋伏')
            need(len(p['back'])<5,'後場已滿')
            self.move(uid,i,'back');self.cards[uid].update(ready=False,active=False)
            self.say(f"{p['name']} 蓋伏一張牌")
        elif kind=='attack':self.prepare_attack(i,a)
        elif kind=='end':
            self.validate_speed(i,3,'',kind,'monster');self.push('end',i,3)
        elif kind=='discard_equip':
            if a.get('mode')=='copy':
                uid=a.get('card');need(not any(f.get('card')==uid for f in self.stack),'已發動等待結算的虛擬卷軸不可放棄')
                need(uid in p['hand']+p['back'] and self.cards[uid].get('copy'),'只能放棄自己持有的鏡像虛擬卷軸')
                # A virtual scroll may be given up at any time during the turn it was obtained, even after it was
                # activated and stays on the back row (2026-11-15 ruling); later turns keep it.
                if self.source_live(uid):need(i==self.turn and self.cards[uid].get('copy_until')==self.round,'已發動的虛擬卷軸只能在取得它的那個回合放棄')
                self.move(uid,self.cards[uid]['owner'],'exile');self.say('放棄鏡像虛擬卷軸：'+self.label(uid));self.version+=1;return
            uid=a.get('card');need(uid in p['back'] and self.source_live(uid),'請選已發動裝備')
            c=self.cards[uid];need(c.get('mode')=='spear' and c.get('attacked'),'矛攻擊後才可捨棄')
            self.destroy(uid)
        elif kind=='release_domain':
            uid=a.get('card');need(uid in p['back'] and self.source_live(uid) and self.base(uid)=='HQ','請選己方域')
            target=a.get('blast')
            if target:
                need(target!=uid and self.locate(target)[1] in ('front','back'),'請選離場後仍在場上的炸牌目標')
                need(p['hp']>1,'域炸後須保留一血')
            self.validate_speed(i,6,'HQ','release_domain','trap')
            self.push('release_domain',i,6,card=uid,blast=target,release_chosen='blast' in a)
        elif kind=='revert':
            uid=a.get('card');need(uid in p['hand'] and self.cards[uid].get('definition',{}).get('portable'),'僅從輪迴帶出的定義牌可自行還原')
            self.cards[uid].pop('definition',None)
        elif kind=='restore_materials':raise RuleError('請使用合體解除')
        else:raise RuleError('未知操作')
        self.version+=1

    def valid_list(self,values,allowed,minimum,maximum):
        need(isinstance(values,list) and len(set(values))==len(values),'請勿重複選牌')
        need(minimum<=len(values)<=maximum and all(u in allowed for u in values),'選取數量或牌的位置不符')

    def discard_cost(self,i,values,n,source=None):
        self.valid_list(values,[u for u in self.own(i,'hand') if u!=source],n,n)
        for u in values:self.move(u,i,'grave')

    def prepare_attack(self,i,a):
        self.validate_speed(i,0,'','attack','monster');p=self.players[i];enemy=1-i
        need(self.round>0,'先攻首回合不可攻擊')
        need(not self.blocked(i) and not self.shielded(enemy),'目前有禁攻效果')
        uid=a.get('card');need(uid in p['front'],'請選己方戰靈')
        c=self.cards[uid]
        need(self.is_monster(uid) and not blank_ten(c) and not self.locked(i,uid) and c.get('no_attack')!=self.round,'此戰靈目前不可攻擊')
        need(c['used']<1+self.bonus(i),'攻擊權已耗盡')
        targets=list(self.own(enemy,'front')) if any(e['kind']=='sweep' and e['target']==uid for e in self.effects) else ([a['target']] if a.get('target') else [])
        if self.own(enemy,'front'):
            need(targets and all(u in self.own(enemy,'front') and self.attack(uid)>=self.attack(u) for u in targets),'不可越過前場直攻，亦不可下打上')
        else:need(not targets,'對手前場為空，請直接攻擊')
        self.push('attack',i,0,card=uid,targets=targets,power=self.attack(uid),target_power={u:self.attack(u) for u in targets})
        self.say(f"{p['name']} 宣告以 {self.label(uid)} 攻擊 → "+('、'.join(self.label(u) for u in targets) if targets else self.players[enemy]['name']+'（直接攻擊）'))

    def prepare_play(self,i,a,validate_only=False):
        p=self.players[i];enemy=1-i;uid=a.get('card')
        need(uid in self.cards,'請選擇要發動的牌')
        owner,zone=self.locate(uid);need(owner==i and zone in ('hand','back','front'),'只能使用自己手牌或場上牌')
        need(not any(f['kind']=='play' and f.get('card')==uid for f in self.stack),'此牌正在等待結算，不能重複發動')
        base=self.base(uid);category=self.cat(uid);speed=SPEED[category]
        if zone=='hand' and (self.cards[uid].get('restricted') or self.cards[uid].get('definition',{}).get('hand_origin')):
            need(speed>SPEED['spell'],'被定義手牌只能以快於普通卷軸的方式使用')
        need(base in NAMES or a.get('mode')=='builtin','此牌沒有可發動的文字效果')
        is_effect=base in ('C6','C8') and category=='monster' or a.get('mode')=='builtin'
        if is_effect:speed=4
        printed_base=base
        declared_source=describe(self.cards[uid])
        # A defined monster's inherited tribe effect is independent of the
        # scroll printed on it, including that scroll's costs and targets.
        if a.get('mode')=='builtin':base='builtin'
        need(category!='monster' or is_effect,'此戰靈沒有可主動發動的效果')
        self.validate_speed(i,speed,base,'play',category if not is_effect else 'monster')
        competing_definition=self.stack[-1]['id'] if base=='CQ' and self.stack and self.stack[-1].get('base')=='CQ' and self.stack[-1]['actor']!=i and i==self.turn else None
        if base=='SA':need(i==self.turn,'鏡像祕術絕不可於對手回合發動')
        if category in ('trap','counter'):
            need(zone=='back' and self.cards[uid].get('ready') and not self.cards[uid].get('active'),'機關須已蓋滿一回合；已發動牌不能重複發動')
        elif zone=='back':need(not self.cards[uid].get('active'),'已發動的留場牌不可重複發動')
        if zone=='hand' and not is_effect:need(len(p['back'])<5,'從手牌發動須一個後場空格')
        lineage=set([uid]+self.cards[uid].get('lineage',[]))
        for cost_uid in a.get('cost',[]):
            if cost_uid in self.cards:lineage.update([cost_uid]+self.cards[cost_uid].get('lineage',[]))
        params=copy.deepcopy(a);params.pop('type',None);params.pop('card',None)
        costs=a.get('cost',[]);mode=a.get('mode','');target=a.get('target')
        # Validate all choices before committing any cost.
        if base in ('S2','C2','DJ'):self.valid_list(costs,[u for u in p['hand'] if u!=uid],2,2)
        if base in ('HA','C5') or mode=='builtin':self.valid_list(costs,[u for u in p['hand'] if u!=uid],1,1)
        hp_cost=2 if base in ('H2','S5','SK') or base=='CQ' and a.get('payment','hand')=='hp' else 1 if base in ('S4','C4','DQ','HK','DK') else 0
        if hp_cost:need(p['hp']>hp_cost,'支付代價後須至少保留一點血量')
        if base in ('SQ','CK'):need(self.round>0,'先攻首回合禁用此牌')
        if base in ('SQ','CK'):
            need(len(p['hand'])-(uid in p['hand'])+len(self.own(enemy,'hand'))>0,'雙方沒有可處理的手牌，不能空開')
        if base=='CA':need(len(p['hand'])-(uid in p['hand'])<3 and len(self.own(enemy,'hand'))<4,'須己手少於三且敵手少於四')
        if base=='DA':
            selected=a.get('materials',[]);self.valid_list(selected,p['front']+p['back'],2,len(p['front'])+len(p['back']))
            need(len(selected)%2==0 and uid not in selected,'須選偶數張其他己方場上牌')
        if base=='SA':need(not p['mirror'] and self.mirror_history(i),'鏡像無可複製卷軸（黑桃A不計）或本回合已成功')
        if base in ('H5','D5'):
            need(target in p['front'],'裝備須指定己方戰靈')
            need(a.get('mode','spear') in ('spear','shield'),'裝備形式須為矛或盾')
        if base in ('SJ','CJ'):
            need(not any(u!=uid and self.source_live(u) and self.base(u) in ('SJ','CJ') and self.cards[u].get('activated_round')==self.round for u in p['back']),'光封刷新至少須隔一回合')
            need(not any(f.get('actor')==i and f.get('base') in ('SJ','CJ') and not f.get('cancelled') for f in self.stack),'不能同時發動兩張光封')
        if base=='C5' or mode=='builtin':
            if mode=='builtin':target=uid;params['target']=uid;need(self.loyal(uid),'此戰靈無內建震盪')
            need(not self.blocked(i) and not self.shielded(enemy),'目前有禁攻／黑J屏障，震盪不能空開')
            need(target in p['front'] and self.own(enemy,'front') and self.attack(target)>max(self.attack(u) for u in self.own(enemy,'front')),'震盪須己方戰靈攻擊力高於敵全場，敵場不可空')
        if base in ('S4','C4'):
            need(target in self.own(enemy,'front'),'請選敵方戰靈');need(len(p['front'])<3,'前場已滿')
            need(not self.loyal(target),'敵黑桃合體戰靈具絕對忠誠')
            need(not self.locked(i,target),'對方的域已生效，惑心九／十不能空開')
        if base in ('S2','C2','H4','D4'):
            target,who,where=self.lookup_target(i,a)
            need(where=='grave','須指定輪迴')
            params.update(target=target,target_player=who,target_zone=where)
            if who==i and base in ('H4','D4'):need(any(self.is_monster(u) for u in p['grave']),'己方輪迴沒有戰靈，不能空開')
            if who!=i:need(bool(self.own(who,'grave')),'對方輪迴為空，不能空開')
            if target:need(self.is_monster(target) if base in ('H4','D4') else self.cat(target) not in ('monster','trap','counter'),'回收目標牌種不符')
            if base=='H4':need(len(p['front'])<3,'前場已滿')
        if base in ('S3','C3'):
            if mode=='split':
                if a.get('frame'):
                    f=self.frame(a['frame']);need(f and f['kind']=='fusion','須指定合體召喚')
                else:need(target in self.own(0,'front')+self.own(1,'front') and self.fusion_kind(target),'須指定場上合體戰靈或經定義之九十')
            else:
                result=a.get('result');need(result in ('S9','S10','H9','H10'),'請選備用區合體目標')
                selected=a.get('materials',[]);n=2 if result[1:]=='9' else 3
                self.valid_list(selected,p['hand']+p['front'],n,n)
                need(any(u in p['front'] for u in selected),'至少一素材須在己方場上')
                need(all(self.is_monster(u) and self.prop(u)[0]==result[0] and self.rank(u) in ((6,7,8) if n==2 else (6,7,8,9)) for u in selected),'合體素材種族或點數不符')
                need(n==2 or len(set(self.rank(u) for u in selected))==3,'合體十素材點數須互不相同')
                need(len(p['front'])-sum(u in p['front'] for u in selected)<3,'前場已滿')
                params['result']=result
                if result.endswith('10'):need(a.get('arrival','front') in ('front','back','hand'),'請選合體十出場效果')
                if self.round==0:need(a.get('arrival')!='hand','先攻首回合不能令對手失去手牌')
        if base=='D2':
            if mode=='ritual':
                selected=a.get('materials',[]);self.valid_list(selected,p['front'],3,3)
                need(all(self.prop(u)[0]=='D' and self.rank(u) in (6,7,8,9) for u in selected),'儀式須三隻方塊六至九')
                need(any(self.base(u)=='D10' for u in p['reserve']),'備用區無方塊十')
            elif mode=='deck':need(a.get('result') in ('D6','D7','D8') and any(self.base(u)==a['result'] for u in p['deck']) and len(p['front'])<3,'典籍無指定戰靈或格位不足')
            else:
                selected=a.get('materials',[]);self.valid_list(selected,[u for u in p['hand'] if self.is_monster(u) and self.prop(u)[0]=='D'],1,3-len(p['front']))
        if base=='C6':need(i!=self.turn and zone=='hand','偃息旗鼓須在敵回合自手牌捨棄')
        if base=='C8':raise RuleError('天降奇兵於回合開始符合條件時自動提供選擇')
        if base=='HJ':need(self.stack and self.stack[-1]['kind']=='attack' and self.stack[-1]['actor']==enemy,'聖光反噬僅限敵攻擊宣告')
        if base=='DJ':
            f=self.frame(a.get('event')) if a.get('event') else next((f for f in reversed(self.stack) if f['kind']=='added' and f['actor']==enemy),None)
            if f:need(f['kind']=='added' and f['actor']==enemy,'須指定對手新入手事件')
            need(f,'目前無敵方新加入手牌事件');params['event']=f['id']
        if base=='DQ':
            f=next((f for f in reversed(self.stack) if f['kind']=='entered' and f['actor']==enemy),None)
            need(f and p['front'],'須己有戰靈且敵方新戰靈登場')
            eligible=[u for u in f['cards'] if u in self.own(enemy,'front') and not self.loyal(u)]
            victim=a.get('new_monster') or (eligible[0] if eligible else f['cards'][0])
            need(victim in f['cards'] and victim in self.own(enemy,'front'),'請選該次新登場的敵方怪獸')
            need(not self.loyal(victim),'敵黑桃合體免疫棺')
            need(any(self.base(u)==a.get('result') and self.rank(u) in (9,10) for u in p['deck']),'典籍無指定九十')
            target=a.get('sacrifice') or target
            if not target:
                self.ask(i,'復棺：選擇一隻己方怪獸作祭品',self.options(p['front']),1,1,
                         dict(kind='coffin_sacrifice',action=copy.deepcopy(a)))
                return
            need(target in p['front'],'請選己方場上的一隻怪獸作祭品')
            params.update(target=target,event=f['id'],enemy_card=victim)
        if base in ('H2','HK','DK'):
            # An explicit persistent-effect target must not fall back to an
            # unrelated pending attack (or to a stale frame field).
            f=None if target else self.frame(a['frame']) if a.get('frame') else (self.stack[-1] if self.stack else None)
            if target:params.pop('frame',None)
            if base=='H2' and mode in ('damage_draw','opening_draw'):
                need(i==self.turn and not self.stack,'須在己方回合結束前宣言下次起手抽牌無效')
                need(mode!='damage_draw' or self.players[enemy]['damage']>0,'對方目前沒有累傷補抽，不能空開')
                need(not any(e.get('kind')==mode+'_ban' and e.get('actor')==enemy for e in self.effects),'已宣言禁止該次抽牌')
                params.update(target=None,target_player=enemy,frame=None)
            elif f:
                need(f['kind'] not in ('end','added','defined_cleanup'),'請指定可無效的效果；新入手事件請改指定原抽牌效果')
                if base!='H2':need(f.get('base')!='H2' and f.get('category') in ('spell','upper','special','trap','counter') and (f.get('speed')<8 or f.get('base') in ('HK','DK')),'封不能無效宣、特級瞬發或非卷軸機關')
                params['frame']=f['id']
            else:
                need(target in self.cards,'請選要事後無效的持續牌或合體戰靈')
                if base=='H2':need(self.locate(target)[1] in ('front','back') or any(e.get('source')==target for e in self.effects),'請指定任一方場上牌或仍存在的效果來源')
                else:need(self.source_live(target) and self.base(target)!='H2','封只能指定已發動且仍在場的卷軸／機關')
        if base=='CQ':
            if a.get('suit'):need(not named_nonmonster(a.get('name')),'卷軸與機關只能改屬性，不能改種族（花色）')
            target,who,where=self.lookup_target(i,a)
            need(target or self.own(who,where),'目標區域無牌')
            params.update(target=target,target_player=who,target_zone=where)
            concealed=who!=i and (where=='hand' and not self.revealed or where=='grave' or where=='back' and target and not self.cards[target].get('active')) and not getattr(self,'puzzle_open',False)
            if concealed or not target:
                need(bool(a.get('suit'))!=bool(a.get('category')),'定義每次只能選擇改變花色或屬性其中一項')
                need(not a.get('suit') or a['suit'] in 'SHCD','定義花色不合法')
                need(not a.get('category') or a['category'] in SPEED,'定義屬性不合法')
                if where=='back':
                    need(not a.get('suit'),'卷軸與機關只能改屬性，不能改種族（花色）')
                    need(a.get('category')!='monster','敵場後場不可改為戰靈')
            elif target:self.validate_definition(i,target,a)
            if a.get('payment','hand')=='hand':
                params['protected']=target if who==i and where=='hand' else None
        if base=='HQ' and a.get('blast'):
            need(p['hp']>1,'域炸後須保留一血');need(self.locate(a['blast'])[1] in ('front','back'),'域只能破壞場上牌')
            need(not any(f.get('card')==a['blast'] for f in self.stack),'域炸不可指定正在發動的牌')
        if base=='HA':need(a.get('heal',i) in (0,1),'回血對象不合法')
        if base=='DA':need(a.get('heal',i) in (0,1),'回血對象不合法')
        if validate_only:return
        # Ritual blocked by domain: no other costs or optional draw apply.
        ritual_block=base=='D2' and mode=='ritual' and bool(self.domains(i))
        material_origins=[]
        if base=='DA':
            for u in a['materials']:
                controller,z=self.locate(u)
                material_origins.append(dict(id=u,owner=controller,zone=z,public=z=='front' or bool(self.cards[u].get('active'))))
        if not ritual_block:
            if hp_cost:self.pay_hp(i,hp_cost)
            if self.winner is not None:
                self.move(uid,self.cards[uid]['owner'],'grave');return
            if base in ('S2','C2','DJ'):self.discard_cost(i,costs,2,uid)
            if base in ('HA','C5') or mode=='builtin':self.discard_cost(i,costs,1,uid)
            if base=='CQ' and a.get('payment','hand')=='hand':
                for u in list(p['hand']):
                    if u not in (uid,params.get('protected')):
                        lineage.update([u]+self.cards[u].get('lineage',[]));self.move(u,i,'grave')
            if base=='DA':
                for u in a['materials']:self.destroy(u)
        if is_effect and mode=='builtin':pass
        elif base=='C6':self.move(uid,i,'grave')
        elif base in ('HQ','SJ','CJ','H5','D5') and category!='monster':
            self.move(uid,i,'back');self.cards[uid].update(active=False,ready=True)
            if base=='HQ':
                self.cards[uid].pop('negated',None);self.cards[uid].pop('suppress_exit',None)
        else:self.move(uid,self.cards[uid]['owner'],'grave')
        f=self.push('play',i,speed,card=uid,base=printed_base,category=category,params=params,ritual_block=ritual_block,public_source=declared_source,material_origins=material_origins)
        if not f:return
        f['lineage']=list(lineage)
        for pending in self.stack:
            if pending['kind']=='end':
                pending['cancelled']=True
                self.say('結束回合宣告受到插入，結算後可重新決定是否結束回合')
        references=self.effect_references(f,None)
        self.say(f"{p['name']} 發動 {self.label(uid)}"+(' → '+'、'.join(r['label'] for r in references) if references else ''))
        if category!='monster' and natural(base) not in ('monster','trap','counter'):self.history[i].append(dict(base=base,success=False,result='pending',frame=f['id']))
        if base in ('S4','C4') or base=='HQ':
            self.draw_event(enemy,2,'發動代價',cost_for=f['id'])
        if base=='DA' and len(a['materials'])>=4:self.draw_event(enemy,len(a['materials'])//2,'獻祭代價',cost_for=f['id'])
        if base=='D2' and mode=='ritual' and not ritual_block:
            self.ask(enemy,'儀式代價：自行選擇抽牌張數（0–5）',[dict(value=str(n),label=f'抽 {n} 張') for n in range(6)],1,1,dict(kind='ritual_draw',frame=f['id']))
        if competing_definition:
            self.ask(i,'雙定義協定：是否同意對手先發動？（雙方已宣告，必須發動）',[dict(value='agree',label='同意：對手先定義，我方後定義'),dict(value='oppose',label='反對：我方先告知目標，對手可更換目標')],1,1,dict(kind='double_definition',first=competing_definition,second=f['id']))

    def validate_definition(self,i,uid,a):
        c=self.cards[uid];owner,zone=self.locate(uid);s,r,cat=self.prop(uid)
        ns=a.get('suit') or s;nc=a.get('category') or cat
        need(ns in 'SHCD' and nc in SPEED,'定義花色或屬性不合法')
        need((ns!=s)!=(nc!=cat),'定義每次只能改變花色或屬性其中一項，且不可空開')
        need(not c.get('definition'),'定義效力未消失前不可再定義，己方與對方皆不可疊加')
        if owner!=i and zone=='front':need(nc==cat,'敵場戰靈僅可改種族')
        if owner!=i and zone=='front':need(not self.loyal(uid),'敵方黑桃合體／儀式黑桃能力免疫定義')
        if owner!=i and zone=='back':need(nc!='monster','敵場後場不可改為戰靈')
        if natural(c['base'])!='monster':need(ns==s,'卷軸與機關只能改屬性，不能改種族（花色）')
        if zone in ('front','back'):
            dest='front' if nc=='monster' else 'back'
            if dest!=zone:need(len(self.own(owner,dest))<(3 if dest=='front' else 5),'定義轉區格位不足')
        if zone in ('front','back'):need(not any(f.get('card')==uid for f in self.stack),'不能以正在發動的牌為定義對象')

    def frame(self,uid):return next((f for f in self.stack if f['id']==uid),None)

    def resolve(self,f):
        self.resolving_lineage=list(f.get('lineage',[]))
        self.resolving_immediate=bool(f.get('immediate'))
        self.resolving_speed=f.get('speed',2)
        try:self.resolve_frame(f)
        finally:self.resolving_lineage=[];self.resolving_immediate=False;self.resolving_speed=2

    def resolve_frame(self,f):
        if self.winner is not None:return
        notices=getattr(self,'action_notices',[None,None])
        if notices[f['actor']] and notices[f['actor']]['id']==f['id']:notices[f['actor']]=copy.deepcopy(f)
        if f.get('cancelled'):
            self.spell_result(f,False)
            if f['kind']=='summon' and self.locate(f['card'])[1]=='staging':
                self.move(f['card'],self.cards[f['card']]['owner'],'grave')
            if f.get('card') and self.locate(f['card'])[1]=='back' and not self.cards[f['card']].get('active'):self.destroy(f['card'])
            if f.get('params',{}).get('protected'):
                u=f['params']['protected']
                if self.locate(u)[1]=='hand':self.move(u,self.cards[u]['owner'],'grave')
            self.say('效果已被無效')
            if f['kind']=='draw' and f.get('turn_opening') and self.winner is None:self.announce_turn_start(f['actor'],cancelled=True)
            return
        kind=f['kind'];i=f['actor'];enemy=1-i;p=self.players[i];uid=f.get('card');a=f.get('params',{})
        if kind=='draw':
            got=self.raw_draw(i,f['count']);self.say(f"{p['name']} {f['reason']}：抽 {len(got)} 張")
            if f.get('turn_opening') and self.winner is None:self.announce_turn_start(i)
            if f.get('spell_frame'):self.spell_result(f,len(got)==f['count'])
            self.added(i,got,cost_for=f.get('cost_for'),spell_frame=f.get('spell_frame'),turn_opening=f.get('turn_opening',False) or f['reason'].startswith('回合開始'))
        elif kind=='batch_draw':
            events=self.raw_batch(f['counts'])
            if f.get('spell_frame'):self.spell_result(f,self.winner is None or self.winner==i)
            for event in events:self.added(event['actor'],event['cards'],spell_frame=f.get('spell_frame'))
        elif kind=='added':
            if f.get('turn_opening'):self.offer_emergency(i)
        elif kind=='summon':
            if self.locate(uid)[1] not in ('hand','staging'):return
            if self.locked(i,uid):
                if f.get('paid'):
                    self.move(uid,i,'hand')
                    for sacrifice in f['materials']:
                        if self.locate(sacrifice)[1]=='grave' and len(p['front'])<3:self.move(sacrifice,i,'front')
                    p['normal']=f['normal_before']
                self.say('禁錮之域使召喚無效，祭品與手牌保留');return
            if len(p['front'])>=3:
                self.move(uid,self.cards[uid]['owner'],'grave');return
            self.move(uid,i,'front')
            if not f['special']:p['normal']=True
            self.entered(i,[uid])
        elif kind=='entered':
            if f.get('spell_frame') and not f.get('await_arrival'):
                self.spell_result(f,any(u in p['front'] and not self.locked(i,u) for u in f['cards']))
        elif kind=='attack':self.resolve_attack(f)
        elif kind=='end':self.close_turn()
        elif kind=='continue_end':self.close_turn()
        elif kind=='defined_cleanup':
            if self.locate(uid)[1]=='hand':self.move(uid,self.cards[uid]['owner'],'grave')
        elif kind=='discard_after_draw':
            n=min(f['count'],len(p['hand']))
            if n:self.ask(i,'餽贈取捨：從目前手牌捨棄',self.options(p['hand']),n,n,dict(kind='discard'))
        elif kind=='release_domain':
            voluntary=self.source_live(uid) and not self.cards[uid].get('suppress_exit') and not self.cards[uid].get('negated')
            if voluntary:
                if f.get('release_chosen') or p['hp']<=1:self.release_domain(i,uid,f.get('blast'))
                else:self.ask(i,'域主動離場：選擇炸牌目標，或不炸直接離場',
                              [o for o in self.field_options(i) if o['value']!=uid],0,1,dict(kind='domain_exit',source=uid,voluntary=True))
        elif kind=='domain_entry':
            if self.source_live(uid) and p['hp']>1:
                target=f.get('suggested_blast')
                if target and self.locate(target)[1] in ('front','back'):self.domain_blast(i,uid,target)
                else:self.ask(i,'域已成立：是否支付敵抽二、己棄一血出場炸牌？',self.field_options(i),0,1,dict(kind='domain_enter',source=uid))
        elif kind=='fusion':self.resolve_fusion(f)
        elif kind=='arrival':self.resolve_arrival(f)
        elif kind=='domain_blast':
            target=f['target']
            if self.locate(target)[1] in ('front','back'):
                if self.base(target)=='HQ':self.cards[target]['suppress_exit']=True
                self.destroy(target)
        elif kind=='play':
            result=self.resolve_play(f)
            if result is not None:self.spell_result(f,result)
            a=f.get('params',{})
            if a.get('name') and a.get('target') and a.get('target_player')==1-i and result is not False:
                self.effects.append(dict(id=self.uid(),kind='grave_reveal',actor=i,target_player=1-i,expires=time.time()+15,until=None))
                self.say('盲指名命中，可查看對方輪迴十五秒')
        self.check_hp()

    def entered(self,i,uids,arrival=None,spell_frame=None):
        live=[u for u in uids if u in self.own(i,'front')]
        if arrival and live:self.push('arrival',i,4,card=live[0],params=arrival,spell_frame=spell_frame)
        if live:
            event=self.push('entered',i,1,cards=live,spell_frame=spell_frame,await_arrival=bool(arrival))
            if event:event['immediate']=False;self.arm()
        elif spell_frame:self.spell_result(spell_frame,False)

    def resolve_attack(self,f):
        i=f['actor'];uid=f['card'];enemy=1-i;c=self.cards[uid]
        if uid not in self.own(i,'front') or self.blocked(i) or self.shielded(enemy) or self.locked(i,uid):return
        # A declared direct attack is also interrupted when a monster appears on the enemy front (for example a
        # scroll defined into a blank ten): the attacker keeps the attack right and may pick a target.
        changed=self.attack(uid)!=f['power'] or any(u not in self.own(enemy,'front') or self.attack(u)!=power for u,power in f['target_power'].items()) or (not f['targets'] and bool(self.own(enemy,'front')))
        if changed:
            self.say('戰鬥中止：場面或攻擊力變動，不消耗攻擊權，可重新選擇目標');return
        c['used']+=1
        for eq in c['equip']:self.cards[eq]['attacked']=True
        if f['targets']:
            for t in f['targets']:
                if self.attack(uid)>=self.attack(t):self.destroy(t,nonphysical=False)
                if self.attack(uid)==f['target_power'][t]:self.destroy(uid,nonphysical=False)
        elif not self.own(enemy,'front'):
            self.players[enemy]['hp']-=1;self.players[enemy]['damage']+=1
            self.say(f"{self.players[enemy]['name']} 受到 1 點戰鬥傷害")

    def resolve_play(self,f):
        i=f['actor'];enemy=1-i;p=self.players[i];uid=f['card'];base=f['base'];a=f['params'];target=a.get('target');mode=a.get('mode','')
        if mode=='builtin':base='C5'
        if base=='HA':
            self.push('arrival',i,4,params=dict(heal_player=a.get('heal',i),heal=1),spell_frame=f['id'])
            self.draw_event(enemy,1,'大地回春代價')
            return None
        elif base=='CA':
            self.push('batch_draw',i,f['speed'],counts=[max(0,4-len(q['hand'])) for q in self.players],spell_frame=f['id']);return None
        elif base=='DA':self.players[a.get('heal',i)]['hp']+=len(a['materials'])//2
        elif base=='H3':self.draw_event(i,2,'慾望之泉',spell_frame=f['id']);return None
        elif base=='D3':
            self.push('discard_after_draw',i,2.5,count=2);self.draw_event(i,3,'餽贈取捨',spell_frame=f['id']);return None
        elif base in ('S2','C2','H4','D4'):return self.resolve_recover(i,base,a,f['id'])
        elif base in ('H5','D5'):
            if target in p['front'] and uid in p['back']:
                equipment_mode=a.get('mode','spear')
                c=self.cards[uid];c.update(active=True,mode=equipment_mode,attacked=False,expires=self.round+(1 if equipment_mode=='shield' else 0))
                self.cards[target]['equip'].append(uid)
            else:return False
        elif base in ('SJ','CJ'):
            if uid in p['back']:
                previous=[u for u in list(p['back']) if u!=uid and self.source_live(u) and self.base(u) in ('SJ','CJ') and self.cat(u)!='monster']
                for old in previous:self.destroy(old)
                self.cards[uid].update(active=True,enemy_turns=2,activated_round=self.round)
                if previous:self.say('光輝屏障刷新：舊屏障進輪迴，重新計算敵方專屬兩回合')
            else:return False
        elif base=='S5':self.effects.append(dict(id=self.uid(),kind='extra',actor=i,source=uid,until=self.round))
        elif base=='C5':
            if target in p['front']:self.effects.append(dict(id=self.uid(),kind='sweep',target=target,source=uid,until=self.round))
            else:return False
        elif base=='C6':self.effects.append(dict(id=self.uid(),kind='blocked',actor=enemy,source=uid,until=self.round))
        elif base=='HJ':
            for u in list(self.own(enemy,'front')):self.destroy(u)
            self.effects.append(dict(id=self.uid(),kind='blocked',actor=enemy,source=uid,until=self.round))
        elif base=='DJ':
            event=self.frame(a['event'])
            if event:
                lineage=set(event['cards'])
                # Propagate resource ancestry through completed recovery/draw actions during this window.
                for record in self.audit:
                    if any(u in lineage for u in record.get('consumed',[])):lineage.update(record.get('produced',[]))
                lineage.update(u for u,c in self.cards.items() if set(c.get('lineage',[]))&lineage)
                for u in self.cards:
                    if u not in lineage:continue
                    owner,z=self.locate(u)
                    if owner==enemy and z=='hand':self.move(u,self.cards[u]['owner'],'grave')
        elif base=='SK':
            self.spell_result(f,True)
            # SK belongs to the new turn it opens. Earlier spells stay in the
            # completed turn; only this successful activation crosses the boundary.
            opening_spell=[copy.deepcopy(h) for h in self.history[i] if h.get('frame')==f['id']]
            # Advance expiry for skipped opponent turn without drawing or a hand-limit check.
            if i!=self.turn:
                self.stack=[]
                self.finish_turn(i)
            else:
                self.finish_skipped_turn(i)
            self.history[i]=opening_spell+self.history[i]
            self.say(f"時女跳過對手回合，直接進入 {p['name']} 的第 {p['turns']} 個專屬回合")
        elif base=='CK':
            counts=[len(q['hand']) for q in self.players]
            for q in self.players:
                for u in list(q['hand']):self.move(u,self.cards[u]['owner'],'grave')
            self.push('batch_draw',i,f['speed'],counts=counts,spell_frame=f['id']);return None
        elif base=='SA':
            if p['mirror']:
                for h in self.history[i]:
                    if h['frame']==f['id']:h['success']=False
                self.say('本回合鏡像已成功一次，後續鏡像不再生效');return False
            if not self.mirror_history(i):self.say('鏡像結算時已無成功卷軸可複製');return False
            p['mirror']=True
            copies=[]
            for h in self.mirror_history(i):
                copy_uid=self.add_card(i,h['base'],virtual=True,copy=True,copy_until=self.round,
                                       lineage=list(getattr(self,'resolving_lineage',[])))
                p['hand'].append(copy_uid);copies.append(copy_uid)
            self.say('鏡像已複製：'+'、'.join(self.label(u) for u in copies)+'；未使用者於回合末消失')
            self.added(i,copies)
        elif base in ('H2','HK','DK'):return self.resolve_negate(i,base,dict(a,_source=uid))
        elif base in ('S4','C4'):
            if target not in self.own(enemy,'front'):
                targets=[u for u in self.own(enemy,'front') if not self.loyal(u)]
                if targets:
                    self.ask(i,'惑心原目標失效，請重新指定',self.options(targets),1,1,dict(kind='steal',actor=i,source=uid,spell_frame=f['id']));return None
                self.say('惑心結算失敗：原目標已離場，沒有可改指定的怪獸');return False
            elif not self.loyal(target):return self.steal(i,target,uid,f['id'])
            else:self.say('惑心結算失敗：目標具有忠誠免疫');return False
        elif base in ('S3','C3'):
            if mode=='split':
                if a.get('frame'):
                    pending=self.frame(a['frame'])
                    if pending and not pending.get('cancelled'):
                        pending['cancelled']=True;self.spell_result(pending,False)
                        self.say('黑三無效待結算合體：召喚尚未成立，素材留在原處');return True
                    self.say('解合體未成立：指定的待結算合體已消失或被無效');return False
                elif target and self.locate(target)[1]=='front' and self.fusion_kind(target):return self.split(target)
                else:self.say('解合體未成立：目標已離場或目前不是合體戰靈');return False
            else:
                # Separate summon event from the spell so the arrival effect has its own response window.
                self.push('fusion',i,1,card=uid,params=a,spell_frame=f['id']);return None
        elif base=='D2':return self.resolve_ritual(i,f)
        elif base=='DQ':
            victim=a['enemy_card']
            result=next((u for u in p['deck'] if self.base(u)==a['result']),None)
            if self.domains(i) and result and self.rank(result)>=9:return False
            if target in p['front'] and victim in self.own(enemy,'front') and result:
                self.move(victim,self.cards[victim]['owner'],'grave');self.move(target,self.cards[target]['owner'],'grave')
                for pending in self.stack:
                    if pending.get('kind')=='arrival' and pending.get('card')==victim:pending['cancelled']=True
                self.move(result,i,'front');self.entered(i,[result])
        elif base=='HQ':
            if uid not in p['back']:return False
            self.cards[uid]['active']=True
            entry=self.push('domain_entry',i,2.5,card=uid,base='HQ',category='trap',suggested_blast=a.get('blast'))
            entry['response_actor']=enemy
            entry['immediate']=not self.can_respond(enemy)
            self.arm()
        elif base=='CQ':return self.resolve_definition(i,uid,a)
        elif base=='SQ':
            self.revealed=True
            if self.own(enemy,'hand'):self.ask(i,'巧取豪奪：先取對手一張手牌',self.options(self.own(enemy,'hand')),1,1,dict(kind='exchange_first',actor=i))
            elif p['hand']:self.ask(enemy,'巧取豪奪：選取對手一張手牌',self.options(p['hand']),1,1,dict(kind='exchange_second',actor=i))
            else:self.revealed=False
        return True

    def resolve_recover(self,i,base,a,spell_frame=None):
        uid=a.get('target');who=a.get('target_player',i)
        if not uid:
            spec=parse_spec(a.get('name')) if a.get('name') and not a.get('blind') else None
            if (a.get('name') and not spec) or a.get('blind'):
                self.say('盲指名未命中，效果無效');return False
            candidates=[u for u in self.own(who,'grave') if self.is_monster(u)==(base in ('H4','D4')) and (base in ('H4','D4') or self.cat(u) not in ('trap','counter'))]
            if spec:
                # A generic request (2026-11-15 ruling): 「八」「黑桃」「攻擊力最高」「上級卷軸」… The grave's holder picks
                # any card matching it; nothing matching means the effect fails like a missed blind call.
                candidates=self.matching(candidates,spec)
                if not candidates:self.say(f'籠統指定「{a["name"]}」：該輪迴沒有符合的牌，效果無效');return False
            if candidates:
                text='籠統喚回：輪迴持有者選一張'+(f'符合「{a["name"]}」的牌' if spec else '')
                self.ask(who,text,self.options(candidates),1,1,dict(kind='recover',actor=i,base=base,spell_frame=spell_frame));return None
            return False
        return self.recover(i,base,uid,spell_frame)

    def matching(self,candidates,spec):
        """Cards among candidates that satisfy a generic request from cards.parse_spec."""
        out=[]
        for u in candidates:
            s,r,cat=self.prop(u)
            if spec.get('rank') and r!=spec['rank']:continue
            if spec.get('suit') and s!=spec['suit']:continue
            if spec.get('category') and cat not in spec['category']:continue
            out.append(u)
        if spec.get('highest') and out:
            top=max(self.attack(u) for u in out);out=[u for u in out if self.attack(u)==top]
        return out

    def recover(self,i,base,uid,spell_frame=None):
        if self.locate(uid)[1]!='grave':return False
        if base=='H4':
            if self.locked(i,uid):
                self.say('禁錮之域使靈魂喚醒九／十無效，目標留在輪迴');return False
            if len(self.own(i,'front'))>=3:return False
            self.move(uid,i,'front');self.entered(i,[uid],spell_frame=spell_frame);return None if spell_frame else True
        else:
            self.move(uid,i,'hand')
            self.cards[uid]['lineage']=list(set(self.cards[uid].get('lineage',[])+getattr(self,'resolving_lineage',[])))
            self.added(i,[uid])
            return True

    def resolve_negate(self,i,base,a):
        if base=='H2' and a.get('mode') in ('damage_draw','opening_draw'):
            self.effects.append(dict(id=self.uid(),kind=a['mode']+'_ban',actor=1-i,source=a.get('_source'),until=None))
            self.say('已宣言：對方下次回合起手的'+('累傷補抽' if a['mode']=='damage_draw' else '一般抽牌')+'無效')
            return True
        target=a.get('target');f=None if target else self.frame(a.get('frame'))
        if f:
            if f.get('cancelled'):return False
            if base=='H2' and f['kind']=='entered':
                for u in list(f['cards']):
                    if self.locate(u)[1]=='front':
                        if self.fusion_kind(u) or self.ritual_kind(u):self.split(u)
                        else:self.move(u,self.cards[u]['owner'],'grave')
                    for pending in self.stack:
                        if pending['kind']=='arrival' and pending.get('card')==u:pending['cancelled']=True
            if base=='H2' and f['kind']=='fusion':f['cancelled']=True
            else:f['cancelled']=True
            self.spell_result(f,False)
            if f.get('base')=='CQ' and f.get('params',{}).get('protected'):
                uid=f['params']['protected']
                if self.locate(uid)[1]=='hand':self.move(uid,self.cards[uid]['owner'],'grave')
            if f.get('kind')=='domain_blast':
                source=f.get('card')
                if self.source_live(source):
                    self.ask(i,'已無效出場炸牌：請選擇域本身的結果',
                             [dict(value='blast_only',label='只無效這次炸牌，域繼續有效'),
                              dict(value='whole_domain',label='連域整張無效並入輪迴（不觸發離場炸牌）')],1,1,
                             dict(kind='domain_negate_all',source=source))
            elif f.get('kind')=='domain_entry' and self.source_live(f.get('card')):
                self.negate_domain(f['card'])
            return True
        elif target:
            if base=='H2' and self.locate(target)[1]=='front' and (self.fusion_kind(target) or self.ritual_kind(target)):return self.split(target)
            else:
                changed=any(effect.get('source')==target for effect in self.effects)
                for effect in list(self.effects):
                    if effect.get('source')==target and effect['kind']=='borrow':
                        u=effect['target'];c=self.cards[u];home=effect['home']
                        if self.locate(u)[1]=='front' and c.get('borrowed'):
                            c.pop('borrowed',None)
                            if len(self.own(home,'front'))<3 and not self.locked(home,u):self.move(u,home,'front')
                            else:self.destroy(u)
                self.effects=[e for e in self.effects if e.get('source')!=target]
                if self.source_live(target) or base=='H2' and self.locate(target)[1] in ('front','back'):
                    changed=True
                    if self.base(target)=='HQ':self.negate_domain(target)
                    else:self.destroy(target)
                if base=='H2':
                    for pending in self.stack:
                        if pending.get('card')==target:
                            pending['cancelled']=True;self.spell_result(pending,False)
                return changed
        return False

    def negate_domain(self,source):
        self.cards[source].update(negated=True,suppress_exit=True)
        for pending in self.stack:
            if pending['kind']=='domain_blast' and pending.get('card')==source:pending['cancelled']=True
        self.destroy(source)

    def resolve_fusion(self,f):
        i=f['actor'];p=self.players[i];a=f['params'];selected=a['materials'];result=a['result']
        if self.domains(i):self.say('域使合體無效，素材保留');self.spell_result(f,False);return
        if any(self.locate(u)[0]!=i or self.locate(u)[1] not in ('hand','front') for u in selected):
            self.say('合體失敗：原素材已移動，不能完成召喚');self.spell_result(f,False);return
        self.ensure_fusion_catalog()
        for u in selected:self.move(u,self.cards[u]['owner'],'grave')
        # The reserve is a reusable catalogue. Each summon has its own identity,
        # including when another copy is still in play or has entered the grave.
        uid=self.add_card(i,result,virtual=True,fusion=True,materials=list(selected))
        self.own(i,'front').append(uid)
        self.entered(i,[uid],dict(fusion=True,arrival=a.get('arrival','front'),targets=a.get('targets',[])),spell_frame=f.get('spell_frame'))

    def resolve_arrival(self,f):
        i=f['actor'];a=f.get('params',{});uid=f.get('card');enemy=1-i
        if a.get('heal'):
            self.players[a['heal_player']]['hp']+=a['heal'];self.spell_result(f,True);return
        if uid not in self.own(i,'front') or self.locked(i,uid):self.spell_result(f,False);return
        self.spell_result(f,True)
        self.players[i]['hp']+=1
        if a.get('ritual'):
            for u in list(self.own(enemy,'front')+self.own(enemy,'back')):self.destroy(u)
        elif a.get('fusion') and self.rank(uid)==10:
            choice=a['arrival']
            if choice=='front':
                for u in list(self.own(enemy,'front')):self.destroy(u)
            elif choice=='hand':
                for u in list(self.own(enemy,'hand')):self.move(u,self.cards[u]['owner'],'grave')
            elif choice=='back':
                targets=[u for u in a.get('targets',[]) if u in self.own(enemy,'back')][:2]
                if targets:
                    for u in targets:self.destroy(u)
                elif self.own(enemy,'back'):self.ask(i,'合體十：選擇破壞敵後場至多兩張',[o for o in self.field_options() if o['value'] in self.own(enemy,'back')],0,min(2,len(self.own(enemy,'back'))),dict(kind='kill'))

    def resolve_ritual(self,i,f):
        p=self.players[i];a=f['params'];mode=a.get('mode')
        if f.get('ritual_block'):return False
        if mode=='ritual':
            selected=a['materials']
            if self.domains(i) or any(u not in p['front'] for u in selected):return False
            uid=next((u for u in p['reserve'] if self.base(u)=='D10'),None)
            if not uid:return False
            for u in selected:self.move(u,self.cards[u]['owner'],'grave')
            self.move(uid,i,'front');self.cards[uid].update(ritual=True,materials=list(selected),abilities=['S','H'],saved=False)
            self.entered(i,[uid],dict(ritual=True),spell_frame=f['id']);return None
        else:
            selected=[next((u for u in p['deck'] if self.base(u)==a['result']),None)] if mode=='deck' else a['materials']
            actual=[]
            for uid in selected:
                if uid and len(p['front'])<3 and not self.locked(i,uid) and self.locate(uid)[1] in ('deck','hand'):
                    self.move(uid,i,'front');self.cards[uid]['no_attack']=self.round;actual.append(uid)
            self.entered(i,actual,spell_frame=f['id']);return None if actual else False

    def split(self,uid):
        i,z=self.locate(uid)
        if z!='front' or not(self.fusion_kind(uid) or self.ritual_kind(uid)):return False
        c=self.cards[uid];s,r,cat=self.prop(uid)
        # A virtual instance can still be an ordinary combine: only an active
        # definition selects the synthetic material recipe.
        defined=bool(c.get('definition'))
        material_suit=s if defined else c['base'][0] if c['base'] in ('S9','S10','H9','H10','D10') else s
        ranks=[6,6] if r==9 else [6,7,8]
        codes=[] if defined else [self.base(u) for u in c.get('materials',[]) if u in self.cards]
        if len(codes)!=len(ranks):codes=[material_suit+str(n) for n in ranks]
        mats=[self.add_card(i,code,virtual=True,split_from=uid) for code in codes]
        for m in mats:self.own(i,'grave').append(m)
        c.pop('definition',None)
        self.move(uid,c['owner'],'grave')
        candidates=[u for u in mats if self.locate(u)[1]=='grave' and not self.locked(i,u)]
        space=3-len(self.own(i,'front'))
        self.say(f'解除合體：本體離場，產生 {len(candidates)} 張全新虛擬素材，場上有 {space} 格；原投入素材保留原處')
        if len(candidates)>space:
            self.ask(i,'解除合體：選擇保留於場上的素材，其餘留輪迴',self.options(candidates),space,space,dict(kind='restore',actor=i))
        else:self.restore(i,candidates)
        return True

    def restore(self,i,uids):
        live=[]
        for u in uids:
            if self.locate(u)[1]=='grave' and len(self.own(i,'front'))<3 and not self.locked(i,u):self.move(u,i,'front');live.append(u)
        self.entered(i,live)

    def steal(self,i,uid,source=None,spell_frame=None):
        old,z=self.locate(uid)
        if z!='front' or old==i or len(self.own(i,'front'))>=3:return False
        if self.domains(i) and self.rank(uid)>=9:
            self.ask(old,'域對惑心：選擇阻止移轉或移轉後被動',[dict(value='block',label='阻止移轉'),dict(value='allow',label='移轉後被動')],1,1,dict(kind='domain_steal',actor=i,target=uid,source=source,spell_frame=spell_frame));return None
        return self.complete_steal(i,uid,source)
    def complete_steal(self,i,uid,source=None):
        old,z=self.locate(uid)
        if z!='front' or old==i or len(self.own(i,'front'))>=3:return False
        self.move(uid,i,'front');self.cards[uid]['borrowed']=dict(until=self.round,**{'from':old})
        self.effects.append(dict(id=self.uid(),kind='borrow',source=source,target=uid,home=old,until=self.round))
        return True

    def resolve_definition(self,i,source,a):
        uid=a.get('target')
        if not uid:self.say('定義盲指名未命中');return False
        try:self.validate_definition(i,uid,a)
        except RuleError:self.say('定義目標已不合法，效果無效');return False
        c=self.cards[uid];owner,zone=self.locate(uid);s,r,cat=self.prop(uid)
        if zone=='back' and c.get('active') and (self.base(uid) in ('SJ','CJ') or c.get('mode')=='shield'):c['expires']=self.round
        c['definition']=dict(suit=a.get('suit') or s,category=a.get('category') or cat,by=i,until=self.round,portable=zone=='grave',hand_origin=zone=='hand')
        self.say(f'定義結果：{self.label(uid)}'+('（白板十：無任何種族能力，定義有效時不可攻擊）' if blank_ten(c) else ''))
        if zone in ('front','back'):
            dest='front' if self.is_monster(uid) else 'back'
            if dest!=zone:
                if dest=='front' and self.locked(owner,uid):c.pop('definition',None);return False
                if zone=='back' and c.get('active'):c['suspended_active']=True
                self.move(uid,owner,dest)
                if dest=='front':c['no_attack']=self.round
        if a.get('protected') and self.locate(uid)[1]=='hand':
            c['restricted']=True
            self.push('defined_cleanup',i,2,card=uid)
        return True

    def release_domain(self,i,source,target=None):
        if not self.source_live(source):return
        self.kill_now(source)
        if target and self.players[i]['hp']>1 and self.locate(target)[1] in ('front','back'):
            self.domain_blast(i,source,target)

    def domain_blast(self,i,source,target):
        need(self.players[i]['hp']>1,'域炸後須保留一血')
        if self.locate(target)[1] not in ('front','back'):return
        self.pay_hp(i,1)
        frame=self.push('domain_blast',i,6,card=source,base='HQ',category='trap',target=target)
        if frame:self.say('域炸牌指定 → '+'、'.join(r['label'] for r in self.effect_references(frame,None)))
        if frame:frame['immediate']=False;self.arm()
        self.draw_event(1-i,2,'域炸代價',cost_for=frame['id'])

    def finish_skipped_turn(self,i):
        # End current turn, then the skipped opponent's expiry, and draw only for the caster.
        self.finish_turn_no_draw(i)
        self.round+=1
        self.finish_turn_no_draw(1-i)
        self.players[1-i]['turns']+=1
        self.round+=1
        self.stack=[]
        self.begin_turn(i)

    def finish_turn_no_draw(self,i):
        self.last[i]=copy.deepcopy(self.history[i])
        self.effects=[e for e in self.effects if e.get('until')!=self.round]
        for uid,c in list(self.cards.items()):
            owner,z=self.locate(uid)
            if owner is None:continue
            if c.get('definition') and c['definition']['until']<=self.round:
                c.pop('definition',None)
                if z in ('front','back') and (self.is_monster(uid)!=(z=='front')):
                    dest='front' if self.is_monster(uid) else 'back'
                    if len(self.own(owner,dest))<(3 if dest=='front' else 5):
                        self.move(uid,owner,dest)
                        if c.pop('suspended_active',False):c['active']=True
                    else:self.destroy(uid)
                owner,z=self.locate(uid)
            if c.get('restricted') and z=='hand':self.move(uid,c['owner'],'grave');owner,z=self.locate(uid)
            if z=='back' and owner==i:c['ready']=True
            if z=='back' and c.get('active'):
                if self.base(uid) in ('H5','D5') and (c.get('mode') or 'spear')=='spear':self.destroy(uid)
                elif c.get('expires') is not None and c['expires']<=self.round:self.destroy(uid)
                elif c.get('enemy_turns') and owner!=i:
                    c['enemy_turns']-=1
                    if not c['enemy_turns']:self.destroy(uid)
            if c.get('borrowed') and c['borrowed']['until']<=self.round and z=='front':
                home=c['borrowed']['from'];c.pop('borrowed')
                if len(self.own(home,'front'))<3 and not self.locked(home,uid):self.move(uid,home,'front')
                else:self.destroy(uid)
            if c.get('copy') and c.get('copy_until',self.round+1)<=self.round and z not in ('front','back'):self.move(uid,c['owner'],'exile')

    def choose(self,i,a):
        q=self.prompt;need(q and q['actor']==i,'目前沒有你的選擇事項')
        need(a.get('prompt')==q['id'],'選擇事項已更新')
        values=a.get('values',[]);self.valid_list(values,[o['value'] for o in q['options']],q['minimum'],q['maximum'])
        self.prompt=None;ctx=q['context'];kind=ctx['kind']
        if kind=='discard':
            for u in values:
                if u in self.own(i,'hand'):self.move(u,self.cards[u]['owner'],'grave')
        elif kind=='end_discard':
            for u in values:self.move(u,self.cards[u]['owner'],'grave')
            self.finish_turn(ctx.get('next'))
        elif kind=='ritual_draw':self.draw_event(i,int(values[0]),'儀式自選抽牌',cost_for=ctx['frame'])
        elif kind=='recover':
            result=self.recover(ctx['actor'],ctx['base'],values[0],ctx.get('spell_frame'))
            if result is not None:self.spell_result(ctx.get('spell_frame'),result)
        elif kind=='coffin_sacrifice':
            action=copy.deepcopy(ctx['action']);action['sacrifice']=values[0]
            self.prepare_play(i,action)
        elif kind=='domain_negate_all':
            source=ctx['source']
            if values and values[0] in ('whole_domain',source) and self.source_live(source):
                self.negate_domain(source)
        elif kind=='restore':self.restore(ctx['actor'],values)
        elif kind=='kill':
            for u in values:self.destroy(u)
        elif kind=='emergency':
            if values:
                need(self.emergency_eligible(i) and values[0] in self.own(i,'deck'),'梅花八須手牌與自己場上皆無怪獸，且仍在前三個專屬回合')
                # The reveal covers the hand and the face-down back row alike (2026-11-15 ruling).
                back=self.own(i,'back')
                self.say(f"{self.players[i]['name']} 展示手牌："+('、'.join(self.label(u) for u in self.own(i,'hand')) or '（無）')+'；後場蓋牌：'+('、'.join(self.label(u) for u in back) if back else '（無）'))
                if not hasattr(self,'action_notices'):self.action_notices=[None,None]
                self.action_notices[i]=dict(id=q['id'],actor=i,kind='emergency',card=values[0],public_source=describe(self.cards[values[0]]),params={},cancelled=False)
                self.move(values[0],i,'hand');self.added(i,values,spell_frame=q['id'])
                self.draw_event(1-i,1,'天降奇兵代價',cost_for=q['id'])
        elif kind=='domain_exit':
            if ctx.get('voluntary'):self.release_domain(i,ctx['source'],values[0] if values else None)
        elif kind=='domain_enter':
            if values and self.source_live(ctx['source']):self.domain_blast(i,ctx['source'],values[0])
        elif kind=='ritual_save':
            if values:
                self.move(values[0],self.cards[values[0]]['owner'],'grave')
                self.ask(i,'選擇放棄一種儀式體能力',[dict(value=s,label='放棄黑桃能力' if s=='S' else '放棄紅心能力') for s in self.cards[ctx['target']].get('abilities',['S','H'])],1,1,dict(kind='ritual_ability',target=ctx['target']))
            else:self.kill_now(ctx['target'])
        elif kind=='ritual_ability':self.cards[ctx['target']].setdefault('abilities',['S','H']).remove(values[0]);self.cards[ctx['target']]['saved']=True
        elif kind=='steal':
            result=self.steal(ctx['actor'],values[0],ctx.get('source'),ctx.get('spell_frame'))
            if result is not None:self.spell_result(ctx.get('spell_frame'),result)
        elif kind=='domain_steal':
            if values[0]=='allow':
                result=self.complete_steal(ctx['actor'],ctx['target'],ctx.get('source'))
            else:result=False
            self.spell_result(ctx.get('spell_frame'),result)
        elif kind=='double_definition':
            first=self.frame(ctx['first']);second=self.frame(ctx['second'])
            if first and second:
                if values[0]=='agree':
                    self.stack.remove(second);self.stack.insert(self.stack.index(first),second)
                else:
                    actor=first['actor'];params=first['params'];options=[]
                    for u in self.cards:
                        who,z=self.locate(u)
                        if z not in ('front','back') and not(who==actor and z in ('hand','grave')):continue
                        try:self.validate_definition(actor,u,params)
                        except RuleError:continue
                        options.append(dict(value=u,label=self.label(u)))
                    if options:self.ask(actor,'雙定義：回合方已宣告目標；你可更換目標，但必須發動。',options,1,1,dict(kind='definition_retarget',frame=first['id']))
        elif kind=='definition_retarget':
            f=self.frame(ctx['frame'])
            if f:
                old=f['params'].get('protected');u=values[0];who,z=self.locate(u)
                if old and old!=u and self.locate(old)[1]=='hand':self.move(old,self.cards[old]['owner'],'grave')
                f['params'].update(target=u,target_player=who,target_zone=z,protected=u if who==f['actor'] and z=='hand' and f['params'].get('payment','hand')=='hand' else None)
        elif kind=='exchange_first':
            actor=ctx['actor'];u=values[0];self.move(u,actor,'hand')
            self.added(actor,[u]);opts=[v for v in self.own(actor,'hand') if v!=u]
            if opts:self.ask(1-actor,'巧取豪奪：選一張，不可取回剛被拿走的牌',self.options(opts),1,1,dict(kind='exchange_second',actor=actor))
            else:self.revealed=False
        elif kind=='exchange_second':
            self.move(values[0],1-ctx['actor'],'hand');self.added(1-ctx['actor'],values);self.revealed=False
        for follow in q.get('after',[]):
            if self.prompt:self.prompt.setdefault('after',[]).append(follow)
            else:self.prompt=follow
        self.arm()

    def available(self,i):
        """Reveal only the holder's potential responses, without disclosing opponents' cards."""
        if not self.started or self.winner is not None or self.prompt:return []
        p=self.players[i];out=[]
        for uid in p['hand']+p['back']+p['front']:
            if any(f['kind']=='play' and f.get('card')==uid for f in self.stack):continue
            cat=self.cat(uid);base=self.base(uid);z=self.locate(uid)[1]
            if base not in NAMES and not(self.is_monster(uid) and self.loyal(uid)):continue
            if cat=='monster' and base not in ('C6','C8') and not self.loyal(uid):continue
            if cat=='monster' and self.loyal(uid):base='builtin'
            if cat in ('trap','counter') and (z!='back' or not self.cards[uid].get('ready') or self.cards[uid].get('active')):continue
            if self.cards[uid].get('active') and z=='back':continue
            speed=4 if cat=='monster' else SPEED[cat]
            try:self.validate_speed(i,speed,base,'play',cat)
            except RuleError:continue
            if base=='SA' and i!=self.turn:continue
            if base=='C6' and (i==self.turn or z!='hand'):continue
            if base=='C8':continue
            hand_cost=2 if base in ('S2','C2','DJ') else 1 if base in ('HA','C5') else 0
            if len([u for u in p['hand'] if u!=uid])<hand_cost:continue
            hp_cost=2 if base in ('H2','S5','SK') else 1 if base in ('S4','C4','DQ','HK','DK') else 0
            if hp_cost and p['hp']<=hp_cost:continue
            if base in ('SQ','CK') and self.round==0:continue
            if base=='SA' and (p['mirror'] or not self.mirror_history(i)):continue
            if base=='CA' and (len(p['hand'])-(uid in p['hand'])>=3 or len(self.own(1-i,'hand'))>=4):continue
            if base in ('H5','D5','C5') and not p['front']:continue
            if (base=='C5' or z=='front' and self.loyal(uid)) and (self.blocked(i) or self.shielded(1-i)):continue
            if base=='C5' and not self.own(1-i,'front'):continue
            if base in ('S4','C4') and (len(p['front'])>=3 or not any(not self.loyal(u) and not self.locked(i,u) for u in self.own(1-i,'front'))):continue
            if base=='DA' and len([u for u in p['front']+p['back'] if u!=uid])<2:continue
            if base in ('H2','HK','DK') and not self.stack and not any(self.source_live(u) or base=='H2' and self.locate(u)[1] in ('front','back') for u in self.cards) and not (base=='H2' and (self.effects or i==self.turn)):continue
            if base=='HJ' and not(self.stack and self.stack[-1]['kind']=='attack' and self.stack[-1]['actor']!=i):continue
            if base=='DJ' and not any(f['kind']=='added' and f['actor']!=i for f in self.stack):continue
            if base=='DQ' and (not p['front'] or not any(f['kind']=='entered' and f['actor']!=i and any(u in self.own(1-i,'front') and not self.loyal(u) for u in f['cards']) for f in self.stack)):continue
            out.append(uid)
        return out

    def snapshot(self,i):
        ps=[]
        for j,p in enumerate(self.players):
            item={k:p[k] for k in ('name','hp','normal','damage','turns')}
            if i==j:item['mirror_used']=p['mirror']
            item.update(deck=len(p['deck']),hand_count=len(p['hand']),grave_count=len(p['grave']),reserve=[dict(o,card=describe(self.cards[o['value']])) for o in self.options(p['reserve'])])
            item['hand']=[describe(self.cards[u]) for u in p['hand']] if i==j or self.revealed else None
            reveal_until=max((e.get('expires',0) for e in self.effects if e['kind']=='grave_reveal' and e.get('actor')==i and e.get('target_player')==j),default=0)
            item['grave']=[describe(self.cards[u]) for u in p['grave']] if i==j or reveal_until>time.time() else None
            item['grave_reveal_until']=reveal_until if reveal_until>time.time() else None
            if self.winner is not None:item['deck_cards']=[describe(self.cards[u]) for u in p['deck']]
            item['front']=[dict(describe(self.cards[u]),attack=self.attack(u),used=self.cards[u]['used'],attacks=1+self.bonus(j),passive=self.locked(j,u),no_attack=blank_ten(self.cards[u]) or self.cards[u].get('no_attack')==self.round,equip=[self.label(e) for e in self.cards[u]['equip']],fusion=self.fusion_kind(u),ritual=self.ritual_kind(u)) for u in p['front']]
            item['back']=[dict(describe(self.cards[u]),ready=self.cards[u].get('ready',False),active=self.cards[u].get('active',False),mode=self.cards[u].get('mode'),attacked=bool(self.cards[u].get('attacked')),negated=bool(self.cards[u].get('negated')),enemy_turns=self.cards[u].get('enemy_turns'),activated_round=self.cards[u].get('activated_round')) if i==j or self.cards[u].get('active') else dict(id=u,hidden=True,ready=self.cards[u].get('ready',False)) for u in p['back']]
            ps.append(item)
        stack=[]
        for f in self.stack:
            label=self.label(f['card']) if f.get('card') else f.get('reason',f['kind'])
            if f['kind']=='added':label=f"新入手 {len(f['cards'])} 張（打落時機）"
            if f['kind']=='entered':label=f"新登場 {len(f['cards'])} 隻（復棺時機）"
            references=self.effect_references(f,i) if f['kind']!='attack' else []
            if f['kind']=='domain_blast':label+=' 炸牌'
            if references:label+=' → '+'、'.join(r['label'] for r in references)
            if f.get('base')=='CQ':
                params=f.get('params',{});axis='花色' if params.get('suit') else '屬性'
                value=params.get('suit') or params.get('category')
                labels={'S':'黑桃','H':'紅心','C':'梅花','D':'方塊','monster':'戰靈','spell':'普通卷軸','upper':'上級卷軸','special':'特級卷軸','trap':'普通機關','counter':'反制機關'}
                label+='（只改'+axis+'：'+labels.get(value,str(value))+'）'
            public=dict(id=f['id'],kind=f['kind'],actor=f['actor'],speed=f['speed'],cancelled=f['cancelled'],deadline=f['deadline'],label=label,base=f.get('base'),card=f.get('card'),immediate=bool(f.get('immediate')))
            if f.get('public_source'):public['source']=copy.deepcopy(f['public_source'])
            materials=f.get('materials') or f.get('params',{}).get('materials')
            if materials:
                shown={r['id'] for r in references if r['kind']=='material'}
                public['materials']=[describe(self.cards[u]) for u in materials if u in shown]
            if f.get('params',{}).get('result'):public['result']=f['params']['result']
            if references:public['effect_targets']=references
            if f.get('response_actor') is not None:public['response_actor']=f['response_actor']
            if f['kind']=='attack':
                target_label='、'.join(self.label(u) for u in f['targets']) if f['targets'] else self.players[1-f['actor']]['name']+'（直接攻擊）'
                public.update(targets=f['targets'],power=f['power'],target_label=target_label)
                public['label']=label+' → '+target_label
            if f['kind']=='draw':public.update(count=f['count'],turn_opening=bool(f.get('turn_opening')))
            if f['kind']=='added':public.update(count=len(f['cards']),turn_opening=bool(f.get('turn_opening')))
            if f['kind']=='entered':public['cards']=f['cards']
            target=f.get('params',{}).get('target')
            if target and self.locate(target)[1] in ('front','back'):public['target']=target
            stack.append(public)
        prompt=None
        if self.prompt:
            q=self.prompt
            prompt={k:q[k] for k in ('id','actor','text')}
            if q['actor']==i:prompt.update({k:q[k] for k in ('options','minimum','maximum')})
        effects=[dict(kind=e['kind'],actor=e.get('actor'),source=e.get('source'),target=e.get('target'),
                      source_base=self.base(e['source']) if e.get('source') in self.cards else None,
                      source_label=self.label(e['source']) if e.get('source') in self.cards else None) for e in self.effects]
        available=self.available(i)
        targeting=next((dict(f) for f in reversed(stack) if f.get('effect_targets') and not f['cancelled']),None)
        attack=next((dict(f) for f in reversed(stack) if f['kind']=='attack' and not f['cancelled']),None)
        if attack:
            ready=not self.prompt and self.winner is None and stack[-1]['id']==attack['id'] and not (self.operation and self.operation['actor']!=i)
            attack['reflection_card']=next((u for u in available if self.base(u)=='HJ'),None) if ready and attack['actor']!=i else None
        opening=any(f['kind']=='draw' and f.get('turn_opening') and f['actor']==self.turn for f in self.stack)
        return dict(players=ps,you=i,turn=self.turn,round=self.round,winner=self.winner,stack=stack,prompt=prompt,log=self.log[-60:],available=available,attack=attack,targeting=targeting,opponent_action=self.opponent_action(i),last_spells=copy.deepcopy(self.last[1-i]),mirror_spells=copy.deepcopy(self.mirror_history(i)),turn_phase='opening_draw' if opening else 'main',effects=effects,version=self.version,server_time=time.time(),started=self.started,revealed=self.revealed,operation=copy.deepcopy(self.operation),window_seconds=self.window_seconds)

    def opponent_action(self,viewer):
        f=getattr(self,'action_notices',[None,None])[1-viewer]
        if not f:return None
        current=self.frame(f['id']);data=current or f
        origins={f['id'],f.get('spell_frame')}-{None}
        pending=current is not None or any(frame.get('spell_frame') in origins or frame.get('cost_for') in origins for frame in self.stack)
        result=dict(id=f['id'],actor=f['actor'],kind=f['kind'],source=copy.deepcopy(f['public_source']),
                    cancelled=bool(data.get('cancelled')),resolved=not pending,label=self.label(f['card']))
        if f['kind']=='attack':
            result['power']=f['power']
            result['targets']=[dict(id=u,label=self.label(u)) for u in f['targets']]
            result['label']+=' → '+('、'.join(target['label'] for target in result['targets']) or '直接攻擊我方')
        else:
            targets=self.effect_references(f,viewer)
            result['targets']=targets
            if targets:result['label']+=' → '+'、'.join(target['label'] for target in targets)
        return result

    def transact(self,i,a):
        backup=copy.deepcopy(self.__dict__)
        try:self.submit(i,a)
        except (RuleError,KeyError,TypeError,ValueError,IndexError) as exc:
            self.__dict__=backup
            if isinstance(exc,RuleError):raise
            raise RuleError('操作參數不完整或不合法') from exc
