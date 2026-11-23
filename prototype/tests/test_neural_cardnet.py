import importlib.util
from pathlib import Path
import tempfile
import unittest
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need .rl-venv')
import numpy as np
import torch
from rl_duel.network import CardNet,PolicyValue,split_state
from rl_duel.features import STATE_DIM,ACTION_DIM,CARD_DIM
from rl_duel.ppo import PPO,advantages,packed,candidate_probabilities,agreement
from rl_duel.checkpoint import save,load,weight_hash
from rl_duel.protocol import resolve_protocol
from rl_duel import rounds


def samples(model,count=10,seed=5):
    rng=np.random.default_rng(seed);rows=[]
    for n in range(count):
        state=rng.normal(0,.3,STATE_DIM).astype(np.float32);actions=rng.normal(0,.3,(1+n%5,ACTION_DIM)).astype(np.float32)
        dist,value=model.distribution(state,actions);choice=n%len(actions)
        rows.append(dict(state=state,actions=actions,choice=choice,logp=float(dist.log_prob(torch.tensor(choice))),value=float(value),
                         reward=1. if n%2 else -1.,terminal=True,elapsed=1,decision_steps=1))
    for row in rows:advantages([row],upgo=True)
    return rows


class CardNetwork(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(3)

    def test_batched_candidates_match_single_decisions(self):
        model=CardNet(32,1,2);rows=samples(model);logs,_,values=packed(model,rows)
        np.testing.assert_allclose(logs.detach().numpy(),[r['logp'] for r in rows],atol=1e-5)
        np.testing.assert_allclose(values.detach().numpy(),[r['value'] for r in rows],atol=1e-5)

    def test_flat_state_splits_exactly_into_card_and_event_tokens(self):
        state=np.zeros((1,STATE_DIM),dtype=np.float32);parts=split_state(torch.from_numpy(state))
        self.assertEqual(tuple(parts['field'].shape),(1,16,CARD_DIM))
        self.assertEqual(sum(t.shape[1]*t.shape[2] for t in parts.values()),STATE_DIM)

    def test_checkpoint_restores_architecture_and_old_files_stay_mlp(self):
        model=CardNet(32,1,2)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'card.pt';save(path,model)
            restored,payload=load(path);self.assertIsInstance(restored,CardNet);self.assertEqual(weight_hash(restored),weight_hash(model))
            self.assertEqual(payload['network'],dict(width=32,layers=1,heads=2))
            old=Path(directory)/'old.pt';save(old,PolicyValue(16));raw=torch.load(old,weights_only=True)
            del raw['architecture'],raw['network'];torch.save(raw,old)
            self.assertIsInstance(load(old)[0],PolicyValue)

    def test_ppo_with_dual_clip_updates_card_network(self):
        model=CardNet(32,1,2);trainer=PPO(model,epochs=2,minibatch=4,dual_clip=3.,max_grad_norm=1.);before=weight_hash(model)
        result=trainer.update(samples(model));self.assertNotEqual(weight_hash(model),before);self.assertTrue(all(np.isfinite(v) for v in result.values()))

    def test_distillation_moves_student_toward_teacher(self):
        teacher=PolicyValue(16);student=CardNet(32,1,2);rows=samples(teacher,24)
        probabilities=candidate_probabilities(teacher,rows).numpy();offset=0
        for row in rows:row['teacher']=probabilities[offset:offset+len(row['actions'])];offset+=len(row['actions'])
        def gap():
            mine=candidate_probabilities(student,rows).numpy()
            return float(-(probabilities*np.log(mine+1e-9)).sum())
        before=gap();PPO(student,lr=3e-3,minibatch=8).distill(rows,epochs=30)
        self.assertLess(gap(),before);self.assertGreaterEqual(agreement(student,rows),.5)


class CreditAssignment(unittest.TestCase):
    def rows(self,final):
        return [dict(value=.5,reward=0.,terminal=False,elapsed=1,decision_steps=1),dict(value=.2,reward=final,terminal=True,elapsed=1,decision_steps=1)]

    def test_upgo_follows_a_line_that_beat_expectations(self):
        rows=advantages(self.rows(1.),gamma=1.,lam=0.,upgo=True)
        self.assertAlmostEqual(rows[0]['advantage'],-.3+.5);self.assertAlmostEqual(rows[1]['advantage'],.8+.8)
        self.assertAlmostEqual(rows[0]['return'],.2)  # value targets stay GAE

    def test_upgo_bootstraps_from_the_critic_after_a_worse_line(self):
        rows=advantages(self.rows(-1.),gamma=1.,lam=0.,upgo=True)
        self.assertAlmostEqual(rows[0]['advantage'],-.3-.3)

    def test_without_upgo_advantages_are_unchanged(self):
        rows=advantages(self.rows(1.),gamma=1.,lam=0.);self.assertAlmostEqual(rows[0]['advantage'],-.3)

    def test_old_protocols_keep_their_keys_and_upgo_needs_migration(self):
        old=resolve_protocol(clock='decision',gamma=.999,lam=.99);self.assertNotIn('upgo',old)
        self.assertEqual(resolve_protocol(old,resuming=True),old)
        with self.assertRaises(ValueError):resolve_protocol(old,upgo=True,resuming=True)
        self.assertTrue(resolve_protocol(old,upgo=True,resuming=True,allow_change=True)['upgo'])


class MajorRounds(unittest.TestCase):
    def test_candidates_stay_in_bounds_and_change_one_thing(self):
        recipe=dict(rounds.BASE_RECIPE)
        for item in rounds.rank(recipe,{},{},1,0):
            changed=[k for k in recipe if recipe[k]!=item['recipe'][k]];self.assertEqual(len(changed),1,item['key'])
            self.assertAlmostEqual(sum(item['recipe']['opponent_weights'].values()),1.,places=6)
            self.assertTrue(5e-5<=item['recipe']['learning_rate']<=6e-4)

    def test_diagnostics_and_memory_steer_the_next_change(self):
        recipe=dict(rounds.BASE_RECIPE)
        self.assertEqual(rounds.rank(recipe,{},dict(approx_kl=.05,clip_fraction=.4,entropy=.8),1,0)[0]['key'],'lr_down')
        memory=dict(lr_down=dict(tries=1,rejected_round=1))
        self.assertNotEqual(rounds.rank(recipe,memory,dict(approx_kl=.05,clip_fraction=.4,entropy=.8),2,0)[0]['key'],'lr_down')
        self.assertEqual(rounds.rank(recipe,{},dict(approx_kl=.01,clip_fraction=.1,entropy=.2),1,0)[0]['key'],'entropy_up')

    def test_stagnation_triggers_solo_rounds_and_faster_training_hell_is_a_candidate(self):
        self.assertFalse(rounds.solo_due(dict(stagnant=2)));self.assertTrue(rounds.solo_due(dict(stagnant=3)));self.assertTrue(rounds.solo_due(dict(stagnant=0,solo_left=1)))
        recipe=dict(rounds.BASE_RECIPE);top=rounds.rank(recipe,{},{},1,0)[0]
        self.assertEqual(top['key'],'hell_fast');self.assertEqual(top['recipe']['train_baseline_budget'],1.)
        command=rounds.command(top['recipe'],5,'cpu',every=20,resume=Path('x'))
        self.assertEqual(command[command.index('--train-baseline-budget')+1],'1.0');self.assertEqual(command[command.index('--baseline-budget')+1],'4')
        old={k:v for k,v in recipe.items() if k!='train_baseline_budget'}
        legacy=rounds.flags(old);self.assertEqual(legacy[legacy.index('--train-baseline-budget')+1],'4.0');self.assertTrue(rounds.rank(old,{},{},1,0))

    def test_hard_start_pool_merges_recent_rounds_and_reaches_training_only_when_enabled(self):
        import gzip,json
        from rl_duel.feedback import pool
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            for number,count in ((1,3),(2,2),(3,4),(4,1)):
                folder=home/'rounds'/f'{number:04d}';folder.mkdir(parents=True)
                (folder/'hard-positions.json.gz').write_bytes(gzip.compress(json.dumps([dict(round=number,n=n) for n in range(count)]).encode()))
            path,count=pool(home,rounds=3,limit=6)
            merged=json.loads(gzip.decompress(path.read_bytes()))
            self.assertEqual(count,6);self.assertEqual([p['round'] for p in merged],[4,3,3,3,3,2])  # newest first, oldest round dropped
            off=rounds.command(rounds.BASE_RECIPE,5,'cpu',every=20,resume=Path('x'),pool=path)
            self.assertNotIn('--hard-positions',off);self.assertEqual(off[off.index('--hard-start-ratio')+1],'0.0')
            top=[c for c in rounds.rank(rounds.BASE_RECIPE,{},{},1,0) if c['key']=='hard_on'][0]
            on=rounds.command(top['recipe'],5,'cpu',every=20,resume=Path('x'),pool=path)
            self.assertEqual(on[on.index('--hard-positions')+1],str(path));self.assertEqual(on[on.index('--hard-start-ratio')+1],'0.15')

    def test_fixed_ruler_proposes_a_rollback_only_for_a_clearly_better_past_model(self):
        entry=lambda update,wins:dict(update=update,wins=wins,games=96,win_rate=wins/96)
        history=[entry(20,33),entry(160,61),entry(220,39),entry(380,45)]
        back=rounds.best_rollback(history,380,{})
        self.assertEqual(back['update'],160);self.assertGreater(back['z'],2)
        self.assertIsNone(rounds.best_rollback(history,380,dict(rollback={'160':20})))  # tried once already
        self.assertIsNone(rounds.best_rollback([entry(160,50),entry(380,45)],380,{}))  # within noise
        self.assertIsNone(rounds.best_rollback(history,400,{}))  # no ruler result for the current model yet
        self.assertIsNone(rounds.best_rollback(history+[dict(entry(440,30),rules='v1.10.2')],440,{}))  # other rules: not comparable

    def test_rollback_fork_swaps_weights_and_resets_the_optimizer(self):
        from rl_duel.network import CardNet
        from rl_duel.checkpoint import save,load
        from rl_duel.ppo import PPO
        import random
        with tempfile.TemporaryDirectory() as directory:
            champion=Path(directory)/'champion';(champion/'checkpoints').mkdir(parents=True)
            old=CardNet(32,1,2);save(champion/'checkpoints'/'policy-000160.pt',old)
            now=CardNet(32,1,2);trainer=PPO(now);rng=random.Random(4)
            from rl_duel.checkpoint import ROOT
            save(champion/'latest.pt',now,trainer,dict(updates=380,evaluation_count=19,rules=dict(directory=str(ROOT))),rng)
            (champion/'status.json').write_text('{"updates":380}',encoding='utf-8')
            rounds.rollback_fork(champion,Path(directory)/'challenger',160)
            model,payload=load(Path(directory)/'challenger'/'latest.pt')
            self.assertEqual(weight_hash(model),weight_hash(old));self.assertIsNone(payload['optimizer'])
            self.assertEqual(payload['progress']['updates'],380);self.assertEqual(payload['progress']['rollbacks'][0]['to_update'],160)
            self.assertEqual(payload['python_rng'],rng.getstate())

    def test_user_queued_change_goes_first_and_stays_within_bounds(self):
        recipe=dict(rounds.BASE_RECIPE,learning_rate=.00045)
        top=rounds.rank(recipe,{},{},18,0,['lr_up_small'])[0]
        self.assertEqual(top['key'],'lr_up_small');self.assertAlmostEqual(top['recipe']['learning_rate'],.000585)
        self.assertNotIn('lr_up',[c['key'] for c in rounds.rank(recipe,{},{},18,0)])  # x1.5 would pass the 6e-4 cap

    def test_a_clear_loss_waits_longer_than_a_neutral_result(self):
        recipe=dict(rounds.BASE_RECIPE)
        keys=lambda memory,number:[c['key'] for c in rounds.rank(recipe,memory,dict(approx_kl=.05,clip_fraction=.4,entropy=.8),number,0)][:1]
        neutral=dict(lr_down=dict(tries=1,rejected_round=1,last_z=.3));loss=dict(lr_down=dict(tries=1,rejected_round=1,last_z=-1.7))
        self.assertEqual(keys(neutral,6),['lr_down']);self.assertNotEqual(keys(loss,6),['lr_down']);self.assertEqual(keys(loss,14),['lr_down'])

    def test_paired_comparison_counts_only_disagreeing_games(self):
        game=lambda seed,seat,win:dict(seed=seed,learner_seat=seat,learner_win=win)
        control=dict(games=[game(1,0,True),game(1,1,False),game(2,0,False),game(2,1,False)])
        rival=dict(games=[game(1,0,True),game(1,1,True),game(2,0,True),game(2,1,False)])
        result=rounds.paired(control,rival)
        self.assertEqual((result['better'],result['worse'],result['games']),(2,0,4));self.assertAlmostEqual(result['z'],2**.5)

    def test_interrupted_validation_is_redone_on_the_shared_seed_block(self):
        import json
        def record(seed,interrupted):
            return dict(update=220,hp=10,seed_start=seed,baseline_budget=4,interrupted=interrupted,
                        summary=dict(errors=0,unfinished=50 if interrupted else 0),games=[])
        with tempfile.TemporaryDirectory() as directory:
            control=Path(directory)/'control';rival=Path(directory)/'rival';control.mkdir();rival.mkdir()
            (control/'validation-0010.json').write_text(json.dumps(record(2000020001,True)));(control/'validation-0011.json').write_text(json.dumps(record(2000022001,True)))
            (rival/'validation-0010.json').write_text(json.dumps(record(2000020001,False)))
            self.assertEqual(rounds.expected_block({},(control,rival),220),10)
            self.assertEqual(rounds.expected_block(dict(validation_number=7),(control,rival),220),7)
            (control/'validation-0010-redo-1.json').write_text(json.dumps(record(2000020001,False)))
            chosen=rounds.validation_at(control,220);self.assertFalse(chosen['interrupted']);self.assertEqual(chosen['seed_start'],2000020001)

    def test_command_passes_the_whole_recipe(self):
        command=rounds.command(rounds.BASE_RECIPE,0,'cpu',every=20,resume=Path('x'))
        self.assertIn('--validate-only',command);self.assertIn('--upgo',command)
        self.assertEqual(command[command.index('--dual-clip')+1],'3.0')


if __name__=='__main__':unittest.main()
