"""PPO.update_packed's KL statistics (2026-11-14): rows the proximal policy has nearly given up (importance weight
below PPO.KL_MIN_IMPORTANCE, decoupled updates) stay in the objective but are left out of approx_kl, which also reports
its minibatch median. Synthetic rows on a small card network: no engine, no checkpoint."""
import copy
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.features import STATE_DIM,ACTION_DIM
from rl_duel.network import build
from rl_duel.ppo import PPO


def rows(model,count=160,seed=3):
    """Random decisions with the model's own log-probabilities as the sampling ones (no lag)."""
    gen=np.random.default_rng(seed);out=[]
    with torch.no_grad():
        for _ in range(count):
            k=int(gen.integers(2,6));state=gen.normal(0,.3,STATE_DIM).astype(np.float32);actions=gen.normal(0,.3,(k,ACTION_DIM)).astype(np.float32)
            logits,_=model(torch.from_numpy(state[None]),torch.from_numpy(actions),torch.zeros(k,dtype=torch.long))
            choice=int(gen.integers(k));logp=float(torch.log_softmax(logits,0)[choice])
            out.append(dict(state=state,actions=actions,choice=choice,logp=logp,advantage=float(gen.normal()),**{'return':float(np.clip(gen.normal(0,.6),-1,1))}))
    return out


class KLStatistics(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(0);self.model=build('card_attention',dict(width=32,layers=1,heads=2)).eval();self.rows=rows(self.model)

    def ppo(self):
        net=copy.deepcopy(self.model).train()
        return PPO(net,lr=1e-4,clip=.2,entropy=.01,value_weight=.5,epochs=1,minibatch=32,dual_clip=3.,max_grad_norm=1.)

    def test_given_up_rows_leave_the_kl_statistics_but_not_the_objective(self):
        torch.manual_seed(1);clean=self.ppo().update_packed([dict(r) for r in self.rows],decoupled=True)
        self.assertEqual(clean['kl_rows_excluded'],0);self.assertLess(clean['approx_kl'],.1);self.assertIn('approx_kl_median',clean)
        # the same rows, five of them sampled at a probability e^9 above what the (identical) proximal policy gives:
        # a lagged sample the learner has nearly given up
        odd=[dict(r) for r in self.rows]
        for r in odd[::32]:r['logp']=r['logp']+9.
        torch.manual_seed(1);ppo=self.ppo();stats=ppo.update_packed([dict(r) for r in odd],decoupled=True)
        self.assertEqual(stats['kl_rows_excluded'],5)
        self.assertTrue(np.isfinite(stats['approx_kl']) and stats['approx_kl']<.1,stats['approx_kl'])
        self.assertTrue(np.isfinite(stats['approx_kl_median']))
        self.assertLess(stats['importance_mean'],clean['importance_mean'])  # their importance weight (e^-9) is still applied
        # statistics only: with the cut switched off the update is bit-for-bit the same, the rows just count in the KL
        torch.manual_seed(1);plain=self.ppo();plain.KL_MIN_IMPORTANCE=0.;same=plain.update_packed([dict(r) for r in odd],decoupled=True)
        self.assertEqual(same['kl_rows_excluded'],0)
        for (name,a),(_,b) in zip(ppo.model.state_dict().items(),plain.model.state_dict().items()):
            self.assertTrue(torch.equal(a,b),name)
        for key in ('policy_loss','value_loss','entropy','clip_fraction','gradient_norm','lag_kl','importance_mean'):
            self.assertAlmostEqual(stats[key],same[key],places=6,msg=key)

    def test_plain_updates_are_unchanged(self):
        odd=[dict(r) for r in self.rows]
        for r in odd[::32]:r['logp']=r['logp']+9.
        torch.manual_seed(1);stats=self.ppo().update_packed(odd)
        self.assertNotIn('kl_rows_excluded',stats);self.assertIn('approx_kl_median',stats)
        self.assertGreater(stats['approx_kl'],.1)  # the plain estimator still counts them: that is the old behaviour


if __name__=='__main__':unittest.main()
