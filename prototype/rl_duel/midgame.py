"""Information-safe midgame sampling, independent of the training loop.

Only the learner's own view and public memory constrain the sampled opponent.
The original opponent hand, unknown grave identities and future draws are not reused.
"""
import copy
from collections import Counter
import random
import numpy as np
from .concepts import memory_load,memory_dump
from .features import encode_state
from replay_journal import restore_state,engine_state,visible_signature
from cards import describe,natural,RESERVE

PROTOCOL='midgame-belief-v2'


def sample_position(position,seed):
    actor=position['actor'];other=1-actor;g=restore_state(position['world'])
    memories=[memory_load(m) for m in position['memories']];view=g.snapshot(actor)
    feature_before=copy.deepcopy(view);feature_before['known_materials']=memories[actor].fusion_materials
    actor_features=encode_state(feature_before,memories[actor])
    known={u:c['base'] for u,c in memories[actor].seen.items() if c.get('base') and u in g.cards}
    stable=set();covered={}
    for owner,p in enumerate(view['players']):
        for zone in ('hand','front','back','grave'):
            for c in p.get(zone) or []:
                stable.add(c['id'])
                if c.get('base'):known[c['id']]=c['base']
                elif c.get('hidden'):covered[c['id']]=dict(ready=bool(c.get('ready')),active=False)
        for option in p['reserve']:
            c=option.get('card')
            if c:stable.add(c['id']);known[c['id']]=c['base']
    for e in view['effects']:
        if e.get('source') and e.get('source_base'):stable.add(e['source']);known[e['source']]=e['source_base']
    for f in view['stack']:
        if f.get('card') and f.get('base'):stable.add(f['card']);known[f['card']]=f['base']
        for c in f.get('effect_targets',[]):
            if c.get('id') and c.get('base'):stable.add(c['id']);known[c['id']]=c['base']
    # Own exiled and staged cards are known inventory, not extra unknown deck slots.
    for z in ('exile','staging'):
        for u in g.players[actor][z]:stable.add(u);known[u]=g.cards[u]['base']
    sampled=copy.deepcopy(g);rng=random.Random(seed)
    # Sample unknown locations independently of the true hand, preserving their counts.
    for owner,p in enumerate(sampled.players):
        zones=('deck',) if owner==actor else ('hand','grave','deck')
        hidden=sorted(u for z in zones for u in p[z] if u not in stable)
        deck_slots=[n for n,u in enumerate(p['deck']) if u not in stable]
        eligible=sorted(u for u in hidden if not g.cards[u].get('virtual') and known.get(u) not in RESERVE)
        rng.shuffle(eligible)
        if len(eligible)<len(deck_slots):raise ValueError('Not enough undealt physical cards for the deck')
        dealt=eligible[:len(deck_slots)];rest=sorted(set(hidden)-set(dealt));rng.shuffle(rest);cursor=0
        for n,u in zip(deck_slots,dealt):p['deck'][n]=u
        for z in ('hand','grave') if owner!=actor else ():
            for n,u in enumerate(p[z]):
                if u not in stable:p[z][n]=rest[cursor];cursor+=1
    # Physical cards are a fixed single deck; virtual cards never consume a physical identity.
    # Start from the public deck specification rather than reading any true unknown card name.
    codes=[s+r for s in 'SHCD' for r in ('A','2','3','4','5','6','7','8','9','10','J','Q','K')]
    for owner in (0,1):
        ids=[u for u,c in sampled.cards.items() if c['owner']==owner]
        pool=Counter(codes)
        for u in ids:
            if u in known and not sampled.cards[u].get('virtual'):pool[known[u]]-=1
        if any(v<0 for v in pool.values()):raise ValueError('Known physical identities exceed the deck specification')
        remaining=list(pool.elements());rng.shuffle(remaining)
        deck_ids={u for p in sampled.players for u in p['deck']}
        unknown=sorted((u for u in ids if u not in known),key=lambda u:(0 if u in covered else 1 if u in deck_ids else 2,u))
        for u in unknown:
            virtual=bool(sampled.cards[u].get('virtual'))
            if virtual:
                # Unseen generated material/body: type is public engine metadata; its original hidden name is unused.
                choices=[s+r for s in 'SHCD' for r in ('6','7','8','9','10')]
                if u in covered:raise ValueError('Unknown virtual covered card has no public definition')
                code=rng.choice(choices)
            else:
                index=next((n for n,code in enumerate(remaining) if (u not in covered or natural(code)!='monster') and
                            (u not in deck_ids or code not in RESERVE)),None)
                if index is None:raise ValueError('No physical identity consistent with the covered-card constraint')
                code=remaining.pop(index)
            sampled.cards[u]=dict(id=u,owner=owner,base=code,used=0,equip=[],virtual=virtual)
            sampled.cards[u].update(covered.get(u,{}))
        if remaining:raise ValueError('Unassigned physical card identities')
    for p in sampled.players:p['deck'].sort();rng.shuffle(p['deck'])
    sampled.rng=random.Random(rng.randrange(2**63))
    for owner in (0,1):
        physical=Counter(c['base'] for c in sampled.cards.values() if c['owner']==owner and not c.get('virtual'))
        if physical!=Counter(codes):raise ValueError('Sampled world does not conserve the physical deck')
        if any(sampled.cards[u].get('virtual') or sampled.cards[u]['base'] in RESERVE for u in sampled.players[owner]['deck']):
            raise ValueError('Generated material or reserve body cannot enter the undealt deck')
    if visible_signature(sampled.snapshot(actor))!=visible_signature(view):
        raise ValueError('Hidden sampling changed an observable part of the position')
    # Keep the opponent's public history, but discard original unseen private identities.
    public={u for u,c in memories[other].seen.items() if u in memories[actor].seen and
            c.get('base')==memories[actor].seen[u].get('base')}
    memories[other].seen={u:c for u,c in memories[other].seen.items() if u in public}
    memories[other].update(sampled.snapshot(other))
    # A current view update does not append history at the same version.
    memories[actor].update(sampled.snapshot(actor))
    feature_after=sampled.snapshot(actor);feature_after['known_materials']=memories[actor].fusion_materials
    if not np.array_equal(actor_features.view(np.uint32),encode_state(feature_after,memories[actor]).view(np.uint32)):
        raise ValueError('Hidden sampling changed the learner feature vector')
    out=copy.deepcopy({k:v for k,v in position.items() if k not in ('world','memories')})
    out.update(world=engine_state(sampled),memories=[memory_dump(m) for m in memories],
               sampling_protocol=PROTOCOL,sampling_seed=seed)
    return out
