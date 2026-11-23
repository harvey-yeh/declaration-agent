"""A hoarding habit for the opponent seat of training games (2026-11-17, user-approved; C++ port: sim/src/advice.cpp,
hoard_blocked; tests/diff_hoarder.py checks both sides on the same games).

Why: people beat the Hell by keeping their finishing cards until several can be stacked in one wave that kills (their
last wave takes 3.6 HP, the model's 1.4), and by keeping the club six for the attack
(文件/訓練分析/人類與模型打法差距_重新分析1116.md). Self-play never meets that opponent: both seats play a card as soon as
they have it. The habit is not a policy of its own - the opponent network still chooses every move (which card, which
target); the habit only rules out some of its options:

  * holding (mode 0): its wave cards (WAVE: double attack, turn skip, revival, mind-steal, shake) may be neither
    played nor set from the hand; everything else is the network's own play;
  * the wave (mode 2) starts on its own turn once the wave could kill by a rough count (wave_reach >= the learner's HP
    minus `margin`). Then, whenever nothing is pending on the response stack, it must first play its wave cards (the
    turn skip last, the shake only against two or more monsters), then attack with everything, then skip the turn and
    go on; with none of those left it is free. The wave lasts until the learner gets a turn;
  * a free release (mode 1): holding `need` wave cards, a hand at the limit of six, 3 HP or less, or the learner at
    2 HP or less - the wave cards are simply no longer held back;
  * the club six is only discarded in answer to an attack declaration, to its own newly added cards, or to a play that
    takes or wipes the hand (SQ / CK) - the windows of tips.club_six_wait.

It reads its own hand and public state only. `code` (1..6) picks the thresholds, so the learner cannot fit one script:
need = 3 or 4 wave cards, margin = 0, 1 or 2 HP short of a kill.

NOT USED BY THE MAIN RUN (--hoard-share stays 0). Four versions were measured on 2026-11-17 with the main EMA (update
13240) on both seats, sampled, 10 HP each (sim/tools/hoarder_check.py; details in sim/HISTORY.md). None plays like the
people it was meant to stand in for (they hand the turn over with 2.9 cards and their last wave takes 3.6 HP):

   opponent seat           learner wins   hand at turn end   last wave (3+ HP)   games
   plain (control)            55%             1.0               2.0 (28%)          96
1  five finishing cards held, release at 4-6 hand cards
                              67%             1.1               2.4 (44%)          48   the hand trigger fired on most turns
2  every scroll held until the release
                              75%             1.4               1.5 ( 9%)          48   a weaker opponent, smaller waves
3  only the wave cards, released when the wave could kill
                              57%             1.1               2.3 (25%)          96   the network does not stack them
4  as 3, and the wave is carried out (cards, then every attack, then the turn skip) - this file
                              59%             1.2               1.5 (10%)          96   rough kill count: all-ins that fizzle

A thin habit on top of the network cannot plan the kill turn; a real hoarding opponent needs a network that has
learnt to finish from hoarded positions (the narrowed exploiter, runs/exploit02) or a search of its own. The code,
its C++ port and tests/diff_hoarder.py stay so that such a network can be measured with the habit later."""
from .tips import attacks_left

WAVE={'S5','SK','H4','S4','C4','C5'}
HAND_THREATS={'SQ','CK'}
CODES=tuple(range(1,7))
VERSION=4
HOLDING,RELEASE,WAVING=0,1,2


def thresholds(code):
    """(wave cards that are released freely, HP the rough kill count may fall short by) for a habit code 1..6."""
    if code not in CODES:raise ValueError('hoarder code must be 1..6')
    return 3+(code-1)//3,(code-1)%3


def six_window(game,actor):
    """A window where the club six may be discarded: an enemy attack to answer, own new cards, the hand about to be taken."""
    for f in game.stack:
        if f.get('cancelled'):continue
        kind=f.get('kind');mine=f.get('actor')==actor
        if (kind=='attack' and not mine) or (kind=='added' and mine):return True
        if kind=='play' and not mine:
            base=f.get('base') or (game.base(f['card']) if f.get('card') in game.cards else None)
            if base in HAND_THREATS:return True
    return False


def wave_reach(game,actor,view,bases):
    """A rough count of the direct hits (1 HP each) the wave cards in hand (`bases`) could add up to this turn: attack
    rights left, one more attacker per revival and per mind-steal (which also takes a blocker away), doubled by the
    double attack, once more by the turn skip; every enemy monster left absorbs one attack, a shake clears them for
    one. 0 when it cannot attack at all (first round, attack ban, the learner's barrier)."""
    if game.round<=0 or game.blocked(actor) or game.shielded(1-actor):return 0
    steal=sum(1 for b in bases if b in ('S4','C4'));revive=sum(1 for b in bases if b=='H4')
    attacks=attacks_left(view['players'][actor]['front'])+steal+revive
    blockers=max(0,len(game.players[1-actor]['front'])-steal)
    if 'S5' in bases:attacks*=2
    if 'SK' in bases:attacks+=len(game.players[actor]['front'])+revive   # the extra turn: own monsters again (a stolen one has gone back)
    if 'C5' in bases and blockers:blockers=1
    return max(0,attacks-blockers)


class Hoarder:
    def __init__(self,player,code):
        self.player=player;self.need,self.margin=thresholds(code);self.mode=HOLDING

    def blocked(self,game,obs):
        """Option indices the habit rules out at this decision of its player (never all of them). Call it at every
        decision of that player, in order: the mode is updated here."""
        actor=self.player
        if obs.actor!=actor:return []
        hand=game.players[actor]['hand']
        if game.turn!=actor:self.mode=HOLDING
        elif self.mode!=WAVING:
            bases=[game.base(u) for u in hand if game.base(u) in WAVE];enemy_hp=game.players[1-actor]['hp']
            if bases and wave_reach(game,actor,obs.view,bases)>=enemy_hp-self.margin:self.mode=WAVING
            elif len(bases)>=self.need or len(hand)>=6 or game.players[actor]['hp']<=3 or enemy_hp<=2:self.mode=RELEASE
        if obs.context['phase']!='root':return []
        out=[];cards=[];attacks=[];skips=[]
        for index,option in enumerate(obs.options):
            card=option.get('card');kind=option.get('type')
            if kind=='attack':attacks.append(index)
            if not isinstance(card,str) or card not in hand or card not in game.cards:continue
            base=game.base(card)
            if base in WAVE and kind in ('play','set') and self.mode==HOLDING:out.append(index)
            elif base=='C6' and kind=='play' and not six_window(game,actor):out.append(index)
            elif base in WAVE and kind=='play':
                if base=='SK':skips.append(index)
                elif base!='C5' or len(game.players[1-actor]['front'])>=2:cards.append(index)
        if self.mode==WAVING and not game.stack:
            forced=cards or attacks or skips
            if forced:out=[index for index in range(len(obs.options)) if index not in forced]
        return [] if len(out)>=len(obs.options) else out
