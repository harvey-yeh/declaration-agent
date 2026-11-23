import copy
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_engine import game,put
from tools.analyze_human_strategy import evidence_events,audit
from tools.probe_human_strategy import state_result,settle_no_response
from replay_journal import engine_state


class StrategyAnalysis(unittest.TestCase):
    def test_blocked_units_have_no_usable_attacks(self):
        g=game();put(g,0,'S8','front');g.effects.append(dict(id='test',kind='blocked',actor=0,until=g.round,source=None))
        self.assertEqual(state_result(g)['players'][0]['attacks_left'],0)

    def test_exhausted_units_do_not_gain_attack_credit(self):
        g=game();put(g,0,'S8','front',used=1);put(g,0,'H8','front')
        self.assertEqual(state_result(g)['players'][0]['attacks_left'],1)

    def test_settled_attack_is_conditional_on_no_further_response(self):
        g=game();unit=put(g,0,'S8','front');g.players[1]['hp']=1
        before=engine_state(g);probe=copy.deepcopy(g);probe.transact(0,dict(type='attack',card=unit));settle_no_response(probe)
        self.assertEqual(probe.winner,0);self.assertEqual(engine_state(g),before)

    def test_timer_only_borrow_is_counted_and_its_return_is_detected(self):
        g=game();target=put(g,1,'H8','front');source=put(g,0,'S4','grave')
        first=[g.snapshot(i) for i in (0,1)]
        g.move(target,0,'front');g.effects.append(dict(id='borrow-test',kind='borrow',source=source,target=target,home=1,until=g.round))
        borrowed=[g.snapshot(i) for i in (0,1)]
        g.move(target,1,'front');g.effects=[];returned=[g.snapshot(i) for i in (0,1)]
        record=dict(mode='solo',difficulty='hell',winner=0,game_version='test',frames=[dict(states=v,actor=None,action=None) for v in (first,borrowed,returned)])
        events=evidence_events(record,'test',True)
        self.assertEqual(len(events),1);self.assertEqual(events[0]['kind'],'steal_resolution');self.assertTrue(events[0]['returned'])
        self.assertEqual(events[0]['enemy_hp_lost'],0)

    def test_private_rules_mismatch_is_not_accepted(self):
        result,positions=audit(dict(winner=0,frames=[]),dict(engine_hashes={}))
        self.assertFalse(result['passed']);self.assertIn('rules differ',result['error']);self.assertEqual(positions,[])


if __name__=='__main__':unittest.main()
