"""The new evaluation switches must not weaken budgets or retain training rows."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO),str(SIM/'build_eval_gpu')]
import xz_engine
from cpp_eval_client import CppEvaluationClient


class EvalControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.knowledge=json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'))

    def test_virtual_clock_remains_default_and_invalid_clock_is_rejected(self):
        runner=xz_engine.Runner(1);runner.set_hell(self.knowledge,.5,.00089)
        with self.assertRaises(ValueError):runner.set_hell(self.knowledge,4,.00089,'faster')

    def test_cancellation_returns_an_unfinished_game_without_rows(self):
        runner=xz_engine.Runner(1);runner.record_rows=False;runner.set_hell(self.knowledge,4,.00089,'wall')
        runner.cancel();runner.start([8970000201],[8],[1],[False],0.,4000,[True])
        if runner.active():
            n=len(runner.batch()['counts']);runner.act([0]*n,[0.]*n,[0.]*n)
        game=runner.collect()[0]
        self.assertTrue(game['result']['unfinished']);self.assertEqual(game['result']['error'],'stop_requested')
        for seat in game['seats'].values():self.assertEqual(len(seat['choices']),0)

    def test_result_identity_cannot_be_swapped(self):
        from rl_duel.guardian import write
        with tempfile.TemporaryDirectory() as tmp:
            c=CppEvaluationClient(tmp);c.folder=Path(tmp);c.label='validation-test'
            c.process=type('Process',(),{'poll':lambda self:None})()
            write(c.folder/'job.json',dict(cases=[dict(seed=1,seat=0)],stop_files=[]))
            write(c.folder/'result-000.json',dict(seed=2,learner_seat=0))
            with self.assertRaisesRegex(RuntimeError,'identity changed'):c.poll()


if __name__=='__main__':unittest.main()
