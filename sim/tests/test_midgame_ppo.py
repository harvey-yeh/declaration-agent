import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

SIM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SIM))
import midgame_ppo as pilot
from replay_journal import engine_state
from engine import Game


class MidgamePPO(unittest.TestCase):
    def test_ratio_counts_background_games_and_is_deterministic(self):
        indices=pilot.course_indices(256,.1,27,total=320)
        self.assertEqual(len(indices),32);self.assertTrue(all(0<=i<256 for i in indices))
        self.assertEqual(indices,pilot.course_indices(256,.1,27,total=320))
        self.assertNotEqual(indices,pilot.course_indices(256,.1,28,total=320))

    def test_zero_share_and_invalid_share(self):
        self.assertEqual(pilot.course_indices(20,0,10),set())
        with self.assertRaises(ValueError):pilot.course_indices(20,.3,10)

    def test_user_pause_and_disabled_config_are_respected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);run=root/'main';folder=root/'pilot';run.mkdir();folder.mkdir()
            plan=dict(source_run=str(run))
            pilot.write_json(run/'status.json',dict(status='training'));pilot.write_json(folder/'config.json',dict(enabled=True))
            self.assertFalse(pilot.stopped(folder,plan))
            (run/'pause.request').touch();self.assertTrue(pilot.stopped(folder,plan));(run/'pause.request').unlink()
            pilot.write_json(run/'status.json',dict(status='paused_by_user'));self.assertTrue(pilot.stopped(folder,plan))
            pilot.write_json(run/'status.json',dict(status='training'));pilot.write_json(folder/'config.json',dict(enabled=False))
            with self.assertRaises(pilot.UserPaused):pilot.check_stop(folder,plan)

    def test_cooperative_reload_keeps_its_marker_but_user_pause_cancels_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);main=root/'main';folder=root/'pilot';main.mkdir();folder.mkdir()
            plan=dict(source_run=str(main));pilot.write_json(main/'status.json',dict(status='training'))
            pilot.write_json(folder/'config.json',dict(enabled=False,reload_pending=True,notify_errors=False))
            self.assertEqual(pilot.pause_control(folder,plan),'reloading')
            self.assertTrue(pilot.read(folder/'config.json')['reload_pending'])
            (main/'pause.request').touch();self.assertEqual(pilot.pause_control(folder,plan),'paused_by_user')
            self.assertFalse(pilot.read(folder/'config.json')['reload_pending'])

    def test_trainer_parser_preserves_ppo_recipe(self):
        status=pilot.read(SIM/'runs/ygo03/status.json');recipe=status['recipe'];before=copy.deepcopy(recipe)
        args=pilot.trainer_arguments('ygo03',recipe)
        for field in ('learning_rate','epochs','minibatch','clip','dual_clip','max_grad_norm','value_weight','amp','critic','ema'):
            self.assertEqual(getattr(args,field),recipe[field])
        self.assertEqual(args.encourage_rules,['club_six','double_attack','skip'])
        self.assertEqual(args.guided_tries,0);self.assertEqual(args.eval_workers,0);self.assertTrue(args.sync)
        self.assertEqual(args.gpu_memory_fraction,.35)
        self.assertEqual(recipe,before)

    def test_trace_export_is_opt_in_and_does_not_change_results(self):
        results=[]
        # Since the v1.12.1 build a failed or unfinished game always carries its trace (failure diagnosis), so the opt-in
        # check needs a game that finishes; a decision-limited game checks the new rule.
        for enabled in (False,True):
            runner=pilot.xz_engine.Runner(1);runner.record_trace=enabled
            runner.start([71881],[8],[0],[False],.05,4000)
            while runner.active():
                batch=runner.batch();n=len(batch['counts']);runner.act([0]*n,[0.]*n,[0.]*n)
            game=runner.collect()[0];results.append(game['result'])
            self.assertFalse(game['result'].get('unfinished') or game['result'].get('error'),game['result'])
            self.assertEqual('trace' in game,enabled);self.assertEqual('final_state' in game,enabled)
        self.assertEqual(results[0],results[1])
        runner=pilot.xz_engine.Runner(1);runner.start([71881],[8],[0],[False],.05,1)
        while runner.active():
            batch=runner.batch();n=len(batch['counts']);runner.act([0]*n,[0.]*n,[0.]*n)
        limited=runner.collect()[0]
        if limited['result'].get('unfinished') or limited['result'].get('error'):self.assertIn('trace',limited)

    def test_fresh_executed_commands_replay_from_the_midgame(self):
        game=Game(991);game.add_player('A','a');game.add_player('B','b')
        while game.stack:game.timer(game.stack[-1]['deadline']+.001)
        initial=engine_state(game);cpp=pilot.xz_engine.Game.from_state(initial)
        action=dict(type='end');cpp.transact(0,action)
        final=cpp.state()
        record=dict(initial_state=initial,commands=[dict(type='action',actor=0,action=action)],final_state=final,
                    result=dict(hp=[p['hp'] for p in final['players']]))
        self.assertEqual(pilot.verify_replay(record),1)
        bad=copy.deepcopy(record);bad['result']['hp'][0]+=1
        with self.assertRaisesRegex(ValueError,'HP mismatch'):pilot.verify_replay(bad)

    def test_last_finished_game_is_harvested_after_runner_becomes_inactive(self):
        class FinalRunner:
            def __init__(self,*args):self.live=False;self.finished=[]
            def set_hell(self,*args):pass
            def start(self,seeds,hps,seats,*args):self.seed=seeds[0];self.live=True
            def active(self):return int(self.live)
            def batch(self):return dict(counts=[1])
            def act(self,*args):
                self.live=False
                self.finished=[dict(result=dict(seed=self.seed,winner=0,error=None,unfinished=False),failure='',trace=[],final_state={},versus=False)]
            def collect(self):done=self.finished;self.finished=[];return done
        trainer=SimpleNamespace(args=SimpleNamespace(versus_share=0,cpp_hell_budget=.5,cpp_hell_step=.00089,shaping=.05,enemy_hp_share=0),
            model=object(),rng=__import__('random').Random(3),advice_on=False,offer_rules=0,per_turn_rules=0,enemy_hp_extra=lambda:2)
        plan=dict(games_per_update=1,hell_games_per_update=0,train_seed_start=1,share=0,stage=0,hp=8,threads=1,concurrent=1,source_update=7)
        with tempfile.TemporaryDirectory() as tmp,patch.object(pilot.xz_engine,'Runner',FinalRunner),patch.object(pilot,'check_stop'),\
             patch.object(pilot,'publish'),patch.object(pilot.yt,'infer_batch',return_value=([0],[0.],[0.],[0])),\
             patch.object(pilot.yt,'game_trajectories',return_value=[]):
            items,hell,summary=pilot.collect(trainer,plan,'A',0,None,Path(tmp))
        self.assertEqual(len(items),1);self.assertEqual(summary['games'],1);self.assertEqual(hell,[])


if __name__=='__main__':unittest.main()
