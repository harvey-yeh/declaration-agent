"""NumPy inference of the trained card-attention policy (rl_duel.network.CardNet), for the live game.

No PyTorch: the packaged game only needs numpy and the exported weights (tools/export_neural.py). The forward
pass matches CardNet.forward for one decision (one state, its legal candidates); tests/test_neural_policy.py
checks it against the PyTorch network on real decisions. Only the policy is computed (no value or belief head); a
memory network's LSTM is stepped once per decision (decide()), the caller keeping each seat's memory.
"""
import json
import math
from pathlib import Path
import numpy as np
from rl_duel.features import STATE_DIM,ACTION_DIM,N_CODES,CARD_DIM,FRAME_DIM,EFFECT_RECORD_DIM,HISTORY,PHASES,PROMPTS,EFFECTS,OPS

SCALARS=32+len(PHASES)+len(PROMPTS)
SEGMENTS=(('scalars',SCALARS,1),('zones',N_CODES,8),('field',CARD_DIM,16),('seen',N_CODES,2),('effect_totals',3*len(EFFECTS),1),
          ('records',EFFECT_RECORD_DIM,16),('materials',N_CODES+1,16),('stack',FRAME_DIM,8),('history',FRAME_DIM+6,HISTORY),
          ('context',ACTION_DIM,1),('selected',N_CODES,1))
assert sum(width*count for _,width,count in SEGMENTS)==STATE_DIM
ACTION_CARDS=len(OPS)


def _erf(x):
    # Abramowitz & Stegun 7.1.26 (|error| < 1.5e-7), vectorised; torch's GELU uses the exact erf.
    sign=np.sign(x);x=np.abs(x);t=1./(1.+.3275911*x)
    y=1.-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-.284496736)*t+.254829592)*t*np.exp(-x*x)
    return sign*y


def gelu(x):return .5*x*(1.+_erf(x/math.sqrt(2.)))


def layer_norm(x,weight,bias,eps=1e-5):
    mean=x.mean(-1,keepdims=True);var=((x-mean)**2).mean(-1,keepdims=True)
    return (x-mean)/np.sqrt(var+eps)*weight+bias


def softmax(x,axis=-1):
    x=x-x.max(axis,keepdims=True);e=np.exp(x);return e/e.sum(axis,keepdims=True)


def sigmoid(x):return 1./(1.+np.exp(-np.clip(x,-60.,60.)))


class NeuralPolicy:
    def __init__(self,path):
        path=Path(path)
        with np.load(path,allow_pickle=False) as data:self.w={k:data[k].astype(np.float32) for k in data.files if k!='meta'};meta=data['meta']
        self.meta=json.loads(bytes(meta).decode('utf-8'))
        self.width=int(self.meta['width']);self.heads=int(self.meta['heads']);self.layers=int(self.meta['layers'])
        self.tokens=self.w['slot'].shape[0]

    # --- building blocks (weights are PyTorch's (out, in) layout)
    def linear(self,name,x,bias=True):
        y=x@self.w[name+'.weight'].T
        return y+self.w[name+'.bias'] if bias else y

    def mlp(self,name,x):return self.linear(name+'.2',gelu(self.linear(name+'.0',x)))

    def encode_actions(self,actions):
        op=actions[:,:ACTION_CARDS];cards=actions[:,ACTION_CARDS:ACTION_CARDS+3*CARD_DIM].reshape(len(actions),3,CARD_DIM)
        rest=actions[:,ACTION_CARDS+3*CARD_DIM:]
        encoded=self.mlp('action_base',np.concatenate((op,rest),-1))
        for role in range(3):
            card=cards[:,role];present=card[:,-1:]
            encoded=encoded+present*self.linear(f'roles.{role}',self.mlp('card',card),bias=False)
        return encoded

    def encode_state(self,state):
        parts={};offset=0
        for name,width,count in SEGMENTS:
            parts[name]=state[offset:offset+width*count].reshape(count,width);offset+=width*count
        field=parts['field'];stack=np.concatenate((parts['stack'],np.zeros((len(parts['stack']),6),np.float32)),-1)
        tokens=np.concatenate((
            self.mlp('scalars',np.concatenate((parts['scalars'][0],parts['effect_totals'][0]))[None]),
            self.encode_actions(parts['context']),
            self.linear('code',parts['selected'],bias=False),self.linear('code',parts['zones'],bias=False),self.linear('code',parts['seen'],bias=False),
            self.mlp('card',field)+self.linear('material',parts['materials']),
            self.mlp('effect',parts['records']),self.mlp('frame',stack),self.mlp('frame',parts['history'])),0)+self.w['slot']
        present=np.concatenate((np.ones(13,bool),field[:,-1]>.5,np.abs(parts['records']).sum(-1)>0,
                                np.abs(parts['stack']).sum(-1)>0,np.abs(parts['history']).sum(-1)>0))
        x=tokens;size=self.width//self.heads
        for n in range(self.layers):
            p=f'encoder.layers.{n}.'
            h=layer_norm(x,self.w[p+'norm1.weight'],self.w[p+'norm1.bias'])
            qkv=h@self.w[p+'self_attn.in_proj_weight'].T+self.w[p+'self_attn.in_proj_bias']
            q,k,v=(qkv[:,i*self.width:(i+1)*self.width].reshape(-1,self.heads,size).transpose(1,0,2) for i in range(3))
            scores=q@k.transpose(0,2,1)/math.sqrt(size)
            scores=np.where(present[None,None,:],scores,-np.inf)
            attended=(softmax(scores)@v).transpose(1,0,2).reshape(-1,self.width)
            x=x+self.linear(p+'self_attn.out_proj',attended)
            h=layer_norm(x,self.w[p+'norm2.weight'],self.w[p+'norm2.bias'])
            x=x+self.linear(p+'linear2',gelu(self.linear(p+'linear1',h)))
        encoded=layer_norm(x,self.w['norm.weight'],self.w['norm.bias'])
        pooled=encoded[present].mean(0)
        return encoded,present,self.mlp('summary',np.concatenate((encoded[0],pooled))[None])[0]

    # --- recurrent memory (CardNet memory > 0, 2026-11-13): one LSTM cell per seat, stepped once per decision
    @property
    def memory_size(self):return int(self.meta.get('memory') or 0)

    def initial_memory(self):
        """A seat's memory at the start of a game: zero (h, c), or None for a stateless network."""
        size=self.memory_size
        return (np.zeros(size,np.float32),np.zeros(size,np.float32)) if size else None

    def remember(self,summary,memory):
        """CardNet.remember for one decision: torch.nn.LSTMCell (gate order input, forget, cell, output), then the
        read-out added to the summary. Returns (summary', (h', c'))."""
        h,c=memory
        gates=(summary@self.w['lstm.weight_ih'].T+self.w['lstm.bias_ih']+h@self.w['lstm.weight_hh'].T+self.w['lstm.bias_hh'])
        i,f,g,o=np.split(gates,4)
        c=(sigmoid(f)*c+sigmoid(i)*np.tanh(g)).astype(np.float32);h=(sigmoid(o)*np.tanh(c)).astype(np.float32)
        return summary+self.linear('recall',h),(h,c)

    def logits(self,state,actions):
        """Scores of every legal candidate of one decision (higher is preferred); stateless networks only."""
        if self.memory_size:raise ValueError('Memory network: use decide(state, actions, memory)')
        return self.decide(state,actions)[0]

    def decide(self,state,actions,memory=None):
        """(scores of every legal candidate, the seat's memory after this decision). A memory network needs the seat's
        current memory (initial_memory() at a game's start) and advances it one step, as CardNet.forward does."""
        state=np.asarray(state,np.float32);actions=np.asarray(actions,np.float32)
        tokens,present,summary=self.encode_state(state);choices=self.encode_actions(actions)
        if self.memory_size:
            if memory is None:raise ValueError('A memory network needs its seat\'s memory')
            summary,memory=self.remember(summary,memory)
        elif memory is not None:raise ValueError('A stateless network takes no memory')
        size=self.width//self.heads;count=len(actions)
        query=self.linear('query',choices).reshape(count,self.heads,size)
        keys=self.linear('key',tokens).reshape(self.tokens,self.heads,size)
        values=self.linear('value_projection',tokens).reshape(self.tokens,self.heads,size)
        scores=np.einsum('ahd,thd->aht',query,keys)/math.sqrt(size)
        scores=np.where(present[None,None,:],scores,-np.inf)
        attended=self.linear('attended',np.einsum('aht,thd->ahd',softmax(scores),values).reshape(count,self.width))
        choices=layer_norm(choices+attended,self.w['action_norm.weight'],self.w['action_norm.bias'])
        siblings=choices.mean(0,keepdims=True)
        joined=np.concatenate((choices,np.repeat(summary[None],count,0),np.repeat(siblings,count,0)),-1)
        return self.linear('logit_out',gelu(self.mlp('logit',joined)))[:,0],memory

    def replay_value(self,state):
        """Stateless critic, exclusively for offline analysis; this is NOT a calibrated win probability."""
        if not self.meta.get('replay_value') or self.meta.get('memory'):
            raise ValueError('This export does not support replay value analysis')
        _,_,summary=self.encode_state(np.asarray(state,np.float32))
        x=gelu(self.linear('critic.0.0',summary))
        x=gelu(self.linear('critic.0.2',x))
        x=gelu(self.linear('critic.0.4',x))
        return float(self.linear('critic.2',x).reshape(-1)[0])

    # --- analysis-only heads (replay-value-v2 files; sim/tools/fit_replay_value.py). Never used for playing.
    @property
    def replay_version(self):
        """0: no replay analysis; 1: the policy's own value head only (replay_value); 2: calibrated analysis heads."""
        value=self.meta.get('replay_value')
        return 0 if not value or self.meta.get('memory') else 2 if value is not True and int(value)>=2 and 'analysis_own.0.weight' in self.w else 1

    def replay_summary(self,state):
        """The network's summary of one player's own view: encode_state(view, memory) without a decision context."""
        return self.encode_state(np.asarray(state,np.float32))[2]

    def _analysis(self,kind,x):
        # nn.Sequential(Linear, GELU, ..., Linear): linear layers at the even indices, the last one gives the logit.
        layer=0
        while f'analysis_{kind}.{layer+2}.weight' in self.w:x=gelu(self.linear(f'analysis_{kind}.{layer}',x));layer+=2
        logit=float(self.linear(f'analysis_{kind}.{layer}',x).reshape(-1)[0]);scale=self.meta['calibration'][kind]
        return 1./(1.+math.exp(-max(-60.,min(60.,scale['a']*logit+scale['b']))))

    def replay_from_summaries(self,own,opp=None):
        """own: calibrated P(this player wins) from its own view only. full: the same from both players' own views
        (post-game replay only; None without the other view). Summaries come from replay_summary(): one trunk pass
        per view serves both players' estimates of a frame."""
        if self.replay_version<2:raise ValueError('This export has no calibrated analysis heads')
        own=np.asarray(own,np.float32)
        return dict(own=self._analysis('own',own),full=None if opp is None else self._analysis('full',np.concatenate((own,np.asarray(opp,np.float32)))))
    replay_estimates_from_summaries=replay_from_summaries

    def replay_estimates(self,own_state,opp_state=None):
        """Calibrated win probabilities of the player whose view is own_state; opp_state is the other player's own
        view of the same position (both encoded without a decision context). Returns dict(own=..., full=... or None)."""
        return self.replay_from_summaries(self.replay_summary(own_state),None if opp_state is None else self.replay_summary(opp_state))
