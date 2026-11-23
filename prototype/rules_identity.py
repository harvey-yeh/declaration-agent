"""Rules fingerprints shared by private replay journals and training checkpoints."""
import hashlib
from pathlib import Path

RULES_FILES=('engine.py','cards.py','card_controls.py')
# Performance-only rewrites mapped to the rules version they reproduce exactly.
# Evidence: tools/verify_controls_equivalence.py and ai_lab/rules-equivalence/.
EQUIVALENT_RULES={'card_controls.py':{'241bb403002f8ad09082b03ebd42d9b6dc003994119110342912a41bfd8c7cfb':'09d2d007b8c3404792510d47ceb5a8e5dabd992d737e460cb7f1d2bd8598b790'}}


def rule_hashes(root):
    hashes={name:hashlib.sha256((Path(root)/name).read_bytes()).hexdigest() for name in RULES_FILES}
    return {name:EQUIVALENT_RULES.get(name,{}).get(value,value) for name,value in hashes.items()}
