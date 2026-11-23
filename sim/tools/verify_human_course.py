"""Check all new start states and play fresh policy games, without optimizer steps."""
import argparse
import gzip
import json
import os
from pathlib import Path
import random
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO),os.environ['XZ_ENGINE_BUILD']]
import numpy as np
import torch
import xz_engine
from human_course import HumanCourse
from ygo_trainer import infer_batch,game_trajectories
from rl_duel.environment import DuelEnv
from rl_duel.concepts import memory_load
from rl_duel.midgame import sample_position
from rl_duel.checkpoint import load
from replay_journal import restore_state


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pool',type=Path,required=True);parser.add_argument('--checkpoint',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    if a.output.exists():raise ValueError('Choose an immutable output')
    a.output.mkdir(parents=True);torch.set_num_threads(1);course=HumanCourse(a.pool,.05,0,a.output)
    compared=0
    for p in course.pool.positions:
        for seed in (29,99871):
            sampled=sample_position(p,seed);env=DuelEnv(seed,game=restore_state(sampled['world']),seat=sampled['actor'])
            env.memories=[memory_load(m) for m in sampled['memories']];py=env.observation()
            runner=xz_engine.Runner(1);runner.start_positions([sampled],[seed],[sampled['actor']],hell=False,versus=True)
            batch=runner.batch();assert len(batch['counts'])==1
            np.testing.assert_array_equal(py.state.view(np.uint32),batch['states'][0].view(np.uint32))
            np.testing.assert_array_equal(py.actions.view(np.uint32),batch['actions'].view(np.uint32));compared+=1
    net,payload=load(a.checkpoint);net.eval();runner=xz_engine.Runner(2);runner.record_trace=True;runner.opponent_states=True
    runner.set_hell(json.loads((PROTO/'baselines/hell_v1_9_1/knowledge.json').read_text(encoding='utf-8')),.5,.00089)
    starts={};todo=[]
    for n,p in enumerate(course.pool.train):
        if p['stage']==0:
            seed=8412000000+2*n;sampled=sample_position(p,seed);starts[seed]=sampled;todo.append((seed,sampled))
    def launch(count):
        part=todo[:count];del todo[:count]
        for seed,p in part:runner.start_positions([p],[seed],[p['actor']],hell=True,versus=True)
    launch(2);finished=[];rng=random.Random(9342);started=time.time()
    while True:
        done=runner.collect()
        for game in done:
            seed=game['result']['seed'];meta=course.finish(game,starts[seed]);trajs=game_trajectories(game,net)
            rows=sum(len(traj) for traj,_ in trajs);assert rows>0
            finished.append(dict(seed=seed,rows=rows,winner=game['result']['winner'],source_group=meta['source_group'],replayed=True))
        if done:launch(len(done))
        if not runner.active():
            if not todo:break
            launch(2)
        choices,logs,values,forced=infer_batch(runner.batch(),[net,net],rng,0.,None);assert not any(forced)
        runner.act(choices,logs,values,forced)
    proof=dict(passed=True,pool_sha256=course.sha256,feature_positions=compared,fresh_games=len(finished),fresh_rows=sum(g['rows'] for g in finished),
        optimizer_steps=0,forced_human_actions=0,source_game_split=True,results=finished,seconds=time.time()-started,source_update=payload['progress']['updates'])
    (a.output/'verification.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in proof.items() if k!='results'}))


if __name__=='__main__':main()
