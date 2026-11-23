"""Executable public-information recipes, validated against sampled full rules.

Recipes bridge preparations that a narrow greedy beam otherwise discards. They
are candidate plans, never guarantees: sampled defenders may interrupt any step.
"""
from collections import Counter
from combo_book import EQUIP,BLACK3,action_token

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
    if bot.profile.get('efficient_trades'):
        from pvp_priors import SEQUENCES
        for line in SEQUENCES:
            if not line['requirements'] or not all(pool[code]>=n for code,n in line['requirements'].items()):continue
            add('玩家正收益組合依現況重驗',[dict(observed=step) for step in line['steps']]);recorded+=1
            if recorded>=5:break
    for c in cards:
        b=c['base']
        if bot.profile.get('efficient_trades') and b=='CQ' and p['hp']>2:
            pool=p['front']+p['hand']
            for first in p['front']:
                if first['rank'] not in ('6','7','8'):continue
                for second in pool:
                    if second['id']==first['id'] or second['rank'] not in ('6','7','8') or second['category']!='monster' or second['suit'] not in ('S','H') or first['suit']==second['suit']:continue
                    for fusion in cards:
                        if fusion['base'] not in BLACK3:continue
                        result=second['suit']+'9'
                        line=[play(c,target=first['id'],suit=second['suit'],payment='hp'),play(fusion,result=result,materials=[first['id'],second['id']]),ATTACKS]
                        add('普通素材改族合體，回血後突破大怪',line)
                        if any(card['base'] in ('S2','C2') for card in cards):
                            add('改族合體後回收解體，耗盡敵場再直攻',line+['recover:'+fusion['base'],'split:'+result,ATTACKS])
        if bot.profile.get('efficient_trades') and b in ('S4','C4') and p['hp']>1:
            for target in q['front']:
                if target.get('fusion') and target['suit']=='S':continue
                if target.get('fusion'):
                    for split in cards:
                        if split['base'] in BLACK3:
                            add('洗腦先攻再解除，保留新素材',[play(c,target=target['id']),ATTACKS,play(split,target=target['id'],mode='split'),ATTACKS])
                for tribute in cards:
                    if tribute['base']!='DA':continue
                    for asset in p['front']+p['back']:
                        if asset['id']==tribute['id']:continue
                        if asset in p['front'] and not asset.get('used'):continue
                        add('洗腦用盡攻擊後獻祭回血',[play(c,target=target['id']),ATTACKS,play(tribute,materials=[target['id'],asset['id']])])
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
        if b=='CQ':
            # Scrolls made into tens are blank; only original monsters can
            # gain a combine tribe through a suit definition and then split.
            assets=[x for x in p['front'] if x['rank'] in ('9','10') and x['base'][1:] in ('9','10') and not x.get('defined')]
            for asset in assets:
                suit='H' if asset['suit']=='S' else 'S'
                for split in cards:
                    if split['base'] not in BLACK3:continue
                    finish=[play(split,target=asset['id'],mode='split'),ATTACKS]
                    if p['hp']>2:
                        add('原戰靈改花色後解除', [play(c,target=asset['id'],suit=suit,payment='hp')]+finish)
                    stash=[dict(type='set',card=x['id']) for x in p['hand'] if x['id']!=c['id'] and x['category']!='monster']
                    add('先伏牌空手定義原戰靈再解除',stash+[play(c,target=asset['id'],suit=suit,payment='hand')]+finish)
    for a in bot.candidates(v,limit=160):
        if bot.profile.get('efficient_trades') and a['type']=='summon' and not a.get('materials'):
            for equipment in cards:
                if equipment['base'] not in EQUIP:continue
                if any(c['base']=='C5' for c in cards):
                    add('普通怪裝矛震盪拆高牆',[a,play(equipment,target=a['card'],mode='spear'),'sweep:'+a['card'],ATTACKS])
        if a['type']=='play' and a.get('result') in ('S9','S10','H9','H10') and a.get('mode')!='split':
            add('合體出場後集中進攻',[a,ATTACKS])
    return out[:24]

def expand(bot,world,marker):
    v=world.snapshot(bot.player);choices=[]
    for a in bot.candidates(v,limit=200):
        if isinstance(marker,str) and ':' in marker:
            verb,target=marker.split(':',1)
            cards={c['id']:c for person in v['players'] for z in ('hand','front','back','grave') for c in person.get(z) or []}
            source=cards.get(a.get('card'),{});victim=cards.get(a.get('target'),{})
            if verb=='recover' and not(a['type']=='play' and source.get('base') in ('S2','C2') and victim.get('base')==target):continue
            if verb=='split' and not(a['type']=='play' and a.get('mode')=='split' and victim.get('base')==target):continue
            if verb=='sweep' and not(a['type']=='play' and a.get('target',a.get('card'))==target and (source.get('base')=='C5' or a.get('mode')=='builtin')):continue
        if isinstance(marker,dict):
            token=action_token(v,a)
            if not all(token.get(k)==value for k,value in marker['observed'].items()):continue
        if marker==ATTACKS and a['type']!='attack':continue
        if marker==SWEEP and not(a['type']=='play' and a.get('mode')=='builtin'):continue
        try:score,_=bot.assess(v,a)
        except (KeyError,ValueError,TypeError):continue
        if score>-1000:choices.append((score,a))
    return [a for _,a in sorted(choices,key=lambda x:x[0],reverse=True)]
