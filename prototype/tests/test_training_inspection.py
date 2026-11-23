import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PATH=Path(__file__).resolve().parents[1]/'tools/training_inspection.py'
spec=importlib.util.spec_from_file_location('training_inspection',PATH)
inspection=importlib.util.module_from_spec(spec);spec.loader.exec_module(inspection)


class Inspections(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.folder=self.root/'inspection';self.run=self.root/'sim/runs/ygo03';self.run.mkdir(parents=True)
        inspection.write(self.root/'prototype/ai_lab/reporting/focus.json',dict(mode='ygo',run=str(self.run)))
        self.status=dict(name='ygo03',status='training',updates=100,games=dict(selfplay=200),samples=2000,current_hp=8,
            completed_stage_hps=[10,9],last_validation=dict(number=7,update=80,hp=8,summary=dict(wins=70,games=96,errors=0,unfinished=0,win_rate=70/96)),
            last_update=dict(batch_seconds=60,rows=1000,metrics=dict(entropy=.2,approx_kl=.01,clip_fraction=.05,value_loss=.2,avoided_mass=.02)))
        inspection.write(self.run/'status.json',self.status)
        (self.root/'宣戰訓練報告.html').write_text('report',encoding='utf-8')
        self.gpu=patch.object(inspection.shutil,'which',return_value=None);self.gpu.start()
        self.lock=patch.object(inspection,'busy',return_value=True);self.lock.start()
    def tearDown(self):self.lock.stop();self.gpu.stop();self.tmp.cleanup()

    def test_main_focus_overrides_old_latest_pointer(self):
        inspection.write(self.root/'prototype/ai_lab/neural/latest-run.json',dict(directory='wrong-experiment'))
        s=inspection.collect(self.root);self.assertEqual(s['run'],str(self.run.resolve()));self.assertFalse(s['warnings'])

    def test_delta_and_no_new_validation_are_not_new_evidence(self):
        first=inspection.collect(self.root);first['at']-=1800;first['updates']=75;first['games']={'selfplay':100}
        s=inspection.collect(self.root,first);self.assertEqual(s['delta']['updates'],25);self.assertEqual(s['delta']['games'],100)
        self.assertFalse(s['delta']['new_validation']);self.assertIn('沒有新正式驗證',inspection.markdown(s))

    def test_changed_run_resets_comparison(self):
        s=inspection.collect(self.root,dict(run='old-run',updates=100000));self.assertIsNone(s['delta'])

    def test_training_errors_and_validation_errors_are_flagged(self):
        self.status['last_update']['cpp_hell_failures']=1;self.status['last_validation']['summary']['errors']=1
        inspection.write(self.run/'status.json',self.status);s=inspection.collect(self.root)
        self.assertTrue(any('cpp_hell_failures' in w for w in s['warnings']));self.assertTrue(any('不得據此晉級' in w for w in s['warnings']))

    def test_manual_stop_is_recorded_without_starting_training(self):
        (self.run/'stop.request').touch()
        with patch.object(inspection.subprocess,'Popen') as popen:
            s=inspection.collect(self.root);self.assertTrue(s['manual_stop']);self.assertIn('不重啟',s['conclusion']);popen.assert_not_called()

    def test_pause_by_user_without_stop_file_is_not_an_orphan(self):
        self.status['status']='paused_by_user';self.status['last_update']=None
        inspection.write(self.run/'status.json',self.status)
        (self.run/'metrics.jsonl').write_text(json.dumps(dict(batch_seconds=35,metrics=dict(entropy=.2)))+'\n',encoding='utf-8')
        with patch.object(inspection,'busy',return_value=False),patch.object(inspection.subprocess,'Popen') as popen:
            s=inspection.collect(self.root)
        self.assertTrue(s['manual_stop']);self.assertFalse(s['warnings']);self.assertIn('暫停',s['conclusion'])
        self.assertEqual(s['recent']['batch_seconds'],35);popen.assert_not_called()

    def test_stopped_by_user_without_stop_file_is_respected(self):
        self.status['status']='stopped_by_user';inspection.write(self.run/'status.json',self.status)
        with patch.object(inspection,'busy',return_value=False):s=inspection.collect(self.root)
        self.assertTrue(s['manual_stop']);self.assertFalse(s['warnings']);self.assertIn('不重啟',s['conclusion'])

    def test_cannot_follow_focus_outside_workspace_runs(self):
        inspection.write(self.root/'prototype/ai_lab/reporting/focus.json',dict(mode='ygo',run=str(self.root/'elsewhere')))
        with self.assertRaises(ValueError):inspection.resolve_run(self.root)

    def test_advice_denominator_counts_only_eligible_decisions(self):
        rows=[dict(guided=dict(cpp=dict(advised_rows=100,chose_avoided=2),hell=dict(advised_rows=50,chose_avoided=1)))]
        (self.run/'metrics.jsonl').write_text(json.dumps(rows[0])+'\n'+ '{incomplete',encoding='utf-8')
        s=inspection.collect(self.root);self.assertEqual(s['recent']['advised'],150);self.assertAlmostEqual(s['recent']['avoided_rate'],.02)

    def test_take_snapshot_keeps_history_and_builds_outer_report(self):
        path,s=inspection.take_snapshot(self.folder,self.root)
        self.assertTrue(path.exists());self.assertEqual(inspection.read(self.folder/'latest.json')['id'],s['id'])
        self.assertTrue((self.root/'文件/維護紀錄/宣戰巡檢回報.html').exists());self.assertTrue(path.with_suffix('.md').exists())

    def test_notification_is_deduplicated_and_previous_ack_required(self):
        path,s=inspection.take_snapshot(self.folder,self.root);config={'thread':'same-thread'}
        with patch.object(inspection,'queue',return_value=dict(queued=True)) as send:
            inspection.notify_once(self.folder,config,path,s);inspection.notify_once(self.folder,config,path,s)
            self.assertEqual(send.call_count,1)
            other=dict(s,id='next-inspection');result=inspection.notify_once(self.folder,config,path,other)
            self.assertFalse(result['queued']);self.assertEqual(send.call_count,1)
            inspection.write(self.folder/'receipts'/(s['id']+'.ack.json'),dict(handled=True))
            inspection.notify_once(self.folder,config,path,other);self.assertEqual(send.call_count,2)

    def test_failed_notification_is_reported_not_claimed_delivered(self):
        path,s=inspection.take_snapshot(self.folder,self.root)
        with patch.object(inspection,'queue',side_effect=RuntimeError('transport unavailable')):
            result=inspection.notify_once(self.folder,{},path,s)
        self.assertFalse(result['queued']);state=inspection.read(self.folder/'state.json');self.assertEqual(state['notification'],'failed')

    def test_queue_targets_same_thread_with_no_new_session(self):
        config=dict(codex='codex.exe',thread='this-conversation',skill='skill.md')
        result=type('Result',(),dict(returncode=0,stdout='Queued',stderr=''))()
        with patch.object(inspection.subprocess,'run',return_value=result) as run:
            record=inspection.queue(config,self.folder/'reports/one.json','one')
        self.assertTrue(record['queued']);cmd=run.call_args.args[0]
        self.assertEqual(cmd[:4],['codex.exe','queue','--thread','this-conversation']);self.assertNotIn('exec',cmd);self.assertNotIn('fork',cmd)

    def test_windows_atomic_read_retries_brief_file_denial(self):
        with patch.object(Path,'read_text',side_effect=[PermissionError('atomic replacement'),'{"ok":true}']),patch.object(inspection.time,'sleep'):
            self.assertEqual(inspection.read('state.json'),dict(ok=True))


if __name__=='__main__':unittest.main()
