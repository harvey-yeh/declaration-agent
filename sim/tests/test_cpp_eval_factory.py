import sys
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
SIM=Path(__file__).resolve().parents[1];sys.path[:0]=[str(SIM),str(SIM.parent/'prototype')]
from ygo_trainer import Trainer
from cpp_eval_client import PROTOCOL,LEGACY_PROTOCOL


class Factory(unittest.TestCase):
    def make(self,folder,cpp=True):
        t=Trainer.__new__(Trainer);t.out=Path(folder);(t.out/'checkpoints').mkdir(exist_ok=True)
        (t.out/'checkpoints/ema-000042.pt').touch();t.ema=object();t.pending_eval=None;t.hours=None
        t.args=SimpleNamespace(eval_seeds=48,no_eval_before_close=90)
        t.progress=dict(updates=42,current_hp=8,evaluation_count=7)
        t.target=dict(holdout_seed_count=40,new_start_hp=5)
        t.workers=None;t.cpp_evaluator=SimpleNamespace(folder=t.out,submit=lambda label,cases,metadata:self.calls.append((label,cases,metadata))) if cpp else None
        if not cpp:t.workers=SimpleNamespace(submit_evaluation=lambda label,case:self.legacy.append((label,case)))
        return t

    def setUp(self):self.calls=[];self.legacy=[]

    def test_validation_and_ruler_use_identical_cpp_gpu_protocol(self):
        for kind,hp in (('validation',8),('ruler',10)):
            with tempfile.TemporaryDirectory() as tmp:
                t=self.make(tmp);t.start_evaluation(kind);label,cases,meta=self.calls[-1]
                self.assertEqual(len(cases),96);self.assertEqual({c['hp'] for c in cases},{hp})
                self.assertTrue(all(c['evaluation'] and c['inference_device']=='cuda' and c['baseline_budget']==4 for c in cases))
                self.assertEqual(meta['evaluation_protocol'],PROTOCOL)
                self.assertEqual(len({c['seed'] for c in cases}),48);self.assertEqual({c['seat'] for c in cases},{0,1})

    def test_holdout_keeps_80_games_at_5_hp(self):
        with tempfile.TemporaryDirectory() as tmp,patch('ygo_trainer.reserve_holdout',return_value=85000):
            t=self.make(tmp);t.start_evaluation('holdout');cases=self.calls[-1][1]
            self.assertEqual(len(cases),80);self.assertEqual({c['hp'] for c in cases},{5})

    def test_legacy_python_cpu_fallback_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            t=self.make(tmp,False);t.start_evaluation('validation')
            self.assertEqual(len(self.legacy),96);self.assertTrue(all(c['inference_device']=='cpu' and c['baseline_budget']==4 for _,c in self.legacy))
            self.assertEqual(t.pending_eval['evaluation_protocol'],LEGACY_PROTOCOL)


if __name__=='__main__':unittest.main()
