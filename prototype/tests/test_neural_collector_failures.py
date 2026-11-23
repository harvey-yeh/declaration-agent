import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'sim'))
from ygo_trainer import Collector


class FailureEvidence(unittest.TestCase):
    def test_failure_is_preserved_and_stops_before_rows_are_consumed(self):
        with tempfile.TemporaryDirectory() as temp:
            collector=Collector.__new__(Collector);collector.trainer=SimpleNamespace(out=Path(temp))
            game=dict(failure='broken',result=dict(seed=8120,error='cpp_exception: broken'),
                final_state=dict(private='state'),trace=[dict(type='attack')])
            with self.assertRaisesRegex(RuntimeError,'private reproduction'):collector.deliver([game],hell=True)
            paths=list((Path(temp)/'failures').glob('*.json'));self.assertEqual(len(paths),1)
            saved=json.loads(paths[0].read_text(encoding='utf-8'));self.assertEqual(saved['final_state'],game['final_state'])
            self.assertEqual(saved['failure'],'broken')


if __name__=='__main__':unittest.main()
