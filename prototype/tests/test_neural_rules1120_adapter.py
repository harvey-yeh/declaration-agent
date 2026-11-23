import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_engine import game,put
from rl_duel.rollout import legacy_legal_choice,public_legal,blind_named
from rl_duel.actions import groups


class Rules1120BaselineAdapter(unittest.TestCase):
    def test_forbidden_cost_uses_best_remaining_frozen_move_instead_of_forced_pass(self):
        g=game();g.players[0]['hp']=1;steal=put(g,0,'S4');target=put(g,1,'H6','front');monster=put(g,0,'S7')
        invalid=dict(type='play',card=steal,target=target);valid=dict(type='summon',card=monster,materials=[])
        bot=SimpleNamespace(player=0,memory={},candidates=lambda *args,**kw:[invalid,valid],assess=lambda view,a:(10 if a==invalid else 7,None))
        result=legacy_legal_choice(SimpleNamespace(game=g),bot,g.snapshot(0),invalid)
        self.assertEqual(result,valid);self.assertEqual(g.players[0]['hp'],1)

    def test_named_hidden_target_never_gets_an_extra_legality_probe(self):
        g=game();card=put(g,0,'CQ');put(g,1,'HJ','back',ready=True)
        action=dict(type='play',card=card,name='HJ',target_player=1,target_zone='back',category='spell',payment='hand')
        with patch('rl_duel.rollout.legal_external',side_effect=AssertionError('hidden oracle')):
            self.assertTrue(public_legal(SimpleNamespace(game=g),SimpleNamespace(player=0),g.snapshot(0),action))

    def test_hidden_back_definition_names_use_public_catalogue(self):
        g=game();card=put(g,0,'CQ');put(g,1,'HJ','back',ready=True)
        plans=[p for group in groups(g,0) if group.get('card')==card for p in group['_plans']
               if p.get('target_zone')=='back' and p.get('target_player')==1]
        self.assertTrue(plans)
        for plan in plans:
            self.assertEqual(len(plan['_guess_codes']),52)
            self.assertIn('HJ',plan['_guess_codes']);self.assertIn('SK',plan['_guess_codes'])
            self.assertTrue(plan['_guess_random'])

    def test_back_guess_failure_is_detected_from_public_visibility(self):
        g=game();put(g,1,'HJ','back',ready=True)
        obs=SimpleNamespace(context={'phase':'plan'},view=g.snapshot(0))
        action=dict(type='play',name='HJ',target_player=1,target_zone='back')
        self.assertTrue(blind_named(obs,action))
        obs.view['players'][1]['back'][0]['hidden']=False
        self.assertFalse(blind_named(obs,action))


if __name__=='__main__':unittest.main()
