"""Fixed-model, fixed-data CPU/CUDA correctness and steady-state benchmarks.

Runs in the CUDA environment so both devices use the same PyTorch build. All
benchmark updates are disposable clones; the live training model is read-only.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import copy
import hashlib
import importlib.util
import json
import multiprocessing
from pathlib import Path
import statistics
import sys
import time
import numpy as np
import torch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.checkpoint import load,save,write_json,weight_hash,optimizer_hash
from rl_duel.devices import resolve,information,synchronize
from rl_duel.ppo import PPO,packed
from rl_duel.rollout import episode


def read_rows(path,limit):
    with np.load(path,allow_pickle=False) as data:
        count=min(limit,len(data['choice']));offsets=data['offsets'];states=data['state'];actions=data['actions'];rows=[]
        for n in range(count):
            rows.append(dict(state=states[n].copy(),actions=actions[offsets[n]:offsets[n+1]].copy(),choice=int(data['choice'][n]),
                logp=float(data['logp'][n]),value=float(data['value'][n]),reward=float(data['reward'][n]),
                advantage=float(data['advantage'][n]),return_value=float(data['returns'][n]),terminal=bool(data['terminal'][n]),elapsed=int(data['elapsed'][n])))
        for row in rows:row['return']=row.pop('return_value')
    return rows


def stats(values):
    return dict(median=statistics.median(values),minimum=min(values),maximum=max(values),runs=values)


def main():
    p=argparse.ArgumentParser();p.add_argument('--directory',type=Path,required=True)
    p.add_argument('--samples',type=int,default=1024);p.add_argument('--repeats',type=int,default=3)
    p.add_argument('--batches',default='32,128,256');p.add_argument('--rounds',type=int,default=2)
    p.add_argument('--games',type=int,default=4);p.add_argument('--workers',type=int,default=4)
    args=p.parse_args();out=args.directory.resolve();destination=out/'results.json'
    if destination.exists():raise RuntimeError('Keep prior benchmark evidence; use a fresh directory')
    torch.set_num_threads(1);started=time.perf_counter();resolve('cuda')
    base,payload=load(out/'source-model.pt');rows=read_rows(out/'source-rollout.npz',args.samples)
    spec=importlib.util.spec_from_file_location('legacy_reference_ppo',out/'reference/ppo.py')
    legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
    report=dict(hardware=information('cuda'),cpu_threads=1,samples=len(rows),epochs=4,
                repeats=args.repeats,model_hash=weight_hash(base),checkpoint_sha256=hashlib.sha256((out/'source-model.pt').read_bytes()).hexdigest(),
                rollout_sha256=hashlib.sha256((out/'source-rollout.npz').read_bytes()).hexdigest(),
                candidate_counts=dict(minimum=min(len(r['actions']) for r in rows),maximum=max(len(r['actions']) for r in rows),mean=statistics.mean(len(r['actions']) for r in rows)),
                source_run_updates=payload['progress']['updates'],changes_live_checkpoint=False,update_benchmarks=[])
    write_json(destination,report)
    def trainer_for(device,batch,implementation='vectorized',epochs=4):
        model=copy.deepcopy(base).to(device)
        cls=PPO if implementation=='vectorized' else legacy.PPO
        trainer=cls(model,epochs=epochs,minibatch=batch)
        if payload['optimizer'] is not None:trainer.optimizer.load_state_dict(copy.deepcopy(payload['optimizer']))
        return trainer
    def forward(device,implementation='vectorized'):
        model=copy.deepcopy(base).to(device);pack=packed if implementation=='vectorized' else legacy.packed
        logs,entropy,values=pack(model,rows[:64]);loss=logs.mean()+entropy.mean()*.01+values.square().mean()*.5
        loss.backward();gradient=np.concatenate([param.grad.detach().cpu().numpy().ravel() for param in model.parameters()])
        return dict(logs=logs.detach().cpu().numpy(),entropy=entropy.detach().cpu().numpy(),values=values.detach().cpu().numpy(),gradient=gradient)
    cpu=forward('cpu');gpu=forward('cuda');old=forward('cpu','legacy')
    delta=lambda a,b:float(np.max(np.abs(a-b)))
    cosine=float(np.dot(cpu['gradient'],gpu['gradient'])/(np.linalg.norm(cpu['gradient'])*np.linalg.norm(gpu['gradient'])))
    correctness=dict(log_probability_max_abs=delta(cpu['logs'],gpu['logs']),entropy_max_abs=delta(cpu['entropy'],gpu['entropy']),
        value_max_abs=delta(cpu['values'],gpu['values']),gradient_max_abs=delta(cpu['gradient'],gpu['gradient']),gradient_cosine=cosine,
        vectorization_reference_logp_max_abs=delta(cpu['logs'],old['logs']),vectorization_reference_gradient_max_abs=delta(cpu['gradient'],old['gradient']))
    correctness['passed']=max(correctness[k] for k in ('log_probability_max_abs','entropy_max_abs','value_max_abs','gradient_max_abs'))<5e-5 and cosine>.99999
    # A uniform action-bias shift is a softmax gauge; assess its size separately.
    pair=[]
    for device in ('cpu','cuda'):
        trainer=trainer_for(device,32,epochs=1);torch.manual_seed(418);metrics=trainer.update(copy.deepcopy(rows[:128]))
        pair.append({name:param.detach().cpu().numpy().copy() for name,param in trainer.model.named_parameters()})
    correctness['after_update_parameter_max_abs_excluding_gauge']=max(delta(pair[0][name],pair[1][name]) for name in pair[0] if name!='action_bias.bias')
    correctness['after_update_uniform_bias_difference']=delta(pair[0]['action_bias.bias'],pair[1]['action_bias.bias'])
    report['correctness']=correctness;write_json(destination,report)
    if not correctness['passed']:raise RuntimeError('CPU/CUDA numerical correctness did not pass')
    # Warm kernels and Adam state allocation before steady-state timing.
    for device in ('cpu','cuda'):
        warm=trainer_for(device,32,epochs=1);torch.manual_seed(42);warm.update(copy.deepcopy(rows[:64]));synchronize(device)
    jobs=[('legacy',32)]+[('vectorized',int(n)) for n in args.batches.split(',')]
    for implementation,batch in jobs:
        for device in ('cpu','cuda'):
            times=[];peaks=[]
            for repetition in range(args.repeats):
                trainer=trainer_for(device,batch,implementation);torch.manual_seed(414)
                if device=='cuda':torch.cuda.reset_peak_memory_stats()
                synchronize(device);tick=time.perf_counter();metrics=trainer.update(copy.deepcopy(rows));synchronize(device)
                times.append(time.perf_counter()-tick)
                if device=='cuda':peaks.append(torch.cuda.max_memory_allocated()/1024**2)
            entry=dict(implementation=implementation,minibatch=batch,device=device,seconds=stats(times),samples_per_second=len(rows)/statistics.median(times),peak_tensor_mb=max(peaks) if peaks else None)
            report['update_benchmarks'].append(entry);write_json(destination,report);print(json.dumps(entry),flush=True)
    # Real single-decision inference includes CPU->GPU copies and synchronization.
    inference={};predictions={}
    from types import SimpleNamespace
    for device in ('cpu','cuda'):
        model=copy.deepcopy(base).to(device);chosen=[];times=[]
        for row in rows[:100]:
            obs=SimpleNamespace(state=row['state'],actions=row['actions']);synchronize(device);tick=time.perf_counter()
            selected,_,_=model.act(obs,deterministic=True);synchronize(device);times.append(time.perf_counter()-tick);chosen.append(selected)
        inference[device]=dict(decisions=len(times),seconds=stats(times),total_seconds=sum(times));predictions[device]=chosen
    inference['matching_decisions']=sum(a==b for a,b in zip(predictions['cpu'],predictions['cuda']));report['inference']=inference
    write_json(destination,report)
    # Identical CPU simulated games are collected for each round. Parent optimizer
    # alone changes device; this is the recommended hybrid configuration.
    optimized=[r for r in report['update_benchmarks'] if r['implementation']=='vectorized']
    best={device:min((r for r in optimized if r['device']==device),key=lambda r:r['seconds']['median'])['minibatch'] for device in ('cpu','cuda')}
    round_rows=[];fingerprints={}
    def cases(label):
        return [dict(seed=1900000000+n*2,seat=n%2,hp=10,mode='self',checkpoint=str(out/'source-model.pt'),inference_device='cpu',
                     max_decisions=4000,trace_path=str(out/'round-games'/label/f's{n}.json.gz')) for n in range(args.games)]
    def collect(pool,label):
        results=sorted([f.result() for f in [pool.submit(episode,case) for case in cases(label)]],key=lambda item:item['result']['seed'])
        if any(r['result']['unfinished'] or r['result']['error'] for r in results):raise RuntimeError('End-to-end collection did not finish cleanly')
        digest=hashlib.sha256()
        for item in results:
            for row in item['rows']:
                digest.update(row['state'].tobytes());digest.update(row['actions'].tobytes());digest.update(str((row['choice'],row['reward'])).encode())
        return [row for item in results for row in item['rows']],digest.hexdigest()
    with ProcessPoolExecutor(max_workers=args.workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        collect(pool,'warmup')
        for repetition in range(args.rounds):
            for device in (('cpu','cuda') if repetition%2==0 else ('cuda','cpu')):
                label=f'{device}-{repetition}';trainer=trainer_for(device,best[device]);torch.manual_seed(414)
                synchronize(device);total=time.perf_counter();tick=total
                fresh,fingerprint=collect(pool,label);collection=time.perf_counter()-tick
                synchronize(device);tick=time.perf_counter();trainer.update(fresh);synchronize(device);update=time.perf_counter()-tick
                tick=time.perf_counter();save(out/(label+'.pt'),trainer.model,trainer,dict(benchmark_only=True));checkpoint=time.perf_counter()-tick
                round_rows.append(dict(device=device,minibatch=best[device],games=args.games,samples=len(fresh),collection_seconds=collection,
                    update_seconds=update,checkpoint_seconds=checkpoint,total_seconds=time.perf_counter()-total,rollout_hash=fingerprint))
                fingerprints[label]=fingerprint;report['end_to_end']=round_rows;write_json(destination,report)
                print(json.dumps(round_rows[-1]),flush=True)
    report['end_to_end_identical_rollouts']=len(set(fingerprints.values()))==1
    report['best_minibatches']=best;report['total_benchmark_seconds']=time.perf_counter()-started
    report['complete']=True;write_json(destination,report)


if __name__=='__main__':main()
