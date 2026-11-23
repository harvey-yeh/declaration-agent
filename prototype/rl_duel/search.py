"""Decision-time lookahead for the policy network ("think a few moves ahead").

Hidden information is never read: each simulated world redraws every card the
actor cannot see from the pool of cards it has not seen (same owner, a face-down
back slot only receives a card that can be set there), reshuffles both decks and
the engine's random generator. Pinned are the actor's own hand/field/grave, every
face-up card, and cards its public memory has seen. In each world the candidate is
played and both sides then follow the network greedily until the actor's next
own turn; the network's value of that position (or the result) scores it.
Only the actor's own-turn root decisions with a real choice are searched."""
import copy
import math
import pickle
import random
import time
import numpy as np
import torch
from cards import natural
from .features import encode_state
from .actions import strip_meta

HIDDEN_ZONES=('hand','grave','back','deck')


def visible_ids(view):
    return {c['id'] for person in view['players'] for zone in ('hand','front','back','grave') for c in person.get(zone) or []
            if c.get('id') and not c.get('hidden') and c.get('base')}


def determinize(game,actor,memory,rng):
    """A world consistent with what the actor knows; identities move only between hidden cards of one owner."""
    view=game.snapshot(actor);known=visible_ids(view)|set(memory.seen)
    for owner,player in enumerate(game.players):
        hidden=[(zone,u) for zone in HIDDEN_ZONES for u in player[zone] if u not in known]
        bases=[game.cards[u]['base'] for _,u in hidden];rng.shuffle(bases)
        backs=[u for zone,u in hidden if zone=='back'];others=[u for zone,u in hidden if zone!='back']
        settable=[b for b in bases if natural(b)!='monster'];rest=list(bases)
        assigned={}
        if len(settable)>=len(backs):
            for u in backs:base=settable.pop();rest.remove(base);assigned[u]=base
        else:  # cannot be resampled consistently: keep these face-down cards as they are
            for u in backs:rest.remove(game.cards[u]['base']);assigned[u]=game.cards[u]['base']
        for u,base in zip(others,rest):assigned[u]=base
        for u,base in assigned.items():game.cards[u]['base']=base
        rng.shuffle(player['deck'])
    game.rng=random.Random(rng.random())
    return game


class Searcher:
    def __init__(self,model,seconds=3.,top_k=4,confident=.9,max_decisions=80,prior=.05,seed=0,act=None):
        # act: the plain network move used inside simulations (the model's own act may be wrapped by this searcher)
        self.model=model;self.act=act or model.act;self.seconds=seconds;self.top_k=top_k;self.confident=confident
        self.max_decisions=max_decisions;self.prior=prior;self.rng=random.Random(seed);self.stats=dict(searched=0,changed=0,worlds=0)

    def choose(self,env,obs):
        """Index to play: the network's choice, or the best candidate after lookahead."""
        distribution,_=self.model.distribution(obs.state,obs.actions);probs=distribution.probs.detach().cpu().numpy()
        best=int(probs.argmax())
        if obs.context['phase']!='root' or env.game.turn!=obs.actor or env.game.stack or probs[best]>=self.confident or len(probs)<2:return best
        candidates=[int(i) for i in np.argsort(-probs)[:self.top_k]];scores={i:[] for i in candidates}
        deadline=time.perf_counter()+self.seconds
        while time.perf_counter()<deadline:
            for index in candidates:
                value=self.simulate(env,obs,index)
                if value is not None:scores[index].append(value)
            self.stats['worlds']+=1
        means={i:np.mean(v)+self.prior*math.log(max(probs[i],1e-6)) for i,v in scores.items() if v}
        choice=max(means,key=means.get) if means else best
        self.stats['searched']+=1;self.stats['changed']+=choice!=best
        return choice

    def simulate(self,env,obs,index):
        actor=obs.actor;world=clone(env)
        determinize(world.game,actor,world.memories[actor],self.rng)
        options=world.observation()
        if options is None or options.actor!=actor:return None
        target=strip_meta(obs.options[index])
        match=next((n for n,o in enumerate(options.options) if strip_meta(o)==target),None)
        if match is None:return None
        start=(world.game.round,world.game.turn);current=world.step(match,options);steps=0
        while current is not None and steps<self.max_decisions:
            if world.game.turn==actor and (world.game.round,world.game.turn)!=start and not world.game.stack:break  # back to our next turn
            with torch.no_grad():choice=self.act(current,deterministic=True)[0]
            current=world.step(choice,current);steps+=1
        game=world.game
        if game.winner is not None:return 1. if game.winner==actor else -1. if game.winner in (0,1) else 0.
        view=game.snapshot(actor);view['known_materials']=copy.deepcopy(world.memories[actor].fusion_materials)
        return float(self.model.value(encode_state(view,world.memories[actor])))


def clone(env):
    """Fast deep copy of an environment without its (long) trace."""
    trace=env.trace;env.trace=[]
    try:return pickle.loads(pickle.dumps(env,pickle.HIGHEST_PROTOCOL))
    finally:env.trace=trace
