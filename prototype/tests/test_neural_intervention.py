import copy
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need an RL environment')
from rl_duel.rollout import legacy_legal_choice
from rl_duel import guardian
from rl_duel.guardian import write,read,resolve,recovery_valid,watch
from test_engine import game,put


class LegacyLegality(unittest.TestCase):
    def deck_fixture(self):
        g=game();g.turn=1;source=put(g,1,'D2');put(g,1,'D8','grave')
        action=dict(type='play',card=source,mode='deck',result='D8')
        candidates=[dict(action,result=code) for code in ('D8','D7','D6')]
        bot=SimpleNamespace(player=1,memory={},candidates=Mock(return_value=candidates),assess=lambda v,a:(30 if a.get('result')=='D8' else 20 if a.get('result')=='D7' else 10,'frozen ranking'))
        return g,bot,g.snapshot(1),action

    def test_d2_missing_own_deck_result_preserves_frozen_legal_ranking(self):
        g,bot,view,action=self.deck_fixture();before=copy.deepcopy(g.players);state=g.rng.getstate()
        answer=legacy_legal_choice(SimpleNamespace(game=g),bot,view,action)
        self.assertEqual(answer['result'],'D7');self.assertEqual(g.players,before);self.assertEqual(g.rng.getstate(),state)
        g.transact(1,answer)

    def test_d2_legal_search_is_untouched(self):
        g,bot,view,action=self.deck_fixture();action['result']='D7'
        self.assertIs(legacy_legal_choice(SimpleNamespace(game=g),bot,view,action),action);bot.candidates.assert_not_called()

    def test_d2_without_search_results_can_use_legal_hand_mode(self):
        g,bot,view,action=self.deck_fixture();unit=put(g,1,'D6');put(g,1,'D7','grave')
        hand=dict(type='play',card=action['card'],mode='hand',materials=[unit]);bot.candidates.return_value.append(hand)
        answer=legacy_legal_choice(SimpleNamespace(game=g),bot,g.snapshot(1),action)
        self.assertEqual(answer,hand);g.transact(1,answer)

    def test_d2_exhausted_search_and_full_field_never_force_activation(self):
        g,bot,view,action=self.deck_fixture();put(g,1,'D6','grave');put(g,1,'D7','grave')
        self.assertEqual(legacy_legal_choice(SimpleNamespace(game=g),bot,g.snapshot(1),action),dict(type='end'))
        g,bot,view,action=self.deck_fixture();action['result']='D7'
        for code in ('H6','H7','H8'):put(g,1,code,'front')
        self.assertEqual(legacy_legal_choice(SimpleNamespace(game=g),bot,g.snapshot(1),action),dict(type='end'))

    def test_d2_legality_does_not_probe_opponent_hidden_cards(self):
        g,bot,view,action=self.deck_fixture();first=legacy_legal_choice(SimpleNamespace(game=g),bot,view,action)
        for code in ('D6','D7','D8'):put(g,0,code,'hand')
        second=legacy_legal_choice(SimpleNamespace(game=g),bot,g.snapshot(1),action);self.assertEqual(first,second)

    def test_external_failure_trace_keeps_rejected_original_action(self):
        import gzip
        from rl_duel.network import PolicyValue
        from rl_duel.checkpoint import save
        from rl_duel.environment import DuelEnv
        from rl_duel.rollout import episode
        g,bot,view,action=self.deck_fixture();env=DuelEnv(seed=29,seat=0,game=g)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);save(root/'policy.pt',PolicyValue())
            with patch('rl_duel.rollout.DuelEnv',return_value=env),patch('rl_duel.rollout.legacy_action',return_value=action):
                result=episode(dict(seed=29,seat=0,hp=10,mode='baseline',checkpoint=str(root/'policy.pt'),trace_path=str(root/'trace.gz')))['result']
            self.assertTrue(result['error'].startswith('baseline_rejected_action:'))
            trace=json.loads(gzip.decompress((root/'trace.gz').read_bytes()))
            self.assertEqual(trace['commands'][-1]['type'],'rejected');self.assertEqual(trace['commands'][-1]['action'],action)

    def fixture(self):
        g=game();dq=put(g,1,'DQ','back',ready=True);sac=put(g,1,'H8','front');put(g,1,'C10','grave')
        action=dict(type='play',card=dq,target=sac,result='C10')
        candidates=[dict(action,result=code) for code in ('C10','C9','D9')]
        bot=SimpleNamespace(player=1,memory={},candidates=Mock(return_value=candidates),assess=lambda v,a:(10 if a['result']=='D9' else 5,'frozen ranking'))
        view=g.snapshot(1);view['stack']=[dict(kind='entered',actor=0)]
        return g,bot,view,action

    def test_missing_search_result_uses_original_highest_ranked_legal_candidate(self):
        g,bot,view,action=self.fixture();before=copy.deepcopy(g.players)
        answer=legacy_legal_choice(SimpleNamespace(game=g),bot,view,action)
        self.assertEqual(answer['result'],'D9');self.assertEqual(g.players,before);self.assertEqual(action['result'],'C10')
        self.assertEqual(len(bot.memory['legality_repairs']),1)

    def test_legal_original_choice_is_untouched(self):
        g,bot,view,action=self.fixture();action['result']='C9'
        self.assertIs(legacy_legal_choice(SimpleNamespace(game=g),bot,view,action),action);bot.candidates.assert_not_called()

    def test_no_search_target_cannot_force_an_illegal_activation(self):
        g,bot,view,action=self.fixture()
        for code in ('C9','D9'):put(g,1,code,'grave')
        self.assertEqual(legacy_legal_choice(SimpleNamespace(game=g),bot,view,action),dict(type='pass'))

    def test_opponent_hidden_cards_do_not_select_a_different_response(self):
        g,bot,view,action=self.fixture();first=legacy_legal_choice(SimpleNamespace(game=g),bot,view,action)
        for code in ('C9','C10','D9'):put(g,0,code,'hand')
        second=legacy_legal_choice(SimpleNamespace(game=g),bot,view,action);self.assertEqual(first,second)


class Guardian(unittest.TestCase):
    def fixture(self,directory):
        root=Path(directory);run=root/'ai_lab/neural/test';auto=run/'automation';auto.mkdir(parents=True)
        (run/'latest.pt').write_bytes(b'preserved model');write(run/'status.json',dict(updates=130,current_hp=10,weight_hash='unchanged'))
        report=auto/'report.json';write(report,dict(problems=['error']))
        write(auto/'latest.json',dict(report=str(report)));write(auto/'state.json',dict(status='needs_review',cycle=1))
        write(auto/'guardian/config.json',dict(enabled=True,codex='not-called',thread='same-thread',skill='skill'))
        return root,run,auto,report

    def test_same_incident_is_queued_once_and_manual_stop_sends_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,auto,report=self.fixture(directory)
            with patch.object(guardian,'ROOT',root),patch.object(guardian,'notify',return_value='queued') as notification:
                watch(run,once=True);watch(run,once=True);self.assertEqual(notification.call_count,1)
                (run/'stop.request').touch();watch(run,once=True);self.assertEqual(notification.call_count,1)
            self.assertEqual(read(auto/'guardian/state.json')['status'],'stopped')

    def test_transport_failures_are_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,auto,report=self.fixture(directory)
            with patch.object(guardian,'ROOT',root),patch.object(guardian,'notify',side_effect=RuntimeError('offline')) as notification:
                for _ in range(5):watch(run,once=True)
                self.assertEqual(notification.call_count,3)
            self.assertEqual(read(auto/'guardian/state.json')['status'],'notification_failed')

    def test_needs_user_prevents_more_notifications(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,auto,report=self.fixture(directory);write(auto/'guardian/state.json',dict(status='needs_user'))
            with patch.object(guardian,'ROOT',root),patch.object(guardian,'notify') as notification:watch(run,once=True);notification.assert_not_called()

    def test_repair_ack_is_bound_to_evidence_source_model_and_failed_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,auto,report=self.fixture(directory);evidence=run/'evidence.json'
            proof=dict(root_cause='reproduced',changes=['fixed'],checks=[dict(command='test',exit_code=0,result='passed')],reproduction=dict(passed=True))
            write(evidence,proof)
            with patch.object(guardian,'ROOT',root),patch.object(guardian,'code_hashes',return_value={'source':'version1'}):
                resolve(run,evidence);self.assertTrue(recovery_valid(run,report))
                (run/'latest.pt').write_bytes(b'different model');self.assertFalse(recovery_valid(run,report))
                (run/'latest.pt').write_bytes(b'preserved model');write(report,dict(problems=['different error']));self.assertFalse(recovery_valid(run,report))

    def test_failed_test_evidence_cannot_unlock_a_stopped_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,auto,report=self.fixture(directory);evidence=run/'evidence.json'
            write(evidence,dict(root_cause='x',changes=['x'],checks=[dict(command='test',exit_code=1,result='failed')],reproduction=dict(passed=True)))
            with patch.object(guardian,'ROOT',root):
                with self.assertRaises(ValueError):resolve(run,evidence)
            self.assertFalse((auto/'recovery.json').exists())


if __name__=='__main__':unittest.main()
