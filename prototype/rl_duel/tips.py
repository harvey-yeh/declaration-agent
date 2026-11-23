"""Player tips as small shaping signals on public game events (user advice, 2026-11-04):
- a monster taken with a mind-steal (S4/C4) should never go back: sacrifice it, use
  it as material or win with it. Handing it back costs the steal decision even after
  an attack (a lethal attack ends the game, so nothing is handed back);
- the domain (HQ) is best released while the opponent is summoning a 9 or 10;
- the double attack (S5) and the turn skip (SK) each cost two HP: only worth it when
  they finish the opponent - S5 within this turn, SK before the opponent acts again;
- no attack-and-defence buff (H5/D5) on a monster already stronger than every enemy monster;
- never summon the club six (C6): it belongs in hand to stop an attack; its attack ban
  (played on the enemy turn while the enemy has a monster) earns a bonus;
- the shake (C5, attack the whole field) only once the enemy has two or more monsters;
  a shake that destroys two or more of them by the end of its turn earns a bonus;
- negations (H2, HK/DK) used on the holy backlash (HJ) or the domain (HQ) earn a bonus;
  other uses are only counted.
2026-11-08 (user's strategy notes of 2026-11-05): red five (H5/D5) and black four (S4/C4) clear high-attack monsters;
HJ (and C6) counter the red five, HQ the black four, so H2 and the red kings should trade against HJ/HQ; the hard-to-open
cards (HARD_TO_OPEN) are not set face down; build up card power instead of playing a card just because you have it.
Counted for the report: sets / sets_hard, black_twos, negations_counter, own_turns / hand_at_turn_start.
Only cards the actor can see are judged; a negation aimed at a hidden card is not scored."""
from collections import Counter

STEAL={'S4','C4'}
# Player's card-power tiers (2026-11-05), T0 strongest. Discard from the bottom up;
# cards not listed (creatures, SQ) are not judged.
TIERS={code:tier for tier,codes in enumerate(('H2 HQ HJ HK DK','DJ DQ CQ S2 C2 SA CA SJ CJ D4 H4',
                                               'D2 H5 D5 C4 S4 CK H3 D3 DA HA S3 C3','SK S5 C5')) for code in codes.split()}
FINISHERS={'S5':'double_attacks','SK':'skips'}
FINISHER_ITEMS={'double_attacks':'double_attack','skips':'skip'}
# Every shaping credit names its item, so each can carry its own weight (rounds adjust them from history).
ITEMS=('steal','domain','double_attack','skip','buff','discard','shake','club_six','negation','hold')
BUFFS={'H5','D5'}
NEGATIONS={'H2','HK','DK'}
WORTH_NEGATING={'HJ','HQ'}
# Hard to open (user, 2026-11-05/08): most strategies never set these face down - they take back-row slots, crowd out
# the black two (S2/C2) and feed SQ. Setting one is a ruled-out option (advise).
HARD_TO_OPEN={'SK','S5','C5','CK','S3','C3','HA','DA'}


# Guided tries (user, 2026-11-08: "用你推薦的方法直接執行"): the plays the tips recommend. Training sometimes makes the
# learner carry one out when it is available and lets the game result judge it (no reward for doing it). Rule ids
# (from 1) are shared with the C++ port, sim/src/advice.cpp; tests/diff_advice.py checks both sides on the same games.
# 'shake', 'steal' added 2026-11-08 evening; 'counter' (negate the opponent's HJ/HQ while it is being activated: H2 and
# the red kings trade against them) and 'hold' (build up card power: end the turn instead of spending more hand cards
# once nothing can attack) added 2026-11-08 night.
# 'club_six_wait' (2026-11-17, user-approved): keep the club six for the attack - see club_six_wait(). It marks every
# option but the club-six discard, so it only makes sense for the encouragement loss (ENCOURAGE_ONLY: never a guided try).
# 'hold_wait' (2026-11-17, user-approved "search as the teacher"): the same idea for any card whose base is in a measured
# table (hold_bases; filled by sim/tools/hold_probe.py where waiting was measured not to lose) - see hold_wait().
RECOMMEND_RULES=('domain','negation','club_six','double_attack','skip','shake','steal','counter','hold','club_six_wait','hold_wait')
ENCOURAGE_ONLY=('club_six_wait','hold_wait')
HAND_THREATS={'SQ','CK'}  # the opponent's plays that take a card from the hand or wipe it: the club six may answer them


def attacks_left(front,extra=0):
    """Attack rights a front line (view dicts) has left this turn, with `extra` more for every monster."""
    return sum(max(0,int(c.get('attacks') or 1)+extra-int(c.get('used') or 0)) for c in front if not c.get('passive') and not c.get('no_attack'))


def finisher(game,actor,view,base):
    """S5 / SK can finish the opponent (tip of 2026-11-04: worth their two HP only then). Judged on the actor's own turn
    after the first round, enemy front line empty, no attack ban, more than two own HP: S5 when the attacks left this
    turn fall short of the enemy HP and one more attack per monster covers it; SK (skip the opponent's turn) once no
    attack is left this turn and one attack per monster next turn covers it. Direct attacks deal 1 damage."""
    own,enemy=view['players'][actor],view['players'][1-actor]
    if game.turn!=actor or game.round<=0 or own['hp']<=2 or enemy['front'] or game.blocked(actor) or game.shielded(1-actor):return False
    hp=enemy['hp'];now=attacks_left(own['front'])
    if base=='S5':return now<hp<=attacks_left(own['front'],1)
    return now==0 and 0<hp<=sum(1 for c in own['front'] if not c.get('passive'))


def enemy_can_attack(game,actor,view):
    """The opponent has a monster that may still attack this round (the club six's attack ban is worth playing)."""
    if game.round<=0 or game.blocked(1-actor) or game.shielded(actor):return False
    return attacks_left(view['players'][1-actor]['front'])>0


def enemy_attacking(game,actor):
    """The opponent's attack declaration is the frame waiting to resolve: the moment the club six's attack ban stops it.
    (2026-11-16, user-approved: the recommendation used to hold in any window of the enemy turn while the enemy had a
    monster that could still attack, which pushed the ban out at the enemy's opening draw; humans wait for the attack.)"""
    return bool(game.stack) and game.stack[-1].get('kind')=='attack' and game.stack[-1].get('actor')==1-actor


def shake_hits(game,actor,view,pre,target):
    """Enemy monsters a shake (C5) on own monster `target` would destroy: on the actor's turn, with the target still
    able to attack, its sweeping attack destroys every enemy monster whose attack is not higher (tip of 2026-11-06:
    a shake is worth it when it takes out two or more)."""
    if not isinstance(target,str) or target not in pre['attack']:return 0
    if game.turn!=actor or game.round<=0 or game.blocked(actor) or game.shielded(1-actor):return 0
    card=next((c for c in view['players'][actor]['front'] if c.get('id')==target),None)
    if card is None or card.get('passive') or card.get('no_attack') or int(card.get('used') or 0)>=int(card.get('attacks') or 1):return 0
    return sum(1 for a in pre['enemy_attacks'] if a<=pre['attack'][target])


def recommended(game,actor,view,pre,plan):
    """Rule id (RECOMMEND_RULES, from 1) of a recommended play, else 0."""
    kind=plan.get('type');card=plan.get('card');base=game.base(card) if isinstance(card,str) and card in game.cards else None
    if kind=='release_domain':return 1 if pre['big'] else 0
    # A stolen monster (S4/C4) should never go back (tip of 2026-11-04): sacrifice it or use it as material.
    materials=plan.get('materials')
    if kind in ('play','summon') and pre['stolen'] and isinstance(materials,list) and any(u in pre['stolen'] for u in materials):return 7
    if kind=='end':return 9 if pre['hold'] else 0
    if kind!='play':return 0
    if base in NEGATIONS:
        aimed=None;frame=None
        if plan.get('target'):aimed=pre['visible'].get(plan['target']) if isinstance(plan['target'],str) else None
        elif plan.get('frame'):
            frame=next((f for f in pre['frames'] if f['id']==plan['frame']),None);aimed=frame['base'] if frame else None
        elif pre['frames']:frame=pre['frames'][-1];aimed=frame['base']
        if aimed not in WORTH_NEGATING:return 0
        return 8 if frame is not None and frame['actor']==1-actor else 2  # the opponent's HJ/HQ on the chain: trade now
    if base=='C6':return 3 if game.turn!=actor and enemy_attacking(game,actor) else 0
    if base in ('S5','SK') and finisher(game,actor,view,base):return 4 if base=='S5' else 5
    if base=='C5' and plan.get('mode')!='builtin' and shake_hits(game,actor,view,pre,plan.get('target'))>=2:return 6
    return 0


def hold_moment(game,actor,obs,pre):
    """Build up card power, don't play a card just because you have it (user, 2026-11-08): on the actor's own turn, at a
    root decision where it may end the turn, nothing can attack any more, a monster of its own is on the field and a
    hand card could still be played, set or summoned."""
    if obs.context['phase']!='root' or game.turn!=actor or not game.players[actor]['front']:return False
    kinds={o.get('type') for o in obs.options}
    if 'end' not in kinds or 'attack' in kinds:return False
    return any(o.get('type') in ('play','set','summon') and o.get('card') in pre['hand'] for o in obs.options)


def six_discard(game,option,pre):
    """The option discards a club six from the hand for its attack ban."""
    card=option.get('card')
    return option.get('type')=='play' and isinstance(card,str) and card in pre['hand'] and card in game.cards and game.base(card)=='C6'


def club_six_wait(game,actor,obs,pre):
    """Keep the club six for the attack (2026-11-17, user-approved after the replay analysis: the model threw it at the
    enemy's opening draw 26 times out of 37 and never once in answer to an attack, while the ban is the same whenever
    it is played - waiting only saves the card on turns without an attack and lets the attacker spend first).
    True at a root decision on the enemy turn where the club six could be discarded and nothing on the response stack
    calls for it: no enemy attack declaration, no newly added cards of its own, no enemy play that takes or wipes the
    hand (HAND_THREATS). There every option except the discard is recommended; in the windows left out the model is
    free (and an attack declaration on top is the club_six rule)."""
    if obs.context['phase']!='root' or game.turn==actor:return False
    for f in game.stack:
        if f.get('cancelled'):continue
        kind=f.get('kind');mine=f.get('actor')==actor
        if kind=='attack' and not mine or kind=='added' and mine:return False
        if kind=='play' and not mine:
            base=f.get('base') or (game.base(f['card']) if f.get('card') in game.cards else None)
            if base in HAND_THREATS:return False
    return any(six_discard(game,option,pre) for option in obs.options)


def passive_window(game,actor):
    """The enemy's turn with nothing on the response stack that calls for an answer: no pending action of the opponent
    other than its newly added cards (the turn-start draw window), and no newly added cards of the actor's own (left
    alone: DJ can strike those). The windows where a reaction card is thrown away 'because it is there'."""
    if game.turn==actor:return False
    for f in game.stack:
        if f.get('cancelled'):continue
        mine=f.get('actor')==actor;added=f.get('kind')=='added'
        if (mine and added) or (not mine and not added):return False
    return True


def held_play(game,option,pre,bases):
    """The option plays a card of a held base (hold table) from the actor's own hand or back row."""
    card=option.get('card')
    return (option.get('type')=='play' and isinstance(card,str) and card in pre['own'] and card in game.cards and game.base(card) in bases)


def hold_wait(game,actor,obs,pre,bases):
    """Keep a reaction card until the opponent acts (2026-11-17, user-approved; the club_six_wait idea for any card in
    the measured hold table). True at a root decision in a passive window (passive_window) where a card of a held base
    could be played from the hand or the back row. There every option except those plays is recommended; once the
    opponent has an action pending the model is free."""
    if not bases or obs.context['phase']!='root' or not passive_window(game,actor):return False
    return any(held_play(game,option,pre,bases) for option in obs.options)


def recommend(game,obs,pre,hold_bases=()):
    """[(option index, rule id)] of the options that carry out a recommended play: a root group counts when any of its
    plans does (the first matching plan names the rule). Only the root and plan phases; reads the actor's own view
    and public state only (pre from Tips.before). Where club_six_wait holds, every option without a rule of its own
    that is not the club-six discard carries the club_six_wait rule; where hold_wait holds (hold_bases: the measured
    hold table), every such option that is not a held play carries hold_wait. Neither marks the other's kept play."""
    if obs.context['phase'] not in ('root','plan'):return []
    pre=dict(pre,hold=hold_moment(game,obs.actor,obs,pre))
    wait=club_six_wait(game,obs.actor,obs,pre)
    held=hold_wait(game,obs.actor,obs,pre,hold_bases)
    out=[]
    for index,option in enumerate(obs.options):
        rule=0
        for plan in option.get('_plans') or [option]:
            rule=recommended(game,obs.actor,obs.view,pre,plan)
            if rule:break
        if not rule and (wait or held):
            kept=(wait and six_discard(game,option,pre)) or (held and held_play(game,option,pre,hold_bases))
            if not kept:rule=10 if wait else 11
        if rule:out.append((index,rule))
    return out


def big_summon(game,opponent):
    """The opponent is bringing a rank 9 or 10 onto the field right now (on the response stack)."""
    for f in game.stack:
        if f.get('actor')!=opponent or f.get('cancelled'):continue
        cards=[f.get('card')] if f['kind']=='summon' else list(f.get('cards') or [f.get('card')]) if f['kind'] in ('entered','arrival') else []
        if any(u in game.cards and game.rank(u) in (9,10) for u in cards):return True
        if f['kind']=='fusion' and str((f.get('params') or {}).get('result',''))[1:] in ('9','10'):return True
    return False


class Tips:
    def __init__(self,actors):
        self.actors=tuple(actors);self.watch={};self.last_steal={a:None for a in self.actors};self.counts=Counter()
        self.finishers=[]  # S5/SK plays waiting to see whether they killed in time
        self.sweeps=[]  # C5 plays waiting for the end of their turn to count the enemy monsters destroyed
        self.turns={}  # actor -> own-turn window: cards spent from hand and the enemy HP at its start
        self.wave={}  # actor -> enemy HP when its current run of consecutive own turns began (an SK extra turn continues it)

    @staticmethod
    def before(game,actor,view):
        """What a decision is judged against, taken before it executes (view = the actor's own snapshot)."""
        frames=[dict(id=f['id'],base=f.get('base') or (game.base(f['card']) if f.get('card') in game.cards else None),actor=f.get('actor'),kind=f.get('kind')) for f in game.stack]
        enemy=[game.attack(u) for u in game.players[1-actor]['front']]
        visible={c['id']:c.get('base') for person in view['players'] for zone in ('hand','front','back','grave') for c in person.get(zone) or [] if c.get('id')}
        stolen={u for u in game.players[actor]['front'] if (game.cards[u].get('borrowed') or {}).get('from')==1-actor}
        return dict(big=big_summon(game,1-actor),frames=frames,attack={u:game.attack(u) for u in game.players[actor]['front']},
                    enemy_max=max(enemy) if enemy else None,enemy_count=len(enemy),visible=visible,hand=set(game.players[actor]['hand']),
                    own=set(game.players[actor]['hand'])|set(game.players[actor]['back']),enemy_attacks=enemy,stolen=stolen)

    def spent(self,game,actor,row,trace,pre):
        """Own turn only: hand cards played as scrolls/traps or paid as cost (summons and sets are setup)."""
        window=self.turns.get(actor)  # open only during the actor's own turn
        if not window:return
        cards=0
        for item in trace:
            action=item.get('action') or {}
            if item.get('actor')!=actor or item['type']!='action' or action.get('type')!='play':continue
            cards+=(action.get('card') in pre['hand'])+sum(u in pre['hand'] for u in action.get('cost',[]))
        if cards:window['rows'].append(row);window['cards']+=cards

    def close_turns(self,game,final=False):
        """A finished own turn that spent hand cards without hurting the enemy costs one share, split over its plays."""
        results=[]
        for actor in self.actors:
            window=self.turns.get(actor);key=(game.round,game.turn) if game.turn==actor else None
            if window and (final or window['key']!=key):
                if window['cards']:
                    self.counts['turns_spending']+=1
                    if game.winner!=actor and game.players[1-actor]['hp']>=window['enemy_hp']:
                        self.counts['turns_spent_no_damage']+=1;self.counts['cards_spent_no_damage']+=window['cards']
                        results+=[(row,-1./len(window['rows']),'hold') for row in window['rows']]
                self.turns.pop(actor)
                # 2026-11-16 (human/model gap study): the hand the turn was handed over with.
                if not final and game.winner is None:self.counts['turns_ended']+=1;self.counts['hand_at_turn_end']+=len(game.players[actor]['hand'])
            if game.winner is None and game.turn!=actor:self.wave.pop(actor,None)
            if key and actor not in self.turns and not final and game.winner is None:
                self.turns[actor]=dict(key=(game.round,actor),enemy_hp=game.players[1-actor]['hp'],cards=0,rows=[])
                self.counts['own_turns']+=1;self.counts['hand_at_turn_start']+=len(game.players[actor]['hand'])
                self.wave.setdefault(actor,game.players[1-actor]['hp'])
            # The final wave: enemy HP taken in the winner's last run of consecutive own turns (counted for wins on the own turn).
            if final and game.winner==actor and game.turn==actor and actor in self.wave:
                dealt=max(0,self.wave[actor]-max(0,game.players[1-actor]['hp']))
                self.counts['wins_on_own_turn']+=1;self.counts['final_wave_damage']+=dealt;self.counts['final_wave_3plus']+=dealt>=3
        return results

    def acted(self,game,actor,row,trace,option,pre):
        """After one decision of a learning actor: judge the plays it executed."""
        results=[]
        if option.get('type')=='release_domain':
            self.counts['domains']+=1
            if pre['big']:self.counts['domains_on_big_summon']+=1;results.append((row,1.,'domain'))
        for item in trace:
            action=item.get('action') or {}
            if item.get('actor')!=actor or item['type']!='action' or action.get('card') not in game.cards:continue
            base=game.base(action['card'])
            if action.get('type')=='summon' and base=='C6':self.counts['club_six_summoned']+=1;results.append((row,-1.,'club_six'))
            if action.get('type')=='set':self.counts['sets']+=1;self.counts['sets_hard']+=base in HARD_TO_OPEN
            if action.get('type')!='play':continue
            if base in ('S2','C2'):self.counts['black_twos']+=1
            if base=='C6':
                # The attack ban (play from hand on the enemy turn) is the club six's job (user, 2026-11-06);
                # it earns the bonus while the enemy has a monster that could attack.
                self.counts['club_six_blocks']+=1
                if pre.get('enemy_count',0)>=1:self.counts['club_six_blocks_live']+=1;results.append((row,1.,'club_six'))
                top=pre['frames'][-1] if pre.get('frames') else None
                if top and top.get('kind')=='attack' and top.get('actor')==1-actor:self.counts['club_six_blocks_on_attack']+=1
            if base=='C5' and action.get('mode')!='builtin':
                self.counts['shakes']+=1
                if pre.get('enemy_count',0)<2:self.counts['shakes_few_targets']+=1;results.append((row,-1.,'shake'))
                self.sweeps.append(dict(actor=actor,row=row,key=(game.round,game.turn),enemies=set(game.players[1-actor]['front'])))
            if base in BUFFS and action.get('target') in pre['attack']:
                self.counts['buffs']+=1
                if pre['enemy_max'] is None or pre['attack'][action['target']]>pre['enemy_max']:
                    self.counts['buffs_unneeded']+=1;results.append((row,-1.,'buff'))
            if base in NEGATIONS:
                self.counts['negations']+=1;aimed=None;frame=None
                if action.get('target'):aimed=pre['visible'].get(action['target'])
                elif action.get('frame'):
                    frame=next((f for f in pre['frames'] if f['id']==action['frame']),None);aimed=frame['base'] if frame else None
                elif pre['frames']:frame=pre['frames'][-1];aimed=frame['base']
                if aimed in WORTH_NEGATING:
                    self.counts['negations_on_hj_hq']+=1;results.append((row,1.,'negation'))
                    if frame is not None and frame.get('actor')==1-actor:self.counts['negations_counter']+=1  # traded on the chain
                elif aimed:self.counts['negations_elsewhere']+=1  # counted only: other uses are not penalized (user, 2026-11-05)
            if base in STEAL:self.last_steal[actor]=row;self.counts['steals']+=1
            if base in FINISHERS:
                self.counts[FINISHERS[base]]+=1
                self.finishers.append(dict(actor=actor,row=row,kind=FINISHERS[base],key=(game.round,game.turn)))
        return results

    @staticmethod
    def bad_plan(game,plan,pre):
        """Advice that can be judged when choosing: setting a hard-to-open card, a buff on an already-strongest monster, a
        shake on <2 enemies. The C6 summon left the list on 2026-11-09 (user: "梅花6用鼓勵的方式讓他使用禁攻效果"): pushing
        the summon down took the whole card with it (P(play C6 when legal) 0.995 at u4588 -> 0.000 at u4980), so the
        attack ban is encouraged instead (trainer --encourage-rules club_six); the summon is still counted."""
        card=plan.get('card');base=game.base(card) if card in game.cards else None;kind=plan.get('type')
        if kind=='set' and base in HARD_TO_OPEN:return True
        if kind=='play' and base in BUFFS and plan.get('target') in pre['attack']:
            return pre['enemy_max'] is None or pre['attack'][plan['target']]>pre['enemy_max']
        if kind=='play' and base=='C5' and plan.get('mode')!='builtin':return pre['enemy_count']<2
        return False

    def advise(self,game,obs,pre):
        """Indices of options the player's advice rules out at this decision (never all of them)."""
        if obs.context['phase']=='cost':
            bases={c['id']:c.get('base') for c in obs.view['players'][obs.view['you']].get('hand') or [] if c.get('id')}
            tiers=[TIERS.get(bases.get(o.get('value'))) for o in obs.options];listed=[t for t in tiers if t is not None]
            bad=[i for i,t in enumerate(tiers) if listed and t is not None and t<max(listed)]
        else:bad=[i for i,o in enumerate(obs.options) if all(self.bad_plan(game,p,pre) for p in (o.get('_plans') or [o]))]
        return bad if len(bad)<len(obs.options) else []

    def complied(self,bad,index):
        if bad:self.counts['advice_decisions']+=1;self.counts['advice_ignored']+=index in bad

    def discard(self,row,view,options,index):
        """A cost pick from hand: discarding a stronger tier while a weaker listed card was also allowed costs."""
        bases={c['id']:c.get('base') for c in view['players'][view['you']].get('hand') or [] if c.get('id')}
        tier=lambda option:TIERS.get(bases.get(option.get('value')))
        chosen=tier(options[index])
        if chosen is None:return []
        self.counts['discards']+=1
        if max((t for t in map(tier,options) if t is not None),default=chosen)>chosen:
            self.counts['discards_too_strong']+=1;return [(row,-1.,'discard')]
        return []

    def judge(self,game):
        """S5 fails once its turn is over; SK fails once the opponent gets a turn. A kill in time succeeds."""
        results=[]
        for entry in list(self.finishers):
            actor=entry['actor']
            if game.winner is not None:
                done=True;good=game.winner==actor
            elif entry['kind']=='double_attacks':
                done=(game.round,game.turn)!=entry['key'];good=False
            else:
                done=game.turn==1-actor and (game.round,game.turn)!=entry['key'];good=False
            if not done:continue
            self.finishers.remove(entry);self.counts[entry['kind']+'_lethal']+=good
            results.append((entry['row'],1. if good else -1.,FINISHER_ITEMS[entry['kind']]))
        # A shake is judged when its turn is over (or the game ends): the enemy monsters on the field
        # when it was played that are now in the grave. Two or more earn the bonus (user, 2026-11-06).
        for entry in list(self.sweeps):
            if game.winner is None and (game.round,game.turn)==entry['key']:continue
            self.sweeps.remove(entry)
            kills=sum(u in game.cards and tuple(game.locate(u))==(1-entry['actor'],'grave') for u in entry['enemies'])
            self.counts['shake_kills']+=kills
            if kills>=2:self.counts['shakes_multi_kill']+=1;results.append((entry['row'],1.,'shake'))
        return results

    def observe(self,game):
        """Each engine step: follow stolen monsters. Handed back costs the steal decision;
        gone for good (sacrificed, material, destroyed) rewards it."""
        results=[]
        for actor in self.actors:
            current={u for u in game.players[actor]['front'] if (game.cards[u].get('borrowed') or {}).get('from')==1-actor}
            for uid in current:
                entry=self.watch.setdefault(uid,dict(actor=actor,row=self.last_steal[actor],used=False));card=game.cards[uid]
                entry['used']=entry['used'] or bool(card.get('used') or card.get('attacks'))
            for uid,entry in list(self.watch.items()):
                if entry['actor']!=actor or uid in current:continue
                owner,zone=game.locate(uid);returned=owner==1-actor and zone=='front'
                if returned:
                    self.counts['steals_returned']+=1;self.counts['steals_returned_unused']+=not entry['used']
                else:self.counts['steals_kept']+=1
                if entry['row'] is not None:results.append((entry['row'],-1. if returned else 1.,'steal'))
                del self.watch[uid]
        return results+self.judge(game)

    def finish(self,game):
        """Game over with a stolen monster still on the stealer's field: kept if the stealer won."""
        results=self.judge(game)  # an unfinished (truncated) game leaves pending S5/SK unjudged
        for uid,entry in list(self.watch.items()):
            if game.winner==entry['actor']:
                self.counts['steals_kept']+=1
                if entry['row'] is not None:results.append((entry['row'],1.,'steal'))
            del self.watch[uid]
        return results
