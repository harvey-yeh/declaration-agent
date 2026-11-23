"""GPU cost of candidate card-network sizes for ygo training (run with the GPU otherwise idle).

For each size: inference time of real pending batches (half of 192 concurrent games, as with double buffering)
and PPO update time on real rows; projects one 256-game update (about 140 forward passes per runner, 35k rows,
2 epochs + 1 critic pass) and the GPU-busy share of the cycle.
Usage: python -X utf8 bench_net.py <teacher checkpoint> [cpu_seconds_per_update]"""
import json
import sys
import time
from pathlib import Path
SIM=Path(__file__).resolve().parents[1];sys.path.insert(0,str(SIM.parent/'prototype'));sys.path.insert(0,str(SIM/'build'));sys.path.insert(0,str(SIM))
import numpy as np
import torch
import xz_engine
from rl_duel.checkpoint import load
from rl_duel.network import build
from rl_duel.ppo import PPO
import train_ygo as ty

checkpoint=sys.argv[1];cpu_seconds=float(sys.argv[2]) if len(sys.argv)>2 else 11.
device=torch.device('cuda');teacher,_=load(checkpoint,strict_engine=False);teacher.to(device).eval()
# Real batches and rows from the teacher's own games.
runner=xz_engine.Runner(16);runner.start(list(range(8_100_000_001,8_100_000_001+192,2)),[10]*96,[n%2 for n in range(96)],[False]*96,.05,4000)
batches=[]
while runner.active() and len(batches)<40:
    batch=runner.batch();batches.append(batch);runner.act(*ty.infer_batch(batch,[teacher,teacher]))
while runner.active():runner.act(*ty.infer_batch(runner.batch(),[teacher,teacher]))
rows=[]
for game in runner.collect():rows.extend(ty.game_rows(game,teacher))
rows=rows[:8192];print(f'{len(batches)} batches (mean {np.mean([len(b["counts"]) for b in batches]):.0f} decisions, {np.mean([b["actions"].shape[0] for b in batches]):.0f} candidates); {len(rows)} rows',flush=True)
results=[]
for width,layers,heads in ((128,2,4),(192,2,6),(256,2,8),(192,3,6),(256,3,8),(320,3,8),(384,3,8)):
    net=build('card_attention',dict(width=width,layers=layers,heads=heads)).to(device).eval()
    for batch in batches[:3]:ty.infer(net,batch['states'],batch['actions'],batch['counts'])
    torch.cuda.synchronize();torch.cuda.reset_peak_memory_stats();start=time.perf_counter()
    for batch in batches:ty.infer(net,batch['states'],batch['actions'],batch['counts'])
    torch.cuda.synchronize();infer_ms=(time.perf_counter()-start)/len(batches)*1000
    ppo=PPO(net,lr=1e-4,epochs=1,minibatch=512,dual_clip=3.,max_grad_norm=1.);ppo.value_epochs=1
    for row in rows:row.pop('_normalized_advantage',None)
    torch.cuda.synchronize();start=time.perf_counter();ppo.update(rows);torch.cuda.synchronize()
    update_s=time.perf_counter()-start;peak=torch.cuda.max_memory_allocated()/2**30
    infer_total=2*140*infer_ms/1000  # both runners, ~140 steps each per 256-game update
    update_total=update_s*(35000/len(rows))*(3/2)  # one epoch + critic pass measured; 2 epochs + critic in training
    cycle=max(cpu_seconds,infer_total)+update_total;busy=(infer_total+update_total)/cycle
    item=dict(width=width,layers=layers,heads=heads,parameters=sum(p.numel() for p in net.parameters()),infer_ms=round(infer_ms,1),
              update_seconds_8k=round(update_s,2),projected_update_seconds=round(cycle,1),gpu_busy=round(busy,2),peak_gb=round(peak,2))
    results.append(item);print(json.dumps(item),flush=True)
    del net,ppo;torch.cuda.empty_cache()
(SIM/'tools'/'bench_net.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
