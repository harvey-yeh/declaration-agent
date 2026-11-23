"""Source-separated curriculum data and optional small-ratio routing. No automatic training activation."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
import os
from .midgame import sample_position,PROTOCOL
from .rules import ENVIRONMENT as RULES_ENVIRONMENT,ROOT
import rules_identity


def active_rule_hashes():
    """The rules the caller actually plays with: a trainer's frozen copy (XUANZHAN_RULES_DIR) or the live game files.
    (2026-11-13: the live engine moved on from v1.12.2 while the main run, and the pool, stay on its frozen copy.)"""
    return rules_identity.rule_hashes(os.environ.get(RULES_ENVIRONMENT) or ROOT)


class MidgamePool:
    def __init__(self,path):
        self.path=Path(path);self.manifest=json.loads((self.path/'manifest.json').read_text(encoding='utf-8'))
        if self.manifest['rules']!=active_rule_hashes() or self.manifest['sampling_protocol']!=PROTOCOL:raise ValueError('Midgame rules/protocol changed')
        blob=(self.path/'positions.private.json.gz').read_bytes()
        if hashlib.sha256(blob).hexdigest()!=self.manifest['positions_sha256']:raise ValueError('Midgame pool checksum mismatch')
        self.positions=json.loads(gzip.decompress(blob))
        self.train=[p for p in self.positions if p['split']=='train'];self.validation=[p for p in self.positions if p['split']=='validation']
        if {p['source_group'] for p in self.train}&{p['source_group'] for p in self.validation}:raise ValueError('Source game leakage')

    def choose(self,seed,stage=0,validation=False):
        candidates=[p for p in (self.validation if validation else self.train) if p['stage']<=stage]
        if not candidates:raise ValueError('No midgame positions for this stage')
        rng=random.Random(seed);sources=sorted({p['source_group'] for p in candidates});source=rng.choice(sources)
        selected=rng.choice([p for p in candidates if p['source_group']==source])
        return sample_position(selected,seed)

    def route(self,count,share,seed,stage=0):
        if not 0<=share<=.2:raise ValueError('Pilot midgame share must be between 0 and 0.2')
        rng=random.Random(seed);indices=sorted(rng.sample(range(count),round(count*share)))
        return {i:self.choose(rng.randrange(2**63),stage) for i in indices}
