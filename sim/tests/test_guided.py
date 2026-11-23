"""Player tips on the trainer side (2026-11-08), CPU:
1. infer(allowed=...): a forced decision picks only allowed candidates and keeps the unrestricted logp; the other
   decisions draw exactly what they draw without the mask.
2. infer_batch: offered learner decisions are forced with probability try_rate, follow-ups always, the past-self
   network (1) never; no offers or try_rate 0: nothing is forced.
3. C++ games with Runner.advice and every offered play forced: game_trajectories carries advice / forced / rule,
   forced rows chose a recommended option and their logp is the policy's own log-probability of it.
4. PPO.update_packed's advice term equals PPO.update's advice_loss (same rows, model, SGD and torch RNG).
5. A strong advice weight lowers the probability left on the advised-against options.
5c. Encouragement (2026-11-09): rows carry their recommended options; update_packed's -log P(encouraged) term is
   reported exactly, raises that probability and stays finite for near-zero probabilities.
6. Trainer.adapt_entropy, Trainer.advice_weight and Trainer.encourage_weight follow their schedules.
Usage: python -X utf8 test_guided.py <rules dir> <checkpoint>   (XZ_ENGINE_BUILD selects the build folder)"""
import copy
import os
import random
import sys
from pathlib import Path
from types import SimpleNamespace

rules,checkpoint=sys.argv[1:3]
os.environ['XUANZHAN_RULES_DIR']=rules
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ygo_trainer as yt  # puts rl_duel and the C++ build (XZ_ENGINE_BUILD) on sys.path
import numpy as np
import torch
import xz_engine
from rl_duel.checkpoint import load
from rl_duel.ppo import PPO,candidate_probabilities

torch.set_num_threads(8)
model,_=load(checkpoint,strict_engine=False);model.eval()


def log_prob(state,actions,choice):
    with torch.no_grad():distribution,_=model.distribution(state,actions)
    return float(distribution.log_prob(torch.tensor(choice)))


# 3 first: real games with every offered play forced (also the material for the other checks).
runner=xz_engine.Runner(4);runner.advice=True
seeds=[9_300_000_001+2*n for n in range(24)]
runner.start(seeds,[(10,8,6,5)[n%4] for n in range(24)],[n%2 for n in range(24)],[False]*24,.05,4000)
rng=random.Random(5);batches=[];games=[];sent=0
while runner.active():
    batch=runner.batch()
    if len(batches)<40:batches.append(batch)
    choices,logps,values,forced=yt.infer_batch(batch,[model,model],rng,1.)
    for k in np.flatnonzero(forced):
        at=int(np.sum(batch['recommend_counts'][:k]));offered=batch['recommend_index'][at:at+batch['recommend_counts'][k]]
        assert choices[k] in offered,'forced choice outside the offered plays'
    sent+=sum(forced);runner.act(choices,logps,values,forced);games.extend(runner.collect())
rows=[];forced_rows=0;rules=set()
for game in games:
    assert not game['failure'],game['failure']
    for traj,_ in yt.game_trajectories(game,model):
        for row in traj:
            rows.append(row)
            if row.get('forced'):
                forced_rows+=1;rules.add(row['rule'])
                assert row.get('rule'),'a forced row without a rule'
                assert abs(row['logp']-log_prob(row['state'],row['actions'],row['choice']))<1e-4,'forced logp is not the policy log-probability'
            if row.get('advice'):assert all(0<=k<len(row['actions']) for k in row['advice'])
assert forced_rows==sent and forced_rows>0,(forced_rows,sent)
print(f'3. {len(games)} games, {len(rows)} rows, {forced_rows} forced tries (rules {sorted(rules)}), '
      f'{sum(1 for r in rows if r.get("advice"))} rows with avoided options: ok',flush=True)

# 1. infer with a mask
batch=max(batches,key=lambda b:len(b['counts']));counts=batch['counts'];starts=np.concatenate(([0],np.cumsum(counts)))
target=next(k for k in range(len(counts)) if counts[k]>=3)
allowed=np.zeros(int(starts[-1]),dtype=bool);allowed[starts[target]+2]=True
torch.manual_seed(3);plain=yt.infer(model,batch['states'],batch['actions'],counts)
torch.manual_seed(3);masked=yt.infer(model,batch['states'],batch['actions'],counts,allowed=allowed)
assert masked[0][target]==2,'the forced decision did not pick its allowed candidate'
assert abs(float(masked[1][target])-log_prob(batch['states'][target],batch['actions'][starts[target]:starts[target+1]],2))<1e-4
others=[k for k in range(len(counts)) if k!=target]
assert all(masked[0][k]==plain[0][k] and masked[1][k]==plain[1][k] for k in others),'unforced decisions changed'
print(f'1. infer mask: forced decision {target} of {len(counts)} picks candidate 2, the rest unchanged: ok',flush=True)

# 2. infer_batch forcing rules on a real batch with made-up offers
fake=dict(batch);n=len(counts)
fake['recommend_counts']=np.array([1 if k%2==0 else 0 for k in range(n)],dtype=np.int32)
fake['recommend_index']=np.zeros(int(fake['recommend_counts'].sum()),dtype=np.int32)
fake['recommend_rule']=np.ones_like(fake['recommend_index']);fake['follow']=np.zeros(n,dtype=np.int32)
fake['networks']=np.array([1 if k%4==2 else 0 for k in range(n)],dtype=np.int32)
_,_,_,forced=yt.infer_batch(fake,[model,model],random.Random(1),1.)
assert forced==[int(k%2==0 and k%4!=2) for k in range(n)],'try_rate 1: offered learner decisions only'
assert sum(yt.infer_batch(fake,[model,model],random.Random(1),0.)[3])==0 and sum(yt.infer_batch(fake,[model,model])[3])==0
fake['follow']=np.array([1 if k==0 else 0 for k in range(n)],dtype=np.int32)
hits=[yt.infer_batch(fake,[model,model],random.Random(seed),.25)[3] for seed in range(40)]
assert all(h[0]==1 for h in hits),'a follow-up must always be forced'
rate=np.mean([h[k] for h in hits for k in range(4,n,4)])
assert .1<rate<.45,f'offered decisions forced at {rate:.2f}, not about try_rate 0.25'
# Per-rule rates: rule 1 always, every other rule never (try_rate ignored).
fake['follow']=np.zeros(n,dtype=np.int32);fake['recommend_rule']=np.array([1 if j%2==0 else 2 for j in range(len(fake['recommend_index']))],dtype=np.int32)
rates=[0.]*10;rates[1]=1.
forced=yt.infer_batch(fake,[model,model],random.Random(2),.5,rates)[3]
offered=[k for k in range(n) if k%2==0];rules={k:1 if j%2==0 else 2 for j,k in enumerate(offered)}
assert forced==[int(k in rules and rules[k]==1 and k%4!=2) for k in range(n)],'per-rule rates not applied'
print(f'2. infer_batch: forced only where offered and learning, follow-ups always, rate {rate:.2f} at try_rate 0.25: ok',flush=True)

# 4. advice term: update_packed == update
gen=np.random.default_rng(7)
train=[dict(r) for r in rows[:3000]]
for row in train:row['advantage']=float(gen.normal());row['return']=float(np.clip(gen.normal(0,.6),-1,1))
assert sum(1 for r in train if r.get('advice'))>=20,'too few advised rows for the check'


def run(method,advice):
    net=copy.deepcopy(model).train();ppo=PPO(net,lr=2e-4,clip=.2,entropy=.02,value_weight=.5,epochs=2,minibatch=256,dual_clip=3.,max_grad_norm=1.)
    ppo.optimizer=torch.optim.SGD(net.parameters(),lr=1e-2);ppo.advice=advice
    torch.manual_seed(11);stats=getattr(ppo,method)([dict(r) for r in train])
    return net,stats


ref_net,ref=run('update',.5);new_net,new=run('update_packed',.5);off_net,off=run('update_packed',0.)
diff=max(float((a-b).abs().max()) for a,b in zip(ref_net.parameters(),new_net.parameters()))
moved=max(float((a-b).abs().max()) for a,b in zip(off_net.parameters(),new_net.parameters()))
print(f'4. advice 0.5: update advice_loss {ref["advice_loss"]:.5f}, update_packed {new["advice_loss"]:.5f} (avoided mass {new["avoided_mass"]:.4f}, '
      f'{new["advised_rows"]} rows); parameters max |difference| {diff:.2e} (vs no advice {moved:.2e})',flush=True)
# Relative (2026-11-09): the games are sampled afresh each run, and float32 reduction order alone gave 2.6e-5 on one
# batch and 1.1e-4 on another while the advice moved the parameters by 1.4e-2..1.8e-2.
assert diff<.02*moved,'update_packed advice differs from update'
# The reported numbers differ only in how they are pooled: update() averages each minibatch's mean, update_packed
# averages over all advised rows; the gradients (checked above through the parameters) are the same.
assert abs(ref['advice_loss']-new['advice_loss'])<.02*max(1,ref['advice_loss'])

# 5. a strong advice weight pushes the advised-against probability down
advised=[r for r in train if r.get('advice')]


def avoided_mass(net):
    probs=candidate_probabilities(net,advised).cpu().numpy();offset=0;total=0.
    for r in advised:total+=float(probs[offset+np.asarray(r['advice'])].sum());offset+=len(r['actions'])
    return total/len(advised)


net=copy.deepcopy(model).train();ppo=PPO(net,lr=2e-4,clip=.2,entropy=.02,value_weight=.5,epochs=1,minibatch=256,dual_clip=3.,max_grad_norm=1.)
ppo.advice=2.;before=avoided_mass(net)
for _ in range(3):ppo.update_packed([dict(r,advantage=0.) for r in train])
after=avoided_mass(net)
print(f'5. probability on advised-against options {before:.4f} -> {after:.4f} after 3 updates at weight 2',flush=True)
assert after<before

# 5b. forced tries with a vanishing sampling probability: no overflow, and they stay out of the KL statistics
odd=[dict(r,advantage=float(gen.normal())) for r in train[:600]]
for r in odd[::50]:r['forced']=1;r['logp']=-120.
net=copy.deepcopy(model).train();ppo=PPO(net,lr=2e-4,clip=.2,entropy=.02,value_weight=.5,epochs=1,minibatch=256,dual_clip=3.,max_grad_norm=1.)
plain=ppo.update_packed([dict(r) for r in odd])
lagged=ppo.update_packed([dict(r) for r in odd],decoupled=True)
assert all(np.isfinite(v) for v in (plain['approx_kl'],lagged['approx_kl'],lagged['lag_kl'])) and plain['approx_kl']<1 and lagged['lag_kl']<1,(plain['approx_kl'],lagged['lag_kl'])
print(f'5b. forced rows at logp -120: update ok, approx_kl {plain["approx_kl"]:.4f}, lag_kl {lagged["lag_kl"]:.4f}',flush=True)

# 5c. encouragement (2026-11-09): rows carry every recommended option; -log P(encouraged) is what update_packed reports
# (lr 0, one minibatch), it raises that probability, and stays finite when the policy gives the options ~0.
with_rec=[r for r in rows if r.get('recommend')]
assert with_rec and all(0<=i<len(r['actions']) for r in with_rec for i,_ in r['recommend']),'recommend lists missing or out of range'
assert all(r['choice'] in [i for i,_ in r['recommend']] for r in rows if r.get('forced')),'a forced choice is not among its recommended options'
cheer=[dict(r,advantage=0.,encourage=sorted({i for i,_ in r['recommend']})) for r in with_rec[:400]]+[dict(r,advantage=0.) for r in train[:400]]


def encouraged_mass(net,items):
    items=[r for r in items if r.get('encourage')]
    probs=candidate_probabilities(net,items).cpu().numpy();offset=0;out=[]
    for r in items:out.append(float(probs[offset+np.asarray(r['encourage'])].sum()));offset+=len(r['actions'])
    return np.asarray(out)


def encouraged_logp(net,r):  # log P(encouraged options) from log-probabilities: the probabilities can underflow to 0
    with torch.no_grad():distribution,_=net.distribution(r['state'],r['actions'])
    return float(torch.logsumexp(distribution.logits.float()[torch.as_tensor(r['encourage'])],0))


net=copy.deepcopy(model).eval();expected=float(np.mean([-encouraged_logp(net,r) for r in cheer if r.get('encourage')]))
ppo=PPO(net,lr=0.,clip=.2,entropy=.02,value_weight=.5,epochs=1,minibatch=len(cheer),dual_clip=3.,max_grad_norm=1.)
ppo.optimizer=torch.optim.SGD(net.parameters(),lr=0.);ppo.encourage=1.;net.train()
stats=ppo.update_packed([dict(r) for r in cheer])
assert abs(stats['encourage_loss']-expected)<1e-3*max(1.,expected) and stats['encouraged_rows']==sum(1 for r in cheer if r.get('encourage')),(stats['encourage_loss'],expected)
net=copy.deepcopy(model).train();ppo=PPO(net,lr=2e-4,clip=.2,entropy=.02,value_weight=.5,epochs=1,minibatch=256,dual_clip=3.,max_grad_norm=1.)
ppo.encourage=2.;before=encouraged_mass(net,cheer).mean()
for _ in range(3):ppo.update_packed([dict(r) for r in cheer])
after=encouraged_mass(net,cheer).mean()
assert after>before
# The least likely candidate of each row: its probability can be ~0, the loss and gradients must stay finite.
probs=candidate_probabilities(model,train[:300]).cpu().numpy();offset=0;rare=[];lowest=1.
for r in train[:300]:
    k=len(r['actions']);p=probs[offset:offset+k];offset+=k
    if k>=2:rare.append(dict(r,advantage=0.,encourage=[int(p.argmin())]));lowest=min(lowest,float(p.min()))
net=copy.deepcopy(model).train();ppo=PPO(net,lr=2e-4,clip=.2,entropy=.02,value_weight=.5,epochs=1,minibatch=256,dual_clip=3.,max_grad_norm=1.)
ppo.encourage=1.;tiny=ppo.update_packed(rare)
assert np.isfinite(tiny['encourage_loss']) and all(bool(torch.isfinite(p).all()) for p in net.parameters())
print(f'5c. encouragement: loss {stats["encourage_loss"]:.4f} = -log P {expected:.4f}; encouraged mass {before:.4f} -> {after:.4f} after 3 updates at '
      f'weight 2; least-likely candidates (min P {lowest:.1e}): loss {tiny["encourage_loss"]:.2f}, finite: ok',flush=True)

# 6. schedules
args=SimpleNamespace(entropy=.01,entropy_floor=.2,entropy_max=.05,entropy_rate=.03,advice_weight=.05,advice_fade=2000)
fake=SimpleNamespace(args=args,progress=dict(updates=100),ppo=SimpleNamespace(entropy=.01))
bonus=[yt.Trainer.adapt_entropy(fake,.1) for _ in range(150)]
assert all(b2>=b1 for b1,b2 in zip(bonus,bonus[1:])) and abs(bonus[0]-.01*np.exp(.015))<1e-12 and max(bonus)==.05 and fake.ppo.entropy==.05
down=[yt.Trainer.adapt_entropy(fake,.4) for _ in range(300)]
assert down[-1]==.01 and fake.progress['entropy_coef']==.01
args.entropy_floor=0.;fake.ppo.entropy=.01;assert yt.Trainer.adapt_entropy(fake,.1)==.01
weights=[]
for update in (100,1100,2100,5000):fake.progress['updates']=update;weights.append(yt.Trainer.advice_weight(fake))
assert weights==[.05,.025,0.,0.] and fake.progress['advice_start']==100,weights
args.encourage_weight=.05;args.encourage_fade=1000;fake.encourage_ids={3};cheers=[]
for update in (200,700,1200):fake.progress['updates']=update;cheers.append(yt.Trainer.encourage_weight(fake))
assert cheers==[.05,.025,0.] and fake.progress['encourage_start']==200,cheers
fake.encourage_ids=set();assert yt.Trainer.encourage_weight(fake)==0.
fake.encourage_ids={3,4,5};args.encourage_fade=0;args.encourage_weight=.02  # constant (2026-11-11)
assert [yt.Trainer.encourage_weight(fake) for fake.progress['updates'] in (200,5000,99999)]==[.02,.02,.02]
print(f'6. entropy bonus .01 -> .05 in {bonus.index(.05)+1} updates at entropy 0.1, back to .01 above the floor; advice weight {weights}; '
      f'encouragement weight {cheers}: ok')
print('OK')
