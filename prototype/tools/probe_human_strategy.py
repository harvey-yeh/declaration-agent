"""Reproducible local branches from fully verified human games. Not strength evaluation.

Branches settle their existing stack with both sides declining extra responses.
Results establish local resource/attack-capacity differences, never minimax win rates.
"""
import argparse
from collections import Counter
import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from engine import RuleError
from replay_journal import replay_frames
from combo_book import action_token


def settle_no_response(game):
    for _ in range(150):
        if game.winner is not None:return
        if game.operation:
            game.transact(game.operation['actor'],dict(type='end_operation'));continue
        if game.prompt:
            q=game.prompt
            game.transact(q['actor'],dict(type='choose',prompt=q['id'],values=[o['value'] for o in q['options'][:q['minimum']]]));continue
        if not game.stack:return
        game.timer(game.stack[-1]['deadline']+.001)
    raise RuntimeError('Unresolved diagnostic branch')


def state_result(game):
    result=[]
    for i in (0,1):
        v=game.snapshot(i);p=v['players'][i]
        result.append(dict(hp=p['hp'],hand=p['hand_count'],front=[dict(base=c['base'],attack=c['attack'],used=c['used'],
            passive=c.get('passive'),no_attack=c.get('no_attack')) for c in p['front']],
            attacks_left=0 if game.blocked(i) else sum(max(0,c['attacks']-c['used']) for c in p['front'] if not c.get('passive') and not c.get('no_attack')),
            blocked=game.blocked(i)))
    return dict(round=game.round+1,turn=game.turn,winner=game.winner,players=result)


def restore_before(audit,source,index,directory):
    entry=next(r for r in audit['games'] if r['source']==source)
    if not entry['passed']:raise ValueError('Cannot branch from an unverified game')
    path=directory/entry['filename'];raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=entry['source_sha256']:raise ValueError('Replay changed after audit')
    record=json.loads(gzip.decompress(raw));jp=directory/'訓練重播'/(record['id']+'.training.json.gz')
    journal=json.loads(gzip.decompress(jp.read_bytes())) if jp.exists() else None
    for event in replay_frames(record,journal):
        if event['index']==index:
            return copy.deepcopy(event['before']),event['actor'],copy.deepcopy(event['action']),record
    raise ValueError('Missing replay decision')


def make_probes(audit,directory):
    results=[]
    # Opponent splits the attacker's ten while S5 is pending: compare attack capacity.
    g,actor,action,_=restore_before(audit,'27b794a9d1ee',174,directory)
    for name,move in [('recorded_split',action),('decline_split',None)]:
        branch=copy.deepcopy(g)
        if move:branch.transact(actor,move)
        settle_no_response(branch)
        results.append(dict(case='enemy_split_after_double_attack',source='27b794a9d1ee',frame=174,
                            variant=name,result=state_result(branch),claim='local attack capacity only'))
    # Use H2 on an exhausted own ten to free a slot for the final attacker.
    g,actor,action,_=restore_before(audit,'4050d5b3482c',349,directory)
    uid=next(u for u in g.players[actor]['hand'] if g.base(u)=='S7')
    original=copy.deepcopy(g);blocked=None
    try:original.transact(actor,dict(type='summon',card=uid,materials=[]))
    except RuleError as exc:blocked=str(exc)
    results.append(dict(case='self_negation_frees_slot',source='4050d5b3482c',frame=349,
                        variant='summon_without_freeing_slot',rejected=blocked))
    branch=copy.deepcopy(g);branch.transact(actor,action);settle_no_response(branch)
    branch.transact(actor,dict(type='summon',card=uid,materials=[]));settle_no_response(branch)
    branch.transact(actor,dict(type='attack',card=uid));settle_no_response(branch)
    results.append(dict(case='self_negation_frees_slot',source='4050d5b3482c',frame=349,
                        variant='H2_then_summon_then_attack',result=state_result(branch),
                        claim='recorded legal line wins if further reactions are declined'))
    # Exact recorded sacrifice/recovery finish, under the same no-response continuation condition.
    g,actor,action,record=restore_before(audit,'be230685a0ad',216,directory)
    branch=copy.deepcopy(g)
    for index in (216,220,223,226,228):
        branch.transact(actor,record['frames'][index]['action']);settle_no_response(branch)
    if branch.winner!=actor:raise AssertionError('Recorded recovery finish failed')
    results.append(dict(case='recycle_exhausted_monster',source='be230685a0ad',frame=216,
                        variant='DA_D4_special_summon_two_attacks',result=state_result(branch),
                        claim='recorded legal line wins if further reactions are declined'))
    # Known attack ban makes borrowing useless along the recorded end-turn route.
    g,actor,action,_=restore_before(audit,'4050d5b3482c',280,directory)
    for name,move in [('borrow_then_end',action),('keep_resources_and_end',None)]:
        branch=copy.deepcopy(g)
        if move:branch.transact(actor,move)
        settle_no_response(branch);mid=state_result(branch)
        branch.transact(actor,dict(type='end'));settle_no_response(branch)
        results.append(dict(case='steal_while_attack_banned',source='4050d5b3482c',frame=280,
                            variant=name,after_resolution=mid,result=state_result(branch),
                            claim='local resource comparison; no whole-game winning probability'))
    # A human loss is also a useful constraint example: valuable cards can be unusable at 1 HP.
    g,actor,_,_=restore_before(audit,'321667b6a1fb',438,directory)
    from card_controls import controls
    unusable=[]
    for u in g.players[0]['hand']:
        if g.base(u) in ('H2','S4','C4'):
            c=controls(g,0,u);unusable.append(dict(base=g.base(u),can_play=bool(c['actions'].get('play'))))
    results.append(dict(case='human_low_hp_dead_resources',source='321667b6a1fb',frame=438,
                        variant='actual_final_position',result=state_result(g),cards=unusable,
                        claim='observed unaffordable resources; earlier avoidability not established'))
    return results


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--directory',type=Path,default=ROOT.parent/'牌譜');a=p.parse_args()
    audit=json.loads((a.output/'audit.json').read_text(encoding='utf-8'))
    with patch('engine.time.time',return_value=1_000_000.):results=make_probes(audit,a.directory)
    report=dict(protocol='local-stack-branches-v1',changes_curriculum=False,modifies_training=False,
                declines_further_reactions=True,not_formal_strength_evidence=True,cases=results)
    (a.output/'branches.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    for r in results:print(json.dumps(r,ensure_ascii=False))


if __name__=='__main__':main()
