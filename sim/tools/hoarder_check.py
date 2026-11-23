"""How the hoarding opponent (rl_duel/hoarder.py, GameSpec.hoard) actually plays, and how the model fares against it.
Read-only diagnosis (2026-11-17): trains nothing, never a formal win rate.

The run's latest EMA plays both seats of 10-HP games, sampled as in training; the opponent seat carries the habit
(arm 'hoard', codes 1..6 in turn) or not (arm 'plain', the control). Every finished game is replayed on the Python
engine for the strategy counters of both seats (rl_duel.tips: hand at turn end, the final wave, club-six timing).
Usage: hoarder_check.py OUT.json GAMES_PER_ARM [first seed] [arms, default plain,hoard]"""
import json
import os
import random
import sys
import time
from collections import Counter
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
out_path=Path(sys.argv[1]);count=int(sys.argv[2]);first=int(sys.argv[3]) if len(sys.argv)>3 else 8_800_001
arms=tuple(sys.argv[4].split(',')) if len(sys.argv)>4 else ('plain','hoard')
run=SIM/'runs/ygo04-rules1120';status=json.loads((run/'status.json').read_text(encoding='utf-8-sig'))
rules=status['rules']['directory'];os.environ['XUANZHAN_RULES_DIR']=rules
build=os.environ.get('XZ_ENGINE_BUILD') or str(SIM/'build_hoard1117');os.environ['XZ_ENGINE_BUILD']=build;os.environ.setdefault('OMP_NUM_THREADS','2')
sys.path[:0]=[rules,str(SIM),str(PROTO)]
import engine,cards,card_controls  # noqa: F401  (the run's rules copy)
import torch
import ygo_trainer as yt
import xz_engine
import cpp_eval_worker
from rl_duel.checkpoint import load
from rl_duel.hoarder import CODES
from tools.paired_eval import lower_priority

lower_priority();torch.set_num_threads(2)
checkpoint=max((run/'checkpoints').glob('ema-*.pt'),key=lambda p:p.name)
device=torch.device('cuda');torch.cuda.set_per_process_memory_fraction(.12)
model,payload=load(checkpoint,strict_engine=False);model.to(device).eval()
KEYS=('turns_ended','hand_at_turn_end','own_turns','hand_at_turn_start','wins_on_own_turn','final_wave_damage','final_wave_3plus',
      'club_six_blocks','club_six_blocks_on_attack','double_attacks','skips','steals','sets','sets_hard')


def play(arm,seeds):
    runner=xz_engine.Runner(3);runner.record_trace=True;rng=random.Random(seeds[0]);bank=yt.MemoryBank([model,model],record=False)
    seats=[n%2 for n in range(len(seeds))];hoard=[CODES[n%len(CODES)] if arm=='hoard' else 0 for n in range(len(seeds))]
    runner.start(seeds,[10]*len(seeds),seats,[True]*len(seeds),.05,4000,hoard=hoard);games=[]
    while runner.active():
        choices,logps,values,forced=yt.infer_batch(runner.batch(),[model,model],rng,bank=bank)
        runner.act(choices,logps,values,forced);games+=bank.finish(runner.collect())
    games+=bank.finish(runner.collect())
    return games


def summarise(arm,games):
    row=dict(arm=arm,games=0,failed=0,learner_wins=0,turns=0,learner=Counter(),opponent=Counter())
    for game in games:
        result=game['result']
        if game['failure'] or result.get('error') or result['winner'] is None:row['failed']+=1;continue
        seat=result['learner_seat'];row['games']+=1;row['learner_wins']+=bool(result['learner_win']);row['turns']+=result['turns']
        for name,who in (('learner',seat),('opponent',1-seat)):
            counts=cpp_eval_worker.analyze_trace(game,dict(seed=result['seed'],hp=10,seat=who))
            for key in KEYS:row[name][key]+=counts.get(key,0)
    out=dict(arm=arm,games=row['games'],failed=row['failed'],learner_win_rate=round(row['learner_wins']/max(1,row['games']),3),
             turns=round(row['turns']/max(1,row['games']),1))
    for name in ('learner','opponent'):
        c=row[name];g=max(1,row['games'])
        out[name]=dict(hand_at_turn_end=round(c['hand_at_turn_end']/max(1,c['turns_ended']),2),hand_at_turn_start=round(c['hand_at_turn_start']/max(1,c['own_turns']),2),
                       wins_on_own_turn=c['wins_on_own_turn'],final_wave=round(c['final_wave_damage']/max(1,c['wins_on_own_turn']),2),
                       final_wave_3plus=round(c['final_wave_3plus']/max(1,c['wins_on_own_turn']),2),
                       club_six=f"{c['club_six_blocks_on_attack']}/{c['club_six_blocks']}",double_attacks=round(c['double_attacks']/g,2),
                       skips=round(c['skips']/g,2),steals=round(c['steals']/g,2),sets=round(c['sets']/g,2),sets_hard=round(c['sets_hard']/g,2))
    return out


started=time.time();rows=[]
for n,arm in enumerate(arms):
    seeds=[first+2*k for k in range(count)]  # the same games for every arm
    rows.append(summarise(arm,play(arm,seeds)))
    print(json.dumps(rows[-1],ensure_ascii=False),f'{time.time()-started:.0f}s',flush=True)
    out_path.write_text(json.dumps(dict(checkpoint=str(checkpoint),update=payload['progress']['updates'],build=build,trains_nothing=True,
                                        not_formal_win_rate=True,rows=rows),ensure_ascii=False,indent=1),encoding='utf-8')
