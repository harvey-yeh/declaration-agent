"""Public-information, end-of-sequence resource efficiency for the new Hell AI."""
import copy
import re


def visible(v):
    return {c['id']:c for person in v['players'] for zone in ('hand','front','back','grave') for c in person.get(zone) or [] if c.get('base')}


def battle_power(v,unit,controller,turn):
    power=unit['attack']
    for label in unit.get('equip',[]):
        match=re.match(r'([SHCD](?:10|[A2-9JQK]))(?:\s|$)',label)
        if not match:continue
        equipment=next((c for person in v['players'] for c in person['back'] if c.get('base')==match[1] and c.get('active')),None)
        if not equipment or equipment.get('mode') not in ('shield','spear'):continue
        mode=equipment['mode'];current_bonus=mode!='shield' or v['turn']!=controller
        future_bonus=mode=='shield' and turn!=controller if turn!=v['turn'] else current_bonus
        power+=5*(int(future_bonus)-int(current_bonus))
    return power


def combat_projection(v,actor):
    """Public, conservative next-enemy-combat estimate, including equal trades."""
    future=v['turn']==actor
    people=durable_people(v) if future else v['players']
    p=people[actor];q=people[1-actor]
    if any(c.get('active') and c.get('base') in ('SJ','CJ') for c in p['back']):return 0,0,0
    if not future and any(e['kind']=='blocked' and e.get('actor')==1-actor for e in v['effects']):return 0,0,0
    turn=1-actor if future else v['turn']
    guards=sorted(battle_power(v,c,actor,turn) for c in p['front']);damage=0;lost_guards=0;lost_attackers=0
    for unit in sorted(q['front'],key=lambda c:battle_power(v,c,1-actor,turn)):
        if unit.get('passive') or unit.get('no_attack') and not future:continue
        power=battle_power(v,unit,1-actor,turn)
        for _ in range(max(0,unit.get('attacks',1)-(0 if future else unit.get('used',0)))):
            if guards:
                possible=[n for n in guards if n<=power]
                if not possible:break
                guard=max(possible);guards.remove(guard);lost_guards+=3+guard*.35
                if power==guard:lost_attackers+=3+power*.35;break
            else:damage+=1
    return damage,lost_guards,lost_attackers


def incoming_damage(v,actor):return combat_projection(v,actor)[0]


def life_value(hp):
    marginal=(0,42,24,16,12,9,7,6,5,4,4)
    return sum(marginal[min(n,10)] for n in range(1,max(0,int(hp))+1))


def durable_people(v):
    i=v['you'];people=copy.deepcopy(v['players'])
    borrowed={effect['target'] for effect in v['effects'] if effect['kind']=='borrow'}
    for uid in borrowed:
        unit=next((c for c in people[i]['front'] if c['id']==uid),None)
        if unit:
            people[i]['front'].remove(unit)
            blocked=unit['rank'] in ('9','10') and any(c.get('base')=='HQ' and c.get('active') for c in people[i]['back'])
            if len(people[1-i]['front'])<3 and not blocked:people[1-i]['front'].append(unit)
    return people


def position(bot,v):
    i=v['you'];p,q=v['players'][i],v['players'][1-i]
    if p['hp']<=0:return -10000
    if q['hp']<=0:return 10000
    durable=durable_people(v)
    def board(person,enemy,controller):
        value=0
        for c in person['front']:
            power=battle_power(v,c,controller,1-v['turn'])
            can_trade=not enemy['front'] or any(power>=battle_power(v,other,1-controller,1-v['turn']) for other in enemy['front'])
            unit=3+power*(.55 if can_trade else .15)+(3 if c.get('fusion') or c.get('ritual') else 0)
            if c.get('passive'):unit*=.15
            value+=unit
        for c in person['back']:
            if c.get('hidden'):value+=3;continue
            if c.get('active'):
                if c['base'] in ('SJ','CJ'):value+=6+min(6,len(enemy['front'])*2)
                elif c['base']=='HQ':value+=sum(u['rank'] in ('9','10') for u in enemy['front'])*5-3
                elif c.get('mode')=='spear':value+=.3 if c.get('attacked') else 1
                else:value+=2
            else:value+=bot.value(c)*.45+(1 if c.get('ready') and c['category'] in ('trap','counter') else 0)
        return value
    def hand(person):
        if person.get('hand') is None:return person['hand_count']*2.1
        return sum(bot.value(c)*(.12 if c['base'] in ('H2','S5','SK') and person['hp']<=2 else .42) for c in person['hand'])
    modern=(board(durable[i],durable[1-i],i)-board(durable[1-i],durable[i],1-i))*1.7+hand(p)-hand(q)+life_value(p['hp'])-life_value(q['hp'])*bot.profile.get('trade_enemy_life_weight',.6)
    weights=bot.profile['weights']
    def classic(person,controller):
        return sum((3+battle_power(v,c,controller,1-v['turn'])*.35+bot.value(c)*.15)*(.15 if c.get('passive') else 1) for c in person['front'])+sum(1+bot.value(c)*.12 if c.get('base') else 2 for c in person['back'])
    original=(classic(durable[i],i)-classic(durable[1-i],1-i))*weights['board']+(p['hand_count']-q['hand_count'])*weights['hand']+(p['hp']-q['hp'])*weights['life']
    mix=bot.profile.get('trade_position_mix',.5)
    return modern*mix+original*(1-mix)


def borrow_payoff(v,target):
    p=v['players'][v['you']];cards=p['hand']+p['back'];bases={c['base'] for c in cards}
    if target['rank'] in ('9','10') and any(c['base']=='HQ' and c.get('active') for c in p['back']):return True
    if target.get('fusion') and bases&{'S3','C3'}:return True
    if any(c['base']=='DA' and any(asset['id']!=c['id'] for asset in p['front']+p['back']) for c in cards):return True
    if target['rank'] in ('6','7','8') and bases&{'S3','C3'}:
        return any(c['id']!=target['id'] and c['category']=='monster' and c['suit']==target['suit'] and c['rank'] in ('6','7','8') for c in p['hand']+p['front'])
    return False


def useful_equipment(v,action):
    """Exclude preparation with no current combat job; explicit combo recipes remain legal."""
    if action.get('type')!='play':return True
    known=visible(v);source=known.get(action.get('card'),{})
    if source.get('base') not in ('H5','D5') or source.get('category')=='monster':return True
    target=known.get(action.get('target'),{})
    if not target:return False
    q=v['players'][1-v['you']]
    if action.get('mode','spear')=='shield':
        return any(target['attack']<=c['attack']<target['attack']+5 for c in q['front'] if not c.get('passive'))
    return target.get('used',0)<target.get('attacks',1) and not target.get('passive') and any(target['attack']<=c['attack']<target['attack']+5 for c in q['front'])


def adjustment(bot,v,a):
    i=v['you'];p,q=v['players'][i],v['players'][1-i];known=visible(v)
    card=known.get(a.get('card'),{});base=card.get('base');target=known.get(a.get('target'),{});kind=a['type']
    if a.get('mode')=='builtin':base='C5'
    top=v['stack'][-1] if v['stack'] else None
    big=sum(c['rank'] in ('9','10') for c in q['front'])
    incoming_big=any(f['actor']!=i and (f['kind']=='fusion' or f.get('source',{}).get('rank') in ('9','10')) for f in v['stack'])
    damage=incoming_damage(v,i)
    if kind=='attack':
        # Clearing a guard to open real direct attacks is useful even without immediate HP loss.
        return 10 if not target else 4 if len(q['front'])==1 else 1
    if kind=='summon':
        if not a.get('materials'):return 5
        return -sum(known.get(uid,{}).get('attack',0)*.5 for uid in a['materials'])
    if kind!='play':return 0
    if base=='HQ':
        if big or incoming_big:return 12+big*5
        if a.get('blast'):
            victim=known.get(a['blast'],{})
            if victim.get('base') in ('HQ','SJ','CJ') and victim.get('active'):return 4
            if damage>=p['hp'] and victim in q['front']:return 12
        return -36
    if base=='HJ':
        if damage>=p['hp']:return 40
        if big:return 12+big*6
        if len(q['front'])>=2:return 2
        return -26 if p['hp']>2 else 3
    if base=='C6' and top and top['kind']=='attack':
        return 25 if damage>=p['hp'] else -12 if damage<=1 and p['hp']>3 else 1
    if base in ('H2','HK','DK'):
        source=next((f for f in reversed(v['stack']) if f['id']==a.get('frame')),top if not a.get('target') else None)
        own_target=target and any(c['id']==target.get('id') for c in p['front']+p['back'])
        if own_target:return 0
        if target.get('active') and target.get('base') in ('HQ','SJ','CJ'):
            own_big=any(c.get('passive') for c in p['front'])
            return 10 if own_big or q['hp']<=len(p['front']) else -7
        threat=target or (known.get(source.get('card'),{}) if source else {})
        lifesaving=damage>=p['hp'] and bool(top)
        protecting=source and source.get('base') in ('HJ','HK','DK','H2','C6') and any(f['actor']==i for f in v['stack'][:-1])
        high=threat.get('rank') in ('9','10') or source and source['kind'] in ('fusion','arrival')
        if lifesaving or protecting:return 12
        if high:return 2 if p['hp']>3 else -8
        return -38 if base=='H2' else -20
    if base in ('S4','C4'):
        if not target:return -30
        if borrow_payoff(v,target):return 5
        own_ready=sum(max(0,c['attacks']-c['used']) for c in p['front'] if not c.get('passive'))
        if len(q['front'])==1 and q['hp']<=own_ready+1:return 18
        return -42
    if base in ('HA','DA'):
        if p['hp']<=5:return 8
        return -8
    if base in ('S2','C2'):
        useful=target.get('base') or a.get('name')
        if useful in ('S3','C3') and any(c.get('fusion') for c in p['front']):return 4
        if useful=='H4' and not p['front']:return 2
        return -12
    if base in ('S5','SK'):
        ready=sum(max(0,c['attacks']-c['used']) for c in p['front'] if not c.get('passive'))
        if not p['front'] or not q['front'] and q['hp']>ready+len(p['front']) and p['hp']<=3:return -22
    return 0


def learned_adjustment(v,a):
    from pvp_priors import PRIORS
    i=v['you'];p,q=v['players'][i],v['players'][1-i]
    card=visible(v).get(a.get('card'),{})
    threat=sum(c['rank'] in ('9','10') for c in q['front'])
    incoming=any(f['kind']=='attack' and f['actor']!=i for f in v['stack'])
    key='|'.join([a['type'],card.get('base',''),str(min(2,threat)),str(p['hp']<=3),str(incoming)])
    prior=PRIORS.get(key)
    if not prior:return 0
    confidence=prior['support']/(prior['support']+12)
    return max(-2,min(2,prior['mean_reward']*.06))*confidence


def has_battle_answer(v,actor):
    person=v['players'][actor]
    # C6's printed effect is paid from hand; a summoned C6 is only a guard.
    return any(c.get('base')=='C6' and c.get('category')=='monster' for c in person.get('hand') or []) or any(c.get('base')=='HJ' and c.get('ready') and not c.get('active') for c in person['back'])


def evaluate(bot,g):
    v=g.snapshot(bot.player);p,q=v['players'][bot.player],v['players'][1-bot.player]
    value=position(bot,v)*4
    from combo_book import reserve_value
    value+=(reserve_value(v,bot.player)-reserve_value(v,1-bot.player))*bot.profile.get('trade_reserve_weight',6)
    damage,lost_guards,lost_attackers=combat_projection(v,bot.player)
    defense=has_battle_answer(v,bot.player)
    if not defense and damage>=p['hp']:value-=bot.profile.get('trade_danger_weight',1800)
    elif not defense:value-=damage*14
    if not defense:value-=max(0,lost_guards-lost_attackers)*bot.profile.get('trade_attrition_weight',4)
    if not q['front'] and not g.blocked(bot.player) and not g.shielded(1-bot.player):
        attacks=sum(max(0,c['attacks']-c['used']) for c in p['front'] if not c.get('passive'))
        value+=min(q['hp'],attacks)*14
    return value


def sequence_penalty(origin,current):
    i=origin['you'];p,q=origin['players'][i],origin['players'][1-i]
    after=durable_people(current);own,enemy=after[i],after[1-i]
    if current['winner']==i:return 0
    blood=max(0,q['hp']-enemy['hp']);spent_hp=max(0,p['hp']-own['hp'])
    removed={c['id'] for c in q['front']+q['back']}-{c['id'] for c in enemy['front']+enemy['back']}
    assets=p['hand_count']+len(p['front'])+len(p['back'])
    remaining=own['hand_count']+len(own['front'])+len(own['back'])
    resource_loss=max(0,assets-remaining)
    if not blood and not removed:
        healing=max(0,own['hp']-p['hp'])
        return spent_hp*18+max(0,resource_loss-healing)*7
    return max(0,resource_loss*2+spent_hp*5-blood*9-len(removed)*5)


def emergency(bot,g,v):
    top=v['stack'][-1] if v['stack'] else None
    if not top or top['kind']!='attack' or top['actor']==bot.player or top.get('cancelled'):return None
    if incoming_damage(v,bot.player)<v['players'][bot.player]['hp']:return None
    cards=visible(v);answers=[]
    for action in bot.candidates(v):
        base=cards.get(action.get('card'),{}).get('base')
        if action['type']=='play' and base in ('HJ','C6'):
            big=any(c['rank'] in ('9','10') for c in v['players'][1-bot.player]['front'])
            priority=2 if base=='HJ' and (big or len(v['players'][1-bot.player]['front'])>=2) else 1
            answers.append((priority,action))
    from engine import RuleError
    for _,action in sorted(answers,key=lambda item:item[0],reverse=True):
        trial=copy.deepcopy(g)
        try:trial.transact(bot.player,action)
        except RuleError:continue
        bot.search_stats=dict(nodes=1,depth=1,worlds=0,seconds=0,emergency=True,forced_win=False,continuation=[])
        return [1000,action,'依公開攻擊權先保命，避免等候更大目標而死亡']
    return None
