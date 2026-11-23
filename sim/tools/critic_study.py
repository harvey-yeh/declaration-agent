"""Stage 1 of the critic A/B (2026-11-12, user: 「第 1 點做隔離對照試驗，確認有效再進主訓練」): an offline study on fresh
games of the main run's current policy. Trains nothing in the main run and reads no hidden card for the policy.

collect: snapshots the main run's latest.pt + critic.pt (one generation), plays --games fresh games like training does
  (sampled moves, current HP, about --hell-share against the C++ old Hell at 0.5 s, the rest self-play; opponent states
  on) and caches, per learning row, the summaries of both views from (a) the deployed frozen encoder (critic.pt) and
  (b) the current policy as a would-be re-frozen encoder, with everything GAE needs (reward, steps, terminal, bootstrap).
analyze: on that cache
  1. online simulation exactly like training (each 256-game chunk is scored before the critic has seen it, then fitted):
     the deployed critic continuing, and fresh critics that differ in features, size, epochs and replay;
  2. a ceiling: big critics trained to convergence on the first games, scored on the last --heldout games (by game);
  3. what lambda does to the advantages with the deployed critic: their variance, and the calibration of the critic
     (mean outcome minus value by phase and by value bin), which bounds the bias a lower lambda can add.
Outputs <out>/cache.pt, <out>/study.json and <out>/study.md.
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'


def parse():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('action',choices=('collect','analyze','all'))
    p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--out',type=Path,required=True)
    p.add_argument('--games',type=int,default=1792);p.add_argument('--heldout',type=int,default=512);p.add_argument('--chunk',type=int,default=256)
    p.add_argument('--hell-share',type=float,default=.3);p.add_argument('--threads',type=int,default=4);p.add_argument('--concurrent',type=int,default=96)
    p.add_argument('--seed-start',type=int,default=7_720_000_001);p.add_argument('--gpu-fraction',type=float,default=.2)
    return p.parse_args()


def setup(run):
    status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
    rules=Path(status['rules']['directory']);os.environ['XUANZHAN_RULES_DIR']=str(rules)
    launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig')) if (run/'launch.json').exists() else {}
    os.environ['XZ_ENGINE_BUILD']=str((launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build');os.environ.setdefault('OMP_NUM_THREADS','2')
    sys.path.insert(0,str(rules));sys.path.insert(0,str(SIM));sys.path.insert(0,str(PROTO))
    return status


def collect(a):
    run=a.run.resolve();status=setup(run)
    import numpy as np
    import torch
    import ygo_trainer as yt
    import xz_engine
    from full_critic import FullCritic,frozen_copy,summaries,mc_returns
    from rl_duel.checkpoint import load
    from rl_duel import cpu
    from tools.paired_eval import lower_priority
    lower_priority();torch.set_num_threads(2)
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);snapshot=out/'source';snapshot.mkdir(exist_ok=True)
    for attempt in range(6):
        for name in ('latest.pt','critic.pt'):shutil.copyfile(run/name,snapshot/name)
        latest=torch.load(snapshot/'latest.pt',map_location='cpu',weights_only=True);critic_payload=torch.load(snapshot/'critic.pt',map_location='cpu',weights_only=True)
        if latest['progress']['updates']==critic_payload['updates']:break
        if attempt==5:raise RuntimeError('Could not capture one policy/critic generation')
        time.sleep(2)
    hp=latest['progress']['current_hp'];update=latest['progress']['updates'];del latest
    device=torch.device('cuda');torch.cuda.set_per_process_memory_fraction(a.gpu_fraction)
    model,_=load(snapshot/'latest.pt',strict_engine=False);model.to(device).eval()
    deployed=frozen_copy(model);deployed.load_state_dict(critic_payload['encoder']);deployed.to(device).eval()
    critic=FullCritic(model.width).to(device);critic.load_state_dict(critic_payload['model']);critic.eval()
    auto=lambda:torch.autocast(device_type='cuda',dtype=torch.bfloat16)
    threads=max(1,round(a.threads*cpu.share()))  # weekday evenings: half
    runner=xz_engine.Runner(threads);runner.opponent_states=True
    knowledge=json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8'));runner.set_hell(knowledge,.5,.00089)
    import random
    rng=random.Random(a.seed_start);specs=[]
    for k in range(a.games):specs.append(dict(seed=a.seed_start+2*k,seat=k%2,hell=rng.random()<a.hell_share))
    by_seed={s['seed']:k for k,s in enumerate(specs)};queue=list(specs)
    def launch(count):
        nonlocal queue
        part,queue=queue[:count],queue[count:]
        if part:runner.start([s['seed'] for s in part],[hp]*len(part),[s['seat'] for s in part],[False]*len(part),.05,4000,[s['hell'] for s in part],[10]*len(part))
    cols=dict(old_own=[],old_opp=[],new_own=[],new_opp=[]);meta=dict(game=[],traj=[],pos=[],length=[],reward=[],steps=[],terminal=[],ret=[],head=[],
                                                                  critic=[],hell=[],bootstrap=[],win=[])
    trajectories=0;finished=0;failures=0;started=time.time()
    def featurize(done):
        nonlocal trajectories,finished,failures
        for game in done:
            finished+=1
            if game['failure'] or game['result'].get('error') or game['result'].get('unfinished'):failures+=1;continue
            k=by_seed[game['result']['seed']]
            for traj,bootstrap in yt.game_trajectories(game,model):
                mc_returns(traj,bootstrap,yt.GAMMA,yt.CLOCK,yt.discount_steps)
                states=[r['state'] for r in traj];others=[r['opp_state'] for r in traj]
                old_own=summaries(deployed,states,auto);old_opp=summaries(deployed,others,auto)
                with torch.no_grad():values=critic(old_own,old_opp).float().cpu()
                cols['old_own'].append(old_own.half().cpu());cols['old_opp'].append(old_opp.half().cpu())
                cols['new_own'].append(summaries(model,states,auto).half().cpu());cols['new_opp'].append(summaries(model,others,auto).half().cpu())
                n=len(traj)
                meta['game']+=[k]*n;meta['traj']+=[trajectories]*n;meta['pos']+=list(range(n));meta['length']+=[n]*n
                meta['reward']+=[r['reward'] for r in traj];meta['steps']+=[yt.discount_steps(r,yt.CLOCK) for r in traj]
                meta['terminal']+=[bool(r['terminal']) for r in traj];meta['ret']+=[r['mc_return'] for r in traj];meta['head']+=[r['value'] for r in traj]
                meta['critic']+=values.tolist();meta['hell']+=[specs[k]['hell']]*n;meta['bootstrap']+=[bootstrap]*n
                meta['win']+=[traj[-1]['mc_return']>0]*n
                trajectories+=1
    launch(a.concurrent);last=time.time()
    while True:
        done=runner.collect()
        if done:featurize(done);launch(len(done))
        if not runner.active():
            if queue:launch(a.concurrent);continue
            break
        batch=runner.batch();c,l,v=yt.infer(model,batch['states'],batch['actions'],batch['counts'])
        runner.act(c.tolist(),l.tolist(),v.tolist())
        if time.time()-last>60:
            print(json.dumps(dict(phase='collect',finished=finished,of=a.games,rows=len(meta['game']),failures=failures,minutes=round((time.time()-started)/60,1))),flush=True);last=time.time()
    featurize(runner.collect())
    data={k:torch.cat(v) for k,v in cols.items()}
    for k,v in meta.items():data[k]=torch.tensor(v)
    data.update(width=model.width,update=update,hp=hp,games=a.games,failures=failures,chunk=a.chunk,gamma=yt.GAMMA,lam=yt.LAMBDA,
                critic_state={k:v.cpu() for k,v in critic.state_dict().items()},seconds=round(time.time()-started,1))
    torch.save(data,out/'cache.pt')
    print(json.dumps(dict(phase='collected',games=finished,failures=failures,rows=len(meta['game']),trajectories=trajectories,update=update,hp=hp,
                          minutes=round((time.time()-started)/60,1))),flush=True)


def analyze(a):
    setup(a.run.resolve())
    import numpy as np
    import torch
    from torch import nn
    from tools.paired_eval import lower_priority
    lower_priority();torch.set_num_threads(2)
    out=a.out.resolve();data=torch.load(out/'cache.pt',map_location='cpu',weights_only=True)
    device=torch.device('cuda');torch.cuda.set_per_process_memory_fraction(a.gpu_fraction)
    width=data['width'];gid=data['game'];ret=data['ret'].float().to(device);games=int(data['games']);chunk=a.chunk
    feats={k:data[k].to(device) for k in ('old_own','old_opp','new_own','new_opp')}  # half precision on the GPU
    stream_games=games-a.heldout
    chunks=[torch.nonzero((gid>=s)&(gid<min(s+chunk,stream_games))).squeeze(1).to(device) for s in range(0,stream_games,chunk)]
    held=torch.nonzero(gid>=stream_games).squeeze(1).to(device);stream=torch.cat(chunks)
    def ev(p,y):return round(float(1-(y-p).var()/y.var()),4)
    def inputs(names,index):return torch.cat([feats[n][index].float() for n in names],-1)
    def mlp(inp,hidden,layers):
        mods=[nn.Linear(inp,hidden),nn.GELU()]
        for _ in range(layers-1):mods+=[nn.Linear(hidden,hidden),nn.GELU()]
        last=nn.Linear(hidden,1);nn.init.zeros_(last.weight);nn.init.zeros_(last.bias)
        return nn.Sequential(*mods,last).to(device)
    def fit(net,opt,names,index,epochs,minibatch=1024):
        net.train()
        for _ in range(epochs):
            order=index[torch.randperm(len(index),device=device)]
            for s in range(0,len(order),minibatch):
                i=order[s:s+minibatch];loss=(net(inputs(names,i)).squeeze(-1)-ret[i]).square().mean()
                opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),1.);opt.step()
        net.eval()
    @torch.no_grad()
    def predict(net,names,index):
        return torch.cat([net(inputs(names,index[s:s+8192])).squeeze(-1) for s in range(0,len(index),8192)])
    OLD=('old_own','old_opp');NEW=('new_own','new_opp');BOTH=OLD+NEW
    report=dict(protocol='critic-study-v1',update=int(data['update']),hp=int(data['hp']),games=games,failures=int(data['failures']),rows=len(gid),
                heldout_games=a.heldout,chunks=[len(c) for c in chunks],heldout_rows=len(held))
    head=data['head'].float().to(device);deployed_values=data['critic'].float().to(device)
    report['baseline']=dict(own_head_ev_stream=ev(head[stream],ret[stream]),own_head_ev_heldout=ev(head[held],ret[held]),
                            deployed_frozen_ev_stream=ev(deployed_values[stream],ret[stream]),deployed_frozen_ev_heldout=ev(deployed_values[held],ret[held]))
    # ---- 1. online simulation ------------------------------------------------------------------------------------
    def online(name,names,hidden=None,layers=3,lr=3e-4,epochs=1,replay=0,warm=False,wd=0.):
        torch.manual_seed(0);hidden=hidden or width
        net=mlp(len(names)*width,hidden,layers)
        if warm:  # the deployed critic's weights (its Adam state is not reused: a few hundred steps rebuild it)
            net.load_state_dict({k.replace('net.',''):v for k,v in data['critic_state'].items()})
        opt=torch.optim.AdamW(net.parameters(),lr=lr,weight_decay=wd);scores=[]
        for k,index in enumerate(chunks+[held]):
            scores.append(ev(predict(net,names,index),ret[index]))
            if k<len(chunks):fit(net,opt,names,torch.cat(chunks[max(0,k-replay):k+1]),epochs)
        row=dict(name=name,ev_per_chunk=scores[:-1],ev_last_chunk=scores[-2],ev_heldout_after_stream=scores[-1])
        print(json.dumps(row,ensure_ascii=False),flush=True);return row
    report['online']=[
        online('deployed critic continuing (frozen 11-07 encoder, 1 epoch) = main run',OLD,warm=True),
        online('fresh critic, deployed encoder, 1 epoch',OLD),
        online('fresh critic, re-frozen current encoder, 1 epoch',NEW),
        online('fresh critic, both encoders, 1 epoch',BOTH),
        online('deployed continuing, 2 epochs',OLD,warm=True,epochs=2),
        online('deployed continuing, 4 epochs',OLD,warm=True,epochs=4),
        online('deployed continuing, 1 epoch, replay 3',OLD,warm=True,replay=3),
        online('deployed continuing, lr 1e-4',OLD,warm=True,lr=1e-4),
        online('fresh, current encoder, 2 epochs',NEW,epochs=2),
        online('fresh, current encoder, replay 3',NEW,replay=3),
        online('fresh, current encoder, wide 2x deep 5',NEW,hidden=2*width,layers=5),
        online('fresh, current encoder, own view only',('new_own',)),
        online('fresh, deployed encoder, own view only',('old_own',)),
    ]
    # ---- 2. ceiling: train to convergence on the stream, early stopping on its last chunk, score on held-out games ----
    def ceiling(name,names,hidden,layers,lr=3e-4,wd=1e-2,max_epochs=30):
        torch.manual_seed(0);net=mlp(len(names)*width,hidden,layers);opt=torch.optim.AdamW(net.parameters(),lr=lr,weight_decay=wd)
        train=torch.cat(chunks[:-1]);valid=chunks[-1];best=(-9,None,0)
        for epoch in range(max_epochs):
            fit(net,opt,names,train,1);score=ev(predict(net,names,valid),ret[valid])
            if score>best[0]:best=(score,ev(predict(net,names,held),ret[held]),epoch+1)
            elif epoch+1-best[2]>=4:break
        row=dict(name=name,valid_ev=best[0],heldout_ev=best[1],epochs=best[2]);print(json.dumps(row,ensure_ascii=False),flush=True);return row
    report['ceiling']=[ceiling('deployed encoder, same size',OLD,width,3),ceiling('current encoder, same size',NEW,width,3),
                       ceiling('current encoder, wide 2x deep 5',NEW,2*width,5),ceiling('both encoders, wide 2x deep 5',BOTH,2*width,5),
                       ceiling('current encoder, own view only',('new_own',),width,3)]
    # ---- 3. lambda and calibration with the deployed critic's values (as training uses them) --------------------------------
    value=data['critic'].double().numpy();reward=data['reward'].double().numpy();steps=data['steps'].double().numpy()
    terminal=data['terminal'].numpy();boot=data['bootstrap'].double().numpy();traj=data['traj'].numpy();G=data['ret'].double().numpy()
    pos=data['pos'].numpy();length=data['length'].numpy();gamma=float(data['gamma'])
    bounds=np.flatnonzero(np.r_[True,traj[1:]!=traj[:-1],True])
    def gae(lam,upgo=False):
        adv=np.zeros(len(value))
        for s,e in zip(bounds[:-1],bounds[1:]):
            advantage=0.;next_value=boot[s];next_upgo=boot[s];next_q=boot[s]
            for i in range(e-1,s-1,-1):
                discount=0. if terminal[i] else gamma**steps[i];trace=0. if terminal[i] else (gamma*lam)**steps[i]
                delta=reward[i]+discount*next_value-value[i];advantage=delta+trace*advantage
                returned=reward[i]+discount*(next_upgo if next_q>=next_value else next_value)
                adv[i]=advantage+((returned-value[i]) if upgo else 0.)
                next_q=reward[i]+discount*next_value;next_upgo=returned;next_value=value[i]
        return adv
    mc=G-value;lam_rows=[]
    for lam in (.99,.97,.95,.9,.8,.5):
        g=gae(lam);u=gae(lam,True)
        lam_rows.append(dict(lam=lam,gae_variance=round(float(g.var()),4),share_of_mc=round(float(g.var()/mc.var()),3),
                             with_upgo_variance=round(float(u.var()),4),corr_with_mc_residual=round(float(np.corrcoef(g,mc)[0,1]),3)))
    report['lambda']=dict(mc_residual_variance=round(float(mc.var()),4),return_variance=round(float(G.var()),4),rows=lam_rows)
    remaining=length-pos;frac=pos/np.maximum(1,length-1);phases=[]
    for lo,hi in ((0,.25),(.25,.5),(.5,.75),(.75,.9),(.9,1.01)):
        m=(frac>=lo)&(frac<hi)
        phases.append(dict(phase=f'{lo:.2f}-{hi:.2f}',rows=int(m.sum()),ev=round(float(1-(G[m]-value[m]).var()/G[m].var()),3),
                           mean_outcome_minus_value=round(float(mc[m].mean()),3),value_std=round(float(value[m].std()),3),
                           own_head_ev=round(float(1-(G[m]-data['head'].double().numpy()[m]).var()/G[m].var()),3)))
    bins=[]
    for lo,hi in ((-1.5,-.5),(-.5,-.2),(-.2,0),(0,.2),(.2,.5),(.5,1.5)):
        m=(value>=lo)&(value<hi)
        if m.sum():bins.append(dict(value_bin=f'{lo}..{hi}',rows=int(m.sum()),mean_value=round(float(value[m].mean()),3),mean_outcome=round(float(G[m].mean()),3)))
    hell=data['hell'].numpy()
    report['calibration']=dict(phases=phases,value_bins=bins,
        by_kind={name:dict(rows=int(m.sum()),ev=round(float(1-(G[m]-value[m]).var()/G[m].var()),3),mean_outcome_minus_value=round(float(mc[m].mean()),3))
                 for name,m in (('selfplay',~hell),('hell',hell))})
    (out/'study.json').write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
    lines=[f'# 估計網路離線研究（第 {report["update"]} 次更新，{report["hp"]} 血）','',
           f'{games} 局新對局（{report["rows"]:,} 筆決策），最後 {a.heldout} 局只用來評分。分數是「解釋了多少勝負」（0～1，越高越準）。','',
           f'現況：模型自己的估計 {report["baseline"]["own_head_ev_stream"]}；訓練用的完整資訊估計（凍結權重、未更新）{report["baseline"]["deployed_frozen_ev_stream"]}。','',
           '## 1. 模擬線上訓練（每 256 局先評分再學）','','| 設定 | 各批分數 | 最後一批 | 保留局 |','|---|---|---|---|']
    lines+=[f'| {r["name"]} | {r["ev_per_chunk"]} | {r["ev_last_chunk"]} | {r["ev_heldout_after_stream"]} |' for r in report['online']]
    lines+=['','## 2. 上限（練到收斂，保留局評分）','','| 設定 | 驗證 | 保留局 | 遍數 |','|---|---|---|---|']
    lines+=[f'| {r["name"]} | {r["valid_ev"]} | {r["heldout_ev"]} | {r["epochs"]} |' for r in report['ceiling']]
    lines+=['','## 3. lambda 對學習訊號雜訊的影響（用現行估計網路）','',f'純看終局的殘差變異 {report["lambda"]["mc_residual_variance"]}（回報變異 {report["lambda"]["return_variance"]}）','',
            '| lambda | 優勢變異 | 相對純看終局 | 加 UPGO 後 | 與終局殘差相關 |','|---|---|---|---|---|']
    lines+=[f'| {r["lam"]} | {r["gae_variance"]} | {r["share_of_mc"]} | {r["with_upgo_variance"]} | {r["corr_with_mc_residual"]} |' for r in lam_rows]
    lines+=['','## 4. 估計網路的校準','','| 局的階段 | 筆數 | 分數 | 模型自己估計的分數 | 實際結果減估計 | 估計的標準差 |','|---|---|---|---|---|---|']
    lines+=[f'| {p["phase"]} | {p["rows"]:,} | {p["ev"]} | {p["own_head_ev"]} | {p["mean_outcome_minus_value"]} | {p["value_std"]} |' for p in phases]
    lines+=['','| 估計值區間 | 筆數 | 平均估計 | 平均實際結果 |','|---|---|---|---|']
    lines+=[f'| {b["value_bin"]} | {b["rows"]:,} | {b["mean_value"]} | {b["mean_outcome"]} |' for b in bins]
    lines+=['',json.dumps(report['calibration']['by_kind'],ensure_ascii=False)]
    (out/'study.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(dict(phase='analyzed',out=str(out)),ensure_ascii=False),flush=True)


if __name__=='__main__':
    args=parse()
    if args.action in ('collect','all'):collect(args)
    if args.action in ('analyze','all'):analyze(args)
