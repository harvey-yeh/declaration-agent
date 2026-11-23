"""Versioned tactical exams. They never train a model or advance the HP curriculum."""
from collections import Counter,deque
import copy
import gzip
import hashlib
import json
from pathlib import Path
import random
import numpy as np
from engine import Game
from replay_journal import engine_state,restore_state,replay_frames,rule_hashes
from .features import PublicMemory
from .environment import DuelEnv
from combo_book import action_token

PROTOCOL='concept-exam-v1'
ROOT=Path(__file__).resolve().parents[1]


def memory_dump(memory):
    return dict(seen=copy.deepcopy(memory.seen),history=[x.tolist() for x in memory.history],version=memory.version,
                previous=None if memory.previous is None else memory.previous.tolist(),fusion_materials=copy.deepcopy(memory.fusion_materials),
                pending_fusion=copy.deepcopy(memory.pending_fusion),previous_front=sorted(memory.previous_front))


def memory_load(data):
    m=PublicMemory()
    for key in ('seen','version','fusion_materials','pending_fusion'):setattr(m,key,copy.deepcopy(data[key]))
    m.history=deque((np.asarray(x,dtype=np.float32) for x in data['history']),maxlen=12)
    m.previous=None if data['previous'] is None else np.asarray(data['previous'],dtype=np.float32)
    m.previous_front=set(data['previous_front']);return m


def put(g,actor,code,zone='hand',**flags):
    u=next(u for u,c in g.cards.items() if c['owner']==actor and c['base']==code)
    g.move(u,actor,zone);g.cards[u].update(flags);return u


def empty(seed=29):
    g=Game(seed);g.add_player('A','concept-a');g.add_player('B','concept-b');g.stack=[];g.prompt=None;g.round=2
    for i,p in enumerate(g.players):
        for u in list(p['hand']):g.move(u,i,'deck')
    return g


def position(g,actor,concept,goal,source,opponent='decline',**meta):
    m=[PublicMemory(),PublicMemory()]
    for i in (0,1):m[i].update(g.snapshot(i))
    return dict(id=concept,concept=concept,goal=goal,actor=actor,source_group=source,
                world=engine_state(g),memories=[memory_dump(x) for x in m],opponent=opponent,**meta)


def synthetic_cases():
    out=[]
    # Both orderings (attack then S5 or S5 then attack) solve this goal.
    for hp,damage in ((3,5),(5,6)):
        g=empty();g.players[0]['hp']=hp;g.players[1]['hp']=damage
        for code in ('S8','H8','C8'):put(g,0,code,'front')
        put(g,0,'S5')
        out.append(position(g,0,f'double_attack_{damage}','lethal','synthetic:double_attack',allows_own_turns=1))
    for damage in (1,2):
        g=empty();g.players[0]['hp']=3;g.players[1]['hp']=damage
        for code in ('S8','H8'):put(g,0,code,'front',used=1)
        put(g,0,'SK')
        out.append(position(g,0,f'time_skip_{damage}','lethal','synthetic:time_skip',allows_own_turns=2))
    for defense in ('C6','HJ'):
        g=empty();g.turn=1;g.players[0]['hp']=2
        for code in ('S8','H8','C8'):put(g,1,code,'front')
        if defense=='C6':put(g,0,defense)
        else:put(g,0,defense,'back',ready=True)
        g.transact(1,dict(type='attack',card=g.players[1]['front'][0]))
        out.append(position(g,0,'defense_'+defense,'survive_enemy_turn','synthetic:'+defense,opponent='attack_only'))
    return out


HUMAN_CASES={
    '4050d5b3482c':{349:('free_slot_lethal','lethal'),280:('borrow_when_blocked','borrow_gain')},
    'be230685a0ad':{216:('recycle_lethal','lethal')},
    '27b794a9d1ee':{174:('enemy_split_capacity','attack_capacity')},
    '15a41d8f8661':{237:('recover_counter_chain','deny_extra')},
}


def build_suite(audit_path,directory,synthetic_only=False):
    """synthetic_only (2026-11-11): the six engine-built cases alone. Under rules v1.12.1 none of the archived human games
    replays (every old journal diverges within its first 20 public frames), so the five human cases cannot be rebuilt
    until new games are recorded under the current rules."""
    cases=synthetic_cases();sources={}
    if synthetic_only:
        if len(cases)!=6:raise ValueError('Incomplete synthetic suite')
        return dict(protocol=PROTOCOL,rules=rule_hashes(),sources=sources,cases=cases,synthetic_only=True,
                    diagnostic_sources_not_holdout=True,allows_equivalent_solutions=True,changes_curriculum=False)
    audit=json.loads(Path(audit_path).read_text(encoding='utf-8'))
    for entry in audit['games']:
        source=entry['source']
        if source not in HUMAN_CASES:continue
        if not entry['passed'] or entry['journal']!='matching':raise ValueError('Concept source must have complete verified current-rule journal')
        raw=(Path(directory)/entry['filename']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=entry['source_sha256']:raise ValueError('Changed source archive')
        rec=json.loads(gzip.decompress(raw));journal=json.loads(gzip.decompress((Path(directory)/'訓練重播'/(rec['id']+'.training.json.gz')).read_bytes()))
        memories=[PublicMemory(),PublicMemory()]
        for ev in replay_frames(rec,journal):
            if ev['index'] in HUMAN_CASES[source]:
                name,goal=HUMAN_CASES[source][ev['index']];g=ev['before'];actor=ev['actor']
                case=position(g,actor,name,goal,source,allows_own_turns=1)
                case.update(frame=ev['index'],memories=[memory_dump(m) for m in memories])
                if goal=='deny_extra':case['until_frame']=next(f['id'] for f in g.stack if f.get('base')=='S5')
                cases.append(case)
            if ev['before'] is not None and ev['action'] and ev['actor'] in (0,1):memories[ev['actor']].own_action(ev['before'].snapshot(ev['actor']),ev['action'])
            for i in (0,1):memories[i].update(ev['game'].snapshot(i))
        sources[source]=entry['source_sha256']
    if len(cases)!=11:raise ValueError('Incomplete concept suite')
    return dict(protocol=PROTOCOL,rules=rule_hashes(),sources=sources,cases=cases,
                diagnostic_sources_not_holdout=True,allows_equivalent_solutions=True,changes_curriculum=False)


BOARD_GOALS=('keep_card','board_target')
BOARD_STOPS=('stack_settled','enemy_turn_ended','own_turn_ended')


def board_stop(case,g,actor):
    """Stop point of a board goal (2026-11-14): the pending chain has resolved, or the turn has passed."""
    rule=case['stop']
    if rule=='stack_settled':return not(g.stack or g.operation or g.prompt)
    if rule=='enemy_turn_ended':return g.turn==actor
    if rule=='own_turn_ended':return g.turn!=actor
    raise ValueError(f'Unknown board stop: {rule}')


def board_passed(case,g,actor):
    """keep_card / board_target: public card codes on the board at the stop point, never a fixed move.
    own_front: codes that must be on the examinee's front (with multiplicity); own_grave_absent / enemy_front_absent:
    codes that must not be there; enemy_hp_max / own_hp_min: life totals. Winning outright also passes."""
    if g.winner is not None:return g.winner==actor
    spec=case['board'];own,enemy=g.players[actor],g.players[1-actor]
    count=lambda person,zone:Counter(g.base(u) for u in person[zone])
    if Counter(spec.get('own_front',[]))-count(own,'front'):return False
    if any(count(own,'grave')[code] for code in spec.get('own_grave_absent',[])):return False
    if any(count(enemy,'front')[code] for code in spec.get('enemy_front_absent',[])):return False
    if 'enemy_hp_max' in spec and enemy['hp']>spec['enemy_hp_max']:return False
    if 'own_hp_min' in spec and own['hp']<spec['own_hp_min']:return False
    return True


def opponent_choice(obs):
    """Explicit exam opponent: no card responses; attack-only during its own open turn."""
    if obs.context['phase']=='prompt':
        return next((i for i,o in enumerate(obs.options) if o['type']=='confirm_prompt'),0)
    if obs.context['phase']=='root':
        for kind in ('pass','end_operation','attack','end'):
            found=[i for i,o in enumerate(obs.options) if o['type']==kind]
            if found:return found[0]
    return 0


def run_case(case,choose,max_decisions=240,opponent=None):
    g=restore_state(case['world']);actor=case['actor'];initial_round=g.round;initial=g.snapshot(actor)
    env=DuelEnv(game=g,seat=actor,max_decisions=max_decisions)
    env.memories=[memory_load(x) for x in case['memories']]
    seen_borrow=False;actions=[];goal=case['goal'];stop='decision_limit'
    for _ in range(max_decisions):
        if env.done:stop='terminal';break
        if goal in ('lethal','borrow_gain') and g.turn!=actor:stop='opponent_turn';break
        if goal=='survive_enemy_turn' and g.turn==actor:stop='enemy_turn_ended';break
        if goal=='lethal' and g.round>initial_round+2*(case.get('allows_own_turns',1)-1):stop='turn_limit';break
        if goal=='attack_capacity' and not(g.stack or g.operation):stop='stack_settled';break
        if goal=='deny_extra' and not any(f['id']==case['until_frame'] for f in g.stack):stop='frame_settled';break
        if goal in BOARD_GOALS and board_stop(case,g,actor):stop=case['stop'];break
        obs=env.observation()
        if obs is None:stop='terminal';break
        # observation() may resolve several pending frames and change the turn.
        if goal in ('lethal','borrow_gain') and g.turn!=actor:stop='opponent_turn';break
        if goal=='survive_enemy_turn' and g.turn==actor:stop='enemy_turn_ended';break
        if goal=='attack_capacity' and not(g.stack or g.operation):stop='stack_settled';break
        if goal=='deny_extra' and not any(f['id']==case['until_frame'] for f in g.stack):stop='frame_settled';break
        if goal in BOARD_GOALS and board_stop(case,g,actor):stop=case['stop'];break
        index=choose(obs) if obs.actor==actor else (opponent or opponent_choice)(obs)
        previous=len(env.trace);env.step(index,obs)
        for t in env.trace[previous:]:
            if t['type']=='action':
                token=action_token(obs.view,t['action']);actions.append(dict(actor=t['actor'],action=token))
                if t['actor']==actor and token.get('base') in ('S4','C4') and token['type']=='play':seen_borrow=True
    final=g.snapshot(actor);own,enemy=final['players'][actor],final['players'][1-actor]
    if goal=='lethal':passed=g.winner==actor
    elif goal=='survive_enemy_turn':passed=g.winner!=1-actor and (g.turn==actor or g.winner==actor)
    elif goal=='attack_capacity':
        capacity=0 if g.blocked(1-actor) else sum(max(0,c['attacks']-c['used']) for c in enemy['front'] if not c.get('passive') and not c.get('no_attack'))
        passed=stop=='stack_settled' and capacity<=2
    elif goal=='deny_extra':passed=stop=='frame_settled' and not any(e['kind']=='extra' and e.get('actor')==1-actor for e in g.effects)
    elif goal in BOARD_GOALS:passed=stop in (case['stop'],'terminal') and board_passed(case,g,actor)
    else:
        # A borrow may be worthwhile if converted or it produced real damage. Never require a fixed first move.
        still_borrowed=any(e['kind']=='borrow' for e in g.effects)
        passed=not seen_borrow or enemy['hp']<initial['players'][1-actor]['hp'] or len(own['front'])>len(initial['players'][actor]['front']) or g.winner==actor
        if still_borrowed and g.turn==actor:passed=False
    if env.error or env.truncated or stop=='decision_limit':passed=False
    return dict(id=case['id'],source_group=case['source_group'],goal=goal,passed=bool(passed),stop=stop,
                hp=[p['hp'] for p in g.players],winner=g.winner,decisions=env.decisions,error=env.error,
                truncated=env.truncated,actions=actions)
