"""Recovery must retain committed losses and reject mismatched exams."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
SIM=Path(__file__).resolve().parents[1];sys.path[:0]=[str(SIM),str(SIM.parent/'prototype')]
from cpp_eval_client import restore_results,PROTOCOL
from rl_duel.guardian import write,read


class Recovery(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.source=Path(self.tmp.name)/'source';self.dest=Path(self.tmp.name)/'dest'
        self.source.mkdir();self.dest.mkdir()
        self.job=dict(protocol=PROTOCOL,cases=[dict(seed=1,seat=0),dict(seed=1,seat=1)],checkpoint_sha256='same',
            rules_dir='rules',build='cpp',clock='wall',budget=4.,device='cuda',verify_cpu=True)
        write(self.source/'job.json',self.job)
        self.record=dict(seed=1,learner_seat=0,evaluation_protocol=PROTOCOL,engine='cpp',inference_device='cuda',
            formal_budget=True,baseline_budget=4.,reaction_budget=1.6,baseline_clock='wall',start_kind='standard_opening',
            win=False,winner=1,unfinished=False,error=None)
        write(self.source/'result-000.json',self.record);write(self.source/'private-trace-000.json',dict(result=self.record,commands=[]))
    def tearDown(self):self.tmp.cleanup()
    def test_committed_loss_is_preserved_byte_for_byte_and_unfinished_case_is_not_invented(self):
        carried=restore_results(self.source,self.dest,self.job)
        self.assertEqual(set(carried),{'0'})
        self.assertEqual((self.dest/'result-000.json').read_bytes(),(self.source/'result-000.json').read_bytes())
        self.assertFalse(read(self.dest/'result-000.json')['win'])
        self.assertFalse((self.dest/'result-001.json').exists())
    def test_changed_model_seed_or_budget_is_rejected(self):
        for key,value in [('checkpoint_sha256','other'),('budget',.5),('cases',[dict(seed=2,seat=0)])]:
            job=copy.deepcopy(self.job);job[key]=value
            with self.subTest(key=key),self.assertRaisesRegex(RuntimeError,'differs'):restore_results(self.source,self.dest,job)
    def test_nonformal_or_incomplete_outcome_is_rejected(self):
        self.record['unfinished']=True;write(self.source/'result-000.json',self.record)
        with self.assertRaisesRegex(RuntimeError,'incomplete'):restore_results(self.source,self.dest,self.job)
    def test_missing_trace_is_rejected(self):
        (self.source/'private-trace-000.json').unlink()
        with self.assertRaisesRegex(RuntimeError,'trace mismatch'):restore_results(self.source,self.dest,self.job)

    def test_trainer_restores_original_exam_instead_of_new_model_or_seed(self):
        from ygo_trainer import Trainer
        job=dict(self.job,metadata=dict(label='validation-0172',kind='validation',number=172,update=8363,hp=8,total=2,checkpoint='old-ema'))
        write(self.source/'job.json',job);calls=[]
        class Client:
            folder=self.dest
            def submit(client,*args,**kwargs):calls.append((args,kwargs))
        t=Trainer.__new__(Trainer);t.pending_eval=None;t.cpp_evaluator=Client()
        t.restore_evaluation(self.source)
        self.assertEqual(t.pending_eval['number'],172)
        self.assertEqual(t.pending_eval['update'],8363)
        self.assertEqual(t.pending_eval['checkpoint'],'old-ema')
        self.assertEqual(calls[0][0][1],self.job['cases'])
        self.assertEqual(calls[0][1]['resume_from'],self.source)


if __name__=='__main__':unittest.main()
