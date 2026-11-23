"""The CQ identity regression cases against both actual engines."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM/'tests'),str(PROTO/'tests')]
import test_rules1120_parity as parity
import test_cq_scroll_identity as cases


if __name__=='__main__':
    original=cases.game
    def game():
        g=original();g.__class__=parity.ParityGame;return g
    with patch.object(cases,'game',game):
        result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(cases.CQScrollRules))
    print('Compared commands:',parity.CHECKED)
    raise SystemExit(0 if result.wasSuccessful() else 1)
