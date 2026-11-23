import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need .rl-venv')
from rl_duel import rounds
from rl_duel.tips import ITEMS


def rows(returned,kept,games=256,**extra):
    counts=dict(tip_steals_returned=returned,tip_steals_kept=kept,**{'tip_'+k:v for k,v in extra.items()})
    return [dict(update=1,metrics=dict(counts,tip_weight=.2,tip_weights=dict(steal=.2)),summary=dict(games=games))]


class TipTuning(unittest.TestCase):
    def test_an_item_that_keeps_failing_gains_weight_only_after_three_rounds(self):
        history={};weights=dict(steal=.2)
        for number in (1,2):
            weights,d=rounds.tune_tips(weights,history,rows(10,20),number);self.assertEqual((d['steal']['decision'],weights['steal']),('keep',.2))
        weights,d=rounds.tune_tips(weights,history,rows(10,20),3);self.assertEqual(d['steal']['decision'],'up');self.assertAlmostEqual(weights['steal'],.3)
        # The new weight starts its own window: no further change until three rounds at 0.3.
        weights,d=rounds.tune_tips(weights,history,rows(10,20),4);self.assertEqual(d['steal']['decision'],'keep');self.assertAlmostEqual(weights['steal'],.3)

    def test_steady_improvement_keeps_the_weight(self):
        history={};weights=dict(steal=.2)
        for number,returned in ((1,15),(2,12),(3,9)):weights,d=rounds.tune_tips(weights,history,rows(returned,30-returned),number)
        self.assertEqual(d['steal']['decision'],'keep');self.assertIn('改善',d['steal']['reason']);self.assertEqual(weights['steal'],.2)

    def test_good_enough_twice_lowers_the_weight_and_never_below_the_floor(self):
        history={};weights=dict(steal=.2)
        weights,d=rounds.tune_tips(weights,history,rows(2,28),1);self.assertEqual(d['steal']['decision'],'keep')
        weights,d=rounds.tune_tips(weights,history,rows(2,28),2);self.assertEqual(d['steal']['decision'],'down');self.assertAlmostEqual(weights['steal'],.15)
        weights=dict(steal=rounds.TIP_FLOOR);history={}
        for number in (1,2,3):weights,d=rounds.tune_tips(weights,history,rows(2,28),number)
        self.assertEqual(weights['steal'],rounds.TIP_FLOOR)

    def test_little_data_or_a_redone_round_changes_nothing_and_the_cap_holds(self):
        history={};weights,d=rounds.tune_tips(dict(steal=.2),history,rows(3,4),1)
        self.assertEqual(d['steal']['decision'],'keep');self.assertIsNone(history['steal'][0]['rate'])
        again,d=rounds.tune_tips(weights,history,rows(30,0),1);self.assertEqual(d,{});self.assertEqual(len(history['steal']),1)
        history={};weights=dict(steal=rounds.TIP_CAP)
        for number in (1,2,3):weights,d=rounds.tune_tips(weights,history,rows(20,10),number)
        self.assertEqual(weights['steal'],rounds.TIP_CAP);self.assertIn('上限',d['steal']['reason'])

    def test_every_item_has_a_measure_target_and_name(self):
        self.assertEqual(set(rounds.TIP_MEASURES),set(ITEMS));self.assertEqual(set(rounds.TIP_TARGETS),set(ITEMS));self.assertEqual(set(rounds.TIP_NAMES),set(ITEMS))
        weights,d=rounds.tune_tips(dict(club_six=.2),{},rows(0,0,games=256,club_six_summoned=40),1)
        self.assertAlmostEqual(d['club_six']['rate'],40/256,places=3)  # summons per game

    def test_dynamic_weights_reach_training_and_replace_the_shared_tip_candidates(self):
        recipe=dict(rounds.BASE_RECIPE,tips=.2,hold=.1,tip_weights={k:.2 for k in ITEMS})
        flags=rounds.flags(recipe);self.assertEqual(json.loads(flags[flags.index('--tip-weights')+1])['steal'],.2)
        self.assertNotIn('--tip-weights',rounds.flags(dict(rounds.BASE_RECIPE)))
        keys={c['key'] for c in rounds.rank(recipe,{},{},5,0)}
        self.assertFalse(keys&set(rounds.DYNAMIC_TIP_KEYS));self.assertIn('value_extra',keys)
        self.assertIn('value_extra_up',{c['key'] for c in rounds.rank(dict(recipe,value_epochs=1),{},{},5,0)})


class FixedRewards(unittest.TestCase):
    def test_bonuses_use_the_fixed_reward_and_penalties_the_tuned_weight(self):
        import rl_duel.rollout as rollout
        source=Path(rollout.__file__).read_text(encoding='utf-8')
        self.assertIn("if sign>0 and item in tip_rewards:weight=tip_rewards[item]",source)
        recipe=dict(rounds.BASE_RECIPE,tip_weights={k:.1 for k in ITEMS},tip_rewards={k:.3 for k in ('steal','domain','double_attack','skip','negation')})
        flags=rounds.flags(recipe);self.assertEqual(json.loads(flags[flags.index('--tip-rewards')+1])['negation'],.3)
        self.assertNotIn('--tip-rewards',rounds.flags(dict(rounds.BASE_RECIPE)))

    def test_bonus_only_items_with_a_fixed_bonus_are_not_tuned(self):
        counts=dict(domain=.1,negation=.1,steal=.1)
        weights,d=rounds.tune_tips(counts,{},rows(5,25,domains=40,domains_on_big_summon=0,negations=60,negations_on_hj_hq=5),1,fixed=dict(domain=.3,negation=.3,steal=.3))
        self.assertNotIn('domain',d);self.assertNotIn('negation',d);self.assertIn('steal',d)  # steal still has a penalty side


class BestAndRollback(unittest.TestCase):
    def test_new_ruler_highs_are_kept_per_rules_version(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)/'home';champion=Path(directory)/'run';(champion/'checkpoints').mkdir(parents=True)
            for u in (660,680):(champion/'checkpoints'/f'policy-{u:06d}.pt').write_bytes(b'x%d'%u)
            entry=lambda u,w,rules='v1.10.2':dict(update=u,wins=w,games=96,rules=rules)
            history=[entry(640,55),entry(660,65)]
            self.assertTrue(rounds.keep_best(home,champion,history[1],history,32))
            self.assertTrue((home/'best'/'policy-000660.pt').exists())
            self.assertIsNone(rounds.keep_best(home,champion,entry(680,46),history+[entry(680,46)],33))
            self.assertEqual(json.loads((home/'best'/'best.json').read_text(encoding='utf-8'))['update'],660)

    def test_a_queued_rollback_goes_first_with_its_setting_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);old_runs=rounds.RUNS;rounds.RUNS=base/'runs';rounds.RUNS.mkdir()
            old_fork=rounds.rollback_fork;calls=[]
            try:
                champion=rounds.RUNS/'champ';champion.mkdir()
                (champion/'status.json').write_text(json.dumps(dict(updates=740,evaluation_count=37,current_hp=10)),encoding='utf-8')
                def fake_fork(source,destination,update,fallback=None):
                    calls.append((update,fallback));destination.mkdir();(destination/'status.json').write_text(json.dumps(dict(updates=740)),encoding='utf-8')
                rounds.rollback_fork=fake_fork
                controller=rounds.Controller.__new__(rounds.Controller);controller.root=base/'home';controller.root.mkdir();controller.device='cpu';controller.name='t'
                controller.state_path=controller.root/'state.json';controller.stopping=lambda:False;controller.pool=lambda:None
                def train(folder,arms):
                    for role,arm in arms.items():
                        run=Path(arm['run']);arm['arguments'](20)
                        games=[dict(seed=s,learner_seat=t,learner_win=(role=='challenger' or s%2==0)) for s in range(48) for t in (0,1)]
                        wins=sum(g['learner_win'] for g in games)
                        (run/'validation-0037.json').write_text(json.dumps(dict(update=760,hp=10,seed_start=2000074001,baseline_budget=4,games=games,
                            summary=dict(wins=wins,games=96,win_rate=wins/96,wilson95=[0,1],errors=0,unfinished=0))),encoding='utf-8')
                        (run/'status.json').write_text(json.dumps(dict(updates=760,current_hp=10)),encoding='utf-8')
                    return {role:'complete' for role in arms}
                controller.train=train
                weights={k:.4 for k in ITEMS};lower={k:.2 for k in ITEMS}
                state=dict(champion=str(champion),recipe=dict(rounds.BASE_RECIPE,tips=.4,tip_weights=weights),memory={},stagnant=1,updates_per_round=20,
                           queue=[dict(rollback=660,changes=dict(tips=.2,tip_weights=lower),reason='使用者指定'),'value_extra_up'])
                folder=controller.root/'rounds'/'0037';folder.mkdir(parents=True)
                report=controller.contest(state,folder,37)
                self.assertEqual(calls,[(660,controller.root/'best')]);self.assertEqual(report['change']['key'],'rollback')
                self.assertEqual(state['queue'],['value_extra_up']);self.assertEqual(report['decision'],'adopted')
                self.assertEqual(state['recipe']['tip_weights'],lower);self.assertEqual(state['recipe']['tips'],.2)
                self.assertEqual(state['memory']['rollback']['660'],37)  # one try per checkpoint
            finally:rounds.RUNS=old_runs;rounds.rollback_fork=old_fork


if __name__=='__main__':unittest.main()
