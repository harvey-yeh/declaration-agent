"""Complete real-engine games, with separate trajectories for each learning seat."""
import copy
import gzip
import json
from pathlib import Path
import random
import time
import numpy as np
import torch
from cards import named_nonmonster
from ai_lab import LabStore,load_policy
from ai_player import Opponent
from .checkpoint import load
from .environment import DuelEnv
from .features import encode_state,CODE_INDEX
from .network import BELIEF_ZONES
from .ppo import advantages
from .devices import resolve
from .protocol import DEFAULT,discount_steps
from .actions import legal_external
from .tips import Tips

ROOT=Path(__file__).resolve().parents[1]
BASELINE_ADAPTER_VERSION=6
# Training-only starts from a recorded midgame against the frozen Hell opponent:
# human winning games, or the learner's own lost validation games ("hard").
MIDGAME={'human':'human_midgame','hard':'loss_replay'}
# Grave recoveries; the engine rejects a target of the wrong current category.
RECOVERY=('H4','D4','S2','C2')


def legacy_legal_choice(env,bot,view,action):
    """Keep frozen rankings; reject impossible searches of the actor's own deck
    and grave recoveries the rules refuse.

    Frozen belief/continuation plans can contain a DQ or D2 deck search whose
    result has already left the actor's deck. Check only that actor's resources;
    never probe a blind opponent target to discover its hidden identity.
    """
    own=view['players'][bot.player]
    source=next((c for zone in ('hand','back','front') for c in own.get(zone) or [] if c.get('id')==action.get('card')),None)
    if not source:return action
    base=source['base']
    if (action.get('type')!='play' or base not in RECOVERY) and not public_legal(env,bot,view,action):
        # New rule legality (last-HP costs, existing domain, shield refresh) is
        # public. Preserve the frozen policy's ranking among remaining moves.
        choices=[]
        for candidate in bot.candidates(view,limit=100):
            if candidate==action or not public_legal(env,bot,view,candidate):continue
            try:score,_=bot.assess(view,candidate)
            except (ValueError,TypeError,KeyError):continue
            choices.append((score,candidate))
        fallback='end_operation' if (view.get('operation') or {}).get('actor')==bot.player else 'pass' if view['stack'] else 'end'
        replacement=copy.deepcopy(max(choices,key=lambda item:item[0])[1]) if choices else dict(type=fallback)
        bot.memory.setdefault('legality_repairs',[]).append(dict(reason='public legality under v1.12.0',rejected=copy.deepcopy(action),replacement=copy.deepcopy(replacement)))
        return replacement
    if action.get('type')!='play':return action
    if base in RECOVERY:
        # A blind name can hit a grave card whose definition changed its category
        # (card01 seed 1000001092: D4 named C8 defined as a scroll). Submitting it
        # gives a human the same rejection; alternatives are tried only when they
        # name a visible card, so no hidden grave is probed for the replacement.
        if legal_external(env.game,bot.player,action):return action
        visible=lambda candidate:candidate.get('target') is not None and not candidate.get('name') and not candidate.get('blind')
        return replace(env,bot,view,action,lambda candidate:visible(candidate) and legal_external(env.game,bot.player,candidate),base+' recovery rejected by the rules')
    if base!='DQ' and not(base=='D2' and action.get('mode')=='deck'):return action
    deck=env.game.players[bot.player]['deck']
    codes={env.game.base(u) for u in deck if env.game.rank(u) in (9,10)} if base=='DQ' else {env.game.base(u) for u in deck}&{'D6','D7','D8'}
    if action.get('result') in codes and (base=='DQ' or len(own['front'])<3):return action
    # Every D2 mode uses only its owner's deck/hand/field. Isolated legality
    # checking is safe here, including alternate hand/ritual modes; it must
    # not be generalized to opponent blind guesses.
    keep=(lambda candidate:candidate.get('result') in codes) if base=='DQ' else (lambda candidate:legal_external(env.game,bot.player,candidate))
    return replace(env,bot,view,action,keep,base+' search result absent from own deck or field full')


def public_legal(env,bot,view,action):
    own=view['players'][bot.player]
    source=next((c for zone in ('hand','back','front') for c in own.get(zone) or [] if c.get('id')==action.get('card')),None)
    base=source['base'] if source else ''
    hp_cost=2 if base in ('H2','SK','S5') or base=='CQ' and action.get('payment','hand')=='hp' else 1 if base in ('S4','C4','DQ','HK','DK') else 0
    if action.get('type')!='play':hp_cost=0
    if hp_cost and own['hp']<=hp_cost:return False
    if action.get('type')=='play':
        is_effect=base in ('C6','C8') and source.get('category')=='monster' or action.get('mode')=='builtin'
        if source and any(c.get('id')==source['id'] for c in own['hand']) and not is_effect and len(own['back'])>=5:return False
        if base=='CQ' and action.get('suit') and (action.get('target_zone')=='back' or named_nonmonster(action.get('name'))):return False
    visible={c['id'] for p in view['players'] for zone in ('hand','front','back','grave') for c in p.get(zone) or [] if c.get('id') and not c.get('hidden')}
    hidden=bool(action.get('name') or action.get('blind') or action.get('_blind') or action.get('target') and action['target'] not in visible)
    if hidden:return True  # never use the real hidden world as a legality oracle
    return legal_external(env.game,bot.player,action)


def replace(env,bot,view,action,keep,reason):
    """The frozen policy's best-ranked alternative for the same card, else end/pass."""
    legal=[]
    for candidate in bot.candidates(view,limit=100):
        if candidate.get('type')!='play' or candidate.get('card')!=action['card'] or not keep(candidate):continue
        try:score,_=bot.assess(view,candidate)
        except (ValueError,TypeError,KeyError):continue
        legal.append((score,candidate))
    fallback='end_operation' if (view.get('operation') or {}).get('actor')==bot.player else 'pass' if view['stack'] else 'end'
    replacement=copy.deepcopy(max(legal,key=lambda item:item[0])[1]) if legal else dict(type=fallback)
    bot.memory.setdefault('legality_repairs',[]).append(dict(reason=reason,rejected=copy.deepcopy(action),replacement=copy.deepcopy(replacement)))
    return replacement


class Teacher:
    def __init__(self,knowledge,actor,seed):
        self.bot=Opponent('hard',LabStore(knowledge),'rl-teacher',player=actor,seed=seed)

    def choose(self,env,obs):
        bot=self.bot;view=obs.view;bot.observe(view);phase=obs.context['phase']
        if phase=='prompt':
            preferred=bot.choose_prompt(view);chosen=env.pending['selected'];options=view['prompt']['options']
            left=[i for i,o in enumerate(options) if o['value'] in preferred and i not in chosen]
            for index,option in enumerate(obs.options):
                if left and option.get('_index')==min(left):return index
                if not left and option['type']=='confirm_prompt':return index
            return 0
        if phase=='cost':
            action=env.pending['action'];preferred=bot.cost_cards(view['players'][obs.actor],action['card'],action['_cost_count'])
            return next((i for i,o in enumerate(obs.options) if o.get('value') in preferred),0)
        def score(action):
            if action['type']=='pass':return 2
            if action['type']=='start_operation':return -100
            if action['type']=='end_operation':return 1
            action=copy.deepcopy(action)
            if action.get('_cost_count'):action['cost']=bot.cost_cards(view['players'][obs.actor],action['card'],action['_cost_count'])
            try:return bot.assess(view,action)[0]
            except (ValueError,TypeError,KeyError):return -10000
        values=[max(score(plan) for plan in choice['_plans']) if phase=='root' else score(choice) for choice in obs.options]
        return max(range(len(values)),key=values.__getitem__)


def legacy_action(env,bot,obs):
    view=obs.view;bot.observe(view)
    if env.game.prompt:return dict(type='choose',prompt=env.game.prompt['id'],values=bot.choose_prompt(view))
    key=(view['round'],view['turn'])
    if bot.turn_key!=key:bot.turn_key=key;bot.turn_actions=0
    if bot.turn_actions>=80 and not view['stack'] and view['turn']==bot.player:return dict(type='end')
    choice=bot.select(env.game,view)
    if choice is None:return dict(type='pass' if env.game.stack else 'end')
    return legacy_legal_choice(env,bot,view,choice[1])


def blind_named(obs,choice):
    """The executed action names or randomly picks a card in a zone hidden from its actor."""
    action=choice if obs.context['phase']=='plan' else obs.context.get('action') or {}
    who=action.get('target_player');zone=action.get('target_zone')
    if not (action.get('name') or action.get('blind')) or who not in (0,1) or zone not in ('hand','grave','back'):return False
    cards=obs.view['players'][who].get(zone)
    return cards is None or zone=='back' and any(c.get('hidden') for c in cards)


def advance(env,obs,index):
    """env.step, except a blind guess the rules refuse because of hidden state.

    The legal-option list cannot exclude such names without reading hidden cards
    (card01 seed 1000024994: C2 named CQ, defined as a creature in the hidden
    grave). The refused guess forfeits this decision - pass / end the operation /
    end the turn - with no retry, so nothing hidden is probed or learned."""
    choice=obs.options[index];following=env.step(index,obs)
    if not (env.error or '').startswith('rejected_action') or not blind_named(obs,choice):return following
    env.trace[-1]['type']='guess_rejected';env.truncated=False;env.error=None;g=env.game;actor=obs.actor
    fallback='pass' if g.stack else 'end_operation' if (g.operation or {}).get('actor')==actor else 'end'
    return env.external_step(actor,dict(type=fallback))


def hidden_labels(game,actor):
    """Training label only - the opponent's true cards per BELIEF_ZONES as code indexes.
    Stored on the PPO row after the policy has chosen; never part of any observation."""
    opponent=game.players[1-actor]
    return tuple(sorted(CODE_INDEX[game.cards[u]['base']] for u in opponent[zone] if game.cards[u].get('base') in CODE_INDEX and CODE_INDEX[game.cards[u]['base']]<52)
                 for zone in BELIEF_ZONES)


def episode(case):
    if case.get('evaluation') and (case.get('human_position') is not None or case.get('mode') in MIDGAME):
        raise ValueError('Formal evaluation must start from a standard opening')
    torch.set_num_threads(1)
    device=resolve(case.get('inference_device','cpu'))
    model,payload=load(case['checkpoint']);model.to(device).eval()
    # A past policy is only an opponent; it may predate a recorded rules switch of this run.
    historical=load(case['historical'],strict_engine=False)[0].to(device).eval() if case.get('historical') else None
    knowledge=json.loads((ROOT/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'))
    seat=case['seat'];seed=case['seed'];mode=case.get('mode','self');warmup=mode=='warmup'
    teachers=[Teacher(knowledge,i,seed+i) for i in (0,1)]
    baseline=None
    if mode=='baseline' or mode in MIDGAME:
        cls=load_policy(ROOT/'baselines/hell_v1_9_1');baseline=cls('hell',LabStore(knowledge),f'paired-seed-{seed}',player=1-seat,seed=seed*2+1-seat)
        budget=case.get('baseline_budget',4);baseline.profile=dict(baseline.profile,search_seconds=budget,reaction_seconds=budget*.4,delay=0)
    torch.manual_seed(seed*2+seat)
    env=DuelEnv(seed,case['hp'],seat,max_decisions=case.get('max_decisions',4000),opponent_hp=case.get('opponent_hp',10))
    initial_state=None
    if mode in MIDGAME:
        from .human import midgame
        from replay_journal import engine_state
        game,memories=midgame(case['human_position'],seed,seat)
        initial_state=engine_state(game)
        env=DuelEnv(seed,game.players[seat]['hp'],seat,max_decisions=case.get('max_decisions',4000),game=game)
        env.memories=memories;env.observe_all()
    start_hps=[p['hp'] for p in env.game.players]
    learning={0,1} if mode in ('self','warmup') else {seat};trajectories=[[],[]]
    # Memory networks (2026-11-13): one session memory per seat the model plays; swapped in before each decision.
    sessions={}
    def remember(net,actor):
        if not getattr(net,'memory',0):return
        if (id(net),actor) not in sessions:net.begin_session();sessions[(id(net),actor)]=net.session
        net.session=sessions[(id(net),actor)]
    def remembered(net,actor):
        if getattr(net,'memory',0):sessions[(id(net),actor)]=net.session
    tips=Tips(learning);tip_weight=case.get('tips',0.);hold_weight=case.get('hold',0.);tip_weights=case.get('tip_weights') or {}
    tip_rewards=case.get('tip_rewards') or {}
    def credit(pairs):
        # Per-item weights (tips.ITEMS) override the shared tips / hold weights; a bonus (+) uses
        # the item's fixed reward weight when one is set, a penalty (-) its tuned weight.
        for row,sign,*kind in pairs:
            item=kind[0] if kind else None
            if sign>0 and item in tip_rewards:weight=tip_rewards[item]
            else:weight=tip_weights.get(item,hold_weight if item=='hold' else tip_weight)
            row['tip']=row.get('tip',0.)+sign*weight
    obs=env.observation();started=time.perf_counter();deadline=case.get('max_seconds',1200)
    while obs is not None:
        credit(tips.observe(env.game));credit(tips.close_turns(env.game))
        if case.get('stop_file') and Path(case['stop_file']).exists():env.truncated=True;env.error='stop_requested';break
        if time.perf_counter()-started>deadline:env.truncated=True;env.error='episode_time_limit';break
        actor=obs.actor
        if baseline and actor!=seat:
            action=legacy_action(env,baseline,obs);view=obs.view
            obs=env.external_step(actor,action)
            if env.error:
                env.trace.append(dict(actor=actor,type='rejected',action=copy.deepcopy(action),reason=env.error,policy='frozen_baseline'))
            if not env.error:
                baseline.memory['decisions']+=1;baseline.last_action=copy.deepcopy(action);baseline.record_combination(view,action)
                if action['type'] not in ('choose','pass'):baseline.turn_actions+=1
            continue
        if actor not in learning:
            if historical:remember(historical,actor);index=historical.act(obs)[0];remembered(historical,actor)
            else:index=teachers[actor].choose(env,obs)
            obs=advance(env,obs,index);continue
        remember(model,actor);index,logp,value=model.act(obs,deterministic=case.get('deterministic',False));remembered(model,actor)
        if warmup:index=teachers[actor].choose(env,obs)
        row=dict(state=obs.state,actions=obs.actions,choice=index,logp=logp,value=value,
            potential=env.potential(actor,case.get('shaping',.05)),version=env.game.version,reward=0.,terminal=False,elapsed=0,decision_steps=0,
            belief=hidden_labels(env.game,actor))
        trajectories[actor].append(row);trace_start=len(env.trace)
        option=obs.options[index];pre=tips.before(env.game,actor,obs.view)
        # Decision-time advice: options the player's rules rule out here, for PPO's advice loss.
        row['advice']=tips.advise(env.game,obs,pre);tips.complied(row['advice'],index)
        if obs.context['phase']=='cost':credit(tips.discard(row,obs.view,obs.options,index))
        obs=advance(env,obs,index)
        row['decision_steps']=int(any(c.get('actor')==actor and c['type'] in ('action','pass') for c in env.trace[trace_start:]))
        credit(tips.acted(env.game,actor,row,env.trace[trace_start:],option,pre))
        tips.spent(env.game,actor,row,env.trace[trace_start:],pre)
    credit(tips.observe(env.game));credit(tips.finish(env.game))
    if env.game.winner is not None:credit(tips.close_turns(env.game,final=True))  # a cut-off game leaves its last turn unjudged
    winner=env.game.winner;rows=[];gamma=case.get('gamma',DEFAULT['gamma'])
    clock=case.get('gae_clock',DEFAULT['gae_clock']);lam=case.get('gae_lambda',case.get('lam',DEFAULT['gae_lambda']))
    for actor in learning:
        trajectory=trajectories[actor]
        if not trajectory:continue
        end_view=env.game.snapshot(actor);end_view['known_materials']=copy.deepcopy(env.memories[actor].fusion_materials)
        bootstrap=0. if winner is not None else model.value(encode_state(end_view,env.memories[actor]))
        for index,row in enumerate(trajectory):
            last=index==len(trajectory)-1;following=trajectory[index+1] if not last else None
            version=following['version'] if following else env.game.version
            row['elapsed']=max(0,version-row['version']);row['terminal']=last and winner is not None
            next_potential=following['potential'] if following else 0. if winner is not None else env.potential(actor,case.get('shaping',.05))
            discount=0. if row['terminal'] else gamma**discount_steps(row,clock)
            row['reward']=discount*next_potential-row['potential']+row.get('tip',0.)
            if row['terminal']:row['reward']+=1. if winner==actor else 0. if winner=='draw' else -1.
        if not warmup:advantages(trajectory,bootstrap,gamma,lam,clock,upgo=case.get('upgo',False))
        rows.extend(trajectory)
    result=env.result();result.update(mode=mode,seconds=round(time.perf_counter()-started,3),model_hash=payload['weight_hash'],samples=len(rows),inference_device=str(device))
    result.update(opponent_start_hp=start_hps[1-seat],start_kind=MIDGAME.get(mode,'standard_opening'))
    if mode=='human':
        p=case['human_position'];result['human_start']=dict(source=p['source'],frame=p['frame'],stage=p['stage'])
    if mode=='hard':result['hard_start']=dict(case['human_position']['source'])
    result['credit_assignment']=dict(gae_clock=clock,gamma=gamma,gae_lambda=lam,upgo=case.get('upgo',False),tips=tip_weight,hold=hold_weight,tip_weights=dict(tip_weights),tip_rewards=dict(tip_rewards))
    result['tips']=dict(tips.counts)
    if baseline:
        result['baseline_adapter_version']=BASELINE_ADAPTER_VERSION
        result['baseline_legality_repairs']=copy.deepcopy(baseline.memory.get('legality_repairs',[]))
    if case.get('trace_path'):
        path=Path(case['trace_path']);path.parent.mkdir(parents=True,exist_ok=True)
        record=dict(result=result,commands=env.trace)
        if initial_state is not None:record['initial_state']=initial_state
        with gzip.open(path,'wt',encoding='utf-8') as handle:json.dump(record,handle,ensure_ascii=False)
    if case.get('evaluation'):rows=[]
    return dict(result=result,rows=rows)
