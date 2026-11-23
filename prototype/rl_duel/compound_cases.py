"""Current-rule multi-card diagnostics and reproducible legal solution witnesses.

Witness moves are used only to prove that an exam is solvable. The evaluated
policy receives ordinary actor-visible features and may find any legal solution.
"""
from collections import Counter
import copy
from .concepts import empty,put,position,opponent_choice,run_case


def visible_cards(view):
    return {c['id']:c for p in view['players'] for zone in ('hand','front','back','grave')
            for c in p.get(zone) or [] if not c.get('hidden')}


def matches(action,step,view):
    cards=visible_cards(view)
    if action.get('type')!=step['type']:return False
    if step.get('base') and cards.get(action.get('card'),{}).get('base')!=step['base']:return False
    for key in ('mode','result','name','payment','category','suit','heal'):
        if key in step and action.get(key)!=step[key]:
            if key=='name' and step[key] in action.get('_guess_codes',[]):continue
            return False
    if 'target_base' in step:
        if cards.get(action.get('target'),{}).get('base')!=step['target_base']:return False
    elif step['type']=='attack' and action.get('target'):return False
    if step.get('frame_base'):
        if not any(f['id']==action.get('frame') and f.get('base')==step['frame_base'] for f in view['stack']):return False
    if 'material_codes' in step and Counter(cards.get(u,{}).get('base') for u in action.get('materials',[]))!=Counter(step['material_codes']):return False
    for key in ('sacrifice','new_monster'):  # 棺典復降: which own monster is given up and which enemy monster is answered
        if key+'_base' in step and cards.get(action.get(key),{}).get('base')!=step[key+'_base']:return False
    return True


class ReferencePolicy:
    def __init__(self,steps):self.steps=copy.deepcopy(steps);self.index=0;self.last={}
    def __call__(self,obs):
        phase=obs.context['phase'];cards=visible_cards(obs.view)
        if phase=='prompt':
            wanted=self.last.get('prompt_codes',[]);selected=obs.context.get('selected_codes',[])
            if wanted and Counter(selected)!=Counter(wanted):
                remaining=Counter(wanted)-Counter(selected)
                for i,o in enumerate(obs.options):
                    # DuelEnv offers prompt choices as pick_prompt (value = the option's card id when it is a card).
                    code=cards.get(o.get('value'),{}).get('base') or (o.get('_option_card') or {}).get('base')
                    if o['type'] in ('pick_prompt','select_prompt') and remaining[code]:return i
                raise ValueError(f'Reference prompt choice unavailable: {dict(remaining)}')
            if wanted:self.last={}  # the recorded choice is complete: later prompts are not this step's
            return next((i for i,o in enumerate(obs.options) if o['type']=='confirm_prompt'),0)
        if self.index>=len(self.steps):return opponent_choice(obs)
        step=self.steps[self.index]
        if phase=='cost':
            remaining=Counter(step.get('cost_codes',[]))-Counter(obs.context.get('selected_codes',[]))
            choices=[(i,o) for i,o in enumerate(obs.options) if remaining[cards.get(o.get('value'),{}).get('base')]]
            if not choices:raise ValueError(f'Reference cost unavailable: {step}')
            if len(obs.context.get('selected_codes',[]))+1==obs.context['action']['_cost_count']:
                self.last=step;self.index+=1
            return choices[0][0]
        if phase=='root' and obs.view['stack'] and not step.get('frame_base'):
            # A recorded human line waits for its own pending attack to resolve before the next step (the timer did
            # that in the game); playing the next card at once could remove the attacker (2026-11-13).
            top=obs.view['stack'][-1]
            if top.get('kind')=='attack' and top.get('actor')==obs.actor:
                passing=next((i for i,o in enumerate(obs.options) if o['type']=='pass'),None)
                if passing is not None:return passing
        for i,o in enumerate(obs.options):
            plans=o.get('_plans',[o])
            suitable=next((a for a in plans if matches(a,step,obs.view)),None)
            if suitable is None:continue
            if phase=='plan' or len(plans)==1:
                if not suitable.get('_cost_count') and not suitable.get('_guess_codes'):
                    self.last=step;self.index+=1
            return i
        if obs.view['stack']:
            return next((i for i,o in enumerate(obs.options) if o['type']=='pass'),0)
        raise ValueError(f'Reference action {self.index} unavailable: {step}')


def controlled_opponent(case):
    """The reflect variant responds using only its own visible legal cards."""
    def choose(obs):
        if case.get('opponent')=='reflect_first_attack' and any(f['kind']=='attack' and f['actor']!=obs.actor for f in obs.view['stack']):
            cards=visible_cards(obs.view)
            for i,o in enumerate(obs.options):
                if o['type']=='play' and cards.get(o.get('card'),{}).get('base')=='HJ':return i
        return opponent_choice(obs)
    return choose


def settle_setup(g):
    for _ in range(100):
        if g.prompt:
            q=g.prompt;g.transact(q['actor'],dict(type='choose',prompt=q['id'],values=[o['value'] for o in q['options'][:q['minimum']]]))
        elif g.stack:g.timer(g.stack[-1]['deadline']+.001)
        else:return
    raise ValueError('Cannot settle compound setup')


def compound_cases():
    out=[]
    def add(g,name,title,steps,**meta):
        case=position(g,0,name,'lethal','synthetic:'+name,allows_own_turns=meta.pop('allows_own_turns',1),
                      group='compound',title=title,reference_steps=steps,**meta)
        out.append(case)
    for counter in (False,True):
        g=empty();g.players[0]['hp']=4 if counter else 3;g.players[1]['hp']=4
        for code in ('H6','H8','D8'):put(g,0,code,'front')
        put(g,1,'C10','front');put(g,0,'H5');put(g,0,'S5')
        steps=[dict(type='play',base='H5',mode='spear',target_base='H6'),dict(type='play',base='S5'),
               dict(type='attack',base='H6',target_base='C10')]
        if counter:
            put(g,0,'HK','back',ready=True);put(g,1,'HJ','back',ready=True)
            steps.append(dict(type='play',base='HK',frame_base='HJ'))
        steps.extend(dict(type='attack',base=c) for c in ('H6','H8','H8','D8'))
        add(g,'compound_counter_extra' if counter else 'compound_spear_extra',
            '矛、連擊與聖反反制' if counter else '裝備解場後分配追加攻擊',steps,
            opponent='reflect_first_attack' if counter else 'decline')
    g=empty();g.players[0]['hp']=3;g.players[1]['hp']=5
    for code in ('S8','H8','C8'):put(g,0,code,'front')
    for code in ('S2','H3','S4'):put(g,0,code)
    put(g,0,'S5','grave')
    add(g,'compound_recycle_extra','黑二回收連擊並斬殺五血',
        [dict(type='play',base='S2',target_base='S5',cost_codes=['H3','S4']),dict(type='play',base='S5')]+
        [dict(type='attack',base=c) for c in ('S8','S8','H8','H8','C8')])
    g=empty();g.players[1]['hp']=2
    for c in ('D9','C10'):put(g,0,c,'front')
    put(g,1,'C7','front');put(g,0,'H4');put(g,0,'D8','grave')
    add(g,'compound_revival_finish','先解場，再復活補足斬殺',[
        dict(type='attack',base='D9',target_base='C7'),dict(type='attack',base='C10'),
        dict(type='play',base='H4',target_base='D8'),dict(type='attack',base='D8')])
    g=empty();g.players[0]['hp']=3;g.players[1]['hp']=2
    for c in ('S8','H8'):put(g,0,c,'front',used=1)
    for c in ('S2','H3','D3'):put(g,0,c)
    put(g,0,'SK','grave')
    add(g,'compound_recycle_time','黑二回收時女、刷新攻擊收尾',[
        dict(type='play',base='S2',target_base='SK',cost_codes=['H3','D3']),dict(type='play',base='SK'),
        dict(type='attack',base='S8'),dict(type='attack',base='H8')],allows_own_turns=2)
    g=empty();a=put(g,0,'S6','front');b=put(g,0,'S7','front');scroll=put(g,0,'S3')
    g.transact(0,dict(type='play',card=scroll,result='S9',materials=[a,b]));settle_setup(g)
    fusion=next(u for u in g.players[0]['front'] if g.base(u)=='S9');g.cards[fusion]['used']=1
    put(g,0,'H8','front',used=1);put(g,0,'C3');put(g,0,'S5')
    g.players[0]['hp']=3;g.players[1]['hp']=4
    add(g,'compound_split_extra','原素材解合後追加攻擊',[
        dict(type='play',base='C3',mode='split',target_base='S9'),dict(type='play',base='S5')]+
        [dict(type='attack',base=c) for c in ('S6','S6','S7','S7')])
    return out


def verify_reference(case):
    policy=ReferencePolicy(case['reference_steps'])
    result=run_case(case,policy,opponent=controlled_opponent(case))
    if not result['passed'] or result['error'] or result['truncated']:
        raise ValueError(f'Invalid compound solution: {case["id"]}: {result}')
    return result
