"""Prepare a new, immutable midgame pool of human "pre-kill" turn starts: the turns leading into the human's final wave.

Sources are finished human wins against Hell (solo, seat 0, v1.12.0 or later), replayed under ONE frozen rules copy
(--rules, e.g. a training run's rules/<digest> folder). A game whose private journal carries that copy's rule hashes
replays with replay_journal.replay_frames. An older journal is re-executed under the copy without the hash gate and
contributes only frames strictly before its first divergence (same steps as the 2026-11-16 legality audit,
sim/runs/ygo04-rules1120/diagnostics/human-gap-20261116/legality-v112-v114.json).

Only starting positions are stored: no recorded action is ever replayed in training, and hidden cards are re-sampled
by rl_duel.midgame.sample_position. Building a pool never enables it.
"""
import argparse
from collections import Counter
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]

MINIMUM=(1,12,0)
STAGE={0:0,1:1,2:1,3:2,4:2}  # human own turns before the final wave -> curriculum stage
SEEDS=range(1,6)
SELECTION=('Human turn starts only (actor 0): the first frame of a human own turn with winner None, turn 0 and no stack, prompt or '
           'operation. Final wave = the last run of consecutive human own turns that ends the game (an extra turn continues the '
           'same wave). Stage 0: the turn start that begins the final wave. Stage 1: the 1st and 2nd human own-turn starts before '
           'the wave. Stage 2: the 3rd and 4th before the wave. Games that did not end during a human turn are skipped. A journal '
           'recorded under older rules is re-executed under this rules copy and contributes only frames strictly before its first '
           'divergence. Every kept position passed sample_position for seeds 1-5. Split by source game: eligible sources sorted, '
           'every 5th validation.')


def version(text):return tuple(int(x) for x in text.lstrip('v').split('.')[:3])


def lower_priority():
    if os.name!='nt':return
    import ctypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    kernel.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_uint32];kernel.SetPriorityClass.restype=ctypes.c_int
    kernel.SetPriorityClass(kernel.GetCurrentProcess(),0x4000)  # BELOW_NORMAL_PRIORITY_CLASS


def activate(rules):
    """Play with the frozen rules copy exactly like a training process: the copy comes before the live game files."""
    sys.dont_write_bytecode=True  # never write into a run's frozen copy
    for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ.setdefault(name,'1')
    sys.path[:0]=[str(rules),str(ROOT)]
    from rl_duel.rules import ENVIRONMENT
    os.environ[ENVIRONMENT]=str(rules)
    import engine,cards,card_controls
    for module in (engine,cards,card_controls):
        if Path(module.__file__).resolve().parent!=rules:raise ValueError(f'{module.__name__} was not imported from the rules copy')
    import replay_journal,rules_identity
    active=rules_identity.rule_hashes(rules)
    # replay_journal fingerprints the folder it lives in (the live game files). This process plays with the frozen
    # copy, so its journal gate has to compare against that copy.
    replay_journal.rule_hashes=lambda:active
    return active


def reexecute(record,journal,outcome):
    """An older-rules journal under the active rules: same steps and checks as replay_journal.replay_frames minus the
    rule-hash gate and the private version counter; due windows are resolved (up to 4) until the recorded view matches.
    Yields verified frames only and stops before the first divergence, which is left in outcome."""
    import replay_journal as rj
    from engine import RuleError
    game=rj.restore_state(journal['initial_state'])
    frames=record['frames'];start=journal.get('initial_index',0);aliases={u:u for u in game.cards}
    commands={c['index']:c for c in journal['commands']}
    def match(frame):
        with patch('engine.time.time',return_value=frame['at']):
            for actor in (0,1):
                actual=game.snapshot(actor);expected=frame['states'][actor]
                if rj.visible_signature(actual)!=rj.visible_signature(expected):return False
                for zone in ('hand','front','back','grave'):
                    old_cards=expected['players'][actor].get(zone) or [];new_cards=list(actual['players'][actor].get(zone) or [])
                    if zone=='grave':
                        ordered=[]
                        for old in old_cards:
                            known=aliases.get(old['id']);new=next((c for c in new_cards if c['id']==known and c.get('base')==old.get('base')),None)
                            if new is None:new=next((c for c in new_cards if c.get('base')==old.get('base')),None)
                            if new is None:return False
                            ordered.append(new);new_cards.remove(new)
                        game.players[actor]['grave']=[c['id'] for c in ordered];new_cards=ordered
                    for old,new in zip(old_cards,new_cards):aliases[old['id']]=new['id']
            for old,new in zip(frame['states'][0]['stack'],game.stack):aliases[old['id']]=new['id']
            if game.prompt and frame['states'][0].get('prompt'):aliases[frame['states'][0]['prompt']['id']]=game.prompt['id']
            return True
    def mapped(value):
        if isinstance(value,str):return aliases.get(value,value)
        if isinstance(value,list):return [mapped(v) for v in value]
        if isinstance(value,dict):return {k:mapped(v) for k,v in value.items()}
        return value
    if not match(frames[start]):outcome.update(kind='initial',index=start);return
    yield dict(index=start,game=game,actor=None,action=None,before=None,timed=False)
    for index,frame in enumerate(frames[start+1:],start+1):
        actor=frame.get('actor');raw=frame.get('action');command=commands.get(index)
        if command is None:outcome.update(kind='journal_gap',index=index);return
        action=mapped(raw) if raw else None
        rj.attach_random(game);before=copy.deepcopy(game)
        try:
            with patch('engine.time.time',return_value=frame['at']):
                if action and actor in (0,1):game.transact(actor,action)
        except RuleError as exc:outcome.update(kind='illegal_now',index=index,reason=str(exc));return
        timers=0
        while not match(frame) and timers<4:
            if not game.stack or game.prompt or game.operation:break
            with patch('engine.time.time',return_value=frame['at']):game.timer(game.stack[-1]['deadline']+.001)
            timers+=1
        if game.rng.replay_choices!=command['random_events']:outcome.update(kind='random_differs',index=index);return
        game.rng.replay_choices.clear()
        if not match(frame):outcome.update(kind='result_differs',index=index);return
        yield dict(index=index,game=game,actor=actor,action=action,before=before,timed=bool(timers))
    outcome.update(kind='clean',index=None)


def native(record,journal,outcome):
    """A journal of the active rules: replay_journal.replay_frames, keeping what was verified if it ever rejects a frame."""
    from replay_journal import replay_frames
    last=None
    try:
        for ev in replay_frames(record,journal):
            last=ev['index'];yield ev
    except ValueError as exc:outcome.update(kind='native_error',index=None if last is None else last+1,reason=str(exc));return
    outcome.update(kind='clean',index=None)


def turn_segments(frames):
    """Turns as recorded in the public views: every turn has its own round number."""
    segments=[]
    for index,frame in enumerate(frames):
        view=frame['states'][0];key=(view['turn'],view['round'])
        if not segments or segments[-1]['key']!=key:segments.append(dict(key=key,owner=view['turn'],first=index))
        segments[-1]['last']=index
    return segments


def wanted_turns(frames,segments):
    """Segment number -> human own turns before the final wave (0 begins the wave); None if the game did not end in a human turn."""
    if frames[-1]['states'][0]['winner']!=0 or segments[-1]['owner']!=0:return None
    wave=len(segments)-1
    while wave>0 and segments[wave-1]['owner']==0:wave-=1
    wanted={wave:0};count=0
    for n in range(wave-1,-1,-1):
        if segments[n]['owner']!=0:continue
        count+=1
        if count not in STAGE:break
        wanted[n]=count
    return wanted


def collect(record,journal,source,split,active):
    from replay_journal import engine_state
    from rl_duel.features import PublicMemory
    from rl_duel.concepts import memory_dump
    frames=record['frames'];segments=turn_segments(frames);wanted=wanted_turns(frames,segments)
    if wanted is None:return [],dict(replay=None,skipped='not_ended_in_human_turn')
    segment_of=[n for n,s in enumerate(segments) for _ in range(s['first'],s['last']+1)]
    meaningful=[i for i,f in enumerate(frames) if f.get('actor')==0 and (f.get('action') or {}).get('type') in ('play','attack','summon')]
    same=journal.get('engine_hashes')==active;outcome={};found={};verified=None
    memories=[PublicMemory(),PublicMemory()]
    for ev in (native if same else reexecute)(record,journal,outcome):
        with patch('engine.time.time',return_value=frames[ev['index']]['at']):
            if ev['before'] is not None and ev['action'] and ev['actor'] in (0,1):memories[ev['actor']].own_action(ev['before'].snapshot(ev['actor']),ev['action'])
            g=ev['game'];verified=ev['index']
            for i in (0,1):memories[i].update(g.snapshot(i))
            if g.winner is None and g.turn==0 and not(g.stack or g.prompt or g.operation):
                n=segment_of[ev['index']]
                if (g.turn,g.round)!=segments[n]['key']:raise ValueError('Replayed turn differs from the recorded turn')
                if n in wanted and n not in found:
                    remaining=sum(i>ev['index'] for i in meaningful)
                    found[n]=dict(id=f'{source}:{ev["index"]}',actor=0,source_group=source,frame=ev['index'],stage=STAGE[wanted[n]],
                        split=split,remaining_recorded_actions=remaining,world=engine_state(g),memories=[memory_dump(m) for m in memories],
                        turns_before_wave=wanted[n],hp=[p['hp'] for p in g.players],hand=len(g.players[0]['hand']),
                        game_version=record['game_version'])
    missing={}
    for n,turns in wanted.items():
        if n in found:continue
        # A wanted turn that was replayed to its end without ever being idle has no start; otherwise replay stopped first.
        missing[str(turns)]='no_idle_frame' if verified is not None and verified>=segments[n]['last'] else 'after_first_divergence'
    wave=min(wanted,key=wanted.get)
    info=dict(replay='native' if same else 'reexecuted',first_divergence=outcome.get('index'),divergence=outcome.get('kind'),
              wave_first_frame=segments[wave]['first'],wave_turns=len(segments)-wave,frames=len(frames))
    if outcome.get('reason'):info['reason']=outcome['reason']
    if missing:info['missing']=missing
    return [found[n] for n in sorted(found)],info


def main():
    p=argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--output',type=Path,required=True);p.add_argument('--rules',type=Path,required=True)
    p.add_argument('--directory',type=Path,default=ROOT.parent/'牌譜')
    p.add_argument('--exclude-suite',type=Path,action='append',default=[],
                   help='Concept suite manifest whose human source games are excluded as well (repeatable)')
    a=p.parse_args()
    if a.output.exists():raise ValueError('Choose a new immutable pool directory')
    lower_priority();rules=a.rules.resolve();active=activate(rules)
    from rl_duel.concepts import HUMAN_CASES
    from rl_duel.midgame import PROTOCOL,sample_position
    # Source id = first 12 hex digits of the archive's SHA-256 (tools/audit_human_replays.py, HUMAN_CASES keys).
    excluded=set(HUMAN_CASES);suites=[]
    for path in a.exclude_suite:
        raw=path.read_bytes();excluded|=set(json.loads(raw)['sources']);suites.append(dict(path=str(path),sha256=hashlib.sha256(raw).hexdigest()))
    games=[];skipped=[]
    for path in sorted(a.directory.glob('*.xuanwar.json.gz')):
        raw=path.read_bytes();record=json.loads(gzip.decompress(raw))
        if not(record.get('status')=='finished' and record.get('mode')=='solo' and record.get('difficulty')=='hell' and record.get('winner')==0):continue
        if version(record['game_version'])<MINIMUM:continue
        digest=hashlib.sha256(raw).hexdigest();source=digest[:12]
        journal=a.directory/'訓練重播'/(record['id']+'.training.json.gz')
        if source in excluded:skipped.append(dict(source=source,filename=path.name,reason='concept_source'));continue
        if not journal.exists():skipped.append(dict(source=source,filename=path.name,reason='no_journal'));continue
        games.append(dict(source=source,sha256=digest,filename=path.name,journal=journal))
    if len({g['source'] for g in games})!=len(games):raise ValueError('Source ids collide')
    # Roles are fixed from the sorted source ids alone, before any game is replayed.
    roles={s:('validation' if n%5==0 else 'train') for n,s in enumerate(sorted(g['source'] for g in games))}
    positions=[];sources=[]
    for game in games:
        raw=(a.directory/game['filename']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=game['sha256']:raise ValueError('Source changed')
        record=json.loads(gzip.decompress(raw));journal=json.loads(gzip.decompress(game.pop('journal').read_bytes()))
        split=roles[game['source']];selected,info=collect(record,journal,game['source'],split,active)
        positions.extend(selected)
        sources.append(dict(source=game['source'],sha256=game['sha256'],split=split,positions=len(selected),
                            game_version=record['game_version'],filename=game['filename'],**info))
        print(json.dumps(sources[-1],ensure_ascii=False),flush=True)
    kept=[];dropped=[]
    for position in positions:
        try:
            for seed in SEEDS:sample_position(position,seed)
        except Exception as exc:
            dropped.append(dict(id=position['id'],stage=position['stage'],split=position['split'],seed=seed,error=f'{type(exc).__name__}: {exc}'))
        else:kept.append(position)
    for entry in sources:entry['positions']=sum(q['source_group']==entry['source'] for q in kept)
    train={q['source_group'] for q in kept if q['split']=='train'};validation={q['source_group'] for q in kept if q['split']=='validation'}
    if not train or not validation or train&validation:raise ValueError('Need source-disjoint training and validation games')
    a.output.mkdir(parents=True);blob=gzip.compress(json.dumps(kept,ensure_ascii=False).encode())
    (a.output/'positions.private.json.gz').write_bytes(blob)
    described=rules/'rules.json'
    manifest=dict(schema=1,rules=active,sampling_protocol=PROTOCOL,excluded_concept_sources=sorted(excluded),
                  sources=sources,positions=len(kept),counts=dict(Counter(q['split'] for q in kept)),
                  positions_sha256=hashlib.sha256(blob).hexdigest(),training_enabled=False,default_share=0,
                  suggested_pilot_share=.1,source_game_split=True,no_imitation=True,no_forced_actions=True,
                  selection=SELECTION,stage_counts={str(s):sum(q['stage']==s for q in kept) for s in (0,1,2)},
                  stage_split_counts={f'{s}:{r}':sum(q['stage']==s and q['split']==r for q in kept) for s in (0,1,2) for r in ('train','validation')},
                  validated_seeds=list(SEEDS),dropped=dropped,skipped_sources=skipped,excluded_suites=suites,rules_directory=str(rules),
                  rules_version=json.loads(described.read_text(encoding='utf-8')).get('version') if described.exists() else None)
    (a.output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ('rules','sources','selection')},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
