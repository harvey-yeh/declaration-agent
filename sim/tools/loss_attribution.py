"""Loss attribution (2026-11-12, user: 「做出來之後要如何讓模型學習」→「好開始執行」): which own decision lost a game, and
what else would have won.

Phase 1 - play standard-opening games in the Python engine: the policy (argmax) against the frozen Python old Hell
(search budget --budget s per decision; 0.5 s has the same strength as the formal 4 s, P0 check of 2026-11-07).
At every own decision the position (engine state + both public memories), the legal options and the policy's value
estimate are recorded. Nothing here trains or promotes a model.

Phase 2 - for each LOST game, rank the own decisions by the drop of the value estimate to the next own decision
(the terminal loss counts as -1). For the --top decisions, every legal option (the actual one included, at most
--max-options by policy probability) is replayed from that position on --worlds worlds sampled consistently with the
learner's own view (rl_duel.midgame.sample_position: opponent hand, both decks and unknown identities resampled, the
learner's feature vector unchanged); the option is applied in the Python engine, then the C++ engine finishes the game
with the same policy (argmax) against the C++ old Hell on the virtual clock. Options are compared by win rate.

Usage (sim):  python -X utf8 tools/loss_attribution.py --out runs/ygo04-rules1120/diagnostics/loss-attribution/<label>
              [--run ...] [--checkpoint ema.pt] [--seeds 24] [--hp 8] [--top 3] [--worlds 24] [--max-options 8]
Outputs: games/game-<seed>-<seat>.json.gz (positions), attribution/<seed>-<seat>.json, summary.json, summary.md
"""
import argparse
import copy
import gzip
import json
import math
import os
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'


def wilson(wins,games,z=1.96):
    if not games:return (0.,1.)
    p=wins/games;d=1+z*z/games;c=p+z*z/(2*games);m=z*math.sqrt(p*(1-p)/games+z*z/(4*games*games))
    return ((c-m)/d,(c+m)/d)


def parse():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--checkpoint',type=Path)
    p.add_argument('--rules',type=Path,help='Rules directory (default: the run\'s rules copy)')
    p.add_argument('--build',type=Path,help='C++ build (default: the run\'s launch.json XZ_ENGINE_BUILD)')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seeds',type=int,default=24);p.add_argument('--seed-start',type=int,default=5_000_396_001)
    p.add_argument('--hp',type=int,default=8);p.add_argument('--budget',type=float,default=.5)
    p.add_argument('--top',type=int,default=3);p.add_argument('--worlds',type=int,default=24)
    p.add_argument('--max-options',type=int,default=8);p.add_argument('--threads',type=int,default=4)
    p.add_argument('--only-lost',action='store_true',default=True)
    p.add_argument('--skip-generation',action='store_true',help='Reuse games/ already recorded in --out')
    return p.parse_args()


def main():
    a=parse();run=a.run.resolve()
    status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
    rules=a.rules or Path(status['rules']['directory']);os.environ['XUANZHAN_RULES_DIR']=str(rules)
    launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig')) if (run/'launch.json').exists() else {}
    build=a.build or Path((launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build')
    os.environ['XZ_ENGINE_BUILD']=str(build);os.environ.setdefault('OMP_NUM_THREADS','2')
    sys.path[:0]=[str(rules),str(SIM),str(PROTO)]  # the run's rules copy shadows the live game files (2026-11-13)
    import engine,cards,card_controls  # noqa: F401  imported first so ygo_trainer's path changes cannot swap in the live engine
    import numpy as np
    import torch
    import ygo_trainer as yt
    import xz_engine
    from rl_duel.checkpoint import load
    from rl_duel.environment import DuelEnv
    from rl_duel.rollout import legacy_action,advance
    from rl_duel.concepts import memory_dump,memory_load
    from rl_duel.midgame import sample_position
    from replay_journal import engine_state,restore_state
    from combo_book import action_token
    from ai_lab import LabStore,load_policy
    from tools.paired_eval import lower_priority
    lower_priority();torch.set_num_threads(2)
    checkpoint=a.checkpoint or max((run/'checkpoints').glob('ema-*.pt'),key=lambda p:p.name)
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    if device.type=='cuda':torch.cuda.set_per_process_memory_fraction(.15)
    model,payload=load(checkpoint,strict_engine=False);model.to(device).eval()
    knowledge=json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'))
    out=a.out.resolve();(out/'games').mkdir(parents=True,exist_ok=True);(out/'attribution').mkdir(exist_ok=True)
    meta=dict(protocol='loss-attribution-v1',run=str(run),checkpoint=str(checkpoint),update=payload['progress']['updates'],
              weight_hash=payload['weight_hash'],rules=str(rules),build=str(build),hp=a.hp,budget=a.budget,seed_start=a.seed_start,
              seeds=a.seeds,worlds=a.worlds,top=a.top,max_options=a.max_options,started=time.strftime('%Y-%m-%d %H:%M:%S'),
              trains_nothing=True,not_formal_win_rate=True)
    (out/'meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')

    def describe(view,option):
        token=action_token(view,option);plans=option.get('_plans') or []
        if plans:token['plans']=[action_token(view,p) for p in plans[:4]]
        return token

    # ---- phase 1: play and record -------------------------------------------------------------------------------
    def play(seed,seat):
        cls=load_policy(PROTO/'baselines/hell_v1_9_1')
        baseline=cls('hell',LabStore(knowledge),f'attribution-seed-{seed}',player=1-seat,seed=seed*2+1-seat)
        baseline.profile=dict(baseline.profile,search_seconds=a.budget,reaction_seconds=a.budget*.4,delay=0)
        env=DuelEnv(seed,a.hp,seat,max_decisions=4000);obs=env.observation();decisions=[];started=time.time()
        while obs is not None:
            actor=obs.actor
            if actor!=seat:
                action=legacy_action(env,baseline,obs);view=obs.view;obs=env.external_step(actor,action)
                if env.error:env.trace.append(dict(actor=actor,type='rejected',action=copy.deepcopy(action),reason=env.error,policy='frozen_baseline'))
                else:
                    baseline.memory['decisions']+=1;baseline.last_action=copy.deepcopy(action);baseline.record_combination(view,action)
                    if action['type'] not in ('choose','pass'):baseline.turn_actions+=1
                continue
            with torch.no_grad():distribution,value=model.distribution(obs.state,obs.actions)
            probs=distribution.probs.float().cpu().numpy();index=int(probs.argmax())
            decisions.append(dict(n=len(decisions),round=env.game.round,turn=env.game.turn,phase=obs.context['phase'],
                hp=[p['hp'] for p in env.game.players],value=float(value),chosen=index,probs=[round(float(x),4) for x in probs],
                options=[describe(obs.view,o) for o in obs.options],
                position=dict(actor=seat,world=engine_state(env.game),memories=[memory_dump(m) for m in env.memories])))
            obs=advance(env,obs,index)
        result=env.result();result.update(seed=seed,learner_seat=seat,seconds=round(time.time()-started,1),
                                          learner_win=env.game.winner==seat,winner=env.game.winner)
        return dict(result=result,decisions=decisions)

    games=[]
    for n in range(a.seeds):
        for seat in (0,1):
            seed=a.seed_start+2*n;path=out/'games'/f'game-{seed}-{seat}.json.gz'
            if path.exists():record=json.loads(gzip.decompress(path.read_bytes()))
            elif a.skip_generation:continue
            else:
                record=play(seed,seat)
                path.write_bytes(gzip.compress(json.dumps(record,ensure_ascii=False).encode('utf-8'),compresslevel=3))
            r=record['result'];games.append(record)
            print(json.dumps(dict(phase='game',seed=seed,seat=seat,win=r['learner_win'],turns=r.get('turns'),decisions=len(record['decisions']),
                                  error=r.get('error'),seconds=r.get('seconds')),ensure_ascii=False),flush=True)
    lost=[g for g in games if not g['result']['learner_win'] and not g['result'].get('error')]
    print(json.dumps(dict(phase='generated',games=len(games),lost=len(lost)),ensure_ascii=False),flush=True)

    # ---- phase 2: blame and branch ------------------------------------------------------------------------------
    def rollouts(jobs):
        """jobs: {seed: position}; positions already stepped in Python. Returns {seed: learner_win}."""
        if not jobs:return {}
        runner=xz_engine.Runner(a.threads);runner.set_hell(knowledge,.5,.00089)
        seeds=sorted(jobs);positions=[jobs[s] for s in seeds]
        runner.start_positions(positions,seeds,[p['actor'] for p in positions],hell=True,versus=True,shaping=0.,max_decisions=4000)
        wins={}
        while True:
            for game in runner.collect():
                r=game['result']
                if game['failure'] or r.get('error') or r.get('unfinished'):
                    raise RuntimeError('Branch rollout failed: '+str(r.get('error') or game['failure'] or 'unfinished'))
                wins[r['seed']]=bool(r['learner_win']) if 'learner_win' in r else r['winner']==jobs[r['seed']]['actor']
            if not runner.active():break
            batch=runner.batch();c,l,v=yt.infer(model,batch['states'],batch['actions'],batch['counts'],deterministic=True)
            runner.act(c.tolist(),l.tolist(),v.tolist())
        return wins

    def branch(record,label):
        seat=record['result']['learner_seat'];decisions=record['decisions'];seed0=record['result']['seed']
        values=[d['value'] for d in decisions]+[-1.]
        for i,d in enumerate(decisions):d['drop']=values[i]-values[i+1]
        eligible=[d for d in decisions if len(d['options'])>=2 and d['phase'] in ('root','plan')]
        candidates=sorted(eligible,key=lambda d:-d['drop'])[:a.top]
        report=dict(seed=seed0,seat=seat,winner=record['result']['winner'],decisions=len(decisions),
                    curve=[dict(n=d['n'],round=d['round'],phase=d['phase'],value=round(d['value'],3),drop=round(d['drop'],3)) for d in decisions],
                    candidates=[])
        for d in candidates:
            order=sorted(range(len(d['options'])),key=lambda j:-d['probs'][j])
            keep=[d['chosen']]+[j for j in order if j!=d['chosen']][:a.max_options-1]
            jobs={};done={};errors={}
            for j in keep:
                for k in range(a.worlds):
                    seed=seed0*1000+d['n']*10000+j*100+k+1
                    try:
                        sampled=sample_position(d['position'],seed);g=restore_state(sampled['world'])
                        env=DuelEnv(seed,g.players[seat]['hp'],seat,max_decisions=4000,game=g,opponent_hp=g.players[1-seat]['hp'])
                        env.memories=[memory_load(m) for m in sampled['memories']];env.observe_all();obs=env.observation()
                        if obs is None or obs.actor!=seat or len(obs.options)!=len(d['options']):raise ValueError('Sampled position offers different options')
                        advance(env,obs,j)
                        if env.error:raise ValueError('rejected: '+str(env.error))
                        if env.game.winner is not None:done[seed]=env.game.winner==seat
                        else:jobs[seed]=dict(actor=seat,world=engine_state(env.game),memories=[memory_dump(m) for m in env.memories])
                    except Exception as exc:errors[seed]=repr(exc)[:200]
            wins=rollouts(jobs);wins.update(done)
            options=[]
            for j in keep:
                ks=[seed0*1000+d['n']*10000+j*100+k+1 for k in range(a.worlds)];w=[wins[s] for s in ks if s in wins]
                options.append(dict(index=j,actual=j==d['chosen'],token=d['options'][j],probability=d['probs'][j],games=len(w),wins=sum(w),
                                    win_rate=round(sum(w)/len(w),3) if w else None,wilson95=[round(x,3) for x in wilson(sum(w),len(w))],
                                    errors=sum(1 for s in ks if s in errors)))
            actual=next(o for o in options if o['actual']);played=[o for o in options if o['games']]
            # A position the sampler cannot rebuild (every world errored) is reported with its errors, not dropped.
            best=max(played,key=lambda o:o['win_rate'] or 0) if played else None
            entry=dict(n=d['n'],round=d['round'],turn=d['turn'],phase=d['phase'],hp=d['hp'],value=round(d['value'],3),drop=round(d['drop'],3),
                       options=options,actual_win_rate=actual['win_rate'],best_index=best['index'] if best else None,
                       best_win_rate=best['win_rate'] if best else None,
                       gain=None if best is None or actual['win_rate'] is None else round(best['win_rate']-actual['win_rate'],3),
                       sample_errors=list(dict.fromkeys(errors.values()))[:3],error_count=len(errors))
            report['candidates'].append(entry)
            print(json.dumps(dict(phase='branch',game=label,n=d['n'],round=d['round'],drop=entry['drop'],actual=actual['win_rate'],
                                  best=best['win_rate'] if best else None,best_token=best['token'] if best else None,errors=len(errors),
                                  error=entry['sample_errors'][:1]),ensure_ascii=False),flush=True)
        (out/'attribution'/f'{label}.json').write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
        return report

    reports=[]
    for g in lost:
        label=f'{g["result"]["seed"]}-{g["result"]["learner_seat"]}';path=out/'attribution'/f'{label}.json'
        reports.append(json.loads(path.read_text(encoding='utf-8')) if path.exists() else branch(g,label))
    # ---- summary -------------------------------------------------------------------------------------------------
    lines=[f'# 輸局歸因 {out.name}','',f'權重：第 {meta["update"]} 次更新的移動平均；{a.hp} 血對 Python 舊地獄（每步 {a.budget} 秒）；'
           f'{len(games)} 局，輸 {len(lost)} 局。每個候選步在 {a.worlds} 個重新抽暗牌的世界上，各選項由同一模型接著打完（對 C++ 舊地獄）。','',
           '| 局 | 第幾步 | 回合 | 估計勝率掉幅 | 實際下法 | 實際勝率 | 最好的選項 | 其勝率 | 差距 |','|---|---|---|---|---|---|---|---|---|']
    turning=[];rows=[]
    for r in reports:
        for c in r['candidates']:
            act=next(o for o in c['options'] if o['actual']);best=next((o for o in c['options'] if o['index']==c['best_index']),act)
            lines.append(f'| {r["seed"]}-{r["seat"]} | {c["n"]} | {c["round"]} | {c["drop"]:+.2f} | {json.dumps(act["token"],ensure_ascii=False)} | '
                         f'{act["win_rate"]} | {json.dumps(best["token"],ensure_ascii=False)} | {best["win_rate"]} | {c["gain"]:+.2f} |' if c['gain'] is not None else
                         f'| {r["seed"]}-{r["seat"]} | {c["n"]} | {c["round"]} | {c["drop"]:+.2f} | {json.dumps(act["token"],ensure_ascii=False)} | — | — | — | — |')
            if c['gain'] is not None and c['gain']>=.25:turning.append(dict(game=f'{r["seed"]}-{r["seat"]}',n=c['n'],gain=c['gain'],actual=act['token'],better=best['token']))
            # The public table for the training report: no positions, no hidden cards, only what each option scored.
            rows.append(dict(game=f'{r["seed"]}-{r["seat"]}',n=c['n'],round=c['round'],hp=c['hp'],value=c['value'],drop=c['drop'],
                             actual=act['token'],actual_probability=act['probability'],actual_win_rate=act['win_rate'],actual_games=act['games'],
                             best=best['token'],best_probability=best['probability'],best_win_rate=best['win_rate'],best_games=best['games'],
                             gain=c['gain'],options=len(c['options']),error_count=c.get('error_count',0),sample_errors=c.get('sample_errors') or []))
    lines+=['',f'差距 ≥ 0.25 的轉折點：{len(turning)}']
    summary=dict(meta=meta,games=len(games),lost=len(lost),reports=len(reports),rows=rows,turning_points=turning,finished=time.strftime('%Y-%m-%d %H:%M:%S'))
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
    (out/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(phase='done',games=len(games),lost=len(lost),turning_points=len(turning),out=str(out)),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
