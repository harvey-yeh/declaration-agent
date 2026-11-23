"""Experimental, player-perspective neural self-play. Never imported by the live server."""
import os
import sys
SCHEMA_VERSION=1

# Training processes import the run's frozen rules copy ahead of the live game files (see rules.py).
_rules=os.environ.get('XUANZHAN_RULES_DIR')
if _rules and _rules not in sys.path:sys.path.insert(0,_rules)
