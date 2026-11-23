"""Run the rule regressions with command-by-command staged C++ verification."""
import copy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[os.environ.get('XZ_ENGINE_BUILD',str(SIM/'build_rules1120')),str(PROTO),str(PROTO/'tests')]
import xz_engine
from engine import Game,RuleError
import test_rules_1120 as cases
from card_controls import controls

CHECKED=0
def normal(value):
    if isinstance(value,dict):return {k:normal(v) for k,v in value.items() if k not in ('deadline','server_time','remaining')}
    if isinstance(value,(list,tuple)):return [normal(v) for v in value]
    return value


class ParityGame(Game):
    def checked(self,method,*args):
        global CHECKED
        world=copy.deepcopy({k:v for k,v in self.__dict__.items() if k!='rng'})
        world['random_state']=self.rng.getstate();cpp=xz_engine.Game.from_state(world)
        py_error=cpp_error=None;result=None
        try:result=getattr(super(),method)(*args)
        except RuleError as error:py_error=error
        try:getattr(cpp,method)(*args)
        except Exception as error:cpp_error=error
        assert (py_error is None)==(cpp_error is None),(method,args,str(py_error),str(cpp_error))
        if py_error:
            assert str(py_error)==str(cpp_error),(str(py_error),str(cpp_error))
            raise py_error
        for actor in (0,1):
            a=normal(self.snapshot(actor));b=normal(cpp.snapshot(actor))
            for key in a:
                assert key in b and a[key]==b[key],(method,args,'actor',actor,'field',key,a[key],b.get(key))
            assert set(a)==set(b),set(a)^set(b)
        CHECKED+=1;return result
    def transact(self,*args):return self.checked('transact',*args)
    def timer(self,*args):return self.checked('timer',*args)


def main():
    original=cases.game
    def game():
        g=original();g.__class__=ParityGame;return g
    with patch.object(cases,'game',game),patch('engine.time.time',return_value=0):
        result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(cases.Rules1120))
    print('Compared commands:',CHECKED)
    if not result.wasSuccessful():raise SystemExit(1)


if __name__=='__main__':main()
