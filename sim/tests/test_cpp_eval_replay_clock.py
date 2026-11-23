"""A replay must use the C++ logical rule clock and still reject real corruption."""
import copy
import json
import os
from pathlib import Path
import sys
import types
import tempfile
import unittest
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO)]
from cpp_eval_worker import analyze_trace,_analyze_trace,analyze_record
from rl_duel.environment import Game
engine=sys.modules[Game.__module__]


class Backwards:
    def __init__(self,target):self.target=target
    def time(self):
        caller=sys._getframe(1);game=caller.f_locals.get('self')
        return 99. if caller.f_code.co_name=='timer' and getattr(game,'stack',None) and game.stack[-1]['id']==self.target else 100.


class ReplayClock(unittest.TestCase):
    def setUp(self):
        self.fixture=json.loads((SIM/'tests/fixtures/evaluation-rule-clock.json').read_text(encoding='utf-8'))
        self.original=engine.time;self.addCleanup(setattr,engine,'time',self.original)

    def test_original_analyzer_reproduces_exact_prompt_error_when_wall_time_moves_backwards(self):
        engine.time=Backwards(self.fixture['clock_target'])
        with self.assertRaisesRegex(ValueError,'目前沒有你的選擇事項'):
            _analyze_trace(self.fixture['game'],self.fixture['case'])

    def test_fixed_analyzer_matches_logical_reference_and_restores_module_clock(self):
        engine.time=types.SimpleNamespace(time=lambda:0.)
        expected=_analyze_trace(self.fixture['game'],self.fixture['case'])
        bad=Backwards(self.fixture['clock_target']);engine.time=bad
        self.assertEqual(analyze_trace(self.fixture['game'],self.fixture['case']),expected)
        self.assertIs(engine.time,bad)

    def test_real_invalid_command_still_fails_and_restores_clock(self):
        game=copy.deepcopy(self.fixture['game'])
        game['trace'].insert(0,dict(type='action',actor=0,action=dict(type='choose',prompt='not-real',values=[])))
        with self.assertRaises(ValueError):analyze_trace(game,self.fixture['case'])
        self.assertIs(engine.time,self.original)

    def test_terminal_outcome_mismatch_is_not_ignored(self):
        game=copy.deepcopy(self.fixture['game']);game['final_state']['winner']='invalid'
        with self.assertRaisesRegex(RuntimeError,'terminal result mismatch'):analyze_trace(game,self.fixture['case'])

    def test_analysis_failure_retains_commands_and_case_without_accepting_result(self):
        game=copy.deepcopy(self.fixture['game']);game['final_state']['winner']='invalid'
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError,'Analysis replay failed: seed=') as raised:
                analyze_record(game,self.fixture['case'],Path(tmp),7)
            saved=json.loads((Path(tmp)/'analysis-failure-007.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['case'],self.fixture['case'])
            self.assertEqual(saved['game']['trace'],game['trace'])
            self.assertIn('terminal result mismatch',saved['traceback'])
            self.assertIsInstance(raised.exception.__cause__,RuntimeError)
            self.assertFalse(list(Path(tmp).glob('result-*.json')))


if __name__=='__main__':unittest.main()
