"""Analysis-only value heads for the replay win-rate feature (2026-11-14, user: 「把你的建議都執行」, item 勝率分析 1).

Why: prototype/replay_analysis.py showed the policy network's own value head (stateless EMA of update 9839). On human
replays it is barely better than a constant 50% (sim/runs/ygo04-rules1120/diagnostics/replay-value-check/20261114).
This fits two fresh heads on the frozen summaries of that same network to the ACTUAL outcome of fresh games:
  own   one player's own-view summary -> P(that player wins)                       (what a player could know)
  full  [own summary, the other player's own-view summary] -> P(that player wins)  (post-game replay only)
Nothing here touches the main run, PPO, or any policy input; the heads are never used for playing.

collect  plays fresh games of the checkpoint (sampled moves, 10 HP both sides; a share against the C++ old Hell) with
         Runner.opponent_states and stores, per learning row, the frozen summaries of both views in shards.
         Encoding as the analysis feeds it: encode_state(view, memory) WITHOUT a decision context. The opponent view is
         recorded that way by the runner; the actor's row is normalised (phase=root, default context, no selected codes)
         so plan/cost/prompt sub-decisions look like a plain snapshot of the same position.
fit      splits BY GAME (train / calibration / test), trains both heads with binary cross-entropy (draw = 0.5), early
         stopping on the calibration games, Platt scaling on them, and scores the old head and the new heads on test.
export   writes the numpy file for prototype/neural_policy.NeuralPolicy.replay_estimates (replay-value-v2.npz).
"""
import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
DEFAULT_CHECKPOINT=SIM/'runs/ygo04-rules1120/diagnostics/pre-memory-u009839-ema.pt'


def parse():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action',choices=('collect','fit','export'))
    p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--checkpoint',type=Path,default=DEFAULT_CHECKPOINT)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--games',type=int,default=3000);p.add_argument('--hell-games',type=int,default=800);p.add_argument('--shard',type=int,default=200)
    p.add_argument('--threads',type=int,default=4);p.add_argument('--concurrent',type=int,default=64)
    p.add_argument('--seed-start',type=int,default=7_880_000_001);p.add_argument('--gpu-fraction',type=float,default=.12)
    p.add_argument('--epochs',type=int,default=40);p.add_argument('--target',type=Path,default=PROTO/'data/neural/replay-value-v2.npz')
    p.add_argument('--lr',type=float,default=1e-4);p.add_argument('--weight-decay',type=float,default=1e-2);p.add_argument('--dropout',type=float,default=.1)
    p.add_argument('--input-dropout',type=float,default=0.);p.add_argument('--patience',type=int,default=8,help='quarter-epoch evaluations without improvement')
    p.add_argument('--tag',default='',help='fit: write fit-<tag>.json / heads-<tag>.pt (hyper-parameter trials) instead of fit.json / heads.pt')
    p.add_argument('--rules-version',default='v1.12.2',help='Game version of the rules the checkpoint was trained on (meta rules_version)')
    return p.parse_args()


def setup(run):
    status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
    rules=Path(status['rules']['directory']);os.environ['XUANZHAN_RULES_DIR']=str(rules)
    launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig')) if (run/'launch.json').exists() else {}
    os.environ['XZ_ENGINE_BUILD']=str((launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build');os.environ.setdefault('OMP_NUM_THREADS','2')
    sys.path.insert(0,str(rules));sys.path.insert(0,str(SIM));sys.path.insert(0,str(PROTO))
    return status


def layout():
    """Offsets of the decision-context parts of a state vector (prototype/neural_policy.SEGMENTS)."""
    from rl_duel.features import STATE_DIM,ACTION_DIM,N_CODES,PHASES
    return dict(phase=slice(32,32+len(PHASES)),context=slice(STATE_DIM-ACTION_DIM-N_CODES,STATE_DIM-N_CODES),selected=slice(STATE_DIM-N_CODES,STATE_DIM))


def collect(a):
    run=a.run.resolve();setup(run)
    import numpy as np
    import torch
    import ygo_trainer as yt
    import xz_engine
    from full_critic import summaries
    from rl_duel.checkpoint import load
    from rl_duel import cpu
    from tools.paired_eval import lower_priority
    lower_priority();torch.set_num_threads(2)
    out=a.out.resolve();shards=out/'shards';shards.mkdir(parents=True,exist_ok=True)
    device=torch.device('cuda');torch.cuda.set_per_process_memory_fraction(a.gpu_fraction)
    model,payload=load(a.checkpoint,strict_engine=False);model.to(device).eval()
    if getattr(model,'memory',0):raise SystemExit('The analysis heads need a stateless checkpoint')
    auto=lambda:torch.autocast(device_type='cuda',dtype=torch.bfloat16)
    parts=layout();default=None
    threads=max(1,round(a.threads*cpu.share()))
    runner=xz_engine.Runner(threads);runner.opponent_states=True
    knowledge=json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'));runner.set_hell(knowledge,.5,.00089)
    total=a.games+a.hell_games;rng=random.Random(a.seed_start);kinds=[False]*a.games+[True]*a.hell_games;rng.shuffle(kinds)
    specs=[dict(index=k,seed=a.seed_start+2*k,seat=k%2 if not kinds[k] else rng.randrange(2),hell=kinds[k]) for k in range(total)]
    done_shards=sorted(shards.glob('shard-*.npz'));finished_before=set()
    for path in done_shards:
        with np.load(path) as z:finished_before.update(int(g) for g in z['finished_games'])
    queue=[s for s in specs if s['index'] not in finished_before];by_seed={s['seed']:s for s in specs}
    def launch(count):
        nonlocal queue
        part,queue=queue[:count],queue[count:]
        if part:runner.start([s['seed'] for s in part],[10]*len(part),[s['seat'] for s in part],[False]*len(part),.05,4000,[s['hell'] for s in part],[10]*len(part))
    buffer=dict(own=[],opp=[],game=[],viewer=[],actor_row=[],win=[],hell=[],progress=[],head=[],hp=[],finished=[])
    finished=len(finished_before);failures=0;rows=0;started=time.time();shard_index=len(done_shards)
    def flush():
        nonlocal shard_index
        if not buffer['finished']:return
        np.savez_compressed(shards/f'shard-{shard_index:04d}.npz',own=np.concatenate(buffer['own']) if buffer['own'] else np.zeros((0,model.width),np.float16),
            opp=np.concatenate(buffer['opp']) if buffer['opp'] else np.zeros((0,model.width),np.float16),
            game=np.asarray(buffer['game'],np.int32),viewer=np.asarray(buffer['viewer'],np.int8),actor_row=np.asarray(buffer['actor_row'],bool),
            win=np.asarray(buffer['win'],np.float32),hell=np.asarray(buffer['hell'],bool),progress=np.asarray(buffer['progress'],np.float32),
            head=np.asarray(buffer['head'],np.float32),hp=np.asarray(buffer['hp'],np.float32).reshape(-1,2),finished_games=np.asarray(buffer['finished'],np.int32))
        shard_index+=1
        for value in buffer.values():value.clear()
    def featurize(done):
        nonlocal finished,failures,rows,default
        for game in done:
            finished+=1;spec=by_seed[game['result']['seed']];buffer['finished'].append(spec['index'])
            winner=game['result'].get('winner')
            if game['failure'] or game['result'].get('error') or game['result'].get('unfinished') or winner not in (0,1,'draw'):failures+=1;continue
            final=max(1,int(game['final_version']))
            for actor,seat in sorted(game['seats'].items()):
                n=len(seat['choices'])
                if not n:continue
                actor=int(actor);states=np.array(seat['states'],dtype=np.float32,copy=True);others=np.asarray(seat['opp_states'],dtype=np.float32)
                if default is None:
                    default=dict(phase=others[0,parts['phase']].copy(),context=others[0,parts['context']].copy())
                    assert default['phase'][0]==1 and default['phase'].sum()==1,'opponent views should be root-phase snapshots'
                # The opponent view never carries a decision context; make the actor's row the same kind of snapshot.
                assert (others[:,parts['context']]==default['context']).all() and not others[:,parts['selected']].any()
                states[:,parts['phase']]=default['phase'];states[:,parts['context']]=default['context'];states[:,parts['selected']]=0
                own=summaries(model,list(states),auto);opp=summaries(model,list(others),auto)
                with torch.no_grad():head_own=model.critic_head(own).float().cpu().numpy();head_opp=model.critic_head(opp).float().cpu().numpy()
                own=own.half().cpu().numpy();opp=opp.half().cpu().numpy()
                progress=np.asarray(seat['versions'],dtype=np.float32)/final
                win_actor=.5 if winner=='draw' else float(winner==actor)
                # Scalars 0 and 11 of a state are the viewer's and the other player's HP / 20 (features.encode_state).
                hp_actor=np.stack((states[:,0]*20,states[:,11]*20),1)
                # Row as seen by the actor: own summary = actor's, opp summary = the other player's.
                buffer['own'].append(own);buffer['opp'].append(opp);buffer['game']+=[spec['index']]*n;buffer['viewer']+=[actor]*n
                buffer['actor_row']+=[True]*n;buffer['win']+=[win_actor]*n;buffer['hell']+=[spec['hell']]*n;buffer['progress']+=progress.tolist()
                buffer['head']+=head_own.tolist();buffer['hp']+=hp_actor.tolist()
                # The same position as seen by the other player (not deciding): its own summary first.
                buffer['own'].append(opp);buffer['opp'].append(own);buffer['game']+=[spec['index']]*n;buffer['viewer']+=[1-actor]*n
                buffer['actor_row']+=[False]*n;buffer['win']+=[1-win_actor]*n;buffer['hell']+=[spec['hell']]*n;buffer['progress']+=progress.tolist()
                buffer['head']+=head_opp.tolist();buffer['hp']+=hp_actor[:,::-1].tolist()
                rows+=2*n
        if len(buffer['finished'])>=a.shard:flush()
    launch(a.concurrent);last=time.time()
    while True:
        done=runner.collect()
        if done:featurize(done);launch(len(done))
        if not runner.active():
            if queue:launch(a.concurrent);continue
            break
        batch=runner.batch();c,l,v=yt.infer(model,batch['states'],batch['actions'],batch['counts'])
        runner.act(c.tolist(),l.tolist(),v.tolist())
        if time.time()-last>120:
            print(json.dumps(dict(phase='collect',finished=finished,of=total,rows=rows,failures=failures,minutes=round((time.time()-started)/60,1))),flush=True);last=time.time()
    featurize(runner.collect());flush()
    (out/'collect.json').write_text(json.dumps(dict(checkpoint=str(a.checkpoint),checkpoint_sha256=hashlib.sha256(Path(a.checkpoint).read_bytes()).hexdigest(),
        update=(payload.get('progress') or {}).get('updates'),games=a.games,hell_games=a.hell_games,finished=finished,failures=failures,
        seed_start=a.seed_start,hp=[10,10],sampled_moves=True,hell_budget=.5,engine_hashes=payload.get('engine_hashes'),
        encoding='encode_state(view, memory) without decision context; actor rows normalised to phase=root/default context/no selected codes',
        minutes=round((time.time()-started)/60,1)),ensure_ascii=False,indent=1),encoding='utf-8')
    print(json.dumps(dict(phase='collected',finished=finished,failures=failures,rows=rows,minutes=round((time.time()-started)/60,1))),flush=True)


# ---------------------------------------------------------------------------------------------------------------- fit
def load_shards(folder):
    import numpy as np
    keys=('own','opp','game','viewer','actor_row','win','hell','progress','head','hp')
    cols={k:[] for k in keys}
    for path in sorted(Path(folder).glob('shard-*.npz')):
        with np.load(path) as z:
            for k in keys:cols[k].append(z[k])
    return {k:np.concatenate(v) for k,v in cols.items()}


def auc(p,y):
    import numpy as np
    y=np.asarray(y)>.5;order=np.argsort(p,kind='mergesort');ranks=np.empty(len(p));ranks[order]=np.arange(1,len(p)+1)
    sorted_p=np.asarray(p)[order];start=0
    while start<len(p):
        end=start
        while end+1<len(p) and sorted_p[end+1]==sorted_p[start]:end+=1
        if end>start:ranks[order[start:end+1]]=(start+end+2)/2
        start=end+1
    n1=y.sum();n0=len(y)-n1
    return float((ranks[y].sum()-n1*(n1+1)/2)/(n1*n0)) if n1 and n0 else float('nan')


def score(p,y):
    import numpy as np
    p=np.asarray(p,np.float64);y=np.asarray(y,np.float64);keep=y!=.5
    return dict(rows=int(len(p)),brier=round(float(np.mean((p-y)**2)),4),auc=round(auc(p[keep],y[keep]),4),
                logloss=round(float(-np.mean(y*np.log(np.clip(p,1e-6,1))+(1-y)*np.log(np.clip(1-p,1e-6,1)))),4),mean=round(float(p.mean()),4))


def reliability(p,y,bins=10):
    import numpy as np
    out=[]
    for k in range(bins):
        lo,hi=k/bins,(k+1)/bins;m=(p>=lo)&((p<hi) if k<bins-1 else (p<=hi))
        if m.sum():out.append(dict(bin=f'{lo:.1f}-{hi:.1f}',rows=int(m.sum()),predicted=round(float(p[m].mean()),3),actual=round(float(y[m].mean()),3)))
    return out


def fit(a):
    setup(a.run.resolve())
    import numpy as np
    import torch
    from torch import nn
    from tools.paired_eval import lower_priority
    lower_priority();torch.set_num_threads(4)
    out=a.out.resolve();data=load_shards(out/'shards');width=data['own'].shape[1]
    device=torch.device('cuda');torch.cuda.set_per_process_memory_fraction(a.gpu_fraction)
    games=np.unique(data['game']);rng=np.random.default_rng(20261114);order=rng.permutation(games)
    n=len(order);test=set(order[:int(.2*n)].tolist());calib=set(order[int(.2*n):int(.35*n)].tolist())
    part=np.array([2 if g in test else 1 if g in calib else 0 for g in data['game']])
    # The summaries stay in host memory (half precision); only minibatches go to the GPU (the main run shares it).
    own=torch.from_numpy(data['own']);opp=torch.from_numpy(data['opp']);win=torch.from_numpy(data['win']).to(device)
    index={k:torch.from_numpy(np.flatnonzero(part==v)).to(device) for k,v in (('train',0),('calib',1),('test',2))}
    class Head(nn.Sequential):
        """FullCritic's layout (Linear, GELU, Linear, GELU, Linear, GELU, Linear; keys 0/2/4/6); dropout only while training."""
        def forward(self,x):
            x=nn.functional.dropout(x,a.input_dropout,self.training)
            for module in self:
                x=module(x)
                if isinstance(module,nn.GELU):x=nn.functional.dropout(x,a.dropout,self.training)
            return x
    def head(inputs):
        net=Head(nn.Linear(inputs,width),nn.GELU(),nn.Linear(width,width),nn.GELU(),nn.Linear(width,width),nn.GELU(),nn.Linear(width,1)).to(device)
        with torch.no_grad():net[-1].weight.zero_();net[-1].bias.zero_()
        return net
    def inputs(kind,i):
        i=i.cpu();x=own[i].to(device).float()
        return x if kind=='own' else torch.cat((x,opp[i].to(device).float()),-1)
    @torch.no_grad()
    def logits(net,kind,i):
        return torch.cat([net(inputs(kind,i[s:s+16384])).squeeze(-1) for s in range(0,len(i),16384)])
    bce=nn.BCEWithLogitsLoss()
    report=dict(protocol='replay-value-fit-v1',rows=int(len(part)),games=int(n),split=dict(train=int((part==0).sum()),calibration=int((part==1).sum()),test=int((part==2).sum()),
                test_games=len(test),calibration_games=len(calib)),hell_share_rows=round(float(data['hell'].mean()),3),win_mean=round(float(data['win'].mean()),4))
    heads={};calibration={}
    for kind in ('own','full'):
        torch.manual_seed(0);net=head(width if kind=='own' else 2*width);opt=torch.optim.AdamW(net.parameters(),lr=a.lr,weight_decay=a.weight_decay)
        # One label per game: the head starts to memorise games within about an epoch (measured on 1,000 games), so the
        # calibration games are scored four times per epoch and the best point is kept.
        best=(9.,None,0);curve=[];steps=0;every=max(1,len(index['train'])//2048//4);stop=False
        for epoch in range(a.epochs):
            perm=index['train'][torch.randperm(len(index['train']),device=device)]
            for s in range(0,len(perm),2048):
                net.train();i=perm[s:s+2048];loss=bce(net(inputs(kind,i)).squeeze(-1),win[i])
                opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step();steps+=1
                if steps%every:continue
                net.eval();valid=float(bce(logits(net,kind,index['calib']),win[index['calib']]));curve.append(round(valid,4))
                if valid<best[0]-1e-4:best=(valid,{k:v.detach().clone() for k,v in net.state_dict().items()},len(curve))
                elif len(curve)-best[2]>=a.patience:stop=True;break
            if stop:break
        net.load_state_dict(best[1]);net.eval();heads[kind]=net
        # Platt scaling on the calibration games: p = sigmoid(a * logit + b).
        z=logits(net,kind,index['calib']).double();y=win[index['calib']].double()
        scale=torch.ones(1,dtype=torch.double,device=device,requires_grad=True);shift=torch.zeros(1,dtype=torch.double,device=device,requires_grad=True)
        lbfgs=torch.optim.LBFGS([scale,shift],lr=.5,max_iter=200)
        def closure():
            lbfgs.zero_grad();loss=nn.functional.binary_cross_entropy_with_logits(scale*z+shift,y);loss.backward();return loss
        lbfgs.step(closure);calibration[kind]=dict(a=round(float(scale),5),b=round(float(shift),5))
        report[kind]=dict(epochs=round(best[2]/4,2),calibration_logloss_curve=curve,platt=calibration[kind])
        print(json.dumps(dict(kind=kind,epochs=round(best[2]/4,2),valid=curve,platt=calibration[kind])),flush=True)
    # ---- test games: the old own-view head, the new heads, and a HP-difference logistic fitted on train --------------
    t=index['test'].cpu().numpy();y=data['win'][t];preds={}
    preds['v1_head']=np.clip((data['head'][t]+1)/2,0,1)
    # The old head with the same Platt scaling on the calibration games (how much of the gain is calibration alone).
    c_index=index['calib'].cpu().numpy();squash=lambda v:np.log(np.clip((v+1)/2,1e-3,1-1e-3)/(1-np.clip((v+1)/2,1e-3,1-1e-3)))
    zc=squash(data['head'][c_index].astype(np.float64));yc=data['win'][c_index].astype(np.float64);ab=np.array([1.,0.])
    for _ in range(3000):
        q=1/(1+np.exp(-(ab[0]*zc+ab[1])));ab-=.2*np.array([np.mean((q-yc)*zc),np.mean(q-yc)])
    preds['v1_head_platt']=1/(1+np.exp(-(ab[0]*squash(data['head'][t].astype(np.float64))+ab[1])));report['v1_platt']=dict(a=round(float(ab[0]),4),b=round(float(ab[1]),4))
    for kind in ('own','full'):
        z=logits(heads[kind],kind,index['test']).double().cpu().numpy();c=calibration[kind]
        preds['v2_'+kind]=1/(1+np.exp(-(c['a']*z+c['b'])));preds['v2_'+kind+'_uncalibrated']=1/(1+np.exp(-z))
    tr=index['train'].cpu().numpy();diff=(data['hp'][:,0]-data['hp'][:,1])/10
    X=np.stack((np.ones(len(diff)),diff,diff*data['progress']),1);w=np.zeros(3)
    for _ in range(600):
        q=1/(1+np.exp(-X[tr]@w));w-=.5*X[tr].T@(q-data['win'][tr])/len(tr)
    preds['hp_logistic']=1/(1+np.exp(-X[t]@w))
    groups=dict(all=np.ones(len(t),bool),selfplay=~data['hell'][t],hell=data['hell'][t],actor_rows=data['actor_row'][t],other_rows=~data['actor_row'][t])
    prog=data['progress'][t]
    for k,(lo,hi) in enumerate(((0,.25),(.25,.5),(.5,.75),(.75,1.01))):groups[f'quarter{k+1}']=(prog>=lo)&(prog<hi)
    for k in range(4):groups[f'selfplay_quarter{k+1}']=groups[f'quarter{k+1}']&~data['hell'][t]
    report['test']={name:{g:score(p[m],y[m]) for g,m in groups.items() if m.sum()} for name,p in preds.items()}
    report['reliability']={name:reliability(preds[name],y) for name in ('v1_head','v2_own','v2_full')}
    report['reliability_selfplay']={name:reliability(preds[name][groups['selfplay']],y[groups['selfplay']]) for name in ('v1_head','v2_own','v2_full')}
    report['hyper']=dict(lr=a.lr,weight_decay=a.weight_decay,dropout=a.dropout,input_dropout=a.input_dropout,patience=a.patience,max_epochs=a.epochs)
    suffix='-'+a.tag if a.tag else ''
    torch.save(dict(own={k:v.cpu() for k,v in heads['own'].state_dict().items()},full={k:v.cpu() for k,v in heads['full'].state_dict().items()},
                    calibration=calibration,width=width),out/f'heads{suffix}.pt')
    (out/f'fit{suffix}.json').write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
    brief=lambda s:f'{s["brier"]}/{s["auc"]}'
    print(json.dumps(dict(tag=a.tag,calib_logloss=dict(own=min(report['own']['calibration_logloss_curve']),full=min(report['full']['calibration_logloss_curve'])),
                          test_brier_auc={name:{g:brief(report['test'][name][g]) for g in ('all','selfplay','hell','quarter1','quarter4') if g in report['test'][name]} for name in report['test']}),indent=1),flush=True)


def export(a):
    setup(a.run.resolve())
    import numpy as np
    import torch
    sys.path.insert(0,str(PROTO/'tools'))
    from export_neural import POLICY
    out=a.out.resolve();suffix='-'+a.tag if a.tag else '';heads=torch.load(out/f'heads{suffix}.pt',map_location='cpu',weights_only=True)
    payload=torch.load(a.checkpoint,map_location='cpu',weights_only=False)
    if payload.get('architecture')!='card_attention' or payload['network'].get('memory'):raise SystemExit('A stateless card_attention checkpoint is required')
    state=payload['model'];network=payload['network'];progress=payload.get('progress') or {}
    weights={k:v.detach().float().numpy() for k,v in state.items() if k.startswith(POLICY+('critic.',))}
    for kind in ('own','full'):
        for key,value in heads[kind].items():weights[f'analysis_{kind}.{key}']=value.float().numpy()
    fit_report=json.loads((out/f'fit{suffix}.json').read_text(encoding='utf-8'))
    # collect.json is written when the collection ends; a provisional export (--tag) of a running collection falls back to the plan.
    collected=json.loads((out/'collect.json').read_text(encoding='utf-8')) if (out/'collect.json').exists() else dict(games=None,hell_games=None,hp=[10,10],seed_start=a.seed_start)
    human=None
    if (out/'human.json').exists():  # human_eval.py: validation on human replays (never training data)
        h=json.loads((out/'human.json').read_text(encoding='utf-8'))
        human=dict(games=h['games'],multi_games=h['multi_games'],rows=h['rows'],monte_carlo=h['monte_carlo'],
                   metrics={name:{k:h['metrics'][name][k] for k in ('all','multi','quarter1','quarter4') if k in h['metrics'][name]}
                            for name in ('v1_head','v2_own','v2_full','hp_logistic') if name in h['metrics']},
                   note='validation only; every solo replay is a human win (kept because of that), so solo numbers are selection-biased')
    keep=lambda name:{g:fit_report['test'][name][g] for g in ('all','selfplay','hell','quarter1','quarter4') if g in fit_report['test'][name]}
    test=fit_report['test']
    def quarters(prefix):
        return [dict(quarter=k,rows=test['v2_own'][f'{prefix}{k}']['rows'],auc=test['v2_own'][f'{prefix}{k}']['auc'],brier=test['v2_own'][f'{prefix}{k}']['brier'],
                     full_auc=test['v2_full'][f'{prefix}{k}']['auc'],full_brier=test['v2_full'][f'{prefix}{k}']['brier'],
                     v1_auc=test['v1_head'][f'{prefix}{k}']['auc'],v1_brier=test['v1_head'][f'{prefix}{k}']['brier']) for k in (1,2,3,4)]
    meta=dict(label=f'Replay analysis heads v2 on the stateless EMA of update {progress.get("updates")}'+(f' ({a.tag})' if a.tag else ''),source=str(a.checkpoint),
              source_sha256=hashlib.sha256(Path(a.checkpoint).read_bytes()).hexdigest(),weight_hash=payload.get('weight_hash'),update=progress.get('updates'),
              width=network['width'],layers=network['layers'],heads=network['heads'],state_dim=payload['state_dim'],action_dim=payload['action_dim'],
              engine_hashes=payload.get('engine_hashes'),rules_version=a.rules_version,memory=0,replay_value=2,calibrated=True,outputs=['own','full'],
              calibration=dict(method='platt: p = sigmoid(a * logit + b), fitted on calibration games held out by game',**heads['calibration']),
              encoding='rl_duel.features.encode_state(view, memory) without a decision context; set view["known_materials"] = memory.fusion_materials as DuelEnv does',
              training=dict(target='actual outcome of the game for the viewer (win 1, draw 0.5, loss 0)',games=fit_report['games'],rows=fit_report['rows'],
                            split=fit_report['split'],hell_share_rows=fit_report['hell_share_rows'],selfplay_games=collected['games'],hell_games=collected['hell_games'],
                            hp=collected['hp'],sampled_moves=True,policy='the same stateless checkpoint, both seats',seed_start=collected['seed_start'],
                            human_replays_used_for_training=False),
              validation=dict(own=test['v2_own']['all'],full=test['v2_full']['all'],v1_head=test['v1_head']['all'],hp_logistic=test['hp_logistic']['all'],
                              by_quarter=quarters('quarter'),by_quarter_selfplay=quarters('selfplay_quarter'),
                              quarter_definition='progress through the game (engine version / final version) in four equal parts; own-head AUC and Brier on test games held out by game',
                              test_games=fit_report['split']['test_games'],
                              heldout_games={name:keep(name) for name in ('v1_head','v2_own','v2_full','hp_logistic')},human_replays=human),
              notes='own: one view only. full: both players\' own views, for post-game replay only. Neither is used for playing or PPO.')
    np.savez_compressed(a.target,meta=np.frombuffer(json.dumps(meta,ensure_ascii=False).encode('utf-8'),dtype=np.uint8),**weights)
    print(json.dumps(dict(target=str(a.target),tensors=len(weights),sha256=hashlib.sha256(Path(a.target).read_bytes()).hexdigest(),
                          calibration=meta['calibration']),ensure_ascii=False,indent=1))


if __name__=='__main__':
    args=parse();dict(collect=collect,fit=fit,export=export)[args.action](args)
