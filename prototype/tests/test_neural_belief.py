import importlib.util
from pathlib import Path
import tempfile
import unittest
if importlib.util.find_spec('torch') is None:raise unittest.SkipTest('Optional neural tests need .rl-venv')
import numpy as np
import torch
from rl_duel.network import CardNet,BELIEF_ZONES
from rl_duel.features import STATE_DIM,ACTION_DIM
from rl_duel.ppo import PPO,advantages,packed
from rl_duel.checkpoint import save,load,weight_hash,state_hash
from rl_duel.environment import DuelEnv
from rl_duel.rollout import hidden_labels
from rl_duel.features import CODE_INDEX
from rl_duel import rounds


def samples(model,count=24,seed=5):
    rng=np.random.default_rng(seed);rows=[]
    for n in range(count):
        state=rng.normal(0,.3,STATE_DIM).astype(np.float32);actions=rng.normal(0,.3,(1+n%4,ACTION_DIM)).astype(np.float32)
        hand=sorted(rng.choice(52,5,replace=False).tolist());state[:52]=0;state[np.asarray(hand)]=1.  # a learnable label
        dist,value=model.distribution(state,actions);choice=n%len(actions)
        rows.append(dict(state=state,actions=actions,choice=choice,logp=float(dist.log_prob(torch.tensor(choice))),value=float(value),
                         reward=1. if n%2 else -1.,terminal=True,elapsed=1,decision_steps=1,belief=(hand,[])))
    for row in rows:advantages([row],upgo=True)
    return rows


def old_checkpoint(path,model,trainer):
    """A checkpoint as written before the belief head existed."""
    save(path,model,trainer);raw=torch.load(path,weights_only=True)
    raw['model']={k:v for k,v in raw['model'].items() if not k.startswith('belief.')}
    kept=len(list(model.parameters()))-len(list(model.belief.parameters()))
    group=raw['optimizer']['param_groups'][0];group['params']=list(range(kept))
    raw['optimizer']['state']={k:v for k,v in raw['optimizer']['state'].items() if k<kept}
    raw['weight_hash']=state_hash(raw['model']);torch.save(raw,path)


class Belief(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(3)

    def test_old_checkpoints_gain_a_fixed_seed_head_and_keep_policy_and_adam(self):
        model=CardNet(32,1,2);trainer=PPO(model,minibatch=8);trainer.update(samples(model))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'old.pt';old_checkpoint(path,model,trainer)
            restored,payload=load(path);self.assertTrue(payload['added_heads']);self.assertTrue(all(k.startswith('belief.') for k in payload['added_heads']))
            torch.manual_seed(99);fresh=CardNet(32,1,2)
            for a,b in zip(restored.belief.parameters(),fresh.belief.parameters()):self.assertTrue(torch.equal(a,b))  # same head whatever the RNG
            rows=samples(model,6,seed=9)
            np.testing.assert_allclose(packed(restored,rows)[0].detach().numpy(),packed(model,rows)[0].detach().numpy(),atol=1e-6)
            resumed=PPO(restored,minibatch=8);load(path,resumed)
            moments=[resumed.optimizer.state[p]['exp_avg'] for p in list(restored.parameters())[:3]]
            self.assertTrue(all(m.abs().sum()>0 for m in moments))  # Adam moments of the kept weights survive
            resumed.belief=.5;result=resumed.update(samples(restored));self.assertGreater(result['belief_loss'],0)

    def test_network_changes_resume_only_as_an_added_head(self):
        from rl_duel.devices import runtime_changes
        new={'network.py':'b','ppo.py':'b'};old={'network.py':'a','ppo.py':'a'}
        with self.assertRaises(ValueError):runtime_changes(old,new,allow=True)
        self.assertEqual(runtime_changes(old,new,allow=True,also=('network.py',)),['network.py','ppo.py'])
        with self.assertRaises(ValueError):runtime_changes(old,new,allow=False,also=('network.py',))

    def test_unknown_missing_weights_still_fail(self):
        model=CardNet(32,1,2)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'broken.pt';save(path,model);raw=torch.load(path,weights_only=True)
            raw['model']={k:v for k,v in raw['model'].items() if not k.startswith('critic.')};raw['weight_hash']=state_hash(raw['model']);torch.save(raw,path)
            with self.assertRaises(RuntimeError):load(path)

    def test_belief_loss_learns_and_is_off_by_default(self):
        model=CardNet(32,1,2);trainer=PPO(model,lr=3e-3,epochs=4,minibatch=8);head=[p.clone() for p in model.belief.parameters()]
        result=trainer.update(samples(model));self.assertEqual(result['belief_loss'],0.)
        self.assertTrue(all(torch.equal(a,b) for a,b in zip(head,model.belief.parameters())))  # weight 0: the head is untouched
        trainer.belief=1.;first=trainer.update(samples(model))
        for _ in range(15):last=trainer.update(samples(model))
        self.assertLess(last['belief_loss'],first['belief_loss']);self.assertGreater(last['belief_hand_recall'],first['belief_hand_recall'])

    def test_value_refit_moves_only_the_critic(self):
        model=CardNet(32,1,2);trainer=PPO(model,epochs=1,minibatch=8);rows=samples(model)
        before={k:v.clone() for k,v in model.state_dict().items()}
        trainer.value_epochs=2;loss=trainer.value_pass(rows);self.assertGreater(loss,0)
        changed={k.split('.')[0] for k,v in model.state_dict().items() if not torch.equal(v,before[k])}
        self.assertEqual(changed,{'critic'})

    def test_labels_are_the_opponents_real_cards(self):
        env=DuelEnv(seed=41,hp=10,seat=0);game=env.game;obs=env.observation()
        labels=hidden_labels(game,obs.actor);opponent=game.players[1-obs.actor]
        self.assertEqual(len(labels),len(BELIEF_ZONES))
        self.assertEqual(labels[0],sorted(CODE_INDEX[game.cards[u]['base']] for u in opponent['hand']))
        self.assertTrue(labels[0])

    def test_rounds_offer_value_and_belief_changes(self):
        ranked={c['key']:c for c in rounds.rank(dict(rounds.BASE_RECIPE),{},{},1,0)}
        self.assertEqual(ranked['value_up']['recipe']['value_weight'],1.);self.assertEqual(ranked['value_extra']['recipe']['value_epochs'],1)
        self.assertEqual(ranked['belief_on']['recipe']['belief'],.5);self.assertNotIn('belief_up',ranked);self.assertNotIn('belief_off',ranked)
        command=rounds.command(ranked['belief_on']['recipe'],5,'cpu',every=20,resume=Path('x'))
        self.assertEqual(command[command.index('--belief')+1],'0.5');self.assertEqual(command[command.index('--value-epochs')+1],'0')
        legacy=rounds.flags({k:v for k,v in rounds.BASE_RECIPE.items() if k not in ('belief','value_epochs')})
        self.assertEqual(legacy[legacy.index('--belief')+1],'0.0')


class UserSolo(unittest.TestCase):
    def test_user_solo_runs_after_the_queue_with_its_recipe_and_counts_down(self):
        import json
        state=dict(recipe=dict(rounds.BASE_RECIPE,tips=.2),stagnant=1,queue=['belief_on'],user_solo=dict(rounds=3,changes=dict(tips=.4),reason='使用者指定'))
        self.assertTrue(rounds.solo_due(state));self.assertFalse(rounds.solo_due(dict(stagnant=1)))
        with tempfile.TemporaryDirectory() as directory:
            champion=Path(directory)/'champion';champion.mkdir();home=Path(directory)/'home'
            controller=rounds.Controller.__new__(rounds.Controller);controller.root=home;controller.device='cpu';controller.state_path=home/'state.json'
            controller.stopping=lambda:False;home.mkdir()
            commands=[]
            def train(folder,arms):
                arm=arms['champion'];commands.append(arm['arguments'](20));update=arm['target']
                (champion/'status.json').write_text(json.dumps(dict(updates=update,evaluation_count=update//20,current_hp=10)),encoding='utf-8')
                (champion/f'validation-{update:04d}.json').write_text(json.dumps(dict(update=update,hp=10,seed_start=2000000001,baseline_budget=4,
                    summary=dict(wins=50,games=96,win_rate=.52,wilson95=[.4,.6],errors=0,unfinished=0))),encoding='utf-8')
                return dict(champion='complete')
            controller.train=train
            (champion/'status.json').write_text(json.dumps(dict(updates=600,evaluation_count=30)),encoding='utf-8')
            state.update(champion=str(champion),updates_per_round=20,memory={},queue=[])
            for number,left in ((33,2),(34,1),(35,0)):
                folder=home/'rounds'/f'{number:04d}';folder.mkdir(parents=True)
                report=controller.solo(state,folder,number)
                self.assertTrue(report['user']);self.assertEqual(report['user_left'],left);self.assertEqual(report['change']['label'][:4],'使用者指')
                tips=commands[-1][commands[-1].index('--tips')+1];self.assertEqual(tips,'0.4')
            self.assertNotIn('user_solo',state);self.assertEqual(state['recipe']['tips'],.4);self.assertEqual(state['stagnant'],1)  # automatic stagnation untouched
            self.assertNotIn('solo_left',state);self.assertEqual(len(state['user_solo_history']),1);self.assertFalse(rounds.solo_due(state))
            self.assertIn('0.2 → 0.4',json.loads((home/'rounds/0033/solo.json').read_text(encoding='utf-8'))['change'])


if __name__=='__main__':unittest.main()
