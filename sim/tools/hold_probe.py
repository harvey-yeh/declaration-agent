"""Search as the teacher for "use it now or keep it" (2026-11-17, user-approved: 「按照你的建議都執行」).

What the club-six study did by hand, for any card: wherever the model plays a card from its hand or back row in a
PASSIVE window of the enemy's turn (rl_duel.tips.passive_window: nothing of the opponent's is pending but its newly
added cards - the turn-start draw - and no new cards of its own), two lines are played in the same resampled worlds
(hidden cards resampled from the acting seat's own view), for the rest of that enemy turn only:

  now   the model as it is;
  wait  cards of that base may not be played in passive windows; once the opponent has an action pending the model
        decides freely (and it may still decline).

Both lines are then finished by the model on both seats (C++, argmax). Positions come from the model's own self-play.
Per card the paired difference is aggregated over positions (the position is the unit: worlds of one position are
correlated). A card whose 99% lower bound is above zero goes into the hold table, which the trainer's hold_wait
encouragement reads (--hold-table; tips.hold_wait marks every option but that play in passive windows - encouragement
only, never forced, the other windows untouched). A card whose upper bound is below zero is settled as "use it now".

  round OUT.json [--positions N] [--worlds W] [--seed S] [--skip B1,B2]   one measurement round (latest EMA)
  watch [--workers 2] [--hours 2-18]                                       rounds in the daily window; aggregates, updates
                                                                           the table, records every change

Read-only towards the training run except for <run>/hold_probe/ (rounds, results.json, hold_table.json). Never a formal
win rate, no imitation, no hidden cards: the lines are judged by played-out results only."""
import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype';RUN=SIM/'runs/ygo04-rules1120'
MIN_POSITIONS=30;MIN_WORLDS=900;MAX_POSITIONS=90;MIN_PAIR=16   # decision thresholds (per card)


def now():return time.strftime('%Y-%m-%d %H:%M:%S')


def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def in_window(hours):
    start,end=(int(x)%24 for x in hours.split('-'));h=time.localtime().tm_hour
    return start<=h<end if start<end else (h>=start or h<end)


# ---------------------------------------------------------------- one round
def measure_round(a):
    sys.path.insert(0,str(SIM/'tools'))
    from position_eval import Evaluator
    K=Evaluator(run=a.run,threads=3);torch=K.torch;model=K.model
    from rl_duel.tips import passive_window
    # Not measured: the club six has its own rule (club_six_wait); DJ's trigger IS the opponent's newly-added-cards
    # window (it strikes that batch), so that window is its moment, not a passive one.
    skip=set(b for b in a.skip.split(',') if b)|{'C6','DJ'}
    started=time.time()

    def new_sessions():
        sessions={}
        for seat in (0,1):
            if K.memory:model.begin_session();sessions[seat]=model.session
        return sessions

    def choose(obs,sessions,mask=None):
        if K.memory:model.session=sessions[obs.actor]
        with torch.no_grad():dist,_=model.distribution(obs.state,obs.actions,advance=K.memory)
        logits=dist.logits.clone()
        for i in mask or ():logits[i]=-math.inf
        if K.memory:sessions[obs.actor]=model.session
        return int(logits.argmax())

    def own(game,seat):return set(game.players[seat]['hand'])|set(game.players[seat]['back'])

    def plays(obs,game,seat,base):
        cards=own(game,seat)
        return [i for i,o in enumerate(obs.options) if o['type']=='play' and o.get('card') in cards and game.base(o['card'])==base]

    def collect(count,seed):
        found=[];per=Counter();g_seed=seed;games=0
        while len(found)<count and games<a.max_games:
            g_seed+=1;games+=1;env=K.DuelEnv(g_seed,10,0);sessions=new_sessions();last=None
            for _ in range(3000):
                obs=env.observation()
                if obs is None:break
                g=env.game;seat=obs.actor;choice=choose(obs,sessions)
                if (obs.context['phase']=='root' and passive_window(g,seat) and not g.prompt and last!=(g.round,seat) and len(found)<count):
                    o=obs.options[choice];card=o.get('card')
                    if o['type']=='play' and card in own(g,seat):
                        base=g.base(card)
                        if base not in skip and per[base]<a.per_base:
                            per[base]+=1;last=(g.round,seat)
                            found.append(dict(base=base,zone='hand' if card in g.players[seat]['hand'] else 'back',game_seed=g_seed,seat=seat,round=g.round+1,
                                              hp=[p['hp'] for p in g.players],hand=len(g.players[seat]['hand']),enemy_hand=len(g.players[1-seat]['hand']),
                                              enemy_front=len(g.players[1-seat]['front']),top=g.stack[-1]['kind'] if g.stack else None,
                                              position=K.position(g,env.memories,seat)))
                K.advance(env,obs,choice)
                if env.error:break
            print(f'  game {g_seed}: positions {len(found)}/{count} {dict(per)}, {time.time()-started:.0f}s',flush=True)
        return found

    def finish_turn(sampled,seat,seed,arm,base):
        """The rest of this enemy turn. Returns (handover position or None, winner or None, facts)."""
        env=K.environment(sampled,seat,seed);sessions=new_sessions();g=env.game;round0=g.round;turn0=g.turn
        facts=dict(used_passive=0,used_answer=0,kept=0,enemy_acted=0)
        for _ in range(600):
            obs=env.observation();g=env.game
            if obs is None or g.winner is not None:break
            if g.turn!=turn0 or g.round!=round0:break
            mask=None;mine=obs.actor==seat and obs.context['phase']=='root';options=plays(obs,g,seat,base) if mine else []
            passive=mine and passive_window(g,seat)
            if options and arm=='wait' and passive:mask=options
            choice=choose(obs,sessions,mask)
            if mine and choice in options:facts['used_passive' if passive else 'used_answer']=1
            if obs.actor!=seat and obs.context['phase']=='root' and obs.options[choice]['type'] in ('attack','play','summon'):facts['enemy_acted']=1
            K.advance(env,obs,choice)
            if env.error:return None,None,None
        g=env.game;facts['kept']=int(any(g.base(u)==base for u in own(g,seat)))
        if g.winner is not None:return None,g.winner,facts
        return dict(actor=seat,world=K.engine_state(g),memories=[K.memory_dump(m) for m in env.memories]),None,facts

    def play(item,samples):
        """Both lines in the given worlds: ({arm: {seed: won}}, {arm: {seed: facts}})."""
        seat=item['seat'];results={};facts={}
        for arm in ('now','wait'):
            jobs={};done={};facts[arm]={}
            for s,sampled in samples.items():
                try:
                    position,winner,fact=finish_turn(sampled,seat,s,arm,item['base'])
                    if fact is None:continue
                    facts[arm][s]=fact
                    if winner is not None:done[s]=winner==seat
                    elif position is not None:jobs[s]=position
                except Exception:pass
            wins=K.play_out(jobs,seat,'model');wins.update(done)
            results[arm]={s:w for s,w in wins.items() if w is not None}
        return results,facts

    def measure(item,base_seed):
        samples={}
        for k in range(a.worlds):
            try:samples[base_seed+k]=K.sample_position(item['position'],base_seed+k)
            except Exception:pass
        # A screen first (2026-11-17): a position both lines always lose (or always win) in the first few worlds says
        # nothing about the card and cost nine minutes at full size; it is recorded with the screen's worlds only,
        # which is below the aggregation's minimum, so it never enters a card's numbers.
        seeds=sorted(samples);first={s:samples[s] for s in seeds[:a.screen]}
        results,facts=play(item,first)
        wins=[sum(results[arm].values()) for arm in ('now','wait')];sizes=[len(results[arm]) for arm in ('now','wait')]
        one_sided=all(w==0 for w in wins) or all(n and w==n for w,n in zip(wins,sizes))
        if not one_sided and len(seeds)>a.screen:
            more,more_facts=play(item,{s:samples[s] for s in seeds[a.screen:]})
            for arm in ('now','wait'):results[arm].update(more[arm]);facts[arm].update(more_facts[arm])
        common=sorted(set(results['now'])&set(results['wait']));row=dict(worlds=len(common),screened_out=bool(one_sided))
        for arm in ('now','wait'):
            row[arm]=dict(wins=sum(results[arm][s] for s in common),**{k:sum(facts[arm][s][k] for s in common) for k in ('used_passive','used_answer','kept','enemy_acted')})
        row['wait_only']=sum(results['wait'][s] and not results['now'][s] for s in common)
        row['now_only']=sum(results['now'][s] and not results['wait'][s] for s in common)
        return row

    items=collect(a.positions,a.seed);rows=[]
    meta=K.meta(tool='hold_probe',protocol='hold-probe-v1',worlds=a.worlds,seed=a.seed,skip=sorted(skip),started=now())
    for n,item in enumerate(items):
        if a.hours and not in_window(a.hours):print('stopping: outside the daily window',flush=True);break
        if (Path(a.run)/'hold_probe'/'stop.request').exists():print('stopping: stop.request',flush=True);break
        row={k:v for k,v in item.items() if k!='position'};row.update(measure(item,a.seed*1000+n*a.worlds));rows.append(row)
        print(n,row['base'],row['zone'],'round',row['round'],row['hp'],{arm:row[arm]['wins'] for arm in ('now','wait')},'of',row['worlds'],f'{time.time()-started:.0f}s',flush=True)
        Path(a.out).write_text(json.dumps(dict(meta=meta,rows=rows),ensure_ascii=False,indent=1),encoding='utf-8')
    Path(a.out).write_text(json.dumps(dict(meta=dict(meta,finished=now()),rows=rows),ensure_ascii=False,indent=1),encoding='utf-8')
    print('round done',len(rows),'positions',f'{time.time()-started:.0f}s',flush=True)


# ---------------------------------------------------------------- aggregation and the table
def aggregate(folder):
    """Per card over every finished round: positions, worlds, win rates, the paired difference with its 99% interval
    (the position is the unit) and the decision."""
    cards={}
    for path in sorted((folder/'rounds').glob('round-*.json')):
        try:data=read(path)
        except (OSError,ValueError):continue
        for row in data.get('rows',[]):
            # Too few paired worlds (the screen dropped the position), or one-sided at full size (rows from before the screen).
            if row['worlds']<MIN_PAIR or (row['now']['wins']==row['wait']['wins'] and row['now']['wins'] in (0,row['worlds'])):continue
            c=cards.setdefault(row['base'],dict(positions=0,worlds=0,now=0,wait=0,wait_only=0,now_only=0,diffs=[],used_passive=0,used_answer=0,kept=0,enemy_acted=0,zones=Counter()))
            c['positions']+=1;c['worlds']+=row['worlds'];c['now']+=row['now']['wins'];c['wait']+=row['wait']['wins']
            c['wait_only']+=row['wait_only'];c['now_only']+=row['now_only'];c['diffs'].append((row['wait']['wins']-row['now']['wins'])/row['worlds'])
            for key in ('used_answer','kept','enemy_acted'):c[key]+=row['wait'][key]
            c['used_passive']+=row['now']['used_passive'];c['zones'][row.get('zone','hand')]+=1
    out={}
    for base,c in sorted(cards.items()):
        n=c['positions'];mean=sum(c['diffs'])/n;se=statistics.stdev(c['diffs'])/math.sqrt(n) if n>1 else None
        # A 99% interval (t for n-1 degrees of freedom, roughly): the table is checked after every round and several
        # cards are measured at once, so the bar is higher than a single 95% test.
        t=2.76 if n<40 else 2.66
        lower=mean-t*se if se is not None else None;upper=mean+t*se if se is not None else None
        enough=n>=MIN_POSITIONS and c['worlds']>=MIN_WORLDS
        decision='hold' if enough and lower>0 else 'use_now' if enough and upper<0 else 'inconclusive' if n>=MAX_POSITIONS else 'measuring'
        out[base]=dict(positions=n,worlds=c['worlds'],now_rate=round(c['now']/c['worlds'],4),wait_rate=round(c['wait']/c['worlds'],4),
                       difference=round(mean,4),lower99=None if lower is None else round(lower,4),upper99=None if upper is None else round(upper,4),
                       wait_only=c['wait_only'],now_only=c['now_only'],now_used_in_passive_window=round(c['used_passive']/c['worlds'],3),
                       wait_used_as_answer=round(c['used_answer']/c['worlds'],3),wait_kept=round(c['kept']/c['worlds'],3),
                       enemy_acted=round(c['enemy_acted']/c['worlds'],3),zones=dict(c['zones']),decision=decision)
    return out


def record(run,base,entry,table):
    """focus.json (version, notice) and HISTORY.md for a card entering the hold table."""
    sys.path.insert(0,str(PROTO))
    from cards import NAMES
    focus_path=PROTO/'ai_lab/reporting/focus.json';focus=read(focus_path);update=read(run/'status.json')['updates'];name=NAMES.get(base,base)
    text=(f'{entry["positions"]} 個局面、{entry["worlds"]} 個成對世界：等到對方有動作才用 {entry["wait_rate"]:.1%}，現在就用 {entry["now_rate"]:.1%}'
          f'（差 {entry["difference"]*100:+.1f} 個百分點，99% 區間 {entry["lower99"]*100:+.1f}～{entry["upper99"]*100:+.1f}，以局面為單位）')
    focus.setdefault('versions',[]).append(dict(update=update,label=f'留牌實測：{name}進「先留著」名單',changes={'hold_bases':[','.join(b for b in table if b!=base) or '空',','.join(table)]}))
    focus.setdefault('notices',[]).insert(0,f'{now()[:16]}：留牌實測把{name}（{base}）加進「先留著」名單（自動記錄）。{text}。'
                                            f'之後在對方回合、對方還沒有動作的窗口，訓練會鼓勵模型不要用它（只鼓勵、不強制；對方一有動作就不管）。名單檔 hold_probe/hold_table.json，刪掉該牌即退回。')
    focus_path.write_text(json.dumps(focus,ensure_ascii=False,indent=2),encoding='utf-8')
    line=(f'- **{now()[:16]} 留牌實測：{name}（{base}）進「先留著」名單（自動記錄）**：{text}。主訓練自 u{update} 起 `hold_wait` 鼓勵對它生效'
          f'（`runs/{run.name}/hold_probe/hold_table.json`；退回：從名單刪掉）。')
    history=SIM/'HISTORY.md';body=history.read_text(encoding='utf-8');marker='\n## 3. 現況'
    if marker in body:
        head,tail=body.split(marker,1);history.write_text(head.rstrip('\n')+'\n'+line+'\n'+marker+tail,encoding='utf-8')


def watch(a):
    run=Path(a.run).resolve();folder=run/'hold_probe';(folder/'rounds').mkdir(parents=True,exist_ok=True);log=folder/'watch.log'
    table_path=folder/'hold_table.json';launch=read(run/'launch.json');python=launch['python']
    def say(text):
        with log.open('a',encoding='utf-8') as handle:handle.write(f'[{now()}] {text}\n')
    say(f'watch started: {a.workers} workers, window {a.hours}, {a.positions} positions x {a.worlds} worlds per round')
    while True:
        if (folder/'stop.request').exists():say('stop.request: leaving');return
        status=read(run/'status.json') if (run/'status.json').exists() else {}
        if not in_window(a.hours) or status.get('status')!='training':time.sleep(60);continue   # a paused main run pauses the probe too
        results=aggregate(folder);table=read(table_path).get('bases',[]) if table_path.exists() else []
        settled=sorted(set(table)|{b for b,r in results.items() if r['decision'] in ('hold','use_now','inconclusive')})
        stamp=time.strftime('%Y%m%d-%H%M%S');workers=[]
        for k in range(a.workers):
            out=folder/'rounds'/f'round-{stamp}-{k}.json';seed=int(time.time())%1_000_000*10+k+7_000_000
            command=[python,'-X','utf8',str(Path(__file__).resolve()),'round',str(out),'--run',str(run),'--positions',str(a.positions),'--worlds',str(a.worlds),
                     '--seed',str(seed),'--hours',a.hours,'--skip',','.join(settled)]
            handle=(folder/'rounds'/f'round-{stamp}-{k}.log').open('w',encoding='utf-8')
            workers.append((subprocess.Popen(command,cwd=str(SIM),stdout=handle,stderr=subprocess.STDOUT,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS),handle))
        say(f'round {stamp}: skipping {",".join(settled) or "nothing"}')
        codes=[]
        for process,handle in workers:codes.append(process.wait());handle.close()
        if any(codes):
            say(f'round {stamp} failed with exit codes {codes}: leaving it for a person to look at');(folder/'watch-error.json').write_text(json.dumps(dict(at=now(),round=stamp,codes=codes)),encoding='utf-8');return
        results=aggregate(folder);table=read(table_path).get('bases',[]) if table_path.exists() else []
        added=[b for b,r in results.items() if r['decision']=='hold' and b not in table]
        (folder/'results.json').write_text(json.dumps(dict(updated=now(),protocol='hold-probe-v1',thresholds=dict(min_positions=MIN_POSITIONS,min_worlds=MIN_WORLDS,max_positions=MAX_POSITIONS),
                                                         table=sorted(set(table)|set(added)),cards=results),ensure_ascii=False,indent=1),encoding='utf-8')
        say('results: '+', '.join(f'{b} {r["positions"]}p {r["difference"]*100:+.1f} [{r["decision"]}]' for b,r in results.items()))
        for base in added:
            table=sorted(set(table)|{base})
            table_path.write_text(json.dumps(dict(bases=table,updated=now(),evidence={b:results[b] for b in table if b in results}),ensure_ascii=False,indent=1),encoding='utf-8')
            say(f'hold table: {base} added -> {",".join(table)}')
            if not a.no_record:
                try:record(run,base,results[base],table)
                except Exception as exc:say('recording failed: '+repr(exc))
        time.sleep(5)


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('round');r.add_argument('out');r.add_argument('--run',default=str(RUN));r.add_argument('--positions',type=int,default=12)
    r.add_argument('--worlds',type=int,default=32);r.add_argument('--seed',type=int,default=7_100_000);r.add_argument('--skip',default='')
    # 2026-11-17: the first round spent 26 minutes on 60 self-play games for 10 positions (three cards fill the round);
    # six per card and at most 40 games keep most of a round on measuring.
    r.add_argument('--per-base',type=int,default=6,help='Positions of one card per round');r.add_argument('--max-games',type=int,default=40)
    r.add_argument('--hours',default='',help='Stop between positions outside this daily window, e.g. 2-18')
    r.add_argument('--screen',type=int,default=8,help='Worlds played first; a position both lines always lose or always win there is dropped')
    w=sub.add_parser('watch');w.add_argument('--run',default=str(RUN));w.add_argument('--workers',type=int,default=2);w.add_argument('--hours',default='2-18')
    w.add_argument('--positions',type=int,default=12);w.add_argument('--worlds',type=int,default=32)
    w.add_argument('--no-record',action='store_true',help='Test runs: update the table but write no focus.json / HISTORY.md entry')
    s=sub.add_parser('summary');s.add_argument('--run',default=str(RUN))
    a=p.parse_args()
    if a.command=='round':measure_round(a)
    elif a.command=='watch':watch(a)
    else:print(json.dumps(aggregate(Path(a.run).resolve()/'hold_probe'),ensure_ascii=False,indent=1))


if __name__=='__main__':main()
