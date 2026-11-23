import gc
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import weakref
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pilot_resources import ResourceGuard,MIN_RAM_GIB,CHECK_SECONDS,GPU_FRACTION


class ResourceProtection(unittest.TestCase):
    def test_threshold_uses_raw_bytes_and_does_not_touch_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);pilot=root/'pilot';pilot.mkdir();main=root/'main.json';main.write_text('unchanged')
            guard=ResourceGuard(pilot,measure=lambda:8*2**30)
            guard.sample();self.assertFalse(guard.pause.is_set())
            guard.measure=lambda:8*2**30-1
            guard.sample();self.assertTrue(guard.pause.is_set())
            marker=json.loads((pilot/'resource-pause.json').read_text())
            self.assertEqual(marker['reason'],'low_ram');self.assertEqual(main.read_text(),'unchanged')
            guard.request('vram_oom','later');self.assertEqual(json.loads((pilot/'resource-pause.json').read_text())['reason'],'low_ram')

    def test_sampler_runs_repeatedly_and_monitor_failure_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            def measure():
                calls.append(1)
                if len(calls)>=3:raise OSError('monitor unavailable')
                return 20*2**30
            guard=ResourceGuard(tmp,measure=measure,interval=.01).start()
            self.assertTrue(guard.pause.wait(2));guard.stop()
            self.assertGreaterEqual(len(calls),3)
            self.assertEqual(json.loads((Path(tmp)/'resource-pause.json').read_text())['reason'],'monitor_error')
            self.assertFalse(guard.thread.is_alive())
        self.assertEqual((MIN_RAM_GIB,CHECK_SECONDS,GPU_FRACTION),(8.,10.,.35))

    def test_default_live_sampler_reports_one_resident_arm(self):
        with tempfile.TemporaryDirectory() as tmp:
            cuda=SimpleNamespace(is_initialized=lambda:True,memory_allocated=lambda:256*2**20,memory_reserved=lambda:512*2**20)
            guard=ResourceGuard(tmp,cuda,measure=lambda:20*2**30)
            row=guard.set_arm('A','training')
            self.assertEqual(row['resident_arm'],'A');self.assertTrue(row['serial_arms'])
            self.assertEqual(row['cuda_reserved_mib'],512)
            guard.set_arm(None,'released')
            self.assertIsNone(json.loads((Path(tmp)/'resources.json').read_text())['resident_arm'])


class SerialTraining(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import midgame_ppo
        cls.pilot=midgame_ppo

    def test_model_is_released_before_loading_next_arm(self):
        p=self.pilot;references=[];shutdowns=[];maximum=[]
        class Trainer:
            def __init__(self,args):
                maximum.append(sum(ref() is not None for ref in references)+1)
                references.append(weakref.ref(self))
                self.progress={'human_learning':{'completed_updates':18}}
                self.stepper=SimpleNamespace(shutdown=lambda wait:shutdowns.append(wait))
        def train(trainer,plan,arm,done,pool,folder):return {'arm':arm,'round':done+1}
        guard=SimpleNamespace(set_arm=lambda *args:None)
        plan={'source_recipe':{},'arms':{'A':{'name':'A'},'B':{'name':'B'}}}
        with patch.object(p,'check_stop'),patch.object(p.yt,'Trainer',Trainer),patch.object(p,'trainer_arguments',lambda *args:None),\
             patch.object(p,'verify_loaded_arm',lambda *args:None),patch.object(p,'train_step',train),patch.object(p,'release_cuda',gc.collect):
            for arm in ('A','B'):
                self.assertEqual(p.execute_one_arm(Path('.'),plan,arm,18,None,guard)['round'],19)
                self.assertFalse(any(ref() is not None for ref in references))
        self.assertEqual(max(maximum),1);self.assertEqual(shutdowns,[True,True])

    def test_resource_pause_keeps_checkpoint_and_user_stop_has_priority(self):
        p=self.pilot
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);main=root/'main';main.mkdir();pilot=root/'pilot';pilot.mkdir();plan={'source_run':str(main)}
            checkpoint=pilot/'latest.pt';checkpoint.write_bytes(b'last committed checkpoint')
            p.write_json(main/'status.json',{'status':'training'})
            p.write_json(pilot/'config.json',{'enabled':True,'notify_errors':False})
            guard=ResourceGuard(pilot,measure=lambda:7*2**30);guard.sample()
            with self.assertRaises(p.ResourcePaused):p.check_stop(pilot,plan)
            (main/'pause.request').touch()
            with self.assertRaises(p.UserPaused) as stopped:p.check_stop(pilot,plan)
            self.assertNotIsInstance(stopped.exception,p.ResourcePaused)
            status={};p.resource_pause(pilot,status,'low_ram')
            self.assertFalse(p.read(pilot/'config.json')['enabled']);self.assertFalse(p.read(pilot/'config.json')['notify_errors'])
            self.assertEqual(status['status'],'paused_low_memory');self.assertEqual(checkpoint.read_bytes(),b'last committed checkpoint')

    def test_injected_cuda_oom_disables_only_trial_and_keeps_committed_checkpoint(self):
        p=self.pilot
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);main=folder/'main';main.mkdir();pool=folder/'pool';pool.mkdir()
            p.write_json(main/'status.json',{'status':'training','updates':7000});main_before=(main/'status.json').read_bytes()
            p.write_json(pool/'manifest.json',{'test':True})
            plan=dict(protocol=p.PROTOCOL,pool=str(pool),pool_sha256=p.digest(pool/'manifest.json'),source_run=str(main),hp=8,
                source_update=6276,share=.1,updates=19)
            p.write_json(folder/'plan.json',plan);p.write_json(folder/'config.json',dict(enabled=True,notify_errors=False))
            checkpoint=folder/'latest.pt';checkpoint.write_bytes(b'committed-18')
            with patch.object(p,'MidgamePool',lambda *args:object()),patch.object(p,'lower_priority'),\
                 patch.object(p,'completed_updates',return_value={'A':18,'B':18}),\
                 patch.object(p,'ResourceGuard',lambda folder,cuda:ResourceGuard(folder,measure=lambda:20*2**30)),\
                 patch.object(p,'execute_one_arm',side_effect=p.torch.cuda.OutOfMemoryError('injected trial OOM')):
                p.run(folder)
            self.assertEqual(p.read(folder/'status.json')['status'],'paused_vram')
            self.assertFalse(p.read(folder/'config.json')['enabled'])
            self.assertEqual(p.read(folder/'resource-pause.json')['reason'],'vram_oom')
            self.assertEqual(checkpoint.read_bytes(),b'committed-18');self.assertEqual((main/'status.json').read_bytes(),main_before)
            self.assertIsNone(p.RESOURCE_GUARD)


if __name__=='__main__':unittest.main()
