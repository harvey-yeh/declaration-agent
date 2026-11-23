"""Decision-point adapter over the unchanged authoritative game engine."""
import copy
from dataclasses import dataclass
import numpy as np
from engine import Game,RuleError
from .actions import groups,prompt_options,cost_options,strip_meta
from .features import PublicMemory,encode_state,action_vector,cards_in,label_card


@dataclass
class Observation:
    actor:int
    state:np.ndarray
    actions:np.ndarray
    options:list
    view:dict
    context:dict


class DuelEnv:
    def __init__(self,seed=0,hp=10,seat=0,max_decisions=4000,max_engine_actions=2000,game=None,opponent_hp=10):
        # opponent_hp: the other seat's starting HP (10 everywhere except training games that give the enemy extra HP, 2026-11-07).
        self.game=game or Game(seed)
        if game is None:
            self.game.add_player('A','rl-simulation-a');self.game.add_player('B','rl-simulation-b')
            self.game.players[seat]['hp']=hp;self.game.players[1-seat]['hp']=opponent_hp
        self.seed=seed;self.seat=seat;self.start_hp=hp;self.opponent_start_hp=opponent_hp;self.memories=[PublicMemory(),PublicMemory()]
        self.pending=None;self.declined=set();self.cache={};self.decisions=0;self.engine_actions=0
        self.max_decisions=max_decisions;self.max_engine_actions=max_engine_actions
        self.truncated=False;self.error=None;self.trace=[];self.observe_all()

    def observe_all(self):
        for actor in (0,1):self.memories[actor].update(self.game.snapshot(actor))
        self.cache.clear()

    @property
    def done(self):return self.game.winner is not None or self.truncated

    def catalogue(self,actor):
        key=(self.game.version,actor)
        if key not in self.cache:self.cache[key]=groups(self.game,actor)
        return self.cache[key]

    def next_actor(self):
        g=self.game
        for _ in range(200):
            if self.done:return None
            if self.pending:return self.pending['actor']
            if g.prompt:
                self.pending=dict(actor=g.prompt['actor'],phase='prompt',selected=[]);return g.prompt['actor']
            if g.operation:return g.operation['actor']
            if not g.stack:return g.turn
            top=g.stack[-1]
            if not top.get('immediate'):
                actors=[top['response_actor']] if 'response_actor' in top else [1-top['actor'],top['actor']]
                for actor in actors:
                    if (g.version,top['id'],actor) in self.declined:continue
                    choices=self.catalogue(actor)
                    if any(option['type']!='pass' for option in choices):return actor
                    self.declined.add((g.version,top['id'],actor))
            frame=top['id'];g.timer(top['deadline']+.001);self.trace.append(dict(type='timer',frame=frame));self.observe_all()
        self.truncated=True;self.error='engine_resolution_limit';return None

    def observation(self):
        actor=self.next_actor()
        if actor is None:return None
        view=self.game.snapshot(actor);view['known_materials']=copy.deepcopy(self.memories[actor].fusion_materials)
        context=dict(phase='root');pending=self.pending
        if pending:
            phase=pending['phase'];context['phase']=phase
            if phase=='plan':context['action']=pending['group'];options=pending['plans']
            elif phase=='cost':
                action=pending['action'];context['action']=action
                known=cards_in(view);context['selected_codes']=[known[u].get('base') for u in pending['selected']]
                options=cost_options(self.game,actor,action,pending['selected'])
            else:
                prompt=view['prompt'];options=prompt_options(prompt,pending['selected'])
                known=cards_in(view);context['selected_codes']=[(known.get(prompt['options'][n]['value']) or label_card(prompt['options'][n]['label'])).get('base') for n in pending['selected']]
        else:options=self.catalogue(actor)
        if not options:raise RuntimeError('No legal decision options')
        state=encode_state(view,self.memories[actor],context)
        features=np.stack([action_vector(view,option) for option in options])
        return Observation(actor,state,features,options,view,context)

    def execute(self,actor,action):
        self.pending=None
        if action['type']=='pass':
            if not self.game.stack:raise RuleError('Cannot pass outside a response window')
            self.declined.add((self.game.version,self.game.stack[-1]['id'],actor))
            self.trace.append(dict(actor=actor,type='pass',frame=self.game.stack[-1]['id']));return
        before=self.game.snapshot(actor)
        self.game.transact(actor,strip_meta(action));self.memories[actor].own_action(before,action);self.engine_actions+=1
        self.trace.append(dict(actor=actor,type='action',action=strip_meta(action)));self.observe_all()

    def _plan(self,actor,action):
        if action.get('_guess_codes'):
            base={k:copy.deepcopy(v) for k,v in action.items() if k not in ('_guess_codes','_guess_random')}
            options=[dict(base,name=code) for code in action['_guess_codes']]
            if action.get('_guess_random'):options.append(dict(base,blind=True))
            self.pending=dict(actor=actor,phase='plan',group=copy.deepcopy(action),plans=options)
        elif action.get('_cost_count'):
            self.pending=dict(actor=actor,phase='cost',action=copy.deepcopy(action),selected=[])
        else:self.execute(actor,action)

    def step(self,index,observation=None):
        obs=observation or self.observation()
        if obs is None:raise RuntimeError('Episode is finished')
        if not 0<=index<len(obs.options):raise ValueError('Action index is outside legal candidates')
        actor=obs.actor;choice=obs.options[index];self.decisions+=1
        try:
            if obs.context['phase']=='root':
                plans=choice['_plans']
                if len(plans)==1:self._plan(actor,plans[0])
                else:self.pending=dict(actor=actor,phase='plan',group=strip_meta(choice),plans=plans)
            elif obs.context['phase']=='plan':self._plan(actor,choice)
            elif obs.context['phase']=='cost':
                self.pending['selected'].append(choice['value'])
                if len(self.pending['selected'])==self.pending['action']['_cost_count']:
                    action=dict(self.pending['action'],cost=list(self.pending['selected']));self.execute(actor,action)
            elif choice['type']=='pick_prompt':self.pending['selected'].append(choice['_index'])
            else:
                prompt=self.game.prompt;values=[prompt['options'][n]['value'] for n in self.pending['selected']]
                self.execute(actor,dict(type='choose',prompt=prompt['id'],values=values))
        except RuleError as exc:
            self.truncated=True;self.error='rejected_action: '+str(exc)
            self.trace.append(dict(actor=actor,type='rejected',action=strip_meta(choice),reason=str(exc)))
        if not self.done and (self.decisions>=self.max_decisions or self.engine_actions>=self.max_engine_actions):
            self.truncated=True;self.error='episode_limit'
        return self.observation()

    def external_step(self,actor,action):
        """Frozen baseline uses its original policy; no substitute or weakened opponent."""
        self.pending=None;self.decisions+=1
        try:self.execute(actor,action)
        except RuleError as exc:self.truncated=True;self.error='baseline_rejected_action: '+str(exc)
        if not self.done and (self.decisions>=self.max_decisions or self.engine_actions>=self.max_engine_actions):
            self.truncated=True;self.error='episode_limit'
        return self.observation()

    def potential(self,actor,weight=.05):
        view=self.game.snapshot(actor);own,enemy=view['players'][actor],view['players'][1-actor]
        power=lambda p:sum(c['attack']*.25+2 for c in p['front'] if not c.get('passive'))
        return float(weight*np.tanh((own['hp']-enemy['hp'])/20+(own['hand_count']-enemy['hand_count'])/20+(power(own)-power(enemy))/50))

    def result(self):
        winner=self.game.winner
        return dict(seed=self.seed,learner_seat=self.seat,start_hp=self.start_hp,opponent_start_hp=self.opponent_start_hp,
                    winner=winner,learner_win=winner==self.seat,unfinished=winner is None,
                    truncated=self.truncated,error=self.error,turns=self.game.round+1,
                    decisions=self.decisions,engine_actions=self.engine_actions,hp=[p['hp'] for p in self.game.players])
