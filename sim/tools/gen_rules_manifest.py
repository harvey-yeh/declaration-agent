"""Embed the exact authoritative rules fingerprints in a staged engine."""
from pathlib import Path
import hashlib
import json
import shutil
import sys
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path.insert(0,str(PROTO))
from runtime_paths import APP_VERSION
hashes={name:hashlib.sha256((PROTO/name).read_bytes()).hexdigest() for name in ('engine.py','cards.py','card_controls.py')}
out=PROTO/'artifacts'/APP_VERSION;out.mkdir(exist_ok=True,parents=True)
if not (out/'RULES.before.json').exists():shutil.copy2(SIM/'RULES.json',out/'RULES.before.json')
manifest=dict(version=APP_VERSION,hashes=hashes,note='Python/C++ rule protocol; staged build verified before training migration')
(out/'RULES.new.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
quote=lambda s:json.dumps(s)
text='static const char* PORTED_RULES_VERSION='+quote(APP_VERSION)+';\nstatic const std::pair<const char*,const char*> PORTED_RULES_HASHES[]={'+','.join('{'+quote(k)+','+quote(v)+'}' for k,v in hashes.items())+'};\n'
(SIM/'src/rules_manifest.inc').write_text(text,encoding='utf-8');print(APP_VERSION,hashes)
