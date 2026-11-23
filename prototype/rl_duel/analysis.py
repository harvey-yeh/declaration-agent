"""Evidence-based cycle reports and bounded training adjustments; no rule edits."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics

from .checkpoint import write_json

DEFAULT_MIX={'self':.5,'teacher':.25,'historical':.25,'baseline':0.}


def read_json(path,default=None):
    path=Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def configuration(settings,progress):
    saved=progress.get('training_hyperparameters',{})
    result=dict(learning_rate=saved.get('learning_rate',settings.get('learning_rate') or 3e-4),
                entropy_coefficient=saved.get('entropy_coefficient',settings.get('entropy_coefficient') or .01),
                opponent_weights=saved.get('opponent_weights',dict(DEFAULT_MIX)))
    validate_configuration(result)
    return result


def validate_configuration(config):
    if set(config)!={'learning_rate','entropy_coefficient','opponent_weights'}:raise ValueError('Unexpected automatic tuning field')
    if not 5e-5<=config['learning_rate']<=5e-4:raise ValueError('Learning rate outside automatic bounds')
    if not .003<=config['entropy_coefficient']<=.03:raise ValueError('Entropy coefficient outside automatic bounds')
    weights=config['opponent_weights']
    if set(weights)!=set(DEFAULT_MIX) or any(not math.isfinite(v) or v<0 for v in weights.values()):raise ValueError('Invalid opponent weights')
    if abs(sum(weights.values())-1)>1e-6 or weights['self']<.25 or weights['baseline']>.3:raise ValueError('Opponent mix outside automatic bounds')


def metrics_between(run,start,end):
    records={}
    path=Path(run)/'metrics.jsonl'
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            item=json.loads(line)
            if start<item['update']<=end:records[item['update']]=item
    return [records[k] for k in sorted(records)]


def classify_validations(run,records):
    """Distinguish cooperative cancellation from genuine errors, including old logs."""
    saved={}
    for path in Path(run).glob('validation-*.json'):
        if path.name.endswith('-progress.json'):continue
        item=read_json(path)
        if 'games' in item:saved[(item['update'],item.get('seed_start'),item.get('weight_hash'))]=item
    result=[]
    for original in records:
        item=dict(original);source=saved.get((item['update'],item.get('seed_start'),item.get('weight_hash')))
        if source is not None:
            errors=[g.get('error') for g in source['games']]
            item['interrupted']=bool(item.get('interrupted')) or 'stop_requested' in errors
            item['quality_errors']=sum(bool(error) and error!='stop_requested' for error in errors)
        result.append(item)
    return result


def trace_selection(run,start,end):
    run=Path(run).resolve();groups=defaultdict(list);selected=[];ignored=0
    for path in sorted((run/'games').rglob('u*-s*.json.gz')):
        update=int(path.name.split('-')[0][1:])
        if start<update<=end:groups[update].append(path)
    for record in metrics_between(run,start,end):
        candidates=groups.get(record['update'],[])
        if 'game_traces' in record:
            paths=[(run/name).resolve() for name in record['game_traces']]
            for path in paths:path.relative_to(run)
        elif candidates:
            # Legacy retries use a later numbered session and fresh seeds.
            session=lambda path:int(path.parent.name.removeprefix('session-'))
            newest=max(session(path) for path in candidates)
            paths=[path for path in candidates if session(path)==newest]
        else:paths=[]
        selected.extend(paths);ignored+=len(set(candidates)-set(paths))
    return selected,ignored


def inspect_trace(path):
    """Replay only synthetic training commands, using each actor's public view."""
    from engine import Game
    from combo_book import action_token
    with gzip.open(path,'rt',encoding='utf-8') as handle:record=json.load(handle)
    result=record['result'];g=Game(result['seed']);g.add_player('A','rl-simulation-a');g.add_player('B','rl-simulation-b')
    g.players[result['learner_seat']]['hp']=result['start_hp'];g.players[1-result['learner_seat']]['hp']=10
    if 'initial_state' in record:
        from replay_journal import restore_state
        g=restore_state(record['initial_state'])
    turns=defaultdict(lambda:dict(steps=[],paid_cards=0));current=None;start_hp=None
    windows=[]
    def finish_window():
        if current is not None:
            entry=turns[current];actor=current[1]
            entry['enemy_damage']=max(0,start_hp[1-actor]-g.players[1-actor]['hp'])
            entry['own_hp_spent_net']=max(0,start_hp[actor]-g.players[actor]['hp'])
            windows.append(entry)
    rejected=False
    for command in record['commands']:
        key=(g.round,g.turn)
        if key!=current:
            finish_window();current=key;start_hp=[p['hp'] for p in g.players]
        kind=command['type']
        if kind=='timer':
            if not g.stack or g.stack[-1]['id']!=command['frame']:raise ValueError('Replay frame mismatch: '+path.name)
            g.timer(g.stack[-1]['deadline']+.001)
        elif kind=='action':
            actor=command['actor'];view=g.snapshot(actor);action=command['action'];token=action_token(view,action)
            # Observe each actor's own plays, including reactions. No hidden cards.
            if actor==g.turn:
                turns[current]['paid_cards']+=len(action.get('cost',[]))
                if token.get('base'):turns[current]['steps'].append(token)
            g.transact(actor,action)
        elif kind=='rejected':rejected=True;break
        elif kind=='guess_rejected':continue  # refused blind guess; the game state did not change
        elif kind!='pass':raise ValueError('Unknown replay command: '+str(kind))
    finish_window()
    if g.winner!=result['winner'] or [p['hp'] for p in g.players]!=result['hp']:raise ValueError('Replay result mismatch: '+path.name)
    # Any rejected/truncated trace remains diagnostic, never successful combo evidence.
    valid=not result.get('unfinished') and not result.get('error') and not rejected
    return dict(result=result,verified=True,eligible=valid,turns=windows)


def replay_summary(run,start,end):
    groups={};modes=defaultdict(lambda:dict(games=0,wins=0,errors=0,unfinished=0))
    paths,ignored=trace_selection(run,start,end)
    summary=dict(games=0,verified=0,errors=[],spending_turns=0,spending_without_damage=0,review_examples=[],ignored_superseded_traces=ignored)
    for path in paths:
        summary['games']+=1
        try:item=inspect_trace(path)
        except Exception as exc:
            summary['errors'].append(dict(path=str(path.relative_to(run)),reason=type(exc).__name__+': '+str(exc)));continue
        summary['verified']+=1;result=item['result'];mode=modes[result['mode']]
        mode['games']+=1;mode['wins']+=int(bool(result['learner_win']));mode['errors']+=int(bool(result.get('error')));mode['unfinished']+=int(bool(result['unfinished']))
        if not item['eligible']:continue
        for turn in item['turns']:
            spent=turn['paid_cards']>0
            summary['spending_turns']+=spent
            if spent and not turn['enemy_damage']:
                summary['spending_without_damage']+=1
                if len(summary['review_examples'])<12:summary['review_examples'].append(dict(path=str(path.relative_to(run)),**turn))
            steps=turn['steps']
            if len(steps)<2 or not any(s['type']=='play' for s in steps):continue
            # Cap to short concrete lines rather than an unbounded whole-game script.
            for offset in range(len(steps)-1):
                line=steps[offset:offset+6];encoded=json.dumps(line,sort_keys=True,ensure_ascii=False)
                key=hashlib.sha256(encoded.encode()).hexdigest()
                group=groups.setdefault(key,dict(fingerprint=key,steps=line,occurrences=0,damage_turns=0,paths=[]))
                group['occurrences']+=1;group['damage_turns']+=int(turn['enemy_damage']>0)
                if len(group['paths'])<3:group['paths'].append(str(path.relative_to(run)))
    summary['by_mode']=dict(modes);summary['combinations']=len(groups)
    summary['combination_entries']=sorted(groups.values(),key=lambda r:(-r['occurrences'],-r['damage_turns'],r['fingerprint']))
    summary['review_is_not_automatic_misplay_verdict']=True
    return summary


def propose(config,metrics,replays,validations):
    """One small change per cycle. Never tunes on sealed holdout results."""
    next_config=json.loads(json.dumps(config));changes=[]
    if len(metrics)<5:return next_config,changes,'樣本批次不足五批，先維持設定。'
    median=lambda key:statistics.median(row['metrics'].get(key,0) for row in metrics)
    kl=median('approx_kl');clipping=median('clip_fraction')
    if kl>.025 or clipping>.25:
        before=config['learning_rate'];after=max(5e-5,round(before*.7,10))
        if before!=after:
            next_config['learning_rate']=after;changes.append(dict(field='learning_rate',before=before,after=after,reason='KL 或裁剪比例偏高，縮小下一批更新幅度。'))
    elif kl<.003 and clipping<.03 and config['learning_rate']<3e-4:
        before=config['learning_rate'];after=min(3e-4,round(before*1.1,10));next_config['learning_rate']=after
        changes.append(dict(field='learning_rate',before=before,after=after,reason='多批更新幅度偏小，有限度恢復學習率。'))
    if not changes:
        recent=[r for r in validations if r.get('formal_budget') and not r.get('interrupted') and not r['summary']['errors'] and not r['summary']['unfinished']][-2:]
        weights=next_config['opponent_weights']
        if len(recent)==2 and recent[0]['hp']==recent[1]['hp'] and recent[0].get('baseline_adapter_version',1)==recent[1].get('baseline_adapter_version',1) and max(r['summary']['win_rate'] for r in recent)<.5 and weights['baseline']<.2:
            before=dict(weights);delta=min(.1,.2-weights['baseline'],weights['self']-.25)
            if delta>0:
                weights['self']-=delta;weights['baseline']+=delta
                changes.append(dict(field='opponent_weights',before=before,after=dict(weights),reason='兩次同血量開發驗證未達五成，增加完整預算舊地獄訓練對手；使用全新訓練種子。'))
        else:
            weak=[(r['wins']/r['games'],mode) for mode,r in replays['by_mode'].items() if mode in ('teacher','historical') and r['games']>=12 and not r['errors'] and not r['unfinished'] and r['wins']/r['games']<.35]
            if weak:
                rate,mode=min(weak);delta=min(.05,.5-weights[mode],weights['self']-.25)
                if delta>0:
                    before=dict(weights);weights['self']-=delta;weights[mode]+=delta
                    changes.append(dict(field='opponent_weights',before=before,after=dict(weights),reason=f'該批對 {mode} 至少十二場勝率低於 35%，增加少量此類新對局。'))
    validate_configuration(next_config)
    return next_config,changes,'已產生受限調整，棋力改善待下一批新驗證。' if changes else '目前證據不支持調整，維持設定並收集新對局。'


def build_report(run,start,end,config,outcome='complete',previous=None):
    run=Path(run).resolve();progress=read_json(run/'status.json',{});metrics=metrics_between(run,start,end)
    replays=replay_summary(run,start,end);values=[v for row in metrics for v in row['metrics'].values() if isinstance(v,(int,float))]
    nonfinite=not all(math.isfinite(v) for v in values)
    training_errors=sum(row['summary'].get('errors',0) for row in metrics)
    classified=classify_validations(run,progress.get('validations',[]))
    validations=[r for r in classified if start<r['update']<=end]
    eval_errors=sum(r.get('quality_errors',r['summary']['errors']) for r in validations)
    problems=[]
    if nonfinite:problems.append('訓練數值不是有限值')
    if training_errors:problems.append('訓練對局有錯誤')
    if eval_errors:problems.append('獨立驗證對局有錯誤')
    if replays['errors']:problems.append('牌譜重播不一致')
    expected=sum(row['summary']['games'] for row in metrics)
    if replays['games']!=expected:problems.append('訓練對局檔案數與批次紀錄不符')
    if len(metrics)!=end-start:problems.append('缺少 PPO 批次紀錄')
    next_config,changes,conclusion=propose(config,metrics,replays,classified)
    if problems or outcome!='complete':next_config=dict(config);changes=[];conclusion='停止自動調整，保留模型與診斷供檢查。'
    mean_metrics={}
    invalid_metrics=[]
    for row in metrics:
        for key,value in row['metrics'].items():
            if isinstance(value,(int,float)) and not math.isfinite(value):invalid_metrics.append(dict(update=row['update'],metric=key,value=repr(value)))
    for key in ('approx_kl','clip_fraction','entropy','value_loss','gradient_norm','collection_seconds','update_seconds','imitation_loss','imitation_weight','demonstration_samples'):
        finite=[row['metrics'][key] for row in metrics if key in row['metrics'] and math.isfinite(row['metrics'][key])]
        if finite:mean_metrics[key]=statistics.mean(finite)
    comparison=dict(verdict='證據不足',previous_cycle=None if previous is None else previous.get('cycle'),reason='需要同血量的新獨立驗證；混合訓練勝率不能代替。')
    current=validations[-1] if validations else None
    older=previous.get('validations',[])[-1] if previous and previous.get('validations') else None
    if current and older and current['hp']==older['hp'] and current.get('baseline_adapter_version',1)==older.get('baseline_adapter_version',1) and all(not r.get('interrupted') and not r['summary']['errors'] and not r['summary']['unfinished'] for r in (current,older)):
        difference=current['summary']['win_rate']-older['summary']['win_rate']
        comparison.update(win_rate_change=difference,verdict='觀察到上升' if difference>0 else '觀察到下降' if difference<0 else '觀察值持平',reason='使用不同新種子，單輪差異不是調整的因果證據。')
    return dict(created=datetime.now(timezone.utc).isoformat(),run=str(run),start_update=start,end_update=end,outcome=outcome,
                hp=progress.get('current_hp'),certified=progress.get('certified',False),configuration=config,next_configuration=next_config,
                changes=changes,conclusion=conclusion,problems=problems,metrics=mean_metrics,invalid_metrics=invalid_metrics,updates=len(metrics),
                games=expected,samples=sum(r['metrics']['samples'] for r in metrics),replays=replays,validations=validations,
                training_protocol=progress.get('training_protocol',dict(version=1,gae_clock='engine',gamma=.999,gae_lambda=.95)),
                collection_protocol=progress.get('collection_protocol'),
                human_learning=progress.get('human_learning'),
                improvement_assessment=comparison,can_continue=outcome=='complete' and not problems and not progress.get('certified',False),
                holdout_used_for_tuning=False,production_changed=False)


def markdown(report):
    lines=[f'# 自動訓練分析：第 {report.get("cycle","導入")} 輪','',
           f'流程結果：{report["outcome"]}。',
           f'PPO 更新：{report["start_update"]} → {report["end_update"]}；目前 {report["hp"]} 血。',
           f'本輪 {report["games"]} 場、{report["samples"]:,} 筆樣本；牌譜重播 {report["replays"]["verified"]}/{report["replays"]["games"]}。','',
           f'結論：{report["conclusion"]}',f'上輪調整結果：{report["improvement_assessment"]["verdict"]}。{report["improvement_assessment"]["reason"]}',
           f'信用分配配方：{report.get("training_protocol")}；收集設定：{report.get("collection_protocol")}。','',
           '## 獨立驗證','']
    for item in report['validations']:
        s=item['summary']
        if item.get('interrupted'):
            lines.append(f'- 更新 {item["update"]}／{item["hp"]} 血：使用者中止驗證；未完成 {s["unfinished"]}，真正錯誤 {item.get("quality_errors",s["errors"])}，不計完整勝率或通過門檻。')
        else:lines.append(f'- 更新 {item["update"]}／{item["hp"]} 血：{s["wins"]}/{s["games"]} 勝（{s["win_rate"]:.1%}）；未完成 {s["unfinished"]}，錯誤 {s["errors"]}；95% Wilson {s["wilson95"][0]:.1%}～{s["wilson95"][1]:.1%}。')
    if not report['validations']:lines.append('本輪沒有新增獨立驗證，不推論棋力變化。')
    lines+=['','## 訓練診斷','','| 指標 | 平均值 |','| --- | ---: |']
    lines.extend(f'| {key} | {value:.6g} |' for key,value in report['metrics'].items())
    human=report.get('human_learning')
    if human:
        lines+=['',f'人類牌譜課程階段：{human["stage"]}（0 近勝、1 中盤、2 前段）；中盤接手比例 {human["start_ratio"]:.0%}。',
                f'模仿初始權重 {human["bc_weight"]}，於 {human["bc_decay_updates"]} 次更新內降至零；資料集指紋 {human["manifest_hash"]}。',
                f'最近中盤訓練結果：{human.get("last_summary")}。這些接手局不計入標準開局勝率，也不推進讓血級別。']
    lines+=['','## 下一輪調整','']
    for change in report['changes']:lines.append(f'- `{change["field"]}`：`{change["before"]}` → `{change["after"]}`。{change["reason"]}')
    if not report['changes']:lines.append('維持目前參數。')
    lines+=['','## 組合與資源運用','',f'整理 {report["replays"]["combinations"]} 種操作片段。付手牌代價的回合 {report["replays"]["spending_turns"]} 次，其中 {report["replays"]["spending_without_damage"]} 次沒有讓對手淨扣血；這是複盤線索，也可能是有效鋪場，不能直接判作失誤。','']
    for entry in report['replays']['combination_entries'][:8]:
        text=' → '.join((step.get('base','')+' '+step['type']+('／'+step['mode'] if step.get('mode') else '')) for step in entry['steps'])
        lines.append(f'- {text}：出現 {entry["occurrences"]} 次，其中 {entry["damage_turns"]} 次所在回合有淨扣血。')
    lines+=['','完整片段、來源對局及資源檢查範例見同輪 `report.json`。片段出現在勝局或扣血回合不代表必勝，不直接覆寫策略。','',
            '## 品質與限制','']
    if report['replays'].get('ignored_superseded_traces'):lines.append(f'另保留 {report["replays"]["ignored_superseded_traces"]} 筆中斷後重試前的紀錄，未重複算入已提交批次。')
    lines.extend('- '+problem for problem in report['problems'])
    if not report['problems']:lines.append('本輪資料品質檢查通過。')
    lines+=['','不修改遊戲規則、不降低舊地獄預算、不修改讓血階梯門檻、不把最終封存驗收用於調參，也不自動部署。','']
    return '\n'.join(lines)


def write_report(folder,report):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);write_json(folder/'report.json',report)
    temp=folder/'report.md.tmp';temp.write_text(markdown(report),encoding='utf-8');temp.replace(folder/'report.md')
