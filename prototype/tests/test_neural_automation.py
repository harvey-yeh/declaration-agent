import copy
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional automation tests need an RL environment')
import torch
from rl_duel.analysis import DEFAULT_MIX,configuration,validate_configuration,propose,build_report,write_report,classify_validations,trace_selection
from rl_duel.automation import training_command,automate
from rl_duel.checkpoint import optimizer_hash,write_json
from rl_duel.network import PolicyValue
from rl_duel.ppo import PPO
from rl_duel.training import apply_hyperparameters


def config():return dict(learning_rate=3e-4,entropy_coefficient=.01,opponent_weights=dict(DEFAULT_MIX))


def metrics(kl=.01,clip=.1,count=10):
    return [dict(metrics=dict(approx_kl=kl,clip_fraction=clip)) for _ in range(count)]


class Analysis(unittest.TestCase):
    def test_high_kl_reduces_lr_with_one_bounded_change(self):
        original=config();after,changes,_=propose(original,metrics(.04),{'by_mode':{}},[])
        self.assertAlmostEqual(after['learning_rate'],.00021);self.assertEqual(len(changes),1);self.assertEqual(original,config())
        original['learning_rate']=5e-5
        after,_,_=propose(original,metrics(.04),{'by_mode':{}},[]);self.assertEqual(after['learning_rate'],5e-5)

    def test_too_few_samples_do_not_trigger_tuning(self):
        after,changes,_=propose(config(),metrics(.2,count=4),{'by_mode':{}},[])
        self.assertEqual(after,config());self.assertEqual(changes,[])

    def test_poor_clean_development_validation_adds_fresh_full_budget_old_hell_games(self):
        validation=dict(formal_budget=True,hp=10,summary=dict(errors=0,unfinished=0,win_rate=.25))
        after,changes,_=propose(config(),metrics(),{'by_mode':{}},[validation,validation])
        self.assertAlmostEqual(after['opponent_weights']['baseline'],.1)
        self.assertAlmostEqual(after['opponent_weights']['self'],.4)
        self.assertEqual(len(changes),1)
        command=training_command(Path('experiment'),{},after,10,'cuda')
        self.assertEqual(command[command.index('--baseline-budget')+1],'4')
        self.assertEqual(command[command.index('--eval-seeds')+1],'24')
        self.assertIn('--evaluate-at-end',command);self.assertIn('--preserve-stop-request',command)

    def test_no_promotion_for_different_hp_or_accelerated_validation(self):
        a=dict(formal_budget=False,hp=10,summary=dict(errors=0,unfinished=0,win_rate=.1))
        b=dict(a,formal_budget=True,hp=8)
        after,changes,_=propose(config(),metrics(),{'by_mode':{}},[a,b])
        self.assertEqual(after,config());self.assertEqual(changes,[])

    def test_opponent_weight_order_is_semantic_and_not_json_insertion_order(self):
        item=config();item['opponent_weights']=dict(reversed(list(item['opponent_weights'].items())))
        command=training_command(Path('experiment'),{},item,10,'cuda');index=command.index('--opponent-weights')
        self.assertEqual(command[index+1:index+5],['0.5','0.25','0.25','0.0'])

    def test_weak_opponent_requires_enough_games_and_preserves_self_play_floor(self):
        item=config();item['opponent_weights']=dict(self=.25,teacher=.5,historical=.25,baseline=0.)
        after,changes,_=propose(item,metrics(),dict(by_mode={'teacher':dict(games=20,wins=0,errors=0,unfinished=0)}),[])
        self.assertEqual(after,item);self.assertEqual(changes,[])
        with self.assertRaises(ValueError):validate_configuration(dict(config(),learning_rate=1.))
        with self.assertRaises(ValueError):validate_configuration(dict(config(),reward=5))

    def test_configuration_restores_saved_training_parameters(self):
        saved=dict(config(),learning_rate=.00015)
        self.assertEqual(configuration({},dict(training_hyperparameters=saved)),saved)

    def test_committed_traces_exclude_old_interrupted_attempts(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory);paths=[]
            for session in (2,10):
                folder=run/'games'/f'session-{session}';folder.mkdir(parents=True)
                path=folder/f'u000001-s{session}.json.gz';path.touch();paths.append(path)
            record=dict(update=1)
            (run/'metrics.jsonl').write_text(json.dumps(record)+'\n',encoding='utf-8')
            selected,ignored=trace_selection(run,0,1)
            self.assertEqual(selected,[paths[1]]);self.assertEqual(ignored,1)
            record['game_traces']=[str(paths[0].relative_to(run))]
            (run/'metrics.jsonl').write_text(json.dumps(record)+'\n',encoding='utf-8')
            selected,ignored=trace_selection(run,0,1);self.assertEqual(selected,[paths[0]]);self.assertEqual(ignored,1)

    def test_cancellation_is_classified_but_genuine_errors_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory);record=dict(update=10,seed_start=123,weight_hash='x',summary=dict(errors=2,unfinished=2))
            write_json(run/'validation-0000.json',dict(record,games=[dict(error='stop_requested'),dict(error='baseline_rejected_action')]))
            item=classify_validations(run,[record])[0]
            self.assertTrue(item['interrupted']);self.assertEqual(item['quality_errors'],1)
            self.assertNotIn('interrupted',record)

    def test_missing_trace_or_validation_error_blocks_adjustments(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory)
            validation=dict(update=1,hp=10,formal_budget=True,summary=dict(errors=1,unfinished=1,win_rate=.5))
            write_json(run/'status.json',dict(updates=1,current_hp=10,certified=False,validations=[validation]))
            metric=dict(update=1,hp=10,metrics=dict(samples=3,approx_kl=.04),summary=dict(games=1,errors=0))
            (run/'metrics.jsonl').write_text(json.dumps(metric)+'\n',encoding='utf-8')
            report=build_report(run,0,1,config())
            self.assertFalse(report['can_continue']);self.assertEqual(report['changes'],[])
            self.assertIn('訓練對局檔案數與批次紀錄不符',report['problems'])
            self.assertIn('獨立驗證對局有錯誤',report['problems'])

    def test_sealed_holdout_does_not_tune_parameters(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory);write_json(run/'status.json',dict(updates=0,current_hp=10,certified=False,validations=[],holdout=dict(summary=dict(win_rate=0))))
            report=build_report(run,0,0,config())
            self.assertFalse(report['holdout_used_for_tuning']);self.assertEqual(report['changes'],[])

    def test_nonfinite_diagnostic_stops_and_still_writes_standard_json(self):
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory);write_json(run/'status.json',dict(updates=1,current_hp=10,certified=False,validations=[]))
            row=dict(update=1,metrics=dict(samples=0,approx_kl=float('nan')),summary=dict(games=0,errors=0))
            (run/'metrics.jsonl').write_text(json.dumps(row)+'\n',encoding='utf-8')
            report=build_report(run,0,1,config());self.assertFalse(report['can_continue'])
            self.assertEqual(report['invalid_metrics'][0]['value'],'nan');write_report(run/'report',report)
            raw=(run/'report/report.json').read_text(encoding='utf-8')
            json.loads(raw,parse_constant=lambda value:self.fail('Nonstandard JSON: '+value))

    def test_tuning_lr_keeps_adam_moments_and_steps(self):
        torch.set_num_threads(1);model=PolicyValue(8);trainer=PPO(model)
        sum(p.sum() for p in model.parameters()).backward();trainer.optimizer.step()
        before=copy.deepcopy(trainer.optimizer.state_dict()['state'])
        args=SimpleNamespace(learning_rate=.00015,entropy_coefficient=None,opponent_weights=None)
        progress={};apply_hyperparameters(args,trainer,progress)
        self.assertEqual(trainer.optimizer.param_groups[0]['lr'],.00015)
        after=trainer.optimizer.state_dict()['state']
        for key in before:
            for field in before[key]:torch.testing.assert_close(before[key][field],after[key][field],atol=0,rtol=0)


class Controller(unittest.TestCase):
    def prepare(self,directory):
        root=Path(directory);run=root/'ai_lab/neural/example';run.mkdir(parents=True);(run/'latest.pt').touch()
        write_json(run/'status.json',dict(updates=0,current_hp=10,certified=False,validations=[]))
        write_json(run/'settings.json',{})
        args=SimpleNamespace(run=run,diagnostic=False,cycles=2,updates_per_cycle=10,device='cpu',allow_runtime_migration=False)
        return root,run,args

    def test_failed_child_writes_report_and_does_not_start_next_cycle(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,args=self.prepare(directory)
            with patch('rl_duel.automation.ROOT',root),patch('rl_duel.automation.source_manifest',return_value={}),patch('rl_duel.automation.subprocess.Popen') as child:
                child.return_value.wait.return_value=2;child.return_value.pid=123;automate(args)
                self.assertEqual(child.call_count,1)
            state=json.loads((run/'automation/state.json').read_text(encoding='utf-8'));self.assertEqual(state['status'],'needs_review')
            report=json.loads((run/'automation/cycles/000001/report.json').read_text(encoding='utf-8'))
            self.assertEqual(report['outcome'],'training_error');self.assertFalse(report['can_continue']);self.assertEqual(report['returncode'],2)

    def test_manual_stop_is_not_cleared_between_cycles(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,args=self.prepare(directory)
            def stop():
                (run/'stop.request').touch();(run/'automation/stop.request').touch();return 0
            with patch('rl_duel.automation.ROOT',root),patch('rl_duel.automation.source_manifest',return_value={}),patch('rl_duel.automation.subprocess.Popen') as child:
                child.return_value.wait.side_effect=stop;child.return_value.pid=123;automate(args)
                self.assertEqual(child.call_count,1)
            state=json.loads((run/'automation/state.json').read_text(encoding='utf-8'));self.assertEqual(state['status'],'stopped')
            self.assertTrue((run/'stop.request').exists());self.assertTrue((run/'automation/latest.md').exists())

    def test_source_change_blocks_unreviewed_next_cycle(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,args=self.prepare(directory)
            with patch('rl_duel.automation.ROOT',root),patch('rl_duel.automation.source_manifest',side_effect=[{'source':'old'},{'source':'new'}]),patch('rl_duel.automation.subprocess.Popen') as child:
                with self.assertRaises(RuntimeError):automate(args)
                child.assert_not_called()
            self.assertTrue((run/'automation/controller-error.md').exists())

    def test_incomplete_cycle_is_reported_before_resuming(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,args=self.prepare(directory);folder=run/'automation/cycles/000001';folder.mkdir(parents=True)
            write_json(folder/'plan.json',dict(cycle=1,start_update=0,planned_updates=10,configuration=config(),source_manifest={}))
            write_json(run/'automation/state.json',dict(active_cycle='000001'))
            with patch('rl_duel.automation.ROOT',root),patch('rl_duel.automation.source_manifest',return_value={}),patch('rl_duel.automation.subprocess.Popen') as child:
                child.return_value.wait.return_value=2;child.return_value.pid=123;automate(args)
            recovered=json.loads((folder/'report.json').read_text(encoding='utf-8'))
            self.assertEqual(recovered['outcome'],'recovered_after_interruption')
            self.assertTrue((run/'automation/cycles/000002/report.json').exists())

    def test_production_never_uses_a_weakened_opponent_or_tiny_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,args=self.prepare(directory)
            for settings in (dict(baseline_budget=.02),dict(eval_seeds=1)):
                write_json(run/'settings.json',settings)
                with patch('rl_duel.automation.ROOT',root),patch('rl_duel.automation.subprocess.Popen') as child:
                    with self.assertRaises(ValueError):automate(args)
                    child.assert_not_called()

    def test_legacy_cancelled_validation_is_rechecked_and_can_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root,run,args=self.prepare(directory);folder=run/'automation/cycles/000001';folder.mkdir(parents=True)
            record=dict(update=1,hp=10,seed_start=123,weight_hash='x',formal_budget=True,
                        summary=dict(games=2,wins=0,errors=1,unfinished=1,win_rate=0.,wilson95=[0.,.5]))
            write_json(run/'status.json',dict(updates=1,current_hp=10,certified=False,validations=[record]))
            write_json(run/'validation-0000.json',dict(record,games=[dict(error='stop_requested'),dict(error=None)]))
            row=dict(update=1,metrics=dict(samples=0,approx_kl=.01),summary=dict(games=0,errors=0))
            (run/'metrics.jsonl').write_text(json.dumps(row)+'\n',encoding='utf-8')
            old=dict(cycle=1,start_update=0,end_update=1,configuration=config(),next_configuration=config(),
                     outcome='stopped',problems=['獨立驗證對局有錯誤'],changes=[],can_continue=False)
            write_json(folder/'report.json',old);write_json(run/'automation/latest.json',dict(report=str(folder/'report.json')))
            with patch('rl_duel.automation.ROOT',root),patch('rl_duel.automation.source_manifest',return_value={}),patch('rl_duel.automation.subprocess.Popen') as child:
                child.return_value.wait.return_value=2;child.return_value.pid=123;automate(args)
                self.assertEqual(child.call_count,1)
            self.assertEqual(json.loads((folder/'report.json').read_text(encoding='utf-8')),old)
            review=next((run/'automation/resume-reviews').glob('*/report.json'))
            self.assertEqual(json.loads(review.read_text(encoding='utf-8'))['problems'],[])


if __name__=='__main__':unittest.main()
