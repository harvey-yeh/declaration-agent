"""Round feedback: what the champion's lost validation games have in common, and
late-turn starts from them for training. Each actor's public memory is rebuilt by
replaying the recorded commands; the hidden state stays in the engine only."""
from collections import Counter
import gzip
import json
from pathlib import Path
import statistics

LATE_TURNS=3  # learner turn starts kept per lost game, counted back from the end
POOL_ROUNDS=3  # rounds of positions kept in the training pool
POOL_LIMIT=400


def replay(record):
    """Yield (event, game, env) while re-executing a trace; event 'turn' marks a learner turn start."""
    from engine import Game
    from replay_journal import restore_state
    from .environment import DuelEnv
    result=record['result'];seat=result['learner_seat']
    if 'initial_state' in record:game=restore_state(record['initial_state'])
    else:
        game=Game(result['seed']);game.add_player('A','rl-simulation-a');game.add_player('B','rl-simulation-b')
        game.players[seat]['hp']=result['start_hp'];game.players[1-seat]['hp']=result.get('opponent_start_hp',10)
    env=DuelEnv(game=game);seen=set()
    for command in record['commands']:
        key=(game.round,game.turn)
        if game.winner is None and game.turn==seat and not (game.stack or game.prompt or game.operation) and key not in seen:
            seen.add(key);yield 'turn',game,env
        kind=command['type'];before=[p['hp'] for p in game.players]
        if kind=='timer':game.timer(game.stack[-1]['deadline']+.001);env.observe_all()
        elif kind=='action':env.execute(command['actor'],command['action'])
        elif kind=='pass':env.execute(command['actor'],dict(type='pass'))
        elif kind=='rejected':return
        else:continue
        yield ('step',command,key,before),game,env
    if game.winner!=result['winner'] or [p['hp'] for p in game.players]!=result['hp']:raise ValueError('Replay result mismatch')


def study(path):
    """One validation trace: late learner-turn positions and the opponent cards of damaging turns."""
    from replay_journal import engine_state
    from .human import memory_state
    record=json.loads(gzip.decompress(Path(path).read_bytes()));result=record['result'];seat=result['learner_seat']
    positions=[];damage=Counter();window=None;start_hp=None;played=set()
    def close():
        # Effects often resolve on a later timer, so damage is credited per opponent turn.
        lost=start_hp-game.players[seat]['hp'] if window else 0
        for card in played:damage[card]+=lost if lost>0 else 0
    for event,game,env in replay(record):
        if event=='turn':
            positions.append(dict(human=seat,round=game.round,hp=[p['hp'] for p in game.players],world=engine_state(game),
                                  memories=[memory_state(m) for m in env.memories]));continue
        _,command,key,before=event
        if key!=window:
            close();window=key if key[1]!=seat else None;start_hp=before[seat];played=set()
        if window and command['type']=='action' and command['actor']!=seat and command['action'].get('card') in game.cards:
            played.add(game.base(command['action']['card']))
    close()
    return dict(result=result,positions=positions[-LATE_TURNS:],damage=+damage)


def analyze(validation_path,run):
    """Loss analysis of one validation file plus late-turn starts from its lost games."""
    validation=json.loads(Path(validation_path).read_text(encoding='utf-8'));label=Path(validation_path).stem
    folder=Path(run)/'evaluations'/label;games=[];positions=[];damage=Counter();errors=0
    for game in validation['games']:
        try:item=study(folder/f's{game["seed"]}-seat{game["learner_seat"]}.json.gz')
        except Exception:errors+=1;continue
        games.append(item['result'])
        if not item['result']['learner_win'] and item['result']['winner'] is not None:
            damage.update(item['damage'])
            for position in item['positions']:
                position['source']=dict(validation=label,seed=game['seed'],seat=game['learner_seat'],round=position['round'],update=validation['update'])
                positions.append(position)
    seats={str(s):dict(games=sum(g['learner_seat']==s for g in games),wins=sum(g['learner_seat']==s and g['learner_win'] for g in games)) for s in (0,1)}
    turns=lambda won:[g['turns'] for g in games if bool(g['learner_win'])==won]
    lost=[g for g in games if not g['learner_win']]
    summary=dict(validation=label,update=validation['update'],games=len(games),replay_errors=errors,by_seat=seats,
                 turns_won=statistics.mean(turns(True)) if turns(True) else None,turns_lost=statistics.mean(turns(False)) if turns(False) else None,
                 lost_hp_left=statistics.mean(g['hp'][g['learner_seat']] for g in lost) if lost else None,
                 opponent_hp_left_in_losses=statistics.mean(g['hp'][1-g['learner_seat']] for g in lost) if lost else None,
                 damaging_cards=[dict(card=c,damage=d) for c,d in damage.most_common(8)],positions=len(positions))
    return summary,positions


def pool(home,rounds=POOL_ROUNDS,limit=POOL_LIMIT):
    """Merge the newest rounds' positions into one training pool file; returns (path, count)."""
    files=sorted(Path(home).glob('rounds/*/hard-positions.json.gz'))[-rounds:]
    merged=[p for path in reversed(files) for p in json.loads(gzip.decompress(path.read_bytes()))][:limit]
    target=Path(home)/'hard-positions.json.gz'
    if not merged:return None,0
    temp=target.with_suffix('.tmp');temp.write_bytes(gzip.compress(json.dumps(merged,ensure_ascii=False).encode()));temp.replace(target)
    return target,len(merged)
