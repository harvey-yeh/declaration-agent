import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional device tests need an RL environment')
import numpy as np
import torch
from torch.distributions import Categorical
from rl_duel.devices import resolve,runtime_changes
from rl_duel.network import PolicyValue
from rl_duel.ppo import PPO,packed,advantages
from rl_duel.features import STATE_DIM,ACTION_DIM
from rl_duel.checkpoint import save,load,weight_hash,optimizer_hash


def samples(model,count=7):
    rng=np.random.default_rng(43);result=[]
    for n in range(count):
        state=rng.normal(0,.1,STATE_DIM).astype(np.float32);actions=rng.normal(0,.1,(1+n*2,ACTION_DIM)).astype(np.float32)
        dist,value=model.distribution(state,actions);choice=n%len(actions)
        row=dict(state=state,actions=actions,choice=choice,logp=float(dist.log_prob(torch.tensor(choice,device=next(model.parameters()).device)).detach().cpu()),
                 value=float(value.detach().cpu()),reward=1 if n%2 else -1,terminal=True,elapsed=1)
        advantages([row]);result.append(row)
    return result


class Devices(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(8)
    def test_explicit_cpu_does_not_probe_or_initialize_cuda(self):
        with patch('torch.cuda.is_available',side_effect=AssertionError('CPU must not probe CUDA')):
            self.assertEqual(resolve('cpu').type,'cpu')
    def test_auto_fallback_and_explicit_cuda_failure_are_distinct(self):
        with patch('torch.cuda.is_available',return_value=False):
            self.assertEqual(resolve('auto').type,'cpu')
            with self.assertRaises(RuntimeError):resolve('cuda')
    def test_migration_keeps_features_rules_and_actions_protected(self):
        before={'features.py':'same','ppo.py':'old','training.py':'old'}
        after={'features.py':'same','ppo.py':'new','training.py':'new','devices.py':'added'}
        with self.assertRaises(ValueError):runtime_changes(before,after)
        self.assertEqual(set(runtime_changes(before,after,True)),{'ppo.py','training.py','devices.py'})
        after['features.py']='changed'
        with self.assertRaises(ValueError):runtime_changes(before,after,True)
    def test_vectorized_probabilities_entropy_and_gradients_match_reference(self):
        model=PolicyValue(32);rows=samples(model)
        actual,entropy,values=packed(model,rows)
        reference_logs=[];reference_entropy=[];reference_values=[]
        for row in rows:
            dist,value=model.distribution(row['state'],row['actions'])
            reference_logs.append(dist.log_prob(torch.tensor(row['choice'])));reference_entropy.append(dist.entropy());reference_values.append(value)
        expected=torch.stack(reference_logs);expected_entropy=torch.stack(reference_entropy)
        torch.testing.assert_close(actual,expected,atol=1e-6,rtol=1e-6)
        torch.testing.assert_close(entropy,expected_entropy,atol=1e-6,rtol=1e-6)
        params=list(model.parameters())
        first=torch.autograd.grad(actual.mean()+entropy.mean()+values.mean(),params,retain_graph=True)
        second=torch.autograd.grad(expected.mean()+expected_entropy.mean()+torch.stack(reference_values).mean(),params)
        for a,b in zip(first,second):torch.testing.assert_close(a,b,atol=2e-6,rtol=2e-5)


@unittest.skipUnless(torch.cuda.is_available(),'CUDA hardware/build not available')
class CUDA(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(8);resolve('cuda')
    def test_cpu_and_cuda_outputs_and_optimizer_step_agree(self):
        cpu=PolicyValue(32);gpu=copy.deepcopy(cpu).to('cuda');rows=samples(cpu)
        a=packed(cpu,rows);b=packed(gpu,rows)
        for x,y in zip(a,b):torch.testing.assert_close(x,y.cpu(),atol=2e-5,rtol=2e-5)
        p=PPO(cpu,epochs=1,minibatch=4);q=PPO(gpu,epochs=1,minibatch=4)
        torch.manual_seed(23);p.update(copy.deepcopy(rows));torch.manual_seed(23);q.update(copy.deepcopy(rows))
        for (name,x),(_,y) in zip(cpu.named_parameters(),gpu.named_parameters()):
            # A uniform logit offset is a softmax gauge: numerical zero-gradient
            # residuals can move its Adam bias without changing the policy.
            if name=='action_bias.bias':continue
            torch.testing.assert_close(x,y.cpu(),atol=5e-5,rtol=5e-4)
        after_cpu=packed(cpu,rows);after_gpu=packed(gpu,rows)
        for x,y in zip(after_cpu,after_gpu):torch.testing.assert_close(x,y.cpu(),atol=3e-5,rtol=3e-5)
    def test_cuda_checkpoint_roundtrip_preserves_optimizer_and_rng(self):
        gpu=PolicyValue(32).to('cuda');trainer=PPO(gpu,epochs=1,minibatch=4);trainer.update(samples(gpu))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'gpu.pt';save(path,gpu,trainer,dict(updates=12))
            before=weight_hash(gpu);cpu,payload=load(path)
            self.assertEqual(weight_hash(cpu),before);self.assertEqual(payload['progress']['updates'],12)
            self.assertIsNotNone(payload['cuda_rng'])
            restored=PolicyValue(32).to('cuda');other=PPO(restored,epochs=1,minibatch=4)
            load(path,other,restore_rng=True)
            self.assertEqual(weight_hash(restored),before)
            self.assertEqual(optimizer_hash(other.optimizer),optimizer_hash(trainer.optimizer))
            for state in other.optimizer.state.values():
                self.assertEqual(state['exp_avg'].device.type,'cuda');self.assertEqual(state['exp_avg_sq'].device.type,'cuda')
            cpu_trainer=PPO(cpu,epochs=1,minibatch=4);load(path,cpu_trainer,restore_rng=True)
            self.assertEqual(optimizer_hash(cpu_trainer.optimizer),optimizer_hash(trainer.optimizer))
            for state in cpu_trainer.optimizer.state.values():self.assertEqual(state['exp_avg'].device.type,'cpu')


if __name__=='__main__':unittest.main()
