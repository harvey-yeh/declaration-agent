import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import ygo_training_watch as w


class Watch(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.run=Path(self.tmp.name)/'main';self.run.mkdir();self.folder=self.run/'guardian';self.folder.mkdir()
        self.config=dict(enabled=True,thread='same-thread')
        w.write(self.run/'status.json',dict(status='training',updates=7743,updated='now'))

    def test_user_stop_wins_over_error_and_never_notifies(self):
        w.write(self.run/'status.json',dict(status='error',error='boom'))
        (self.run/'pause.request').touch()
        with patch.object(w,'notify') as notify,patch.object(w,'busy',return_value=False):
            state,_=w.poll(self.run,self.folder,self.config,1)
        self.assertEqual(state['status'],'stopped_by_user');notify.assert_not_called()
        self.assertFalse(w.read(self.folder/'config.json')['enabled'])

    def test_fault_notifies_once_and_never_starts_training(self):
        w.write(self.run/'status.json',dict(status='error',error='boom',updates=7743))
        with patch.object(w,'notify',return_value='queued') as notify,patch.object(w,'busy',return_value=False):
            first,_=w.poll(self.run,self.folder,self.config,1)
            second,_=w.poll(self.run,self.folder,self.config,1)
        self.assertEqual(first['status'],'awaiting_agent');self.assertEqual(second['status'],'awaiting_agent')
        notify.assert_called_once();self.assertEqual(notify.call_args[0][0]['thread'],'same-thread')

    def test_transient_missing_lock_has_grace(self):
        with patch.object(w,'busy',return_value=False),patch.object(w.time,'time',return_value=100):
            state,since,error=w.inspect(self.run,self.config)
            self.assertIsNone(error)
        with patch.object(w,'busy',return_value=False),patch.object(w.time,'time',return_value=161):
            _,_,error=w.inspect(self.run,self.config,since)
        self.assertIn('lock released',error)

    def test_orphan_timeout_never_overwrites_known_error(self):
        w.write(self.run/'status.json',dict(status='error',error='Windows sharing violation',updates=8371))
        with patch.object(w,'busy',return_value=False),patch.object(w.time,'time',return_value=1000):
            _,_,error=w.inspect(self.run,self.config,orphan_since=1)
        self.assertEqual(error,'Windows sharing violation')

    def test_same_failure_notifies_once_before_and_after_orphan_timeout(self):
        w.write(self.run/'status.json',dict(status='error',error='Windows sharing violation',updates=8371,updated='same'))
        with patch.object(w,'busy',return_value=False),patch.object(w,'notify',return_value='queued') as notify:
            with patch.object(w.time,'time',return_value=100):first,since=w.poll(self.run,self.folder,self.config)
            with patch.object(w.time,'time',return_value=161):second,_=w.poll(self.run,self.folder,self.config,since)
        self.assertEqual(first['incident'],second['incident']);notify.assert_called_once()
        self.assertEqual(len(list((self.folder/'interventions').glob('*/incident.json'))),1)

    def duplicate(self):
        child,evidence=self.failing_incident();parent=self.folder/'interventions/original/incident.json'
        snapshot=dict(status='error',updated='same',updates=8371,error='disk')
        w.write(parent,dict(run=str(self.run),error='disk',snapshot=snapshot))
        w.write(child,dict(run=str(self.run),error='Trainer lock released without user pause or normal completion',snapshot=snapshot))
        proof=dict(root_cause='timeout overwrites known error',changes=['preserve cause'],reproduction=dict(passed=True),
                   checks=[dict(command='regression',exit_code=0,result='passed')])
        w.write(evidence,proof)
        sha=lambda p:w.hashlib.sha256(p.read_bytes()).hexdigest()
        w.write(parent.with_name('resolution.json'),dict(verified=True,incident_sha256=sha(parent),evidence=str(evidence),evidence_sha256=sha(evidence)))
        return child,parent,evidence

    def test_superseding_duplicate_never_changes_training_or_launches_process(self):
        child,parent,evidence=self.duplicate();path=self.run/'status.json';before=path.read_bytes()
        with patch.object(w.subprocess,'Popen') as spawn:record=w.supersede(self.run,child,parent,evidence)
        self.assertEqual(record['status'],'superseded');self.assertEqual(path.read_bytes(),before);spawn.assert_not_called()

    def test_different_failure_cannot_be_closed_as_a_duplicate(self):
        child,parent,evidence=self.duplicate();item=w.read(child);item['snapshot']['updates']+=1;w.write(child,item)
        with self.assertRaisesRegex(ValueError,'Different failure'):w.supersede(self.run,child,parent,evidence)
        self.assertFalse(child.with_name('resolution.json').exists())

    def failing_incident(self):
        path=self.folder/'interventions/example/incident.json'
        w.write(self.run/'status.json',dict(status='error',error='disk',updates=8371))
        w.write(path,dict(run=str(self.run),error='disk',snapshot=dict(updates=8371)))
        evidence=self.run/'evidence.json'
        w.write(evidence,dict(root_cause='locked file',changes=['bounded retry'],reproduction=dict(passed=True),
            checks=[dict(command='test',exit_code=1,result='failed')]))
        return path,evidence

    def test_resolve_never_overrides_user_stop(self):
        incident,evidence=self.failing_incident();(self.run/'stop.request').touch()
        with patch.object(w,'busy',return_value=False),self.assertRaisesRegex(RuntimeError,'User stop'):
            w.resolve(self.run,incident,evidence)
        self.assertFalse(incident.with_name('resolution.json').exists())

    def test_resolve_rejects_failed_verification(self):
        incident,evidence=self.failing_incident()
        with patch.object(w,'busy',return_value=False),self.assertRaisesRegex(ValueError,'Every verification'):
            w.resolve(self.run,incident,evidence)
        self.assertEqual(w.read(self.run/'status.json')['status'],'error')
        self.assertFalse(incident.with_name('resolution.json').exists())


if __name__=='__main__':unittest.main()
