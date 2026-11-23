"""Local-only deterministic training journals; public replay snapshots stay separate."""
import copy
import gzip
import json
from pathlib import Path
import random
from unittest.mock import patch
from engine import Game,RuleError
import rules_identity

JOURNAL_SUFFIX='.training.json.gz'


def rule_hashes():
    return rules_identity.rule_hashes(Path(__file__).resolve().parent)


class RecordedRandom(random.Random):
    def __init__(self):super().__init__();self.replay_choices=[]
    def choice(self,sequence):
        value=super().choice(sequence)
        self.replay_choices.append(dict(kind='choice',result=value,candidate_count=len(sequence),index=list(sequence).index(value)))
        return value


def attach_random(game):
    if not isinstance(game.rng,RecordedRandom):
        rng=RecordedRandom();rng.setstate(game.rng.getstate());game.rng=rng


def engine_state(game):
    state=copy.deepcopy({k:v for k,v in game.__dict__.items() if k not in ('rng','replay_id') and not k.startswith('_')})
    names=[p['name'] for p in state['players']]
    for i,p in enumerate(state['players']):p['name']=f'玩家{i}';p['token']=f'training-seat-{i}'
    for n,line in enumerate(state.get('log',[])):
        for i,name in enumerate(names):
            if name:line=line.replace(name,f'玩家{i}')
        state['log'][n]=line
    state['random_state']=game.rng.getstate()
    return state


def restore_state(state):
    state=copy.deepcopy(state)
    if not isinstance(state,dict) or len(state.get('players',[]))!=2 or not isinstance(state.get('cards'),dict):raise ValueError('Invalid private engine state')
    def tuples(value):return tuple(tuples(v) for v in value) if isinstance(value,(list,tuple)) else value
    rng_state=state.pop('random_state');game=Game(0);game.__dict__.update(state);game.rng.setstate(tuples(rng_state))
    for i,p in enumerate(game.players):p['name']=f'玩家{i}';p['token']=f'training-seat-{i}'
    return game


def visible_signature(view):
    fields=('base','suit','rank','category','attack','used','attacks','passive','no_attack','ready','active','mode')
    people=[]
    for p in view['players']:
        row={k:p.get(k) for k in ('hp','normal','damage','hand_count','grave_count','deck')}
        for zone in ('hand','front','back','grave'):
            cards=p.get(zone)
            row[zone]=None if cards is None else [{k:c.get(k) for k in fields if k in c} if not c.get('hidden') else {'hidden':True,'ready':c.get('ready',False)} for c in cards]
            # DJ iterates a Python set. Its discarded cards can be appended in a
            # different order across processes without changing any card/zone.
            if zone=='grave' and row[zone] is not None:row[zone].sort(key=lambda c:json.dumps(c,sort_keys=True))
        people.append(row)
    return dict(turn=view['turn'],round=view['round'],winner=view['winner'],players=people,
                stack=[dict(kind=f['kind'],actor=f['actor'],base=f.get('base'),cancelled=f.get('cancelled',False)) for f in view['stack']],
                prompt=None if not view.get('prompt') else dict(actor=view['prompt']['actor'],minimum=view['prompt'].get('minimum'),maximum=view['prompt'].get('maximum')))


def signatures(game):return [visible_signature(game.snapshot(i)) for i in (0,1)]


def save_private(path,record):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix('.tmp')
    raw=json.dumps(record,ensure_ascii=False,separators=(',',':')).encode()
    temp.write_bytes(gzip.compress(raw,compresslevel=1));temp.replace(path)


def capture_private(path,game,index,actor,action):
    attach_random(game);path=Path(path)
    record=json.loads(gzip.decompress(path.read_bytes())) if path.exists() else dict(format='xuanwar-training-journal',schema=1,engine_hashes=rule_hashes(),initial_state=engine_state(game),initial_index=index,commands=[])
    if index!=record['initial_index']:
        record['commands'].append(dict(index=index,actor=actor,action=copy.deepcopy(action),version=game.version,
                                       at=__import__('time').time(),random_events=copy.deepcopy(game.rng.replay_choices),signature=signatures(game)))
    game.rng.replay_choices.clear();save_private(path,record)


def legacy_initial(record):
    if record.get('partial'):raise ValueError('Partial legacy replay has no initial engine state')
    if any((frame.get('action') or {}).get('blind') for frame in record['frames']):raise ValueError('Legacy blind outcome was not recorded')
    first=record['frames'][0];game=Game(0);game.add_player('玩家0','training-seat-0');game.add_player('玩家1','training-seat-1')
    if first['states'][0]['round']!=0 or first['states'][0]['winner'] is not None:raise ValueError('Legacy initial state is not a standard opening')
    for i,p in enumerate(game.players):
        cards=first['states'][i]['players'][i]
        if cards['front'] or cards['back'] or cards['grave']:raise ValueError('Legacy initial board already has history')
        hand=[c['id'] for c in cards['hand']]
        if any(u not in game.cards for u in hand):raise ValueError('Legacy card identities incompatible')
        initial=[u for u,c in game.cards.items() if c['owner']==i and u not in p['reserve'] and u not in hand]
        seen=set(hand+p['reserve']);draws=[]
        for frame in record['frames'][1:]:
            person=frame['states'][i]['players'][i]
            for card in person['hand']:
                if card['id'] in initial and card['id'] not in seen:draws.append(card['id'])
            seen.update(c['id'] for zone in ('hand','front','back','grave') for c in person.get(zone) or [])
        p['hand']=hand;p['deck']=list(reversed(draws+[u for u in initial if u not in draws]))
    return game


def replay_frames(record,journal=None):
    """Yield verified pre/post states. Reject divergences rather than patching boards."""
    if journal and journal.get('engine_hashes')!=rule_hashes():raise ValueError('Private journal rules differ from this engine')
    game=restore_state(journal['initial_state']) if journal else legacy_initial(record)
    frames=record['frames'];start=journal.get('initial_index',0) if journal else 0;aliases={u:u for u in game.cards}
    commands={item['index']:item for item in journal['commands']} if journal else {}
    def match_at_time(frame):
        pairs=[]
        for actor in (0,1):
            actual=game.snapshot(actor);expected=frame['states'][actor]
            if visible_signature(actual)!=visible_signature(expected):return False
            for zone in ('hand','front','back','grave'):
                old_cards=expected['players'][actor].get(zone) or [];new_cards=list(actual['players'][actor].get(zone) or [])
                if zone=='grave':
                    ordered=[]
                    for old in old_cards:
                        known=aliases.get(old['id']);new=next((c for c in new_cards if c['id']==known and c.get('base')==old.get('base')),None)
                        if new is None:new=next((c for c in new_cards if c.get('base')==old.get('base')),None)
                        if new is None:return False
                        ordered.append(new);new_cards.remove(new)
                    new_cards=ordered
                    pairs.append((actor,[c['id'] for c in ordered]))
                for old,new in zip(old_cards,new_cards):aliases[old['id']]=new['id']
        # Only restore the recorded order of the exact same verified grave set.
        # Never add/remove a card, change a zone, HP, effect or random outcome.
        for actor,order in pairs:game.players[actor]['grave']=order
        for old,new in zip(frame['states'][0]['stack'],game.stack):aliases[old['id']]=new['id']
        if game.prompt and frame['states'][0].get('prompt'):aliases[frame['states'][0]['prompt']['id']]=game.prompt['id']
        return True
    def match(frame):
        # Timed public information must be checked at the recorded instant,
        # even when an archive is read days later. Never keep a mock over yield.
        with patch('engine.time.time',return_value=frame['at']):
            return match_at_time(frame)
    if not match(frames[start]):raise ValueError('Initial snapshot mismatch')
    yield dict(index=start,game=game,actor=None,action=None,before=None,timed=False)
    for index,frame in enumerate(frames[start+1:],start+1):
        actor=frame.get('actor');raw=frame.get('action');before=copy.deepcopy(game)
        command=commands.get(index);timed=False
        if journal and command is None:raise ValueError(f'Missing private command at frame {index}')
        if command and (command['actor']!=actor or command['action']!=raw):raise ValueError(f'Private/public command mismatch at frame {index}')
        def mapped(value):
            if isinstance(value,str):return aliases.get(value,value)
            if isinstance(value,list):return [mapped(v) for v in value]
            if isinstance(value,dict):return {k:mapped(v) for k,v in value.items()}
            return value
        action=mapped(raw) if raw else None
        attach_random(game)
        with patch('engine.time.time',return_value=frame['at']):
            if action and actor in (0,1):game.transact(actor,action)
            # A timer step can change nothing visible: since the 2026-11-15 ruling it may only reopen an immediate
            # window (engine.timer: immediate -> False, new deadline, version + 1). The private journal's version
            # tells that it happened; the version and snapshot checks below still verify the result.
            elif not match(frame) or (command and game.version<command['version']):
                if not game.stack or game.prompt or game.operation:raise ValueError(f'Missing action at frame {index}')
                game.timer(game.stack[-1]['deadline']+.001);timed=True
        if journal and command and game.rng.replay_choices!=command['random_events']:raise ValueError(f'Random outcome mismatch at frame {index}')
        if command and game.version!=command['version']:raise ValueError(f'Private version mismatch at frame {index}')
        game.rng.replay_choices.clear()
        if not match(frame):raise ValueError(f'Snapshot mismatch at frame {index}')
        yield dict(index=index,game=game,actor=actor,action=action,before=before,timed=timed)
