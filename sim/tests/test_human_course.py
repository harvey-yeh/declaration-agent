import copy
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import os
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO),os.environ.get('XZ_ENGINE_BUILD',str(SIM/'build_eval_gpu'))]
import xz_engine
from human_course import HumanCourse
from rl_duel.concepts import empty,put,position
from rl_duel.midgame import PROTOCOL,sample_position
from replay_journal import rule_hashes


class Course(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        g=empty(9901);put(g,0,'S8','front');g.players[1]['hp']=1
        self.p=position(g,0,'source-win','lethal','train-source')
        self.p.update(id='train:1',stage=0,split='train')
        other=copy.deepcopy(self.p);other.update(id='held:1',source_group='held-source',split='validation')
        self.path=root/'pool';self.path.mkdir();blob=gzip.compress(json.dumps([self.p,other]).encode())
        (self.path/'positions.private.json.gz').write_bytes(blob)
        (self.path/'manifest.json').write_text(json.dumps(dict(rules=rule_hashes(),sampling_protocol=PROTOCOL,
            positions_sha256=hashlib.sha256(blob).hexdigest())),encoding='utf-8')
        self.course=HumanCourse(self.path,.05,0,root/'course')

    def test_routing_is_seeded_and_never_draws_the_validation_source(self):
        picked=[]
        for seed in range(100):
            a=self.course.choose(seed);b=self.course.choose(seed)
            self.assertEqual(a,b)
            if a:self.assertEqual(a['source_group'],'train-source');picked.append(seed)
        self.assertTrue(picked);self.assertLess(len(picked),20)

    def test_hidden_names_are_not_reused_by_the_sampler(self):
        alternate=copy.deepcopy(self.p);ids=alternate['world']['players'][1]['deck']
        a,b=ids[:2];alternate['world']['cards'][a]['base'],alternate['world']['cards'][b]['base']=alternate['world']['cards'][b]['base'],alternate['world']['cards'][a]['base']
        self.assertEqual(sample_position(self.p,29),sample_position(alternate,29))

    def fresh(self):
        p=sample_position(self.p,123);g=xz_engine.Game.from_state(p['world'])
        u=g.zone(0,'front')[0];action=dict(type='attack',card=u)
        commands=[dict(type='action',actor=0,action=action)];g.transact(0,action)
        while g.stack:
            commands.append(dict(type='timer',frame=g.stack[-1]['id']));g.resolve_top()
        final=g.state()
        game=dict(result=dict(seed=123,learner_seat=0,winner=g.winner,hp=[v['hp'] for v in final['players']],error=None,unfinished=False),
            failure='',trace=commands,final_state=final)
        return p,game

    def test_completed_fresh_game_is_replayed_and_private_start_saved(self):
        p,g=self.fresh();meta=self.course.finish(g,p)
        self.assertTrue(meta['replayed']);self.assertTrue(Path(meta['trace']).is_file())
        stored=json.loads(gzip.decompress(Path(meta['trace']).read_bytes()))
        self.assertEqual(stored['initial_state'],json.loads(json.dumps(p['world'])))
        self.assertEqual(stored['commands'],g['trace'])
        with self.assertRaisesRegex(RuntimeError,'already recorded'):self.course.finish(g,p)

    def test_bad_result_is_never_written_as_a_success(self):
        p,g=self.fresh();g['final_state']['winner']='wrong'
        with self.assertRaisesRegex(RuntimeError,'replay mismatch'):self.course.finish(g,p)
        self.assertFalse((self.course.output/'private-games').exists())

    def test_only_consumed_course_rows_enter_the_training_ledger(self):
        progress=dict(updates=17,human_learning={})
        items=[dict(game={},rows=[1]*9),dict(game=dict(result=dict(seed=29),human_course=dict(source_group='train-source')),rows=[1]*3)]
        batch=self.course.commit(items,progress)
        self.assertEqual((batch['games'],batch['rows'],batch['replayed']),(1,3,1))
        self.assertEqual(progress['human_learning']['actual_midgame_rows'],3)
        self.assertEqual(json.loads(Path(batch['ledger']).read_text())['seeds'],[29])


if __name__=='__main__':unittest.main()
