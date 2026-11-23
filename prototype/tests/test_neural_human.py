import copy
import gzip
import json
from pathlib import Path
import random
import os
import subprocess
import sys
import tempfile
import unittest
import importlib.util
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Human learning tests need an RL environment')
import numpy as np
import torch
from test_engine import game,put
from replay_journal import RecordedRandom,engine_state,restore_state,replay_frames,JOURNAL_SUFFIX
from replays import ReplayStore,decode
from rl_duel.human import compile_action,extract_game,memory_state,midgame,HumanDataset
from rl_duel.environment import DuelEnv
from rl_duel.ppo import PPO,supervised_metrics
from rl_duel.network import PolicyValue
from rl_duel.rollout import episode
from rl_duel.automation import training_command
from rl_duel.analysis import DEFAULT_MIX


class HumanLearning(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(10)

    def test_recorded_random_preserves_actual_choices_and_state(self):
        plain=random.Random(81);recorded=RecordedRandom();recorded.setstate(plain.getstate())
        for _ in range(20):self.assertEqual(recorded.choice(['a','b','c']),plain.choice(['a','b','c']))
        self.assertEqual(recorded.getstate(),plain.getstate());self.assertEqual(len(recorded.replay_choices),20)

    def test_private_journal_is_replayable_across_python_hash_seeds(self):
        root=Path(__file__).resolve().parents[1]
        generate="""
import sys,json,gzip
from pathlib import Path
sys.path.insert(0,'tests')
from test_engine import game,put
from replays import ReplayStore
g=game();g.turn=1
dj=put(g,0,'DJ','back',ready=True);cost=[put(g,0,'S6'),put(g,0,'H6')]
h3=put(g,1,'H3');cq=put(g,1,'CQ')
for code in ('S6','H6'):
 uid=put(g,1,code,'deck');g.players[1]['deck'].remove(uid);g.players[1]['deck'].append(uid)
store=ReplayStore(Path(sys.argv[1])/'r',Path(sys.argv[1])/'settings.json');room=dict(game=g,mode='multi')
store.capture(room)
def act(actor,action):g.transact(actor,action);store.capture(room,actor=actor,action=action)
def tick():g.timer(g.stack[-1]['deadline']+.001);store.capture(room)
act(1,dict(type='play',card=h3))
while g.stack[-1]['kind']!='added':tick()
act(0,dict(type='play',card=dj,event=g.stack[-1]['id'],cost=cost))
while g.stack:tick()
act(1,dict(type='play',card=cq,target_player=1,target_zone='grave',blind=True,category='upper'))
while g.stack:tick()
Path(sys.argv[1],'identifier.txt').write_text(g.replay_id)
"""
        replay="""
import sys,json,gzip
from pathlib import Path
from replays import ReplayStore
from replay_journal import replay_frames,JOURNAL_SUFFIX
root=Path(sys.argv[1]);store=ReplayStore(root/'r',root/'settings.json');identifier=(root/'identifier.txt').read_text()
record=store.read(identifier);journal=json.loads(gzip.decompress((store.root/'訓練重播'/(identifier+JOURNAL_SUFFIX)).read_bytes()))
assert any(c['random_events'] for c in journal['commands'])
assert len(list(replay_frames(record,journal)))==len(record['frames'])
"""
        with tempfile.TemporaryDirectory() as folder:
            for seed,code in [('71',generate),('302',replay)]:
                result=subprocess.run([sys.executable,'-X','utf8','-c',code,folder],cwd=root,env=dict(os.environ,PYTHONHASHSEED=seed),capture_output=True,text=True,encoding='utf-8',timeout=45,
                                      creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
                self.assertEqual(result.returncode,0,result.stderr)

    def test_private_journal_replays_blind_choice_and_cannot_be_publicly_decoded(self):
        with tempfile.TemporaryDirectory() as folder:
            store=ReplayStore(Path(folder)/'replays',Path(folder)/'settings.json')
            g=game();g.players[0]['name']='S';source=put(g,0,'CQ');put(g,1,'H6');put(g,1,'S6')
            room=dict(game=g,mode='multi');store.capture(room)
            action=dict(type='play',card=source,target_player=1,target_zone='hand',blind=True,suit='H')
            g.transact(0,action);store.capture(room,actor=0,action=action)
            while g.stack and not g.prompt:
                g.timer(g.stack[-1]['deadline']+.001);store.capture(room)
            record=store.read(g.replay_id);path=store.root/'訓練重播'/(g.replay_id+JOURNAL_SUFFIX)
            journal=json.loads(gzip.decompress(path.read_bytes()));events=[e for c in journal['commands'] for e in c['random_events']]
            self.assertTrue(events);self.assertIn('result',events[0]);self.assertEqual(list(replay_frames(record,journal))[-1]['game'].cards,g.cards)
            public=json.dumps(record);self.assertNotIn('random_state',public);self.assertNotIn('initial_state',public)
            self.assertNotIn('training-seat',public)
            with self.assertRaises(ValueError):decode(path.read_bytes())
            journal['commands']=journal['commands'][:-1]
            with self.assertRaisesRegex(ValueError,'Missing private command'):list(replay_frames(record,journal))

    def test_converter_uses_exact_actor_hierarchy_and_cost_features(self):
        g=game();source=put(g,0,'S2');target=put(g,0,'H3','grave');a=put(g,0,'S6');b=put(g,0,'H6')
        env=DuelEnv(game=g);action=dict(type='play',card=source,target=target,cost=[b,a],expected='ignored')
        compiled=compile_action(g,0,action,env.memories[0]);self.assertGreaterEqual(len(compiled),3)
        obs=env.observation()
        for row in compiled:
            np.testing.assert_array_equal(row['state'],obs.state);np.testing.assert_array_equal(row['actions'],obs.actions)
            obs=env.step(row['choice'],obs)
        self.assertIsNone(env.error)
        g=game();source=put(g,0,'CQ');put(g,1,'S6');env=DuelEnv(game=g)
        compiled=compile_action(g,0,dict(type='play',card=source,target_player=1,target_zone='hand',blind=True,suit='H'),env.memories[0])
        obs=env.observation()
        for row in compiled:
            np.testing.assert_array_equal(row['state'],obs.state);np.testing.assert_array_equal(row['actions'],obs.actions)
            obs=env.step(row['choice'],obs)
        self.assertIsNone(env.error)

    def test_grave_order_can_be_restored_only_with_identical_verified_card_set(self):
        from replay_journal import rule_hashes
        g=game();put(g,0,'S6','grave');put(g,0,'H6','grave')
        state=engine_state(g);frames=[dict(index=0,at=0,states=[g.snapshot(i) for i in (0,1)])]
        frames[0]['states'][0]['players'][0]['grave'].reverse()
        journal=dict(initial_state=state,initial_index=0,commands=[],engine_hashes=rule_hashes())
        restored=list(replay_frames(dict(frames=frames),journal))[-1]['game']
        self.assertEqual(restored.players[0]['grave'],list(reversed(g.players[0]['grave'])))
        frames[0]['states'][0]['players'][0]['grave'].pop()
        with self.assertRaisesRegex(ValueError,'Initial snapshot mismatch'):list(replay_frames(dict(frames=frames),journal))

    def test_timeout_is_labeled_pass_and_invalid_whole_game_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store=ReplayStore(Path(folder)/'r',Path(folder)/'s.json');g=game()
            attacker=put(g,0,'S8','front');put(g,0,'H2');g.players[0]['hp']=3;g.players[1]['hp']=1
            room=dict(game=g,mode='multi');store.capture(room)
            action=dict(type='attack',card=attacker);g.transact(0,action);store.capture(room,actor=0,action=action)
            for _ in range(20):
                if not g.stack or g.winner is not None:break
                g.timer(g.stack[-1]['deadline']+.001);store.capture(room)
            record=store.read(g.replay_id);journal=json.loads(gzip.decompress((store.root/'訓練重播'/(g.replay_id+JOURNAL_SUFFIX)).read_bytes()))
            bc,values,positions=extract_game(record,journal)
            self.assertTrue(any(r['kind']=='pass' for r in bc));self.assertEqual({v['value_target'] for v in values},{-1.,1.})
            self.assertTrue(positions)
            record['frames'][-1]['states'][0]['players'][0]['hp']+=1
            with self.assertRaisesRegex(ValueError,'Snapshot mismatch'):extract_game(record,journal)

    def test_midgame_preserves_board_and_memory_but_resamples_future(self):
        g=game();put(g,0,'S8','front');env=DuelEnv(game=g)
        position=dict(human=0,world=engine_state(g),memories=[memory_state(m) for m in env.memories])
        a,ma=midgame(position,21,0);b,mb=midgame(position,22,0)
        self.assertEqual(a.cards,b.cards);self.assertEqual(a.players[0]['front'],g.players[0]['front'])
        self.assertNotEqual(a.players[0]['deck'],b.players[0]['deck']);self.assertEqual(ma[0].seen,mb[0].seen)
        with self.assertRaisesRegex(ValueError,'original seat'):midgame(position,21,1)
        self.assertEqual(restore_state(json.loads(json.dumps(engine_state(g)))).cards,g.cards)

    def test_formal_evaluation_rejects_nonstandard_start_before_loading_checkpoint(self):
        with self.assertRaisesRegex(ValueError,'standard opening'):episode(dict(evaluation=True,mode='human'))

    def test_supervised_value_and_decaying_auxiliary_are_separate_from_ppo_samples(self):
        from test_neural_devices import samples
        model=PolicyValue();trainer=PPO(model,epochs=1,minibatch=4);rows=samples(model,6)
        values=[dict(state=r['state'],value_target=1. if n%2 else -1.) for n,r in enumerate(rows)]
        before=supervised_metrics(model,rows,values);warm=trainer.imitate(rows,epochs=2,value_rows=values)
        after=supervised_metrics(model,rows,values)
        self.assertEqual(warm['optimizer_steps'],4);self.assertLess(after['cross_entropy'],before['cross_entropy'])
        result=trainer.update(rows,rows,.05);self.assertEqual(result['samples'],6);self.assertGreater(result['demonstration_samples'],0)
        result=trainer.update(rows,rows,0);self.assertEqual(result['demonstration_samples'],0)

    def test_automation_preserves_human_recipe(self):
        config=dict(learning_rate=.0003,entropy_coefficient=.01,opponent_weights=dict(DEFAULT_MIX))
        settings=dict(human_dataset='verified-data',human_start_ratio=.25,human_bc_weight=.05,human_bc_decay_updates=200,human_pretrain_epochs=2)
        command=training_command(Path('example'),settings,config,10,'cuda')
        self.assertEqual(command[command.index('--human-dataset')+1],'verified-data')
        self.assertIn('--human-bc-decay-updates',command)


if __name__=='__main__':unittest.main()
