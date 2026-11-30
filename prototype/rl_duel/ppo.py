"""On-policy PPO with per-player GAE and exact ragged-action probabilities."""
import contextlib
import copy
import math
import numpy as np
import torch
from torch.distributions import Categorical
from .protocol import discount_steps


def advantages(trajectory,bootstrap=0.0,gamma=.999,lam=.99,clock='decision',upgo=False):
    """Artificial target/cost selections have duration zero, hence no time penalty.

    UPGO adds a second policy advantage that follows the sampled line only while
    it looked at least as good as the critic expected; value targets stay GAE."""
    advantage=0.0;next_value=bootstrap;next_upgo=bootstrap;next_q=bootstrap
    for row in reversed(trajectory):
        elapsed=discount_steps(row,clock);discount=0.0 if row['terminal'] else gamma**elapsed
        trace_discount=0.0 if row['terminal'] else (gamma*lam)**elapsed
        delta=row['reward']+discount*next_value-row['value']
        advantage=delta+trace_discount*advantage
        returned=row['reward']+discount*(next_upgo if next_q>=next_value else next_value)
        row['advantage']=float(advantage+(returned-row['value'] if upgo else 0.));row['return']=float(advantage+row['value'])
        next_q=row['reward']+discount*next_value;next_upgo=returned;next_value=row['value']
    return trajectory


def packed(model,rows,full=False,summary_out=None):
    device=next(model.parameters()).device
    states=torch.as_tensor(np.stack([row['state'] for row in rows]),dtype=torch.float32,device=device)
    sizes=[len(row['actions']) for row in rows]
    actions=torch.as_tensor(np.concatenate([row['actions'] for row in rows]),dtype=torch.float32,device=device)
    count=len(rows)
    owners=torch.repeat_interleave(torch.arange(count,device=device),torch.tensor(sizes,device=device),output_size=len(actions))
    logits,values=model(states,actions,owners,summary_out) if summary_out is not None else model(states,actions,owners)
    # Segment-wise log-softmax keeps every legal candidate while avoiding one
    # Python distribution and GPU synchronization per decision.
    maxima=torch.full((count,),-torch.inf,device=device)
    maxima.scatter_reduce_(0,owners,logits.detach(),reduce='amax',include_self=True)
    shifted=logits-maxima[owners];weights=shifted.exp()
    normalizers=torch.zeros(count,device=device).scatter_add_(0,owners,weights)
    logprobs=shifted-normalizers.log()[owners]
    offsets=np.cumsum([0]+sizes[:-1]);selected=offsets+np.asarray([row['choice'] for row in rows])
    logs=logprobs[torch.as_tensor(selected,dtype=torch.long,device=device)]
    terms=-(logprobs.exp()*logprobs)
    entropy=torch.zeros(count,device=device).scatter_add_(0,owners,terms)
    if full:return logs,entropy,values,logprobs,owners
    return logs,entropy,values


def candidate_probabilities(model,rows):
    """Every legal candidate's probability, aligned with packed rows."""
    with torch.no_grad():return packed(model,rows,full=True)[3].exp()


class PackedRows:
    """One PPO batch packed once (2026-11-07): contiguous float32 arrays on the CPU, minibatches gathered by index.
    Advantages are normalised exactly as PPO.update does; row['weight'] (default 1) scales a row's policy term and is
    normalised to mean 1 over the batch, so an all-ones batch gives PPO.update's objective."""
    def __init__(self,rows,segment=32):
        n=self.n=len(rows)
        if not n:raise ValueError('Cannot update PPO without fresh on-policy experience')
        self.states=np.stack([row['state'] for row in rows]).astype(np.float32,copy=False)
        self.counts=np.fromiter((len(row['actions']) for row in rows),dtype=np.int64,count=n)
        self.offsets=np.cumsum(self.counts)-self.counts
        self.actions=np.concatenate([row['actions'] for row in rows]).astype(np.float32,copy=False)
        self.choice=np.fromiter((row['choice'] for row in rows),dtype=np.int64,count=n)
        self.logp=np.fromiter((row['logp'] for row in rows),dtype=np.float32,count=n)
        self.returns=np.fromiter((row['return'] for row in rows),dtype=np.float32,count=n)
        raw=np.asarray([row['advantage'] for row in rows],dtype=np.float32)
        self.advantage=((raw-raw.mean())/max(float(raw.std()),1e-6)).astype(np.float32)
        weight=np.fromiter((row.get('weight',1.) for row in rows),dtype=np.float32,count=n)
        self.weight=(weight/weight.mean()).astype(np.float32)
        # Guided tries (row['forced']): the learner was made to take a move its policy may give ~e^-40; such rows stay
        # in the objective (clip and truncated importance bound them) but not in the KL statistics, which they swamp.
        self.sampled=np.fromiter((0. if row.get('forced') else 1. for row in rows),dtype=np.float32,count=n)
        # row['advice'] (player tips, 2026-11-08): candidate indices the tips rule out at that decision.
        self.avoid=self.advised=None
        if any(row.get('advice') for row in rows):
            self.avoid=np.zeros(len(self.actions),dtype=np.float32)
            for j,row in enumerate(rows):
                for k in row.get('advice') or ():self.avoid[self.offsets[j]+k]=1.
            self.advised=np.fromiter((bool(row.get('advice')) for row in rows),dtype=np.float32,count=n)
        # row['encourage'] (2026-11-09): candidate indices of a play the tips encourage at that decision.
        self.boost=self.encouraged=None
        if any(row.get('encourage') for row in rows):
            self.boost=np.zeros(len(self.actions),dtype=np.float32)
            for j,row in enumerate(rows):
                for k in row.get('encourage') or ():self.boost[self.offsets[j]+k]=1.
            self.encouraged=np.fromiter((bool(row.get('encourage')) for row in rows),dtype=np.float32,count=n)
        # Recurrent memory (2026-11-13): rows of a memory network carry row['memory'] (the actor's (h, c) before that
        # decision, concatenated) and row['first'] on a trajectory's first row. Rows arrive trajectory by trajectory in
        # decision order; they are cut into segments of at most `segment` decisions, the unit minibatches are drawn in.
        self.memory=None;self.segments=None
        if rows[0].get('memory') is not None:
            if any(row.get('memory') is None for row in rows):raise ValueError('Rows without memory in a memory batch')
            self.memory=np.stack([row['memory'] for row in rows]).astype(np.float32,copy=False)
            starts=[j for j,row in enumerate(rows) if j==0 or row.get('first')]+[n]
            self.segments=[(t,min(t+segment,e)-t) for s,e in zip(starts[:-1],starts[1:]) for t in range(s,e,segment)]

    def minibatch_segments(self,chosen,device):
        """minibatch() of the rows of the chosen segments (in order) plus the sequence inputs: 'lengths' and 'memory'
        = (h0, c0) per segment."""
        starts=np.array([self.segments[k][0] for k in chosen]);lengths=np.array([self.segments[k][1] for k in chosen])
        index=np.concatenate([np.arange(s,s+l) for s,l in zip(starts,lengths)])
        out=self.minibatch(index,device);half=self.memory.shape[1]//2
        memory=torch.from_numpy(np.ascontiguousarray(self.memory[starts])).to(device,non_blocking=True)
        out.update(index=index,lengths=lengths,memory=(memory[:,:half],memory[:,half:]))
        return out

    def minibatches(self,rows_per_batch,shuffle=True):
        """Index arrays (stateless) or segment-id arrays (memory) covering the batch once, about rows_per_batch rows each."""
        if self.segments is None:
            order=torch.randperm(self.n).numpy() if shuffle else np.arange(self.n)
            return [order[start:start+rows_per_batch] for start in range(0,self.n,rows_per_batch)]
        order=torch.randperm(len(self.segments)).numpy() if shuffle else np.arange(len(self.segments));out=[];current=[];size=0
        for k in order:
            current.append(k);size+=self.segments[k][1]
            if size>=rows_per_batch:out.append(np.array(current));current=[];size=0
        if current:out.append(np.array(current))
        return out

    def minibatch(self,index,device):
        counts=self.counts[index];total=int(counts.sum());ends=np.cumsum(counts);begins=ends-counts
        flat=np.arange(total)-np.repeat(begins,counts)+np.repeat(self.offsets[index],counts)
        put=lambda array:torch.from_numpy(np.ascontiguousarray(array)).to(device,non_blocking=True)
        size=len(index)
        out=dict(states=put(self.states[index]),actions=put(self.actions[flat]),
                 owners=torch.repeat_interleave(torch.arange(size,device=device),put(counts),output_size=total),
                 selected=put(begins+self.choice[index]),counts=counts,size=size,
                 logp=put(self.logp[index]),advantage=put(self.advantage[index]),returns=put(self.returns[index]),weight=put(self.weight[index]),
                 sampled=put(self.sampled[index]))
        if self.avoid is not None:out.update(avoid=put(self.avoid[flat]),advised=put(self.advised[index]))
        if self.boost is not None:out.update(boost=put(self.boost[flat]),encouraged=put(self.encouraged[index]))
        return out


def segment_log_softmax(logits,owners,count):
    """log-softmax within each decision's candidates (float32), as packed() computes it."""
    logits=logits.float()
    maxima=torch.full((count,),-torch.inf,device=logits.device).scatter_reduce(0,owners,logits.detach(),reduce='amax',include_self=True)
    shifted=logits-maxima[owners]
    normalizers=torch.zeros(count,device=logits.device).scatter_add(0,owners,shifted.exp())
    return shifted-normalizers.log()[owners]


class PPO:
    def __init__(self,model,lr=3e-4,clip=.2,entropy=.01,value_weight=.5,epochs=4,minibatch=32,dual_clip=None,max_grad_norm=.5):
        self.model=model;self.optimizer=torch.optim.Adam(model.parameters(),lr=lr)
        self.clip=clip;self.entropy=entropy;self.value_weight=value_weight;self.epochs=epochs;self.minibatch=minibatch
        self.dual_clip=dual_clip;self.max_grad_norm=max_grad_norm
        self.advice=0.  # weight of the decision-time advice loss (row['advice'] = options to avoid)
        self.encourage=0.  # weight of the encouragement loss (row['encourage'] = options of an encouraged play; update_packed only)
        self.belief=0.  # weight of the opponent-card guess (row['belief'] = true hidden codes, a label only)
        self.value_epochs=0  # extra critic-only passes over each batch after the PPO epochs
        self.segment=32  # memory networks: decisions per training segment (PackedRows; update_packed only)
        self.teacher=None  # search teacher term for the next update_packed: dict(weight, chunks) (teacher_term, 2026-11-25)

    def teacher_term(self,chunk,autocast,device):
        """The search teacher (2026-11-25, user: 「讓搜尋在主訓練裡持續當老師」; sim/tools/teacher_feed.py): boards of the
        main network's own games where the search found another move better.  Each row carries the network's inputs there
        (state, options, the memory before the decision), the search's move and log m, the share the lead-tilted policy
        gives that move.  Term: mean over the rows of max(0, log m - log P(move)) -- the move is raised until it has m and
        never past it; nothing else is pulled anywhere (no target for the other options, no hold to an old policy).
        Returns (term, log P(move) detached, log m)."""
        put=lambda array:torch.from_numpy(np.ascontiguousarray(array)).to(device,non_blocking=True)
        counts=chunk['counts'];size=len(counts)
        owners=torch.repeat_interleave(torch.arange(size,device=device),put(counts),output_size=int(counts.sum()))
        with autocast():
            out=self.model(put(chunk['states']),put(chunk['actions']),owners,counts=counts,memory=(put(chunk['h']),put(chunk['c'])))
        logprobs=segment_log_softmax(out[0],owners,size);picked=logprobs[put(chunk['pick_flat'])];logm=put(chunk['logm'])
        return torch.relu(logm-picked).mean(),picked.detach(),logm

    KL_MIN_IMPORTANCE=.1  # decoupled update_packed: rows below this importance weight are left out of the KL statistics

    def forward_minibatch(self,mb,autocast):
        """The network on one minibatch: a memory network runs its segments' sequences from the stored memories."""
        with autocast():
            if 'lengths' in mb:return self.model(mb['states'],mb['actions'],mb['owners'],counts=mb['counts'],memory=mb['memory'],lengths=mb['lengths'])
            return self.model(mb['states'],mb['actions'],mb['owners'],counts=mb['counts'])

    @property
    def settings(self):
        return dict(epochs=self.epochs,minibatch=self.minibatch,clip=self.clip,dual_clip=self.dual_clip,max_grad_norm=self.max_grad_norm,value_weight=self.value_weight,advice=self.advice,
                    encourage=self.encourage,belief=self.belief,value_epochs=self.value_epochs)

    def belief_loss(self,batch,summary):
        """Binary cross-entropy of the opponent-card guess against the true hidden codes,
        plus recall: the share of the opponent's hand found in the top-|hand| guesses."""
        labelled=[n for n,row in enumerate(batch) if row.get('belief') is not None]
        if not labelled or not hasattr(self.model,'beliefs'):return None,None
        device=summary.device;logits=self.model.beliefs(summary[torch.tensor(labelled,device=device)])
        target=torch.zeros_like(logits)
        for n,index in enumerate(labelled):
            for zone,codes in enumerate(batch[index]['belief']):
                if codes:target[n,zone,torch.tensor(list(codes),device=device)]=1.
        loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,target)
        with torch.no_grad():
            hand=logits[:,0];size=target[:,0].sum(-1);ranks=hand.argsort(-1,descending=True).argsort(-1)
            found=((ranks<size.unsqueeze(-1))&(target[:,0]>0)).sum(-1).float();held=size>0
            recall=float((found[held]/size[held]).mean()) if held.any() else 0.
        return loss,recall

    def value_pass(self,rows):
        """Critic-only refit on the batch's returns; the shared encoder and the policy stay fixed."""
        losses=[];heads=[p for name,p in self.model.named_parameters() if name.startswith(('critic.','value_head.'))]
        for _ in range(self.value_epochs):
            indices=torch.randperm(len(rows)).tolist()
            for start in range(0,len(indices),self.minibatch):
                batch=[rows[i] for i in indices[start:start+self.minibatch]];device=next(self.model.parameters()).device
                states=torch.as_tensor(np.stack([row['state'] for row in batch]),dtype=torch.float32,device=device)
                returns=torch.tensor([row['return'] for row in batch],device=device)
                with torch.no_grad():features=self.model.features(states)
                loss=(self.model.critic_head(features)-returns).square().mean()
                if not torch.isfinite(loss):raise FloatingPointError('Non-finite value refit loss')
                self.optimizer.zero_grad(set_to_none=True);(self.value_weight*loss).backward()
                torch.nn.utils.clip_grad_norm_(heads,self.max_grad_norm);self.optimizer.step();losses.append(float(loss.detach()))
        return float(np.mean(losses)) if losses else 0.

    @staticmethod
    def advice_loss(batch,logprobs):
        """-log(1 - probability left on advised-against options), over the decisions that had advice."""
        flat=[];owner=[];start=0
        for n,row in enumerate(batch):
            for index in row.get('advice') or ():flat.append(start+index);owner.append(n)
            start+=len(row['actions'])
        if not flat:return None
        device=logprobs.device
        bad=torch.zeros(len(batch),device=device).index_add_(0,torch.tensor(owner,device=device),logprobs[torch.tensor(flat,device=device)].exp())
        rows=torch.tensor(sorted(set(owner)),device=device)
        return -torch.log1p(-bad[rows].clamp(max=1-1e-6)).mean()

    def update(self,rows,demonstrations=None,imitation_weight=0.):
        if not rows:raise ValueError('Cannot update PPO without fresh on-policy experience')
        raw=np.asarray([row['advantage'] for row in rows],dtype=np.float32)
        normalized=(raw-raw.mean())/max(float(raw.std()),1e-6)
        for row,value in zip(rows,normalized):row['_normalized_advantage']=float(value)
        totals={key:0.0 for key in ('policy_loss','value_loss','entropy','approx_kl','clip_fraction','gradient_norm','imitation_loss','advice_loss','belief_loss','belief_hand_recall')};batches=0
        demo_count=0
        for _ in range(self.epochs):
            indices=torch.randperm(len(rows)).tolist()
            for start in range(0,len(indices),self.minibatch):
                batch=[rows[i] for i in indices[start:start+self.minibatch]];summary=[]
                logp,entropy,value,logprobs,_=packed(self.model,batch,full=True,summary_out=summary if self.belief else None);device=logp.device
                old=torch.tensor([row['logp'] for row in batch],device=device)
                advantage=torch.tensor([row['_normalized_advantage'] for row in batch],device=device)
                returns=torch.tensor([row['return'] for row in batch],device=device)
                logratio=logp-old;ratio=logratio.exp()
                objective=torch.minimum(ratio*advantage,ratio.clamp(1-self.clip,1+self.clip)*advantage)
                # Dual clip bounds how hard one stale, very unlikely bad action can push.
                if self.dual_clip:objective=torch.where(advantage<0,torch.maximum(objective,self.dual_clip*advantage),objective)
                policy=-objective.mean()
                value_loss=(value-returns).square().mean();mean_entropy=entropy.mean()
                loss=policy+self.value_weight*value_loss-self.entropy*mean_entropy
                auxiliary=loss.new_zeros(())
                if demonstrations and imitation_weight>0:
                    chosen=torch.randint(len(demonstrations),(min(16,self.minibatch),)).tolist()
                    auxiliary=-packed(self.model,[demonstrations[i] for i in chosen])[0].mean()
                    loss=loss+imitation_weight*auxiliary;demo_count+=len(chosen)
                advised=self.advice_loss(batch,logprobs) if self.advice else None
                if advised is not None:loss=loss+self.advice*advised
                believed,recall=self.belief_loss(batch,summary[0]) if summary else (None,None)
                if believed is not None:loss=loss+self.belief*believed
                if not torch.isfinite(loss):raise FloatingPointError('Non-finite PPO loss')
                self.optimizer.zero_grad(set_to_none=True);loss.backward()
                norm=torch.nn.utils.clip_grad_norm_(self.model.parameters(),self.max_grad_norm)
                if not torch.isfinite(norm):raise FloatingPointError('Non-finite PPO gradients')
                self.optimizer.step();batches+=1
                stats=dict(policy_loss=float(policy.detach()),value_loss=float(value_loss.detach()),entropy=float(mean_entropy.detach()),
                    approx_kl=float(((ratio-1)-logratio).mean().detach()),clip_fraction=float(((ratio-1).abs()>self.clip).float().mean().detach()),gradient_norm=float(norm),imitation_loss=float(auxiliary.detach()),
                    advice_loss=float(advised.detach()) if advised is not None else 0.,
                    belief_loss=float(believed.detach()) if believed is not None else 0.,belief_hand_recall=recall or 0.)
                for key,value in stats.items():totals[key]+=value
        result={key:value/batches for key,value in totals.items()}
        result['value_refit_loss']=self.value_pass(rows) if self.value_epochs else 0.
        if not all(math.isfinite(value) for value in result.values()):raise FloatingPointError('Invalid PPO metrics')
        result.update(samples=len(rows),optimizer_steps=batches,imitation_weight=imitation_weight,demonstration_samples=demo_count);return result

    @torch.no_grad()
    def proximal_logp(self,batch,autocast=contextlib.nullcontext,chunk=1024):
        """Log-probability of every row's sampled move under the current weights (before this update's steps)."""
        device=next(self.model.parameters()).device;out=np.empty(batch.n,dtype=np.float32)
        for part in batch.minibatches(chunk,shuffle=False):
            mb=batch.minibatch_segments(part,device) if batch.segments is not None else dict(batch.minibatch(part,device),index=part)
            with torch.no_grad():logits,_=self.forward_minibatch(mb,autocast)
            out[mb['index']]=segment_log_softmax(logits,mb['owners'],mb['size'])[mb['selected']].cpu().numpy()
        return out

    def update_packed(self,rows,amp=None,decoupled=False,rho_max=2.):
        """PPO.update's objective (clip, dual clip, value MSE, entropy, critic refit) on a batch packed once.
        Differences, all for speed (2026-11-07): statistics stay on the GPU and are read once per epoch, so the CPU
        queues the next minibatch while the GPU works; amp='bf16' runs the network under bfloat16 autocast (the
        softmax, losses and optimizer stay float32); per-row policy weights row['weight'] (PackedRows). A non-finite
        loss or gradient norm restores the weights and Adam state from before the update and raises, as update() does
        before stepping. Belief and imitation terms are not supported here. The advice term (self.advice > 0, rows with
        row['advice']) is update()'s advice_loss: -log(1 - probability left on the advised-against options), averaged
        over the advised rows of each minibatch; advice_loss and avoided_mass (that probability) are reported.
        The encouragement term (self.encourage > 0, rows with row['encourage'], 2026-11-09) is its mirror image:
        -log(probability on the encouraged options), a log-sum-exp of their log-probabilities (finite gradient even when
        the policy gives them ~0), averaged over the encouraged rows; encourage_loss and encouraged_mass are reported.

        decoupled=True (decoupled PPO, Hilton et al. 2021) is for rows sampled by slightly older weights (the async
        collector): the clip is centred on the policy at the start of this update (proximal) instead of the sampling
        policy, and the sampling lag is corrected by the importance weight proximal/sampling, truncated at rho_max.
        With no lag the weight is 1 and the objective equals the ordinary one; approx_kl and clip_fraction then measure
        this update's own change, as they did before collection became asynchronous.

        KL statistics (2026-11-14, user-approved): approx_kl is the mean over minibatches of the sampled rows' (ratio-1)-
        log(ratio). A row whose move the proximal policy has nearly given up (importance weight proximal/sampling below
        KL_MIN_IMPORTANCE, decoupled only) stays in the objective (its weight is that tiny importance, then the clip) but,
        like a forced try, is left out of the KL statistics: one such row swinging back during the update puts e^20/256
        into one minibatch and ~3,900 into the update's mean (sim/runs/ygo04-rules1120/diagnostics/kl-spikes/20261114).
        approx_kl_median (the median minibatch value) and kl_rows_excluded are reported alongside."""
        if self.belief:raise ValueError('update_packed has no belief term')
        batch=PackedRows(rows,self.segment);device=next(self.model.parameters()).device
        if (batch.segments is not None)!=bool(getattr(self.model,'memory',0)):raise ValueError('Rows and network disagree about memory')
        advising=bool(self.advice) and batch.avoid is not None
        advice_sum=torch.zeros((),device=device);avoided_sum=torch.zeros((),device=device);advised_rows=torch.zeros((),device=device)
        encouraging=bool(self.encourage) and batch.boost is not None
        encourage_sum=torch.zeros((),device=device);encouraged_sum=torch.zeros((),device=device);encouraged_rows=torch.zeros((),device=device)
        autocast=(lambda:torch.autocast(device_type=device.type,dtype=torch.bfloat16)) if amp=='bf16' else contextlib.nullcontext
        lag={}
        if decoupled:
            proximal=self.proximal_logp(batch,autocast);behaviour=batch.logp.copy()
            shift=proximal-behaviour;batch.logp=proximal
            # KL(sampling || proximal) from the sampled moves, the same estimator as approx_kl (forced tries left out).
            free=batch.sampled>0;s=shift[free] if free.any() else shift[:0]
            with np.errstate(over='ignore'):  # a forced try's shift can overflow exp; the weight is capped at rho_max anyway
                batch.importance=np.minimum(np.exp(shift),rho_max).astype(np.float32)
                lag=dict(lag_kl=float(np.mean(np.expm1(s)-s)) if len(s) else 0.,importance_mean=float(batch.importance.mean()),
                         importance_truncated=float(np.mean(np.exp(shift)>rho_max)))
            # Rows the proximal policy has nearly given up stay in the objective but not in the KL statistics (docstring).
            given_up=free&(batch.importance<self.KL_MIN_IMPORTANCE)
            batch.sampled=np.where(given_up,0.,batch.sampled).astype(np.float32);lag['kl_rows_excluded']=int(given_up.sum())
        backup=dict(model={k:v.detach().clone() for k,v in self.model.state_dict().items()},optimizer=copy.deepcopy(self.optimizer.state_dict()))
        keys=('policy_loss','value_loss','entropy','approx_kl','clip_fraction','gradient_norm')
        totals=torch.zeros(len(keys),device=device);batches=0;kls=[]
        # The search teacher (teacher_term): its chunks are spread evenly over the minibatches, round robin over the epochs,
        # so each teacher row is seen once per update and the steps it shares stay ordinary PPO steps otherwise.
        teaching=self.teacher if self.teacher and self.teacher.get('chunks') and self.teacher.get('weight',0)>0 else None
        teacher_stats=dict(loss=0.,mass=0.,target=0.,satisfied=0.,rows=0)
        try:
            for epoch in range(self.epochs):
                parts=batch.minibatches(self.minibatch);at={}
                if teaching:
                    mine=teaching['chunks'][epoch::self.epochs]
                    for slot,chunk in zip(np.linspace(0,len(parts)-1,len(mine)).round().astype(int) if mine else (),mine):at.setdefault(int(slot),[]).append(chunk)
                for step,part in enumerate(parts):
                    if batch.segments is not None:mb=batch.minibatch_segments(part,device);index=mb['index']
                    else:index=part;mb=batch.minibatch(index,device)
                    size=mb['size']
                    logits,value=self.forward_minibatch(mb,autocast)
                    logprobs=segment_log_softmax(logits,mb['owners'],size);value=value.float()
                    logp=logprobs[mb['selected']]
                    entropy=torch.zeros(size,device=device).scatter_add(0,mb['owners'],-(logprobs.exp()*logprobs))
                    # Capped at e^20: beyond the clip a row's gradient is already zero, and a forced try's e^-40 move must not
                    # overflow float32 (an inf ratio would turn the update into NaN and abort it).
                    logratio=(logp-mb['logp']).clamp(max=20.);ratio=logratio.exp();advantage=mb['advantage']
                    objective=torch.minimum(ratio*advantage,ratio.clamp(1-self.clip,1+self.clip)*advantage)
                    if self.dual_clip:objective=torch.where(advantage<0,torch.maximum(objective,self.dual_clip*advantage),objective)
                    weight=mb['weight']
                    if decoupled:weight=weight*torch.from_numpy(batch.importance[index]).to(device,non_blocking=True)
                    policy=-(weight*objective).mean()
                    value_loss=(value-mb['returns']).square().mean();mean_entropy=entropy.mean()
                    loss=policy+self.value_weight*value_loss-self.entropy*mean_entropy
                    if advising:
                        advised=mb['advised']
                        avoided=torch.zeros(size,device=device).scatter_add(0,mb['owners'],logprobs.exp()*mb['avoid'])
                        term=-torch.log1p(-avoided.clamp(max=1-1e-6))*advised
                        count=advised.sum()
                        loss=loss+self.advice*term.sum()/count.clamp(min=1.)
                        with torch.no_grad():advice_sum+=term.sum();avoided_sum+=(avoided*advised).sum();advised_rows+=count
                    if encouraging:
                        encouraged=mb['encouraged']
                        masked=logprobs.masked_fill(mb['boost']==0,-1e4)  # finite: rows without an encouraged option get weight 0
                        top=torch.full((size,),-1e4,device=device).scatter_reduce(0,mb['owners'],masked.detach(),reduce='amax',include_self=True)
                        lse=top+torch.zeros(size,device=device).scatter_add(0,mb['owners'],(masked-top[mb['owners']]).exp()).log()
                        term=-lse*encouraged
                        count=encouraged.sum()
                        loss=loss+self.encourage*term.sum()/count.clamp(min=1.)
                        with torch.no_grad():encourage_sum+=term.sum();encouraged_sum+=(lse.exp()*encouraged).sum();encouraged_rows+=count
                    for chunk in at.get(step,()):
                        term,picked,logm=self.teacher_term(chunk,autocast,device)
                        loss=loss+teaching['weight']*term;k=len(chunk['counts'])
                        teacher_stats['loss']+=float(term)*k;teacher_stats['mass']+=float(picked.exp().sum());teacher_stats['target']+=float(logm.exp().sum())
                        teacher_stats['satisfied']+=float((picked>=logm-1e-6).float().sum());teacher_stats['rows']+=k
                    self.optimizer.zero_grad(set_to_none=True);loss.backward()
                    norm=torch.nn.utils.clip_grad_norm_(self.model.parameters(),self.max_grad_norm)
                    self.optimizer.step();batches+=1
                    with torch.no_grad():
                        free=mb['sampled'];kl=torch.where(free>0,(ratio-1)-logratio,torch.zeros_like(ratio)).sum()/free.sum().clamp(min=1.)
                        totals+=torch.stack((policy.detach(),value_loss.detach(),mean_entropy.detach(),kl,
                                             ((ratio-1).abs()>self.clip).float().mean(),norm.float()));kls.append(kl)
                if not bool(torch.isfinite(totals).all()):raise FloatingPointError('Non-finite PPO loss or gradients')
            result=dict(zip(keys,(totals/batches).tolist()));result['approx_kl_median']=float(torch.stack(kls).median())
            result['value_refit_loss']=self.value_pass_packed(batch,autocast) if self.value_epochs else 0.
            if not all(math.isfinite(value) for value in result.values()):raise FloatingPointError('Invalid PPO metrics')
        except FloatingPointError:
            self.model.load_state_dict(backup['model']);self.optimizer.load_state_dict(backup['optimizer']);raise
        advice=dict(advice_loss=0.)
        if advising:
            seen=max(1.,float(advised_rows))
            advice=dict(advice_loss=float(advice_sum)/seen,avoided_mass=float(avoided_sum)/seen,advised_rows=int(batch.advised.sum()),advice_weight=float(self.advice))
        if encouraging:
            seen=max(1.,float(encouraged_rows))
            advice.update(encourage_loss=float(encourage_sum)/seen,encouraged_mass=float(encouraged_sum)/seen,
                          encouraged_rows=int(batch.encouraged.sum()),encourage_weight=float(self.encourage))
        if teaching:
            # teacher_mass / teacher_target: mean P(the search's move) when its row was used (before that step) and mean m;
            # teacher_satisfied: share of those rows already at m (the term is 0 there)
            seen=max(1,teacher_stats['rows'])
            advice.update(teacher_loss=teacher_stats['loss']/seen,teacher_mass=teacher_stats['mass']/seen,teacher_target=teacher_stats['target']/seen,
                          teacher_satisfied=teacher_stats['satisfied']/seen,teacher_rows=int(teacher_stats['rows']),teacher_weight=float(teaching['weight']))
        result.update(imitation_loss=0.,belief_loss=0.,belief_hand_recall=0.,samples=batch.n,optimizer_steps=batches,
                      imitation_weight=0.,demonstration_samples=0,amp=amp or 'fp32',**advice,**lag)
        if batch.segments is not None:result.update(memory_segments=len(batch.segments),segment_length=self.segment)
        return result

    def value_pass_packed(self,batch,autocast=contextlib.nullcontext):
        """value_pass on a PackedRows batch: critic-only refit, encoder and policy fixed."""
        if batch.segments is not None:raise ValueError('The critic refit has no sequence path for memory networks')
        heads=[p for name,p in self.model.named_parameters() if name.startswith(('critic.','value_head.'))]
        device=next(self.model.parameters()).device;total=torch.zeros((),device=device);steps=0
        for _ in range(self.value_epochs):
            order=torch.randperm(batch.n).numpy()
            for start in range(0,batch.n,self.minibatch):
                index=order[start:start+self.minibatch]
                states=torch.from_numpy(np.ascontiguousarray(batch.states[index])).to(device,non_blocking=True)
                returns=torch.from_numpy(batch.returns[index]).to(device,non_blocking=True)
                with torch.no_grad(),autocast():features=self.model.features(states)
                with autocast():prediction=self.model.critic_head(features)
                loss=(prediction.float()-returns).square().mean()
                self.optimizer.zero_grad(set_to_none=True);(self.value_weight*loss).backward()
                torch.nn.utils.clip_grad_norm_(heads,self.max_grad_norm);self.optimizer.step();total+=loss.detach();steps+=1
        mean=float(total/max(1,steps))
        if not math.isfinite(mean):raise FloatingPointError('Non-finite value refit loss')
        return mean

    def imitate(self,rows,epochs=1,value_rows=None,value_weight=.5):
        """Optional teacher warm-up, kept distinct from PPO self-play updates."""
        losses=[];value_losses=[]
        for _ in range(epochs):
            indices=torch.randperm(len(rows)).tolist()
            for start in range(0,len(indices),self.minibatch):
                batch=[rows[i] for i in indices[start:start+self.minibatch]];logp,_,_=packed(self.model,batch)
                bc=-logp.mean();loss=bc
                if value_rows:
                    chosen=torch.randint(len(value_rows),(len(batch),)).tolist();device=logp.device
                    state=torch.as_tensor(np.stack([value_rows[i]['state'] for i in chosen]),dtype=torch.float32,device=device)
                    targets=torch.tensor([value_rows[i]['value_target'] for i in chosen],device=device)
                    values=self.model.values(state)
                    mse=(values-targets).square().mean();loss=loss+value_weight*mse;value_losses.append(float(mse.detach()))
                if not torch.isfinite(loss):raise FloatingPointError('Non-finite human pretraining loss')
                self.optimizer.zero_grad(set_to_none=True);loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(),self.max_grad_norm);self.optimizer.step();losses.append(float(loss.detach()))
        return dict(samples=len(rows),epochs=epochs,optimizer_steps=len(losses),imitation_loss=float(np.mean(losses)) if losses else 0,value_loss=float(np.mean(value_losses)) if value_losses else 0)

    def distill(self,rows,epochs=1):
        """Kickstart a new architecture: match a teacher network's full candidate
        distribution (row['teacher']) and its games' returns. Not PPO experience."""
        losses=[];value_losses=[]
        for _ in range(epochs):
            indices=torch.randperm(len(rows)).tolist()
            for start in range(0,len(indices),self.minibatch):
                batch=[rows[i] for i in indices[start:start+self.minibatch]]
                _,_,values,logprobs,_=packed(self.model,batch,full=True);device=values.device
                teacher=torch.as_tensor(np.concatenate([row['teacher'] for row in batch]),dtype=torch.float32,device=device)
                returns=torch.tensor([row['return'] for row in batch],device=device)
                policy=-(teacher*logprobs).sum()/len(batch);mse=(values-returns).square().mean()
                loss=policy+self.value_weight*mse
                if not torch.isfinite(loss):raise FloatingPointError('Non-finite distillation loss')
                self.optimizer.zero_grad(set_to_none=True);loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(),self.max_grad_norm);self.optimizer.step()
                losses.append(float(policy.detach()));value_losses.append(float(mse.detach()))
        return dict(samples=len(rows),epochs=epochs,optimizer_steps=len(losses),policy_cross_entropy=float(np.mean(losses[-50:])) if losses else 0,
                    value_loss=float(np.mean(value_losses[-50:])) if value_losses else 0)


@torch.no_grad()
def agreement(model,rows,minibatch=256):
    """Share of decisions where the student's argmax equals the teacher's."""
    same=0
    for start in range(0,len(rows),minibatch):
        batch=rows[start:start+minibatch];probs=candidate_probabilities(model,batch).cpu().numpy();offset=0
        for row in batch:
            size=len(row['actions']);same+=int(probs[offset:offset+size].argmax()==np.asarray(row['teacher']).argmax());offset+=size
    return same/len(rows) if rows else None


@torch.no_grad()
def supervised_metrics(model,rows,value_rows,minibatch=64):
    losses=[];squared=[];correct=0
    for start in range(0,len(rows),minibatch):
        batch=rows[start:start+minibatch];logs,_,_=packed(model,batch);losses.extend((-logs).cpu().tolist())
        for row in batch:
            distribution,_=model.distribution(row['state'],row['actions']);correct+=int(int(distribution.logits.argmax())==row['choice'])
    device=next(model.parameters()).device
    for start in range(0,len(value_rows),minibatch):
        batch=value_rows[start:start+minibatch]
        states=torch.as_tensor(np.stack([r['state'] for r in batch]),dtype=torch.float32,device=device)
        targets=torch.tensor([r['value_target'] for r in batch],device=device)
        squared.extend((model.values(states)-targets).square().cpu().tolist())
    return dict(samples=len(rows),cross_entropy=float(np.mean(losses)) if losses else None,accuracy=correct/len(rows) if rows else None,
                value_samples=len(value_rows),value_mse=float(np.mean(squared)) if squared else None)
