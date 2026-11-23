"""Bounded, full-rule beam search over sampled hidden information, never the real deck.

Visible cards and remembered public identities stay fixed; every unknown identity,
deck order and future RNG is replaced before any search evaluation.
"""
import copy
import json
import random
import time
from collections import Counter
from itertools import combinations
from cards import natural,RESERVE
from card_controls import controls
from engine import RuleError
from combo_book import reserve_value,view_key
from combo_plans import recipes,expand,ATTACKS,SWEEP

CODES=[s+r for s in 'SHCD' for r in ('A','2','3','4','5','6','7','8','9','10','J','Q','K')]

def stopped(bot,deadline):
    event=getattr(bot,'cancel_search',None)
    return time.perf_counter()>=deadline or event is not None and event.is_set()

def belief_game(g,v,memory,seed):
    world=copy.deepcopy(g);rng=random.Random(seed);public={};stable=set();public_flags={};public_virtual={}
    for p in v['players']:
        for zone in ('hand','front','back','grave'):
            for c in p.get(zone) or []:
                if c.get('id'):stable.add(c['id'])
                if c.get('hidden'):public_flags[c['id']]=dict(ready=c.get('ready',False),active=False)
                if c.get('base'):public[c['id']]=c['base'];public_virtual[c['id']]=bool(c.get('virtual'))
        for o in p['reserve']:
            c=o.get('card')
            if c:public[c['id']]=c['base'];public_virtual[c['id']]=bool(c.get('virtual'))
    for e in v['effects']:
        if e.get('source') and e.get('source_base'):public[e['source']]=e['source_base']
    for f in v['stack']:
        if f.get('card') and f.get('base'):public[f['card']]=f['base']
        for target in f.get('effect_targets',[]):
            if target.get('id') and target.get('base'):public[target['id']]=target['base']
    stable.update(public)
    remap={}
    for player in world.players:
        zones=('hand','grave','deck','exile','staging')
        hidden=sorted(u for z in zones for u in player[z] if u not in stable);rng.shuffle(hidden);index=0
        for z in zones:
            new=[]
            for u in player[z]:
                if u in stable:new.append(u)
                else:remap[u]=hidden[index];new.append(hidden[index]);index+=1
            player[z]=new
    def mapped(value):
        if isinstance(value,str):return remap.get(value,value)
        if isinstance(value,list):return [mapped(x) for x in value]
        if isinstance(value,dict):return {k:mapped(x) for k,x in value.items()}
        return value
    for key in ('stack','effects','audit','prompt','history','last'):setattr(world,key,mapped(getattr(world,key)))
    remembered={u:b for u,b in memory.get('known',{}).items() if u in world.cards and u not in public}
    known={**remembered,**public}
    for owner in (0,1):
        ids=[u for u,c in world.cards.items() if c['owner']==owner]
        ordinary=[code for code in CODES if code not in RESERVE]
        pool=Counter(ordinary)
        known_virtual={**memory.get('known_virtual',{}),**public_virtual}
        for u in ids:
            if u in known and known[u] not in RESERVE and not known_virtual.get(u,False):pool[known[u]]-=1
        unknown=sorted([u for u in ids if u not in known],key=lambda u:0 if u in public_flags else 1);remaining=list(pool.elements());rng.shuffle(remaining)
        for u in unknown:
            eligible=next((index for index,code in enumerate(remaining) if u not in public_flags or natural(code)!='monster'),None)
            code=remaining.pop(eligible) if eligible is not None else rng.choice(ordinary)
            world.cards[u]=dict(id=u,owner=owner,base=code,used=0,equip=[],virtual=False)
            world.cards[u].update(public_flags.get(u,{}))
        for u in remembered:
            if u in ids:world.cards[u]=dict(id=u,owner=owner,base=remembered[u],used=0,equip=[],virtual=known_virtual.get(u,False))
    for p in world.players:p['deck'].sort();rng.shuffle(p['deck']);p['token']='simulation-only'
    world.rng=random.Random(rng.randrange(2**63));world.log=list(v['log']);world.operation=None
    if world.prompt:
        for option in world.prompt.get('options',[]):
            if option['value'] in world.cards:option['label']=world.label(option['value'])
    return world

def model(bot,player):
    other=copy.copy(bot);other.player=player;other.difficulty='hard';other.profile=copy.deepcopy(bot.profile)
    other.profile.update(noise=0,lookahead=1);other.memory=copy.deepcopy(bot.memory) if player==bot.player else dict(known={},possible_grave=[],previous_front=[],log_seen=[],decisions=0)
    if player!=bot.player:other.profile['efficient_trades']=False
    return other


def threat_world(world,v,memory,index,strategic=False):
    """Construct a plausible adverse hypothesis solely from public information.

    Swapping two still-unknown identities preserves one copy per owner. Actual
    hidden cards are never consulted; a publicly located/remembered card cannot
    be moved into the imagined defense.
    """
    owner=1-v['you'];q=v['players'][owner]
    known=set(memory.get('known',{}))
    known.update(c['id'] for person in v['players'] for z in ('hand','front','back','grave') for c in person.get(z) or [] if c.get('base'))
    hidden_back=[c['id'] for c in q['back'] if c.get('hidden') and c.get('ready') and c['id'] not in known]
    def assign(uid,code):
        donor=next((u for u,c in world.cards.items() if c['owner']==owner and c['base']==code and u not in known),None)
        if donor:
            world.cards[uid]['base'],world.cards[donor]['base']=world.cards[donor]['base'],world.cards[uid]['base']
    defenses=('HJ','HK','DQ','H2','S3','S2') if strategic else ('HJ','HK','S3','S2')
    if hidden_back:assign(hidden_back[0],defenses[index%len(defenses)])
    hand=[u for u in world.players[owner]['hand'] if u not in known]
    if hand:assign(hand[0],'C6')
    return world

def proposals(bot,g,deadline,wide=False):
    v=g.snapshot(bot.player);moves=bot.candidates(v,limit=320);i=bot.player;p=g.players[i]
    # The real validator supplies exact fusion, ritual, counter, recovery and definition branches.
    for u in p['hand']+p['front']+p['back']:
        if stopped(bot,deadline):break
        if g.base(u) not in ('S3','C3','D2','CQ','DQ','H2','HK','DK','S2','C2','H4','D4') and not g.loyal(u):continue
        data=controls(g,i,u)
        for kind,plans in data['actions'].items():
            if kind=='set':continue
            for plan in plans:
                if plan.get('_blind'):continue
                a=dict(type=kind,card=u,**plan)
                if kind=='play' and data['cost_count']:
                    a['cost']=bot.cost_cards(v['players'][i],u,data['cost_count'])
                    pool=[c['id'] for c in v['players'][i]['hand'] if c['id']!=u]
                    options=list(combinations(pool,data['cost_count']))
                    for selected in options[:12]:moves.append(dict(a,cost=list(selected)))
                moves.append(a)
    unique={json.dumps(a,sort_keys=True):a for a in moves};ranked=[]
    for a in unique.values():
        if stopped(bot,deadline):break
        if bot.profile.get('efficient_trades'):
            from hell_strategy import useful_equipment
            if not useful_equipment(v,a):continue
        try:score,reason=bot.assess(v,a)
        except (KeyError,ValueError,TypeError):continue
        if score>-1000:ranked.append((score,a,reason))
    ranked.sort(key=lambda row:row[0],reverse=True)
    return ranked[:32 if wide else 12]

def settle(world,own,enemy,deadline):
    """Resolve through best plausible reactions, including counter-counter chains."""
    declined=set()
    for _ in range(100):
        if stopped(own,deadline):return False
        if world.winner is not None:return True
        if world.prompt:
            actor=world.prompt['actor'];policy=own if actor==own.player else enemy
            values=policy.choose_prompt(world.snapshot(actor))
            try:world.transact(actor,dict(type='choose',prompt=world.prompt['id'],values=values))
            except RuleError:
                q=world.prompt;world.transact(actor,dict(type='choose',prompt=q['id'],values=[o['value'] for o in q['options'][:q['minimum']]]))
            continue
        if not world.stack:return True
        top=world.stack[-1];actor=1-top['actor'];policy=own if actor==own.player else enemy
        stamp=(top['id'],actor)
        if not top.get('cancelled') and stamp not in declined:
            declined.add(stamp);v=world.snapshot(actor);answers=[]
            for a in policy.candidates(v,limit=70):
                try:score,_=policy.assess(v,a)
                except (KeyError,ValueError,TypeError):continue
                if score>=2:answers.append((score,a))
            for _,a in sorted(answers,key=lambda row:row[0],reverse=True)[:12]:
                try:world.transact(actor,a);break
                except RuleError:continue
            else:
                world.timer(world.stack[-1]['deadline']+.001)
            continue
        world.timer(top['deadline']+.001)
    return False

def evaluate(bot,g):
    i=bot.player
    if g.winner is not None:return 100000 if g.winner==i else 0 if g.winner=='draw' else -100000
    if bot.profile.get('efficient_trades'):
        from hell_strategy import evaluate as trade_evaluate
        return trade_evaluate(bot,g)
    v=g.snapshot(i);p=v['players'][i];q=v['players'][1-i]
    score=bot.position(v)*4+(p['hp']-q['hp'])*5
    pressure=sum(max(0,c['attacks']-c['used']) for c in p['front'] if not c['passive'])
    if not q['front'] and not g.blocked(i) and not g.shielded(1-i):score+=min(q['hp'],pressure)*7
    score-=sum(c['attack']*.3 for c in q['front'])
    if bot.profile.get('resource_planning'):
        score+=(reserve_value(v,i)-reserve_value(v,1-i))*bot.profile.get('reserve_weight',6)
        # An unused covered scroll is a stored hand resource, not an extra defender.
        for sign,person in ((-1,p),(1,q)):
            score+=sign*sum((1+bot.value(c)*.12)*bot.profile['weights']['board']*4 for c in person['back'] if c.get('base') and c['category'] not in ('trap','counter') and not c.get('active'))
        borrowed={e['target'] for e in v['effects'] if e['kind']=='borrow'}
        score-=sum((3+c['attack']*.35+bot.value(c)*.15)*bot.profile['weights']['board']*4*(1 if c['used']>=c['attacks'] else .5) for c in p['front'] if c['id'] in borrowed)
        score-=sum(12 for c in p['back'] if c.get('mode')=='spear' and c.get('attacked'))
        guards=sorted(c['attack'] for c in p['front']);damage=0
        for unit in sorted(q['front'],key=lambda c:c['attack'],reverse=True):
            if unit.get('passive'):continue
            if guards:
                if unit['attack']>=guards[0]:guards.pop(0)
            else:damage+=1
        defense=any(c['base']=='C6' and c['category']=='monster' for c in p.get('hand') or []) or any(c.get('base')=='HJ' and c.get('ready') and not c.get('active') for c in p['back'])
        if not defense:score-=damage*12+(1200 if damage>=p['hp'] else 0)
    elif g.turn!=i:score-=8+max(0,len(q['front'])-len(p['front']))*8
    return score

def enemy_turn_value(bot,world,own,enemy,deadline):
    """Bounded opponent continuation, evaluated only in an information-sampled world."""
    immediate=evaluate(own,world)
    for _ in range(bot.profile.get('enemy_turn_actions',5)):
        if stopped(bot,deadline) or world.winner is not None or world.turn==own.player:break
        view=world.snapshot(enemy.player);options=[]
        for action in enemy.candidates(view,limit=90):
            try:score,_=enemy.assess(view,action)
            except (KeyError,TypeError,ValueError):continue
            if score>-1000:options.append((score,action))
        for _,action in sorted(options,key=lambda r:r[0],reverse=True):
            if stopped(bot,deadline):break
            trial=copy.deepcopy(world)
            try:trial.transact(enemy.player,action)
            except RuleError:continue
            if settle(trial,own,enemy,deadline):world=trial
            break
        else:break
    future=evaluate(own,world)
    if world.winner is not None:return future
    return immediate*.5+future*.5

def cached_combination(bot,g,v):
    if v['stack'] or v['prompt'] or v['turn']!=bot.player:return None
    pending=bot.memory.get('continuation',[])
    if not pending:return None
    first=pending[0]
    if first['view']!=view_key(v):bot.memory['continuation']=[];return None
    trial=copy.deepcopy(g)
    try:trial.transact(bot.player,first['action'])
    except RuleError:bot.memory['continuation']=[];return None
    remaining=copy.deepcopy(pending[1:]);bot.memory['continuation']=remaining
    bot.search_stats=dict(nodes=0,depth=len(pending),seconds=0,worlds=0,cached=True,forced_win=False,sampled_win=False,continuation=remaining)
    return [first.get('score',0),copy.deepcopy(first['action']),'地獄組合續行：盤面符合先前規劃並重新驗證合法性']

def budget_fallback(bot,g,v):
    if v['prompt'] or not v['stack'] and v['turn']!=bot.player:return None
    options=[]
    for action in bot.candidates(v,limit=100):
        try:score,reason=bot.assess(v,action)
        except (KeyError,ValueError,TypeError):continue
        if score>(2 if v['stack'] else -1000):options.append((score,action,reason))
    for score,action,reason in sorted(options,key=lambda row:row[0],reverse=True):
        trial=copy.deepcopy(g)
        try:trial.transact(bot.player,action)
        except RuleError:continue
        return [score,action,'地獄時間預算備案：'+reason]
    return None if v['stack'] else [0,dict(type='end'),'地獄時間預算備案：保留資源並結束回合']

def recipe_rows(bot,world,own,enemy,deadline,stats):
    rows=[]
    for title,steps in recipes(own,world.snapshot(own.player)):
        if stopped(bot,deadline):break
        trial=copy.deepcopy(world);path=[];views=[];valid=True
        for step in steps:
            repeat=8 if step==ATTACKS else 1
            for _ in range(repeat):
                if stopped(bot,deadline):valid=False;break
                if trial.winner is not None:break
                view=trial.snapshot(own.player);options=expand(own,trial,step) if isinstance(step,str) or 'observed' in step else [step]
                for action in options:
                    try:trial.transact(own.player,action);break
                    except RuleError:continue
                else:
                    if step!=ATTACKS:valid=False
                    break
                views.append(view_key(view));path.append(action)
                if not settle(trial,own,enemy,deadline):valid=False;break
            if not valid or trial.winner is not None:break
        if not valid or not path:continue
        stats['recipes']+=1;stats['nodes']+=len(path);stats['depth']=max(stats['depth'],len(path))
        penalty=0
        if own.profile.get('efficient_trades'):
            from hell_strategy import sequence_penalty
            penalty=sequence_penalty(world.snapshot(own.player),trial.snapshot(own.player))
        rows.append((evaluate(own,trial)-len(path)*.1-penalty,path[0],'組合模板：'+title,trial,path,views))
    return rows

def search(bot,g,v):
    started=time.perf_counter();budget=min(bot.profile['search_seconds'],bot.profile.get('reaction_seconds',1.3)) if v['stack'] else bot.profile['search_seconds'];final_deadline=started+budget;deadline=started+budget*.82;i=bot.player
    own=model(bot,i);enemy=model(bot,1-i);seed=f'{bot.match_id}:{v["version"]}:{bot.memory.get("decisions",0)}'
    worlds=[belief_game(g,v,bot.memory,seed+':'+str(n)) for n in range(bot.profile['worlds'])]
    for index in range(1,len(worlds)):threat_world(worlds[index],v,bot.memory,index-1,strategic=bot.profile.get('efficient_trades',False))
    stats=dict(nodes=0,depth=0,worlds=len(worlds),seconds=0,forced_win=False,sampled_win=False,verified_worlds=0,enemy_turns=0,recipes=0)
    planned=recipe_rows(bot,worlds[0],own,enemy,min(deadline,started+budget*.28),stats) if bot.profile.get('resource_planning') else []
    roots=proposals(own,worlds[0],deadline,wide=True)
    if not v['stack'] and v['turn']==i and bot.profile.get('resource_planning'):
        hold=(.1,dict(type='end'),'累積資源並預判敵方下一回合')
        roots=[hold]+[r for r in roots if r[1]['type']!='end']
    if not roots and not planned:bot.search_stats=stats;return budget_fallback(bot,g,v)
    best=None;beam=[];terminal=[];base=evaluate(own,worlds[0]);settled_base=copy.deepcopy(worlds[0])
    for row in planned:
        if row[3].winner is None and row[3].turn==i:beam.append(row)
        else:terminal.append(row)
    if v['stack']:
        declining=copy.copy(own)
        if own.profile.get('efficient_trades'):declining.candidates=lambda view,limit=120:[]
        if settle(settled_base,declining,enemy,deadline):base=evaluate(own,settled_base)
    for prior,action,reason in roots:
        if stopped(bot,deadline):break
        world=copy.deepcopy(worlds[0])
        try:world.transact(i,action)
        except RuleError:continue
        if not settle(world,own,enemy,deadline):continue
        score=evaluate(own,world)+prior*.12;stats['nodes']+=1
        if own.profile.get('efficient_trades'):
            from hell_strategy import sequence_penalty
            score-=sequence_penalty(v,world.snapshot(i))
        if action['type']=='end' and bot.profile.get('resource_planning') and not bot.profile.get('efficient_trades'):
            horizon=min(deadline,time.perf_counter()+budget*.12)
            score=enemy_turn_value(bot,copy.deepcopy(world),own,enemy,horizon);stats['enemy_turns']+=1
        # Do not declare a forced win from just one imagined enemy hand.
        if world.winner==i:
            outcomes=[]
            for sample in worlds[1:]:
                trial=copy.deepcopy(sample)
                try:trial.transact(i,action)
                except RuleError:outcomes.append(-100000);continue
                outcomes.append(evaluate(own,trial) if settle(trial,own,enemy,deadline) else base)
            score=min([score]+outcomes)
        row=(score,action,reason,world,[action],[view_key(v)])
        if best is None or score>best[0]:best=row
        if world.winner is None and world.turn==i and not world.stack and not world.prompt:beam.append(row)
        else:terminal.append(row)
    # Re-evaluate leading choices against other hidden-card hypotheses before committing.
    adjusted=[]
    for row in sorted(beam,key=lambda r:r[0],reverse=True)[:bot.profile['beam']]:
        score,action,reason,world,path,views=row;outcomes=[score]
        if len(path)==1 and time.perf_counter()<started+budget*.55:
            for sample in worlds[1:]:
                trial=copy.deepcopy(sample)
                try:trial.transact(i,action)
                except RuleError:outcomes.append(-100000);continue
                if settle(trial,own,enemy,deadline):outcomes.append(evaluate(own,trial))
        adjusted.append((min(outcomes)*.6+sum(outcomes)/len(outcomes)*.4,action,reason,world,path,views))
    beam=sorted(adjusted,key=lambda row:row[0],reverse=True)[:bot.profile['beam']]
    choices=beam+terminal
    if choices:best=max(choices,key=lambda r:r[0])
    fallback=max((r for r in choices if r[0]<99000),key=lambda r:r[0],default=best)
    for depth in range(2,bot.profile['lookahead']+1):
        if stopped(bot,deadline) or not beam:break
        following=[]
        for score,first,reason,world,path,views in beam:
            for prior,action,_ in proposals(own,world,deadline):
                if stopped(bot,deadline):break
                if action['type']=='end':continue
                trial=copy.deepcopy(world)
                try:trial.transact(i,action)
                except RuleError:continue
                if not settle(trial,own,enemy,deadline):continue
                value=evaluate(own,trial)+prior*.08-depth*.35;stats['nodes']+=1;stats['depth']=max(stats['depth'],depth)
                if own.profile.get('efficient_trades'):
                    from hell_strategy import sequence_penalty
                    value-=sequence_penalty(v,trial.snapshot(i))
                row=(value,first,reason,trial,path+[action],views+[view_key(world.snapshot(i))])
                if best is None or value>best[0]:best=row
                if trial.winner is None and trial.turn==i and not trial.prompt and not trial.stack:following.append(row)
            if best and best[0]>99000:break
        # Keep distinct positions, so harmless action order permutations do not exhaust the beam.
        seen=set();beam=[]
        for row in sorted(following,key=lambda r:r[0],reverse=True):
            world=row[3];key=json.dumps([world.turn,world.round,[[p[z] for z in ('front','back','hand','grave')] for p in world.players],[(u,c.get('used'),c.get('definition'),c.get('mode')) for u,c in world.cards.items() if world.locate(u)[1] in ('front','back')]],sort_keys=True)
            if key not in seen:seen.add(key);beam.append(row)
            if len(beam)>=bot.profile['beam']:break
        if best and best[0]>99000:break
    # A winning line from one imagined deal must survive the other hypotheses.
    # Even five passing samples are reported as sampled evidence, never a proof
    # over every legal hidden hand or every possible defensive choice.
    if best and best[3].winner==i:
        outcomes=[];complete=True
        for sample in worlds:
            trial=copy.deepcopy(sample)
            for action in best[4]:
                if trial.winner is not None:break
                if stopped(bot,final_deadline):complete=False;break
                try:trial.transact(i,action)
                except RuleError:complete=False;break
                if not settle(trial,own,enemy,final_deadline):complete=False;break
            stats['verified_worlds']+=1
            outcomes.append(evaluate(own,trial))
            if not complete:break
        stats['sampled_win']=complete and len(outcomes)==len(worlds) and all(value>=100000 for value in outcomes)
        if not stats['sampled_win'] and fallback and fallback[0]<99000:best=fallback
    stats['seconds']=round(time.perf_counter()-started,3);bot.search_stats=stats
    if best is None:return budget_fallback(bot,g,v)
    # A sampled deck can suggest an unavailable recovery/summon result. Consult
    # the real engine only for legal/illegal, never for scoring hidden identities.
    probe=copy.deepcopy(g)
    try:probe.transact(i,best[1])
    except RuleError:
        stats['rejected_simulation_action']=True;stats['continuation']=[]
        return budget_fallback(bot,g,v)
    stats['continuation']=[dict(action=copy.deepcopy(a),view=key,score=best[0]-base) for a,key in zip(best[4][1:],best[5][1:])]
    if v['stack'] and best[0]<=base+.5:return None
    label='地獄' if bot.difficulty=='hell' else '困難組合'
    return [best[0]-base,best[1],f'{label}搜尋 {stats["depth"] or 1} 層／{stats["nodes"]} 節點：'+best[2]]
