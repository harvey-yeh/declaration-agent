"""Fixed-size features derived ONLY from one player's snapshot and public memory."""
from collections import deque
import copy
import re
import numpy as np
from cards import SPEED,natural

CODES=[s+r for s in 'SHCD' for r in ('A','2','3','4','5','6','7','8','9','10','J','Q','K')]
CODE_INDEX={code:i for i,code in enumerate(CODES)};N_CODES=53
CATEGORIES=tuple(SPEED);SUITS=tuple('SHCD')
OPS=('play','summon','set','attack','release_domain','discard_equip','revert','end','start_operation','end_operation','pass','select_cost','pick_prompt','confirm_prompt')
MODES=('','fusion','split','ritual','deck','hand','spear','shield','builtin','other')
FRAMES=('draw','added','summon','entered','fusion','arrival','play','attack','end','release_domain','domain_blast','defined_cleanup','other')
EFFECTS=('extra','blocked','borrow','sweep','definition','shield','domain','other')
PHASES=('root','plan','cost','prompt')
PROMPTS=('回合結束','餽贈取捨','儀式代價','天降奇兵','復棺','域離場','出場炸牌','域對惑心','免於破壞','放棄一種','同意對手','雙定義','重新指定','解除合體','合體十','輪迴持有者','巧取豪奪','other')
CHOICES=('blast_only','whole_domain','block','allow','agree','oppose','S','H','C','D','0','1','2','3','4','5')
ZONES=('hand','front','back','grave');COORD_ZONES=ZONES+('unknown',)
CARD_DIM=N_CODES+len(SUITS)+len(CATEGORIES)+14
ACTION_DIM=len(OPS)+3*CARD_DIM+len(MODES)+N_CODES+len(CATEGORIES)+4+8+2*N_CODES+14+11+len(CHOICES)+2*(N_CODES+1)
FRAME_DIM=N_CODES+len(FRAMES)+5
EFFECT_RECORD_DIM=N_CODES+len(EFFECTS)+3+16
HISTORY=12
STATE_DIM=32+len(PHASES)+len(PROMPTS)+8*N_CODES+16*CARD_DIM+2*N_CODES+3*len(EFFECTS)+16*EFFECT_RECORD_DIM+16*(N_CODES+1)+8*FRAME_DIM+HISTORY*(FRAME_DIM+6)+ACTION_DIM+N_CODES


def onehot(value,values):
    out=np.zeros(len(values),dtype=np.float32)
    if value in values:out[values.index(value)]=1
    return out


def code_vector(code):
    out=np.zeros(N_CODES,dtype=np.float32);out[CODE_INDEX.get(code,52)]=1;return out


def cards_in(view):
    return {c['id']:c for person in view['players'] for zone in ZONES for c in person.get(zone) or [] if c.get('id')}


def card_vector(card,actor):
    if not card:return np.zeros(CARD_DIM,dtype=np.float32)
    rank=card.get('rank','0');rank=int(rank) if str(rank).isdigit() else 0
    nums=[rank/10,card.get('attack',0)/20,card.get('used',0)/4,card.get('attacks',0)/4,
          bool(card.get('passive')),bool(card.get('no_attack')),bool(card.get('ready')),bool(card.get('active')),
          card.get('mode')=='spear',card.get('mode')=='shield',bool(card.get('defined')),bool(card.get('virtual')),
          card.get('owner')==actor,1]
    return np.concatenate((code_vector(card.get('base')),onehot(card.get('suit'),SUITS),onehot(card.get('category'),CATEGORIES),np.asarray(nums,dtype=np.float32)))


def label_card(label):
    found=re.search(r'([SHCD](?:10|[A2-9JQK]))(?:\s|$)',label or '')
    if not found:return {}
    code=found[1];return dict(base=code,suit=code[0],rank=code[1:],category=natural(code),virtual='虛擬' in label)


def location(view,uid):
    for owner,person in enumerate(view['players']):
        for zone in ZONES:
            for index,c in enumerate(person.get(zone) or []):
                if c.get('id')==uid:return owner,zone,index
    return None,'unknown',0


def materials_vector(view,uid):
    materials=view.get('known_materials',{}).get(uid);out=np.zeros(N_CODES+1,dtype=np.float32)
    if materials is not None:
        out[-1]=1
        for code in materials:out[:N_CODES]+=code_vector(code)/3
    return out


def action_vector(view,action):
    actor=view['you'];known=cards_in(view);source=known.get(action.get('card'),{})
    target=known.get(action.get('target') or action.get('value'),{}) or action.get('_option_card',{})
    if not target and action.get('name') in CODE_INDEX:target=label_card(action['name']+' ')
    blast=known.get(action.get('blast'),{})
    so,sz,si=location(view,action.get('card'));to,tz,ti=location(view,action.get('target') or action.get('value'))
    if to is None and action.get('target_player') in (0,1):to=action['target_player'];tz=action.get('target_zone','unknown')
    coords=np.concatenate((onehot(sz,COORD_ZONES),onehot(tz,COORD_ZONES),np.asarray([
        -1 if so is None else float(so==actor),si/20,-1 if to is None else float(to==actor),ti/20],dtype=np.float32)))
    costs=np.zeros(N_CODES,dtype=np.float32);materials=np.zeros(N_CODES,dtype=np.float32)
    for uid in action.get('cost',[]):costs+=code_vector(known.get(uid,{}).get('base'))/4
    for uid in action.get('materials',[]):materials+=code_vector(known.get(uid,{}).get('base'))/4
    frames=np.zeros(8,dtype=np.float32)
    for index,frame in enumerate(reversed(view['stack'][-8:])):
        if frame['id']==action.get('frame') or frame['id']==action.get('event'):frames[index]=1
    nums=[bool(action.get('_blind') or action.get('blind')),len(action.get('materials',[]))/8,
          len(action.get('cost',[]))/12,action.get('heal')==actor,action.get('heal')==1-actor,
          action.get('arrival')=='front',action.get('arrival')=='back',action.get('arrival')=='hand',
          action.get('payment')=='hp',action.get('payment')=='hand',action.get('_cost_count',0)/4]
    result=np.concatenate((onehot(action.get('type'),OPS),card_vector(source,actor),card_vector(target,actor),card_vector(blast,actor),
        onehot('other' if action.get('_guess_codes') else {'normal':'','special':'hand','copy':'other','damage_draw':'shield','opening_draw':'spear'}.get(action.get('mode',''),action.get('mode','')),MODES),code_vector(action.get('result')),onehot(action.get('category'),CATEGORIES),
        onehot(action.get('suit'),SUITS),frames,costs,materials,coords,np.asarray(nums,dtype=np.float32),
        onehot(str(action.get('value','')),CHOICES),materials_vector(view,action.get('card')),materials_vector(view,action.get('target'))))
    assert result.shape==(ACTION_DIM,)
    return result


def frame_vector(view,frame):
    if not frame:return np.zeros(FRAME_DIM,dtype=np.float32)
    kind=frame.get('kind','other');kind=kind if kind in FRAMES else 'other'
    return np.concatenate((code_vector(frame.get('base') or frame.get('source',{}).get('base')),onehot(kind,FRAMES),
        np.asarray([frame.get('actor')==view['you'],frame.get('speed',0)/8,bool(frame.get('cancelled')),
                    len(frame.get('targets',[]))/3,frame.get('count',0)/12],dtype=np.float32)))


class PublicMemory:
    def __init__(self):
        self.seen={};self.history=deque(maxlen=HISTORY);self.version=None;self.previous=None
        self.fusion_materials={};self.pending_fusion=None;self.previous_front=set()
    def own_action(self,view,action):
        known=cards_in(view);source=known.get(action.get('card'),{})
        if source.get('base') in ('S3','C3','D2') and action.get('materials') and action.get('mode')!='split':
            if action.get('result') in ('S9','S10','H9','H10','D10'):
                self.pending_fusion=dict(source=action['card'],result=action['result'],codes=[known[u]['base'] for u in action['materials']])
    def update(self,view):
        own=view['players'][view['you']]['front']
        if self.pending_fusion:
            for card in own:
                if card['id'] not in self.previous_front and card.get('base')==self.pending_fusion['result']:
                    self.fusion_materials[card['id']]=list(self.pending_fusion['codes']);self.pending_fusion=None;break
            if self.pending_fusion and not any(f.get('card')==self.pending_fusion['source'] for f in view['stack']):self.pending_fusion=None
        self.previous_front={c['id'] for c in own}
        for person in view['players']:
            for zone in ZONES:
                for card in person.get(zone) or []:
                    if card.get('base'):self.seen[card['id']]=copy.deepcopy(card)
        for frame in view['stack']:
            for card in frame.get('effect_targets',[]):
                if card.get('id') and card.get('base'):self.seen[card['id']]=copy.deepcopy(card)
        if self.version==view['version']:return
        actor=view['you'];order=(actor,1-actor)
        summary=np.asarray([view['players'][i][key] for key in ('hp','hand_count') for i in order]+
                           [len(view['players'][i]['front']) for i in order],dtype=np.float32)
        delta=np.zeros(6,dtype=np.float32) if self.previous is None else (summary-self.previous)/12
        top=view['stack'][-1] if view['stack'] else None
        self.history.append(np.concatenate((frame_vector(view,top),delta)));self.previous=summary;self.version=view['version']


def encode_state(view,memory,context=None):
    context=context or {};actor=view['you'];order=(actor,1-actor);parts=[]
    for i in order:
        p=view['players'][i]
        parts.append(np.asarray([p['hp']/20,p['deck']/52,p['hand_count']/12,p['grave_count']/52,bool(p['normal']),p.get('damage',0)/6,
            p.get('turns',0)/50,len(p['front'])/3,len(p['back'])/5,bool(p.get('mirror_used')),p.get('hand') is not None],dtype=np.float32))
    prompt=view.get('prompt') or {};operation=view.get('operation') or {}
    parts.append(np.asarray([view['turn']==actor,view['round']/100,len(view['stack'])/8,view.get('turn_phase')=='opening_draw',
        bool(operation),operation.get('actor')==actor,prompt.get('minimum',0)/12,prompt.get('maximum',0)/12,
        bool(view.get('started')),len(view.get('available',[]))/16],dtype=np.float32))
    parts.append(onehot(context.get('phase','root'),PHASES))
    text=prompt.get('text','');prompt_kind=next((kind for kind in PROMPTS[:-1] if kind in text),'other')
    parts.append(onehot(prompt_kind,PROMPTS))
    for i in order:
        for zone in ZONES:
            person=view['players'][i];hist=np.zeros(N_CODES,dtype=np.float32);cards=person.get(zone)
            if cards is None:hist[52]=person.get('hand_count' if zone=='hand' else 'grave_count',0)/12
            else:
                for card in cards:hist+=code_vector(card.get('base'))/12
            parts.append(hist)
    for i in order:
        for zone,size in (('front',3),('back',5)):
            cards=view['players'][i][zone]
            parts.extend(card_vector(cards[n] if n<len(cards) else None,actor) for n in range(size))
    for i in order:
        hist=np.zeros(N_CODES,dtype=np.float32)
        for card in memory.seen.values():
            if card.get('owner')==i:hist+=code_vector(card.get('base'))/12
        parts.append(hist)
    effects=np.zeros((len(EFFECTS),3),dtype=np.float32)
    for effect in view['effects']:
        kind=effect['kind'] if effect['kind'] in EFFECTS else 'other';owner=effect.get('actor')
        effects[EFFECTS.index(kind),0 if owner==actor else 1 if owner==1-actor else 2]+=.25
    parts.append(effects.flatten())
    field=[c for i in order for zone in ('front','back') for c in view['players'][i][zone]]
    records=[]
    for effect in view['effects'][-16:]:
        kind=effect['kind'] if effect['kind'] in EFFECTS else 'other';owner=effect.get('actor')
        target=np.zeros(16,dtype=np.float32)
        for n,card in enumerate(field):
            if card['id']==effect.get('target'):target[n]=1
        records.append(np.concatenate((code_vector(effect.get('source_base')),onehot(kind,EFFECTS),
            np.asarray([owner==actor,owner==1-actor,owner is None],dtype=np.float32),target)))
    parts.extend(records[n] if n<len(records) else np.zeros(EFFECT_RECORD_DIM,dtype=np.float32) for n in range(16))
    for i in order:
        for zone,size in (('front',3),('back',5)):
            cards=view['players'][i][zone]
            parts.extend(materials_vector(view,cards[n]['id'] if n<len(cards) else None) for n in range(size))
    frames=list(reversed(view['stack'][-8:]));parts.extend(frame_vector(view,frames[n] if n<len(frames) else None) for n in range(8))
    history=list(memory.history)
    parts.extend(history[n] if n<len(history) else np.zeros(FRAME_DIM+6,dtype=np.float32) for n in range(HISTORY))
    parts.append(action_vector(view,context.get('action',{})))
    selected=np.zeros(N_CODES,dtype=np.float32)
    for code in context.get('selected_codes',[]):selected+=code_vector(code)/12
    parts.append(selected)
    result=np.concatenate(parts).astype(np.float32)
    assert result.shape==(STATE_DIM,),result.shape
    if not np.isfinite(result).all():raise ValueError('Non-finite observation')
    return result
