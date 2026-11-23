"""Public grave visibility must expire in both real training and virtual tests."""
import copy
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[os.environ.get('XZ_ENGINE_BUILD',str(SIM/'build_rules1120')),str(PROTO)]
import xz_engine
from engine import Game


class Expiry(unittest.TestCase):
    def case(self,expires):
        g=Game(8120);g.add_player('A','a');g.add_player('B','b')
        u=g.players[1]['hand'].pop();g.players[1]['grave'].append(u)
        g.effects.append(dict(id='expiry-test',kind='grave_reveal',actor=0,target_player=1,expires=expires,until=None))
        world=copy.deepcopy({k:v for k,v in g.__dict__.items() if k!='rng'});world['random_state']=g.rng.getstate()
        return g,xz_engine.Game.from_state(world)

    def test_virtual_clock_expires_without_changing_contents(self):
        py,cpp=self.case(15)
        for now,visible in ((14,True),(15,False),(16,False)):
            cpp.clock=now
            with patch('engine.time.time',return_value=now):
                a=py.snapshot(0)['players'][1];b=cpp.snapshot(0)['players'][1]
            self.assertEqual(a['grave'],b['grave']);self.assertEqual(a['grave'] is not None,visible)

    def test_real_clock_rejects_expired_view(self):
        for expires,visible in ((time.time()-1,False),(time.time()+15,True)):
            py,cpp=self.case(expires);cpp.realtime_reveal=True
            a=py.snapshot(0)['players'][1];b=cpp.snapshot(0)['players'][1]
            self.assertEqual(a['grave'],b['grave']);self.assertEqual(b['grave'] is not None,visible)


if __name__=='__main__':unittest.main()
