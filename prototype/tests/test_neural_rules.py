import importlib.util
import os
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional RL environment needs requirements-rl.txt')
from rl_duel import cpu, rules
from rl_duel.checkpoint import engine_hashes


class CpuSchedule(unittest.TestCase):
    def test_weekday_evenings_until_two_use_half(self):
        # 2026-11-02 is a Monday.
        cases={datetime(2026,11,2,17,59):1.,datetime(2026,11,2,18,0):.5,datetime(2026,11,3,1,59):.5,datetime(2026,11,3,2,0):1.,
               datetime(2026,11,7,1,0):.5,datetime(2026,11,7,18,0):1.,datetime(2026,11,8,23,0):1.,datetime(2026,11,9,1,0):1.}
        for now,expected in cases.items():self.assertEqual(cpu.share(now),expected,now)

    def test_budget_is_split_between_running_experiments(self):
        evening=datetime(2026,11,2,19,0);day=datetime(2026,11,2,10,0)
        self.assertEqual(cpu.workers(running=2,now=evening,cores=20),5)
        self.assertEqual(cpu.workers(running=2,now=day,cores=20),10)
        self.assertEqual(cpu.workers(running=40,now=evening,cores=20),1)

    def test_a_pool_shrinks_when_commit_runs_low_and_keeps_its_size_otherwise(self):
        from rl_duel import training
        made=[]
        class Fake:
            def __init__(self,max_workers,mp_context):made.append(max_workers)
            def shutdown(self,wait):pass
        pools=training.Pools()
        with patch.object(training,'ProcessPoolExecutor',Fake),patch.object(cpu,'commit_free_gb',return_value=30.):
            pools.get(10);pools.get(10)
        with patch.object(training,'ProcessPoolExecutor',Fake),patch.object(cpu,'commit_free_gb',return_value=1.):
            pools.get(10)  # 4 GB wanted free, 1 GB left: give back two workers
        self.assertEqual(made,[10,8]);self.assertEqual(pools.size,8)

    def test_extra_workers_stop_before_the_machine_runs_out_of_memory(self):
        with patch.object(cpu,'commit_free_gb',return_value=20.):self.assertEqual(cpu.affordable_workers(),8)  # (20-8)/1.5
        with patch.object(cpu,'commit_free_gb',return_value=3.):self.assertEqual(cpu.affordable_workers(),0)
        with patch.object(cpu,'commit_free_gb',return_value=None):self.assertGreater(cpu.affordable_workers(),100)
        self.assertIsNotNone(cpu.commit_free_gb()) if os.name=='nt' else None


class RulesSnapshot(unittest.TestCase):
    def setUp(self):
        self.live=Path(tempfile.mkdtemp());self.run=Path(tempfile.mkdtemp());self.root=rules.ROOT;rules.ROOT=self.live
        for name in rules.RULES_FILES:(self.live/name).write_text(f'# {name}\n',encoding='utf-8')
        (self.live/'runtime_paths.py').write_text("APP_VERSION='v1.9.2'\n",encoding='utf-8')
        self.environment=os.environ.get(rules.ENVIRONMENT)

    def tearDown(self):
        rules.ROOT=self.root
        if self.environment is None:os.environ.pop(rules.ENVIRONMENT,None)
        else:os.environ[rules.ENVIRONMENT]=self.environment

    def test_live_update_is_detected_and_copied_with_version_label(self):
        first=rules.snapshot(self.run);self.assertFalse(rules.changed(first))
        self.assertEqual(rules.snapshot(self.run)['directory'],first['directory'])
        (self.live/'cards.py').write_text('# changed\n',encoding='utf-8');(self.live/'runtime_paths.py').write_text("APP_VERSION='v1.9.3'\n",encoding='utf-8')
        self.assertTrue(rules.changed(first))
        second=rules.snapshot(self.run);self.assertNotEqual(second['directory'],first['directory'])
        self.assertEqual((Path(first['directory'])/'cards.py').read_text(encoding='utf-8'),'# cards.py\n')
        self.assertEqual(rules.label(first,second),'v1.9.2 → v1.9.3')

    def test_fingerprints_follow_the_active_copy(self):
        first=rules.snapshot(self.run);rules.activate(first)
        self.assertEqual(engine_hashes()['cards.py'],first['hashes']['cards.py'])
        (self.live/'cards.py').write_text('# changed\n',encoding='utf-8')
        self.assertEqual(engine_hashes()['cards.py'],first['hashes']['cards.py'])


if __name__=='__main__':unittest.main()
