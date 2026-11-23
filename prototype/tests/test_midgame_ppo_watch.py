from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import midgame_ppo_watch as watch


class PilotSupervisor(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.folder=self.root/'pilot';self.main=self.root/'main'
        self.folder.mkdir();self.main.mkdir()
        watch.write(self.folder/'plan.json',dict(source_run=str(self.main)))
        watch.write(self.folder/'status.json',dict(status='training',current_arm='B',current_round=1))
        watch.write(self.folder/'config.json',dict(enabled=True))
        watch.write(self.main/'status.json',dict(status='training'))

    def test_user_pause_disables_pilot_without_notification_or_restart(self):
        (self.main/'pause.request').touch()
        with patch.object(watch,'notify') as send,patch.object(watch,'busy',return_value=True):
            result,_=watch.once(self.folder,{})
        self.assertEqual(result['status'],'stopped_by_user');self.assertFalse(watch.read(self.folder/'config.json')['enabled']);send.assert_not_called()

    def test_error_notifies_same_incident_once(self):
        watch.write(self.folder/'status.json',dict(status='error',error='bad move',current_arm='B',current_round=1))
        with patch.object(watch,'notify',return_value='queued') as send:
            first,_=watch.once(self.folder,{'thread':'same-thread'});second,_=watch.once(self.folder,{'thread':'same-thread'})
        self.assertEqual(send.call_count,1);self.assertEqual(first['status'],'repair_notified');self.assertEqual(second['status'],'repair_notified')

    def test_orphan_has_grace_period_and_preserves_evidence(self):
        with patch.object(watch,'notify',return_value='queued') as send,patch.object(watch.time,'time',return_value=100):
            first,orphan=watch.once(self.folder,{})
            self.assertEqual(orphan,100);send.assert_not_called()
        with patch.object(watch,'notify',return_value='queued') as send,patch.object(watch.time,'time',return_value=131):
            second,_=watch.once(self.folder,{},orphan)
        self.assertEqual(send.call_count,1);self.assertEqual(second['status'],'repair_notified')
        self.assertEqual(len(list((self.folder/'interventions').glob('*/incident.json'))),1)

    def test_reload_waits_for_committed_checkpoint_and_never_duplicates(self):
        watch.write(self.folder/'config.json',dict(enabled=True,reload_after_a=1))
        watch.write(self.folder/'status.json',dict(status='training',arms=dict(A=dict(round=1))))
        with patch.object(watch,'busy',return_value=True),patch.object(watch.subprocess,'Popen') as launch:
            view,_=watch.once(self.folder,{})
        self.assertEqual(view['status'],'reloading');launch.assert_not_called()
        self.assertTrue(watch.read(self.folder/'config.json')['reload_pending'])
        with patch.object(watch,'busy',return_value=False),patch.object(watch.subprocess,'Popen') as launch:
            launch.return_value.pid=101
            view,_=watch.once(self.folder,{})
        self.assertEqual(view['status'],'reload_started');self.assertEqual(launch.call_count,1)
        self.assertFalse(watch.read(self.folder/'config.json')['reload_pending'])
        with patch.object(watch,'busy',return_value=True),patch.object(watch.subprocess,'Popen') as launch:
            watch.once(self.folder,{})
        launch.assert_not_called()

    def test_user_pause_cancels_pending_reload(self):
        watch.write(self.folder/'config.json',dict(enabled=False,reload_pending=True))
        (self.main/'pause.request').touch()
        with patch.object(watch.subprocess,'Popen') as launch:result,_=watch.once(self.folder,{})
        launch.assert_not_called();self.assertEqual(result['status'],'stopped_by_user')
        self.assertFalse(watch.read(self.folder/'config.json')['reload_pending'])

    def test_explicit_resume_watches_startup_instead_of_exiting_on_old_pause_status(self):
        watch.write(self.folder/'status.json',dict(status='paused_by_user'))
        with patch.object(watch,'notify') as send:result,orphan=watch.once(self.folder,{})
        self.assertEqual(result['status'],'watching');self.assertIsNotNone(orphan);send.assert_not_called()

    def test_resource_protection_never_notifies_or_restarts_training(self):
        for phase in ('paused_low_memory','paused_vram'):
            watch.write(self.folder/'config.json',dict(enabled=False))
            watch.write(self.folder/'status.json',dict(status=phase))
            with patch.object(watch,'notify') as send,patch.object(watch.subprocess,'Popen') as launch:
                result,_=watch.once(self.folder,{})
            self.assertEqual(result['status'],phase);send.assert_not_called();launch.assert_not_called()


if __name__=='__main__':unittest.main()
