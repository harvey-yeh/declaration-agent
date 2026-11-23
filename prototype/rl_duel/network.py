"""Ragged candidate actor-critics: the policy never receives an engine object."""
import math
import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical
from .features import STATE_DIM,ACTION_DIM,N_CODES,CARD_DIM,FRAME_DIM,EFFECT_RECORD_DIM,HISTORY,PHASES,PROMPTS,EFFECTS,OPS


class PolicyValue(nn.Module):
    architecture='mlp'
    def __init__(self,hidden=128):
        super().__init__();self.hidden=hidden
        self.state_net=nn.Sequential(nn.Linear(STATE_DIM,hidden),nn.Tanh(),nn.Linear(hidden,hidden),nn.Tanh())
        self.action_net=nn.Sequential(nn.Linear(ACTION_DIM,hidden),nn.Tanh(),nn.Linear(hidden,hidden),nn.Tanh())
        self.action_bias=nn.Linear(hidden,1);self.value_head=nn.Linear(hidden,1)

    @property
    def config(self):return dict(hidden=self.hidden)

    def forward(self,states,actions,owners,summary_out=None,max_count=None,counts=None):
        encoded=self.state_net(states);choices=self.action_net(actions)
        logits=(encoded[owners]*choices).sum(-1)/math.sqrt(self.hidden)+self.action_bias(choices).squeeze(-1)
        return logits,self.value_head(encoded).squeeze(-1)

    def values(self,states):return self.value_head(self.state_net(states)).squeeze(-1)
    def features(self,states):return self.state_net(states)
    def critic_head(self,features):return self.value_head(features).squeeze(-1)

    def distribution(self,state,actions):
        device=next(self.parameters()).device
        states=torch.as_tensor(np.asarray(state),dtype=torch.float32,device=device).unsqueeze(0)
        choices=torch.as_tensor(np.asarray(actions),dtype=torch.float32,device=device)
        logits,values=self(states,choices,torch.zeros(len(actions),dtype=torch.long,device=device))
        return Categorical(logits=logits),values[0]

    @torch.no_grad()
    def act(self,observation,deterministic=False):
        distribution,value=self.distribution(observation.state,observation.actions)
        action=distribution.logits.argmax() if deterministic else distribution.sample()
        return int(action),float(distribution.log_prob(action)),float(value)

    @torch.no_grad()
    def value(self,state):
        device=next(self.parameters()).device
        row=torch.as_tensor(state,dtype=torch.float32,device=device).unsqueeze(0)
        return float(self.values(row)[0])


# Offsets of encode_state's flat layout; the card network reads it as tokens.
SCALARS=32+len(PHASES)+len(PROMPTS)
SEGMENTS=(('scalars',SCALARS,1),('zones',N_CODES,8),('field',CARD_DIM,16),('seen',N_CODES,2),('effect_totals',3*len(EFFECTS),1),
          ('records',EFFECT_RECORD_DIM,16),('materials',N_CODES+1,16),('stack',FRAME_DIM,8),('history',FRAME_DIM+6,HISTORY),
          ('context',ACTION_DIM,1),('selected',N_CODES,1))
assert sum(width*count for _,width,count in SEGMENTS)==STATE_DIM
ACTION_CARDS=len(OPS)
# Auxiliary guess of the opponent's cards per zone (52 codes each). Its labels are the
# true hidden cards, used only as a training target; they are never a network input.
BELIEF_ZONES=('hand','back');BELIEF_CODES=52
BELIEF_SEED=20261105


def split_state(states):
    parts={};offset=0
    for name,width,count in SEGMENTS:
        parts[name]=states[:,offset:offset+width*count].reshape(len(states),count,width);offset+=width*count
    return parts


def mlp(inputs,width,depth=2):
    layers=[];size=inputs
    for _ in range(depth):layers+=[nn.Linear(size,width),nn.GELU()];size=width
    return nn.Sequential(*layers[:-1])


class CardNet(nn.Module):
    """Card-level attention: one shared card encoder for every slot, hand/grave bags,
    attention across cards, effects, the response stack and recent history; each
    candidate attends to those tokens through the cards it names."""
    architecture='card_attention'
    def __init__(self,width=128,layers=2,heads=4,memory=0):
        super().__init__();self.width=width;self.layers=layers;self.heads=heads;self.hidden=width;self.memory=memory
        self.card=mlp(CARD_DIM,width);self.code=nn.Linear(N_CODES,width,bias=False);self.material=nn.Linear(N_CODES+1,width)
        self.effect=mlp(EFFECT_RECORD_DIM,width);self.frame=mlp(FRAME_DIM+6,width)
        self.scalars=mlp(SCALARS+3*len(EFFECTS),width)
        rest=ACTION_DIM-ACTION_CARDS-3*CARD_DIM
        self.action_base=mlp(ACTION_CARDS+rest,width);self.roles=nn.ModuleList(nn.Linear(width,width,bias=False) for _ in range(3))
        self.tokens=3+8+2+16+16+8+HISTORY;self.slot=nn.Parameter(torch.zeros(self.tokens,width));nn.init.normal_(self.slot,std=.02)
        layer=nn.TransformerEncoderLayer(width,heads,4*width,dropout=0.,activation='gelu',batch_first=True,norm_first=True)
        self.encoder=nn.TransformerEncoder(layer,layers,enable_nested_tensor=False);self.norm=nn.LayerNorm(width)
        self.summary=mlp(2*width,width)
        self.query=nn.Linear(width,width);self.key=nn.Linear(width,width);self.value_projection=nn.Linear(width,width);self.attended=nn.Linear(width,width)
        self.action_norm=nn.LayerNorm(width);self.logit=mlp(3*width,width);self.logit_out=nn.Linear(width,1)
        self.critic=nn.Sequential(mlp(width,width,3),nn.GELU(),nn.Linear(width,1))
        # Registered last: checkpoints written before it gain it as trailing, fixed-seed parameters.
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(BELIEF_SEED)
            self.belief=nn.Sequential(nn.Linear(width,width),nn.GELU(),nn.Linear(width,len(BELIEF_ZONES)*BELIEF_CODES))
        # Start at the base rate (about 5 of 52 cards held) so a fresh head's gradient does not crowd the shared clip.
        nn.init.zeros_(self.belief[2].weight);nn.init.constant_(self.belief[2].bias,-2.3)
        # Recurrent memory (2026-11-13, user: 「加上LSTM」): one LSTM cell per learning seat carries a state across that
        # seat's decisions of a game; its read-out is added to the decision summary. Registered after belief and with a
        # zero read-out, so a stateless checkpoint loads into a memory network and plays exactly as before until the
        # read-out has learned something. The feature network, the candidate attention and the training-only critic's
        # features (features()) stay stateless.
        if memory:
            self.lstm=nn.LSTMCell(width,memory);self.recall=nn.Linear(memory,width)
            nn.init.zeros_(self.recall.weight);nn.init.zeros_(self.recall.bias)

    @property
    def config(self):
        config=dict(width=self.width,layers=self.layers,heads=self.heads)
        if self.memory:config['memory']=self.memory  # absent for stateless networks: their checkpoints keep their config
        return config

    def memory_state(self,count,device=None):
        """A fresh (zero) memory for `count` seats: (h, c) each (count, memory)."""
        device=device or next(self.parameters()).device
        return torch.zeros(count,self.memory,device=device),torch.zeros(count,self.memory,device=device)

    def cell(self,summary,h,c):
        """The LSTM step in float32 even under bf16 autocast: the carried state must not lose precision over a game."""
        with torch.autocast(device_type=summary.device.type,enabled=False):return self.lstm(summary.float(),(h.float(),c.float()))

    def remember(self,summary,memory):
        """One memory step for a batch of independent decisions: (summary', (h', c'))."""
        h,c=self.cell(summary,memory[0],memory[1])
        return summary+self.recall(h).to(summary.dtype),(h,c)

    def encode_actions(self,actions):
        op=actions[:,:ACTION_CARDS];cards=actions[:,ACTION_CARDS:ACTION_CARDS+3*CARD_DIM].reshape(len(actions),3,CARD_DIM)
        rest=actions[:,ACTION_CARDS+3*CARD_DIM:]
        encoded=self.action_base(torch.cat((op,rest),-1))
        for role in range(3):
            card=cards[:,role];present=card[:,-1:]
            encoded=encoded+present*self.roles[role](self.card(card))
        return encoded

    def encode_states(self,states):
        p=split_state(states);field=p['field']
        tokens=torch.cat((self.scalars(torch.cat((p['scalars'][:,0],p['effect_totals'][:,0]),-1)).unsqueeze(1),
            self.encode_actions(p['context'][:,0]).unsqueeze(1),self.code(p['selected']),self.code(p['zones']),self.code(p['seen']),
            self.card(field)+self.material(p['materials']),self.effect(p['records']),
            self.frame(torch.cat((p['stack'],p['stack'].new_zeros(*p['stack'].shape[:2],6)),-1)),self.frame(p['history'])),1)+self.slot
        always=states.new_ones(len(states),13,dtype=torch.bool)
        present=torch.cat((always,field[...,-1]>.5,p['records'].abs().sum(-1)>0,p['stack'].abs().sum(-1)>0,p['history'].abs().sum(-1)>0),1)
        encoded=self.norm(self.encoder(tokens,src_key_padding_mask=~present))
        weights=present.unsqueeze(-1).float();pooled=(encoded*weights).sum(1)/weights.sum(1)
        return encoded,present,self.summary(torch.cat((encoded[:,0],pooled),-1))

    # 'sdpa' (default since 2026-11-07) or 'gather' (the original); same function up to float rounding.
    attention_impl='sdpa'

    def gather_attention(self,choices,tokens,present,owners):
        """Original candidate attention: copies its decision's keys and values once per candidate."""
        heads=self.heads;size=self.width//heads
        query=self.query(choices).view(-1,heads,size);keys=self.key(tokens)[owners].view(len(owners),self.tokens,heads,size)
        scores=torch.einsum('ahd,athd->aht',query,keys)/math.sqrt(size)
        scores=scores.masked_fill(~present[owners].unsqueeze(1),-torch.inf)
        values=self.value_projection(tokens)[owners].view(len(owners),self.tokens,heads,size)
        return self.attended(torch.einsum('aht,athd->ahd',scores.softmax(-1),values).reshape(len(owners),self.width))

    BUCKETS=(8,32,128)  # candidate-count groups padded separately (a decision can have 500+ candidates)

    @staticmethod
    def _padded(query,keys,values,present,owners,max_count=None):
        """query (A,H,D) per candidate, keys/values (B,H,T,D) and present (B,T) per decision -> (A,H,D)."""
        batch=keys.shape[0];count=len(owners);counts=torch.bincount(owners,minlength=batch)
        if max_count is None:max_count=int(counts.max())
        # Position of each candidate inside its decision (owners need not be sorted).
        order=torch.argsort(owners,stable=True);starts=torch.cumsum(counts,0)-counts
        rank=torch.empty_like(owners);rank[order]=torch.arange(count,device=owners.device)-starts[owners[order]]
        padded=query.new_zeros(batch,max_count,*query.shape[1:]).index_put((owners,rank),query)
        out=nn.functional.scaled_dot_product_attention(padded.transpose(1,2),keys,values,attn_mask=present[:,None,None,:])
        return out.transpose(1,2)[owners,rank]

    def padded_attention(self,choices,tokens,present,owners,max_count=None,counts=None):
        """Candidates padded per decision, scaled_dot_product_attention over each decision's own tokens: no
        per-candidate copy of keys and values. counts (CPU, per decision, owners = repeat_interleave of them) lets
        decisions be grouped by candidate count without a GPU sync; max_count alone pads everything to one size."""
        batch,length,width=tokens.shape;heads=self.heads;size=width//heads;count=len(owners)
        if not count:return choices.new_zeros(0,width)
        query=self.query(choices).view(count,heads,size)
        keys=self.key(tokens).view(batch,length,heads,size).transpose(1,2)
        values=self.value_projection(tokens).view(batch,length,heads,size).transpose(1,2)
        if counts is None:
            return self.attended(self._padded(query,keys,values,present,owners,max_count).reshape(count,width))
        counts=np.asarray(counts,dtype=np.int64);group=np.searchsorted(self.BUCKETS,counts)
        if (group==group[0]).all():
            return self.attended(self._padded(query,keys,values,present,owners,int(counts.max())).reshape(count,width))
        device=tokens.device;offsets=np.cumsum(counts)-counts;out=query.new_zeros(count,heads,size)
        for g in np.unique(group):
            ids=np.flatnonzero(group==g);c=counts[ids];total=int(c.sum())
            picked=torch.from_numpy(np.arange(total)-np.repeat(np.cumsum(c)-c,c)+np.repeat(offsets[ids],c)).to(device)
            local=torch.repeat_interleave(torch.arange(len(ids),device=device),torch.from_numpy(c).to(device),output_size=total)
            ids=torch.from_numpy(ids).to(device)
            out=out.index_put((picked,),self._padded(query[picked],keys[ids],values[ids],present[ids],local,int(c.max())))
        return self.attended(out.reshape(count,width))

    def forward(self,states,actions,owners,summary_out=None,max_count=None,counts=None,memory=None,lengths=None):
        """logits per candidate and a value per decision. A memory network (self.memory > 0) also needs its seats'
        memories: memory=(h, c) per decision for independent decisions (returns (logits, values, (h', c'))), or
        lengths=[...] with memory=(h0, c0) per segment for training sequences: the decisions are consecutive rows of
        segment 0 (lengths[0] of them), then segment 1, ... and each segment starts from its (h0, c0)."""
        tokens,present,summary=self.encode_states(states);choices=self.encode_actions(actions)
        if summary_out is not None:summary_out.append(summary)  # the auxiliary belief loss reuses this pass
        if self.attention_impl=='gather':attended=self.gather_attention(choices,tokens,present,owners)
        else:attended=self.padded_attention(choices,tokens,present,owners,max_count,counts)
        choices=self.action_norm(choices+attended)
        new_memory=None
        if self.memory:
            if memory is None:raise ValueError('A memory network needs its seats\' memories (memory=(h, c))')
            if lengths is None:summary,new_memory=self.remember(summary,memory)
            else:summary=self.sequence(summary,memory,lengths)
        elif memory is not None:raise ValueError('A stateless network takes no memory')
        # Candidates compare against the mean of their siblings, not padded pairs.
        sizes=torch.zeros(len(states),device=states.device).index_add_(0,owners,torch.ones(len(owners),device=states.device))
        # choices' dtype, not summary's: under bf16 autocast the layer norm returns float32 while summary is bfloat16.
        siblings=choices.new_zeros(summary.shape).index_add_(0,owners,choices)/sizes.clamp(min=1).unsqueeze(-1)
        logits=self.logit_out(nn.functional.gelu(self.logit(torch.cat((choices,summary[owners],siblings[owners]),-1)))).squeeze(-1)
        values=self.critic(summary).squeeze(-1)
        return (logits,values,new_memory) if new_memory is not None else (logits,values)

    def sequence(self,summary,memory,lengths):
        """The memory run step by step along training segments: summary rows are segment 0's decisions in order, then
        segment 1's, ...; memory=(h0, c0) one per segment (the actor's memory at each segment's first decision)."""
        lengths=np.asarray(lengths,dtype=np.int64);starts=np.cumsum(lengths)-lengths;device=summary.device
        h,c=memory[0].float(),memory[1].float();out=torch.empty_like(summary)
        for t in range(int(lengths.max())):
            active=np.flatnonzero(lengths>t);rows=torch.from_numpy(starts[active]+t).to(device);picked=torch.from_numpy(active).to(device)
            if len(active)==len(lengths):h,c=self.cell(summary[rows],h,c);hs=h
            else:
                hs,cs=self.cell(summary[rows],h[picked],c[picked]);h=h.index_copy(0,picked,hs);c=c.index_copy(0,picked,cs)
            out[rows]=summary[rows]+self.recall(hs).to(summary.dtype)
        return out

    def values(self,states):
        """Values of positions outside a decision sequence (cut-off bootstraps): a memory network uses its session
        memory when one is open, else a zero memory."""
        summary=self.encode_states(states)[2]
        if self.memory:
            memory=self.session if getattr(self,'session',None) is not None and len(states)==1 else self.memory_state(len(states),states.device)
            summary,_=self.remember(summary,memory)
        return self.critic(summary).squeeze(-1)
    def features(self,states):return self.encode_states(states)[2]
    def critic_head(self,features):return self.critic(features).squeeze(-1)
    def beliefs(self,summary):return self.belief(summary).view(len(summary),len(BELIEF_ZONES),BELIEF_CODES)

    # Sequential single-game use (Python engine: rollout.episode, the concept exam, the website): a memory network keeps
    # one game's memory in `session`. begin_session() at every game start; act() advances it, distribution() only reads
    # it (search-style probes must not advance a game's memory).
    session=None
    def begin_session(self):
        self.session=self.memory_state(1) if self.memory else None
    def end_session(self):self.session=None

    def distribution(self,state,actions,advance=False):
        if not self.memory:return PolicyValue.distribution(self,state,actions)
        if self.session is None:raise ValueError('Memory network: call begin_session() when a game starts (sequential single-game use)')
        device=next(self.parameters()).device
        states=torch.as_tensor(np.asarray(state),dtype=torch.float32,device=device).unsqueeze(0)
        choices=torch.as_tensor(np.asarray(actions),dtype=torch.float32,device=device)
        logits,values,memory=self(states,choices,torch.zeros(len(actions),dtype=torch.long,device=device),memory=self.session)
        if advance:self.session=memory
        return Categorical(logits=logits),values[0]

    @torch.no_grad()
    def act(self,observation,deterministic=False):
        distribution,value=self.distribution(observation.state,observation.actions,advance=True)
        action=distribution.logits.argmax() if deterministic else distribution.sample()
        return int(action),float(distribution.log_prob(action)),float(value)

    value=PolicyValue.value


ARCHITECTURES={'mlp':PolicyValue,'card_attention':CardNet}


def build(architecture='mlp',config=None):
    if architecture not in ARCHITECTURES:raise ValueError('Unknown network architecture: '+str(architecture))
    return ARCHITECTURES[architecture](**(config or {}))
