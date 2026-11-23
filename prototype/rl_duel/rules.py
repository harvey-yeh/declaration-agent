"""Per-run frozen copies of the rules files; training adopts live rule updates only between PPO updates."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from rules_identity import RULES_FILES

ROOT=Path(__file__).resolve().parents[1]
ENVIRONMENT='XUANZHAN_RULES_DIR'


def file_hashes(root):
    return {name:hashlib.sha256((Path(root)/name).read_bytes()).hexdigest() for name in RULES_FILES}


def live_version():
    found=re.search(r"APP_VERSION\s*=\s*'([^']+)'",(ROOT/'runtime_paths.py').read_text(encoding='utf-8'))
    return found[1] if found else 'unknown'


def snapshot(run,attempts=5):
    """Copy the live rules into run/rules/<digest>; identical content reuses the existing copy."""
    for attempt in range(attempts):
        hashes=file_hashes(ROOT);digest=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()[:16]
        folder=Path(run)/'rules'/digest
        if (folder/'rules.json').exists():return dict(json.loads((folder/'rules.json').read_text(encoding='utf-8')),directory=str(folder))
        temp=folder.with_name(digest+'.tmp');shutil.rmtree(temp,ignore_errors=True);temp.mkdir(parents=True)
        for name in RULES_FILES:shutil.copy2(ROOT/name,temp/name)
        # A game update may be writing the live files right now; only keep a consistent copy.
        if file_hashes(temp)==hashes==file_hashes(ROOT):
            (temp/'rules.json').write_text(json.dumps(dict(version=live_version(),hashes=hashes,copied=time.time()),ensure_ascii=False,indent=2),encoding='utf-8')
            temp.replace(folder);return dict(json.loads((folder/'rules.json').read_text(encoding='utf-8')),directory=str(folder))
        shutil.rmtree(temp,ignore_errors=True);time.sleep(1+attempt)
    raise RuntimeError('Live rules kept changing while being copied')


def activate(rules):
    # Spawned workers inherit this; rl_duel/__init__ puts the copy ahead of the live game files.
    os.environ[ENVIRONMENT]=rules['directory']


def changed(rules):
    return file_hashes(ROOT)!=rules['hashes']


def label(before,after):
    return f'{before["version"]} → {after["version"]}' if before['version']!=after['version'] else f'{after["version"]}（規則檔內容變更，未改版號）'
