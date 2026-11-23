import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need an RL environment')
import numpy as np
from rl_duel.ppo import advantages
from rl_duel.protocol import LEGACY,DEFAULT,resolve_protocol,discount_steps
from rl_duel.training import save_rollout
from rl_duel.automation import training_command
from rl_duel.analysis import DEFAULT_MIX


def row(*,elapsed=10,step=1,reward=0.,terminal=False,value=0.):
    return dict(elapsed=elapsed,decision_steps=step,reward=reward,terminal=terminal,value=value)


class CreditAssignment(unittest.TestCase):
    def test_engine_event_frequency_does_not_change_decision_credit(self):
        slow=[row() for _ in range(25)]+[row(reward=1,terminal=True)]
        fast=copy.deepcopy(slow)
        for entry in fast:entry['elapsed']=1
        advantages(slow);advantages(fast)
        self.assertAlmostEqual(slow[0]['advantage'],(.999*.99)**25,places=12)
        self.assertEqual([r['return'] for r in slow],[r['return'] for r in fast])
        legacy=copy.deepcopy(slow);advantages(legacy,gamma=.999,lam=.95,clock='engine')
        self.assertAlmostEqual(legacy[0]['advantage'],(.999*.95)**250,places=16)
        self.assertGreater(slow[0]['advantage']/legacy[0]['advantage'],100000)

    def test_lambda_one_equals_discounted_monte_carlo_with_a_critic(self):
        rows=[row(value=.2,reward=.1),row(value=-.3,reward=.4),row(value=.8,reward=1,terminal=True)]
        advantages(rows,gamma=.9,lam=1)
        self.assertAlmostEqual(rows[0]['return'],.1+.9*.4+.9**2)
        self.assertAlmostEqual(rows[1]['return'],.4+.9)
        self.assertAlmostEqual(rows[2]['return'],1)

    def test_extra_target_and_cost_selections_do_not_reduce_credit(self):
        original=[row(value=.2),row(reward=1,terminal=True,value=.4)]
        expanded=[row(value=.2,step=0,elapsed=0),row(value=.7,step=0,elapsed=0),*copy.deepcopy(original)]
        advantages(original);advantages(expanded)
        self.assertAlmostEqual(expanded[0]['return'],original[0]['return'])

    def test_pass_is_a_real_decision_even_when_engine_version_did_not_change(self):
        rows=[row(elapsed=0,step=1),row(reward=1,terminal=True)]
        advantages(rows,gamma=.9,lam=.99)
        self.assertAlmostEqual(rows[0]['advantage'],.9*.99)
        self.assertEqual(discount_steps(dict(elapsed=20,decision_steps=0)),0)

    def test_truncation_bootstraps_on_the_same_clock_and_terminal_does_not(self):
        rows=[row(value=.1,elapsed=250)];advantages(rows,bootstrap=.6,gamma=.9)
        self.assertAlmostEqual(rows[0]['return'],.54)
        terminal=[row(value=.1,reward=1,terminal=True)];advantages(terminal,bootstrap=100,gamma=.9)
        self.assertAlmostEqual(terminal[0]['return'],1)

    def test_discounted_potential_shaping_telescopes_on_decision_clock(self):
        gamma=.9;potentials=[.2,.3,.4];rows=[]
        for n,potential in enumerate(potentials):
            terminal=n==2
            reward=(-potential+1) if terminal else gamma*potentials[n+1]-potential
            rows.append(row(reward=reward,terminal=terminal))
        advantages(rows,gamma=gamma,lam=1)
        self.assertAlmostEqual(rows[0]['return'],gamma**2-potentials[0])

    def test_legacy_recipe_is_preserved_unless_change_is_explicitly_reviewed(self):
        self.assertEqual(resolve_protocol(resuming=True),LEGACY)
        self.assertEqual(resolve_protocol(),DEFAULT)
        with self.assertRaises(ValueError):resolve_protocol(resuming=True,clock='decision',lam=.99)
        self.assertEqual(resolve_protocol(resuming=True,clock='decision',lam=.99,allow_change=True),DEFAULT)
        for invalid in (float('nan'),1.1,-.1):
            with self.assertRaises(ValueError):resolve_protocol(lam=invalid)

    def test_automation_passes_collection_and_credit_recipe_to_the_actual_worker(self):
        settings=dict(episodes_per_update=64,workers=8,gae_clock='decision',gae_lambda=.99,gamma=.999)
        config=dict(learning_rate=.0003,entropy_coefficient=.01,opponent_weights=dict(DEFAULT_MIX))
        command=training_command(Path('run'),settings,config,10,'cuda',training_migration=True)
        for flag,value in (('--episodes-per-update','64'),('--workers','8'),('--gae-clock','decision'),('--gae-lambda','0.99')):
            self.assertEqual(command[command.index(flag)+1],value)
        self.assertIn('--allow-training-migration',command)

    def test_saved_rollout_preserves_both_time_scales(self):
        entry=row(elapsed=17,step=1);entry.update(state=np.zeros(2),actions=np.zeros((1,3)),choice=0,logp=0)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'rows.npz';save_rollout(path,[entry])
            with np.load(path,allow_pickle=False) as data:
                self.assertEqual(data['elapsed'].tolist(),[17]);self.assertEqual(data['decision_steps'].tolist(),[1])


if __name__=='__main__':unittest.main()
