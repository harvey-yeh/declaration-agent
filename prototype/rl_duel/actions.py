"""Hierarchical legal actions, with no heuristic ranking or top-k truncation.

Root -> a card/action group -> its mode/target/material plan -> individual costs.
Prompts also select subsets incrementally. Thus all payment combinations are
reachable without materializing an exponential flat action vector.
"""
import copy
import json
from cards import natural
from card_controls import controls
from engine import RuleError
from .features import CODES,label_card


def canonical(action):
    return json.dumps({k:v for k,v in action.items() if not k.startswith('_')},sort_keys=True)


def groups(game,actor):
    result=[];person=game.players[actor]
    for uid in person['hand']+person['front']+person['back']:
        menu=controls(game,actor,uid)
        for kind,plans in menu['actions'].items():
            choices=[];seen=set()
            def offer(action):
                key=canonical(action)+('|guess' if action.get('_guess_codes') else '')
                if key not in seen:seen.add(key);choices.append(action)
            for params in plans:
                action=dict(type=kind,card=uid,**params)
                if kind=='play':action['_cost_count']=menu['cost_count']
                concealed=params.get('_blind') and params.get('target_zone') in ('hand','grave','back')
                if kind=='play' and concealed and game.base(uid)=='CQ':
                    # A region placeholder is not a completed CQ action: choose
                    # a public card name (or blind draw) in another plan step.
                    guesses=[code for code in CODES if not action.get('suit') or natural(code)=='monster']
                    offer(dict(action,_guess_codes=guesses,_guess_random=True));continue
                offer(action)
                # Blind names are proposed from the public card catalogue, never
                # filtered by the actual identities in an opponent's grave.
                if kind=='play' and params.get('_blind') and params.get('target_zone')=='grave' and game.base(uid) in ('S2','C2','H4','D4'):
                    monster=game.base(uid) in ('H4','D4')
                    codes=[code for code in CODES if (natural(code)=='monster')==monster and (monster or natural(code) not in ('trap','counter'))]
                    offer(dict(action,_guess_codes=codes))
            if choices:result.append(dict(type=kind,card=uid,_plans=choices))
    if not game.stack and actor==game.turn:
        # There is always a legal option to keep resources instead of playing.
        result.append(dict(type='end',_plans=[dict(type='end')]))
    if game.operation:
        if game.operation['actor']==actor:result.append(dict(type='end_operation',_plans=[dict(type='end_operation')]))
    elif game.stack:
        # engine.start_operation needs can_respond(): a card that can be *played* now. release_domain is taken
        # directly in the window (no operation needed), so it alone does not offer start_operation. Same rule as
        # sim/src/decision.cpp (any_play). 2026-11-26: the old ('play','release_domain') test offered a start_operation
        # the engine rejects (concept case human_recover_counter_borrow, u13680/14010/14025/14260/14540).
        if not game.stack[-1].get('immediate') and any(g['type']=='play' for g in result):
            result.append(dict(type='start_operation',_plans=[dict(type='start_operation')]))
        result.append(dict(type='pass',_plans=[dict(type='pass')]))
    return result


def strip_meta(action):return {k:copy.deepcopy(v) for k,v in action.items() if not k.startswith('_')}


def prompt_options(prompt,selected):
    minimum=prompt['minimum'];maximum=prompt['maximum'];options=prompt['options'];out=[]
    if minimum<=len(selected)<=maximum:out.append(dict(type='confirm_prompt'))
    if len(selected)<maximum:
        start=selected[-1]+1 if selected else 0
        for index in range(start,len(options)):
            if len(selected)+1+len(options)-index-1<minimum:continue
            option=options[index]
            out.append(dict(type='pick_prompt',value=option['value'],_index=index,_option_card=label_card(option['label'])))
    return out


def cost_options(game,actor,action,selected):
    pool=[u for u in game.players[actor]['hand'] if u!=action.get('card')]
    required=action['_cost_count'];start=pool.index(selected[-1])+1 if selected else 0
    return [dict(type='select_cost',value=uid) for index,uid in enumerate(pool) if index>=start and len(selected)+1+len(pool)-index-1>=required]


def legal_external(game,actor,action):
    probe=copy.deepcopy(game)
    try:probe.transact(actor,action)
    except RuleError:return False
    return True
