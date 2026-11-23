"""Turn-level comparison of human play against the current model (2026-11-13, user: 「按照建議執行」 on
「有辦法讓模型嘗試理解人類的整局決策，而非當步驟決策嗎」).

For every human turn of the recorded human-vs-Hell games under the run's rules: at the human's first decision of the
turn (after the opening draw, so the human's hand is known), the opponent's hidden cards and both decks are resampled
--worlds times (rl_duel.midgame.sample_position). In each world two lines are played to the end against the C++ old
Hell (virtual clock, the model moving by argmax, memory from zero at hand-over in both arms):
  human plan : the human's recorded actions of that turn are replayed in the Python engine (the Hell answers its
               response windows with the Python Hell at --budget seconds); when an action is no longer legal in the
               resampled world the plan stops there; the model then takes over from the end of the turn (or earlier).
  model plan : the model plays from the same turn start.
The gain = P(win | human plan) - P(win | model plan) over the worlds. Turns with gain >= --gain are the verified better
turn plans; they are the material for strategic concepts (tips rules, exam cases), never for imitation.
Reads private replays and journals; writes only per-turn summaries (tokens, no hidden cards) to --out.
"""
import argparse
import copy
import gzip
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'


def wilson(wins,games,z=1.96):
    import math
    if not games:return (0.,1.)
    p=wins/games;d=1+z*z/games;c=p+z*z/(2*games);m=z*math.sqrt(p*(1-p)/games+z*z/(4*games*games))
    return ((c-m)/d,(c+m)/d)


def parse():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--checkpoint',type=Path)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--directory',type=Path,default=PROTO.parent/'牌譜')
    p.add_argument('--games',type=int,default=0,help='At most this many games (0: all)');p.add_argument('--only',help='Only this replay id prefix')
    p.add_argument('--worlds',type=int,default=12);p.add_argument('--budget',type=float,default=.3,help='Python Hell seconds per in-turn response')
    p.add_argument('--threads',type=int,default=6);p.add_argument('--gain',type=float,default=.25);p.add_argument('--seed-start',type=int,default=7_830_000_001)
    p.add_argument('--skip-plain',action='store_true',default=True,help='Skip turns where the human only ended the turn')
    p.add_argument('--list',action='store_true',help='Only replay the games and report their human turns (no rollouts)')
    p.add_argument('--mode',choices=('solo','multi'),default='solo',help='solo: human vs Hell replays (seat 0); multi: human vs human replays (both seats)')
    p.add_argument('--seats',default=None,help='Comma-separated seats whose turns are evaluated (default 0 for solo, 0,1 for multi)')
    p.add_argument('--opponent',choices=('hell','model'),default='hell',help='Who plays the other seat in both arms: the C++ old Hell, or the model itself')
    a=p.parse_args();a.seats=[int(s) for s in (a.seats or ('0' if a.mode=='solo' else '0,1')).split(',') if s]
    if not a.seats or any(s not in (0,1) for s in a.seats):p.error('--seats must name seat 0 and/or 1')
    return a


def main():
    a=parse();run=a.run.resolve()
    status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
    rules=Path(status['rules']['directory']);os.environ['XUANZHAN_RULES_DIR']=str(rules)
    launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig')) if (run/'launch.json').exists() else {}
    build=Path((launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build');os.environ['XZ_ENGINE_BUILD']=str(build);os.environ.setdefault('OMP_NUM_THREADS','2')
    # The run's rules copy must shadow the live game files (`import engine`): the live engine may have moved on.
    # ygo_trainer re-inserts the prototype folder at the front of sys.path, so the rules modules are imported first
    # and stay cached in sys.modules.
    sys.path[:0]=[str(rules),str(SIM),str(PROTO)]
    import engine,cards,card_controls  # noqa: F401  (the run's copies)
    import numpy as np
    import torch
    import ygo_trainer as yt
    import xz_engine
    import rules_identity
    import replay_journal
    import engine as engine_module
    if Path(engine_module.__file__).resolve().parent!=rules.resolve():raise RuntimeError('The live engine shadowed the run\'s rules copy')
    # The journals were recorded under the run's rules; the live game files may have moved on (2026-11-13).
    replay_journal.rule_hashes=lambda:rules_identity.rule_hashes(rules)
    from replay_journal import replay_frames,engine_state,restore_state,JOURNAL_SUFFIX
    from rl_duel.checkpoint import load
    from rl_duel.environment import DuelEnv
    from rl_duel.rollout import legacy_action,advance
    from rl_duel.features import PublicMemory
    from rl_duel.concepts import memory_dump,memory_load
    from rl_duel.midgame import sample_position
    from rl_duel.human import _matches
    from combo_book import action_token
    from ai_lab import LabStore,load_policy
    from tools.paired_eval import lower_priority
    from replays import ReplayStore
    sys.path.insert(0,str(PROTO/'tools'));from training_report import token_text
    lower_priority();torch.set_num_threads(2)
    checkpoint=a.checkpoint or max((run/'checkpoints').glob('ema-*.pt'),key=lambda p:p.name)
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    if device.type=='cuda':torch.cuda.set_per_process_memory_fraction(.12)
    model,payload=load(checkpoint,strict_engine=False);model.to(device).eval()
    knowledge=json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'))
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);(out/'turns').mkdir(exist_ok=True)
    meta=dict(protocol='turn-plan-eval-v1',run=str(run),checkpoint=str(checkpoint),update=payload['progress']['updates'],weight_hash=payload['weight_hash'],
              memory=getattr(model,'memory',0),rules=str(rules),build=str(build),worlds=a.worlds,budget=a.budget,gain=a.gain,seed_start=a.seed_start,
              mode=a.mode,seats=a.seats,opponent=a.opponent,
              started=time.strftime('%Y-%m-%d %H:%M:%S'),trains_nothing=True,not_formal_win_rate=True,no_imitation=True)
    (out/'meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')

    # ---- replays: every human turn's start position and the human's recorded plan ---------------------------------
    store=ReplayStore(a.directory);root=store.root;version=status['rules']['version']
    if a.mode=='solo':games=[it for it in store.catalog() if it.get('game_version')==version and it.get('status')=='finished' and it.get('mode')=='solo' and it.get('difficulty')=='hell']
    else:games=[it for it in store.catalog() if it.get('game_version')==version and it.get('status')=='finished' and it.get('mode')=='multi']  # human vs human (2026-11-13)
    if a.only:
        prefixes=[p for p in a.only.split(',') if p]
        games=[it for it in games if any(it['id'].startswith(p) for p in prefixes)]
    games.sort(key=lambda it:it['filename'])
    if a.games:games=games[:a.games]
    print(json.dumps(dict(phase='games',count=len(games),version=version,mode=a.mode,seats=a.seats,opponent=a.opponent),ensure_ascii=False),flush=True)

    def human_turns(record,journal,seat=0):
        """[(position, plan)] per turn of the human in `seat`: position at that seat's first free decision of the round;
        plan = the seat's recorded actions of that round (raw action dicts) with their tokens."""
        memories=[PublicMemory(),PublicMemory()];turns=[];current=None;round_seen=set()
        for ev in replay_frames(record,journal):
            with patch('engine.time.time',return_value=record['frames'][ev['index']]['at']):
                if ev['before'] is not None and ev['action'] and ev['actor'] in (0,1):memories[ev['actor']].own_action(ev['before'].snapshot(ev['actor']),ev['action'])
                g=ev['game']
                for i in (0,1):memories[i].update(g.snapshot(i))
                if current is not None and ev['action'] and ev['actor']==seat and ev['index']>current['frame']:
                    view=ev['before'].snapshot(seat)
                    current['plan'].append(dict(action=copy.deepcopy(ev['action']),token=action_token(view,ev['action']),frame=ev['index']))
                if current is not None and (g.winner is not None or g.turn!=seat or g.round!=current['round']):
                    turns.append(current);current=None
                if g.winner is None and g.turn==seat and not(g.stack or g.prompt or g.operation) and g.round not in round_seen:
                    round_seen.add(g.round)
                    current=dict(frame=ev['index'],round=g.round,seat=seat,hp=[p['hp'] for p in g.players],plan=[],
                                 position=dict(actor=seat,world=engine_state(g),memories=[memory_dump(m) for m in memories]))
        if current is not None:turns.append(current)
        return turns

    # ---- the human plan in a resampled world -----------------------------------------------------------------------
    def normalize(action,game):
        action=copy.deepcopy(action)
        if action.get('type')=='play' and action.get('card') in game.cards:
            base=game.base(action['card'])
            if base in ('H5','D5'):action.setdefault('mode','spear')
            if base in ('S3','C3'):action.setdefault('mode','fusion')
            if base=='DQ' and action.get('target') and not action.get('sacrifice'):action['sacrifice']=action.pop('target')
        return action

    def pick(obs,action,state):
        """Option index at this observation for the human action being executed, or None when it is not legal here."""
        phase=obs.context['phase'];options=obs.options
        if phase=='root':
            for n,o in enumerate(options):
                if o['type']==action['type'] and (o.get('card')==action.get('card') or action.get('type') in ('end','pass','end_operation','start_operation')):return n
            return None
        if phase=='plan':
            for n,o in enumerate(options):
                if _matches(o,action):return n
            return None
        if phase=='cost':
            wanted=[u for u in action.get('cost',[]) if u not in state['paid']]
            for n,o in enumerate(options):
                if wanted and o.get('value')==wanted[0]:state['paid'].append(wanted[0]);return n
            return None
        if phase=='prompt':
            if action.get('type')!='choose':return None
            values=action.get('values',[]);selected=state.setdefault('prompt_selected',[])
            for n,o in enumerate(options):
                if o['type']=='pick_prompt' and o.get('_index') is not None and o['_index'] not in selected:
                    prompt=obs.view.get('prompt') or {}
                    opts=prompt.get('options') or []
                    if o['_index']<len(opts) and opts[o['_index']].get('value') in values:selected.append(o['_index']);return n
            for n,o in enumerate(options):
                if o['type']=='confirm_prompt':state['prompt_selected']=[];return n
            return None
        return None

    def run_plan(sampled,hp,plan,seed,seat=0):
        """Execute the human's plan in the sampled world; returns (position for hand-over or None, winner or None, executed).
        The other seat's in-turn responses come from the Python old Hell (--opponent hell) or from the model itself
        (--opponent model; its memory starts empty here, as it does at the hand-over)."""
        g=restore_state(sampled['world']);other=1-seat
        env=DuelEnv(seed,g.players[seat]['hp'],seat,max_decisions=4000,game=g,opponent_hp=g.players[other]['hp'])
        env.memories=[memory_load(m) for m in sampled['memories']];env.observe_all();hell=None
        if a.opponent=='hell':
            cls=load_policy(PROTO/'baselines/hell_v1_9_1');hell=cls('hell',LabStore(knowledge),f'turn-plan-{seed}',player=other,seed=seed*2+1)
            hell.profile=dict(hell.profile,search_seconds=a.budget,reaction_seconds=a.budget*.4,delay=0)
        elif getattr(model,'memory',0):model.begin_session()
        queue=[normalize(p['action'],g) for p in plan];executed=0;state=dict(paid=[]);current=None;steps=0;round0=g.round
        while True:
            obs=env.observation()
            if obs is None or env.game.winner is not None:return None,env.game.winner,executed
            if env.game.turn!=seat or env.game.round!=round0:break  # the human's turn is over
            if obs.actor==other:
                if hell is None:
                    with torch.no_grad():distribution,_=model.distribution(obs.state,obs.actions,advance=bool(getattr(model,'memory',0)))
                    advance(env,obs,int(distribution.logits.argmax()));steps+=1
                    if env.error:return None,None,executed
                    continue
                action=legacy_action(env,hell,obs);view=obs.view;env.external_step(other,action)
                if env.error:env.trace.append(dict(actor=other,type='rejected',action=action,reason=env.error));env.error=None
                else:
                    hell.memory['decisions']+=1;hell.last_action=copy.deepcopy(action);hell.record_combination(view,action)
                    if action['type'] not in ('choose','pass'):hell.turn_actions+=1
                continue
            if current is None:
                if not queue:break  # plan exhausted before the turn ended: the model takes over now
                current=queue.pop(0);state=dict(paid=[])
            index=pick(obs,current,state)
            if index is None and obs.context['phase']=='root' and current['type'] not in ('pass','start_operation'):
                # A response window the human let expire in the recording (timers are not actions): decline it.
                passing=next((n for n,o in enumerate(obs.options) if o['type']=='pass'),None)
                if passing is not None and state.setdefault('passes',0)<40:
                    state['passes']+=1;advance(env,obs,passing);steps+=1
                    if env.error:return None,None,executed
                    continue
            if index is None:  # not legal in this world: hand over here
                if os.environ.get('TURN_PLAN_DEBUG'):
                    print(json.dumps(dict(phase='break',round=round0,executed=executed,obs_phase=obs.context['phase'],actor=obs.actor,
                                          action={k:v for k,v in current.items() if k!='cost'},
                                          options=[(o.get('type'),o.get('card'),o.get('target')) for o in obs.options]),ensure_ascii=False,default=str),flush=True)
                break
            advance(env,obs,index)
            if env.error:return None,None,executed  # rejected: treat as a failed world
            steps+=1
            if obs.context['phase']=='root' and current['type'] in ('end','pass','end_operation','start_operation'):current=None;executed+=1
            elif obs.context['phase'] in ('root','plan','cost','prompt'):
                # The action is complete once the engine no longer asks for its parts: detect by a new root/prompt owner.
                nxt=env.observation()
                if nxt is None or nxt.context['phase'] in ('root',) or nxt.actor!=seat or env.game.turn!=seat:
                    current=None;executed+=1
            if steps>400:break
        if env.game.winner is not None:return None,env.game.winner,executed
        return dict(actor=seat,world=engine_state(env.game),memories=[memory_dump(m) for m in env.memories]),None,executed

    # ---- the model from a position (C++ old Hell, argmax, memory from zero) --------------------------------------------
    def play_out(jobs,seat=0):
        """Finish the games from the hand-over positions: the model (argmax) in `seat`, the C++ old Hell or the model
        itself (--opponent model: network 1 is the same model, memory from zero) in the other seat."""
        if not jobs:return {}
        runner=xz_engine.Runner(a.threads);runner.set_hell(knowledge,.5,.00089)
        seeds=list(jobs);positions=[jobs[s] for s in seeds]
        runner.start_positions(positions,seeds,[seat]*len(seeds),hell=a.opponent=='hell',versus=True,shaping=0.,max_decisions=4000)
        bank=yt.MemoryBank([model,model],record=False);wins={}
        while True:
            for game in bank.finish(runner.collect()):
                r=game['result']
                if game['failure'] or r.get('error') or r.get('unfinished'):wins[r['seed']]=None
                else:wins[r['seed']]=bool(r['learner_win']) if 'learner_win' in r else r['winner']==seat
            if not runner.active():break
            batch=runner.batch();counts=batch['counts'];n=len(counts);starts=np.concatenate(([0],np.cumsum(counts)))
            choices=np.zeros(n,dtype=np.int64);logps=np.zeros(n,dtype=np.float32);values=np.zeros(n,dtype=np.float32)
            for network in (0,1):
                idx=np.flatnonzero(batch['networks']==network)
                if not len(idx):continue
                acts=batch['actions'] if len(idx)==n else np.concatenate([batch['actions'][starts[k]:starts[k+1]] for k in idx])
                if bank.active:
                    memory=bank.fetch(network,batch['seeds'][idx],batch['actors'][idx],device)
                    c,l,v,new=yt.infer(model,batch['states'][idx],acts,counts[idx],deterministic=True,memory=memory)
                    for k,(seed,actor) in enumerate(zip(batch['seeds'][idx],batch['actors'][idx])):bank.state[(network,int(seed),int(actor))]=(new[0][k],new[1][k])
                else:c,l,v=yt.infer(model,batch['states'][idx],acts,counts[idx],deterministic=True)
                choices[idx]=c;logps[idx]=l;values[idx]=v
            runner.act(choices.tolist(),logps.tolist(),values.tolist())
        return wins

    rows=[];started=time.time()
    for n,it in enumerate(games):
        record=json.loads(gzip.decompress((root/it['filename']).read_bytes()))
        journal_path=root/'訓練重播'/(record['id']+JOURNAL_SUFFIX)
        if not journal_path.exists():print(json.dumps(dict(phase='skip',game=it['id'][:12],reason='no journal')),flush=True);continue
        journal=json.loads(gzip.decompress(journal_path.read_bytes()))
        for seat in a.seats:
            try:turns=human_turns(record,journal,seat)
            except Exception as exc:print(json.dumps(dict(phase='skip',game=it['id'][:12],seat=seat,file=it['filename'],reason=repr(exc)[:200]),ensure_ascii=False),flush=True);continue
            if a.list:
                print(json.dumps(dict(phase='replayed',game=it['id'][:12],seat=seat,file=it['filename'],turns=len(turns),
                                      meaningful=sum(1 for t in turns if any(p['action'].get('type') in ('play','summon','attack','set') for p in t['plan'])),
                                      frames=len(record['frames'])),ensure_ascii=False),flush=True);continue
            for t,turn in enumerate(turns):
                meaningful=[p for p in turn['plan'] if p['action'].get('type') in ('play','summon','attack','set','release_domain','discard_equip')]
                if a.skip_plain and not meaningful:continue
                seed0=a.seed_start+n*100000+seat*50000+t*1000
                human_jobs={};human_done={};executed=[];errors=0
                for k in range(a.worlds):
                    seed=seed0+k*2+1
                    try:
                        sampled=sample_position(turn['position'],seed)
                        position,winner,done=run_plan(sampled,turn['hp'],turn['plan'],seed,seat)
                        executed.append(done)
                        if winner is not None:human_done[seed]=winner==seat
                        elif position is not None:human_jobs[seed]=position
                        else:errors+=1
                    except Exception as exc:
                        errors+=1
                        if errors<=2:print(json.dumps(dict(phase='world_error',game=it['id'][:12],seat=seat,round=turn['round'],error=repr(exc)[:160]),ensure_ascii=False),flush=True)
                human_wins=play_out(human_jobs,seat);human_wins.update(human_done)
                model_jobs={}
                for k in range(a.worlds):
                    seed=seed0+k*2+2
                    try:model_jobs[seed]=sample_position(turn['position'],seed)
                    except Exception:pass
                model_wins=play_out(model_jobs,seat)
                h=[w for w in human_wins.values() if w is not None];m=[w for w in model_wins.values() if w is not None]
                row=dict(game=it['id'][:12],file=it['filename'],seat=seat,opponent=a.opponent,round=turn['round'],frame=turn['frame'],hp=turn['hp'],
                         plan=[p['token'] for p in turn['plan']],plan_text=[token_text(p['token']) for p in turn['plan']],actions=len(turn['plan']),
                         executed_mean=round(sum(executed)/len(executed),2) if executed else 0,fully_executed=sum(1 for x in executed if x>=len(turn['plan'])),
                         human_games=len(h),human_wins=sum(h),human_win_rate=round(sum(h)/len(h),3) if h else None,
                         model_games=len(m),model_wins=sum(m),model_win_rate=round(sum(m)/len(m),3) if m else None,errors=errors)
                row['gain']=None if row['human_win_rate'] is None or row['model_win_rate'] is None else round(row['human_win_rate']-row['model_win_rate'],3)
                name=f'{it["id"][:12]}-r{turn["round"]:02d}.json' if a.mode=='solo' else f'{it["id"][:12]}-s{seat}-r{turn["round"]:02d}.json'
                rows.append(row);(out/'turns'/name).write_text(json.dumps(row,ensure_ascii=False,indent=1),encoding='utf-8')
                print(json.dumps(dict(phase='turn',game=row['game'],seat=seat,round=row['round'],actions=row['actions'],executed=row['executed_mean'],human=row['human_win_rate'],
                                      model=row['model_win_rate'],gain=row['gain'],errors=errors,minutes=round((time.time()-started)/60,1)),ensure_ascii=False),flush=True)
            write_summary(out,meta,rows,a,token_text)
    write_summary(out,meta,rows,a,token_text)
    print(json.dumps(dict(phase='done',turns=len(rows),minutes=round((time.time()-started)/60,1),out=str(out)),ensure_ascii=False),flush=True)


def write_summary(out,meta,rows,a,token_text):
    scored=[r for r in rows if r['gain'] is not None]
    better=[r for r in scored if r['gain']>=a.gain];worse=[r for r in scored if r['gain']<=-a.gain]
    summary=dict(meta=meta,turns=len(rows),scored=len(scored),human_better=len(better),model_better=len(worse),
                 mean_gain=round(sum(r['gain'] for r in scored)/len(scored),3) if scored else None,
                 mean_human=round(sum(r['human_win_rate'] for r in scored)/len(scored),3) if scored else None,
                 mean_model=round(sum(r['model_win_rate'] for r in scored)/len(scored),3) if scored else None,
                 fully_executed_share=round(sum(r['fully_executed'] for r in rows)/max(1,sum(meta['worlds'] for _ in rows)),3) if rows else None,
                 rows=sorted(scored,key=lambda r:-r['gain']),finished=time.strftime('%Y-%m-%d %H:%M:%S'))
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
    multi=a.mode=='multi';opponent='舊地獄' if a.opponent=='hell' else '模型自己'
    if multi:
        summary['by_seat']={str(s):dict(turns=len(rs),mean_gain=round(sum(r['gain'] for r in rs)/len(rs),3),mean_human=round(sum(r['human_win_rate'] for r in rs)/len(rs),3),
                                       mean_model=round(sum(r['model_win_rate'] for r in rs)/len(rs),3)) for s in a.seats for rs in [[r for r in scored if r.get('seat')==s]] if rs}
        (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
    title='人類回合計畫 vs 模型' if not multi else '人對人牌譜：兩邊玩家的回合計畫 vs 模型'
    lines=[f'# {title}（第 {meta["update"]} 次更新，對手：{opponent}）','',
           f'{len(rows)} 個人類回合，{len(scored)} 個有分數；每回合 {meta["worlds"]} 個重抽暗牌的世界。人類計畫平均勝率 {summary["mean_human"]}，模型平均 {summary["mean_model"]}，'
           f'人類明顯較好（差距 ≥ {a.gain}）{len(better)} 回合，模型明顯較好 {len(worse)} 回合。人類計畫在重抽世界裡完整執行的比例 {summary["fully_executed_share"]}。','']
    if multi:
        for s,v in summary.get('by_seat',{}).items():lines.append(f'- 座位 {s}：{v["turns"]} 回合，人類 {v["mean_human"]}，模型 {v["mean_model"]}，差距 {v["mean_gain"]:+.3f}')
        lines+=['','| 局 | 座位 | 回合 | 血量 | 人類這回合 | 執行步數 | 人類勝率 | 模型勝率 | 差距 |','|---|---|---|---|---|---|---|---|---|']
    else:lines+=['| 局 | 回合 | 血量 | 人類這回合 | 執行步數 | 人類勝率 | 模型勝率 | 差距 |','|---|---|---|---|---|---|---|---|']
    for r in summary['rows']:
        plan=' → '.join(r['plan_text'])[:160];seat_cell=f' {r.get("seat",0)} |' if multi else ''
        lines.append(f'| {r["game"]} |{seat_cell} {r["round"]} | {r["hp"][0]}/{r["hp"][1]} | {plan} | {r["executed_mean"]}/{r["actions"]} | {r["human_win_rate"]} | {r["model_win_rate"]} | {r["gain"]:+.2f} |')
    (out/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__=='__main__':main()
