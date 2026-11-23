"""Autonomous major rounds: the champion keeps training while a one-change
challenger forked from the same checkpoint trains on the same seeds; both face
the same fresh validation seeds and the paired result decides who continues."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
import gzip
import json
import math
import multiprocessing
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

from .analysis import DEFAULT_MIX,read_json,metrics_between
from .checkpoint import ROOT,write_json,learner_hashes
from .locking import RunLock
from . import cpu

RUNS=ROOT/'ai_lab/neural';HOME=ROOT/'ai_lab/rounds'
UPDATES=20;EVAL_SEEDS=48
# One-sided paired test on the shared validation seeds. z>=1 adopts a change
# about 16% of the time when it does nothing; keeping a useless change is cheap,
# missing a real one compounds. Recorded per round so it can be audited.
ADOPT_Z=1.
BASE_RECIPE=dict(learning_rate=3e-4,entropy_coefficient=.01,opponent_weights=dict(self=.25,teacher=.3,historical=.25,baseline=.2),
                 epochs=2,minibatch=256,clip=.2,dual_clip=3.,max_grad_norm=1.,value_weight=.5,episodes_per_update=64,gae_lambda=.99,upgo=True,
                 train_baseline_budget=4.,hard_start_ratio=0.,tips=0.,hold=0.,advice=0.,belief=0.,value_epochs=0,tip_weights={},tip_rewards={})
# Fixed progress ruler: the same seeds every round, never used to choose a change.
BENCH_START=3000000001;BENCH_SEEDS=48;BENCH_HP=10
PROTOCOL_KEYS=('gae_lambda','upgo')
# After this many contests in a row without an adoption, the champion trains alone
# for SOLO_ROUNDS rounds with all the CPU, then contests resume.
SOLO_AFTER=3;SOLO_ROUNDS=2


def now():return datetime.now(timezone.utc).isoformat()


def moved(weights,to,amount,source='self',floor=.15,ceiling=.5):
    w=dict(weights);amount=min(amount,w[source]-floor,ceiling-w[to])
    if amount<.01 or to==source:return None
    w[source]=round(w[source]-amount,4);w[to]=round(w[to]+amount,4);return w


def to_self(weights,amount=.1):
    w=dict(weights);others=[k for k in w if k!='self' and w[k]>0];total=sum(w[k] for k in others)
    if w['self']+amount>.6 or total<amount:return None
    for k in others:w[k]=round(w[k]-amount*w[k]/total,4)
    w['self']=round(1-sum(w[k] for k in others),4);return w


def bounded(recipe,key,value,low,high):
    value=round(value,8)
    return None if not low<=value<=high or value==recipe[key] else dict(recipe,**{key:value})


def weights_change(recipe,weights):return dict(recipe,opponent_weights=weights) if weights else None


# key, label, change, why. Order is the prior priority.
CANDIDATES=(
    ('hell_fast','訓練時舊地獄每步少想（驗證仍 4 秒）',lambda r:bounded(r,'train_baseline_budget',1. if r['train_baseline_budget']>1 else .5,.5,4.),'收集對局快好幾倍，同樣時間練更多局'),
    ('lr_up_small','學習率提高 1.3 倍',lambda r:bounded(r,'learning_rate',r['learning_rate']*1.3,5e-5,6e-4),'學得更快，步子比 1.5 倍小、仍在上限內'),
    ('lr_down','學習率減半',lambda r:bounded(r,'learning_rate',r['learning_rate']*.5,5e-5,6e-4),'每次更新改動變小，減少「學了又忘」'),
    ('episodes_up','每次更新的對局數加倍',lambda r:bounded(r,'episodes_per_update',r['episodes_per_update']*2,32,256),'每次更新看更多局，學習方向更準'),
    ('more_baseline','多跟舊地獄 AI 對戰',lambda r:weights_change(r,moved(r['opponent_weights'],'baseline',.1)),'多練習正式驗證的對手'),
    ('entropy_up','探索加倍',lambda r:bounded(r,'entropy_coefficient',r['entropy_coefficient']*2,.002,.03),'嘗試更多不同打法，避免太早定型'),
    ('lr_up','學習率提高 1.5 倍',lambda r:bounded(r,'learning_rate',r['learning_rate']*1.5,5e-5,6e-4),'變化太小時學得更快'),
    ('epochs_up','每批資料多學一遍',lambda r:bounded(r,'epochs',r['epochs']+1,1,4),'更充分利用收集到的對局'),
    ('epochs_down','每批資料少學一遍',lambda r:bounded(r,'epochs',r['epochs']-1,1,4),'避免對同一批資料過度擬合'),
    ('more_historical','多跟過去的自己對戰',lambda r:weights_change(r,moved(r['opponent_weights'],'historical',.1)),'避免只會應付最新的自己'),
    ('more_self','多跟目前的自己對戰',lambda r:weights_change(r,to_self(r['opponent_weights'])),'對手最接近自己的程度，學習訊號較乾淨'),
    ('entropy_down','探索減半',lambda r:bounded(r,'entropy_coefficient',r['entropy_coefficient']*.5,.002,.03),'讓策略更果斷'),
    ('batch_up','每小批資料加倍',lambda r:bounded(r,'minibatch',r['minibatch']*2,64,1024),'梯度雜訊更小'),
    ('batch_down','每小批資料減半',lambda r:bounded(r,'minibatch',r['minibatch']//2,64,1024),'每次更新多走幾步'),
    ('upgo_toggle','切換 UPGO',lambda r:dict(r,upgo=not r['upgo']),'改變勝負往回傳遞的方式'),
    ('lambda_down','勝負傳遞距離縮短（λ 0.99→0.95）',lambda r:bounded(r,'gae_lambda',.95,.9,.99),'降低長局的估計雜訊'),
    ('lambda_up','勝負傳遞距離拉長（λ→0.99）',lambda r:bounded(r,'gae_lambda',.99,.9,.99),'讓早期操作也拿到勝負訊號'),
    ('clip_down','每次更新的策略變化上限收緊',lambda r:bounded(r,'clip',.1,.1,.3),'更保守的更新'),
    ('clip_up','每次更新的策略變化上限放寬',lambda r:bounded(r,'clip',.3,.1,.3),'更積極的更新'),
    ('hell_full','訓練時舊地獄恢復每步 4 秒',lambda r:bounded(r,'train_baseline_budget',4.,.5,4.),'訓練對手和驗證時一樣強'),
    ('tips_on','加入玩家提示獎懲（洗腦要用掉、域等對方 9／10）',lambda r:bounded(r,'tips',.1,0,.3) if not r['tips'] else None,'把玩家經驗變成小幅訓練訊號（勝負的十分之一）'),
    ('hold_on','空打扣分：花了手牌卻沒打出傷害的回合扣分',lambda r:bounded(r,'hold',.1,0,.3) if not r['hold'] else None,'手牌留著湊組合，一次打出有效傷害'),
    ('hold_up','空打扣分加倍',lambda r:bounded(r,'hold',.2,0,.3) if r['hold'] else None,'上一輪空打扣分有效，再加強'),
    ('hold_off','取消空打扣分',lambda r:bounded(r,'hold',0.,0,.3),'不限制出牌節奏'),
    ('tips_up','玩家提示獎懲加倍',lambda r:bounded(r,'tips',.2,0,.3) if r['tips'] else None,'上一輪提示有效，再加強'),
    ('advice_on','決策當下直接糾正違反建議的選項',lambda r:bounded(r,'advice',1.,0,3.) if not r['advice'] else None,'不等局後分攤，當下就壓低梅花六、多餘加攻、少目標震盪、棄強牌的機率'),
    ('advice_up','決策當下糾正加倍',lambda r:bounded(r,'advice',2.,0,3.) if r['advice'] else None,'上一輪當下糾正有效，再加強'),
    ('advice_off','取消決策當下糾正',lambda r:bounded(r,'advice',0.,0,3.),'讓模型自己權衡'),
    ('value_up','勝負估計權重加倍',lambda r:bounded(r,'value_weight',r['value_weight']*2,.25,2.),'局面好壞估得更準，每步的功過分配就更準'),
    ('value_extra','每批資料額外多練一遍勝負估計（只動估計頭）',lambda r:bounded(r,'value_epochs',1,0,2) if not r['value_epochs'] else None,'估計更貼近實際結果，不改動出牌部分'),
    ('value_extra_up','額外勝負估計練兩遍',lambda r:bounded(r,'value_epochs',2,0,2) if r['value_epochs']==1 else None,'第 31 輪多練一遍有效，再多一遍'),
    ('value_extra_off','取消額外勝負估計練習',lambda r:bounded(r,'value_epochs',0,0,2),'回到只在 PPO 中學估計'),
    ('belief_on','學猜對手手牌與蓋牌（訓練時用暗牌批改，出牌時看不到）',lambda r:bounded(r,'belief',.5,0,2.) if not r['belief'] else None,'逼網路從公開資訊推理對手牌，判斷更有根據'),
    ('belief_up','猜牌練習加倍',lambda r:bounded(r,'belief',1.,0,2.) if r['belief'] else None,'上一輪猜牌有效，再加強'),
    ('belief_off','取消猜牌練習',lambda r:bounded(r,'belief',0.,0,2.),'網路容量全給出牌與估計'),
    ('tips_off','取消玩家提示獎懲',lambda r:bounded(r,'tips',0.,0,.3),'只看勝負，不加額外提示'),
    ('hard_on','從輸局關鍵局面重新開打（15%）',lambda r:bounded(r,'hard_start_ratio',.15,0,.3) if not r['hard_start_ratio'] else None,'反覆練最常輸的局面'),
    ('hard_up','輸局局面加到 30%',lambda r:bounded(r,'hard_start_ratio',.3,0,.3) if r['hard_start_ratio'] else None,'上一輪練輸局有效，再加量'),
    ('hard_off','停止從輸局局面開打',lambda r:bounded(r,'hard_start_ratio',0.,0,.3),'標準開局的比例回到全部'),
)
INVERSE={'value_extra_up':'value_extra_off','value_extra':'value_extra_off','value_extra_off':'value_extra','belief_on':'belief_off','belief_up':'belief_off','belief_off':'belief_on','advice_on':'advice_off','advice_up':'advice_off','advice_off':'advice_on','hold_on':'hold_off','hold_up':'hold_off','hold_off':'hold_on','hell_fast':'hell_full','hell_full':'hell_fast','lr_up_small':'lr_down','tips_on':'tips_off','tips_up':'tips_off','tips_off':'tips_on','hard_on':'hard_off','hard_up':'hard_off','hard_off':'hard_on','lr_down':'lr_up','lr_up':'lr_down','entropy_up':'entropy_down','entropy_down':'entropy_up','epochs_up':'epochs_down','epochs_down':'epochs_up',
         'batch_up':'batch_down','batch_down':'batch_up','lambda_down':'lambda_up','lambda_up':'lambda_down','clip_down':'clip_up','clip_up':'clip_down'}


def diagnostics(run,start,end):
    rows=metrics_between(run,start,end)
    if not rows:return {}
    median=lambda key:statistics.median(r['metrics'].get(key,0) for r in rows)
    return dict(updates=len(rows),approx_kl=median('approx_kl'),clip_fraction=median('clip_fraction'),entropy=median('entropy'),
                value_loss=median('value_loss'),batch_seconds=median('batch_seconds'),
                training_win_rate=sum(r['summary']['wins'] for r in rows)/max(1,sum(r['summary']['games'] for r in rows)))


def rank(recipe,memory,diag,round_number,stagnant,queue=()):
    """Score every applicable one-change candidate; returns best first with reasons.
    queue holds changes the user asked to test next; they go first while applicable."""
    ranked=[];recipe={**BASE_RECIPE,**recipe}
    for order,(key,label,change,why) in enumerate(CANDIDATES):
        new=change(recipe)
        if new is None or new==recipe:continue
        if recipe.get('tip_weights') and key in DYNAMIC_TIP_KEYS:continue  # per-item weights are tuned between rounds instead
        score=len(CANDIDATES)-order;reasons=[why]
        kl=diag.get('approx_kl');clipped=diag.get('clip_fraction');entropy=diag.get('entropy')
        if kl is not None:
            if (kl>.03 or clipped>.3) and key in ('lr_down','epochs_down','clip_down','batch_up'):
                score+=12;reasons.append(f'上一輪策略變化偏大（KL {kl:.3f}、裁切 {clipped:.0%}）')
            if kl<.005 and clipped<.05 and key in ('lr_up','epochs_up','clip_up'):
                score+=12;reasons.append(f'上一輪策略幾乎沒變（KL {kl:.4f}）')
        if entropy is not None:
            if entropy<.35 and key=='entropy_up':score+=10;reasons.append(f'隨機程度已低（entropy {entropy:.2f}）')
            if entropy>1.2 and key=='entropy_down':score+=6;reasons.append(f'隨機程度偏高（entropy {entropy:.2f}）')
        if stagnant>=2 and key in ('episodes_up','more_baseline','more_historical'):
            score+=6;reasons.append(f'已連續 {stagnant} 輪沒有改進被採用')
        past=memory.get(key,{})
        # A change that clearly lost (paired z <= -1) waits much longer than a neutral one.
        wait=12 if past.get('last_z',0)<=-1 else 4
        if past.get('rejected_round') is not None and round_number-past['rejected_round']<=wait:score-=30
        if past.get('adopted_round')==round_number-1:score+=8;reasons.append('上一輪同方向的改動有效，再往前一步')
        inverse=INVERSE.get(key)
        if inverse and memory.get(inverse,{}).get('adopted_round') is not None and round_number-memory[inverse]['adopted_round']<=3:score-=30
        score-=2*past.get('tries',0)
        if key in queue:score+=100;reasons.append('使用者指定優先測試')
        ranked.append(dict(key=key,label=label,score=score,reasons=reasons,recipe=new,protocol=any(new[k]!=recipe[k] for k in PROTOCOL_KEYS)))
    return sorted(ranked,key=lambda item:-item['score'])


def describe(recipe,new):
    names=dict(learning_rate='學習率',entropy_coefficient='探索係數',epochs='每批學習遍數',minibatch='小批大小',clip='策略變化上限',
               dual_clip='雙重裁切',max_grad_norm='梯度上限',value_weight='價值權重',episodes_per_update='每次更新局數',gae_lambda='λ',upgo='UPGO',opponent_weights='對手比例',
               train_baseline_budget='訓練時舊地獄每步秒數',hard_start_ratio='輸局局面開打比例',tips='玩家提示獎懲權重',hold='空打扣分權重',advice='決策當下糾正權重',
               belief='猜對手牌權重',value_epochs='額外勝負估計遍數',tip_weights='各項提示扣分權重',tip_rewards='各項提示加分權重')
    opponents=dict(self='自己',teacher='教師 AI',historical='過去的自己',baseline='舊地獄')
    parts=[]
    for k in recipe:
        if recipe[k]==new[k]:continue
        if k=='opponent_weights':
            parts.extend(f'{opponents[o]} {recipe[k][o]:.0%} → {new[k][o]:.0%}' for o in recipe[k] if recipe[k][o]!=new[k][o])
        else:parts.append(f'{names.get(k,k)} {recipe[k]} → {new[k]}')
    return '；'.join(parts)


# Per-item player-tip weights, tuned between rounds from each item's history (user, 2026-11-06):
# an item already good enough keeps or loses weight, one that keeps failing to improve gains weight.
# measure(counts, games) -> (bad, total); the bad share is what the item's advice wants low.
TIP_MEASURES={
    'steal':lambda c,g:(c.get('steals_returned',0),c.get('steals_returned',0)+c.get('steals_kept',0)),
    'domain':lambda c,g:(c.get('domains',0)-c.get('domains_on_big_summon',0),c.get('domains',0)),
    'double_attack':lambda c,g:(c.get('double_attacks',0)-c.get('double_attacks_lethal',0),c.get('double_attacks',0)),
    'skip':lambda c,g:(c.get('skips',0)-c.get('skips_lethal',0),c.get('skips',0)),
    'buff':lambda c,g:(c.get('buffs_unneeded',0),c.get('buffs',0)),
    'discard':lambda c,g:(c.get('discards_too_strong',0),c.get('discards',0)),
    'shake':lambda c,g:(c.get('shakes_few_targets',0),c.get('shakes',0)),
    'club_six':lambda c,g:(c.get('club_six_summoned',0),g),  # summons per game
    'negation':lambda c,g:(c.get('negations',0)-c.get('negations_on_hj_hq',0),c.get('negations',0)),
    'hold':lambda c,g:(c.get('turns_spent_no_damage',0),c.get('turns_spending',0)),
}
TIP_NAMES=dict(steal='洗腦（惑心）',domain='開域時機',double_attack='二攻（黑桃五）',skip='時女（黑桃K）',buff='攻守兼備',discard='棄牌（依牌力表）',
               shake='震盪之力',club_six='梅花六',negation='神宣／奇策封鎖',hold='空打（一有手牌就發動）')
# "Good enough" bad share per item (club six: summons per game).
TIP_TARGETS=dict(steal=.2,domain=.7,double_attack=.3,skip=.3,buff=.1,discard=.05,shake=.2,club_six=.02,negation=.8,hold=.4)
TIP_FLOOR=.05;TIP_CAP=.4;TIP_UP=1.5;TIP_DOWN=.75;TIP_MIN_EVENTS=20;TIP_WINDOW=3
REWARD_ONLY=('domain','negation')  # items scored only with a bonus
DYNAMIC_TIP_KEYS=('tips_on','tips_up','tips_off','hold_on','hold_up','hold_off')


def tip_counts(rows):
    counts={};games=0
    for row in rows:
        games+=(row.get('summary') or {}).get('games',0)
        for key,value in row['metrics'].items():
            if key.startswith('tip_') and isinstance(value,(int,float)) and not key.endswith('_weight'):counts[key[4:]]=counts.get(key[4:],0)+value
    return counts,games


def tune_tips(weights,history,rows,number,fixed=()):
    """One round's tip counts -> new per-item weights and the reason for each.
    history: item -> list of past entries dict(round, rate, total, weight, decision); updated in place.
    Only entries at the item's current weight count as its window, so every change is judged afresh."""
    counts,games=tip_counts(rows);weights=dict(weights);decisions={}
    if any(e['round']==number for entries in history.values() for e in entries):return weights,{}  # a redone feedback never counts twice
    for item,measure in TIP_MEASURES.items():
        if item not in weights or (item in REWARD_ONLY and item in fixed):continue  # a bonus-only item with a fixed bonus has nothing to tune
        bad,total=measure(counts,games);weight=weights[item];past=history.setdefault(item,[])
        if total<TIP_MIN_EVENTS:
            decision,reason='keep',f'本輪只有 {total} 次，資料不足'
            past.append(dict(round=number,rate=None,bad=bad,total=total,weight=weight,decision=decision));decisions[item]=dict(decision=decision,reason=reason,weight=weight,rate=None);continue
        rate=bad/total;target=TIP_TARGETS[item];window=[e for e in past if e['weight']==weight and e['rate'] is not None][-(TIP_WINDOW-1):]
        if rate<=target:
            if window and window[-1]['rate']<=target and weight>TIP_FLOOR:
                new=round(max(TIP_FLOOR,weight*TIP_DOWN),4);decision,reason='down',f'連續兩輪達標（{rate:.0%} ≤ {target:.0%}），降低權重讓位給其他項目'
            else:new=weight;decision,reason='keep','達標，觀察是否穩定'
        elif len(window)<TIP_WINDOW-1:new=weight;decision,reason='keep',f'未達標（{rate:.0%}），此權重才觀察 {len(window)+1} 輪'
        else:
            before=sum(e['rate'] for e in window)/len(window)
            if rate<=before-max(.02,.1*before):new=weight;decision,reason='keep',f'持續改善（前 {len(window)} 輪平均 {before:.0%} → {rate:.0%}）'
            elif weight<TIP_CAP:new=round(min(TIP_CAP,weight*TIP_UP),4);decision,reason='up',f'連續 {TIP_WINDOW} 輪沒有改善（{before:.0%} → {rate:.0%}，目標 ≤ {target:.0%}），加重'
            else:new=weight;decision,reason='keep',f'沒有改善但已到上限 {TIP_CAP}'
        past.append(dict(round=number,rate=round(rate,4),bad=bad,total=total,weight=weight,decision=decision))
        weights[item]=new;decisions[item]=dict(decision=decision,reason=reason,weight=weight,new=new,rate=round(rate,4),target=target)
    return weights,decisions


def keep_best(home,champion,entry,history,number):
    """Copy the checkpoint to <home>/best when the fixed ruler reaches a new high under its rules version."""
    same=[h for h in history if h.get('rules','v1.9.2')==entry['rules'] and h['update']!=entry['update']]
    if same and entry['wins']<=max(h['wins'] for h in same):return None
    folder=Path(home)/'best';folder.mkdir(parents=True,exist_ok=True);name=f'policy-{entry["update"]:06d}.pt'
    shutil.copy2(Path(champion)/'checkpoints'/name,folder/name)
    record=dict(entry,run=str(champion),round=number,file=str(folder/name),kept=now())
    write_json(folder/'best.json',record);return record


def solo_due(state):
    return state.get('solo_left',0)>0 or state.get('stagnant',0)>=SOLO_AFTER or user_solo(state) is not None


def user_solo(state):
    """User-requested solo rounds (state['user_solo'] = dict(rounds, changes, reason)): the champion
    alone trains with the given recipe changes, no challenger. Runs after the queue, before stagnation solos."""
    request=state.get('user_solo')
    return request if request and request.get('rounds',0)>0 else None


def flags(recipe):
    w=recipe['opponent_weights']
    return ['--learning-rate',str(recipe['learning_rate']),'--entropy-coefficient',str(recipe['entropy_coefficient']),
            '--opponent-weights',*[str(w[k]) for k in DEFAULT_MIX],'--epochs',str(recipe['epochs']),'--minibatch',str(recipe['minibatch']),
            '--clip',str(recipe['clip']),'--dual-clip',str(recipe['dual_clip'] or 0),'--max-grad-norm',str(recipe['max_grad_norm']),
            '--value-weight',str(recipe['value_weight']),'--episodes-per-update',str(recipe['episodes_per_update']),
            '--gae-clock','decision','--gae-lambda',str(recipe['gae_lambda']),'--gamma','0.999','--upgo' if recipe['upgo'] else '--no-upgo',
            '--train-baseline-budget',str(recipe.get('train_baseline_budget',4.)),  # plans before this key trained at 4 s
            '--hard-start-ratio',str(recipe.get('hard_start_ratio',0.)),'--tips',str(recipe.get('tips',0.)),'--hold',str(recipe.get('hold',0.)),'--advice',str(recipe.get('advice',0.)),
            '--belief',str(recipe.get('belief',0.)),'--value-epochs',str(recipe.get('value_epochs',0)),
            *(['--tip-weights',json.dumps(recipe['tip_weights'],sort_keys=True)] if recipe.get('tip_weights') else []),
            *(['--tip-rewards',json.dumps(recipe['tip_rewards'],sort_keys=True)] if recipe.get('tip_rewards') else [])]


def command(recipe,updates,device,*,every,resume=None,name=None,extra=(),pool=None):
    head=['--resume',str(resume)] if resume else ['--name',name]
    if updates==0:extra=[*extra,'--validate-only']
    if pool and recipe.get('hard_start_ratio'):extra=[*extra,'--hard-positions',str(pool)]
    return [sys.executable,'-X','utf8',str(ROOT/'tools/train_neural.py'),*head,'--updates',str(updates),'--eval-every',str(every),
            '--evaluate-at-end','--eval-seeds',str(EVAL_SEEDS),'--cpu-schedule','--device',device,'--warmup-episodes','0',
            '--baseline-budget','4','--no-latest-pointer','--preserve-stop-request',*flags(recipe),*extra]


def busy(path):
    if not Path(path).exists():return False
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def fork(source,destination):
    """Copy the champion's exact state; the challenger resumes it with Adam, RNG and seeds intact."""
    destination.mkdir(parents=True,exist_ok=False)
    for name in ('latest.pt','status.json','settings.json','metrics.jsonl'):
        if (source/name).exists():shutil.copy2(source/name,destination/name)
    if (source/'checkpoints').exists():shutil.copytree(source/'checkpoints',destination/'checkpoints')
    write_json(destination/'fork.json',dict(source=str(source),updates=read_json(source/'status.json')['updates'],created=now()))


def validation_at(run,update):
    found=[read_json(p) for p in Path(run).glob('validation-*.json') if not p.name.endswith('-progress.json')]
    found=[v for v in found if v.get('update')==update]
    # A clean redo outranks the interrupted attempt on the same seeds.
    return max(found,key=lambda v:(bool(clean(v)),v.get('seed_start',0))) if found else None


# Trigger for a rollback challenger (it still has to win the paired test). Lowered from 2 on
# 2026-11-06: the best ruler checkpoint is kept in <home>/best, so a slide is caught earlier.
ROLLBACK_Z=1.5


def best_rollback(history,current_update,memory):
    """A past champion checkpoint that clearly beat the current one on the fixed ruler (z >= ROLLBACK_Z)."""
    current=next((h for h in reversed(history) if h['update']==current_update),None)
    if not current:return None
    best=None;rules=lambda h:h.get('rules','v1.9.2')  # entries before the field existed were all v1.9.2
    for past in history:
        # Ruler results under different game rules are not comparable.
        if past['update']>=current_update or rules(past)!=rules(current) or memory.get('rollback',{}).get(str(past['update'])):continue
        pooled=(past['wins']+current['wins'])/(past['games']+current['games'])
        if pooled in (0,1):continue
        z=(past['win_rate']-current['win_rate'])/math.sqrt(pooled*(1-pooled)*(1/past['games']+1/current['games']))
        if z>=ROLLBACK_Z and (best is None or z>best['z']):best=dict(update=past['update'],z=z,past=past,current=current)
    return best


def rollback_fork(champion,destination,update,fallback=None):
    """Challenger = the champion's state with an earlier checkpoint's weights and a fresh optimizer.
    fallback: folder of kept best checkpoints, used when the lineage no longer has that file."""
    import random
    import torch
    from .checkpoint import load,save
    fork(champion,destination)
    payload=torch.load(destination/'latest.pt',map_location='cpu',weights_only=True)
    # Read and write under the champion's own rules copy, not the live game files,
    # so the challenger resumes exactly like the control (a rules switch happens inside training).
    previous=os.environ.get('XUANZHAN_RULES_DIR');os.environ['XUANZHAN_RULES_DIR']=payload['progress']['rules']['directory']
    try:
        source=destination/'checkpoints'/f'policy-{update:06d}.pt'
        if not source.exists() and fallback and (Path(fallback)/source.name).exists():source=Path(fallback)/source.name
        past,_=load(source,strict_engine=False)
        rng=random.Random();rng.setstate(payload['python_rng'])  # same restore as training resume
        progress=payload['progress'];progress.setdefault('rollbacks',[]).append(dict(to_update=update,at_update=progress['updates'],created=now()))
        save(destination/'latest.pt',past,progress=progress,rng=rng)
    finally:
        if previous is None:os.environ.pop('XUANZHAN_RULES_DIR',None)
        else:os.environ['XUANZHAN_RULES_DIR']=previous


def validation_file(run,update):
    """Path of the validation that validation_at() picks (its traces live under evaluations/<stem>)."""
    found=[(p,read_json(p)) for p in Path(run).glob('validation-*.json') if not p.name.endswith('-progress.json')]
    found=[(p,v) for p,v in found if v.get('update')==update]
    return max(found,key=lambda item:(bool(clean(item[1])),item[1].get('seed_start',0)))[0]


def block_number(record):
    return (record['seed_start']-(2000000001 if record.get('baseline_budget')==4 else 4000000001))//2000


def expected_block(plan,runs,target):
    """Seed block both arms validate on; older plans recover it from any recorded attempt."""
    if plan.get('validation_number') is not None:return plan['validation_number']
    found=[validation_at(run,target) for run in runs];found=[v for v in found if v]
    return min(block_number(v) for v in found) if found else None


def paired(control,challenger):
    a={(g['seed'],g['learner_seat']):g for g in control['games']};b={(g['seed'],g['learner_seat']):g for g in challenger['games']}
    keys=sorted(a.keys()&b.keys())
    better=sum(bool(b[k]['learner_win']) and not a[k]['learner_win'] for k in keys)
    worse=sum(bool(a[k]['learner_win']) and not b[k]['learner_win'] for k in keys)
    return dict(games=len(keys),control_wins=sum(bool(a[k]['learner_win']) for k in keys),challenger_wins=sum(bool(b[k]['learner_win']) for k in keys),
                better=better,worse=worse,z=(better-worse)/math.sqrt(better+worse) if better+worse else 0.,threshold=ADOPT_Z)


def clean(record):
    return record and not record.get('interrupted') and not record['summary']['errors'] and not record['summary']['unfinished']


def summary(record):
    if not record:return None
    q=record['summary'];return dict(update=record['update'],hp=record['hp'],seed_start=record['seed_start'],wins=q['wins'],games=q['games'],
                                    win_rate=q['win_rate'],wilson95=q['wilson95'],errors=q['errors'],unfinished=q['unfinished'],interrupted=record.get('interrupted',False))


SMOKE=dict(eval_seeds=1,baseline_budget=.02,episodes_per_update=4,distill_games=6,distill_epochs=1,workers_note='isolated integration check only')


def overrides(state):
    """Isolated smoke runs shrink every budget; production rounds never carry overrides."""
    if not state.get('smoke'):return []
    return ['--eval-seeds',str(SMOKE['eval_seeds']),'--baseline-budget',str(SMOKE['baseline_budget']),'--train-baseline-budget',str(SMOKE['baseline_budget']),
            '--episodes-per-update',str(SMOKE['episodes_per_update']),
            '--distill-games',str(SMOKE['distill_games']),'--distill-epochs',str(SMOKE['distill_epochs'])]


def evaluate_reference(checkpoint,status,record,out,label):
    """Frozen comparison model on exactly the champion's validation seeds; never trains or advances HP."""
    from .rollout import episode
    from .training import summarize
    os.environ['XUANZHAN_RULES_DIR']=status['rules']['directory']
    seeds=range(record['seed_start'],record['seed_start']+record['seeds']*record.get('seed_stride',1),record.get('seed_stride',1))
    folder=out/label;folder.mkdir(parents=True,exist_ok=True)
    cases=[dict(seed=seed,seat=seat,hp=record['hp'],mode='baseline',checkpoint=str(checkpoint),baseline_budget=record['baseline_budget'],evaluation=True,deterministic=True,shaping=0,
                trace_path=str(folder/f's{seed}-seat{seat}.json.gz')) for seed in seeds for seat in (0,1)]
    results=[]
    # Same commit guard as training pools: 20 CUDA-torch workers alone can exhaust the machine's commit limit.
    with ProcessPoolExecutor(max_workers=max(1,min(cpu.workers(),cpu.affordable_workers())),mp_context=multiprocessing.get_context('spawn')) as pool:
        for future in as_completed([pool.submit(episode,case) for case in cases]):results.append(future.result()['result'])
    report=dict(checkpoint=str(checkpoint),update=record['update'],hp=record['hp'],seed_start=record['seed_start'],seeds=record['seeds'],
                seed_stride=record.get('seed_stride',1),baseline_budget=record['baseline_budget'],summary=summarize(results),games=results,formal_strength_evidence=False)
    write_json(folder/'results.json',report);return report


class Controller:
    def __init__(self,name,device='cuda',once=()):
        if Path(name).name!=name:raise ValueError('Round controller name must be a folder name')
        self.name=name;self.root=HOME/name;self.device=device;self.state_path=self.root/'state.json'
        # Reviewed resume flags (runtime code / HP ladder change) cover every checkpoint resumed while the
        # code and target stay exactly as approved at this explicit start; any later edit needs a new review.
        self.once=list(once);self.approved=self.reviewed()

    @staticmethod
    def reviewed():
        return learner_hashes(),(ROOT/'ai_lab/target.json').read_bytes()

    @property
    def state(self):return read_json(self.state_path,{})

    def save(self,state,**changes):
        state.update(changes,updated=now());write_json(self.state_path,state);return state

    def stopping(self):return (self.root/'stop.request').exists()

    def launch(self,folder,role,arguments):
        if '--resume' in arguments and self.reviewed()==self.approved:arguments=[*arguments,*self.once]
        stdout=(folder/f'{role}.stdout.log').open('a',encoding='utf-8');stderr=(folder/f'{role}.stderr.log').open('a',encoding='utf-8')
        child=subprocess.Popen(arguments,cwd=ROOT,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        return child,(stdout,stderr)

    def train(self,folder,arms):
        """arms: role -> dict(run, target, arguments(remaining)). Each arm gets one retry from its own latest checkpoint."""
        outcome={}
        for attempt in range(2):
            pending={role:arm for role,arm in arms.items() if outcome.get(role)!='complete'}
            children={}
            for role,arm in pending.items():
                remaining=arm['target']-read_json(Path(arm['run'])/'status.json',{}).get('updates',0)
                if remaining<0:outcome[role]=f'overshot target {arm["target"]}';continue
                if remaining==0 and clean(validation_at(arm['run'],arm['target'])):outcome[role]='complete';continue
                # remaining==0 without a clean validation reruns only the validation, on the shared seed block.
                arguments=arm['arguments'](remaining)
                if remaining==0 and arm.get('block') is not None:arguments=[*arguments,'--validation-number',str(arm['block'])]
                children[role]=self.launch(folder,role,arguments)
            while children:
                if self.stopping():
                    for arm in arms.values():(Path(arm['run'])/'stop.request').touch()
                for role,(child,handles) in list(children.items()):
                    if child.poll() is None:continue
                    for handle in handles:handle.close()
                    done=read_json(Path(arms[role]['run'])/'status.json',{}).get('updates',0)==arms[role]['target']
                    outcome[role]='complete' if child.returncode==0 and done and clean(validation_at(arms[role]['run'],arms[role]['target'])) else 'stopped' if self.stopping() else f'exit {child.returncode}'
                    del children[role]
                time.sleep(10)
            if self.stopping() or all(v=='complete' for v in outcome.values()):break
        return outcome

    def start(self,teacher,updates=UPDATES,smoke=False):
        if smoke!=self.name.startswith('smoke-'):raise ValueError('Smoke rounds must be named smoke-*, and only they may shrink budgets')
        self.root.mkdir(parents=True,exist_ok=True)
        with RunLock(self.root/'controller.lock'):
            state=self.state
            if not state:
                state=self.save(dict(name=self.name,created=now(),status='starting',round=0,teacher=str(Path(teacher).resolve()),updates_per_round=updates,
                                     eval_seeds=EVAL_SEEDS,adopt_z=ADOPT_Z,recipe=dict(BASE_RECIPE),memory={},stagnant=0,history=[],smoke=smoke))
            # An explicit start is the only place that clears stop requests, including every arm's.
            for path in [self.root/'stop.request',*RUNS.glob(f'{self.name}-r*/stop.request')]:path.unlink(missing_ok=True)
            if state.get('status') in ('stopped','needs_review'):state['status']='resuming';state.pop('error',None)
            self.loop(state)

    def loop(self,state):
        while True:
            if self.stopping():self.save(state,status='stopped');return
            if state.get('status') in ('needs_review','passed_not_deployed'):return
            number=state['round'];folder=self.root/'rounds'/f'{number:04d}'
            if number>0:self.feedback(state,self.root/'rounds'/f'{number-1:04d}')  # no-op once done
            if self.stopping():continue
            folder.mkdir(parents=True,exist_ok=True)
            state['recipe']={**BASE_RECIPE,**state['recipe']}  # recipes saved before a new knob keep its old default
            try:
                if number==0:report=self.bootstrap(state,folder)
                # A change the user asked to test goes ahead of stagnation solo rounds.
                elif (folder/'solo.json').exists() or not (folder/'plan.json').exists() and solo_due(state) and not state.get('queue'):report=self.solo(state,folder,number)
                else:report=self.contest(state,folder,number)
            except Exception as exc:
                self.save(state,status='needs_review',error=type(exc).__name__+': '+str(exc),active=None);raise
            if report is None:self.save(state,status='stopped',active=None);return
            write_json(folder/'report.json',report)
            state['history'].append(dict(round=number,report=str(folder/'report.json'),decision=report['decision'],change=report.get('change',{}).get('label'),
                                         champion=report['champion_after'],validation=report['champion_validation']))
            state.update(round=number+1,champion=report['champion_after'],next=report['next'],active=None)
            if report.get('problems'):self.save(state,status='needs_review');return
            state['round_started']=now()
            certified=read_json(Path(state['champion'])/'status.json',{}).get('certified')
            self.save(state,status='passed_not_deployed' if certified else 'between_rounds')
            if certified:return

    def pool(self):
        path=self.root/'hard-positions.json.gz';return path if path.exists() else None

    def feedback(self,state,folder):
        """After a round: the fixed-seed progress ruler and the champion's loss analysis,
        whose late-turn positions feed the hard-start pool. Failures are recorded, never fatal."""
        report=read_json(folder/'report.json')
        if not report or report.get('feedback') or report.get('problems') or not report.get('champion_validation'):return
        champion=Path(report['champion_after']);status=read_json(champion/'status.json');update=report['champion_validation']['update']
        self.save(state,status='feedback',active=None);result={}
        smoke=state.get('smoke')
        def bench(at,label):
            record=dict(seed_start=BENCH_START,seeds=SMOKE['eval_seeds'] if smoke else BENCH_SEEDS,seed_stride=2,hp=BENCH_HP,
                        baseline_budget=SMOKE['baseline_budget'] if smoke else 4,update=at)
            q=evaluate_reference(champion/'checkpoints'/f'policy-{at:06d}.pt',status,record,folder,label)['summary']
            return dict(update=at,wins=q['wins'],games=q['games'],win_rate=q['win_rate'],wilson95=q['wilson95'],errors=q['errors'],unfinished=q['unfinished'],
                        rules=status['rules']['version'])  # the curve breaks where the game rules changed
        try:
            history=read_json(self.root/'benchmark.json',[])
            if not state.get('benchmark_backfilled'):
                # One-time milestones of the champion lineage so the curve starts with history.
                for past in (20,160,220):
                    if past<update and past not in {h['update'] for h in history} and (champion/'checkpoints'/f'policy-{past:06d}.pt').exists():
                        history.append(dict(bench(past,f'benchmark-{past}'),round=None,kind='backfill'))
                state['benchmark_backfilled']=True
            result['benchmark']=bench(update,'benchmark')
            history.append(dict(result['benchmark'],round=report['round'],kind=report['kind']))
            write_json(self.root/'benchmark.json',sorted(history,key=lambda h:h['update']))
            kept=keep_best(self.root,champion,result['benchmark'],history,report['round'])
            if kept:result['best_kept']=kept
        except Exception as exc:result['benchmark_error']=type(exc).__name__+': '+str(exc)
        try:
            # Per-item tip weights for the next round, from this round's champion games and each item's history.
            if state['recipe'].get('tip_weights'):
                end=update;start=end-state['updates_per_round']
                weights,decisions=tune_tips(state['recipe']['tip_weights'],state.setdefault('tip_history',{}),metrics_between(champion,start,end),report['round'],
                                           fixed=state['recipe'].get('tip_rewards') or {})
                if decisions:
                    state['recipe']=dict(state['recipe'],tip_weights=weights)
                    result['tip_tuning']=dict(start=start,end=end,decisions=decisions,weights=weights)
                    self.save(state)
        except Exception as exc:result['tip_tuning_error']=type(exc).__name__+': '+str(exc)
        try:
            # Replays use the champion's frozen rules copy, like its workers.
            if str(status['rules']['directory']) not in sys.path and 'engine' not in sys.modules:sys.path.insert(0,str(status['rules']['directory']))
            from .feedback import analyze,pool
            summary,positions=analyze(validation_file(champion,update),champion)
            (folder/'hard-positions.json.gz').write_bytes(gzip.compress(json.dumps(positions,ensure_ascii=False).encode()))
            summary['pool_positions']=pool(self.root)[1];result['loss_analysis']=summary
        except Exception as exc:result['analysis_error']=type(exc).__name__+': '+str(exc)
        report.update(result,feedback=now());write_json(folder/'report.json',report)

    def bootstrap(self,state,folder):
        """Round 0: card network distilled from the old MLP, then trained; the frozen teacher plays the same seeds."""
        name=f'{self.name}-r0000';run=RUNS/name;updates=state['updates_per_round'];recipe=state['recipe']
        self.save(state,status='training',active=dict(round=0,arms=[dict(role='champion',run=str(run))]))
        def arguments(remaining):
            if (run/'latest.pt').exists():return command(recipe,remaining,self.device,every=updates,resume=run)+overrides(state)
            if run.exists():shutil.rmtree(run)  # a crash before the first checkpoint left nothing to keep
            return command(recipe,remaining,self.device,every=updates,name=name,extra=['--architecture','card_attention','--distill-from',state['teacher']])+overrides(state)
        outcome=self.train(folder,dict(champion=dict(run=str(run),target=updates,arguments=arguments)))
        if self.stopping():return None
        status=read_json(run/'status.json',{});record=validation_at(run,updates)
        problems=[] if outcome.get('champion')=='complete' and clean(record) else [f'第 0 輪訓練未完成：{outcome.get("champion")}']
        reference=None
        if not problems:
            self.save(state,status='reference_evaluation')
            try:
                reference=evaluate_reference(state['teacher'],status,record,folder,'teacher')
                reference['paired']=paired(reference,record)
            except Exception as exc:reference=dict(error=type(exc).__name__+': '+str(exc))
        diag=diagnostics(run,0,updates)
        nxt=rank(recipe,state['memory'],diag,1,state['stagnant'])
        return dict(round=0,kind='bootstrap',started=state['created'],finished=now(),decision='bootstrap',champion_before=None,champion_after=str(run),
                    champion_validation=summary(record),recipe=recipe,distillation=status.get('distillation'),network=status.get('network'),
                    reference=None if reference is None else {k:v for k,v in reference.items() if k!='games'},diagnostics=diag,problems=problems,
                    next=[dict(key=c['key'],label=c['label'],reasons=c['reasons'],change=describe(recipe,c['recipe'])) for c in nxt[:3]],outcome=outcome)

    def solo(self,state,folder,number):
        """Stagnation: the champion alone takes all the CPU for one round; no setting changes.
        A user-requested solo (user_solo) applies its recipe changes to the champion and keeps them."""
        champion=Path(state['champion'])
        plan=read_json(folder/'solo.json')
        if not plan:
            start=read_json(champion/'status.json')['updates'];request=user_solo(state)
            plan=dict(round=number,created=now(),start_update=start,target=start+state['updates_per_round'],champion=str(champion),
                      validation_number=read_json(champion/'status.json')['evaluation_count'],stagnant=state.get('stagnant',0))
            if request:
                before=dict(state['recipe']);state['recipe']={**state['recipe'],**request['changes']}
                plan.update(user=True,user_left=request['rounds'],reason=request.get('reason'),recipe_before=before,
                            change=describe(before,state['recipe']) or '設定不變')
            else:state['solo_left']=state.get('solo_left') or SOLO_ROUNDS;plan['solo_left']=state['solo_left']
            write_json(folder/'solo.json',plan)
        recipe=state['recipe'];target=plan['target'];every=state['updates_per_round']
        label=f'使用者指定單組訓練（{plan.get("change")}，剩 {plan["user_left"]} 輪）' if plan.get('user') else '單組訓練（停滯時把 CPU 全給目前最佳模型）'
        self.save(state,status='training',active=dict(round=number,change=label,arms=[dict(role='champion',run=str(champion))]))
        outcome=self.train(folder,dict(champion=dict(run=str(champion),target=target,block=plan['validation_number'],
                                                     arguments=lambda n:command(recipe,n,self.device,every=every,resume=champion,pool=self.pool())+overrides(state))))
        if self.stopping():return None
        record=validation_at(champion,target)
        problems=[] if outcome.get('champion')=='complete' and clean(record) else [f'單組訓練未完成或驗證有錯誤：{outcome.get("champion")}']
        if not problems and plan.get('user'):
            state['user_solo']=dict(state['user_solo'],rounds=plan['user_left']-1)
            if state['user_solo']['rounds']<=0:state.setdefault('user_solo_history',[]).append(dict(state.pop('user_solo'),finished=now(),last_round=number))
        elif not problems:
            state['solo_left']=plan['solo_left']-1
            if state['solo_left']<=0:state['stagnant']=0;state.pop('solo_left',None)
        final=read_json(champion/'status.json',{});diag=diagnostics(champion,plan['start_update'],target)
        nxt=rank(recipe,state['memory'],diag,number+1,state.get('stagnant',0),state.get('queue',()))
        return dict(round=number,kind='solo',started=plan['created'],finished=now(),decision='solo',champion_before=str(champion),champion_after=str(champion),
                    champion_validation=summary(record),hp_after=final.get('current_hp'),certified=final.get('certified',False),recipe=recipe,
                    diagnostics=dict(champion=diag),problems=problems,outcome=outcome,solo_left=state.get('solo_left',0),
                    user=bool(plan.get('user')),**(dict(change=dict(key='user_solo',label=label,reasons=[plan.get('reason') or '使用者指定'],detail=plan.get('change')),
                                                       user_left=(state.get('user_solo') or {}).get('rounds',0)) if plan.get('user') else {}),
                    next=[dict(key=c['key'],label=c['label'],reasons=c['reasons'],change=describe(recipe,c['recipe'])) for c in nxt[:3]])

    def contest(self,state,folder,number):
        champion=Path(state['champion']);recipe=state['recipe'];start=read_json(champion/'status.json')['updates']
        plan=read_json(folder/'plan.json')
        if not plan:
            diag=diagnostics(champion,max(0,start-state['updates_per_round']),start)
            ranked=rank(recipe,state['memory'],diag,number,state['stagnant'],state.get('queue',()))
            if not ranked:raise RuntimeError('No applicable candidate change')
            # A clearly better past checkpoint on the fixed ruler outranks any setting change.
            # A user-queued test goes first; the rollback is re-checked on the next ruler result.
            # A user-queued rollback (dict(rollback=update, changes={...}, reason)) goes first of all.
            requested=next((q for q in state.get('queue',[]) if isinstance(q,dict) and q.get('rollback') is not None),None)
            back=None if state.get('queue') else best_rollback(read_json(self.root/'benchmark.json',[]),start,state['memory'])
            if requested:
                back=dict(update=requested['rollback']);new=dict(recipe,**requested.get('changes',{}))
                choice=dict(key='rollback',label=f'回到第 {back["update"]} 次更新的模型與設定（使用者指定）',recipe=new,protocol=any(new[k]!=recipe[k] for k in PROTOCOL_KEYS),score=1000,
                            reasons=[requested.get('reason') or '使用者指定'],rollback=back['update'],
                            detail=f'權重換回第 {back["update"]} 次、優化器重新開始'+('；'+describe(recipe,new) if describe(recipe,new) else '；設定不變'))
                state['queue'].remove(requested)
            elif back:choice=dict(key='rollback',label=f'回到第 {back["update"]} 次更新的模型（固定量尺較佳）',recipe=dict(recipe),protocol=False,score=1000,
                                reasons=[f'固定量尺：第 {back["update"]} 次 {back["past"]["wins"]}/{back["past"]["games"]}，目前 {back["current"]["wins"]}/{back["current"]["games"]}，z = {back["z"]:+.2f}'],
                                detail=f'權重換回第 {back["update"]} 次、設定不變、優化器重新開始',rollback=back['update'])
            else:choice=dict(ranked[0],detail=describe(recipe,ranked[0]['recipe']))
            challenger=RUNS/f'{self.name}-r{number:04d}-{choice["key"]}'
            if challenger.exists():shutil.rmtree(challenger)  # no plan yet: an interrupted fork never trained
            if back:rollback_fork(champion,challenger,back['update'],fallback=self.root/'best')
            else:fork(champion,challenger)
            if choice['key'] in state.get('queue',[]):state['queue'].remove(choice['key'])
            plan=dict(round=number,created=now(),start_update=start,target=start+state['updates_per_round'],champion=str(champion),challenger=str(challenger),
                      validation_number=read_json(champion/'status.json')['evaluation_count'],
                      choice={k:v for k,v in choice.items()},alternatives=[dict(key=c['key'],label=c['label'],score=c['score']) for c in ranked[1:4]],diagnostics=diag)
            write_json(folder/'plan.json',plan)
        choice=plan['choice'];challenger=Path(plan['challenger']);target=plan['target']
        choice['recipe']={**BASE_RECIPE,**choice['recipe']}  # plans saved before a new knob trained at its old default
        self.save(state,status='training',active=dict(round=number,change=choice['label'],arms=[dict(role='control',run=str(champion)),dict(role='challenger',run=plan['challenger'])]))
        migrate=['--allow-training-migration'] if choice['protocol'] else []
        every=state['updates_per_round'];block=expected_block(plan,(champion,challenger),target)
        outcome=self.train(folder,dict(
            control=dict(run=str(champion),target=target,block=block,arguments=lambda n:command(recipe,n,self.device,every=every,resume=champion,pool=self.pool())+overrides(state)),
            challenger=dict(run=str(challenger),target=target,block=block,arguments=lambda n:command(choice['recipe'],n,self.device,every=every,resume=challenger,extra=migrate,pool=self.pool())+overrides(state))))
        if self.stopping():return None
        control=validation_at(champion,target) if outcome.get('control')=='complete' else None
        rival=validation_at(challenger,target) if outcome.get('challenger')=='complete' else None
        problems=[];comparison=None;memory=state['memory'].setdefault(choice['key'],{});memory['tries']=memory.get('tries',0)+1
        if not clean(control):
            problems.append(f'對照組（原設定）未完成或驗證有錯誤：{outcome.get("control")}');decision='error'
        elif not clean(rival):
            decision='rejected';memory['rejected_round']=number
        elif control['seed_start']!=rival['seed_start'] or control['hp']!=rival['hp']:
            problems.append('兩組驗證種子或血量不同，無法成對比較');decision='error'
        else:
            comparison=paired(control,rival);adopted=comparison['z']>=ADOPT_Z;memory['last_z']=comparison['z']
            decision='adopted' if adopted else 'rejected';memory['adopted_round' if adopted else 'rejected_round']=number
        winner=challenger if decision=='adopted' else champion
        if choice.get('rollback') is not None:state['memory'].setdefault('rollback',{})[str(choice['rollback'])]=number  # one try per checkpoint
        # A plan made before per-item tip weights existed must not switch the dynamic weights off.
        if decision=='adopted':state['recipe']=dict(choice['recipe'],tip_weights=choice['recipe'].get('tip_weights') or recipe.get('tip_weights') or {},
                                                    tip_rewards=choice['recipe'].get('tip_rewards') or recipe.get('tip_rewards') or {})
        state['stagnant']=0 if decision=='adopted' else state.get('stagnant',0)+1
        final=read_json(winner/'status.json',{})
        diag=diagnostics(winner,plan['start_update'],target)
        nxt=rank(state['recipe'],state['memory'],diag,number+1,state['stagnant'],state.get('queue',()))
        return dict(round=number,kind='contest',started=plan['created'],finished=now(),decision=decision,change=dict(key=choice['key'],label=choice['label'],
                    reasons=choice['reasons'],detail=choice.get('detail') or describe(recipe,choice['recipe'])),alternatives=plan['alternatives'],champion_before=str(champion),
                    champion_after=str(winner),control=summary(control),challenger=summary(rival),paired=comparison,
                    champion_validation=summary(validation_at(winner,target)),hp_after=final.get('current_hp'),certified=final.get('certified',False),
                    recipe=state['recipe'],diagnostics=dict(control=diagnostics(champion,plan['start_update'],target),challenger=diagnostics(challenger,plan['start_update'],target)),
                    problems=problems,outcome=outcome,
                    next=[dict(key=c['key'],label=c['label'],reasons=c['reasons'],change=describe(state['recipe'],c['recipe'])) for c in nxt[:3]])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('run','start','stop','status'))
    parser.add_argument('--name',default='card01');parser.add_argument('--teacher',type=Path,default=RUNS/'ab192-A-gae/checkpoints/policy-000030.pt')
    parser.add_argument('--device',choices=('cpu','cuda'),default='cuda');parser.add_argument('--updates-per-round',type=int,default=UPDATES)
    parser.add_argument('--smoke',action='store_true',help='Isolated smoke-* integration check with tiny budgets; never production evidence')
    parser.add_argument('--allow-runtime-migration',action='store_true',help='Reviewed runtime-only code change since the arms last saved')
    parser.add_argument('--allow-curriculum-change',action='store_true',help='Reviewed HP ladder change in ai_lab/target.json')
    args=parser.parse_args()
    once=[flag for flag,on in (('--allow-runtime-migration',args.allow_runtime_migration),('--allow-curriculum-change',args.allow_curriculum_change)) if on]
    controller=Controller(args.name,args.device,once)
    if args.updates_per_round<1:parser.error('Positive updates per round required')
    if args.action=='status':print(json.dumps(controller.state,ensure_ascii=False,indent=2));return
    if args.action=='stop':
        controller.root.mkdir(parents=True,exist_ok=True);(controller.root/'stop.request').write_text('user stop requested',encoding='utf-8')
        for path in RUNS.glob(f'{args.name}-r*/run.lock'):
            if busy(path):(path.parent/'stop.request').touch()
        print('已要求保存並停止；進行中的對局結束後就會停下，未完成的那次更新下次重做。');return
    if args.action=='start':
        if busy(controller.root/'controller.lock'):print('大輪次控制器已在執行。');return
        controller.root.mkdir(parents=True,exist_ok=True)
        flags=0x00000008|0x00000200|0x08000000 if os.name=='nt' else 0  # detached, new group, no window
        log=(controller.root/'controller.log').open('a',encoding='utf-8')
        child=subprocess.Popen([sys.executable,'-X','utf8',str(ROOT/'tools/run_rounds.py'),'run','--name',args.name,'--teacher',str(args.teacher),
                                '--device',args.device,'--updates-per-round',str(args.updates_per_round)]+(['--smoke'] if args.smoke else [])
                               +once,
                               cwd=ROOT,stdout=log,stderr=log,creationflags=flags)
        print('已啟動大輪次控制器，PID',child.pid);return
    controller.start(args.teacher,args.updates_per_round,args.smoke)


if __name__=='__main__':main()
