"""Run the v1.13.0–v1.15.0 rule regressions with command-by-command staged C++ verification.

  set XZ_ENGINE_BUILD=<repo>\\sim\\build_rules1150
  python -X utf8 tests/test_rules1150_parity.py [module ...]

Every transact/timer of the Python test games is replayed on xz_engine.Game.from_state and both players'
snapshots must agree (test_rules1120_parity.ParityGame). Default modules: the rule suites of v1.12.2 onwards.
"""
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM/'tests'),str(PROTO/'tests')]
import test_rules1120_parity as parity

DEFAULT=['test_rules_1130','test_v1150_rulings','test_definition_r52','test_domain_response','test_domain_coffin_recovery_mirror',
         'test_author_domain_mirror','test_operation','test_attack_scroll_timing','test_reflection_negation','test_mirror_skip_history',
         'test_black_two_payment_recovery','test_shield_and_restrictions','test_cq_scroll_identity','test_rules_1120']


def main(names):
    failed=False;report=[]
    for name in names:
        module=importlib.import_module(name)
        original=module.game
        def game(original=original):
            g=original();g.__class__=parity.ParityGame;return g
        before=parity.CHECKED
        with patch.object(module,'game',game),patch('engine.time.time',return_value=0):
            result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(module))
        line=f'{name}: tests {result.testsRun}, compared commands {parity.CHECKED-before}, ok {result.wasSuccessful()}'
        print(line,flush=True);report.append(line)
        failed=failed or not result.wasSuccessful()
    print('\n'.join(report));print('Compared commands total:',parity.CHECKED)
    raise SystemExit(1 if failed else 0)


if __name__=='__main__':main(sys.argv[1:] or DEFAULT)
