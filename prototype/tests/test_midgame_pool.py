from collections import Counter
import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.midgame_pool import MidgamePool
from rl_duel.midgame import sample_position
from cards import RESERVE
from rl_duel.concepts import empty,position
from rl_duel.midgame import PROTOCOL
from replay_journal import rule_hashes

ROOT=Path(__file__).resolve().parents[1]


class MidgamePoolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Build a current-rules fixture; historical frozen pools must remain
        # incompatible when their rules differ, and must never be rewritten.
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        folder=Path(cls.tmp.name);positions=[]
        for n in range(16):
            p=position(empty(n),0,'fixture','test',f'source-{n}')
            p.update(id=f'position-{n}',stage=0,split='train' if n<12 else 'validation')
            positions.append(p)
        blob=gzip.compress(json.dumps(positions).encode())
        (folder/'positions.private.json.gz').write_bytes(blob)
        (folder/'manifest.json').write_text(json.dumps(dict(rules=rule_hashes(),sampling_protocol=PROTOCOL,
            positions_sha256=hashlib.sha256(blob).hexdigest(),excluded_concept_sources=['exam-only-source'])),encoding='utf-8')
        cls.pool=MidgamePool(folder)

    def test_sources_and_concept_exams_are_separate(self):
        a={p['source_group'] for p in self.pool.train};b={p['source_group'] for p in self.pool.validation}
        self.assertEqual((len(a),len(b)),(12,4));self.assertFalse(a&b)
        self.assertFalse((a|b)&set(self.pool.manifest['excluded_concept_sources']))

    def test_zero_share_is_identity_route(self):self.assertEqual(self.pool.route(256,0,99),{})

    def test_ten_percent_route_and_preserved_seats(self):
        routes=self.pool.route(20,.1,99);self.assertEqual(len(routes),2)
        for p in routes.values():self.assertEqual(p['actor'],0);self.assertEqual(p['split'],'train')

    def test_share_has_an_explicit_small_limit(self):
        with self.assertRaises(ValueError):self.pool.route(20,.5,99)

    def test_reproducible_route(self):self.assertEqual(self.pool.route(20,.1,500),self.pool.route(20,.1,500))

    def test_sampling_conserves_every_physical_card(self):
        for p in self.pool.positions:
            s=sample_position(p,99001)
            for actor in (0,1):
                def count(world):return Counter(c['base'] for c in world['cards'].values() if c['owner']==actor and not c.get('virtual'))
                self.assertEqual(count(p['world']),count(s['world']),p['id'])
                for u in s['world']['players'][actor]['deck']:
                    card=s['world']['cards'][u];self.assertFalse(card.get('virtual'),p['id']);self.assertNotIn(card['base'],RESERVE,p['id'])


if __name__=='__main__':unittest.main()
