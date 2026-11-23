"""Training-only full-information critic (2026-11-07, user-approved: 「做12」 item 2).

Why: the own-view critic explains only ~15% of the outcome variance of fresh self-play games and ~0% of games
against the old Hell, so the policy-gradient advantages are almost pure win/loss noise. A critic that also sees
the other player's hidden cards predicts outcomes far better; it is only a baseline for the learner's advantages
(PerfectDou's perfect-training-imperfect-execution), so the policy gradient stays unbiased and the policy itself
never receives anything but its own view.

How: for every learning row the C++ runner also records the other player's own view at that decision
(Runner.opponent_states; tests/diff_runner_opponent.py checks it against the Python engine). The critic reads the
summaries (CardNet.features) of both views from a frozen copy of the policy network (frozen_copy; it never changes
the policy network) and has CardNet.critic's layout with the first layer widened to both summaries; fresh() starts
it at a constant 0 (from_policy() would copy the own-view head and zero the opponent half).
Each update: frozen summaries -> critic values -> GAE/UPGO recomputed with them (the rows' sampling-time values are
kept as actor_value) -> PPO (unchanged; the own-view value head keeps training as before) -> the critic is fitted
one epoch on the same summaries to the discounted outcome.

Measured 2026-11-07 (tools/critic_probe.py, tools/critic_online_sim.py: online fitting replayed on 1,536 fresh games): the
own-view head is overconfident (std 0.7 of its values, correlation ~0 with the outcome in the first quarter of a
game), so a fresh critic fitted one epoch per batch explains ~0.27 of the outcome variance of the next batch vs ~0.11
for the head; the hidden cards add ~0.02 of that (own-view-only fresh critic ~0.245). Two epochs from the head's
weights: 0.16; weight decay or replaying older batches did not help."""
import contextlib
import math
import time

import numpy as np
import torch
from torch import nn


class FullCritic(nn.Module):
    def __init__(self,width):
        super().__init__();self.width=width
        self.net=nn.Sequential(nn.Linear(2*width,width),nn.GELU(),nn.Linear(width,width),nn.GELU(),nn.Linear(width,width),nn.GELU(),nn.Linear(width,1))

    def forward(self,own,opponent):
        return self.net(torch.cat((own,opponent),-1)).squeeze(-1)

    @classmethod
    def fresh(cls,model):
        """New critic for model's summaries whose output layer starts at zero: it predicts 0 (a constant baseline)
        until it has learned something, instead of inheriting the own-view head's overconfident values."""
        critic=cls(model.width).to(next(model.parameters()).device)
        last=critic.net[-1]
        with torch.no_grad():last.weight.zero_();last.bias.zero_()
        return critic

    @classmethod
    def from_policy(cls,model):
        """Copy of model.critic (Linear, GELU, Linear, GELU, Linear, GELU, Linear) reading [own, opponent] summaries,
        with zero weights on the opponent half: initially critic(own, opponent) == model.critic(own)."""
        critic=cls(model.width).to(next(model.parameters()).device)
        source=[m for m in model.critic.modules() if isinstance(m,nn.Linear)];target=[m for m in critic.net if isinstance(m,nn.Linear)]
        if len(source)!=len(target):raise ValueError('unexpected critic layout')
        with torch.no_grad():
            target[0].weight.zero_();target[0].weight[:,:model.width].copy_(source[0].weight);target[0].bias.copy_(source[0].bias)
            for s,t in zip(source[1:],target[1:]):t.weight.copy_(s.weight);t.bias.copy_(s.bias)
        return critic


@torch.no_grad()
def summaries(model,arrays,autocast=contextlib.nullcontext,chunk=2048):
    """model.features of a list of flat state vectors (float32 result on the model's device)."""
    device=next(model.parameters()).device;out=[]
    for start in range(0,len(arrays),chunk):
        batch=torch.from_numpy(np.stack(arrays[start:start+chunk]).astype(np.float32,copy=False)).to(device,non_blocking=True)
        with autocast():out.append(model.features(batch).float())
    return torch.cat(out) if out else torch.zeros(0,model.width,device=device)


def mc_returns(trajectory,bootstrap,gamma,clock,discount_steps):
    """Discounted sum of rewards to the end of the trajectory (the lambda=1 return; independent of any critic)."""
    total=bootstrap
    for row in reversed(trajectory):
        discount=0. if row['terminal'] else gamma**discount_steps(row,clock)
        total=row['reward']+discount*total;row['mc_return']=float(total)


def explained_variance(prediction,target):
    prediction=np.asarray(prediction,dtype=np.float64);target=np.asarray(target,dtype=np.float64)
    if len(target)<2 or target.var()<=0:return None
    return round(float(1-(target-prediction).var()/target.var()),4)


def fit(critic,optimizer,own,opponent,targets,epochs=2,minibatch=1024,max_grad_norm=1.):
    """Mean-squared error of critic(own, opponent) against targets, minibatch Adam; returns the mean loss."""
    critic.train();n=len(targets);losses=[]
    for _ in range(epochs):
        order=torch.randperm(n,device=targets.device)
        for start in range(0,n,minibatch):
            index=order[start:start+minibatch]
            loss=(critic(own[index],opponent[index])-targets[index]).square().mean()
            optimizer.zero_grad(set_to_none=True);loss.backward()
            torch.nn.utils.clip_grad_norm_(critic.parameters(),max_grad_norm);optimizer.step();losses.append(loss.detach())
    critic.eval()
    loss=float(torch.stack(losses).mean()) if losses else 0.
    if not math.isfinite(loss):raise FloatingPointError('Non-finite full-critic loss')
    return loss


def frozen_copy(model):
    """The feature network of the full critic: a frozen copy of the policy network (only its summaries are used).
    Why frozen (measured 2026-11-07): summaries of the live network taken after an update have just been trained,
    through the shared own-view value head, on that batch's outcomes -- a critic fitted on them copies the answers
    (in-batch loss 0.14, next-batch explained variance -0.1), and the live feature space moves at every update."""
    import copy
    frozen=copy.deepcopy(model).eval()
    for parameter in frozen.parameters():parameter.requires_grad_(False)
    return frozen


class CriticStep:
    """One update's use of the full critic around PPO (see the module docstring). `model` is the critic's feature
    network (frozen_copy in the trainer): summaries are taken once in before() and the critic is fitted on them in
    after(). replay: a deque kept by the caller across updates; the critic is also fitted on the summaries and
    targets of the previous replay.maxlen updates (stored in bfloat16)."""
    def __init__(self,model,critic,optimizer,autocast,gamma,lam,clock,advantages,discount_steps,epochs=2,minibatch=1024,max_grad_norm=1.,replay=None,
                 separate=None):
        """separate (2026-11-12, --critic-hell separate): {group name: (critic, optimizer, minibatch)} -- those groups are
        valued by, and fitted into, their own critic on the same frozen summaries; the main critic then never sees them.
        Why: the shared critic cannot tell the opponent. In self-play the side with fewer HP usually loses, against the
        old Hell the learner usually wins from the same positions, so on old-Hell rows the shared critic sat 0.3-0.45
        below the outcome (tools/critic_study.py, 1,792 games at update 9747); a copy fitted on old-Hell rows alone
        removed that offset within one batch (MSE on held-out old-Hell rows 0.73 -> 0.55)."""
        self.model=model;self.critic=critic;self.optimizer=optimizer;self.autocast=autocast;self.gamma=gamma;self.lam=lam;self.clock=clock
        self.advantages=advantages;self.discount_steps=discount_steps;self.epochs=epochs;self.minibatch=minibatch;self.max_grad_norm=max_grad_norm
        self.replay=replay;self.separate=separate or {};self.slices={}

    def before(self,groups):
        """groups: {name: [(trajectory, bootstrap), ...]} of trajectories whose rows all carry 'opp_state'. Replaces
        every row's advantage and return with ones built on the full critic's values; returns fit metrics measured
        before the critic has seen these rows (explained variance against the lambda=1 return)."""
        started=time.time();self.rows=[row for trajs in groups.values() for traj,_ in trajs for row in traj]
        metrics=dict(rows=len(self.rows))
        if not self.rows:return metrics
        own=summaries(self.model,[r['state'] for r in self.rows],self.autocast);opponent=summaries(self.model,[r['opp_state'] for r in self.rows],self.autocast)
        with torch.no_grad():
            self.critic.eval();values=self.critic(own,opponent)
            start=0;self.slices={}
            for name,trajs in groups.items():
                count=sum(len(traj) for traj,_ in trajs);self.slices[name]=(start,start+count)
                if name in self.separate and count:
                    other=self.separate[name][0];other.eval();values[start:start+count]=other(own[start:start+count],opponent[start:start+count])
                start+=count
            values=values.cpu().numpy()
        self.own=own;self.opponent=opponent
        k=0
        for name,trajs in groups.items():
            start=k;own_values=[];full_values=[];targets=[]
            for traj,bootstrap in trajs:
                mc_returns(traj,bootstrap,self.gamma,self.clock,self.discount_steps)
                for row in traj:
                    row['actor_value']=row['value'];row['value']=float(values[k]);k+=1
                    own_values.append(row['actor_value']);full_values.append(row['value']);targets.append(row['mc_return'])
                self.advantages(traj,bootstrap,self.gamma,self.lam,self.clock,upgo=True)
            if k>start:metrics[name]=dict(rows=k-start,own_ev=explained_variance(own_values,targets),full_ev=explained_variance(full_values,targets),
                                          # mean outcome minus critic value: a critic that cannot tell the opponent shows up here
                                          offset=round(float(np.mean(targets)-np.mean(full_values)),4),separate=name in self.separate)
        metrics['seconds_before']=round(time.time()-started,2)
        return metrics

    def after(self,metrics):
        """Fit the critic on before()'s summaries to the discounted outcome (the lambda=1 return, mc_return). Not to
        GAE's lambda-return: that one bootstraps from the critic itself, and a critic starting at 0 then chases
        shrunken targets ((gamma*lambda)^steps of the outcome, about half of it 60 decisions before the end)."""
        if not self.rows:return metrics
        started=time.time();device=next(self.model.parameters()).device
        own=self.own;opponent=self.opponent;self.own=self.opponent=None
        targets=torch.tensor([r['mc_return'] for r in self.rows],dtype=torch.float32,device=device)
        if self.separate:
            keep=torch.ones(len(targets),dtype=torch.bool,device=device)
            for name,(critic,optimizer,minibatch) in self.separate.items():
                start,end=self.slices.get(name,(0,0))
                if end>start:
                    keep[start:end]=False
                    metrics[name+'_loss']=round(fit(critic,optimizer,own[start:end],opponent[start:end],targets[start:end],self.epochs,minibatch,self.max_grad_norm),5)
            own=own[keep];opponent=opponent[keep];targets=targets[keep]
            if not len(targets):
                metrics['loss']=0.;metrics['fitted_rows']=0;metrics['seconds_after']=round(time.time()-started,2);self.rows=[];return metrics
        fresh=(own,opponent,targets)
        if self.replay is not None and len(self.replay):
            own=torch.cat([own]+[o.float() for o,_,_ in self.replay]);opponent=torch.cat([opponent]+[p.float() for _,p,_ in self.replay])
            targets=torch.cat([targets]+[t for _,_,t in self.replay])
        metrics['loss']=round(fit(self.critic,self.optimizer,own,opponent,targets,self.epochs,self.minibatch,self.max_grad_norm),5)
        metrics['fitted_rows']=len(targets)
        if self.replay is not None and self.replay.maxlen:self.replay.append((fresh[0].bfloat16(),fresh[1].bfloat16(),fresh[2]))
        metrics['seconds_after']=round(time.time()-started,2);self.rows=[]
        return metrics
