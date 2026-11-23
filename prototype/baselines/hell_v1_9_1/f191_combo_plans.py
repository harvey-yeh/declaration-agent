"""Executable public-information recipes, validated against sampled full rules.

Recipes bridge preparations that a narrow greedy beam otherwise discards. They
are candidate plans, never guarantees: sampled defenders may interrupt any step.
"""
from collections import Counter
from f191_combo_book import EQUIP,BLACK3,action_token

ATTACKS='attacks';SWEEP='sweep'

def recipes(bot,v):
    if v['stack'] or v['prompt'] or v['turn']!=bot.player:return []
    p=v['players'][bot.player];q=v['players'][1-bot.player];cards=p['hand']+p['back'];out=[]
    def play(c,**params):return dict(type='play',card=c['id'],**params)
    def add(title,steps):out.append((title,steps))
    pool=Counter(c['base'] for z in ('hand','front','back','grave') for c in p.get(z) or [] if c.get('base'))
    recorded=0
    for line in getattr(bot,'learned_lines',[]):
        if not 2<=len(line['steps'])<=8 or not line['requirements']:continue
        if not all(pool[code]>=n for code,n in line['requirements'].items()):continue
        add('已記錄組合重新驗證',[dict(observed=step) for step in line['steps']]);recorded+=1
        if recorded>=2:break
    for c in cards:
        b=c['base']
        if b in ('S5','SK') and p['hp']>2 and p['front']:
            add('續擊／時女集中輸出',[play(c),ATTACKS])
            add('先用原攻擊權再續擊',[ATTACKS,play(c),ATTACKS])
        if b in BLACK3 or b=='H2' and p['hp']>2:
            for unit in p['front']:
                if not unit.get('fusion') and not(b=='H2' and unit.get('ritual')):continue
                params=dict(target=unit['id'])
                if b in BLACK3:params['mode']='split'
                add('攻擊後解除再用素材攻擊',[ATTACKS,play(c,**params),ATTACKS])
        if b in EQUIP:
            for unit in p['front']:
                if unit.get('no_attack') or unit.get('passive'):continue
                for sweep in cards:
                    if sweep['base']=='C5' and len(q['front'])>=2:
                        cost=bot.cost_cards(p,sweep['id'],1)
                        if c['id'] in cost:continue
                        add('矛越級震盪後進攻',[play(c,target=unit['id'],mode='spear'),play(sweep,target=unit['id'],cost=cost),ATTACKS])
        if b=='CQ' and len(p['front'])<3:
            assets=sorted((x for x in cards if x['id']!=c['id'] and x['suit'] in ('S','H') and x['category']!='monster' and not x.get('active')),key=lambda x:bot.value(x))[:3]
            for asset in assets:
                setup=[] if asset in p['back'] else [dict(type='set',card=asset['id'])]
                for split in cards:
                    if split['base'] not in BLACK3 or split['id']==asset['id']:continue
                    finish=[play(split,target=asset['id'],mode='split'),ATTACKS]
                    if p['hp']>2:
                        add('單改屬性後解除還原戰靈',setup+[play(c,target=asset['id'],category='monster',payment='hp')]+finish)
                    stash=setup+([] if split in p['back'] else [dict(type='set',card=split['id'])])
                    stash += [dict(type='set',card=x['id']) for x in p['hand'] if x['id'] not in (c['id'],asset['id'],split['id']) and x['category']!='monster']
                    add('先伏牌空手定義再解除',stash+[play(c,target=asset['id'],category='monster',payment='hand')]+finish)
    for a in bot.candidates(v,limit=160):
        if a['type']=='play' and a.get('result') in ('S9','S10','H9','H10') and a.get('mode')!='split':
            add('合體出場後集中進攻',[a,ATTACKS])
    return out[:24]

def expand(bot,world,marker):
    v=world.snapshot(bot.player);choices=[]
    for a in bot.candidates(v,limit=200):
        if isinstance(marker,dict):
            token=action_token(v,a)
            if not all(token.get(k)==value for k,value in marker['observed'].items()):continue
        if marker==ATTACKS and a['type']!='attack':continue
        if marker==SWEEP and not(a['type']=='play' and a.get('mode')=='builtin'):continue
        try:score,_=bot.assess(v,a)
        except (KeyError,ValueError,TypeError):continue
        if score>-1000:choices.append((score,a))
    return [a for _,a in sorted(choices,key=lambda x:x[0],reverse=True)]
