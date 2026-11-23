"""Read-only probe of the approx_kl spikes of a memory run (2026-11-14, user: 「先做唯讀診斷，找出 KL 極端值來自哪些樣本」).

What the spikes are (rl_duel.ppo.PPO.update_packed): approx_kl is the minibatch mean of (ratio-1)-log(ratio) with
ratio = p_now / p_proximal of the sampled move, log(ratio) capped at 20. One row at the cap adds e^20/256 to one
minibatch, i.e. about 3,900 to an update's mean over ~485 minibatches: the logged spikes (3,8xx, 8,2xx, 12,7xx) are
one, two or three such rows. This tool finds which rows those are.

It copies latest.pt and critic.pt of the run (one generation), plays fresh games with those weights exactly as the
collector does (C++ runner, MemoryBank, float32 sampling), and then, on its own copy of the network and optimizer,
  1. recomputes every row's log-probability the way the learner does (segments of 32 from the recorded memory,
     train mode, bf16) and other ways (fp32; each row from its own recorded memory), all with the SAME weights, so any
     difference from the sampling log-probability is numerical, not learning;
  2. replays PPO updates (the same objective, without the advice/encouragement terms) and records every row's largest
     log-ratio.
It also reports how well the sampling-time value head and the deployed full critic predict these games' outcomes.
Nothing of the run is written; outputs go to --out. Trains nothing that is kept.
"""
import argparse
import copy
import contextlib
import json
import os
import random
import shutil
import sys
import time
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--out',type=Path,required=True)
    p.add_argument('--games',type=int,default=256);p.add_argument('--hell-share',type=float,default=.2);p.add_argument('--threads',type=int,default=3)
    p.add_argument('--concurrent',type=int,default=128);p.add_argument('--seed-start',type=int,default=8_810_000_001)
    p.add_argument('--gpu-fraction',type=float,default=.2);p.add_argument('--repeats',type=int,default=2);p.add_argument('--top',type=int,default=40)
    p.add_argument('--lag',type=int,default=0,help='Sample with the weights of this many updates earlier (the run keeps its last 8 actors), as the '
                                                    'asynchronous collector does; the learner still starts from the newest weights')
    a=p.parse_args()
    run=a.run.resolve();status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
    rules=Path(status['rules']['directory']);os.environ['XUANZHAN_RULES_DIR']=str(rules)
    launch=json.loads((run/'launch.json').read_text(encoding='utf-8-sig'))
    os.environ['XZ_ENGINE_BUILD']=str((launch.get('env') or {}).get('XZ_ENGINE_BUILD') or SIM/'build');os.environ.setdefault('OMP_NUM_THREADS','2')
    sys.path[:0]=[str(rules),str(SIM),str(PROTO)]
    import numpy as np
    import torch
    import ygo_trainer as yt
    import xz_engine
    from full_critic import FullCritic,frozen_copy,summaries,mc_returns,explained_variance
    from rl_duel.checkpoint import load
    from rl_duel.ppo import PPO,PackedRows,segment_log_softmax
    from rl_duel import features as F
    from tools.paired_eval import lower_priority
    lower_priority();torch.set_num_threads(2)
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);snapshot=out/'source';snapshot.mkdir(exist_ok=True)
    # A run whose advantages come from its own value head (--critic own, the main run since update 10988) has no live
    # full critic: the comparison with it is then skipped.
    with_critic=status['recipe'].get('critic')=='full';critic_payload=None
    for attempt in range(8):
        for name in ('latest.pt','critic.pt') if with_critic else ('latest.pt',):shutil.copyfile(run/name,snapshot/name)
        try:
            latest=torch.load(snapshot/'latest.pt',map_location='cpu',weights_only=True);good=True
            if with_critic:
                critic_payload=torch.load(snapshot/'critic.pt',map_location='cpu',weights_only=True);good=latest['progress']['updates']==critic_payload['updates']
            if good and a.lag:
                older=latest['progress']['updates']-a.lag;shutil.copyfile(run/'actor'/f'actor-{older%8}.pt',snapshot/'sampler.pt')
                good=torch.load(snapshot/'sampler.pt',map_location='cpu',weights_only=True)['progress']['updates']==older
            if good:break
        except Exception:pass
        if attempt==7:raise RuntimeError('Could not capture one policy/critic generation')
        time.sleep(3)
    hp=latest['progress']['current_hp'];update=latest['progress']['updates'];del latest
    recipe=status['recipe'];device=torch.device('cuda');torch.cuda.set_per_process_memory_fraction(a.gpu_fraction)
    newest,_=load(snapshot/'latest.pt',strict_engine=False);newest.to(device).eval()
    sampler=newest
    if a.lag:sampler,_=load(snapshot/'sampler.pt',strict_engine=False);sampler.to(device).eval()
    for parameter in sampler.parameters():parameter.requires_grad_(False)
    bf16=lambda:torch.autocast(device_type='cuda',dtype=torch.bfloat16)

    # ---- fresh games, sampled as the collector samples
    runner=xz_engine.Runner(a.threads);runner.opponent_states=with_critic
    runner.set_hell(json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8')),.5,.00089)
    rng=random.Random(a.seed_start);specs=[dict(seed=a.seed_start+2*k,seat=k%2,hell=rng.random()<a.hell_share) for k in range(a.games)]
    by_seed={s['seed']:s for s in specs};queue=list(specs);bank=yt.MemoryBank([sampler,sampler])
    def start(count):
        nonlocal queue
        part,queue=queue[:count],queue[count:]
        if part:runner.start([s['seed'] for s in part],[hp]*len(part),[s['seat'] for s in part],[False]*len(part),.05,4000,[s['hell'] for s in part],[10]*len(part))
    rows=[];trajectories=[];failures=0;finished=0;started=time.time();last=started
    def take(done):
        nonlocal failures,finished
        for game in done:
            finished+=1
            if game['failure'] or game['result'].get('error') or game['result'].get('unfinished'):failures+=1;continue
            spec=by_seed[game['result']['seed']]
            for traj,bootstrap in yt.game_trajectories(game,sampler):
                mc_returns(traj,bootstrap,yt.GAMMA,yt.CLOCK,yt.discount_steps)
                for pos,row in enumerate(traj):row.update(kind='hell' if spec['hell'] else 'self',traj=len(trajectories),pos=pos,length=len(traj),seed=spec['seed'])
                trajectories.append((traj,bootstrap));rows.extend(traj)
    start(a.concurrent)
    while True:
        done=bank.finish(runner.collect())
        if done:take(done);start(len(done))
        if not runner.active():
            if queue:start(a.concurrent);continue
            break
        choices,logps,values,forced=yt.infer_batch(runner.batch(),[sampler,sampler],bank=bank)
        runner.act(choices,logps,values,forced)
        if time.time()-last>60:
            print(json.dumps(dict(phase='collect',finished=finished,of=a.games,rows=len(rows),minutes=round((time.time()-started)/60,1))),flush=True);last=time.time()
    take(bank.finish(runner.collect()))
    n=len(rows);print(json.dumps(dict(phase='collected',games=finished,failures=failures,rows=n,trajectories=len(trajectories),update=update,hp=hp,
                                       minutes=round((time.time()-started)/60,1))),flush=True)

    # ---- value estimators on these fresh games (the trainer's own_ev / full_ev, plus blends)
    head=np.array([r['value'] for r in rows]);target=np.array([r['mc_return'] for r in rows]);kind=np.array([r['kind'] for r in rows])
    traj_id=np.array([r['traj'] for r in rows]);values={}
    if with_critic:
        deployed=frozen_copy(sampler);yt.restore(deployed,critic_payload['encoder'])
        deployed.to(device).eval();critic=FullCritic(sampler.width).to(device);critic.load_state_dict(critic_payload['model']);critic.eval()
        own_s=summaries(deployed,[r['state'] for r in rows],bf16);opp_s=summaries(deployed,[r['opp_state'] for r in rows],bf16)
        with torch.no_grad():full=critic(own_s,opp_s).float().cpu().numpy()
        del own_s,opp_s
    even=traj_id%2==0  # blend weight fitted on half of the trajectories, scored on the other half
    for name,mask in (('self',kind=='self'),('hell',kind=='hell'),('all',np.ones(n,bool))):
        if mask.sum()<2:continue
        if not with_critic:
            values[name]=dict(rows=int(mask.sum()),head_ev=explained_variance(head[mask],target[mask]),
                              head_offset=round(float(target[mask].mean()-head[mask].mean()),4),head_mse=round(float(((target[mask]-head[mask])**2).mean()),4))
            continue
        fit=mask&even;test=mask&~even
        A=np.stack((head[fit],full[fit],np.ones(fit.sum())),1);w,*_=np.linalg.lstsq(A,target[fit],rcond=None)
        blend=w[0]*head+w[1]*full+w[2]
        values[name]=dict(rows=int(mask.sum()),head_ev=explained_variance(head[mask],target[mask]),full_ev=explained_variance(full[mask],target[mask]),
                          mean_ev=explained_variance((head[mask]+full[mask])/2,target[mask]),
                          head_ev_test=explained_variance(head[test],target[test]),full_ev_test=explained_variance(full[test],target[test]),
                          blend_ev_test=explained_variance(blend[test],target[test]),blend_weights=[round(float(x),3) for x in w],
                          head_offset=round(float(target[mask].mean()-head[mask].mean()),4),full_offset=round(float(target[mask].mean()-full[mask].mean()),4),
                          head_mse=round(float(((target[mask]-head[mask])**2).mean()),4),full_mse=round(float(((target[mask]-full[mask])**2).mean()),4),
                          correlation=round(float(np.corrcoef(target[mask]-head[mask],target[mask]-full[mask])[0,1]),3))
    print(json.dumps(dict(phase='values',values=values),ensure_ascii=False),flush=True)

    # ---- the learner's recomputation with the same weights
    learner=copy.deepcopy(newest)
    for parameter in learner.parameters():parameter.requires_grad_(True)
    entropy=float((status.get('last_update') or {}).get('entropy_bonus') or recipe['entropy'])
    ppo=PPO(learner,lr=recipe['learning_rate'],clip=recipe['clip'],entropy=entropy,value_weight=recipe['value_weight'],epochs=recipe['epochs'],
            minibatch=recipe['minibatch'],dual_clip=recipe['dual_clip'],max_grad_norm=recipe['max_grad_norm']);ppo.segment=recipe['memory_segment']
    load(snapshot/'latest.pt',ppo,strict_engine=False);learner.train()
    backup=dict(model={k:v.detach().clone() for k,v in learner.state_dict().items()},optimizer=copy.deepcopy(ppo.optimizer.state_dict()))
    batch=PackedRows(rows,ppo.segment);behaviour=batch.logp.copy()
    passes=dict(train_bf16=ppo.proximal_logp(batch,bf16),train_bf16_small=ppo.proximal_logp(batch,bf16,chunk=256),train_fp32=ppo.proximal_logp(batch))
    learner.eval();passes['eval_fp32']=ppo.proximal_logp(batch);learner.train()
    # each row from its own recorded memory, one step, float32, eval: what the sampler computed, up to the half-float record
    single=np.empty(n,dtype=np.float32);half=batch.memory.shape[1]//2
    with torch.no_grad():
        for s in range(0,n,1024):
            index=np.arange(s,min(n,s+1024));mb=batch.minibatch(index,device);memory=torch.from_numpy(batch.memory[index]).to(device)
            logits=sampler(mb['states'],mb['actions'],mb['owners'],counts=mb['counts'],memory=(memory[:,:half],memory[:,half:]))[0]
            single[index]=segment_log_softmax(logits,mb['owners'],mb['size'])[mb['selected']].cpu().numpy()
    passes['single_fp32']=single
    def spread(d):
        d=np.abs(d);q=np.quantile(d,[.5,.9,.99,.999,.9999])
        return dict(median=round(float(q[0]),5),p90=round(float(q[1]),5),p99=round(float(q[2]),4),p999=round(float(q[3]),4),p9999=round(float(q[4]),3),
                    max=round(float(d.max()),3),over_1=int((d>1).sum()),over_5=int((d>5).sum()),over_10=int((d>10).sum()))
    same=dict({name:spread(v-behaviour) for name,v in passes.items()},bf16_chunk_1024_vs_256=spread(passes['train_bf16']-passes['train_bf16_small']))
    print(json.dumps(dict(phase='same_weights',rows=n,difference_from_sampling=same,behaviour_below_minus_10=int((behaviour<-10).sum()),
                          behaviour_min=round(float(behaviour.min()),2)),ensure_ascii=False),flush=True)

    # ---- replayed PPO updates with per-row log-ratios
    counts=batch.counts;seg_pos=np.array([r['pos']%ppo.segment for r in rows]);mem=np.abs(batch.memory)
    h_max=mem[:,:half].max(1);c_max=mem[:,half:].max(1);replays=[]
    for repeat in range(a.repeats):
        learner.load_state_dict(backup['model']);ppo.optimizer.load_state_dict(copy.deepcopy(backup['optimizer']));learner.train()
        torch.manual_seed(1000+repeat)
        proximal=ppo.proximal_logp(batch,bf16);shift=proximal-behaviour
        importance=torch.from_numpy(np.minimum(np.exp(shift),2.).astype(np.float32)).to(device);prox=torch.from_numpy(proximal).to(device)
        top=np.full(n,-np.inf,dtype=np.float32);low=np.full(n,np.inf,dtype=np.float32);when=np.zeros(n,dtype=np.int64);kls=[];step=0
        for _ in range(ppo.epochs):
            for part in batch.minibatches(ppo.minibatch):
                mb=batch.minibatch_segments(part,device);index=mb['index'];size=mb['size'];at=torch.from_numpy(index).to(device)
                logits,value=ppo.forward_minibatch(mb,bf16)
                logprobs=segment_log_softmax(logits,mb['owners'],size);value=value.float();logp=logprobs[mb['selected']]
                ent=torch.zeros(size,device=device).scatter_add(0,mb['owners'],-(logprobs.exp()*logprobs))
                raw=logp-prox[at];logratio=raw.clamp(max=20.);ratio=logratio.exp();advantage=mb['advantage']
                objective=torch.minimum(ratio*advantage,ratio.clamp(1-ppo.clip,1+ppo.clip)*advantage)
                objective=torch.where(advantage<0,torch.maximum(objective,ppo.dual_clip*advantage),objective)
                loss=-(mb['weight']*importance[at]*objective).mean()+ppo.value_weight*(value-mb['returns']).square().mean()-ppo.entropy*ent.mean()
                ppo.optimizer.zero_grad(set_to_none=True);loss.backward()
                torch.nn.utils.clip_grad_norm_(learner.parameters(),ppo.max_grad_norm);ppo.optimizer.step();step+=1
                with torch.no_grad():
                    kls.append(float(((ratio-1)-logratio).mean()));r=raw.detach().float().cpu().numpy()
                    better=r>top[index];when[index[better]]=step;top[index]=np.maximum(top[index],r);low[index]=np.minimum(low[index],r)
        kl=np.array(kls)
        def describe(j):
            # the sampled move and the decision, read back from the feature vectors (rl_duel.features layouts)
            move=rows[j]['actions'][rows[j]['choice']];state=rows[j]['state'];ops=len(F.OPS);card=lambda v:F.CODES[int(v[:52].argmax())] if v[:52].max()>0 else ('?' if v[52]>0 else '-')
            return dict(row=int(j),kind=rows[j]['kind'],seed=rows[j]['seed'],pos=rows[j]['pos'],length=rows[j]['length'],segment_pos=int(seg_pos[j]),candidates=int(counts[j]),
                        move=F.OPS[int(move[:ops].argmax())],card=card(move[ops:ops+F.N_CODES]),target=card(move[ops+F.CARD_DIM:ops+F.CARD_DIM+F.N_CODES]),
                        phase=F.PHASES[int(state[32:32+len(F.PHASES)].argmax())],
                        prompt=F.PROMPTS[int(state[32+len(F.PHASES):32+len(F.PHASES)+len(F.PROMPTS)].argmax())] if state[32+len(F.PHASES):32+len(F.PHASES)+len(F.PROMPTS)].max()>0 else '',
                        sampling_logp=round(float(behaviour[j]),3),proximal_logp=round(float(proximal[j]),3),max_logratio=round(float(top[j]),3),min_logratio=round(float(low[j]),3),
                        at_step=int(when[j]),advantage=round(float(batch.advantage[j]),3),h_max=round(float(h_max[j]),2),c_max=round(float(c_max[j]),2),
                        value=round(rows[j]['value'],3),outcome=round(rows[j]['mc_return'],3))
        result=dict(repeat=repeat,steps=step,approx_kl=round(float(kl.mean()),4),median_minibatch_kl=round(float(np.median(kl)),5),largest_minibatch_kl=round(float(kl.max()),3),
                    lag_shift=spread(shift),max_logratio=spread(np.maximum(top,0)),rows_over=dict({str(t):int((top>t).sum()) for t in (1,2,5,8,12,20)}),
                    rows_under=dict({str(-t):int((low<-t).sum()) for t in (1,2,5,8,12,20)}),
                    shift_under=dict({str(-t):int((shift<-t).sum()) for t in (1,2,5,8,12,20)}),shift_over=dict({str(t):int((shift>t).sum()) for t in (1,2,5,8,12)}),
                    top_rows=[describe(j) for j in np.argsort(-top)[:a.top]],bottom_rows=[describe(j) for j in np.argsort(low)[:a.top]],
                    most_negative_shift=[describe(j) for j in np.argsort(shift)[:a.top]],rarest_sampled=[describe(j) for j in np.argsort(behaviour)[:a.top]])
        replays.append(result);np.save(out/f'max-logratio-{repeat}.npy',top)
        print(json.dumps(dict(phase='replay',**{k:v for k,v in result.items() if not isinstance(v,list)}),ensure_ascii=False),flush=True)
    # what the unstable rows have in common (same-weights difference of the learner's pass, and the replay's log-ratios)
    d=np.abs(passes['train_bf16']-behaviour);peak=np.maximum(np.load(out/'max-logratio-0.npy'),0)
    def profile(mask):
        if not mask.sum():return dict(rows=0)
        return dict(rows=int(mask.sum()),hell_share=round(float((kind[mask]=='hell').mean()),3),median_pos=float(np.median([rows[j]['pos'] for j in np.flatnonzero(mask)])),
                    median_segment_pos=float(np.median(seg_pos[mask])),median_candidates=float(np.median(counts[mask])),median_sampling_logp=round(float(np.median(behaviour[mask])),3),
                    median_h_max=round(float(np.median(h_max[mask])),2),median_c_max=round(float(np.median(c_max[mask])),2),p99_c_max=round(float(np.quantile(c_max[mask],.99)),2))
    profiles=dict(all=profile(np.ones(n,bool)),same_weights_diff_over_1=profile(d>1),replay_logratio_over_2=profile(peak>2),replay_logratio_over_5=profile(peak>5))
    by_segment_pos=[dict(segment_pos=int(k),rows=int((seg_pos==k).sum()),p999_same_weights_diff=round(float(np.quantile(d[seg_pos==k],.999)),4),
                         p999_replay_logratio=round(float(np.quantile(peak[seg_pos==k],.999)),3)) for k in (0,1,2,4,8,16,24,31) if (seg_pos==k).sum()]
    summary=dict(run=str(run),update=update,sampling_lag=a.lag,hp=hp,games=finished,failures=failures,rows=n,trajectories=len(trajectories),trains_nothing_kept=True,
                 values=values,same_weights=same,replays=replays,profiles=profiles,by_segment_pos=by_segment_pos,
                 memory=dict(h_max=round(float(h_max.max()),2),c_max=round(float(c_max.max()),2),c_p50=round(float(np.median(c_max)),2),c_p99=round(float(np.quantile(c_max,.99)),2)))
    (out/'probe.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),encoding='utf-8')
    print(json.dumps(dict(phase='done',profiles=profiles,by_segment_pos=by_segment_pos,memory=summary['memory']),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
