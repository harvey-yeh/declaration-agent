"""Matched-seed, swapped-seat old/new Hell matches through the real engine.

Each process owns its game and files. No UI, live AIStore or player archive writes.
Unfinished games count in the denominator and never count as wins.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import copy
import hashlib
import json
import multiprocessing
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ai_lab import LabStore,freeze_policy,load_policy,verify_policy,wilson,MODULES
from engine import Game,RuleError


def match(case):
    began=time.perf_counter();out=Path(case['out']);knowledge=json.loads(Path(case['knowledge']).read_text(encoding='utf-8'))
    baseline=load_policy(case['baseline']);candidate=baseline if case['baseline_only'] else load_policy(case['candidate'])
    seat=case['seat'];seed=case['seed'];g=Game(seed)
    g.add_player('A','simulation-a');g.add_player('B','simulation-b')
    g.players[seat]['hp']=case['hp'];g.players[1-seat]['hp']=10
    policies=[candidate if i==seat else baseline for i in (0,1)]
    bots=[policy('hell',LabStore(knowledge),f'paired-seed-{seed}',player=i,seed=seed*2+i) for i,policy in enumerate(policies)]
    for i,bot in enumerate(bots):
        budget=case['budget']*(case['old_budget_scale'] if i!=seat else 1)
        bot.profile=dict(bot.profile,search_seconds=budget,reaction_seconds=budget*.4,delay=0)
        if i==seat and not case['baseline_only']:bot.profile['efficient_trades']=True
        if i==seat and case.get('config'):
            bot.profile.update(copy.deepcopy(case['config']))
    moves=[];declined=set();invalid=[0,0];stats=[dict(decisions=0,nodes=0,search_seconds=0,max_seconds=0),dict(decisions=0,nodes=0,search_seconds=0,max_seconds=0)]
    turns={};timed_out=False;errors=[];invalid_details=[]
    for iteration in range(case['max_steps']):
        if g.winner is not None:break
        if time.perf_counter()-began>case['max_seconds']:
            timed_out=True;break
        if g.prompt:
            actor=g.prompt['actor'];bot=bots[actor];view=g.snapshot(actor);bot.observe(view)
            values=bot.choose_prompt(view);action=dict(type='choose',prompt=g.prompt['id'],values=values)
            try:g.transact(actor,action)
            except RuleError as exc:
                invalid_details.append(dict(actor=actor,stage='prompt',round=g.round,action=copy.deepcopy(action),reason=str(exc),prompt=copy.deepcopy(view['prompt'])))
                invalid[actor]+=1;q=g.prompt;action=dict(type='choose',prompt=q['id'],values=[o['value'] for o in q['options'][:q['minimum']]])
                g.transact(actor,action)
            moves.append(dict(actor=actor,turn=g.round+1,action=action));continue
        if g.stack:
            top=g.stack[-1]
            actors=[top['response_actor']] if 'response_actor' in top else [1-top['actor'],top['actor']]
            actor=next((i for i in actors if (g.version,top['id'],i) not in declined and g.available(i)),None)
            if actor is None:
                g.timer(top['deadline']+.001);continue
        else:actor=g.turn
        bot=bots[actor];view=g.snapshot(actor);bot.observe(view);stamp=(g.version,g.stack[-1]['id'] if g.stack else None,actor)
        tick=time.perf_counter()
        try:choice=bot.select(g,view)
        except (RuleError,KeyError,ValueError,TypeError,IndexError) as exc:
            errors.append(type(exc).__name__+': '+str(exc));choice=None
        elapsed=time.perf_counter()-tick;s=stats[actor];s['decisions']+=1;s['search_seconds']+=elapsed;s['max_seconds']=max(s['max_seconds'],elapsed)
        s['nodes']+=getattr(bot,'search_stats',{}).get('nodes',0)
        if choice is None:
            if g.stack:declined.add(stamp);continue
            action=dict(type='end');reason='無動作，合法結束回合'
        else:_,action,reason=choice
        key=(g.round,actor);turns[key]=turns.get(key,0)+1
        if not g.stack and turns[key]>80:action=dict(type='end');reason='與線上相同的80次回合上限'
        from combo_book import action_token
        token=action_token(view,action)
        context=dict(you=actor,round=view['round'],turn=view['turn'],players=[{key:copy.deepcopy(p[key]) for key in ('hp','hand_count','hand','front','back')} for p in view['players']])
        before_hp=[p['hp'] for p in g.players]
        before_hand=[len(p['hand']) for p in g.players]
        card=g.cards.get(action.get('card'),{}).get('base')
        try:g.transact(actor,action)
        except RuleError as exc:
            invalid_details.append(dict(actor=actor,stage='action',round=g.round,action=copy.deepcopy(action),reason=str(exc),before=context))
            invalid[actor]+=1
            if g.stack:declined.add(stamp)
            else:g.transact(actor,dict(type='end'))
            continue
        bot.memory['decisions']+=1
        bot.last_action=copy.deepcopy(action);bot.record_combination(view,action)
        # Match select()'s production continuation handling without writing learning data.
        moves.append(dict(actor=actor,turn=g.round+1,base=card,action=action,token=token,before=context,reason=reason,
                          hp_before=before_hp,hp_after=[p['hp'] for p in g.players],hand_before=before_hand,
                          hand_after=[len(p['hand']) for p in g.players]))
    else:timed_out=True
    winner=g.winner
    result=dict(seed=seed,new_seat=seat,new_start_hp=case['hp'],old_start_hp=10,winner=winner,
        new_win=winner==seat,old_win=winner==1-seat,draw=winner=='draw',unfinished=winner is None,
        turns=g.round+1,actions=len(moves),hp=[p['hp'] for p in g.players],budget=case['budget'],old_budget_scale=case['old_budget_scale'],
        stats=stats,invalid_actions=invalid,invalid_details=invalid_details,policy_errors=errors,seconds=round(time.perf_counter()-began,3),capped=timed_out)
    name=f'hp{case["hp"]}-seed{seed}-seat{seat}'
    (out/(name+'.json')).write_text(json.dumps(dict(result=result,moves=moves,public_log=g.log),ensure_ascii=False),encoding='utf-8')
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--hp',default='10,8,6,5')
    p.add_argument('--seeds',type=int,default=4);p.add_argument('--seed-start',type=int,default=71000)
    p.add_argument('--budget',type=float,default=.15);p.add_argument('--old-budget-scale',type=float,default=1)
    p.add_argument('--workers',type=int,default=3);p.add_argument('--max-seconds',type=float,default=180)
    p.add_argument('--candidate-folder',type=Path)
    p.add_argument('--max-steps',type=int,default=2600);p.add_argument('--baseline-only',action='store_true');p.add_argument('--config',type=Path)
    args=p.parse_args();baseline=ROOT/'baselines/hell_v1_9_1';verify_policy(baseline)
    out=ROOT/'ai_lab'/args.name
    if out.exists():raise RuntimeError('Experiment exists; use a fresh name to preserve prior results')
    out.mkdir(parents=True);candidate=args.candidate_folder.resolve() if args.candidate_folder else out/'candidate'
    modules=MODULES+tuple(name for name in ('hell_strategy','pvp_priors') if (ROOT/(name+'.py')).exists())
    manifest=verify_policy(candidate) if args.candidate_folder else freeze_policy(candidate,'lab_',modules)
    config=json.loads(args.config.read_text(encoding='utf-8')) if args.config else {}
    cases=[dict(out=str(out),baseline=str(baseline),candidate=str(candidate),knowledge=str(baseline/'knowledge.json'),
                baseline_only=args.baseline_only,hp=hp,seed=seed,seat=seat,budget=args.budget,old_budget_scale=args.old_budget_scale,
                max_seconds=args.max_seconds,max_steps=args.max_steps,config=config)
           for hp in map(int,args.hp.split(',')) for seed in range(args.seed_start,args.seed_start+args.seeds) for seat in (0,1)]
    metadata=dict(arguments=vars(args)|{'config':str(args.config) if args.config else None,'candidate_folder':str(candidate)},candidate=manifest,old_start_hp=10,
                  paired_seats=True,deck_seeds_fixed=True,player_data_written=False,production_budget=args.budget==4 and args.old_budget_scale==1)
    metadata['knowledge_sha256']=hashlib.sha256((baseline/'knowledge.json').read_bytes()).hexdigest()
    metadata['engine_hashes']={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('engine.py','cards.py','card_controls.py','ai_lab.py','tools/hell_arena.py')}
    (out/'experiment.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    results=[];began=time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        futures={pool.submit(match,case):case for case in cases}
        for future in as_completed(futures):
            result=future.result();results.append(result)
            grouped=[]
            for hp in sorted({r['new_start_hp'] for r in results},reverse=True):
                rows=[r for r in results if r['new_start_hp']==hp];wins=sum(r['new_win'] for r in rows)
                grouped.append(dict(hp=hp,games=len(rows),wins=wins,losses=sum(r['old_win'] for r in rows),draws=sum(r['draw'] for r in rows),
                                    unfinished=sum(r['unfinished'] for r in rows),win_rate=wins/len(rows),wilson95=wilson(wins,len(rows))))
            report=dict(groups=grouped,completed=len(results),scheduled=len(cases),seconds=round(time.perf_counter()-began,2),games=results)
            temporary=out/'results.tmp'
            temporary.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(out/'results.json')
            print(json.dumps(dict(completed=len(results),total=len(cases),last=result,groups=grouped),ensure_ascii=False),flush=True)

if __name__=='__main__':main()
