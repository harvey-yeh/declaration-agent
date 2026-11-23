import copy
import importlib.util
import random
from pathlib import Path
import tempfile
import unittest
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need .rl-venv')
import numpy as np
import torch
from rl_duel.network import PolicyValue
from rl_duel.features import STATE_DIM,ACTION_DIM
from rl_duel.ppo import PPO,advantages,packed
from rl_duel.checkpoint import save,load,weight_hash
from rl_duel.training import advance,passes
from rl_duel.locking import RunLock


def slow_episode(case):
    import os,time
    time.sleep(.4);return dict(result=dict(seed=case['seed'],learner_seat=0,learner_win=True,winner=0,unfinished=False,error=None,pid=os.getpid()),rows=[])


class NeuralPPO(unittest.TestCase):
    def test_freed_cpu_joins_a_running_batch(self):
        from concurrent.futures import ProcessPoolExecutor
        import multiprocessing
        from unittest.mock import patch
        from rl_duel import training
        with tempfile.TemporaryDirectory() as directory,patch.object(training,'episode',slow_episode),patch.object(training.cpu,'affordable_workers',return_value=10):
            with ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn')) as pool:
                results=training.batches(pool,[dict(seed=n) for n in range(40)],Path(directory),'update',capacity=lambda:3)
        self.assertEqual([r['result']['seed'] for r in results],list(range(40)))
        self.assertGreater(len({r['result']['pid'] for r in results}),1)

    def setUp(self):torch.set_num_threads(1);torch.manual_seed(7)
    def rows(self,model):
        rng=np.random.default_rng(88);rows=[]
        for n in range(8):
            state=rng.normal(0,.1,STATE_DIM).astype(np.float32);actions=rng.normal(0,.1,(2+n%4,ACTION_DIM)).astype(np.float32)
            dist,value=model.distribution(state,actions);choice=n%len(actions)
            rows.append(dict(state=state,actions=actions,choice=choice,logp=float(dist.log_prob(torch.tensor(choice)).detach()),
                             value=float(value.detach()),reward=1 if n%2 else -1,terminal=True,elapsed=1))
        for row in rows:advantages([row])
        return rows

    def test_artificial_choice_steps_do_not_discount_a_combo(self):
        rows=[dict(value=0,reward=0,terminal=False,elapsed=0),dict(value=0,reward=1,terminal=True,elapsed=1)]
        advantages(rows,gamma=.9,lam=1);self.assertAlmostEqual(rows[0]['return'],1)
        rows[0]['elapsed']=1;advantages(rows,gamma=.9,lam=1);self.assertAlmostEqual(rows[0]['return'],.9)

    def test_ragged_candidates_match_single_decision_probabilities(self):
        model=PolicyValue(32);rows=self.rows(model);logs,_,_=packed(model,rows)
        np.testing.assert_allclose(logs.detach().numpy(),[r['logp'] for r in rows],atol=1e-6)

    def test_ppo_actually_changes_neural_weights_with_finite_gradients(self):
        model=PolicyValue(32);trainer=PPO(model,epochs=2,minibatch=4);rows=self.rows(model);before=weight_hash(model)
        result=trainer.update(rows)
        self.assertNotEqual(weight_hash(model),before);self.assertEqual(result['optimizer_steps'],4)
        self.assertTrue(all(np.isfinite(v) for v in result.values()));self.assertGreater(result['gradient_norm'],0)

    def test_resume_restores_optimizer_and_rng_for_identical_next_update(self):
        model=PolicyValue(32);trainer=PPO(model,epochs=1,minibatch=4);trainer.update(self.rows(model))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'model.pt';rng=random.Random(12);rng.random()
            save(path,model,trainer,dict(updates=1),rng)
            rows=self.rows(model);state=torch.get_rng_state();trainer.update(copy.deepcopy(rows));expected=weight_hash(model)
            restored,_=load(path);other=PPO(restored,epochs=1,minibatch=4);_,payload=load(path,other,restore_rng=True)
            self.assertEqual(payload['progress']['updates'],1);self.assertEqual(payload['python_rng'],rng.getstate())
            # rows() samples NumPy locally and does not consume the torch RNG.
            torch.set_rng_state(state);other.update(copy.deepcopy(rows));self.assertEqual(weight_hash(other.model),expected)

    def test_checkpoint_loading_does_not_require_pickle_code_execution(self):
        model=PolicyValue(32)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'model.pt';save(path,model,progress=dict(updates=2))
            restored,payload=load(path);self.assertEqual(weight_hash(restored),weight_hash(model))
            self.assertEqual(payload['progress']['updates'],2)

    def test_curriculum_carries_model_progress_and_cannot_skip_failure(self):
        target=dict(curriculum_hp=[10,8,6,5],curriculum_win_rate=.8,target_win_rate=.8)
        progress=dict(current_hp=10,completed_stage_hps=[],evaluation_games=10,updates=20)
        report=dict(games=10,wins=7,unfinished=0,errors=0)
        self.assertFalse(advance(progress,report,target));self.assertEqual(progress['current_hp'],10)
        report['wins']=8
        for old,new in ((10,8),(8,6),(6,5)):
            self.assertEqual(progress['current_hp'],old);self.assertTrue(advance(progress,report,target));self.assertEqual(progress['current_hp'],new)
        self.assertEqual(progress['updates'],20);self.assertEqual(progress['completed_stage_hps'],[10,8,6])
        report['unfinished']=1;self.assertFalse(passes(report,10,.8))

    def test_a_level_needs_three_passing_validations_in_a_row(self):
        target=dict(curriculum_hp=[10,9],curriculum_win_rate=.8,target_win_rate=.8,curriculum_consecutive_passes=3)
        progress=dict(current_hp=10,completed_stage_hps=[],evaluation_games=10,updates=20,validations=[])
        record=lambda wins,hp=10,**extra:dict(hp=hp,baseline_budget=4,formal_budget=True,summary=dict(games=10,wins=wins,unfinished=0,errors=0),**extra)
        def validate(wins,**extra):
            progress['validations'].append(record(wins,**extra));return advance(progress,progress['validations'][-1]['summary'],target)
        self.assertFalse(validate(8));self.assertFalse(validate(9));self.assertFalse(validate(7))  # a failure resets the streak
        self.assertFalse(validate(8));progress['validations'].append(record(9,interrupted=True))  # stopped: validate() returns before advance()
        self.assertFalse(validate(9));self.assertEqual(progress['curriculum_streak']['passes'],2)  # the interrupted attempt neither counts nor breaks
        self.assertEqual(progress['current_hp'],10)
        self.assertTrue(validate(10));self.assertEqual(progress['current_hp'],9);self.assertEqual(progress['stage_history'][0]['consecutive_passes'],3)
        self.assertFalse(validate(10,hp=9))  # the new level starts its own streak
        old=dict(target,curriculum_consecutive_passes=1);state=dict(target=old,current_hp=10,completed_stage_hps=[],updates=5)
        from rl_duel.training import adopt_curriculum
        with self.assertRaises(ValueError):adopt_curriculum(dict(state),target,False)
        adopt_curriculum(state,target,True);self.assertEqual(state['target_history'][0]['consecutive_after'],3)

    def test_hp_ladder_change_needs_approval_and_keeps_current_progress(self):
        from rl_duel.training import adopt_curriculum
        old=dict(curriculum_hp=[10,8,6,5],target_win_rate=.8);new=dict(old,curriculum_hp=[10,9,8,7,6,5])
        progress=dict(target=old,current_hp=10,completed_stage_hps=[],updates=140)
        with self.assertRaises(ValueError):adopt_curriculum(dict(progress),new,False)
        with self.assertRaises(ValueError):adopt_curriculum(dict(progress),dict(new,target_win_rate=.7),True)
        with self.assertRaises(ValueError):adopt_curriculum(dict(progress,current_hp=6,completed_stage_hps=[10,8]),new,True)
        adopt_curriculum(progress,new,True)
        self.assertEqual(progress['target'],new);self.assertEqual(progress['current_hp'],10)
        self.assertEqual(progress['target_history'][0]['before'],[10,8,6,5])
        progress['evaluation_games']=10
        self.assertTrue(advance(progress,dict(games=10,wins=8,unfinished=0,errors=0),dict(new,curriculum_win_rate=.8)));self.assertEqual(progress['current_hp'],9)

    def test_run_lock_prevents_two_writers_and_releases_after_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'run.lock'
            with RunLock(path):
                for _ in range(2):
                    with self.assertRaises(RuntimeError):
                        with RunLock(path):pass
            with self.assertRaises(ValueError):
                with RunLock(path):raise ValueError('stop')
            with RunLock(path):pass

    def test_truncated_trajectory_bootstraps_without_claiming_a_draw_or_win(self):
        rows=[dict(value=.1,reward=0,terminal=False,elapsed=1)]
        advantages(rows,bootstrap=.5,gamma=.9,lam=1)
        self.assertAlmostEqual(rows[0]['return'],.45)

    def test_frozen_opponent_keeps_its_original_eighty_action_cap(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from test_engine import game
        from rl_duel.environment import DuelEnv
        from rl_duel.rollout import legacy_action
        g=game();g.turn=0;env=DuelEnv(game=g);obs=env.observation()
        bot=SimpleNamespace(player=0,turn_key=(g.round,g.turn),turn_actions=80,observe=lambda v:None,select=Mock())
        self.assertEqual(legacy_action(env,bot,obs),dict(type='end'));bot.select.assert_not_called()

    def test_frozen_opponent_recovery_naming_a_wrong_category_is_replaced(self):
        # Reproduces card01 update 3, seed 1000001092: the old Hell AI played D4 naming C8.
        from types import SimpleNamespace
        from test_engine import game,put
        from engine import RuleError
        from rl_duel.environment import DuelEnv
        from rl_duel.rollout import legacy_legal_choice
        g=game();g.turn=1;d4=put(g,1,'D4','hand');put(g,0,'H6','grave')
        put(g,0,'C8','grave',definition=dict(suit='C',category='spell',by=0,until=3,portable=True))
        bad=dict(type='play',card=d4,target_player=0,target_zone='grave',name='C8')
        blind=dict(type='play',card=d4,target_player=0,target_zone='grave',name='H6')
        with self.assertRaisesRegex(RuleError,'回收目標牌種不符'):copy.deepcopy(g).transact(1,bad)
        env=DuelEnv(game=g);view=g.snapshot(1);memory={}
        bot=SimpleNamespace(player=1,memory=memory,candidates=lambda view,limit:[bad,blind],assess=lambda view,a:(5 if a is bad else 1,None))
        # Other blind names are not probed against the hidden grave: the bot ends its turn.
        chosen=legacy_legal_choice(env,bot,view,bad)
        self.assertEqual(chosen,dict(type='end'));self.assertEqual(memory['legality_repairs'][0]['rejected'],bad)
        g.transact(1,chosen)
        g=game();g.turn=1;d4=put(g,1,'D4','hand');put(g,0,'H6','grave');env=DuelEnv(game=g)
        accepted=dict(blind,card=d4);self.assertIs(legacy_legal_choice(env,bot,g.snapshot(1),accepted),accepted)

    def test_refused_blind_guess_forfeits_the_decision_but_other_rejections_still_fail(self):
        # card01 seed 1000024994: C2 named CQ, which a hidden-grave definition made a creature.
        from types import SimpleNamespace
        from rl_duel.rollout import advance
        def setup(zone_visible):
            calls=[]
            env=SimpleNamespace(error=None,truncated=False,trace=[],game=SimpleNamespace(stack=[],operation=None),
                                external_step=lambda actor,action:calls.append((actor,action)) or 'next')
            def step(index,obs):env.error='rejected_action: 回收目標牌種不符';env.truncated=True;env.trace.append(dict(type='rejected'));return None
            env.step=step
            guess=dict(type='play',card='c28',target_player=1,target_zone='grave',name='CQ')
            obs=SimpleNamespace(actor=0,options=[guess],context=dict(phase='plan'),view=dict(players=[dict(grave=[]),dict(grave=[] if zone_visible else None)]))
            return env,obs,calls
        env,obs,calls=setup(False)
        self.assertEqual(advance(env,obs,0),'next');self.assertEqual(calls,[(0,dict(type='end'))])
        self.assertIsNone(env.error);self.assertFalse(env.truncated);self.assertEqual(env.trace[-1]['type'],'guess_rejected')
        env,obs,calls=setup(True)
        self.assertIsNone(advance(env,obs,0));self.assertEqual(calls,[]);self.assertTrue(env.error.startswith('rejected_action'))

    def test_player_tips_punish_an_unused_steal_and_reward_domain_on_a_big_summon(self):
        from test_engine import game,put
        from rl_duel.tips import Tips,big_summon
        g=game();g.turn=0;steal=put(g,0,'S4','hand');taken=put(g,1,'H7','front')
        tips=Tips({0});row=dict();quiet=dict(big=False,frames=[],attack={},enemy_max=None,visible={})
        trace=[dict(actor=0,type='action',action=dict(type='play',card=steal,target=taken))]
        self.assertEqual(tips.acted(g,0,row,trace,dict(type='play'),quiet),[])
        g.move(taken,0,'front');g.cards[taken]['borrowed']=dict(until=g.round,**{'from':1})
        self.assertEqual(tips.observe(g),[])
        g.cards[taken].pop('borrowed');g.move(taken,1,'front')  # end of turn: handed back untouched
        self.assertEqual(tips.observe(g),[(row,-1.,'steal')]);self.assertEqual(tips.counts['steals_returned_unused'],1)
        used=put(g,1,'H8','front');g.move(used,0,'front');g.cards[used]['borrowed']=dict(until=g.round,**{'from':1});tips.observe(g)
        g.cards[used]['attacks']=1;tips.observe(g);g.cards[used].pop('borrowed');g.move(used,1,'front')
        self.assertEqual(tips.observe(g),[(row,-1.,'steal')])  # attacked but still handed back: still a loss
        kept=put(g,1,'H6','front');g.move(kept,0,'front');g.cards[kept]['borrowed']=dict(until=g.round,**{'from':1});tips.observe(g)
        g.move(kept,1,'grave')  # sacrificed / used as material: never goes back
        self.assertEqual(tips.observe(g),[(row,1.,'steal')]);self.assertEqual(tips.counts['steals_kept'],1)
        last=put(g,1,'S7','front');g.move(last,0,'front');g.cards[last]['borrowed']=dict(until=g.round,**{'from':1});tips.observe(g)
        g.winner=0;self.assertEqual(tips.finish(g),[(row,1.,'steal')])  # won with it on the field
        g.winner=None;g.cards[last].pop('borrowed')  # that game is over; reuse the board for S5/SK
        double=put(g,0,'S5','hand');skip=put(g,0,'SK','hand');g.turn=0;key=(g.round,0)
        play=lambda card:[dict(actor=0,type='action',action=dict(type='play',card=card))]
        tips.acted(g,0,row,play(double),dict(type='play'),quiet);self.assertEqual(tips.observe(g),[])  # same turn: still pending
        g.turn=1;self.assertEqual(tips.observe(g),[(row,-1.,'double_attack')])  # turn over, opponent alive
        g.turn=0;g.round+=1;tips.acted(g,0,row,play(skip),dict(type='play'),quiet)
        g.round+=1;self.assertEqual(tips.observe(g),[])  # skipped opponent: our extra turn
        g.winner=0;self.assertEqual(tips.finish(g),[(row,1.,'skip')]);self.assertEqual(tips.counts['skips_lethal'],1)
        g.winner=None;g.stack=[]
        nine=put(g,1,'H9','hand');g.stack=[dict(id='f1',kind='summon',actor=1,card=nine,cancelled=False)]
        self.assertTrue(big_summon(g,1));self.assertFalse(big_summon(g,0))
        self.assertEqual(tips.acted(g,0,row,[],dict(type='release_domain'),dict(quiet,big=True)),[(row,1.,'domain')])

    def test_club_six_ban_and_a_shake_that_destroys_two_earn_bonuses(self):
        from test_engine import game,put
        from rl_duel.tips import Tips
        g=game();g.turn=1;tips=Tips({0});row=dict()
        strong=put(g,0,'S9','front');six=put(g,0,'C6','hand');view=g.snapshot(0)
        act=lambda action:tips.acted(g,0,row,[dict(actor=0,type='action',action=action)],dict(type='play'),Tips.before(g,0,view))
        self.assertEqual(act(dict(type='play',card=six)),[])  # nothing on the enemy field could attack
        a=put(g,1,'D7','front');b=put(g,1,'H4','front')
        self.assertEqual(act(dict(type='play',card=six)),[(row,1.,'club_six')]);self.assertEqual(tips.counts['club_six_blocks_live'],1)
        g.turn=0;shake=put(g,0,'C5','hand')
        self.assertEqual(act(dict(type='play',card=shake,target=strong)),[])  # two enemy monsters: allowed
        self.assertEqual(tips.observe(g),[])  # judged only when the turn is over
        g.move(a,1,'grave');g.move(b,1,'grave');g.turn=1
        self.assertEqual(tips.observe(g),[(row,1.,'shake')]);self.assertEqual(tips.counts['shake_kills'],2)
        c=put(g,1,'D8','front');d=put(g,1,'H3','front');g.turn=0;g.round+=1
        act(dict(type='play',card=shake,target=strong));g.move(c,1,'grave');g.turn=1
        self.assertEqual(tips.observe(g),[]);self.assertEqual(tips.counts['shakes_multi_kill'],1)  # one kill: no bonus

    def test_player_tips_for_buffs_club_six_and_saving_negations(self):
        from test_engine import game,put
        from rl_duel.tips import Tips
        g=game();g.turn=0;tips=Tips({0});row=dict()
        strong=put(g,0,'S9','front');weak=put(g,0,'H6','front');put(g,1,'D7','front')
        buff=put(g,0,'H5','hand');six=put(g,0,'C6','hand');negate=put(g,0,'H2','hand');hj=put(g,1,'HJ','back');other=put(g,1,'S3','hand')
        view=g.snapshot(0);pre=Tips.before(g,0,view)
        self.assertGreater(pre['attack'][strong],pre['enemy_max']);self.assertLess(pre['attack'][weak],pre['enemy_max'])
        act=lambda action:tips.acted(g,0,row,[dict(actor=0,type='action',action=action)],dict(type=action['type']),pre)
        self.assertEqual(act(dict(type='play',card=buff,target=strong,mode='spear')),[(row,-1.,'buff')])  # already above every enemy
        self.assertEqual(act(dict(type='play',card=buff,target=weak,mode='spear')),[])
        self.assertEqual(act(dict(type='summon',card=six)),[(row,-1.,'club_six')])
        shake=put(g,0,'C5','hand')
        self.assertEqual(act(dict(type='play',card=shake,target=strong)),[(row,-1.,'shake')])  # one enemy monster: wasted
        pre=Tips.before(g,0,view);pre['enemy_count']=2
        self.assertEqual(act(dict(type='play',card=shake,target=strong)),[])
        pre=Tips.before(g,0,view)
        g.stack=[dict(id='f9',kind='play',actor=1,card=hj,base='HJ'),dict(id='f8',kind='play',actor=1,card=other,base='S3')]
        pre=Tips.before(g,0,view)
        self.assertEqual(act(dict(type='play',card=negate,frame='f9')),[(row,1.,'negation')])  # saved for the holy backlash
        self.assertEqual(act(dict(type='play',card=negate,frame='f8')),[]);self.assertEqual(tips.counts['negations_elsewhere'],1)  # counted, not penalized
        self.assertEqual(act(dict(type='play',card=negate,target=hj)),[])  # face-down to us: not judged
        self.assertEqual(tips.counts['negations_on_hj_hq'],1);self.assertEqual(tips.counts['club_six_summoned'],1)

    def test_an_own_turn_that_spends_hand_cards_without_damage_costs_its_plays(self):
        from test_engine import game,put
        from rl_duel.tips import Tips
        g=game();g.turn=0;tips=Tips({0});first=dict();second=dict()
        draw=put(g,0,'H3','hand');junk=put(g,0,'D3','hand');cost=put(g,0,'S5','hand')
        self.assertEqual(tips.close_turns(g),[])  # opens our turn window
        pre=Tips.before(g,0,g.snapshot(0))
        tips.spent(g,0,first,[dict(actor=0,type='action',action=dict(type='play',card=draw))],pre)
        tips.spent(g,0,second,[dict(actor=0,type='action',action=dict(type='play',card=junk,cost=[cost]))],pre)
        tips.spent(g,0,dict(),[dict(actor=0,type='action',action=dict(type='summon',card=put(g,0,'H7','hand')))],pre)  # setup: not spending
        g.turn=1;self.assertEqual(tips.close_turns(g),[(first,-.5,'hold'),(second,-.5,'hold')])
        self.assertEqual((tips.counts['turns_spent_no_damage'],tips.counts['cards_spent_no_damage']),(1,3))
        g.turn=0;g.round+=1;tips.close_turns(g);hp=g.players[1]['hp']
        tips.spent(g,0,first,[dict(actor=0,type='action',action=dict(type='play',card=put(g,0,'C3','hand')))],Tips.before(g,0,g.snapshot(0)))
        g.players[1]['hp']=hp-2;g.turn=1
        self.assertEqual(tips.close_turns(g),[])  # the cards hurt the enemy: fine

    def test_decision_time_advice_flags_options_and_its_loss_lowers_them(self):
        from types import SimpleNamespace
        from test_engine import game,put
        from rl_duel.tips import Tips
        from rl_duel.ppo import PPO,packed
        g=game();g.turn=0;tips=Tips({0})
        strong=put(g,0,'S9','front');put(g,1,'D7','front');six=put(g,0,'C6','hand');buff=put(g,0,'H5','hand')
        view=g.snapshot(0);pre=Tips.before(g,0,view)
        options=[dict(type='summon',card=six),dict(type='play',card=buff,_plans=[dict(type='play',card=buff,target=strong,mode='spear')]),dict(type='end')]
        obs=SimpleNamespace(context=dict(phase='root'),options=options,view=view)
        # The club-six summon left the prohibitions on 2026-11-09 (encouraged instead, user decision); only the buff is ruled out.
        self.assertEqual(tips.advise(g,obs,pre),[1])
        self.assertEqual(tips.advise(g,SimpleNamespace(context=dict(phase='root'),options=options[1:2],view=view),pre),[])  # never rule out everything
        model=PolicyValue(32);rows=self.rows(model)
        for row in rows:row['advice']=[0] if len(row['actions'])>1 else []
        trainer=PPO(model,lr=1e-2,epochs=1,minibatch=8);trainer.advice=2.
        before=float(PPO.advice_loss(rows,packed(model,rows,full=True)[3]))
        for _ in range(20):trainer.update(rows)
        self.assertLess(float(PPO.advice_loss(rows,packed(model,rows,full=True)[3])),before)

    def test_cost_discards_follow_the_card_power_tiers(self):
        from test_engine import game,put
        from rl_duel.tips import Tips
        g=game();tips=Tips({0});row=dict()
        h2=put(g,0,'H2','hand');s5=put(g,0,'S5','hand');d2=put(g,0,'D2','hand');seven=put(g,0,'H7','hand')
        view=g.snapshot(0);options=[dict(type='select_cost',value=u) for u in (h2,d2,s5,seven)]
        self.assertEqual(tips.discard(row,view,options,0),[(row,-1.,'discard')])  # threw away a T0 while a T3 was allowed
        self.assertEqual(tips.discard(row,view,options,2),[])  # the weakest listed card
        self.assertEqual(tips.discard(row,view,options,3),[])  # creatures are not judged
        self.assertEqual(tips.discard(row,view,options[:2],1),[])  # D2 was the weakest allowed
        self.assertEqual((tips.counts['discards'],tips.counts['discards_too_strong']),(3,1))

    def test_stop_request_is_unfinished_without_a_fake_terminal_reward(self):
        from rl_duel.rollout import episode
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);checkpoint=folder/'model.pt';save(checkpoint,PolicyValue(32))
            stop=folder/'stop.request';stop.touch()
            result=episode(dict(seed=991,seat=0,hp=10,mode='self',checkpoint=str(checkpoint),stop_file=str(stop)))
            self.assertTrue(result['result']['unfinished']);self.assertFalse(result['result']['learner_win'])
            self.assertEqual(result['result']['error'],'stop_requested');self.assertEqual(result['rows'],[])


if __name__=='__main__':unittest.main()
