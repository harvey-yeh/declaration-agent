from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
SIM=Path(__file__).resolve().parents[1];sys.path[:0]=[str(SIM/'tools'),str(SIM),str(SIM.parent/'prototype')]
from migrate_human_course import learning_state


class DatasetMigration(unittest.TestCase):
    def course(self,name='new'):
        return SimpleNamespace(path=Path(name),sha256=name+'-sha',pool=SimpleNamespace(positions=list(range(99)),manifest=dict(sampling_protocol='midgame-belief-v2')))
    def test_replacement_keeps_lifetime_counters_and_the_original_course_start(self):
        old=dict(pool='old',pool_sha256='old-sha',start_update=8708,actual_midgame_games=7000,actual_midgame_rows=140000,updates_with_midgames=500)
        state=learning_state(old,self.course(),.05,0,9220,dict(train=9,validation=2))
        self.assertEqual(state['actual_midgame_games'],7000);self.assertEqual(state['actual_midgame_rows'],140000)
        self.assertEqual(state['start_update'],8708);self.assertEqual(state['dataset_start_update'],9220)
        self.assertEqual(state['dataset_initial_games'],7000);self.assertEqual(state['dataset_initial_rows'],140000)
        self.assertEqual(state['dataset_history'][0]['games'],7000)
        self.assertNotIn('dataset_history',old)
    def test_later_replacement_records_only_the_previous_dataset_increment(self):
        first=learning_state({},self.course(),.05,0,100,dict(train=5,validation=2))
        first.update(actual_midgame_games=12,actual_midgame_rows=40)
        second=learning_state(first,self.course('second'),.05,0,110,dict(train=9,validation=2))
        second.update(actual_midgame_games=15,actual_midgame_rows=50)
        third=learning_state(second,self.course('third'),.05,0,120,dict(train=10,validation=2))
        self.assertEqual([h['games'] for h in third['dataset_history']],[12,3])
        self.assertEqual([h['rows'] for h in third['dataset_history']],[40,10])
        self.assertEqual(third['actual_midgame_games'],15)


if __name__=='__main__':unittest.main()
