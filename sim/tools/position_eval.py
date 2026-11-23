"""Measured win rates from any position of a recorded game (2026-11-14, user: 「把你的建議都執行」).

The value curve of the replay viewer is an uncalibrated network output. This tool measures instead: from a position
of a recorded game, the hidden cards are resampled from ONE player's own view (rl_duel.midgame.sample_position, the
same information-safe sampler as the midgame starts) --worlds times, a line is played in each world, and the game is
finished by the current model (argmax, memory from zero at the hand-over) against the C++ old Hell or the model
itself. Every arm of one position uses the same sampled worlds, so arms are paired.

  reactions : every response window of the human seats (a pending action of the other player the human could answer).
              The human's recorded answer (or letting it pass) is compared with the model's own choice at that window;
              where they differ both lines are played out. This is the enemy-turn counterpart of turn_plan_eval.py.
  measure   : one position (--game, --frame, --seat): the model's measured win rate from there, optionally against the
              human's recorded continuation (--actual turn|window|next) and a supplied alternative line (--alt-file).

Reads private replays and journals; writes summaries only (tokens, no hidden cards). Trains nothing, never a formal
win rate, never imitation material: results feed concept exams and reports only.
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
from unittest.mock import patch

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
OPERATION=('start_operation','end_operation')


def wilson(wins,games,z=1.96):
    if not games:return (0.,1.)
    p=wins/games;d=1+z*z/games;c=p+z*z/(2*games);m=z*math.sqrt(p*(1-p)/games+z*z/(4*games*games))
    return (round((c-m)/d,3),round((c+m)/d,3))


def sign_test(plus,minus):
    """Two-sided exact sign test on the paired worlds that differ (McNemar)."""
    n=plus+minus
    if not n:return 1.
    k=min(plus,minus);p=sum(math.comb(n,i) for i in range(k+1))/2**n*2
    return round(min(1.,p),4)


class Evaluator:
    def __init__(self,run=SIM/'runs/ygo04-rules1120',checkpoint=None,threads=3,budget=.3,directory=None,gpu_fraction=.12,build=None):
        # build: another engine build of the same rules (forced_kill.py needs the search build: clone / key / advance)
        run=Path(run).resolve();self.run=run;self.threads=threads;self.budget=budget
        status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
        rules=Path(status['rules']['directory']);os.environ['XUANZHAN_RULES_DIR']=str(rules);self.rules=rules;self.version=status['rules']['version']
        launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig')) if (run/'launch.json').exists() else {}
        build=Path(build or (launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build');os.environ['XZ_ENGINE_BUILD']=str(build);os.environ.setdefault('OMP_NUM_THREADS','2')
        self.build=build
        # The run's rules copy must shadow the live game files: the live engine has moved on since 2026-11-13.
        sys.path[:0]=[str(rules),str(SIM),str(PROTO)]
        import engine,cards,card_controls  # noqa: F401  (the run's copies)
        import numpy as np
        import torch
        import ygo_trainer as yt
        import xz_engine
        import rules_identity
        import replay_journal
        if Path(engine.__file__).resolve().parent!=rules.resolve():raise RuntimeError('The live engine shadowed the run\'s rules copy')
        replay_journal.rule_hashes=lambda:rules_identity.rule_hashes(rules)
        from replay_journal import replay_frames,engine_state,restore_state,JOURNAL_SUFFIX
        from rl_duel.checkpoint import load
        from rl_duel.environment import DuelEnv
        from rl_duel.rollout import legacy_action,advance
        from rl_duel.features import PublicMemory
        from rl_duel.concepts import memory_dump,memory_load
        from rl_duel.midgame import sample_position
        from rl_duel.human import _matches
        from rl_duel.actions import strip_meta
        from combo_book import action_token
        from ai_lab import LabStore,load_policy
        from tools.paired_eval import lower_priority
        from replays import ReplayStore
        sys.path.insert(0,str(PROTO/'tools'));from training_report import token_text
        lower_priority();torch.set_num_threads(2)
        for name,value in dict(np=np,torch=torch,yt=yt,xz_engine=xz_engine,replay_frames=replay_frames,engine_state=engine_state,restore_state=restore_state,
                               JOURNAL_SUFFIX=JOURNAL_SUFFIX,DuelEnv=DuelEnv,legacy_action=legacy_action,advance=advance,PublicMemory=PublicMemory,
                               memory_dump=memory_dump,memory_load=memory_load,sample_position=sample_position,matches=_matches,strip_meta=strip_meta,
                               action_token=action_token,LabStore=LabStore,load_policy=load_policy,token_text=token_text,
                               rules_identity=rules_identity).items():setattr(self,name,value)
        checkpoint=Path(checkpoint) if checkpoint else max((run/'checkpoints').glob('ema-*.pt'),key=lambda p:p.name)
        self.device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        if self.device.type=='cuda':torch.cuda.set_per_process_memory_fraction(gpu_fraction)
        self.model,self.payload=load(checkpoint,strict_engine=False);self.model.to(self.device).eval();self.checkpoint=checkpoint
        self.memory=bool(getattr(self.model,'memory',0))
        self.knowledge=json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'))
        self.store=ReplayStore(directory or PROTO.parent/'牌譜');self.root=self.store.root

    def meta(self,**extra):
        return dict(run=str(self.run),checkpoint=str(self.checkpoint),update=self.payload['progress']['updates'],weight_hash=self.payload['weight_hash'],
                    memory=getattr(self.model,'memory',0),rules=str(self.rules),rules_version=self.version,build=str(self.build),budget=self.budget,
                    trains_nothing=True,not_formal_win_rate=True,no_imitation=True,**extra)

    # ---- recorded games ---------------------------------------------------------------------------------------------
    def games(self,mode='both',only=None):
        """Finished games of the run's rules: human vs Hell (solo) and/or human vs human (multi)."""
        items=[it for it in self.store.catalog() if self.same_rules(it) and it.get('status')=='finished' and
               ((mode in ('solo','both') and it.get('mode')=='solo' and it.get('difficulty')=='hell') or (mode in ('multi','both') and it.get('mode')=='multi'))]
        if only:
            prefixes=[p for p in only.split(',') if p]
            items=[it for it in items if any(it['id'].startswith(p) or it['filename'].startswith(p) for p in prefixes)]
        return sorted(items,key=lambda it:it['filename'])

    def same_rules(self,item):
        """Recorded under the run's rules: same version label, or a later release (e.g. v1.15.1-v1.15.3, UI/AI only)
        whose private journal carries exactly the run's rule hashes. replay_frames re-checks the hashes anyway."""
        if item.get('game_version')==self.version:return True
        path=self.root/'訓練重播'/(item['id']+self.JOURNAL_SUFFIX)
        if not path.exists():return False
        try:return json.loads(gzip.decompress(path.read_bytes())).get('engine_hashes')==self.rules_identity.rule_hashes(self.rules)
        except (OSError,ValueError):return False

    def load(self,item):
        record=json.loads(gzip.decompress((self.root/item['filename']).read_bytes()))
        path=self.root/'訓練重播'/(record['id']+self.JOURNAL_SUFFIX)
        if not path.exists():raise FileNotFoundError('no private journal for '+item['filename'])
        return record,json.loads(gzip.decompress(path.read_bytes()))

    def position(self,game,memories,seat):
        return dict(actor=seat,world=self.engine_state(game),memories=[self.memory_dump(m) for m in memories])

    def walk(self,record,journal,want):
        """One verified pass over the recording. want(event, game) -> seats whose position at that frame is kept.
        Returns (events, positions): light per-frame facts and {(frame, seat): position}."""
        memories=[self.PublicMemory(),self.PublicMemory()];events=[];positions={}
        for ev in self.replay_frames(record,journal):
            with patch('engine.time.time',return_value=record['frames'][ev['index']]['at']):
                before=ev['before'];action=ev['action'];actor=ev['actor'];token=None
                if before is not None and action and actor in (0,1):
                    view=before.snapshot(actor);memories[actor].own_action(view,action)
                    try:token=self.action_token(view,action)
                    except Exception:token=None
                g=ev['game'];views=[g.snapshot(i) for i in (0,1)]
                for i in (0,1):memories[i].update(views[i])
                pending=views[0]['stack'][-1].get('label') if views[0]['stack'] else None  # the public wording of the pending action
                events.append(dict(index=ev['index'],actor=actor,action=copy.deepcopy(action),token=token,timed=ev.get('timed',False),
                                   before_stack=[f['id'] for f in before.stack] if before is not None else [],after_stack=[f['id'] for f in g.stack],
                                   turn=g.turn,round=g.round,winner=g.winner,version=g.version,operation=bool(g.operation),prompt=bool(g.prompt),
                                   hp=[p['hp'] for p in g.players],
                                   top=None if not g.stack else dict(id=g.stack[-1]['id'],kind=g.stack[-1]['kind'],actor=g.stack[-1]['actor'],label=pending,
                                                                     base=g.stack[-1].get('base'),immediate=bool(g.stack[-1].get('immediate')))))
                for seat in want(ev,g) or ():positions[(ev['index'],seat)]=self.position(g,memories,seat)
        return events,positions

    # ---- lines ------------------------------------------------------------------------------------------------------
    def environment(self,position,seat,seed=0):
        g=self.restore_state(position['world']);other=1-seat
        env=self.DuelEnv(seed,g.players[seat]['hp'],seat,max_decisions=4000,game=g,opponent_hp=g.players[other]['hp'])
        env.memories=[self.memory_load(m) for m in position['memories']];env.observe_all()
        return env

    @staticmethod
    def normalize(action,game):
        action=copy.deepcopy(action)
        if action.get('type')=='play' and action.get('card') in game.cards:
            base=game.base(action['card'])
            if base in ('H5','D5'):action.setdefault('mode','spear')
            if base in ('S3','C3'):action.setdefault('mode','fusion')
            if base=='DQ' and action.get('target') and not action.get('sacrifice'):action['sacrifice']=action.pop('target')
        return action

    def pick(self,obs,action,state):
        """Option index at this observation for the recorded action being executed, or None when it is not legal here."""
        phase=obs.context['phase'];options=obs.options
        if phase=='root':
            for n,o in enumerate(options):
                if o['type']==action['type'] and (o.get('card')==action.get('card') or action.get('type') in ('end','pass','end_operation','start_operation')):return n
            return None
        if phase=='plan':
            for n,o in enumerate(options):
                if self.matches(o,action):return n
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
                    opts=(obs.view.get('prompt') or {}).get('options') or []
                    if o['_index']<len(opts) and opts[o['_index']].get('value') in values:selected.append(o['_index']);return n
            for n,o in enumerate(options):
                if o['type']=='confirm_prompt':state['prompt_selected']=[];return n
            return None
        return None

    def argmax(self,obs,advance=False):
        with self.torch.no_grad():distribution,_=self.model.distribution(obs.state,obs.actions,advance=advance and self.memory)
        return int(distribution.logits.argmax())

    def label(self,obs,index):
        option=obs.options[index]
        try:
            plan=self.strip_meta((option.get('_plans') or [option])[0]) if obs.context['phase']=='root' else self.strip_meta(option)
            return self.token_text(self.action_token(obs.view,plan))
        except Exception:
            return str(option.get('type'))

    def compare(self,position,seat,action):
        """The model's own choice (argmax, empty memory) where the human made `action`, on the recorded position.
        Returns dict(agree, phase, model, human_legal)."""
        env=self.environment(position,seat)
        if self.memory:self.model.begin_session()
        action=self.normalize(action,env.game);state=dict(paid=[]);first=None;declines=('pass','end_operation')
        for step in range(16):
            obs=env.observation()
            if obs is None or obs.actor!=seat:break
            root=obs.context['phase']=='root'
            if first is not None and root:break  # the recorded action is complete
            model=self.argmax(obs,advance=True);kind=obs.options[model]['type']
            if root and kind=='start_operation':  # 「開始操作」 only pauses the timer: follow the model to its real answer
                self.advance(env,obs,model)
                if env.error:break
                continue
            if first is None:first='放過' if kind in declines else self.label(obs,model)
            if root and action['type']=='pass':
                return dict(agree=kind in declines,phase=None if kind in declines else 'root',model=first,human_legal=True)
            human=self.pick(obs,action,state)
            if human is None:return dict(agree=None,phase=obs.context['phase'],model=first,human_legal=False)
            if human!=model:return dict(agree=False,phase=obs.context['phase'],model=first if root else self.label(obs,model),human_legal=True)
            self.advance(env,obs,human)
            if env.error or action['type']=='end':break
        return dict(agree=None if first is None else True,phase=None,model=first,human_legal=True)

    def resolve(self,action,game,seat):
        """A hand-written action may name cards by code: base (the card played, own hand/back/front), sacrifice_base and
        materials_base (own front), target_base / new_monster_base (enemy front first), frame_base (a pending action)."""
        action=copy.deepcopy(action);own=game.players[seat];enemy=game.players[1-seat]
        def find(code,zones):
            for cards in zones:
                for u in cards:
                    if game.base(u)==code:return u
            raise SystemExit(f'no card {code} where the alternative line needs it')
        if 'base' in action:action['card']=find(action.pop('base'),(own['hand'],own['back'],own['front']))
        if 'sacrifice_base' in action:action['sacrifice']=find(action.pop('sacrifice_base'),(own['front'],))
        if 'materials_base' in action:action['materials']=[find(code,(own['front'],own['hand'],own['back'])) for code in action.pop('materials_base')]
        for key in ('target','new_monster'):
            if key+'_base' in action:action[key]=find(action.pop(key+'_base'),(enemy['front'],enemy['back'],own['front'],own['back']))
        if 'frame_base' in action:
            code=action.pop('frame_base');frame=next((f for f in reversed(game.stack) if f.get('base')==code),None)
            if frame is None:raise SystemExit(f'no pending {code} to answer')
            action['frame']=frame['id']
        return action

    def run_script(self,sampled,script,seed,seat,mode,opponent,fill=False):
        """The recorded actions of `seat` in a resampled world, then the hand-over position.
        mode 'turn': until that seat's turn ends (response windows the human let expire are declined);
        mode 'window': the answer to one response window; after a pass the window is carried until it closes, so the
        model cannot answer the same window again.  Returns (position or None, winner or None, executed)."""
        env=self.environment(sampled,seat,seed);other=1-seat;hell=None
        if opponent=='hell':
            cls=self.load_policy(PROTO/'baselines/hell_v1_9_1');hell=cls('hell',self.LabStore(self.knowledge),f'position-eval-{seed}',player=other,seed=seed*2+1)
            hell.profile=dict(hell.profile,search_seconds=self.budget,reaction_seconds=self.budget*.4,delay=0)
        elif self.memory:self.model.begin_session()
        queue=[self.normalize(a,env.game) for a in script];executed=0;state=dict(paid=[]);current=None;steps=0;round0=env.game.round;passed=False
        while True:
            obs=env.observation()
            if obs is None or env.game.winner is not None:return None,env.game.winner,executed
            if mode=='turn' and (env.game.turn!=seat or env.game.round!=round0):break
            if obs.actor==other:
                if hell is None:
                    self.advance(env,obs,self.argmax(obs,advance=True));steps+=1
                    if env.error:return None,None,executed
                    continue
                action=self.legacy_action(env,hell,obs);view=obs.view;env.external_step(other,action)
                if env.error:env.trace.append(dict(actor=other,type='rejected',action=action,reason=env.error));env.error=None
                else:
                    hell.memory['decisions']+=1;hell.last_action=copy.deepcopy(action);hell.record_combination(view,action)
                    if action['type'] not in ('choose','pass'):hell.turn_actions+=1
                continue
            if current is None:
                if not queue:break  # the line is over: the model takes over at this decision
                current=queue.pop(0);state=dict(paid=[])
            index=self.pick(obs,current,state)
            if fill and obs.context['phase']=='plan':
                # A supplied line fixes only the parts it names: take the first plan that agrees with all of them.
                named={k:v for k,v in current.items() if k not in ('type','card','cost')}
                agreeing=[n for n,o in enumerate(obs.options) if all(o.get(k)==v for k,v in named.items())]
                index=agreeing[0] if agreeing else None
                if index is None:break
            elif fill and index is None and obs.context['phase'] in ('cost','prompt'):index=self.argmax(obs)  # left open: the model fills it in
            if index is None and mode=='turn' and obs.context['phase']=='root' and current['type'] not in ('pass','start_operation'):
                passing=next((n for n,o in enumerate(obs.options) if o['type']=='pass'),None)
                if passing is not None and state.setdefault('passes',0)<40:
                    state['passes']+=1;self.advance(env,obs,passing);steps+=1
                    if env.error:return None,None,executed
                    continue
            if index is None:break  # not legal in this world: hand over here
            self.advance(env,obs,index)
            if env.error:return None,None,executed
            steps+=1
            if obs.context['phase']=='root' and current['type'] in ('end','pass')+OPERATION:
                passed=current['type']=='pass';current=None;executed+=1
            else:
                nxt=env.observation()
                if nxt is None or nxt.context['phase']=='root' or nxt.actor!=seat or (mode=='turn' and env.game.turn!=seat):current=None;executed+=1;passed=False
            if steps>400:break
            if mode=='window' and current is None and not queue and not passed:break  # answered: hand over at once
        if env.game.winner is not None:return None,env.game.winner,executed
        return dict(actor=seat,world=self.engine_state(env.game),memories=[self.memory_dump(m) for m in env.memories]),None,executed

    def play_out(self,jobs,seat,opponent):
        """Finish the games: the model (argmax) in `seat`; the C++ old Hell or the model itself in the other seat."""
        if not jobs:return {}
        np=self.np;yt=self.yt;model=self.model
        runner=self.xz_engine.Runner(self.threads);runner.set_hell(self.knowledge,.5,.00089)
        seeds=list(jobs);positions=[jobs[s] for s in seeds]
        runner.start_positions(positions,seeds,[seat]*len(seeds),hell=opponent=='hell',versus=True,shaping=0.,max_decisions=4000)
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
                    memory=bank.fetch(network,batch['seeds'][idx],batch['actors'][idx],self.device)
                    c,l,v,new=yt.infer(model,batch['states'][idx],acts,counts[idx],deterministic=True,memory=memory)
                    for k,(seed,actor) in enumerate(zip(batch['seeds'][idx],batch['actors'][idx])):bank.state[(network,int(seed),int(actor))]=(new[0][k],new[1][k])
                else:c,l,v=yt.infer(model,batch['states'][idx],acts,counts[idx],deterministic=True)
                choices[idx]=c;logps[idx]=l;values[idx]=v
            runner.act(choices.tolist(),logps.tolist(),values.tolist())
        return wins

    def evaluate(self,position,seat,arms,worlds,seed0,opponent):
        """arms: [(name, script, mode)]; an empty script is the model playing from the position itself.
        Returns {name: dict(games, wins, rate, interval, executed, results{seed: bool})} plus 'sampled' and 'errors'."""
        samples={};errors=0
        for k in range(worlds):
            seed=seed0+k
            try:samples[seed]=self.sample_position(position,seed)
            except Exception:errors+=1
        out=dict(sampled=len(samples),errors=errors,arms={})
        for name,script,mode,*rest in arms:
            jobs={};done={};executed=[];failed=0;fill=bool(rest and rest[0])
            for seed,sampled in samples.items():
                if not script:jobs[seed]=sampled;continue
                try:
                    handover,winner,count=self.run_script(sampled,script,seed,seat,mode,opponent,fill)
                    executed.append(count)
                    if winner is not None:done[seed]=winner==seat
                    elif handover is not None:jobs[seed]=handover
                    else:failed+=1
                except Exception:failed+=1
            wins=self.play_out(jobs,seat,opponent);wins.update(done)
            results={s:w for s,w in wins.items() if w is not None};games=len(results);won=sum(results.values())
            out['arms'][name]=dict(games=games,wins=won,rate=round(won/games,3) if games else None,interval=wilson(won,games),failed=failed,
                                   executed=round(sum(executed)/len(executed),2) if executed else None,actions=len(script),results=results)
        return out


KINDS=dict(attack='攻擊',summon='召喚',entered='新登場',play='發動',end='結束回合',draw='抽牌',added='加入手牌',fusion='合體',discard_after_draw='抽牌後棄牌',
           release_domain='域離場',domain_entry='域出場',domain_blast='域炸牌')


def pending_text(pending):
    """The pending action a window answers, in the game's own words (older result rows carry only the kind)."""
    if not pending:return ''
    return pending.get('label') or (KINDS.get(pending.get('kind'),str(pending.get('kind')))+(' '+pending['base'] if pending.get('base') else ''))


def paired(first,second):
    """first minus second over the worlds both arms finished."""
    seeds=[s for s in first['results'] if s in second['results']]
    plus=sum(1 for s in seeds if first['results'][s] and not second['results'][s]);minus=sum(1 for s in seeds if second['results'][s] and not first['results'][s])
    return dict(worlds=len(seeds),first_only=plus,second_only=minus,difference=round((plus-minus)/len(seeds),3) if seeds else None,p=sign_test(plus,minus))


def public(result):
    """Drop the per-world detail before writing."""
    return dict(result,arms={k:{a:b for a,b in v.items() if a!='results'} for k,v in result['arms'].items()})


# ---- response windows -------------------------------------------------------------------------------------------------
def find_windows(K,record,journal,seats):
    """Response windows of the human seats: [(window dict, position)], each window once."""
    seen=set();found=[]
    def want(ev,g):
        if g.winner is not None or g.prompt or g.operation or not g.stack or g.stack[-1].get('immediate'):return ()
        top=g.stack[-1]
        position=K.position(g,[K.PublicMemory(),K.PublicMemory()],0)  # memories are irrelevant for whose decision it is
        env=K.environment(position,0)
        try:obs=env.observation()
        except Exception:return ()
        if obs is None or obs.actor not in seats or obs.context['phase']!='root' or any(t.get('type')=='timer' for t in env.trace):return ()
        if not env.game.stack or env.game.stack[-1]['id']!=top['id']:return ()
        key=(g.version,top['id'],obs.actor)
        if key in seen:return ()
        seen.add(key);found.append(dict(frame=ev['index'],seat=obs.actor,top=top['id'],options=len(obs.options)))
        return (obs.actor,)
    events,positions=K.walk(record,journal,want)
    by_index={e['index']:n for n,e in enumerate(events)};windows=[]
    for w in found:
        e=events[by_index[w['frame']]];seat=w['seat'];script=[];tokens=[]
        for later in events[by_index[w['frame']]+1:]:
            if later['actor']==seat and later['action'] and later['action'].get('type') not in OPERATION:
                if w['top'] not in later['before_stack']:break
                script.append(later['action']);tokens.append(later['token'])
            elif w['top'] not in later['after_stack']:break
        declined=not script or script[0].get('type')=='pass'
        if not script:script=[dict(type='pass')];tokens=[None]
        windows.append((dict(frame=w['frame'],seat=seat,round=e['round'],hp=e['hp'],enemy_turn=e['turn']!=seat,own_frame=e['top']['actor']==seat,
                             pending=dict(kind=e['top']['kind'],base=e['top']['base'],actor=e['top']['actor'],label=e['top'].get('label')),options=w['options'],declined=declined,
                             script=script,tokens=tokens),positions[(w['frame'],seat)]))
    return windows


def reactions(K,a):
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    games=K.games(a.mode,a.only)
    if a.games:games=games[:a.games]
    meta=K.meta(protocol='reaction-eval-v1',mode=a.mode,worlds=a.worlds,seed_start=a.seed_start,scope=a.scope,opponent=a.opponent,
                started=time.strftime('%Y-%m-%d %H:%M:%S'))
    (out/'meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(phase='games',count=len(games)),ensure_ascii=False),flush=True)
    rows=[];started=time.time();done=set();repeats={}
    rows_path=out/'windows.jsonl'
    if rows_path.exists():  # resume
        for line in rows_path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                r=json.loads(line);rows.append(r);done.add((r['game'],r['seat'],r['frame']))
                if r['agree'] is False and r['declined'] and 'repeat_of' not in r:repeats[(r['game'],r['seat'],r['round'],r['model'])]=r['frame']
    for n,it in enumerate(games):
        multi=it.get('mode')=='multi';seats=(0,1) if multi else (0,)
        opponent=a.opponent if a.opponent!='auto' else ('model' if multi else 'hell')
        try:record,journal=K.load(it);windows=find_windows(K,record,journal,seats)
        except Exception as exc:
            print(json.dumps(dict(phase='skip',game=it['id'][:12],file=it['filename'],reason=repr(exc)[:200]),ensure_ascii=False),flush=True);continue
        for w,position in windows:
            key=(it['id'][:12],w['seat'],w['frame'])
            if key in done:continue
            if a.scope=='enemy' and (not w['enemy_turn'] or w['own_frame']):continue
            verdict=K.compare(position,w['seat'],w['script'][0])
            human='放過' if w['declined'] else ' → '.join(K.token_text(t) if t else '?' for t in w['tokens'])
            row=dict(game=it['id'][:12],file=it['filename'],mode=it.get('mode'),seat=w['seat'],frame=w['frame'],step=w['frame']+1,round=w['round'],hp=w['hp'],
                     enemy_turn=w['enemy_turn'],own_frame=w['own_frame'],pending=w['pending'],options=w['options'],declined=w['declined'],
                     human=human,model=verdict['model'],agree=verdict['agree'],phase=verdict['phase'],opponent=opponent)
            # A card the model wants to use while the human keeps passing shows up at every window of that round:
            # play out the first such window only (the later ones are the same disagreement).
            repeat=(row['game'],row['seat'],row['round'],row['model'])
            if verdict['agree'] is False and w['declined'] and not a.every:
                if repeat in repeats:row['repeat_of']=repeats[repeat]
                else:repeats[repeat]=row['frame']
            if verdict['agree'] is False and not a.list and 'repeat_of' not in row:
                seed0=a.seed_start+n*1_000_000+w['seat']*500_000+w['frame']*1000
                result=K.evaluate(position,w['seat'],[('human',w['script'],'window'),('model',[],'window')],a.worlds,seed0,opponent)
                row.update(human_result={k:v for k,v in result['arms']['human'].items() if k!='results'},
                           model_result={k:v for k,v in result['arms']['model'].items() if k!='results'},
                           paired=paired(result['arms']['human'],result['arms']['model']),errors=result['errors'])
            rows.append(row)
            with rows_path.open('a',encoding='utf-8') as stream:stream.write(json.dumps(row,ensure_ascii=False)+'\n')
            print(json.dumps(dict(phase='window',game=row['game'],seat=row['seat'],step=row['step'],human=row['human'][:40],model=(row['model'] or '')[:40],agree=row['agree'],
                                  human_rate=(row.get('human_result') or {}).get('rate'),model_rate=(row.get('model_result') or {}).get('rate'),
                                  minutes=round((time.time()-started)/60,1)),ensure_ascii=False),flush=True)
        reaction_summary(out,meta,rows)
    reaction_summary(out,meta,rows)
    print(json.dumps(dict(phase='done',windows=len(rows),minutes=round((time.time()-started)/60,1),out=str(out)),ensure_ascii=False),flush=True)


def reaction_summary(out,meta,rows):
    judged=[r for r in rows if r['agree'] is not None];differ=[r for r in judged if r['agree'] is False];scored=[r for r in differ if r.get('paired') and r['paired']['worlds']]
    repeated=sum(1 for r in differ if 'repeat_of' in r)
    def block(rs):
        if not rs:return None
        hw=sum(r['human_result']['wins'] for r in rs);hg=sum(r['human_result']['games'] for r in rs);mw=sum(r['model_result']['wins'] for r in rs);mg=sum(r['model_result']['games'] for r in rs)
        plus=sum(r['paired']['first_only'] for r in rs);minus=sum(r['paired']['second_only'] for r in rs)
        return dict(windows=len(rs),human_rate=round(hw/hg,3) if hg else None,model_rate=round(mw/mg,3) if mg else None,
                    human_only_wins=plus,model_only_wins=minus,p=sign_test(plus,minus))
    groups={'全部':scored,'敵方回合的反應':[r for r in scored if r['enemy_turn'] and not r['own_frame']],'人類放過、模型會出':[r for r in scored if r['declined']],
            '人類出牌、模型放過或出別張':[r for r in scored if not r['declined']],'人對地獄':[r for r in scored if r['mode']=='solo'],'人對人':[r for r in scored if r['mode']=='multi']}
    summary=dict(meta=meta,windows=len(rows),judged=len(judged),agree=len(judged)-len(differ),differ=len(differ),scored=len(scored),
                 groups={k:block(v) for k,v in groups.items()},finished=time.strftime('%Y-%m-%d %H:%M:%S'),
                 rows=sorted(scored,key=lambda r:-(r['paired']['difference'] or 0)))
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
    lines=[f'# 反應窗口：人類的應對 vs 模型（第 {meta["update"]} 次更新）','',
           f'{len(rows)} 個人類可以反制的窗口，其中 {len(judged)} 個可比較；模型的選擇與人類相同 {len(judged)-len(differ)} 個，不同 {len(differ)} 個。'
           f'其中 {repeated} 個是同一回合裡同一個分歧的重複（模型想出同一張牌、人類持續放過），只打第一個；其餘 {len(scored)} 個各用 {meta["worlds"]} 個重抽暗牌的世界把兩條線打完（兩條線用同一批世界）。','',
           '| 範圍 | 窗口數 | 人類應對勝率 | 模型應對勝率 | 只有人類贏的世界 | 只有模型贏的世界 | p |','|---|---|---|---|---|---|---|']
    for name,b in summary['groups'].items():
        if b:lines.append(f'| {name} | {b["windows"]} | {b["human_rate"]} | {b["model_rate"]} | {b["human_only_wins"]} | {b["model_only_wins"]} | {b["p"]} |')
    lines+=['','| 局 | 座位 | 步 | 血量 | 待結算 | 人類 | 模型 | 人類勝率 | 模型勝率 | 差距 |','|---|---|---|---|---|---|---|---|---|---|']
    for r in summary['rows']:
        lines.append(f'| {r["game"]} | {r["seat"]} | {r["step"]} | {r["hp"][0]}/{r["hp"][1]} | {pending_text(r["pending"])[:40]} | {r["human"][:60]} | {(r["model"] or "")[:60]} | '
                     f'{r["human_result"]["wins"]}/{r["human_result"]["games"]} | {r["model_result"]["wins"]}/{r["model_result"]["games"]} | {r["paired"]["difference"]:+.2f} |')
    (out/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


# ---- one position -----------------------------------------------------------------------------------------------------
def actual_script(events,frame,seat,kind):
    """The seat's recorded continuation after `frame`: the rest of its turn, its answer to the pending window, or
    only its next action."""
    start=next(n for n,e in enumerate(events) if e['index']==frame);here=events[start];script=[];tokens=[]
    for later in events[start+1:]:
        mine=later['actor']==seat and later['action']
        if kind=='turn':
            if mine:script.append(later['action']);tokens.append(later['token'])
            if later['winner'] is not None or later['turn']!=seat or later['round']!=here['round']:break
        elif kind=='window':
            top=here['top']['id'] if here['top'] else None
            if mine and later['action'].get('type') not in OPERATION:
                if top not in later['before_stack']:break
                script.append(later['action']);tokens.append(later['token'])
            elif top not in later['after_stack']:break
        elif mine and later['action'].get('type') not in OPERATION:
            script.append(later['action']);tokens.append(later['token']);break
    if kind=='window' and not script:script=[dict(type='pass')];tokens=[None]
    return script,tokens


def measure(K,a):
    it=one_game(K,a.game);record,journal=K.load(it);multi=it.get('mode')=='multi'
    opponent=a.opponent if a.opponent!='auto' else ('model' if multi else 'hell')
    events,positions=K.walk(record,journal,lambda ev,g:(a.seat,) if ev['index']==a.frame else ())
    if (a.frame,a.seat) not in positions:raise SystemExit('frame outside the recording')
    here=next(e for e in events if e['index']==a.frame)
    if here['winner'] is not None:raise SystemExit('the game is already over at that frame')
    position=positions[(a.frame,a.seat)];arms=[('model',[],'window')];lines={}
    if a.actual=='auto':
        # What the recording continues with depends on whose decision this frame is.
        env=K.environment(position,a.seat);obs=env.observation();mine=obs is not None and obs.actor==a.seat and not any(t.get('type')=='timer' for t in env.trace)
        a.actual='window' if mine and env.game.stack else 'turn' if mine and env.game.turn==a.seat else None
    if a.actual:
        script,tokens=actual_script(events,a.frame,a.seat,a.actual)
        if script:
            arms.append(('actual',script,'turn' if a.actual=='turn' else 'window'))
            lines['actual']=['放過' if s.get('type')=='pass' else (K.token_text(t) if t else s.get('type')) for s,t in zip(script,tokens)]
    if a.alt_file:
        alt=json.loads(Path(a.alt_file).read_text(encoding='utf-8-sig'));alt=alt if isinstance(alt,list) else [alt]
        game=K.restore_state(position['world']);view=game.snapshot(a.seat);script=[];lines['alternative']=[]
        for item in alt:
            label=item.pop('label',None) if isinstance(item,dict) else None;action=K.resolve(item,game,a.seat);script.append(action)
            if not label:
                try:label=K.token_text(K.action_token(view,action))
                except Exception:label=str(action.get('type'))
            lines['alternative'].append('放過' if action.get('type')=='pass' else label)
        arms.append(('alternative',script,a.alt_mode,True))
    started=time.time();result=K.evaluate(position,a.seat,arms,a.worlds,a.seed_start+a.frame*1000+a.seat*500_000,opponent)
    report=dict(protocol='position-measure-v1',meta=K.meta(worlds=a.worlds,opponent=opponent),game=it['id'][:12],file=it['filename'],players=record.get('players'),
                frame=a.frame,step=a.frame+1,seat=a.seat,round=here['round'],hp=here['hp'],to_move=here['turn'],pending=here['top'],lines=lines,
                result=public(result),seconds=round(time.time()-started,1),finished=time.strftime('%Y-%m-%d %H:%M:%S'),
                note='重抽該玩家看不到的牌後由模型續打；不是正式勝率，也不是原局雙方真人續打的結果。')
    if 'actual' in result['arms']:report['actual_minus_model']=paired(result['arms']['actual'],result['arms']['model'])
    if 'alternative' in result['arms']:
        report['alternative_minus_model']=paired(result['arms']['alternative'],result['arms']['model'])
        if 'actual' in result['arms']:report['alternative_minus_actual']=paired(result['arms']['alternative'],result['arms']['actual'])
    text=json.dumps(report,ensure_ascii=False,indent=1)
    if a.out:a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(text,encoding='utf-8')
    print(text,flush=True)


def one_game(K,name):
    items=K.games('both',name)
    if len(items)!=1:raise SystemExit(f'這份牌譜不是 {K.version} 規則的已完成對局，或名稱不唯一（找到 {len(items)} 局）；實測只支援訓練引擎的規則版本')
    return items[0]


def options(K,a):
    """Legal answers of `seat` at one frame: what an alternative line may start with."""
    it=one_game(K,a.game);record,journal=K.load(it)
    events,positions=K.walk(record,journal,lambda ev,g:(a.seat,) if ev['index']==a.frame else ())
    if (a.frame,a.seat) not in positions:raise SystemExit('frame outside the recording')
    env=K.environment(positions[(a.frame,a.seat)],a.seat);obs=env.observation();found=[];reason=None
    if obs is None:reason='對局已結束'
    elif obs.actor!=a.seat:reason='這一步輪到另一位玩家決定'
    else:
        for option in obs.options:
            if option['type'] in OPERATION:continue
            for plan in (option.get('_plans') or [option])[:a.limit]:
                action=K.strip_meta(plan)
                try:label='放過' if action.get('type')=='pass' else K.token_text(K.action_token(obs.view,action))
                except Exception:label=str(action.get('type'))
                found.append(dict(label=label,action=action))
    report=dict(protocol='position-options-v1',game=it['id'][:12],frame=a.frame,step=a.frame+1,seat=a.seat,options=found,reason=reason)
    text=json.dumps(report,ensure_ascii=False,indent=1)
    if a.out:a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(text,encoding='utf-8')
    print(text,flush=True)


def show(K,a):
    it=one_game(K,a.game);record,journal=K.load(it);events,_=K.walk(record,journal,lambda ev,g:())
    for e in events:
        if not a.first<=e['index']<=a.last:continue
        text='（計時結算）' if e['timed'] else '' if not e['action'] else (K.token_text(e['token']) if e['token'] else str(e['action'].get('type')))
        top='' if not e['top'] else f" 待結算 {e['top']['kind']} {e['top']['base'] or ''}（座位 {e['top']['actor']}）"
        print(f"frame {e['index']} step {e['index']+1} round {e['round']} turn {e['turn']} hp {e['hp']} actor {e['actor']} {text}{top}",flush=True)


def parse():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--checkpoint',type=Path)
    p.add_argument('--directory',type=Path,default=PROTO.parent/'牌譜');p.add_argument('--threads',type=int,default=3)
    p.add_argument('--budget',type=float,default=.3,help='Python Hell seconds per response inside a scripted line')
    sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('reactions');r.add_argument('--out',type=Path,required=True);r.add_argument('--mode',choices=('solo','multi','both'),default='both')
    r.add_argument('--only');r.add_argument('--games',type=int,default=0);r.add_argument('--worlds',type=int,default=12);r.add_argument('--seed-start',type=int,default=7_900_000_001)
    r.add_argument('--scope',choices=('enemy','all'),default='all',help="'enemy': only answers to the other player's action during the other player's turn")
    r.add_argument('--opponent',choices=('auto','hell','model'),default='auto');r.add_argument('--list',action='store_true',help='Compare choices only, no play-outs')
    r.add_argument('--every',action='store_true',help='Play out every differing window, including repeats of the same disagreement within a round')
    m=sub.add_parser('measure');m.add_argument('--game',required=True,help='Replay id or file-name prefix');m.add_argument('--frame',type=int,required=True,help='0-based frame (step - 1)')
    m.add_argument('--seat',type=int,choices=(0,1),required=True);m.add_argument('--worlds',type=int,default=24);m.add_argument('--seed-start',type=int,default=7_950_000_001)
    m.add_argument('--opponent',choices=('auto','hell','model'),default='auto');m.add_argument('--actual',choices=('turn','window','next','auto'))
    m.add_argument('--alt-file',type=Path,help='JSON action or list of actions for an alternative line');m.add_argument('--alt-mode',choices=('turn','window'),default='window')
    m.add_argument('--out',type=Path)
    o=sub.add_parser('options');o.add_argument('--game',required=True);o.add_argument('--frame',type=int,required=True);o.add_argument('--seat',type=int,choices=(0,1),required=True)
    o.add_argument('--limit',type=int,default=8,help='At most this many variants (targets, modes) per card');o.add_argument('--out',type=Path)
    s=sub.add_parser('show');s.add_argument('--game',required=True);s.add_argument('--first',type=int,default=0);s.add_argument('--last',type=int,default=10**9)
    return p.parse_args()


def main():
    a=parse();K=Evaluator(a.run,a.checkpoint,a.threads,a.budget,a.directory)
    dict(reactions=reactions,measure=measure,options=options,show=show)[a.command](K,a)


if __name__=='__main__':main()
