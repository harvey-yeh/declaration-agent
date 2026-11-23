"""Isolated midgame import parity. Never loads/replaces the running trainer's build/ DLL."""
import copy
import gzip
import json
from pathlib import Path
import random
import sys
import unittest
import numpy as np
import os
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
# XZ_ENGINE_BUILD selects the build under test (2026-11-11: build_rules1121 for rules v1.12.1); CONCEPT_SUITE the suite
# whose positions are imported (it must match the current Python rules, as concept_exam.py requires).
BUILD=Path(os.environ.get('XZ_ENGINE_BUILD') or SIM/'build_midgame')
SUITE=Path(os.environ.get('CONCEPT_SUITE') or PROTO/'ai_lab/concepts/suite-v1.private.json.gz')
sys.path.insert(0,str(PROTO));sys.path.insert(0,str(BUILD))
import xz_engine
from rl_duel.environment import DuelEnv
from rl_duel.concepts import memory_dump,memory_load,empty,put
from replay_journal import engine_state,restore_state


def normalized(value):
    if isinstance(value,dict):return {k:normalized(v) for k,v in value.items() if k not in ('deadline','server_time','remaining')}
    if isinstance(value,(tuple,list)):return [normalized(v) for v in value]
    return value


def python_env(case,seed=123):
    g=restore_state(case['world']);actor=case['actor']
    env=DuelEnv(seed,g.players[actor]['hp'],actor,max_decisions=300,game=g,opponent_hp=g.players[1-actor]['hp'])
    env.memories=[memory_load(m) for m in case['memories']];return env


def reconcile_set_grave(py,cpp):
    """DJ iterates a Python set; accept only order changes of the exact same grave cards.

    Matches replay_journal's documented interoperability rule, never a dropped failure.
    Align the Python reference to the native order before producing the next decision.
    """
    count=0
    for actor in (0,1):
        a=py.game.snapshot(actor)['players'][actor]['grave'];b=cpp.snapshot(actor)['players'][actor]['grave']
        if [c['id'] for c in a]==[c['id'] for c in b]:continue
        if normalized(sorted(a,key=lambda c:c['id']))!=normalized(sorted(b,key=lambda c:c['id'])):
            raise AssertionError('Grave differs in card content, not merely set iteration order')
        py.game.players[actor]['grave']=[c['id'] for c in b];count+=1
    if count:py.observe_all()
    return count


class Midgame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=json.loads(gzip.decompress(SUITE.read_bytes()))['cases']
        print('engine build',xz_engine.__file__,'suite',SUITE.name)

    def assert_observation(self,a,b):
        self.assertEqual(a is None,b is None)
        if a is None:return
        self.assertEqual(a.actor,b['actor']);self.assertEqual(normalized(a.options),normalized(b['options']))
        self.assertEqual(normalized(a.context),normalized(b['context']))
        np.testing.assert_array_equal(a.state.view(np.uint32),b['state'].view(np.uint32))
        np.testing.assert_array_equal(a.actions.view(np.uint32),b['actions'].view(np.uint32))

    def test_game_and_rng_roundtrip_all_cases(self):
        for c in self.cases:
            cpp=xz_engine.Game.from_state(c['world'])
            expected=copy.deepcopy(c['world']);expected.setdefault('resolving_lineage',[])
            self.assertEqual(normalized(expected),normalized(cpp.state()),c['id'])

    def test_public_memory_roundtrip_all_cases(self):
        for c in self.cases:
            cpp=xz_engine.DuelEnv.from_position(c['world'],c['memories'],123,c['actor'],300)
            self.assertEqual(c['memories'],cpp.position()['memories'],c['id'])

    def test_observations_features_and_transitions(self):
        self.compared=0;self.grave_order_reconciliations=0
        for n,c in enumerate(self.cases):
            py=python_env(c);cpp=xz_engine.DuelEnv.from_position(c['world'],c['memories'],123,c['actor'],300)
            rng=random.Random(500+n);a=py.observation();b=cpp.observation()
            for step in range(80):
                if reconcile_set_grave(py,cpp):
                    self.grave_order_reconciliations+=1;a=py.observation();b=cpp.observation()
                self.assert_observation(a,b)
                if a is None:break
                for actor in (0,1):self.assertEqual(normalized(py.game.snapshot(actor)),normalized(cpp.snapshot(actor)),(c['id'],step))
                index=rng.randrange(len(a.options));a=py.step(index,a);b=cpp.step(index);self.compared+=1
            self.assert_observation(a,b)
        print('midgame_compared_decisions',self.compared,'grave_set_order_reconciliations',self.grave_order_reconciliations)

    def test_import_rejects_duplicate_zone_membership(self):
        c=copy.deepcopy(self.cases[0]);p=c['world']['players'][0];p['hand'].append(p['front'][0])
        with self.assertRaisesRegex(ValueError,'multiple zones'):xz_engine.Game.from_state(c['world'])

    def test_import_rejects_bad_rng(self):
        c=copy.deepcopy(self.cases[0]);c['world']['random_state'][1][-1]=625
        with self.assertRaises(ValueError):xz_engine.Game.from_state(c['world'])

    def test_import_rejects_wrong_memory_dimensions(self):
        c=copy.deepcopy(self.cases[0]);c['memories'][0]['previous']=[0.]*5
        with self.assertRaisesRegex(ValueError,'vector size'):xz_engine.DuelEnv.from_position(c['world'],c['memories'])

    def test_runner_import_is_atomic(self):
        a=copy.deepcopy(self.cases[0]);b=copy.deepcopy(a);b['world']['players'][0]['hand'].append(b['world']['players'][0]['front'][0])
        r=xz_engine.Runner(1)
        with self.assertRaises(ValueError):r.start_positions([a,b],[1,2],[a['actor'],b['actor']])
        self.assertEqual(r.size(),0)

    def test_runner_refuses_to_swap_the_original_learner(self):
        c=self.cases[0];r=xz_engine.Runner(1)
        with self.assertRaisesRegex(ValueError,'recorded seat'):r.start_positions([c],[1],[1-c['actor']])
        self.assertEqual(r.size(),0)

    def test_runner_batch_matches_python(self):
        cases=self.cases[:4];r=xz_engine.Runner(1);r.opponent_states=True
        r.start_positions(cases,list(range(4)),[c['actor'] for c in cases])
        batch=r.batch();offset=0
        for n,c in enumerate(cases):
            py=python_env(c,seed=n);obs=py.observation();count=int(batch['counts'][n])
            self.assertEqual(count,len(obs.options));self.assertEqual(batch['actors'][n],obs.actor)
            np.testing.assert_array_equal(batch['states'][n].view(np.uint32),obs.state.view(np.uint32))
            np.testing.assert_array_equal(batch['actions'][offset:offset+count].view(np.uint32),obs.actions.view(np.uint32));offset+=count

    def test_sampled_hidden_positions_have_exact_features(self):
        from rl_duel.midgame import sample_position
        for original in self.cases:
            for seed in (706001,706002):
                c=sample_position(original,seed);py=python_env(c,seed)
                cpp=xz_engine.DuelEnv.from_position(c['world'],c['memories'],seed,c['actor'],300)
                self.assert_observation(py.observation(),cpp.observation())

    def test_pending_prompt_import_and_following_choice(self):
        from rl_duel.concepts import position
        g=empty();source=put(g,0,'S2');cost=[put(g,0,'H3'),put(g,0,'D3')]
        g.transact(0,dict(type='play',card=source,cost=cost,target_player=0,target_zone='grave'))
        while g.stack and not g.prompt:g.timer(g.stack[-1]['deadline']+.001)
        self.assertIsNotNone(g.prompt)
        c=position(g,0,'prompt','lethal','unit');py=python_env(c)
        cpp=xz_engine.DuelEnv.from_position(c['world'],c['memories'],123,0,300)
        a=py.observation();b=cpp.observation();self.assert_observation(a,b)
        for _ in range(3):
            if a is None:break
            a=py.step(0,a);b=cpp.step(0);self.assert_observation(a,b)

    def test_standard_opening_constructor_still_matches(self):
        decisions=0;reconciled=0
        for seed,seat in ((770001,0),(770003,1)):
            py=DuelEnv(seed,8,seat,max_decisions=300);cpp=xz_engine.DuelEnv(seed,8,seat,300)
            rng=random.Random(seed);a=py.observation();b=cpp.observation()
            for _ in range(100):
                if reconcile_set_grave(py,cpp):reconciled+=1;a=py.observation();b=cpp.observation()
                self.assert_observation(a,b)
                if a is None:break
                index=rng.randrange(len(a.options));a=py.step(index,a);b=cpp.step(index);decisions+=1
        print('standard_compared_decisions',decisions,'grave_set_order_reconciliations',reconciled)


if __name__=='__main__':unittest.main()
