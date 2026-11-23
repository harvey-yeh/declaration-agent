from types import SimpleNamespace
import unittest
from unittest.mock import patch
from test_engine import game,put
from cards import natural
from rl_duel.actions import groups
from rl_duel.rollout import public_legal,legacy_legal_choice


class CQTraining(unittest.TestCase):
    def test_blind_tribe_choices_only_name_monsters(self):
        g=game();card=put(g,0,'CQ');put(g,1,'S3');put(g,1,'H6','grave')
        plans=[p for group in groups(g,0) if group.get('card')==card for p in group['_plans'] if p.get('suit') and p.get('_guess_codes')]
        self.assertTrue(plans)
        for p in plans:self.assertTrue(all(natural(code)=='monster' for code in p['_guess_codes']))

    def test_full_back_row_blocks_hidden_recovery_without_probing_grave(self):
        g=game();source=put(g,0,'S2');put(g,1,'H3','grave')
        for b in ('H3','D3','HQ','HJ','DQ'):put(g,0,b,'back',ready=True)
        action=dict(type='play',card=source,target_player=1,target_zone='grave',name='H3')
        with patch('rl_duel.rollout.legal_external',side_effect=AssertionError('hidden oracle')):
            self.assertFalse(public_legal(SimpleNamespace(game=g),SimpleNamespace(player=0),g.snapshot(0),action))

    def test_fallback_does_not_replace_a_full_back_row_move_with_hidden_recovery(self):
        g=game();steal=put(g,0,'S4');recover=put(g,0,'S2');target=put(g,1,'H6','front')
        costs=[put(g,0,b) for b in ('H7','D7')];put(g,1,'H3','grave')
        for b in ('H3','D3','HQ','HJ','DQ'):put(g,0,b,'back',ready=True)
        bad=dict(type='play',card=steal,target=target)
        hidden=dict(type='play',card=recover,target_player=1,target_zone='grave',name='H3',cost=costs)
        good=dict(type='end');bot=SimpleNamespace(player=0,memory={},candidates=lambda *a,**k:[bad,hidden,good],assess=lambda v,a:(100 if a==hidden else 1,None))
        replacement=legacy_legal_choice(SimpleNamespace(game=g),bot,g.snapshot(0),bad)
        self.assertEqual(replacement,good)


if __name__=='__main__':unittest.main()
