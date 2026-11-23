"""Player tips at decision time: xz_engine.Runner (advice on, src/advice.cpp) vs rl_duel.tips on the Python engine.

1. Parity: both sides play the same self-play games with the same choices (the checkpoint's argmax, a seeded random
   option on about a third of the decisions for variety). At every decision the avoided options (Tips.advise) and the
   recommended plays with their rules (tips.recommend) must match, and so must the game result.
2. Guided-try bookkeeping (C++ only): games where every offered play is forced, with the negation rule masked out
   (Runner.offer_rules). Forced rows must carry the rule of a recommended option; outside a follow-up plan decision a
   rule is offered at most once per actor and game; a masked rule is never offered; a follow-up decision is the plan
   phase right after a forced choice; act() refuses a forced flag without an offer.
Usage: python -X utf8 diff_advice.py <prototype dir> <rules dir> <checkpoint> [games] [first seed]
(XZ_ENGINE_BUILD selects the build folder)"""
from collections import Counter
import os
import random
import sys
from pathlib import Path

proto,rules,checkpoint=sys.argv[1:4];games=int(sys.argv[4]) if len(sys.argv)>4 else 24;first=int(sys.argv[5]) if len(sys.argv)>5 else 7950001
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
sys.path.insert(0,os.environ.get('XZ_ENGINE_BUILD') or str(Path(__file__).resolve().parents[1]/'build'))
import torch
import xz_engine
from rl_duel.checkpoint import load
from rl_duel.environment import DuelEnv
from rl_duel.rollout import advance
from rl_duel.tips import Tips,recommend,RECOMMEND_RULES,ENCOURAGE_ONLY

torch.set_num_threads(1)
model,_=load(checkpoint,strict_engine=False);model.eval()
# XZ_HOLD_BASES (2026-11-17): a hold table for the hold_wait rule on both sides, e.g. "H2,HQ,SJ,CJ,DA" (empty: the rule never applies).
HOLD=tuple(sorted(b for b in os.environ.get('XZ_HOLD_BASES','').split(',') if b))


def pick(rng,state,actions):
    if rng.random()<.35:return rng.randrange(len(actions))
    with torch.no_grad():distribution,_=model.distribution(state,actions)
    return int(distribution.logits.argmax())


def py_game(seed,hp,seat,opponent_hp):
    env=DuelEnv(seed,hp,seat,max_decisions=4000,opponent_hp=opponent_hp);tips=Tips({0,1});rng=random.Random(seed)
    out={0:[],1:[]};obs=env.observation()
    while obs is not None:
        pre=tips.before(env.game,obs.actor,obs.view)
        out[obs.actor].append((sorted(tips.advise(env.game,obs,pre)),[tuple(x) for x in recommend(env.game,obs,pre,HOLD)],int(pre['big'])))
        obs=advance(env,obs,pick(rng,obs.state,obs.actions))
    return out,env.result()


def grouped(seat,counts,*keys):
    out=[];at=0
    for count in seat[counts]:
        count=int(count);out.append([tuple(int(seat[k][at+j]) for k in keys) if len(keys)>1 else int(seat[keys[0]][at+j]) for j in range(count)]);at+=count
    return out


def cpp_game(seed,hp,seat,opponent_hp,force=False,log=None,offer_rules=None,per_turn_rules=0):
    runner=xz_engine.Runner(1);runner.advice=True;runner.per_turn_rules=per_turn_rules
    if HOLD:runner.hold_bases=list(HOLD)
    if offer_rules is not None:runner.offer_rules=offer_rules
    runner.start([seed],[hp],[seat],[False],.05,4000,opponent_hps=[opponent_hp])
    rng=random.Random(seed)
    while runner.active():
        batch=runner.batch();count=int(batch['counts'][0]);actor=int(batch['actors'][0])
        index=pick(rng,batch['states'][0],batch['actions'][:count]);forced=0
        offers=[(int(i),int(r)) for i,r in zip(batch['recommend_index'],batch['recommend_rule'])]
        if force and offers:
            if index not in [i for i,_ in offers]:index=offers[rng.randrange(len(offers))][0]
            forced=1
        if log is not None:log.append(dict(actor=actor,follow=int(batch['follow'][0]),offers=offers,forced=forced,index=index,turn=int(batch['turn_keys'][0])))
        runner.act([index],[0.],[0.],[forced])
    return runner.collect()[0]


def parity():
    failures=0;decisions=0;seen=Counter();avoided=0;big=0
    for n in range(games):
        seed=first+2*n;hp=(10,8,6,5)[n%4];seat=n%2;opponent_hp=(10,12)[n//4%2]
        py,py_result=py_game(seed,hp,seat,opponent_hp);cpp=cpp_game(seed,hp,seat,opponent_hp);problems=[]
        for key in ('winner','turns','decisions','hp','truncated','error'):
            if py_result[key]!=cpp['result'][key]:problems.append(f'result.{key} {py_result[key]} != {cpp["result"][key]}')
        for actor in (0,1):
            seat_rows=cpp['seats'].get(actor)
            if seat_rows is None:
                if py[actor]:problems.append(f'actor {actor}: no C++ rows')
                continue
            avoid=grouped(seat_rows,'avoid_counts','avoid');rec=grouped(seat_rows,'recommend_counts','recommend_index','recommend_rule')
            if len(avoid)!=len(py[actor]):problems.append(f'actor {actor}: {len(py[actor])} python decisions vs {len(avoid)}');continue
            for j,(want_avoid,want_rec,want_big) in enumerate(py[actor]):
                got_avoid=sorted(avoid[j]);got_rec=rec[j];got_big=int(seat_rows['big'][j])
                if got_avoid!=want_avoid or got_rec!=want_rec or got_big!=want_big:
                    problems.append(f'actor {actor} decision {j}: avoid {got_avoid} vs {want_avoid}, recommend {got_rec} vs {want_rec}, big {got_big} vs {want_big}');break
                decisions+=1;avoided+=bool(want_avoid);big+=want_big;seen.update(RECOMMEND_RULES[r-1] for _,r in want_rec)
        if problems:failures+=1;print(f'DIFF seed={seed}',problems[:3],flush=True)
        else:print(f'ok   seed={seed} hp={hp}v{opponent_hp} decisions={sum(len(v) for v in py.values())}',flush=True)
    print(f'parity: games={games} failures={failures} decisions={decisions} with avoided options={avoided} '
          f'opponent big summon={big} recommended={dict(seen)}',flush=True)
    return failures


def bookkeeping():
    # Every rule but the negation may be forced (Runner.offer_rules); negation picks are still recorded.
    # 'hold' is drawn once per game turn (Runner.per_turn_rules), the other rules once per game.
    # Encouragement-only rules (club_six_wait: every option but the club-six discard) are never offered for a try either.
    failures=0;forced_rules=Counter();follows=0;mask=sum(1<<(k+1) for k,name in enumerate(RECOMMEND_RULES) if name!='negation' and name not in ENCOURAGE_ONLY)
    hold=RECOMMEND_RULES.index('hold')+1;hold_turns=0;masked={RECOMMEND_RULES.index(name)+1 for name in ('negation',)+tuple(ENCOURAGE_ONLY)}
    for n in range(games):
        seed=first+1000+2*n;hp=(10,8,6,5)[n%4];seat=n%2;log=[];problems=[]
        cpp=cpp_game(seed,hp,seat,10,force=True,log=log,offer_rules=mask,per_turn_rules=1<<hold)
        offered={0:set(),1:set()};previous={0:None,1:None};turn_offered=set()
        for entry in log:
            actor=entry['actor']
            if any(r in masked for _,r in entry['offers']):problems.append('a masked rule was offered')
            if entry['follow']:
                follows+=1
                if not (previous[actor] and previous[actor]['forced']):problems.append('follow without a forced previous decision')
            else:
                rules=[r for _,r in entry['offers'] if r!=hold]
                if offered[actor]&set(rules):problems.append(f'rule offered twice: {rules}')
                offered[actor]|=set(rules)
                if any(r==hold for _,r in entry['offers']):
                    if (actor,entry['turn']) in turn_offered:problems.append('hold offered twice in a turn')
                    turn_offered.add((actor,entry['turn']))
            previous[actor]=entry
        hold_turns+=len(turn_offered)
        for actor,seat_rows in cpp['seats'].items():
            forced=[int(x) for x in seat_rows['forced']];chosen=[int(x) for x in seat_rows['rules']]
            for f,r in zip(forced,chosen):
                if f and not r:problems.append('forced row without a rule')
                if f:forced_rules[RECOMMEND_RULES[r-1]]+=1
            if sum(forced)!=sum(e['forced'] for e in log if e['actor']==actor):problems.append(f'actor {actor}: forced flags {sum(forced)} vs sent')
        if problems:failures+=1;print(f'BOOK seed={seed}',problems[:3],flush=True)
    runner=xz_engine.Runner(1);runner.advice=True;runner.start([first],[10],[0],[False],.05,4000)
    refused=False
    while runner.active() and not refused:
        batch=runner.batch()
        if int(batch['recommend_counts'][0])==0:
            try:runner.act([0],[0.],[0.],[1])
            except ValueError:refused=True
            break
        runner.act([int(batch['recommend_index'][0])],[0.],[0.],[0])
    if not refused:failures+=1;print('act() accepted a forced flag without an offer',flush=True)
    print(f'bookkeeping: games={games} failures={failures} forced tries={dict(forced_rules)} follow-up plan decisions={follows} '
          f'turns with a hold draw={hold_turns}',flush=True)
    return failures


if __name__=='__main__':
    sys.exit(1 if parity()+bookkeeping() else 0)
