import copy
import gzip
import json
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.midgame import sample_position
from rl_duel.concepts import synthetic_cases,memory_load,empty,put,position
from rl_duel.features import encode_state
from replay_journal import restore_state,engine_state,visible_signature


class MidgameSampling(unittest.TestCase):
    def make_hidden(self):
        g=empty();put(g,0,'H2');put(g,0,'S7','front');put(g,1,'CQ');put(g,1,'DK')
        return position(g,0,'hidden','lethal','unit')

    def test_own_view_and_actor_features_are_unchanged(self):
        c=self.make_hidden();a=restore_state(c['world']);m=memory_load(c['memories'][0]);before=encode_state(a.snapshot(0),m)
        for seed in range(6):
            s=sample_position(c,seed);g=restore_state(s['world'])
            self.assertEqual(visible_signature(a.snapshot(0)),visible_signature(g.snapshot(0)))
            np.testing.assert_array_equal(before.view(np.uint32),encode_state(g.snapshot(0),memory_load(s['memories'][0])).view(np.uint32))

    def test_true_opponent_hand_is_not_used(self):
        c=self.make_hidden();other=copy.deepcopy(c);g=restore_state(other['world'])
        hand=g.players[1]['hand'];deck=g.players[1]['deck'];hand[0],deck[0]=deck[0],hand[0];hand[1],deck[1]=deck[1],hand[1]
        other['world']=engine_state(g)
        a=sample_position(c,981);b=sample_position(other,981)
        self.assertEqual(a['world']['players'][1]['hand'],b['world']['players'][1]['hand'])
        self.assertEqual(a['world']['cards'],b['world']['cards'])

    def test_seeds_change_hidden_cards_and_future_draws(self):
        c=self.make_hidden();s=[sample_position(c,n) for n in range(8)]
        hands={tuple(x['world']['cards'][u]['base'] for u in x['world']['players'][1]['hand']) for x in s}
        decks={tuple(x['world']['players'][0]['deck']) for x in s}
        self.assertGreater(len(hands),1);self.assertGreater(len(decks),1)

    def test_original_position_is_not_mutated(self):
        c=self.make_hidden();before=copy.deepcopy(c);sample_position(c,1);self.assertEqual(c,before)

    def test_opponent_has_no_stale_original_private_card_in_memory(self):
        c=self.make_hidden();s=sample_position(c,921);g=restore_state(s['world']);m=memory_load(s['memories'][1])
        for u in g.players[1]['hand']:self.assertEqual(m.seen[u]['base'],g.cards[u]['base'])
        now=set(g.players[1]['hand'])|set(g.players[1]['grave'])
        known=set(c['memories'][0]['seen'])
        self.assertTrue(set(m.seen)<=now|known|set(g.players[0]['front']))


if __name__=='__main__':unittest.main()
