"""Read-only training observer; publishes one self-contained report outside prototype."""
import argparse
import copy
from datetime import datetime,timezone,timedelta
import hashlib
import html
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from rl_duel.locking import RunLock
from tools.learning_report_section import collect_learning_reports,render_learning_reports

NAME='宣戰訓練報告.html'
TZ=timezone(timedelta(hours=8))
# 2026-11-13 (user): the report shows only what the continuously trained model produces; one-off work (loss
# attribution batches, isolated A/B pilots, engineering rehearsals, one-time benchmarks) stays out of it.
CONTINUOUS_ONLY=True
# 2026-11-27 (user): formal evaluations and the Hell training games play the shipped Hell network (recipe eval_opponent / hell_net).
HELL_NAME='現在的地獄（u11712）'
PHASES={'paused_for_rules_repair':'規則介接修復中（已安全存檔）','paused_by_user':'已依使用者要求暫停','scheduled_pause':'依排程暫停','collecting':'收集新訓練對局','training':'訓練中','human_pretraining':'人類牌譜預訓練',
        'stopped':'已停止','error':'發生錯誤','needs_review':'等待故障修復','starting':'啟動中',
        'analyzing':'分析與撰寫報告','watching':'正常監控','awaiting_agent':'等待 AI 修復',
        'needs_user':'需要使用者提供資訊','batch_complete_target_not_met':'本批完成，目標尚未達成',
        'passed_not_deployed':'驗收通過，尚未部署','between_cycles':'準備下一輪','rules_updated':'已切換到最新規則',
        'distilling':'把舊模型的打法蒸餾到新網路','reference_evaluation':'舊模型用同樣種子對照','between_rounds':'準備下一個大輪次',
        'resuming':'恢復執行','cycle_limit_reached':'已達設定輪數','feedback':'固定量尺與輸局分析'}


def read(path,default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def busy(path):
    if not path.exists():return False
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def atomic(path,text):
    if path.suffix.lower()=='.html':text=text.replace('><','>\n<')
    temp=path.with_name('.'+path.name+'.'+str(os.getpid())+'.tmp')
    try:
        temp.write_text(text,encoding='utf-8')
        for attempt in range(6):
            try:temp.replace(path);break
            except PermissionError:
                if attempt==5:raise
                time.sleep(.1)
    finally:temp.unlink(missing_ok=True)


def result_record(entry):
    entry=dict(entry);games=entry.pop('games',None)
    if games is not None:
        errors=[g.get('error') for g in games]
        entry['interrupted']=bool(entry.get('interrupted')) or 'stop_requested' in errors
        entry['quality_errors']=sum(bool(error) and error!='stop_requested' for error in errors)
    return entry


def collect(root=ROOT):
    root=Path(root).resolve();pointer=read(root/'ai_lab/neural/latest-run.json')
    if not pointer:raise ValueError('尚無訓練實驗')
    run=Path(pointer['directory']).resolve();run.relative_to(root/'ai_lab/neural')
    status=read(run/'status.json');auto=run/'automation'
    state=read(auto/'state.json',{});guardian=read(auto/'guardian/state.json',{})
    validation={}
    for entry in status.get('validations',[]):validation[(entry['update'],entry.get('seed_start'))]=entry
    for path in sorted(run.glob('validation-*.json')):
        if not re.fullmatch(r'validation-\d+',path.stem):continue
        entry=result_record(read(path))
        validation[(entry['update'],entry.get('seed_start'))]=entry
    entries=sorted(validation.values(),key=lambda r:(r['update'],r.get('seed_start',0)))
    holdouts=[result_record(read(path)) for path in sorted(run.glob('holdout-*.json')) if re.fullmatch(r'holdout-\d+',path.stem)]
    phase=status.get('status','unknown');progress=None
    progress_name=f'update-{status["updates"]+1:06d}' if phase=='collecting' else phase if phase.startswith(('validation-','holdout-')) else None
    if progress_name:
        path=run/(progress_name+'-progress.json');session=run/f'settings-session-{status.get("session_id",0)}.json'
        # A retried batch may still have the previous session's progress file.
        if path.exists() and (not session.exists() or path.stat().st_mtime_ns>=session.stat().st_mtime_ns):progress=read(path)
    latest=read(auto/'latest.json',{});report={}
    if latest.get('report'):
        path=Path(latest['report']).resolve();path.relative_to(run);report=read(path,{})
    incidents=[]
    for path in (auto/'interventions').glob('*/incident.json'):
        event=read(path);resolution=read(path.parent/'resolution.json')
        incidents.append(dict(id=event['id'],created=event['created'],resolved=bool(resolution),
                              evidence=read(path.parent/'repair-evidence.json',{}),path=path))
    incidents.sort(key=lambda e:e['created'],reverse=True)
    return dict(root=root,run=run,status=status,automation=state,guardian=guardian,validations=entries,
                progress=progress,report=report,latest=latest,incidents=incidents,holdouts=holdouts,
                training_running=busy(run/'run.lock'),controller_running=busy(auto/'runner.lock'))


def ladder(root):
    target=read(Path(root)/'ai_lab/target.json',{})
    return ' → '.join(str(hp) for hp in target.get('curriculum_hp',[]))


def consecutive(root):
    return read(Path(root)/'ai_lab/target.json',{}).get('curriculum_consecutive_passes',1)


def e(value):return html.escape(str(value),quote=True)
def percent(value):return f'{value:.1%}'
def phase_name(value):return '獨立驗證進行中' if str(value).startswith(('validation-','holdout-')) else PHASES.get(value,value)


def render(data):
    s=data['status'];workspace=data['root'].parent;run=data['run'];validations=data['validations']
    def link(path,label):
        path=Path(path).resolve()
        try:relative=path.relative_to(workspace)
        except ValueError:return e(label)
        return f'<a href="{quote(relative.as_posix())}">{e(label)}</a>'
    def summary(row):
        q=row['summary'];return f'{q["wins"]}/{q["games"]} 勝（{percent(q["win_rate"])}），錯誤 {q["errors"]}、未完成 {q["unfinished"]}'
    complete=[v for v in validations if v.get('formal_budget') and not v.get('interrupted') and
              not v['summary']['errors'] and not v['summary']['unfinished'] and v['summary']['games']>=48]
    recent=complete[-1] if complete else None
    heading='目標已通過驗收' if s.get('certified') else '目標尚未達成'
    items=[f'<h1>宣戰訓練報告</h1><p class="muted">最後同步：{datetime.now(TZ):%Y-%m-%d %H:%M:%S}（台灣時間）｜每 5 秒檢查新結果；本頁每 15 秒重新載入。</p>',
           f'<div class="banner">{heading}：新版 5 血對舊地獄 10 血，獨立勝率至少 80%。</div>',
           '<div class="cards">',f'<div><span>目前階段</span><strong>{e(phase_name(s.get("status")))}</strong></div>',
           f'<div><span>已完成 PPO 更新</span><strong>{s["updates"]}</strong></div>',
           f'<div><span>目前讓血級別</span><strong>{s["current_hp"]} 血 → 對手 10 血</strong></div>',
           f'<div><span>最近完整獨立勝率</span><strong>{percent(recent["summary"]["win_rate"]) if recent else "尚無完整結果"}</strong></div></div>',
           f'<p>訓練程序：{"執行中" if data["training_running"] else "未執行"}；自動流程：{"執行中" if data["controller_running"] else "未執行"}；錯誤介入：{e(phase_name(data["guardian"].get("status","未啟用")))}。</p>',
           '<h2>正式驗證結果</h2>']
    if recent:
        q=recent['summary'];ci=q.get('wilson95')
        items+=[f'<p>更新 <b>{recent["update"]}</b>，{recent["hp"]} 血：<b>{summary(recent)}</b>。'+
                (f'95% 信賴區間 {percent(ci[0])}～{percent(ci[1])}。' if ci else '')+'</p>']
        if not s.get('certified'):items+=['<p>以上結果尚不能證明達到目標。中盤接手與混合訓練勝率不算正式驗證。</p>']
    items+=[f'<p>晉級順序 {ladder(data["root"])} 血；每級至少 48 局、80% 勝率且零錯誤／未完成；最終另以封存 80 局至少 64 勝驗收。正式驗證採標準開局、交換先後手及完整搜尋預算。</p>',
            '<table><thead><tr><th>更新</th><th>己方血量</th><th>勝／局</th><th>勝率</th><th>錯誤／未完成</th><th>介接版本</th><th>結果性質</th></tr></thead><tbody>']
    for v in reversed(validations[-12:]):
        q=v['summary'];kind='中止，不計晉級' if v.get('interrupted') else '診斷，不計晉級' if not v.get('formal_budget') else '有錯誤或未完成，不計晉級' if q['errors'] or q['unfinished'] else '完整獨立驗證'
        items+=[f'<tr><td>{v["update"]}</td><td>{v["hp"]}</td><td>{q["wins"]}/{q["games"]}</td><td>{percent(q["win_rate"])}</td><td>{v.get("quality_errors",q["errors"])}/{q["unfinished"]}</td><td>{e(v.get("baseline_adapter_version",1))}</td><td>{kind}</td></tr>']
    items+=['</tbody></table><p class="muted">介接版本不同的勝率分開看，不直接當成同協定棋力升降。</p>']
    if data['holdouts']:
        holdout=data['holdouts'][-1]
        items+=[f'<p><b>最終封存驗收：</b>{summary(holdout)}。'+('已中止，不計驗收。' if holdout.get('interrupted') else '通過狀態以最上方驗收結果為準。')+'</p>']
    else:items+=['<p>最終封存驗收：尚無結果。</p>']
    items+=['<h2>當前進度與訓練結果</h2>']
    progress=data['progress']
    if progress:
        items+=[f'<p>{e(phase_name(s["status"]))}：已完成 <b>{progress["completed"]}/{progress["scheduled"]}</b> 局。尚未收齊的結果不作完整勝率判定。</p>']
    items+=[f'<p>累計已提交訓練 {s.get("episodes",0):,} 局，PPO 新樣本 {s.get("training_samples",0):,} 筆；已通過血量級別：{e(s.get("completed_stage_hps",[]))}。</p>']
    if s.get('last_training_summary'):items+=[f'<p>最近一批混合訓練：{summary(dict(summary=s["last_training_summary"]))}。此數字受對手與中盤起點比例影響，僅供診斷。</p>']
    human=s.get('human_learning')
    if human:
        names={0:'接近獲勝（人類剩餘操作 5 步內）',1:'中盤（6～15 步）',2:'較前段'}
        items+=[f'<p>人類牌譜課程：{e(names.get(human["stage"],human["stage"]))}；中盤接手占 {percent(human["start_ratio"])}；熱啟動{"已完成" if human.get("pretrain_completed") else "尚未完成"}。</p>']
        if human.get('last_summary'):items+=[f'<p>最近中盤接手：{summary(dict(summary=human["last_summary"]))}，僅用於中盤課程，不推進讓血級別。</p>']
    items+=['<h2>故障與修復</h2>']
    if s.get('error'):items+=[f'<p class="error">{e(s["error"])}</p>']
    for incident in data['incidents'][:4]:
        detail=incident['evidence'].get('root_cause','詳見事件紀錄')
        if 'own' in detail and ('D2' in detail or 'DQ' in detail):detail='舊地獄提出己方典籍中不存在的召喚目標；修復紀錄保留原種子重現、測試與模型保全證據。'
        items+=[f'<p><b>{"已完成修復登記" if incident["resolved"] else "待修復"}</b> · {e(incident["id"])}：{e(detail)} '+link(incident['path'],'事件')+'</p>']
    if not data['incidents']:items+=['<p>目前無故障事件。</p>']
    report=data['report']
    items+=['<h2>逐輪分析與詳細文件</h2>']
    if report:
        if data['controller_running']:items+=[f'<p class="muted">以下是已結案輪次的歷史分析。目前第 {e(data["automation"].get("cycle","?"))} 輪仍在執行，新一輪分析完成後會自動替換。</p>']
        items+=[f'<p>最近完成報告：第 {e(report.get("cycle","?"))} 輪，更新 {report.get("start_update","?")} → {report.get("end_update","?")}；{e(report.get("conclusion",""))}</p>']
        if data['latest'].get('markdown'):items+=[link(data['latest']['markdown'],'開啟該輪完整分析報告')]
        for change in report.get('changes',[]):items+=[f'<p>下輪調整：{e(change.get("field"))}，{e(change.get("before"))} → {e(change.get("after"))}。{e(change.get("reason",""))}</p>']
        if report.get('problems'):items+=[f'<p>該輪問題：{e("；".join(report["problems"]))}。歷史失敗報告保留，請同時參考上方修復狀態。</p>']
    items+=[f'<p>{link(run/"status.json","即時原始數據")} · {link(data["root"]/"docs/HUMAN_LEARNING_VALIDATION.md","人類牌譜訓練驗證")} · {link(data["root"]/"docs/INCIDENT_06FF32_REPAIR.md","最近介接修復報告")}</p>',
            f'<p class="muted">實驗：{e(run.name)}。本文件由唯讀報告程序產生；數據來自訓練、驗證及修復紀錄。</p>']
    style='body{font:16px/1.7 "Segoe UI","Microsoft JhengHei",sans-serif;margin:0;background:#f2f5f8;color:#172c39}main{max-width:1120px;margin:30px auto;padding:30px;background:white;border-radius:16px}h1{margin-top:0}h2{margin-top:30px;border-bottom:1px solid #dae3e9;padding-bottom:6px}.muted{color:#587080;font-size:14px}.banner{background:#e6f0fb;border-left:5px solid #2367a5;padding:15px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-top:22px}.cards div{background:#f0f5f7;border-radius:10px;padding:16px}.cards span,.cards strong{display:block}.cards strong{font-size:22px;margin-top:6px}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:9px;text-align:left;border-bottom:1px solid #dde5eb}th{background:#f2f6f9}a{color:#165b96}.error{color:#ae2727}@media(max-width:650px){main{margin:0;padding:16px}table{display:block;overflow:auto;white-space:nowrap}}'
    return '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="15"><title>宣戰訓練報告</title><style>'+style+'</style></head><body><main>'+''.join(items)+'</main></body></html>'


def collect_run(run):
    status=read(run/'status.json',{});settings=read(run/'settings.json',{})
    lines=(run/'metrics.jsonl').read_text(encoding='utf-8').splitlines() if (run/'metrics.jsonl').exists() else []
    metrics=[json.loads(line) for line in lines if line.strip()]
    validations=sorted((result_record(read(path)) for path in run.glob('validation-*.json') if re.fullmatch(r'validation-\d+',path.stem)),key=lambda r:r['update'])
    phase=status.get('status','unknown');progress=None
    name=f'update-{status.get("updates",0)+1:06d}' if phase=='collecting' else phase if phase.startswith('validation-') else None
    if name:progress=read(run/(name+'-progress.json'))
    return dict(run=run,status=status,settings=settings,metrics=metrics[-10:],validations=validations,progress=progress,running=busy(run/'run.lock'))


def collect_focus(root,focus):
    runs=[dict(spec,**collect_run((root/spec['directory']).resolve())) for spec in focus['runs']]
    baselines=[]
    for spec in focus.get('baselines',[]):
        rows=[result_record(read(path)) for path in (root/spec['directory']).glob('validation-*.json') if re.fullmatch(r'validation-\d+',path.stem)]
        baselines.append(dict(spec,rows=sorted((r for r in rows if r['update'] in spec['updates']),key=lambda r:r['update'])))
    pending=[]
    for item in focus.get('pending',[]):
        current=hashlib.sha256((root/item['file']).read_bytes()).hexdigest()
        pending.append(dict(item,deployed=current==item['target_hash'],proof=read(root/item['evidence'],{})))
    return dict(root=root,focus=focus,runs=runs,baselines=baselines,pending=pending)


def two_proportion_z(w1,n1,w2,n2):
    pooled=(w1+w2)/(n1+n2)
    return 0 if not n1 or not n2 or pooled in (0,1) else (w1/n1-w2/n2)/(pooled*(1-pooled)*(1/n1+1/n2))**.5


def render_focus(data):
    focus=data['focus'];workspace=data['root'].parent
    def link(path,label):
        try:return f'<a href="{quote(Path(path).resolve().relative_to(workspace).as_posix())}">{e(label)}</a>'
        except ValueError:return e(label)
    def rate(rows):
        wins=sum(r['summary']['wins'] for r in rows);games=sum(r['summary']['games'] for r in rows)
        return wins,games,(f'{wins}/{games}（{percent(wins/games)}）' if games else '尚無')
    def clock(seconds):
        minutes=round(seconds/60);return f'{minutes//60} 小時 {minutes%60} 分' if minutes>=60 else f'{minutes} 分'
    items=[f'<h1>宣戰訓練報告</h1><p class="muted">最後更新：{datetime.now(TZ):%Y-%m-%d %H:%M:%S}（台灣時間）｜每 5 秒檢查新結果；本頁每 15 秒重新載入。</p>',
           f'<div class="banner"><b>{e(focus["title"])}</b><br>{e(focus["question"])}</div>']
    for notice in focus.get('notices',[]):items+=[f'<p class="error">{e(notice)}</p>']
    items+=['<div class="cards">']
    for run in data['runs']:
        s=run['status'];planned=run['settings'].get('updates',0);done=s.get('updates',0);every=run['settings'].get('eval_every',10)
        seconds=[m['metrics']['batch_seconds'] for m in run['metrics']]
        left=[u for u in range(done+1,planned+1) if u%every==0 or u==planned]
        eta=(planned-done)*(sum(seconds)/len(seconds))+len(left)*300 if seconds and done<planned and run['running'] else 0
        state=phase_name(s.get('status','?'))+('' if run['running'] else '（程序未執行）')
        batch=f'；本批 {run["progress"]["completed"]}/{run["progress"]["scheduled"]} 局' if run['progress'] else ''
        items+=[f'<div><span>{e(run["label"])}</span><strong>{done}/{planned} 次更新</strong><span class="muted">{e(state)}{batch}'+
                (f'<br>預估剩餘約 {clock(eta)}' if eta else '')+'</span></div>']
    items+=['</div>','<h2>正式驗證：對舊地獄、10 血、每次 48 局</h2>',
            '<p>兩組使用相同的驗證種子，可直接逐列比較。每格為勝／局（勝率）。</p>',
            '<table><thead><tr><th>更新</th>'+''.join(f'<th>{e(run["label"])}</th>' for run in data['runs'])+'</tr></thead><tbody>']
    updates=sorted({v['update'] for run in data['runs'] for v in run['validations']})
    for update in updates:
        cells=[]
        for run in data['runs']:
            row=next((v for v in run['validations'] if v['update']==update),None)
            if not row:cells.append('<td>—</td>');continue
            q=row['summary'];flag='' if not (row.get('interrupted') or q['errors'] or q['unfinished']) else '（有中止／錯誤，不計）'
            cells.append(f'<td>{q["wins"]}/{q["games"]}（{percent(q["win_rate"])}）{flag}</td>')
        items+=[f'<tr><td>{update}</td>'+''.join(cells)+'</tr>']
    if not updates:items+=[f'<tr><td colspan="{len(data["runs"])+1}">第一次驗證在第 10 次更新後進行。</td></tr>']
    totals=[rate([v for v in run['validations'] if not v.get('interrupted')]) for run in data['runs']]
    items+=['<tr><th>合計</th>'+''.join(f'<th>{t[2]}</th>' for t in totals)+'</tr></tbody></table>']
    if len(totals)==2 and totals[0][1] and totals[0][1]==totals[1][1]:
        z=two_proportion_z(totals[0][0],totals[0][1],totals[1][0],totals[1][1])
        items+=[f'<p>目前差異：z = {z:+.2f}。'+('已達統計顯著（|z| ≥ 2）。' if abs(z)>=2 else '尚未達統計顯著，48 局只能分辨很大的差距，請等 3 次驗證都完成再判斷。')+'</p>']
    items+=['<h2>對照基準（原實驗）</h2><table><thead><tr><th>階段</th><th>更新</th><th>合計勝率</th></tr></thead><tbody>']
    for base in data['baselines']:
        items+=[f'<tr><td>{e(base["label"])}</td><td>{e("、".join(str(r["update"]) for r in base["rows"]))}</td><td>{rate(base["rows"])[2]}</td></tr>']
    items+=['</tbody></table>','<h2>訓練診斷（最近一次更新）</h2>',
            '<table><thead><tr><th>項目</th>'+''.join(f'<th>{e(run["label"])}</th>' for run in data['runs'])+'</tr></thead><tbody>']
    def metric(run,key,fmt):
        value=run['metrics'][-1]['metrics'].get(key) if run['metrics'] else None
        return fmt.format(value) if value is not None else '—'
    def batch(run):
        q=run['status'].get('last_training_summary');return f'{q["wins"]}/{q["games"]}' if q else '—'
    def human(run):
        h=run['status'].get('human_learning')
        if not h:return '不使用'
        if h.get('disabled'):return h['disabled']
        names={0:'接近獲勝',1:'中盤',2:'較前段'};q=h.get('last_summary')
        return f'{names.get(h["stage"],h["stage"])}階段'+(f'，最近 {q["wins"]}/{q["games"]} 勝' if q else '')
    def rules(run):
        s=run['status'];current=(s.get('rules') or {}).get('version','未記錄')
        switches=[h['label']+f'（第 {h["update"]} 次後）' for h in s.get('rules_history',[])]
        return current+('；途中切換：'+'、'.join(switches) if switches else '')
    def inheritance(run):
        inherited=run['status'].get('rules_inheritance')
        return f'跨版繼承 {inherited["label"]}' if inherited else '同版規則'
    def workers(run):
        m=run['metrics'][-1]['metrics'] if run['metrics'] else {}
        if 'workers' not in m:return '—'
        return f'{m["workers"]} 個'+(f'（CPU 上限 {m["cpu_share"]:.0%}）' if m.get('cpu_share') is not None else '')
    for label,render_cell in (('規則版本',rules),('起點權重',inheritance),('CPU 工作程序',workers),
                              ('每次更新耗時',lambda r:metric(r,'batch_seconds','{:.0f} 秒')),('混合訓練勝場（僅供診斷）',batch),
                              ('策略隨機程度 entropy',lambda r:metric(r,'entropy','{:.3f}')),('策略變化幅度 KL',lambda r:metric(r,'approx_kl','{:.4f}')),
                              ('模仿人類權重',lambda r:metric(r,'imitation_weight','{:.4f}')),('人類中盤接手',human)):
        items+=[f'<tr><td>{label}</td>'+''.join(f'<td>{e(render_cell(run))}</td>' for run in data['runs'])+'</tr>']
    items+=['</tbody></table>']
    if data['pending']:
        items+=['<h2>待套用的改進</h2>']
        for item in data['pending']:
            bench=item['proof'].get('benchmark',{})
            items+=[f'<p><b>{e(item["label"])}</b>：{"已套用" if item["deployed"] else item.get("note","已驗證，等本實驗結束後套用")}。'+
                    (f'同樣 {bench["decisions"]:,} 個決策，{bench["reference_seconds"]:.0f} 秒 → {bench["candidate_seconds"]:.0f} 秒。' if bench else '')+
                    link(data['root']/item['evidence'],'驗證紀錄')+'</p>']
    items+=['<p>'+' · '.join(link(run['run']/'status.json',f'{run["label"]} 原始數據') for run in data['runs'])+'</p>',
            '<p class="muted">本文件由唯讀報告程序產生；數據來自訓練與驗證紀錄。焦點設定：prototype/ai_lab/reporting/focus.json，刪除後恢復單一實驗報告。</p>']
    style='body{font:16px/1.7 "Segoe UI","Microsoft JhengHei",sans-serif;margin:0;background:#f2f5f8;color:#172c39}main{max-width:1120px;margin:30px auto;padding:30px;background:white;border-radius:16px}h1{margin-top:0}h2{margin-top:30px;border-bottom:1px solid #dae3e9;padding-bottom:6px}.muted{color:#587080;font-size:14px}.banner{background:#e6f0fb;border-left:5px solid #2367a5;padding:15px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin-top:22px}.cards div{background:#f0f5f7;border-radius:10px;padding:16px}.cards span,.cards strong{display:block}.cards strong{font-size:22px;margin-top:6px}table{border-collapse:collapse;width:100%;font-size:14px;margin:10px 0}th,td{padding:9px;text-align:left;border-bottom:1px solid #dde5eb}th{background:#f2f6f9}a{color:#165b96}.error{color:#ae2727;background:#fbeeee;padding:10px 14px;border-radius:8px}@media(max-width:650px){main{margin:0;padding:16px}table{display:block;overflow:auto;white-space:nowrap}}'
    return '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="15"><title>宣戰訓練報告</title><style>'+style+'</style></head><body><main>'+''.join(items)+'</main></body></html>'


def collect_rounds(root,focus):
    home=(root/focus['controller']).resolve();state=read(home/'state.json',{})
    reports=[read(path) for path in sorted((home/'rounds').glob('*/report.json'))]
    active=state.get('active') or {};folder=home/'rounds'/f'{state.get("round",0):04d}'
    plan=read(folder/'plan.json') if active else None;solo=read(folder/'solo.json') if active else None
    arms=[dict(arm,**collect_run(Path(arm['run']))) for arm in active.get('arms',[]) if Path(arm['run']).exists()]
    champion=collect_run(Path(state['champion'])) if state.get('champion') and Path(state['champion']).exists() else None
    return dict(root=root,focus=focus,home=home,state=state,reports=reports,plan=plan,solo=solo,arms=arms,champion=champion,benchmark=read(home/'benchmark.json',[]),
                running=busy(home/'controller.lock'))


def record_text(row):
    return f'{row["wins"]}/{row["games"]}（{percent(row["win_rate"])}）' if row else '—'


def round_conclusion(report):
    if report['kind']=='bootstrap':
        ref=report.get('reference') or {};own=report.get('champion_validation')
        if ref.get('summary') and own:
            p=ref.get('paired') or {}
            return (f'新網路（舊模型蒸餾後再訓練 {own["update"]} 次）在 {own["games"]} 局中贏 {own["wins"]} 局；舊模型用同樣種子贏 {ref["summary"]["wins"]} 局'
                    +(f'，成對差異 z = {p["z"]:+.2f}' if p else '')+'。之後每輪都從這個新網路出發。')
        return '新網路已建立；舊模型對照'+('失敗：'+ref['error'] if ref.get('error') else '尚無結果')+'。'
    if report['kind']=='solo':
        if report.get('problems'):return '單組訓練出錯，控制器已暫停等待修復：'+'；'.join(report['problems'])
        own=report.get('champion_validation');left=report.get('solo_left',0)
        if report.get('user'):
            more=report.get('user_left',0)
            return (f'使用者指定：目前最佳模型獨自訓練（{(report.get("change") or {}).get("detail") or "設定不變"}），沒有挑戰者比較；正式驗證 {record_text(own)}。'
                    +(f'還有 {more} 輪。' if more else '指定的單組訓練已全部完成，之後恢復挑戰者比較。'))
        return f'連續多輪沒有改動被採用，目前最佳模型獨自用全部 CPU 訓練，設定不變；正式驗證 {record_text(own)}。'+(f'還有 {left} 輪單組訓練。' if left else '之後恢復挑戰者比較。')
    change=report['change']['label'];p=report.get('paired')
    if report['decision']=='error':return f'測試「{change}」時對照組出錯，控制器已暫停等待修復：'+'；'.join(report.get('problems',[]))
    if not p:return f'挑戰者「{change}」沒有完成乾淨的驗證，視為不採用。'
    verdict='採用，之後改用新設定' if report['decision']=='adopted' else '不採用，保留原設定'
    return (f'「{change}」：挑戰者 {p["challenger_wins"]}/{p["games"]} 勝，原設定 {p["control_wins"]}/{p["games"]} 勝；'
            f'只看結果不同的局，挑戰者多贏 {p["better"]}、少贏 {p["worse"]}，z = {p["z"]:+.2f}（門檻 {p["threshold"]:+.1f}）→ {verdict}。')


# Player-tip chart: per tip, (label, total, good, bad, note); the rest of the total is neutral (not scored).
GOOD,BAD,NEUTRAL='#2a78d6','#eb6834','#c3c2b7'


def tip_parts(m):
    g=lambda key:m.get('tip_'+key,0)
    def pair(total,bad,good=None):return total,(total-bad if good is None else good),bad
    rows=[('洗腦（惑心）',*pair(g('steals'),g('steals_returned'),g('steals_kept')),f'留下（犧牲、當素材或帶著贏）加分 {g("steals_kept")} 次；還回去扣分 {g("steals_returned")} 次（其中 {g("steals_returned_unused")} 次完全沒用）'),
          ('開域時機',*pair(g('domains'),0,g('domains_on_big_summon')),f'對方召喚 9／10 時開加分 {g("domains_on_big_summon")} 次；其他時機不加不減'),
          ('二攻（黑桃五）',*pair(g('double_attacks'),g('double_attacks')-g('double_attacks_lethal')),f'當回合打死對方加分 {g("double_attacks_lethal")} 次；沒打死扣分 {g("double_attacks")-g("double_attacks_lethal")} 次'),
          ('時女（黑桃K）',*pair(g('skips'),g('skips')-g('skips_lethal')),f'對方再行動前打死加分 {g("skips_lethal")} 次；沒打死扣分 {g("skips")-g("skips_lethal")} 次'),
          ('攻守兼備',*pair(g('buffs'),g('buffs_unneeded')),f'加在已比敵方每隻都強的戰靈扣分 {g("buffs_unneeded")} 次；其他用法不加不減'),
          ('決策當下的建議',*pair(g('advice_decisions'),g('advice_ignored')),f'仍選了建議避開的選項 {g("advice_ignored")} 次（權重 {m.get("advice_weight",0)}）'),
          ('空打（一有手牌就發動）',*pair(g('turns_spending'),g('turns_spent_no_damage')),f'花了手牌卻沒造成傷害的回合扣分 {g("turns_spent_no_damage")} 個（浪費 {g("cards_spent_no_damage")} 張，扣分平均分給該回合花牌的各步）'),
          ('棄牌（依牌力表）',*pair(g('discards'),g('discards_too_strong')),f'還有更弱的牌可棄卻棄了較強的牌扣分 {g("discards_too_strong")} 次'),
          ('震盪之力',*pair(g('shakes'),g('shakes_few_targets'),g('shakes_multi_kill')),
           f'打死 2 隻以上（含 2 隻）加分 {g("shakes_multi_kill")} 次（共打死 {g("shake_kills")} 隻）；對方不到 2 隻時用扣分 {g("shakes_few_targets")} 次'),
          ('梅花六',*pair(g('club_six_summoned')+g('club_six_blocks_live'),g('club_six_summoned'),g('club_six_blocks_live')),
           f'敵方有戰靈時開禁攻加分 {g("club_six_blocks_live")} 次；召喚上場扣分 {g("club_six_summoned")} 次'),
          ('神宣／奇策封鎖',*pair(g('negations'),0,g('negations_on_hj_hq')),f'用在聖反或域加分 {g("negations_on_hj_hq")} 次；用在其他牌 {g("negations_elsewhere")} 次不加不減')]
    return rows


def tip_bar(label,total,good,bad):
    if not total:return '<span class="muted">本次沒用到</span>'
    neutral=max(0,total-good-bad);parts=[]
    for name,count,color in (('符合建議',good,GOOD),('不扣分',neutral,NEUTRAL),('違反建議',bad,BAD)):
        if count:parts.append(f'<span style="flex:{count};background:{color}" title="{e(label)}：{name} {count}/{total}（{count/total:.0%}）"></span>')
    return f'<div class="tipbar">{"".join(parts)}</div>'


def tip_trend(label,history,index):
    """Sparkline of the share that followed the tip over recent updates (梅花六: summons per update)."""
    club=label=='梅花六';points=[]
    for update,m in history:
        _,total,good,bad,_=tip_parts(m)[index]
        if club:points.append((update,float(bad)))
        elif total:points.append((update,good/total))
    if len(points)<2:return '<span class="muted">—</span>'
    width,height,pad=150,34,5;top=(max(p[1] for p in points) or 1.) if club else 1.
    x=lambda n:pad+n*(width-2*pad)/(len(points)-1);y=lambda v:height-pad-(v/top)*(height-2*pad)
    line=' '.join(f'{x(n):.1f},{y(v):.1f}' for n,(_,v) in enumerate(points));last=points[-1]
    show=(lambda v:f'{v:.0f} 次') if club else (lambda v:f'{v:.0%}')
    tip=f'{label}：第 {points[0][0]}～{last[0]} 次更新，{"每次更新召喚次數" if club else "符合建議比例"} {show(points[0][1])} → {show(last[1])}'
    return (f'<svg class="spark" width="{width}" height="{height}" role="img" aria-label="{e(tip)}"><title>{e(tip)}</title>'
            f'<line x1="{pad}" x2="{width-pad}" y1="{height-pad}" y2="{height-pad}" stroke="#c3c2b7" stroke-width="1"/>'
            f'<polyline points="{line}" fill="none" stroke="{BAD if club else GOOD}" stroke-width="2" stroke-linejoin="round"/>'
            f'<circle cx="{x(len(points)-1):.1f}" cy="{y(last[1]):.1f}" r="4" fill="{BAD if club else GOOD}" stroke="#fff" stroke-width="2"/></svg>'
            f'<span class="sparkvalue">{show(last[1])}</span>')


# tips.ITEMS key of each tip_parts row (the advice row has its own loss weight).
TIP_KEYS=['steal','domain','double_attack','skip','buff',None,'hold','discard','shake','club_six','negation']


REWARD_ONLY_KEYS=('domain','negation')


def tip_weight_cell(key,weights,tuning,fallback,rewards=None):
    """Bonus (fixed) and penalty (current, tuned) weights; the last tuning note only when it still describes the current weight."""
    if key is None:
        return f'<span class="good">糾正 {fallback.get("advice_weight",0)}</span><br><span class="muted">訓練時壓低選到違反選項的機率，不計入得分</span>'
    rewards=rewards or {};lines=[]
    if key in rewards:lines.append(f'<span class="good">加分 +{rewards[key]}</span><span class="muted">（固定）</span>')
    if key in REWARD_ONLY_KEYS:return '<br>'.join(lines or ['<span class="muted">—</span>'])+'<br><span class="muted">沒有扣分</span>'
    current=(weights or {}).get(key,fallback.get('hold_weight' if key=='hold' else 'tip_weight'))
    lines.append(f'<span class="bad">扣分 −{current}</span><span class="muted">（依歷史調整）</span>')
    decision=(tuning or {}).get(key)
    if decision and decision.get('new',decision['weight'])==current:
        arrow={'up':'↑ 上輪加重','down':'↓ 上輪降低'}.get(decision['decision'],'＝ 上輪不變')
        lines.append(f'<span class="muted" title="{e(decision["reason"])}">{arrow}：{e(decision["reason"])}</span>')
    elif decision:lines.append('<span class="muted">權重已手動重設，重新觀察 3 輪</span>')
    else:lines.append('<span class="muted">尚未判定</span>')
    return '<br>'.join(lines)


def tip_chart(metrics,weights=None,tuning=None,rewards=None):
    """Latest update as 100% bars (符合／不扣分／違反) plus the trend over the last 40 updates.
    weights / tuning: the per-item tip weights for the next round and the last round's tuning decisions."""
    latest=metrics[-1]['metrics'];history=[(row.get('update'),row['metrics']) for row in metrics[-40:]]
    items=['<h3>玩家提示獎懲</h3><p class="muted">勝負本身是贏 +1、輸 −1。下面每項在一局中每發生一次就加或扣該權重：加分固定，扣分每輪依該項歷史自動調整。</p><p class="legend">'
           f'<span><i style="background:{GOOD}"></i>符合建議（有加分條件的得分）</span><span><i style="background:{NEUTRAL}"></i>不加不減</span><span><i style="background:{BAD}"></i>違反建議（扣分）</span>'
           '<span class="muted">橫條＝最近一次更新的比例（滑鼠移上去看次數）；趨勢＝最近 40 次更新的符合比例</span></p>',
           '<table class="tips"><thead><tr><th>項目</th><th>次數</th><th>最近一次更新</th><th>趨勢</th><th>加分／扣分權重</th><th>加減分條件與本次次數</th></tr></thead><tbody>']
    for index,(label,total,good,bad,note) in enumerate(tip_parts(latest)):
        items+=[f'<tr><td>{e(label)}</td><td class="num">{total}</td><td>{tip_bar(label,total,good,bad)}</td><td>{tip_trend(label,history,index)}</td>'
                f'<td>{tip_weight_cell(TIP_KEYS[index],weights,tuning,latest,rewards)}</td><td>{e(note)}</td></tr>']
    rule=('<p class="muted">扣分調整規則：某項連續兩輪達標就降低（×0.75，最低 0.05）；同一權重下連續 3 輪沒有改善就加重（×1.5，最高 0.4）；'
          '有改善、本輪少於 20 次或剛調整過就不動。加分固定不調整。</p>')
    return items+['</tbody></table>',rule if weights else '']


def best_rate(report):
    records=[report.get('control'),report.get('challenger'),report.get('champion_validation')]
    rates=[r['wins']/r['games'] for r in records if r and r.get('games')]
    return max(rates) if rates else None


def render_rounds(data):
    state=data['state'];workspace=data['root'].parent;reports=data['reports']
    def link(path,label):
        try:return f'<a href="{quote(Path(path).resolve().relative_to(workspace).as_posix())}">{e(label)}</a>'
        except ValueError:return e(label)
    def clock(seconds):
        minutes=round(seconds/60);return f'{minutes//60} 小時 {minutes%60} 分' if minutes>=60 else f'{minutes} 分'
    champion=data['champion'];cs=champion['status'] if champion else {}
    latest=next((r for r in reversed(reports) if r.get('champion_validation')),None)
    items=[f'<h1>宣戰訓練報告</h1><p class="muted">最後更新：{datetime.now(TZ):%Y-%m-%d %H:%M:%S}（台灣時間）｜每 5 秒檢查新結果；本頁每 15 秒重新載入。</p>',
           f'<div class="banner"><b>{e(data["focus"].get("title","自動大輪次訓練"))}</b><br>'
           f'目標：新版 5 血對舊地獄 10 血，獨立勝率至少 80%（{ladder(data["root"])} 血逐級晉級，每級需連續 {consecutive(data["root"])} 次正式驗證都達 80%，最後封存 80 局驗收）。<br>'
           f'方法：每個大輪次從目前最佳模型分出一組「只改一項設定」的挑戰者，兩組用同樣的種子各訓練 {state.get("updates_per_round","?")} 次，'
           f'再用同一批新種子各打 {2*state.get("eval_seeds",48)} 局正式驗證，成對比較後勝出的一組繼續。方向由程式依數據自動決定。</div>']
    for notice in data['focus'].get('notices',[]):items+=[f'<p class="error">{e(notice)}</p>']
    status=state.get('status','未啟動')
    items+=['<div class="cards">',
            f'<div><span>目前大輪次</span><strong>第 {state.get("round",0)} 輪</strong><span class="muted">{e(phase_name(status))}{"" if data["running"] else "（控制器未執行）"}</span></div>',
            f'<div><span>目前最佳模型</span><strong>{cs.get("current_hp","—")} 血 → 對手 10 血</strong><span class="muted">累計 {cs.get("updates",0)} 次更新、{cs.get("episodes",0):,} 局</span></div>',
            f'<div><span>最佳模型最近正式驗證</span><strong>{record_text(latest["champion_validation"]) if latest else "尚無"}</strong></div>',
            f'<div><span>已完成大輪次</span><strong>{len(reports)}</strong><span class="muted">採用改動 {sum(r["decision"]=="adopted" for r in reports)} 次</span></div></div>']
    if state.get('error'):items+=[f'<p class="error">控制器錯誤：{e(state["error"])}</p>']
    items+=['<h2>本輪進行中</h2>']
    plan=data['plan']
    if plan:
        c=plan['choice'];items+=[f'<p>正在測試：<b>{e(c["label"])}</b>（{e(c.get("detail") or "")}）。理由：{e("；".join(c["reasons"]))}。</p>']
    elif data.get('solo') and data['solo'].get('user'):
        s=data['solo'];items+=[f'<p>本輪是<b>使用者指定的單組訓練</b>：只訓練目前最佳模型、不設挑戰者，設定改為 {e(s.get("change") or "不變")}；含本輪還剩 {s.get("user_left","?")} 輪。</p>']
    elif data.get('solo'):items+=['<p>本輪是<b>單組訓練</b>：連續多輪沒有改動被採用，先讓目前最佳模型用全部 CPU 訓練，設定不變，之後再恢復挑戰者比較。</p>']
    elif state.get('round')==0 and data['arms']:items+=['<p>第 0 輪：建立以「牌」為單位的新網路，先模仿舊模型的打法（蒸餾），再接著訓練。</p>']
    if data['arms']:
        items+=['<table><thead><tr><th>組別</th><th>進度</th><th>目前步驟</th><th>每次更新耗時</th><th>CPU 工作程序</th></tr></thead><tbody>']
        names=dict(control='原設定（目前最佳）',challenger='挑戰者',champion='目前最佳模型' if data.get('solo') else '新網路')
        current=plan or data.get('solo')
        target=current['target'] if current else state.get('updates_per_round',0)
        for arm in data['arms']:
            s=arm['status'];m=arm['metrics'][-1]['metrics'] if arm['metrics'] else {}
            start=current['start_update'] if current else 0;done=s.get('updates',0)-start
            batch=f'（本批 {arm["progress"]["completed"]}/{arm["progress"]["scheduled"]} 局）' if arm['progress'] else ''
            # Remaining updates plus about ten minutes for the shared validation.
            eta=(target-s.get('updates',0))*m['batch_seconds']+600 if m.get('batch_seconds') and arm['running'] else None
            seconds=f'{m["batch_seconds"]:.0f} 秒' if m.get('batch_seconds') else '—'
            items+=[f'<tr><td>{e(names.get(arm["role"],arm["role"]))}</td><td>{done}/{target-start} 次'+(f'，約剩 {clock(eta)}' if eta else '')+'</td>'
                    f'<td>{e(phase_name(s.get("status","?")))}{e(batch)}{"" if arm["running"] else "（未執行）"}</td><td>{seconds}</td><td>{m.get("workers","—")}</td></tr>']
        items+=['</tbody></table>']
    elif status not in ('training',):items+=['<p>目前沒有訓練中的組別。</p>']
    best=sorted((r for r in reports if best_rate(r) is not None),key=lambda r:(-best_rate(r),-r['round']))[:10]
    items+=[f'<h2>各大輪次結果（最好的前 10 輪）</h2><p class="muted">共 {len(reports)} 輪，依該輪正式驗證的最高勝率排序，只列前 10 輪；各組驗證種子不同，勝率只能粗略互比，同一輪內的成對比較才是採用依據。</p>'
            '<table><thead><tr><th>輪次</th><th>測試內容</th><th>原設定</th><th>挑戰者</th><th>結論</th></tr></thead><tbody>']
    for r in best:
        if r['kind']=='bootstrap':
            ref=(r.get('reference') or {}).get('summary')
            items+=[f'<tr><td>0</td><td>改用以牌為單位的網路（從舊模型蒸餾）</td><td>舊模型：{record_text(ref) if ref else "—"}</td>'
                    f'<td>新網路：{record_text(r.get("champion_validation"))}</td><td>{e(round_conclusion(r))}</td></tr>']
        elif r['kind']=='solo':
            title=f'使用者指定單組訓練<br><span class="muted">{e((r.get("change") or {}).get("detail") or "")}</span>' if r.get('user') else '單組訓練（不改設定）'
            items+=[f'<tr><td>{r["round"]}</td><td>{title}</td><td>{record_text(r.get("champion_validation"))}</td><td>—</td><td>{e(round_conclusion(r))}</td></tr>']
        else:
            items+=[f'<tr><td>{r["round"]}</td><td>{e(r["change"]["label"])}<br><span class="muted">{e(r["change"].get("detail",""))}</span></td>'
                    f'<td>{record_text(r.get("control"))}</td><td>{record_text(r.get("challenger"))}</td><td>{e(round_conclusion(r))}</td></tr>']
    if not reports:items+=['<tr><td colspan="5">第一個大輪次完成後會顯示在這裡。</td></tr>']
    items+=['</tbody></table><p class="muted">「成對比較」只看兩組在同一種子、同一先後手下結果不同的局，比直接比勝率準。z ≥ 1 就採用：沒有效果的改動仍有約 16% 機會被採用，但保留它的代價小；錯過真正有效的改動代價較大。</p>']
    items+=['<h2>固定進度量尺</h2><p>每輪結束後，目前最佳模型用<b>同一組固定種子</b>對舊地獄打 96 局（10 血對 10 血、4 秒搜尋），只用來看長期趨勢，不拿來決定採用哪個改動。</p>']
    if data['benchmark']:
        items+=['<table><thead><tr><th>累計更新</th><th>來源</th><th>規則</th><th>勝／局</th><th>95% 區間</th></tr></thead><tbody>']
        for b in data['benchmark']:
            source='過去模型補測' if b.get('kind')=='backfill' else f'第 {b.get("round")} 輪'
            items+=[f'<tr><td>{b["update"]}</td><td>{source}</td><td>{e(b.get("rules","v1.9.2"))}</td><td>{b["wins"]}/{b["games"]}（{percent(b["win_rate"])}）</td><td>{percent(b["wilson95"][0])}～{percent(b["wilson95"][1])}</td></tr>']
        items+=['</tbody></table>']
    else:items+=['<p>第一筆量尺結果會在下一輪結束後出現（同時補測幾個過去的模型）。</p>']
    analysis=next((r for r in reversed(reports) if r.get('loss_analysis')),None)
    if analysis:
        a=analysis['loss_analysis'];seats=a['by_seat']
        cards='、'.join(f'{c["card"]}（{c["damage"]}）' for c in a['damaging_cards']) or '—'
        items+=[f'<h2>輸局分析（第 {analysis["round"]} 輪目前最佳模型的正式驗證）</h2>',
                f'<p>先手 {seats["0"]["wins"]}/{seats["0"]["games"]} 勝、後手 {seats["1"]["wins"]}/{seats["1"]["games"]} 勝；'
                f'平均局長：贏 {a["turns_won"] or 0:.1f} 回合、輸 {a["turns_lost"] or 0:.1f} 回合。輸局結束時對手平均還剩 {a["opponent_hp_left_in_losses"] or 0:.1f} 血。</p>',
                f'<p>輸局中，對手造成傷害的那些回合最常出的牌（括號內為所在回合造成的總傷害）：{e(cards)}。</p>',
                f'<p>從這些輸局取出最後 3 個己方回合的局面 {a["positions"]} 個，困難局面庫目前共 {a.get("pool_positions",0)} 個；'
                '啟用「從輸局關鍵局面重新開打」時，訓練對局有一部分從這些局面接手（重新洗牌，不讀暗牌），不影響正式驗證。</p>']
    for r in reports[-1:]:
        for key,label in (('benchmark_error','量尺失敗'),('analysis_error','輸局分析失敗')):
            if r.get(key):items+=[f'<p class="error">{label}：{e(r[key])}</p>']
    items+=['<h2>下一輪優化建議</h2>']
    upcoming=reports[-1]['next'] if reports else []
    if plan and upcoming and upcoming[0]['key']==plan['choice']['key']:upcoming=upcoming[1:]
    if plan:items+=[f'<p>本輪結束後會依結果重新排序；目前的備選順序：</p>']
    for n,item in enumerate(upcoming[:3]):
        items+=[f'<p><b>{n+1}. {e(item["label"])}</b>（{e(item["change"])}）：{e("；".join(item["reasons"]))}。</p>']
    if not upcoming:items+=['<p>尚無建議。</p>']
    if reports and reports[-1].get('problems'):items+=['<p class="error">上一輪有問題，控制器已暫停：'+e('；'.join(reports[-1]['problems']))+'</p>']
    if champion:
        m=champion['metrics'][-1]['metrics'] if champion['metrics'] else {}
        recipe=state.get('recipe',{});w=recipe.get('opponent_weights',{})
        items+=['<h2>目前最佳模型的設定與診斷</h2><table><tbody>',
                f'<tr><td>網路</td><td>{e(cs.get("network",{}).get("architecture","—"))}，{cs.get("network",{}).get("parameters",0):,} 個參數</td></tr>',
                f'<tr><td>設定</td><td>學習率 {recipe.get("learning_rate")}、探索 {recipe.get("entropy_coefficient")}、每批 {recipe.get("epochs")} 遍 × {recipe.get("minibatch")} 筆、'
                f'每次更新 {recipe.get("episodes_per_update")} 局、λ {recipe.get("gae_lambda")}、UPGO {"開" if recipe.get("upgo") else "關"}、雙重裁切 {recipe.get("dual_clip")}、'
                f'訓練時舊地獄每步 {recipe.get("train_baseline_budget",4)} 秒、輸局局面開打 {recipe.get("hard_start_ratio",0):.0%}</td></tr>',
                f'<tr><td>訓練對手比例</td><td>自己 {w.get("self",0):.0%}、教師 AI {w.get("teacher",0):.0%}、過去的自己 {w.get("historical",0):.0%}、舊地獄 {w.get("baseline",0):.0%}</td></tr>',
                f'<tr><td>規則版本</td><td>{e((cs.get("rules") or {}).get("version","—"))}</td></tr>']
        for label,key,fmt in (('策略隨機程度 entropy','entropy','{:.3f}'),('策略變化幅度 KL','approx_kl','{:.4f}'),('裁切比例','clip_fraction','{:.1%}'),('每次更新耗時','batch_seconds','{:.0f} 秒')):
            items+=[f'<tr><td>{label}</td><td>{fmt.format(m[key]) if key in m else "—"}</td></tr>']
        items+=[f'<tr><td>勝負估計</td><td>誤差（均方）{m["value_loss"]:.3f}，權重 {recipe.get("value_weight",.5)}、額外練習 {recipe.get("value_epochs",0)} 遍'
                + (f'（額外練習後誤差 {m["value_refit_loss"]:.3f}）' if m.get('value_refit_loss') else '')+'</td></tr>' if 'value_loss' in m else '']
        if recipe.get('belief') or m.get('belief_loss'):
            items+=[f'<tr><td>猜對手手牌</td><td>權重 {recipe.get("belief",0)}；手牌猜中率 {m.get("belief_hand_recall",0):.0%}（猜前 N 名、N＝對手手牌數；亂猜約 10%），誤差 {m.get("belief_loss",0):.3f}</td></tr>']
        distill=cs.get('distillation')
        if distill:items+=[f'<tr><td>蒸餾起點</td><td>舊模型 {distill["games"]} 局、{distill["samples"]:,} 個決策；保留局上與舊模型選同一步的比例 {percent(distill["agreement_before"])} → {percent(distill["agreement_after"])}</td></tr>']
        items+=['</tbody></table>']
        if 'tip_steals' in m or 'tip_domains' in m or 'tip_weight' in m:
            tuning=next((r['tip_tuning'] for r in reversed(reports) if r.get('tip_tuning')),None)
            items+=tip_chart(champion['metrics'],recipe.get('tip_weights'),(tuning or {}).get('decisions'),recipe.get('tip_rewards'))
    items+=['<p>'+link(data['home']/'state.json','控制器原始狀態')+' · '+' · '.join(link(data['home']/'rounds'/f'{r["round"]:04d}'/'report.json',f'第 {r["round"]} 輪紀錄') for r in reports[-6:])+'</p>',
            '<p class="muted">本文件由唯讀報告程序產生。焦點設定：prototype/ai_lab/reporting/focus.json。</p>']
    style='body{font:16px/1.7 "Segoe UI","Microsoft JhengHei",sans-serif;margin:0;background:#f2f5f8;color:#172c39}main{max-width:1120px;margin:30px auto;padding:30px;background:white;border-radius:16px}h1{margin-top:0}h2{margin-top:30px;border-bottom:1px solid #dae3e9;padding-bottom:6px}.muted{color:#587080;font-size:14px}.banner{background:#e6f0fb;border-left:5px solid #2367a5;padding:15px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin-top:22px}.cards div{background:#f0f5f7;border-radius:10px;padding:16px}.cards span,.cards strong{display:block}.cards strong{font-size:22px;margin-top:6px}table{border-collapse:collapse;width:100%;font-size:14px;margin:10px 0}th,td{padding:9px;text-align:left;border-bottom:1px solid #dde5eb;vertical-align:top}th{background:#f2f6f9}a{color:#165b96}.error{color:#ae2727;background:#fbeeee;padding:10px 14px;border-radius:8px}.tipbar{display:flex;gap:2px;height:14px;min-width:170px;margin-top:5px;border-radius:4px;overflow:hidden;background:#fff}.tipbar span{min-width:3px}.legend{font-size:14px}.legend span{margin-right:16px;white-space:nowrap}.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}.good,.bad{font-weight:600}.tips td:nth-child(4){white-space:nowrap}.num{text-align:right;font-variant-numeric:tabular-nums}.spark{vertical-align:middle}.sparkvalue{margin-left:6px;font-size:13px;color:#52514e;font-variant-numeric:tabular-nums}@media(max-width:650px){main{margin:0;padding:16px}table{display:block;overflow:auto;white-space:nowrap}}'
    return '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="15"><title>宣戰訓練報告</title><style>'+style+'</style></head><body><main>'+''.join(items)+'</main></body></html>'


def collect_ygo(root,focus):
    run=Path(focus['run']).resolve();status=read(run/'status.json',{})
    metrics=[]
    if (run/'metrics.jsonl').exists():
        for line in (run/'metrics.jsonl').read_text(encoding='utf-8').splitlines():
            try:metrics.append(json.loads(line))
            except ValueError:pass
    folder=run/'validations'
    validations=[v for v in (evaluation_summary(p) for p in folder.glob('validation-*.json')) if v] if folder.exists() else []
    validations.sort(key=lambda v:v.get('number') or 0)
    rulers=sorted((v for v in (evaluation_summary(p) for p in folder.glob('ruler-u*.json')) if v),key=lambda v:v.get('update') or 0) if folder.exists() else []
    epoch=focus.get('rules_epoch')
    if epoch:
        validations=[v for v in validations if v.get('rules')==epoch['version']]
        rulers=[v for v in rulers if v.get('rules')==epoch['version']]
    evaluation_epoch=focus.get('evaluation_epoch')
    if evaluation_epoch:
        protocol=evaluation_epoch['protocol']
        validations=[v for v in validations if v.get('evaluation_protocol','python-wall4-cpu-v1')==protocol]
        rulers=[v for v in rulers if v.get('evaluation_protocol','python-wall4-cpu-v1')==protocol]
    pending=status.get('pending_validation') or {}
    active=read(Path(pending['worker_directory'])/'state.json',{}) if pending.get('worker_directory') else {}
    old_ruler=read(root/'ai_lab/rounds/card01/benchmark.json',[])
    teacher=[]  # 2026-11-25: the search teacher's rounds (sim/tools/teacher_feed.py)
    if (run/'teacher'/'history.jsonl').exists():
        for line in (run/'teacher'/'history.jsonl').read_text(encoding='utf-8').splitlines():
            try:teacher.append(json.loads(line))
            except ValueError:pass
    return dict(root=root,focus=focus,run=run,status=status,metrics=metrics,validations=validations,rulers=rulers,old_ruler=old_ruler,teacher=teacher,
                running=busy(run.parent/f'{run.name}.lock'),learning_reports=collect_learning_reports(root,run,current_status=status),
                migration=read(run/'migration.json'),preflight=read(run/'preflight.json'),guardian=read(run/'guardian/state.json',{}),
                evaluation_migration=read(run/'evaluation-migration.json'),evaluation_active=active,attribution=collect_attribution(run),
                signal_pilots=collect_signal_pilots(run))


def collect_signal_pilots(run):
    """Isolated A/B pilots of the learning signal (sim/critic_ab.py): plan and public status of each, oldest first."""
    folder=Path(run)/'diagnostics/critic-ab';out=[]
    if not folder.exists():return out
    for path in sorted(folder.glob('*/plan.json')):
        try:plan=read(path);status=read(path.parent/'status.json',{})
        except (ValueError,OSError):continue  # being written
        if not isinstance(plan,dict) or plan.get('protocol')!='critic-ab-v1':continue
        study=None
        if plan.get('study'):
            try:study=read(Path(plan['study']))
            except (ValueError,OSError):pass
        conclusion=path.parent/'conclusion.txt'  # written by hand once a pilot is over: what it showed, in plain words
        out.append(dict(folder=str(path.parent),name=path.parent.name,conclusion=conclusion.read_text(encoding='utf-8-sig').strip() if conclusion.exists() else None,
                        plan={k:plan.get(k) for k in ('created','note','source_update','hp','updates','eval_every','eval_seeds','exam_seeds','games_per_update','hell_games_per_update','arms')},
                        status={k:status.get(k) for k in ('status','waiting_for','pause_reason','error','completed','comparison','training','current_arm','current_round')},
                        study=study))
    return out


def collect_attribution(run):
    """Loss-attribution diagnostics written by sim/tools/loss_attribution.py: the public summary.json of each finished
    batch (no positions, no hidden cards), oldest first, at most the last three weights."""
    folder=Path(run)/'diagnostics/loss-attribution';out=[]
    if not folder.exists():return out
    for path in sorted(folder.glob('*/summary.json')):
        try:record=read(path)
        except (ValueError,OSError):continue  # being written
        if not isinstance(record,dict) or (record.get('meta') or {}).get('protocol')!='loss-attribution-v1':continue
        record['folder']=str(path.parent);out.append(record)
    out.sort(key=lambda r:(r['meta'].get('update') or 0,r.get('finished') or ''))
    return out[-3:]


def hover_points(points,limit=160):
    """Bound SVG tooltip nodes; the plotted polyline still contains EVERY original point."""
    if len(points)<=limit:return points
    buckets=max(1,(limit-2)//2);picked={0,len(points)-1};inner=len(points)-2
    for bucket in range(buckets):
        start=1+bucket*inner//buckets;end=1+(bucket+1)*inner//buckets
        if start<end:
            picked.add(min(range(start,end),key=lambda i:points[i][1]))
            picked.add(max(range(start,end),key=lambda i:points[i][1]))
    return [points[i] for i in sorted(picked)]


def line_chart(series,ymin,ymax,refs=(),width=760,height=236,xlabel='累計更新次數',fmt='{:.0%}',xrange=None,label_last=False,marks=()):
    """Small inline SVG line chart; series: list of (name, color, [(x, y, tooltip)]); refs: [(y, label)].
    xrange fixes the x axis (e.g. 0..current update) so a single point is placed where it belongs instead of at the edge;
    label_last writes the last point's value next to it (for sparse series such as the fixed ruler).
    marks: [(x, short label, tooltip)] vertical dashed lines (training version changes); close labels are staggered."""
    xs=[p[0] for _,_,points in series for p in points]
    if not xs:return '<p class="muted">尚無資料。</p>'
    left,right,top,bottom=48,16,14,46
    x0,x1=(min(xrange[0],min(xs)),max(xrange[1],max(xs))) if xrange else (min(xs),max(xs))
    if x1<=x0:x0,x1=x0-1,x0+1
    sx=lambda x:left+(x-x0)/(x1-x0)*(width-left-right);sy=lambda y:top+(ymax-y)/(ymax-ymin)*(height-top-bottom)
    out=[f'<svg class="chart" viewBox="0 0 {width} {height}" role="img">']
    for k in range(5):
        y=ymin+(ymax-ymin)*k/4
        out.append(f'<line x1="{left}" x2="{width-right}" y1="{sy(y):.1f}" y2="{sy(y):.1f}" stroke="#e1e0d9" stroke-width="1"/>'
                   f'<text x="{left-6}" y="{sy(y)+4:.1f}" text-anchor="end" class="tick">{e(fmt.format(y))}</text>')
    for y,label in refs:
        out.append(f'<line x1="{left}" x2="{width-right}" y1="{sy(y):.1f}" y2="{sy(y):.1f}" stroke="#898781" stroke-width="1.5" stroke-dasharray="5 4"/>'
                   f'<text x="{width-right}" y="{sy(y)-5:.1f}" text-anchor="end" class="tick">{e(label)}</text>')
    placed=[[],[],[]]
    for x,short,tip in marks:
        if not x0<=x<=x1:continue
        px=sx(x);row=next((k for k in range(3) if all(abs(px-q)>=14 for q in placed[k])),2);placed[row].append(px)
        out.append(f'<g><title>{e(tip)}</title><line x1="{px:.1f}" x2="{px:.1f}" y1="{top}" y2="{height-bottom}" stroke="#c9a96e" stroke-width="1" stroke-dasharray="3 3"/>'
                   f'<rect x="{px-6:.1f}" y="{top+row*12:.1f}" width="12" height="11" rx="2" fill="#fff6e3"/>'
                   f'<text x="{px:.1f}" y="{top+9+row*12:.1f}" text-anchor="middle" class="marktext">{e(short)}</text></g>')
    for k in range(5):
        x=x0+(x1-x0)*k/4
        out.append(f'<text x="{sx(x):.1f}" y="{height-28}" text-anchor="middle" class="tick">{int(round(x))}</text>')
    out.append(f'<text x="{(left+width-right)/2:.1f}" y="{height-4}" text-anchor="middle" class="tick">{e(xlabel)}</text>')
    for name,color,points in series:
        coordinates=[f'{sx(x):.1f},{sy(y):.1f}' for x,y,_ in points]
        # Newlines are legal SVG point separators and avoid a multi-megabyte editor line.
        if len(points)>1:out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" points="'+'\n'.join(' '.join(coordinates[i:i+100]) for i in range(0,len(coordinates),100))+'"/>')
        dense=len(points)>60  # dense series: bounded hover targets, a visible dot only on the last
        tooltips=hover_points(points)
        for n,(x,y,tip) in enumerate(tooltips):
            shown=not dense or n==len(tooltips)-1
            look=f'r="4" fill="{color}" stroke="#fff" stroke-width="2"' if shown else 'r="5" fill="transparent"'
            out.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" {look}><title>{e(name)}：{e(tip)}</title></circle>')
        if label_last and points:
            x,y,tip=points[-1];anchor='end' if sx(x)>width-140 else 'start';dx=-9 if anchor=='end' else 9
            out.append(f'<text x="{sx(x)+dx:.1f}" y="{sy(y)-8:.1f}" text-anchor="{anchor}" class="tick" fill="#172c39">{e(fmt.format(y))}（{e(tip)}）</text>')
    out.append('</svg>')
    legend=''.join(f'<span><i style="background:{color}"></i>{e(name)}</span>' for name,color,_ in series)
    note='<p class="muted">折線保留全部數據；密集圖表減少滑鼠提示節點以節省記憶體，原始紀錄完整保留。</p>' if any(len(points)>160 for _,_,points in series) else ''
    return f'<p class="legend">{legend}</p>'+''.join(out)+note


def network_row(s):
    n=s.get('network') or {};d=s.get('distillation')
    if not n:return ''
    text=f'以牌為單位的注意力網路：寬度 {n.get("width")}、{n.get("layers")} 層、{n.get("heads")} 個注意力頭，共 {n.get("parameters",0):,} 個參數'
    if d:text+=f'；由 {Path(d["teacher"]).parent.name} 蒸餾而來（{d["games"]} 局、{d["samples"]:,} 個決策；未參與訓練的對局上與老師選同一步的比例 {d["agreement_before"]:.0%} → {d["held_out_agreement"]:.0%}）'
    return f'<tr><td>網路</td><td>{e(text)}</td></tr>'


# --- training versions and player tips (2026-11-08: the report shows what each recipe change did)
RULE_NAMES={'domain':'對方召喚 9／10 時釋放領域','negation':'無效看得到的紅心 J／Q','club_six':'梅花 6 禁攻（11-16 起只在對方宣告攻擊時鼓勵）',
            'double_attack':'黑桃 5 收尾','skip':'黑桃 K 收尾','shake':'梅花 5 震場（能一次清掉兩隻以上）','steal':'偷來的戰靈拿去當祭品或素材',
            'counter':'對方發動 HJ／HQ 時用 H2／紅 K 無效（對牌）','hold':'沒有攻擊可做時留牌、結束回合（牌力累積）',
            'club_six_wait':'梅花 6 先留著：對方還沒宣告攻擊時不丟（11-17 起，只鼓勵、不強制）',
            'hold_wait':'實測過的牌先留著：對方還沒有動作時不用（11-17 起；名單由留牌實測決定，只鼓勵、不強制）'}
RULE_COLORS={'domain':'#7a5195','negation':'#eb6834','club_six':'#2a9d8f','double_attack':'#2a78d6','skip':'#c08a00','shake':'#3b8f4e','steal':'#b0417a',
             'counter':'#d1495b','hold':'#5c6f7d','club_six_wait':'#1b6f66','hold_wait':'#8a5a00'}
# Strategy concepts counted in every formal evaluation game (rl_duel.tips counters, learner only).
CONCEPT_KEYS=('sets_hard','sets','negations','negations_on_hj_hq','negations_counter','negations_elsewhere','black_twos','turns_spent_no_damage',
              'cards_spent_no_damage','turns_spending','buffs','buffs_unneeded','own_turns','hand_at_turn_start',
              # 2026-11-16 (human/model gap study): how the learner closes games and times the club six.
              'turns_ended','hand_at_turn_end','wins_on_own_turn','final_wave_damage','final_wave_3plus','club_six_blocks','club_six_blocks_on_attack')
EVALUATION_CACHE={}


def evaluation_summary(path):
    """One validation/ruler file without its games, plus the per-game strategy counters (cached by modification time)."""
    stamp=path.stat().st_mtime;hit=EVALUATION_CACHE.get(path)
    if hit and hit[0]==stamp:return hit[1]
    item=read(path)
    if not item:return None
    games=[g for g in item.get('games') or [] if not g.get('error')];sums={}
    for g in games:
        for k,v in (g.get('tips') or {}).items():
            if isinstance(v,(int,float)):sums[k]=sums.get(k,0)+v
    out={k:v for k,v in item.items() if k!='games'}
    out['concept']=dict(games=len(games),counted='own_turns' in sums,gap_counted='turns_ended' in sums,**{k:sums.get(k,0) for k in CONCEPT_KEYS})
    EVALUATION_CACHE[path]=(stamp,out);return out
BEFORE_WINDOW=150  # updates of the previous version compared with the current one


def ygo_versions(data):
    """The run's recipe changes, numbered from 1: status recipe_history (update, time, and what changed once the trainer
    lists it) plus focus.json 'versions' ({update, label, changes}); a change without a label shows as 設定變更."""
    named={int(v['update']):v for v in data['focus'].get('versions',[])}
    found={int(h['update']):dict(at=h.get('at'),changes=h.get('changes') or None) for h in data['status'].get('recipe_history') or []}
    for u,v in named.items():found.setdefault(u,dict(at=v.get('at'),changes=None))
    return [dict(number=n,update=u,at=v['at'],label=named.get(u,{}).get('label','設定變更'),
                 changes=v['changes'] if v['changes'] is not None else named.get(u,{}).get('changes') or {})
            for n,(u,v) in enumerate(sorted(found.items()),1)]


def version_marks(versions):
    return [(v['update'],str(v['number']),f'{v["number"]}. 第 {v["update"]} 次更新後：{v["label"]}') for v in versions]


def window_stats(rows):
    """Training figures over a window of update records (metrics.jsonl)."""
    if not rows:return None
    def weighted(games_key,rate_key):
        g=sum(r.get(games_key) or 0 for r in rows);w=sum((r.get(rate_key) or 0)*(r.get(games_key) or 0) for r in rows)
        return (w/g,int(g)) if g else (None,0)
    metric=lambda key:[r['metrics'][key] for r in rows if (r.get('metrics') or {}).get(key) is not None]
    entropy=metric('entropy');kl=sorted(metric('approx_kl'))
    games=sum(r.get('games') or 0 for r in rows);cpp_rows=sum((r.get('rows') or 0)-(r.get('hell_rows') or 0) for r in rows)
    ev=[x for x in (((r.get('full_critic') or {}).get('cpp') or {}).get('full_ev') for r in rows) if x is not None]
    tips=[r['guided'] for r in rows if r.get('guided')]
    advised=sum((g.get(p) or {}).get('advised_rows',0) for g in tips for p in ('cpp','hell'))
    chose=sum((g.get(p) or {}).get('chose_avoided',0) for g in tips for p in ('cpp','hell'))
    return dict(first=rows[0]['update'],last=rows[-1]['update'],n=len(rows),hps=sorted({r.get('current_hp') for r in rows if r.get('current_hp')},reverse=True),
                hell=weighted('baseline_games','baseline_win_rate'),versus=weighted('versus_games','versus_win_rate'),
                duo=weighted('duo_games','duo_win_rate'),duo_share=(lambda x:sum(x)/len(x) if x else None)(metric('duo_policy_share')),
                hell_extra=weighted('cpp_hell_extra_games','cpp_hell_extra_win_rate'),
                entropy=sum(entropy)/len(entropy) if entropy else None,kl=kl[len(kl)//2] if kl else None,
                decisions=cpp_rows/games if games else None,seconds=sum(r.get('batch_seconds') or 0 for r in rows)/len(rows),
                per_hour=sum(r.get('selfplay_games_per_hour') or 0 for r in rows)/len(rows),ev=sum(ev)/len(ev) if ev else None,
                violations=chose/advised if advised else None,tries=sum(g.get('forced',0) for g in tips)/len(tips) if tips else None,
                bonus=next((r['entropy_bonus'] for r in reversed(rows) if r.get('entropy_bonus') is not None),None))


def current_tip_settings(status,rows):
    """Describe the latest executed loss, not a faded recipe's initial weight."""
    recipe=status.get('recipe') or {}
    latest=next((r for r in reversed(rows) if r.get('metrics')),{});metric=latest.get('metrics') or {}
    guided=latest.get('guided') or {}
    advised=sum((guided.get(p) or {}).get('advised_rows',0) for p in ('cpp','hell'))
    advice=metric.get('advice_weight')
    # update_packed always reports advice_weight when advising is active and
    # there are advised rows; its zero-loss-only form means the term was off.
    if advice is None and advised and metric.get('advice_loss')==0:advice=0.
    encourage=metric.get('encourage_weight')
    if encourage is None and recipe.get('encourage') and not recipe.get('encourage_fade'):
        encourage=recipe['encourage']
    forced=recipe.get('guided_tries') or 0
    correction=('本批糾正權重未回報' if advice is None and recipe.get('advice') else
                '本批未執行糾正項（有效權重 0）' if not advice else f'本批糾正權重 {advice:g}')
    text=('不強制嘗試' if not forced else f'依設定以 {forced:g} 的機率強制嘗試')+'；'+correction
    if encourage:
        text+=f'；推薦動作的鼓勵權重 {encourage:g}'+('，不遞減' if not recipe.get('encourage_fade') else '')
    return dict(text=text,advice=advice,encourage=encourage,forced=forced)


def version_compare(data,versions):
    """The current version against the updates just before it: the formal evaluations in each window and the training
    figures.  2026-11-30: 'before' is the last BEFORE_WINDOW updates whatever version they belong to (versions changed
    within an hour and 'the previous version' had 21 updates); the newest notice says what is being tried."""
    m=data['metrics'];s=data['status'];recipe=s.get('recipe') or {}
    if not versions or not m:return []
    current=versions[-1];start=current['update']
    after=[r for r in m if r['update']>start];before=[r for r in m if r['update']<=start][-BEFORE_WINDOW:]
    notices=data['focus'].get('notices',[])
    head=[f'<h2 id="now">目前在試的調整</h2><p>目前版本 <b>{current["number"]}. {e(current["label"])}</b>（第 {start:,} 次更新後開始，{e(current.get("at") or "")}）。'
          '圖上標著數字的虛線是每次改設定的位置，滑鼠移到線上可看內容；完整版本清單在「設定與紀錄」。</p>']
    if notices:head+=[f'<p class="note">{e(notices[0])}</p>']
    A,B=window_stats(after),window_stats(before)
    if not A or not B:return head+['<p class="muted">這個版本還沒有完成的更新，稍後就會出現比較。</p>']
    def span(w):return f'第 {w["first"]}～{w["last"]} 次（{w["n"]} 次更新，{"、".join(str(h) for h in w["hps"])} 血）'
    def evaluations(low,high):
        by={}
        for v in data['validations']:
            if low<v['update']<=high:by.setdefault(v['hp'],[]).append(f'{v["summary"]["wins"]}{"✓" if v.get("passed") else ""}')
        rulers=[r for r in data.get('rulers',[]) if low<r['update']<=high]
        vtext='；'.join(f'{hp} 血：{"、".join(w)}' for hp,w in by.items()) or '尚無'
        rtext='、'.join(str(r['summary']['wins']) for r in rulers)+f'（平均 {sum(r["summary"]["wins"] for r in rulers)/len(rulers):.1f}）' if rulers else '尚無'
        return vtext,rtext
    bv,br=evaluations(before[0]['update']-1,start);av,ar=evaluations(start,10**9)
    rate=lambda x:'—' if x[0] is None else f'{x[0]:.1%}（{x[1]:,} 局）'
    number=lambda x,f='{:.3f}':'—' if x is None else f.format(x)
    base=f'{recipe.get("entropy")}（固定）' if recipe.get('entropy') is not None else '—'
    hell=HELL_NAME if recipe.get('hell_net') else '舊地獄'
    duo=bool(recipe.get('duo_feed'))
    rows=[('涵蓋的更新',span(B),span(A),f'改之前取最後 {BEFORE_WINDOW} 次更新（可能跨好幾個版本）'),
          ('正式驗證（勝／96，✓ 為達標）',bv,av,(f'固定出手對{HELL_NAME}' if recipe.get('eval_opponent') else '固定出手對 4 秒舊地獄')+'；77 勝以上達標'),
          ('固定量尺（勝／96，10 對 10）',br,ar,'同一批牌局，最適合直接比較'),
          (f'訓練中對{hell}（敵人 10 血）',rate(B['hell']),rate(A['hell']),'依機率抽樣出手；不含敵人加血或人類中盤局'),
          ('訓練中對過去的自己',rate(B['versus']),rate(A['versus']),''),
          *([('訓練中對雙模型',rate(B['duo']),rate(A['duo']),''),
             ('雙模型佔策略梯度',number(B['duo_share'],'{:.1%}'),number(A['duo_share'],'{:.1%}'),f'目標 {recipe.get("duo_share",0):.0%}')] if duo else []),
          (f'敵人加血局對{hell}',rate(B['hell_extra']),rate(A['hell_extra']),''),
          ('探索程度 entropy（平均）',number(B['entropy']),number(A['entropy']),f'熵下限 {recipe["entropy_floor"]}' if recipe.get('entropy_floor') else ''),
          ('探索獎勵係數',number(B['bonus'],'{:.4f}') if B['bonus'] is not None else base,number(A['bonus'],'{:.4f}') if A['bonus'] is not None else base,'這一版為最後一次更新的值'),
          ('每次更新的策略變化 KL（中位數）',number(B['kl'],'{:.4f}'),number(A['kl'],'{:.4f}'),''),
          ('每局決策數（C++ 局）',number(B['decisions'],'{:.0f}'),number(A['decisions'],'{:.0f}'),'包含中盤局；起點與對手組成會影響局長'),
          *([('價值網路對勝負的解釋比例',number(B['ev'],'{:.2f}'),number(A['ev'],'{:.2f}'),'')] if A['ev'] is not None or B['ev'] is not None else []),
          ('每次更新秒數',number(B['seconds'],'{:.0f}'),number(A['seconds'],'{:.0f}'),''),
          *([('強制嘗試（每次更新）',number(B['tries'],'{:.0f}'),number(A['tries'],'{:.0f}'),'見「玩家提示」')] if A['tries'] or B['tries'] else []),
          ('選了不建議選項的比例',number(B['violations'],'{:.1%}'),number(A['violations'],'{:.1%}'),'在有策略提示的決策中；不是非法操作率')]
    table=['<table><thead><tr><th>項目</th><th>改之前</th><th>這一版</th><th>說明</th></tr></thead><tbody>']
    table+=[f'<tr><td>{e(a)}</td><td>{e(b)}</td><td>{e(c)}</td><td class="muted">{e(d)}</td></tr>' for a,b,c,d in rows]+['</tbody></table>']
    note=('<p class="muted">正式驗證和量尺評的是權重的移動平均（約最近 200 次更新），所以新版本開始後約 200 次更新內的評估仍混有舊版本的權重；'
          '訓練勝率受抽樣方式、對手與起點組成影響，單靠訓練勝率不能判定棋力進步。</p>')
    return head+table+[note]


def mean_spread(groups):
    """Pooled mean of (count, mean) groups and its standard error from the spread of the group means."""
    n=sum(c for c,_ in groups)
    if not n:return 0,None,None
    mean=sum(c*a for c,a in groups)/n
    if len(groups)<3:return n,mean,None
    return n,mean,(sum(c*(a-mean)**2 for c,a in groups)/(len(groups)-1)/n)**.5


def tip_verdict(n,mean,se):
    """The forced tries judge 'doing it at the first chance', not the tip at every timing."""
    if se is None or n<30:return '資料還太少'
    if mean-2*se>0:return '支持：一有機會就做，結果比預期好'
    if mean+2*se<0:return '不支持：一有機會就做，結果比預期差'
    return '還看不出差別'


def guided_section(data,marks):
    """Player tips (guided tries of the recommended plays, the fading advice loss, the entropy floor)."""
    m=data['metrics'];recipe=data['status'].get('recipe') or {}
    rows=[r for r in m if r.get('guided')]
    if not rows:return []
    start=rows[0]['update']-1;last=rows[-1]['update'];groups={};series={}
    for r in rows:
        for part in ('cpp','hell'):
            for rule,v in ((r['guided'].get(part) or {}).get('rules') or {}).items():
                g=groups.setdefault(rule,dict(forced=[],free=[],hell=[]))
                if v.get('forced'):
                    g['forced'].append((v['forced'],v['forced_advantage']))
                    if part=='hell':g['hell'].append((v['forced'],v['forced_advantage']))
                if v.get('free'):g['free'].append((v['free'],v['free_advantage']))
        for rule,g in groups.items():
            n,mean,_=mean_spread(g['forced'])
            if n>=20:series.setdefault(rule,[]).append((r['update'],mean,f'第 {r["update"]} 次更新：累計強制 {n:,} 次，平均優勢 {mean:+.3f}'))
    tried=set((recipe.get('guided_rules') or '').split(','))-{''}
    for rule in tried:groups.setdefault(rule,dict(forced=[],free=[],hell=[]))  # rules being tried that have not come up yet
    order=[rule for rule in RULE_NAMES if rule in groups]+[rule for rule in groups if rule not in RULE_NAMES]
    tips=current_tip_settings(data['status'],m)
    current=(f'目前{tips["text"]}。以下彙整第 {start+1:,}～{last:,} 次更新的觀察；'
             '不是隨機對照試驗，不能單憑優勢平均值證明某個下法較好。')
    offer=(f'強制嘗試開啟時，推薦下法在每局第一次出現以 {recipe.get("guided_tries")} 的機率強制執行'
           f'{"（例外："+recipe["per_turn_rules"]+" 改成每回合第一次出現時擲骰）" if recipe.get("per_turn_rules") else ""}'
           f'{"；個別機率："+recipe["rule_rates"] if recipe.get("rule_rates") else ""}。') if tips['forced'] else ''
    # 2026-11-30: no forced try in this run (they were stopped at u5236) -> the forced columns and their verdict are left out.
    any_forced=any(groups[rule]['forced'] for rule in order)
    items=['<h2 id="tips">玩家提示：模型實選與結果觀察</h2>',
           f'<p class="muted">{e(current)}{e(offer)}'
           '「優勢」是實際結果減去價值網路在那一步的預期，大於 0 代表做了之後比預期好；「模型自己選」是模型沒有被強制、自己挑時機這樣下。'
           +('強制是在第一次出現時就做，所以判決評的是「一有機會就做」，和模型自己挑時機的結果一起看。範圍是平均值 ±2 個標準誤；' if any_forced else '這段期間沒有強制嘗試，所以只列模型自己選的次數與平均優勢；')
           +'這是描述性摘要，同局決策彼此相關，不等同獨立因果證據。</p>',
           '<table><thead><tr><th>推薦的下法</th>'+('<th>強制次數</th><th>強制時的平均優勢</th><th>其中對舊地獄</th>' if any_forced else '')
           +'<th>模型自己選</th><th>自己選的平均優勢</th>'+('<th>判決</th>' if any_forced else '')+'</tr></thead><tbody>']
    active=set((recipe.get('guided_rules') or '').split(',')) if recipe.get('guided_rules') else None
    for rule in order:
        g=groups[rule];n,mean,se=mean_spread(g['forced']);hn,hmean,_=mean_spread(g['hell']);fn,fmean,_=mean_spread(g['free'])
        spread='' if se is None else f'（{mean-2*se:+.3f}～{mean+2*se:+.3f}）'
        verdict=tip_verdict(n,mean,se);look=' class="good"' if verdict.startswith('支持') else ' class="bad"' if verdict.startswith('不支持') else ''
        name=RULE_NAMES.get(rule,rule)+('（目前不強制）' if any_forced and (not tips['forced'] or active is not None and rule not in active) else '')
        forced_cells=(f'<td>{n:,}</td><td>{"—" if mean is None else f"{mean:+.3f}"}{spread}</td><td>{hn:,} 次{"" if hmean is None else f"，{hmean:+.3f}"}</td>' if any_forced else '')
        items+=[f'<tr><td>{e(name)}</td>{forced_cells}<td>{fn:,}</td><td>{"—" if fmean is None else f"{fmean:+.3f}"}</td>'
                +(f'<td{look}>{e(verdict)}</td>' if any_forced else '')+'</tr>']
    items+=['</tbody></table>']
    if series:
        top=max(.3,max(abs(y) for points in series.values() for _,y,_ in points))
        top=-(-top*10//1)/10
        items+=['<h3>強制嘗試的累計平均優勢</h3><p class="muted">每條提示累計 20 次以上才畫；線穩定停在 0 以上代表結果支持那條提示。</p>',
                line_chart([(RULE_NAMES.get(rule,rule),RULE_COLORS.get(rule,'#52514e'),series[rule]) for rule in order if rule in series],-top,top,
                           refs=[(0,'和預期一樣')],xrange=(start,last),fmt='{:+.2f}',marks=marks)]
    # Prohibitions: how often a ruled-out option is still chosen, and the probability the policy leaves on them.
    chosen=[];mass=[];window=[]
    for r in rows:
        g=r['guided'];window=(window+[(sum((g.get(p) or {}).get('advised_rows',0) for p in ('cpp','hell')),
                                       sum((g.get(p) or {}).get('chose_avoided',0) for p in ('cpp','hell')))])[-10:]
        advised=sum(a for a,_ in window);picked=sum(c for _,c in window)
        if advised:chosen.append((r['update'],picked/advised,f'最近 10 次更新：{picked:,}/{advised:,} 個有提示決策選了不建議選項'))
        value=(r.get('metrics') or {}).get('avoided_mass')
        if value is not None:mass.append((r['update'],value,f'{value:.1%}'))
    weight=tips['advice']
    if chosen or mass:
        top=max(.3,max(y for _,y,_ in chosen+mass));top=-(-top*10//1)/10
        items+=['<h3>不建議的下法：還有多常被選</h3>',
                '<p class="muted">這些是策略提示，仍屬合法操作，個別局面可能有合理用途；比例不是規則違規率。提示包括：對已經比敵方所有戰靈都強的戰靈加增益、敵方少於兩隻戰靈時用梅花 5 震場、付代價時丟較強的牌，'
                '以及（第 4782 次更新起）蓋 SK、S5、C5、CK、黑三、HA、DA；召喚梅花 6 到第 5236 次更新為止（之後改為鼓勵梅花 6 禁攻）。'
                '橘線是在有提示的決策中實際選到的比例；藍線是策略機率的不同統計，訓練器只在執行糾正項時計算。'
                f'本批有效糾正權重：{"未回報" if weight is None else f"{weight:g}"}；推薦動作的鼓勵另計。</p>',
                line_chart([('實際選了不建議選項的比例（最近 10 次更新）','#eb6834',chosen),('策略放在不建議選項上的機率','#2a78d6',mass)],0,top,
                           xrange=(start,last),marks=marks)]
        if mass and mass[-1][0]<last:
            end,value,_=mass[-1]
            reason='本批未執行糾正項；後續沒有輸出此機率統計。' if weight==0 else '後續更新沒有輸出此機率統計。'
            items+=[f'<p class="muted">藍線最後紀錄：第 {end:,} 次更新，{value:.2%}；後續為缺值，並非 0%。{reason}橘線仍由實際選擇次數計算，因此可繼續顯示。</p>']
        elif not mass:
            items+=['<p class="muted">本續訓目錄沒有藍線的機率紀錄；這代表未輸出，並非 0%。橘線仍由實際選擇次數計算。</p>']
    return items


def teacher_section(data,marks):
    """The search as the standing teacher (2026-11-25, user: 「讓搜尋在主訓練裡持續當老師」): what the teacher labels each round,
    whether the network already picks the teacher's move on boards it has never trained on (measured when a round's file
    first arrives), and how far the trained boards are from their target share."""
    m=data['metrics'];rounds=data.get('teacher') or []
    held=[(r['update'],r['teacher']) for r in m if r.get('teacher')]
    fit=[(r['update'],r['metrics']) for r in m if (r.get('metrics') or {}).get('teacher_rows')]
    if not rounds and not held and not fit:return []
    items=['<h2 id="teacher">搜尋當老師（2026-11-25 起）</h2>',
           '<p class="muted">老師在主模型自己的對局裡，把每個主要決策的每個選項都在 8 個從自己視角重抽的世界打到回合結束（不偷看對方的牌）；'
           '某一步明顯比主模型的選擇好就記下來，對局照主模型自己的選擇走。PPO 每次更新多一項：把那一步的機率往上拉，拉到依領先加權後的目標比例就停。'
           '正式驗證進行時老師暫停。</p>']
    if held:
        # cumulative over files: the share of the teacher's changes the network already picks on boards it has not trained on
        pts=[];kept=[];c=f=0;kc=ka=0
        for u,h in held:
            c+=h['changes'];f+=h['found'];kc+=h.get('kept',0);ka+=round(h.get('kept_agree_rate',0)*h.get('kept',0))
            if h['changes']:pts.append((u,h['found_rate'],f'這一輪 {h["found"]}／{h["changes"]}（目標過半的 {h["strong_found"]}／{h["strong"]}）；累計 {f}／{c}'))
            if h.get('kept'):kept.append((u,h['kept_agree_rate'],f'這一輪 {h["kept_agree_rate"]:.1%}（{h["kept"]} 個）'))
        top=max(.1,max([y for _,y,_ in pts]+[0]));top=-(-top*10//1)/10
        items+=['<h3>沒訓練過的盤面：網路自己已經選到老師那一步的比例</h3>',
                '<p class="muted">每一輪老師的資料第一次進來時、還沒拿來訓練之前量的（每點是一輪）。這是「搜尋學到的東西有沒有練進網路」的主要指標；'
                '剛開始接近 0，往上走才表示網路開始分得出哪裡該換。</p>',
                line_chart([('老師換的步，網路已經選對','#2a78d6',pts)],0,top,fmt='{:.0%}',marks=marks)]
        if kept:
            items+=['<p class="muted">對照：老師同意主模型的那些盤面，網路還維持原本選擇的比例（掉太多表示網路到處亂換）。</p>',
                    line_chart([('老師同意的步，網路維持原選擇','#1baf7f',kept)],min(.5,min(y for _,y,_ in kept)//.1*.1),1,fmt='{:.0%}',marks=marks)]
    if fit:
        items+=['<h3>拿來訓練的盤面：老師那一步的機率和目標</h3>',
                '<p class="muted">每次更新抽 512 筆老師的資料一起訓練；藍線是用到那一筆時網路給老師那步的機率平均，橘線是目標比例平均，綠線是已經到目標的比例（到了就不再拉）。</p>',
                line_chart([('老師那步的機率','#2a78d6',[(u,x['teacher_mass'],f'{x["teacher_mass"]:.3f}（{x["teacher_rows"]} 筆，資料池 {x.get("teacher_window","?")} 筆）') for u,x in fit]),
                            ('目標比例','#eb6834',[(u,x['teacher_target'],f'{x["teacher_target"]:.3f}') for u,x in fit]),
                            ('已到目標','#1baf7f',[(u,x['teacher_satisfied'],f'{x["teacher_satisfied"]:.1%}') for u,x in fit])],0,1,fmt='{:.0%}',marks=marks)]
    if rounds:
        share=lambda x:'—' if x is None else f'{x:.0%}'
        rows=[f'<tr><td>{r["round"]}</td><td>{r["at"][5:16]}</td><td class="num">{r["snapshot_update"]:,}</td><td class="num">{r["hp"]}</td><td class="num">{r["games"]}</td>'
              f'<td class="num">{r["searched"]:,}</td><td class="num">{r["changed"]:,}</td><td class="num">{share(r.get("mean_m"))}</td>'
              f'<td class="num">{r["minutes"]:.0f}（{r.get("suspended_minutes",0):.0f}）</td></tr>' for r in reversed(rounds[-8:])]
        total=sum(r['changed'] for r in rounds);games=sum(r['games'] for r in rounds)
        items+=[f'<h3>老師每一輪（共 {len(rounds)} 輪、{games:,} 副牌、{total:,} 個換步）</h3>',
                '<table><thead><tr><th>輪</th><th>完成</th><th>用的權重（更新）</th><th>血</th><th>副牌</th><th>搜尋的決策</th><th>老師換的步</th><th>平均目標</th><th>分鐘（其中暫停）</th></tr></thead><tbody>']+rows+['</tbody></table>']
    return items


def concept_section(data):
    """The user's strategy concepts in the formal evaluations (fixed moves against the 4-second old Hell): per game."""
    evals=sorted(data['validations']+data.get('rulers',[]),key=lambda v:(v.get('update') or 0,v.get('kind')=='ruler'))[-12:]
    if not evals:return []
    def cell(c,key,new=False,fmt='{:.2f}'):
        if new and not c['counted']:return '—'
        return fmt.format(c[key]/c['games']) if c['games'] else '—'
    rows=[]
    for v in reversed(evals):
        c=v['concept'];q=v.get('summary') or {}
        name=f'量尺（10 血）' if v.get('kind')=='ruler' else f'驗證 {v.get("number")}（{v.get("hp")} 血）'
        neg='—' if not c['games'] else f'{c["negations_on_hj_hq"]/c["games"]:.2f}'+(f'（對牌 {c["negations_counter"]/c["games"]:.2f}）' if c['counted'] else '')
        hand='—' if not c['counted'] or not c['own_turns'] else f'{c["hand_at_turn_start"]/c["own_turns"]:.1f}'
        gap=c.get('gap_counted')
        end_hand='—' if not gap or not c['turns_ended'] else f'{c["hand_at_turn_end"]/c["turns_ended"]:.1f}'
        wave='—' if not gap or not c['wins_on_own_turn'] else f'{c["final_wave_damage"]/c["wins_on_own_turn"]:.1f}（{c["final_wave_3plus"]/c["wins_on_own_turn"]:.0%}）'
        six='—' if not gap else f'{c["club_six_blocks_on_attack"]}／{c["club_six_blocks"]}'
        rows.append(f'<tr><td>{e(name)}</td><td>{v.get("update")}</td><td>{q.get("wins","—")}/{q.get("games","—")}</td><td>{cell(c,"sets_hard",True)}</td>'
                    f'<td>{cell(c,"sets",True)}</td><td>{neg}</td><td>{cell(c,"negations_elsewhere")}</td><td>{cell(c,"black_twos",True)}</td><td>{hand}</td>'
                    f'<td>{cell(c,"turns_spent_no_damage")}／{cell(c,"turns_spending")}</td><td>{cell(c,"buffs_unneeded")}／{cell(c,"buffs")}</td>'
                    f'<td>{end_hand}</td><td>{wave}</td><td>{six}</td></tr>')
    recipe=data['status'].get('recipe') or {}
    against=f'對{HELL_NAME}' if recipe.get('eval_opponent') else '對 4 秒舊地獄'
    return ['<h2 id="concept-table">概念對照表（正式驗證與量尺，每局平均）</h2>',
            f'<p class="muted">你 11-05 的打法概念在考試對局裡的實際表現（模型固定出手、{against}，只算模型這一方）：'
            '難開的牌（SK、S5、C5、CK、黑三、HA、DA）不蓋；H2／紅 K 留給 HJ／HQ，最好在對方發動時對牌；保住黑二；牌力累積、不要有牌就打。'
            '這些是策略觀察指標，不是規則禁令；單次蓋牌、增益或沒造成傷害，可能有連段及防守用途，不能直接判定為失誤。'
            '「—」是加入該項計數之前的評估。「花了牌卻沒造成傷害的回合」以「沒傷害的回合／有花牌的回合」表示。'
            '最後三欄是 11-16 人類打法差距分析後加的：交出回合時的手牌張數；贏的局最後一波（連續的自己回合）打掉的血，括號是一波打掉 3 血以上的比例；'
            '梅花 6 禁攻有幾次是等對方宣告攻擊才丟（次數／全部次數）。人類對地獄的參考值：交回合手牌 2.9 張、最後一波 3.6 血（60%）、梅花 6 約六成等攻擊才丟。</p>',
            '<table><thead><tr><th>評估</th><th>更新</th><th>勝／局</th><th>蓋難開的牌</th><th>全部蓋牌</th><th>無效 HJ／HQ</th><th>無效其他牌</th>'
            '<th>黑二</th><th>回合開始手牌</th><th>花了牌卻沒傷害的回合</th><th>多餘增益／全部紅五</th>'
            '<th>交回合手牌</th><th>最後一波的血</th><th>梅花 6 等攻擊才丟</th></tr></thead><tbody>']+rows+['</tbody></table>']


SUIT_NAMES={'S':'黑桃','H':'紅心','C':'梅花','D':'方塊'}
ACTION_NAMES={'play':'發動','summon':'召喚','set':'蓋伏','attack':'攻擊','end':'結束回合','start_operation':'開始操作','end_operation':'操作結束',
              'pass':'不插入','release_domain':'放棄維持域','discard_equip':'捨棄矛','revert':'還原定義','choose':'選擇'}


def card_text(base):
    """'H3' -> '紅心3（慾望之泉）'; the card names come from the current rules (prototype/cards.py)."""
    if not base:return ''
    try:from cards import NAMES
    except ImportError:NAMES={}
    return f'{SUIT_NAMES.get(base[0],base[0])}{base[1:]}'+(f'（{NAMES[base]}）' if base in NAMES else '')


def token_text(token,plans=True):
    """Readable form of an action token recorded by combo_book.action_token (type, card, target, mode...)."""
    if not isinstance(token,dict):return str(token)
    text=ACTION_NAMES.get(token.get('type'),token.get('type') or '—')
    if token.get('base'):text+=' '+card_text(token['base'])
    if token.get('target_base'):text+=('，對象：己方 ' if token.get('target_own') else '，對象：敵方 ')+card_text(token['target_base'])
    for key,label in (('mode','模式'),('result','結果'),('arrival','登場'),('suit','花色'),('category','類別')):
        if token.get(key):text+=f'，{label} {token[key]}'
    if token.get('cost_count'):text+=f'，代價 {token["cost_count"]} 張'
    if plans:
        root={k:v for k,v in token.items() if k!='plans'}
        follow=[]
        for plan in token.get('plans') or []:
            if plan!=root and token_text(plan,False) not in follow:follow.append(token_text(plan,False))
        if follow:text+='；接著可能：'+'／'.join(follow[:3])
    return text


def attribution_section(data):
    """Loss attribution (sim/tools/loss_attribution.py): which decision each lost diagnostic game turned on."""
    reports=data.get('attribution') or []
    if not reports:return []
    latest=reports[-1];meta=latest.get('meta') or {};rows=latest.get('rows') or [];turning=latest.get('turning_points') or []
    worlds=meta.get('worlds') or 0;link=''
    try:link=quote(str((Path(latest['folder'])/'summary.md').relative_to(data['root'].parent)).replace(chr(92),'/'))
    except (ValueError,KeyError):pass
    start=meta.get('seed_start') or 0
    def game_name(label):
        """'5000396005-1' -> '第 3 局（後手）': games are numbered from the seed start, two seeds apart."""
        try:seed,seat=label.rsplit('-',1);number=(int(seed)-start)//2+1 if start else int(seed)
        except ValueError:return label
        return f'第 {number} 局（{"先手" if seat=="0" else "後手"}）'
    def wins(rate,games):return f'{rate:.0%}（{games} 次裡贏 {round(rate*games)} 次）'
    def sentence(r):
        same=r.get('best')==r.get('actual')
        text=(f'{game_name(r["game"])}第 {r["round"]} 回合，雙方血量 {r["hp"][0]} 對 {r["hp"][1]}：模型選了「{token_text(r["actual"])}」'
              f'（當時它有 {r.get("actual_probability",0):.0%} 的把握），接著打完贏了 {wins(r["actual_win_rate"],r.get("actual_games",0))}。')
        if same:return text+'沒有別的下法打得更好，這一步不是問題。'
        return text+(f'如果改成「{token_text(r["best"])}」，贏 {wins(r["best_win_rate"],r.get("best_games",0))}，多 {r["gain"]:.0%}。'
                     f'模型當時只給這個選項 {r.get("best_probability",0):.0%} 的機率。')
    ok=[r for r in rows if r.get('actual_win_rate') is not None]
    strong=[r for r in ok if (r.get('gain') or 0)>=.25];maybe=[r for r in ok if .1<=(r.get('gain') or 0)<.25]
    failed=[r for r in rows if r.get('actual_win_rate') is None]
    items=['<h2>輸局檢討：模型輸掉的局，是哪一步走錯</h2>',
           f'<p>做法：讓第 {meta.get("update",0):,} 次更新的模型用 {meta.get("hp","—")} 血打 {latest.get("games",0)} 局（對手是舊地獄，每步想 {meta.get("budget","—")} 秒），輸了 {latest.get("lost",0)} 局。'
           f'每一局輸局挑出模型「自己覺得突然變差」的 {meta.get("top",0)} 步，回到那一步，把看不到的牌（對手手牌、牌庫順序）重新洗 {worlds} 次，'
           '每一次都讓模型分別試「它實際的下法」和「其他可能的下法」，再自己接著打完，看哪種下法最後贏得多。'
           '某個別的下法比實際下法多贏 25% 以上，就算「走錯的一步」；多贏 10%～25% 算「可能走錯」，樣本不夠多，還不能確定。'
           '這只是檢討，沒有拿來訓練，也不影響正式驗證。</p>',
           '<div class="cards">',
           f'<div><span>檢討的局</span><strong>輸 {latest.get("lost",0)} 局</strong><span class="muted">共打 {latest.get("games",0)} 局</span></div>',
           f'<div><span>檢查過的步</span><strong>{len(ok)} 步</strong><span class="muted">另有 {len(failed)} 步重洗暗牌後局面對不上，無法檢查</span></div>',
           f'<div><span>走錯的一步</span><strong>{len(strong)} 步</strong><span class="muted">可能走錯 {len(maybe)} 步；{len([r for r in ok if r.get("best")==r.get("actual")])} 步沒有更好的下法</span></div></div>']
    if strong:
        items+=['<h3>走錯的一步（別的下法多贏 25% 以上）</h3><ul>']+[f'<li>{e(sentence(r))}</li>' for r in sorted(strong,key=lambda r:-r['gain'])]+['</ul>']
    else:items+=['<p>這一批沒有找到單一步就能翻盤的錯誤。</p>']
    if maybe:
        items+=['<h3>可能走錯（多贏 10%～25%，還不確定）</h3><ul>']+[f'<li>{e(sentence(r))}</li>' for r in sorted(maybe,key=lambda r:-r['gain'])]+['</ul>']
    items+=[f'<p class="muted">注意：每種下法只試了 {worlds} 次，差 10%～25% 的結果可能只是運氣；要多次檢討都出現同一種錯，才值得當成模型的習慣。'
            '檢討局的對手只想 0.5 秒，比正式驗證的 4 秒弱，這裡的勝率不能和正式驗證比。'
            '模型「自己覺得突然變差」的那一步常常不是真正的錯：終局前一步、開局前幾步都會被挑到，但試了之後發現各種下法贏得一樣多，就會列為「沒有更好的下法」。'
            '找到的錯誤之後會做成中盤起點讓模型自己練，不會直接教它照抄。</p>']
    if rows:
        items+=['<details><summary>每一步的檢查結果（完整表）</summary>',
                '<table><thead><tr><th>局</th><th>回合</th><th>第幾步</th><th>血量（我／敵）</th><th>模型實際的下法（當時的把握）</th><th>接著打完的勝率</th>'
                '<th>較好的下法（當時的機率）</th><th>其勝率</th><th>多贏</th></tr></thead><tbody>']
        for r in sorted(rows,key=lambda r:-(r.get('gain') if r.get('gain') is not None else -9)):
            gain=r.get('gain');hp=r.get('hp') or ['—','—'];name=e(game_name(r['game']))
            actual=f'{e(token_text(r["actual"]))}（{r.get("actual_probability",0):.0%}）'
            if r.get('actual_win_rate') is None:
                items+=[f'<tr><td>{name}</td><td>{r["round"]}</td><td>{r["n"]}</td><td>{hp[0]}／{hp[1]}</td><td>{actual}</td>'
                        f'<td colspan="4" class="muted">無法檢查：重洗暗牌後局面對不上（{r.get("error_count",0)} 次）</td></tr>']
                continue
            same=r.get('best')==r.get('actual')
            look=' class="bad"' if gain is not None and gain>=.25 else ''
            better='沒有更好的' if same else f'{e(token_text(r["best"]))}（{r.get("best_probability",0):.0%}）'
            better_rate='—' if same or r.get('best_win_rate') is None else f'{r["best_win_rate"]:.0%}'
            items+=[f'<tr><td>{name}</td><td>{r["round"]}</td><td>{r["n"]}</td><td>{hp[0]}／{hp[1]}</td>'
                    f'<td>{actual}</td><td>{r["actual_win_rate"]:.0%}（{r.get("actual_games",0)} 次）</td><td>{better}</td><td>{better_rate}</td>'
                    f'<td{look}>{"—" if gain is None else f"{gain:+.0%}"}</td></tr>']
        items+=['</tbody></table>',
                '<p class="muted">「第幾步」是這局裡模型做的第幾個決定。「當時的把握」是模型自己給那個選項的機率。'+
                (f'<a href="{link}">完整歸因表（含每個選項的勝率）</a>' if link else '')+'</p></details>']
    if len(reports)>1:
        items+=['<h3>歷次檢討</h3><table><thead><tr><th>模型（第幾次更新）</th><th>血量</th><th>打了幾局</th><th>輸</th><th>檢查過的步</th><th>走錯的一步</th><th>完成時間</th></tr></thead><tbody>']
        for r in reversed(reports):
            mt=r.get('meta') or {}
            items+=[f'<tr><td>{mt.get("update",0):,}</td><td>{mt.get("hp","—")}</td><td>{r.get("games",0)}</td><td>{r.get("lost",0)}</td><td>{len(r.get("rows") or [])}</td>'
                    f'<td>{len(r.get("turning_points") or [])}</td><td>{e(r.get("finished") or "—")}</td></tr>']
        items+=['</tbody></table>']
    return items


def signal_pilot_section(data):
    """The isolated A/B pilots of the learning signal (sim/critic_ab.py), in plain language."""
    pilots=data.get('signal_pilots') or []
    if not pilots:return []
    states={'prepared':'準備好，尚未開始','training':'進行中','evaluating':'進行中（正在評估）','waiting':'暫停等待','paused':'已暫停','complete':'已完成','error':'發生錯誤','starting':'啟動中'}
    waits={'weekday_evening_cpu_limit':'平日晚上 18:00～02:00 依 CPU 限制不跑','main_paused_by_user':'主訓練被使用者暫停，試驗跟著停'}
    items=['<h2>對照試驗：改進學習訊號有沒有用</h2>']
    for pilot in reversed(pilots):
        plan=pilot['plan'];status=pilot['status'];arms=plan.get('arms') or {};names=list(arms);done=status.get('completed') or {}
        label=lambda arm:(arms[arm].get('overrides') or {}).get('label') or ('現行設定' if not (arms[arm].get('overrides') or {}) else '改動後的設定')
        state=states.get(status.get('status'),status.get('status') or '—')
        if status.get('status')=='waiting':state+=f'（{waits.get(status.get("waiting_for"),status.get("waiting_for") or "")}）'
        if status.get('status')=='error':state+=f'：{str(status.get("error"))[:160]}'
        items+=[f'<div class="banner"><b>結論：</b>{e(pilot["conclusion"])}</div>' if pilot.get('conclusion') else '',
                f'<p>{e(plan.get("note") or "")}</p>' if plan.get('note') else '',
                f'<p>做法：兩組都從主訓練第 {plan.get("source_update",0):,} 次更新的同一個模型出發（{plan.get("hp","—")} 血），各自再訓練 {plan.get("updates",0)} 次更新。'
                f'每次更新兩組打完全相同的 {(plan.get("games_per_update") or 0)+(plan.get("hell_games_per_update") or 0)} 局（同樣的牌序、座位、對手），唯一的差別是下表的設定。'
                f'每 {plan.get("eval_every",0)} 次更新，兩組各用同一批 {2*(plan.get("eval_seeds") or 0)} 局對舊地獄比一次（固定出手）。'
                '這個試驗完全獨立，不會改動主訓練，也不算正式驗證。</p>',
                '<table><thead><tr><th>組別</th><th>設定</th><th>進度</th></tr></thead><tbody>']
        items+=[f'<tr><td>{e(arm)}</td><td>{e(label(arm))}</td><td>{done.get(arm,0)} / {plan.get("updates",0)} 次更新</td></tr>' for arm in names]
        items+=['</tbody></table>',f'<p>狀態：<b>{e(state)}</b></p>']
        rows=status.get('comparison') or []
        if rows and len(names)>1:
            items+=['<h3>固定出手對舊地獄：兩組打同一批局</h3>',
                    '<table><thead><tr><th>訓練了幾次更新</th>'+''.join(f'<th>{e(arm)} 組勝／局</th>' for arm in names)+'<th>只有 A 贏的局</th><th>只有另一組贏的局</th><th>差距</th><th>判斷</th></tr></thead><tbody>']
            for row in rows:
                tag=row['tag'];exam=tag.startswith('exam');cells=row.get('arms') or {};other=cells.get(names[1]) or {}
                name=(f'{int(tag[4:])}（對手改成每步想 4 秒）' if exam else '0（起點，兩組相同）' if int(tag)==0 else str(int(tag)))
                if 'p_value' not in other:verdict='另一組尚未評估';look=''
                elif other['p_value']>=.05:verdict='還看不出差別';look=''
                elif other['b_only']>other['a_only']:verdict=f'{names[1]} 組明顯較強';look=' class="good"'
                else:verdict='A 組明顯較強';look=' class="bad"'
                items+=[f'<tr><td>{e(name)}</td>'+''.join(f'<td>{cells[arm]["wins"]}／{cells[arm]["games"]}（{cells[arm]["wins"]/cells[arm]["games"]:.0%}）</td>' if arm in cells else '<td>—</td>' for arm in names)+
                        f'<td>{other.get("a_only","—")}</td><td>{other.get("b_only","—")}</td><td>{"—" if "difference" not in other else format(other["difference"],"+.1%")}</td><td{look}>{e(verdict)}</td></tr>']
            items+=['</tbody></table>','<p class="muted">怎麼讀：兩組打的是同一批局，大部分局結果相同；只看「只有一組贏」的局就能知道誰比較強。'
                    '兩邊數字接近代表沒差別；差到統計上不太可能是運氣（機率低於 5%）才寫「明顯較強」。</p>']
        training=status.get('training') or {}
        if training.get(names[0]) if names else False:
            items+=['<h3>訓練過程中對舊地獄的勝率（依機率出手）</h3>',
                    '<table><thead><tr><th>第幾次更新</th>'+''.join(f'<th>{e(arm)} 組：標準局</th><th>{e(arm)} 組：敵人加血局</th>' for arm in names)+'</tr></thead><tbody>']
            for k,window in enumerate(training[names[0]]):
                cells=''
                for arm in names:
                    w=training.get(arm,[])[k] if k<len(training.get(arm,[])) else None
                    rate=lambda wins,games:f'{wins/games:.1%}（{games:.0f} 局）' if games else '—'
                    cells+=f'<td>{rate(w["hell_wins"],w["hell_games"]) if w else "—"}{"" if not w or w["updates"]>=plan.get("eval_every",0) else "（進行中）"}</td><td>{rate(w["extra_wins"],w["extra_games"]) if w else "—"}</td>'
                items+=[f'<tr><td>{window["first"]}～{window["first"]+plan.get("eval_every",1)-1}</td>{cells}</tr>']
            items+=['</tbody></table>','<p class="muted">這是訓練時邊探索邊打的勝率，比固定出手低；用來看兩組的走勢有沒有分開。</p>']
        study=pilot.get('study')
        if study:
            base=study.get('baseline') or {};best=max((r.get('heldout_ev') or 0 for r in study.get('ceiling') or []),default=None)
            # Same held-out games for every number: scores on different games are not comparable.
            items+=[f'<p class="muted">試驗前的離線檢查（{study.get("games",0):,} 局新對局，以其中沒用來訓練的 {study.get("heldout_games",0)} 局評分）：'
                    f'目前訓練用的勝負估計能解釋 {base.get("deployed_frozen_ev_heldout",0):.0%} 的勝負，模型自己的估計是 {base.get("own_head_ev_heldout",0):.0%}'+
                    ('' if best is None else f'；把估計網路加大、重新練到最好是 {best:.0%}，'+
                     ('沒有明顯比現在好，所以問題不在估計網路的大小，而在勝負本身難預測（開局幾乎無法預測）' if best<=(base.get('deployed_frozen_ev_heldout') or 0)+.03
                      else '比現在高，估計網路本身還有改進空間'))+'。</p>']
    return [item for item in items if item]


def opponent_mix(m,start):
    """2026-11-30 (user: the report is scattered; asked twice for the opponent mix): who the learner played in each update
    of the current version (the last 20; the last 20 overall when the version has fewer than 5), the share of the PPO
    policy weight each kind carried, and the learner's win rate (enemy 10 HP)."""
    rows=[r for r in m if r['update']>start][-20:]
    if len(rows)<5:rows=m[-20:]
    if not rows:return None
    n=len(rows)
    def human(r):
        h=r.get('human_learning')
        return h if isinstance(h,dict) and h.get('update')==r['update'] else {}
    tot=lambda f:sum(f(r) or 0 for r in rows)
    versus=tot(lambda r:(r.get('versus_games') or 0)+(r.get('versus_extra_games') or 0)+(r.get('hoard_games') or 0))
    versus_extra=tot(lambda r:r.get('versus_extra_games'))
    hum=tot(lambda r:human(r).get('games'));hum_wins=tot(lambda r:human(r).get('wins'))
    games=tot(lambda r:r.get('games'))
    current=games-versus-hum;current_extra=max(0,tot(lambda r:r.get('enemy_hp_games'))-versus_extra)
    hell=tot(lambda r:(r.get('cpp_hell_games') or 0)+(r.get('cpp_hell_extra_games') or 0)+(r.get('python_hell_games') or 0))
    hell_extra=tot(lambda r:r.get('cpp_hell_extra_games'))
    duo=tot(lambda r:r.get('duo_games'));duo_wins=tot(lambda r:r.get('duo_wins'))
    weighted=lambda g,w:(tot(lambda r:(r.get(w) or 0)*(r.get(g) or 0))/tot(lambda r:r.get(g)) if tot(lambda r:r.get(g)) else None)
    metric=lambda k:[r['metrics'][k] for r in rows if (r.get('metrics') or {}).get(k) is not None]
    mean=lambda xs:sum(xs)/len(xs) if xs else None
    hell_share=mean(metric('hell_policy_share'));duo_share=mean(metric('duo_policy_share'))
    return dict(first=rows[0]['update'],last=rows[-1]['update'],n=n,current=current/n,current_extra=current_extra/n,versus=versus/n,versus_extra=versus_extra/n,
                human=hum/n,human_rate=hum_wins/hum if hum else None,hell=hell/n,hell_extra=hell_extra/n,duo=duo/n,duo_rate=duo_wins/duo if duo else None,
                versus_rate=weighted('versus_games','versus_win_rate'),hell_rate=weighted('cpp_hell_games','cpp_hell_win_rate'),
                hell_share=hell_share,duo_share=duo_share,hell_weight=mean(metric('hell_weight')),duo_weight=mean(metric('duo_weight')))


def opponent_section(data,marks,start):
    """Opponents per update (table) and the training win rates (chart from the evaluation epoch on)."""
    m=data['metrics'];recipe=data['status'].get('recipe') or {}
    versions=ygo_versions(data);current=versions[-1]['update'] if versions else 0
    mix=opponent_mix(m,current)
    items=['<h2 id="opponents">對手組成與訓練中的勝率</h2>']
    if mix:
        pct=lambda x:'—' if x is None else f'{x:.0%}' if x>=.1 else f'{x:.1%}'
        num=lambda x:f'{x:.1f}' if x<10 else f'{x:.0f}'
        own=None if mix['hell_share'] is None else 1-mix['hell_share']-(mix['duo_share'] or 0)
        hell=HELL_NAME if recipe.get('hell_net') else '舊地獄'
        rows=[('現在的自己',num(mix['current']),num(mix['current_extra']),pct(own),'—','左右兩方都是目前的模型',3),
              ('過去的自己',num(mix['versus']),num(mix['versus_extra']),None,pct(mix['versus_rate']),f'約 {recipe.get("versus_share",0):.0%} 的自我對局',0),
              ('人類收尾前局面',num(mix['human']),'—',None,pct(mix['human_rate']),
               ('雙方都由目前模型接手' if recipe.get('human_opponent')=='self' else '從人類牌譜的局面開局')+f'；約 {recipe.get("human_share",0):.0%} 的開局',0),
              (hell,num(mix['hell']),num(mix['hell_extra']),pct(mix['hell_share']),pct(mix['hell_rate']),
               f'資料加權約 {mix["hell_weight"]:.1f} 倍，目標 {recipe.get("hell_share",0):.0%}' if mix['hell_weight'] else '',1)]
        if recipe.get('duo_feed') or mix['duo']:
            rows.append(('雙模型（主模型＋搜尋）',num(mix['duo']),'—',pct(mix['duo_share']),pct(mix['duo_rate']),
                         (f'資料加權約 {mix["duo_weight"]:.1f} 倍（上限 {recipe.get("duo_weight_cap") or recipe.get("hell_weight_cap",8):g}），目標 {recipe.get("duo_share",0):.0%}；另用 CPU 打，局數受 CPU 限制'
                          if mix['duo_weight'] else ''),1))
        body=[]
        for name,g,extra,share,rate,note,span in rows:
            cell='' if share is None else f'<td class="num" rowspan="{span}">{share}</td>' if span>1 else f'<td class="num">{share}</td>'
            body.append(f'<tr><td>{e(name)}</td><td class="num">{g}</td><td class="num">{extra}</td>{cell}<td class="num">{rate}</td><td class="muted">{e(note)}</td></tr>')
        items+=[f'<p class="muted">第 {mix["first"]:,}～{mix["last"]:,} 次更新（{mix["n"]} 次）的平均。「佔策略梯度」是每次 PPO 更新裡各類資料的權重比例；'
                '自我對局類三種合計一個比例。勝率只算敵人 10 血的局，是訓練時照機率出手的勝率，不是正式驗證。</p>',
                '<table><thead><tr><th>對手</th><th>每次更新局數</th><th>其中敵人加血</th><th>佔策略梯度</th><th>我方勝率</th><th>說明</th></tr></thead><tbody>']+body+['</tbody></table>']
    def rolling(key_games,key_rate,window=100):
        """Rolling rate over the last `window` GAMES (not updates): validations pause the Hell training games for
        ~20 updates, and an update-count window would then average a few games and spike."""
        out=[]
        for k in range(len(m)):
            if m[k]['update']<start or not m[k].get(key_games):continue
            g=w=0.
            for r in reversed(m[:k+1]):
                n=r.get(key_games) or 0;g+=n;w+=(r.get(key_rate) or 0)*n
                if g>=window:break
            if g>=min(window,20):out.append((m[k]['update'],w/g,f'最近 {g:.0f} 局 {w:.0f} 勝'))
        return out
    series=[(f'對{HELL_NAME if recipe.get("hell_net") else "地獄"}','#2e9e6b',rolling('cpp_hell_games','cpp_hell_win_rate')),
            ('對雙模型（主模型＋搜尋）','#c9a227',rolling('duo_games','duo_win_rate')),
            ('對過去的自己','#eb6834',rolling('versus_games','versus_win_rate')),
            ('對囤牌型的過去自己','#7a5195',rolling('hoard_games','hoard_win_rate'))]
    series=[x for x in series if x[2]]  # 2026-11-30: series without data since the start (old Hell 0.5 s, hoarding) are left out
    items+=[f'<h3>訓練中的勝率（從第 {start:,} 次更新、換成現在的對手起）</h3>',
            '<p class="muted">每點向前累加完整更新批次到至少 100 局（資料不足時從 20 局開始畫，實際局數見滑鼠提示）；只算敵人 10 血的標準開局，中盤與加血局不算。'
            '這是訓練時照機率出手的勝率，不是正式驗證。</p>',
            line_chart(series,0,1,refs=[(.5,'50%')],xrange=(start,data['status'].get('updates',0)),marks=marks)]
    return items


def render_ygo(data):
    """2026-11-30 (user: 「目前的報告內容滿發散的，重新整理一次報告中的內容」): one order from the top -- where training stands,
    what is being tried now, the results, who it plays, the search, play concepts, learning health, settings and history.
    Charts run from the switch to the current opponent (evaluation epoch), not from the latest recipe version, so a recipe
    change no longer empties them; stale old-Hell / forced-try columns and series without data are left out."""
    s=data['status'];m=data['metrics'];vals=data['validations'];recipe=s.get('recipe') or {}
    versions=ygo_versions(data);marks=version_marks(versions)
    games=s.get('games') or {};streak=s.get('curriculum_streak') or {};target=read(data['root']/'ai_lab/target.json',{})
    need=target.get('curriculum_consecutive_passes',1)
    recent=m[-20:];hours=sum(r.get('batch_seconds',0) for r in recent)/3600
    rate=sum(r.get('games',0)+r.get('baseline_games',0)+r.get('cpp_hell_extra_games',0) for r in recent)/hours if hours else 0
    seconds=sum(r.get('batch_seconds',0) for r in recent)/len(recent) if recent else 0
    tips=current_tip_settings(s,m)
    shaping=recipe.get('shaping') or 0
    reward='以勝負為主'+(f'，另有係數 {shaping:g} 的局面潛勢引導' if shaping else '，沒有局面引導')
    neural=bool(recipe.get('eval_opponent'));opponent=HELL_NAME if neural else '舊地獄'
    cpp_eval=recipe.get('eval_backend')=='cpp-cuda'
    epoch=max((data['focus'].get('rules_epoch') or {}).get('start_update',0),(data['focus'].get('evaluation_epoch') or {}).get('start_update',0))
    if not epoch and vals:epoch=vals[0]['update']
    now_update=s.get('updates',0)
    # --- header and where training stands
    opponents=['現在的自己',f'過去的自己（約 {recipe.get("versus_share",0):.0%}）']
    if recipe.get('human_share'):opponents.append(f'人類收尾前局面（約 {recipe["human_share"]:.0%} 的開局）')
    if recipe.get('hell_net') or recipe.get('cpp_hell_threads'):opponents.append(f'{opponent if recipe.get("hell_net") else "C++ 舊地獄"}（佔策略梯度 {recipe.get("hell_share",0):.0%}）')
    if recipe.get('duo_feed'):opponents.append(f'雙模型＝主模型＋搜尋（目標佔策略梯度 {recipe.get("duo_share",0):.0%}）')
    toc=[('now','目前在試的調整'),('validation','正式驗證'),('ruler','固定量尺'),('opponents','對手組成與訓練勝率'),('teacher','搜尋當老師'),
         ('human-learning-results','概念測驗與中盤接手'),('concept-table','概念對照表'),('tips','玩家提示'),('health','學習診斷'),('settings','設定與紀錄')]
    items=[f'<h1>宣戰訓練報告</h1><p class="muted">最後更新：{datetime.now(TZ):%Y-%m-%d %H:%M:%S}（台灣時間）｜本頁每 15 秒重新載入。</p>',
           f'<div class="banner"><b>目標：</b>5 血對{opponent} 10 血，獨立勝率至少 80%（{ladder(data["root"])} 血逐級晉級，每級要連續 {need} 次正式驗證都達 80%，最後封存 80 局驗收）。<br>'
           f'<b>對手：</b>{"、".join(e(x) for x in opponents)}。<br>'
           f'<b>方法：</b>C++ 引擎同時跑數百局、GPU 整批推論；獎勵{reward}；玩家提示不直接加報酬：{e(tips["text"])}。</div>']
    last=s.get('last_validation') or {};lv=(last.get('summary') or {})
    recent_vals=vals[-8:];rv_games=sum(v['summary']['games'] for v in recent_vals)
    rv=sum(v['summary']['wins'] for v in recent_vals)/rv_games if rv_games else None
    ruler=s.get('ruler') or []
    if data['focus'].get('evaluation_epoch'):
        ruler=[r for r in ruler if r.get('evaluation_protocol','python-wall4-cpu-v1')==data['focus']['evaluation_epoch']['protocol']]
    passes=streak.get('passes',0) if streak.get('hp')==s.get('current_hp') else 0
    items+=['<div class="cards">',
            f'<div><span>目前階段</span><strong>{s.get("current_hp","—")} 血，連過 {passes} / {need}</strong><span class="muted">對手 10 血；已通過：{"、".join(str(x) for x in s.get("completed_stage_hps") or []) or "尚無"}</span></div>',
            f'<div><span>正式驗證（最近 {len(recent_vals)} 次平均）</span><strong>{"—" if rv is None else f"{rv:.1%}"}</strong><span class="muted">最近一次 {record_text(lv) if lv else "尚無"}'
            f'{"（第 "+format(last.get("update"),",")+" 次更新）" if lv else ""}；門檻 80%</span></div>',
            f'<div><span>固定量尺（最近一次）</span><strong>{ruler[-1]["wins"]}/{ruler[-1]["games"]}</strong><span class="muted">第 {ruler[-1]["update"]:,} 次更新；前幾次 {"、".join(str(r["wins"]) for r in ruler[-4:-1]) or "—"}</span></div>' if ruler else
            '<div><span>固定量尺</span><strong>尚無</strong></div>',
            f'<div><span>訓練速度</span><strong>{3600/seconds if seconds else 0:,.0f} 次更新／小時</strong><span class="muted">每次約 {seconds:.0f} 秒、{rate:,.0f} 局／小時；累計 {now_update:,} 次更新、{sum(games.values()):,} 局；'
            f'狀態：{e(phase_name(s.get("status","—")))}{"" if data["running"] else "（未執行）"}</span></div></div>']
    pending=s.get('pending_validation')
    if pending:
        active=data.get('evaluation_active') or {};complete=active.get('status')=='complete';done=active.get('done',pending['done'])
        items+=[f'<p>{"工作程序已完成，等待主訓練提交：" if complete else "正在進行："}<b>{e(pending["label"])}</b>（{done}/{pending["total"]} 局）。</p>']
    items+=['<nav class="toc">'+''.join(f'<a href="#{k}">{e(t)}</a>' for k,t in toc)+'</nav>']
    # --- what is being tried now
    items+=version_compare(data,versions)
    # --- results
    items+=[f'<h2 id="validation">正式驗證（對{e(opponent) if neural else "舊地獄每步 4 秒"}、96 局）</h2>',
            f'<p class="muted">從第 {epoch:,} 次更新（換成現在的對手）起；每 {recipe.get("eval_every",40)} 次更新一次，77 勝以上算達標，連續 {need} 次才降 1 血。'
            '評的是權重的移動平均（約最近 200 次更新），所以改設定後約 200 次更新內仍混有舊設定的權重。</p>']
    points=[(v['update'],v['summary']['win_rate'],f'第 {v["update"]} 次更新、{v["hp"]} 血：{v["summary"]["wins"]}/{v["summary"]["games"]}') for v in vals if v['update']>=epoch]
    avg=[]
    for k in range(len(points)):
        window=points[max(0,k-7):k+1]
        if len(window)==8:avg.append((points[k][0],sum(p[1] for p in window)/8,f'第 {points[k][0]} 次更新為止 8 次平均 {sum(p[1] for p in window)/8:.1%}'))
    items+=[line_chart([('每次','#2a78d6',points),('8 次平均','#172c39',avg)],0,1,refs=[(.8,'降血門檻 80%')],xrange=(epoch,now_update),marks=marks)]
    if vals:
        items+=['<table><thead><tr><th>#</th><th>更新</th><th>血量</th><th>勝／局</th><th>95% 區間</th><th>結論</th></tr></thead><tbody>']
        for v in reversed(vals[-10:]):
            q=v['summary'];low,high=q['wilson95'];verdict='達標' if v.get('passed') else '未達'
            if v.get('advanced'):verdict+=f'，降到 {v.get("hp_after")} 血'
            items+=[f'<tr><td>{v.get("number")}</td><td>{v["update"]}</td><td>{v["hp"]}</td><td>{record_text(q)}</td><td>{low:.0%}～{high:.0%}</td><td>{e(verdict)}</td></tr>']
        items+=['</tbody></table>']
    items+=[f'<h2 id="ruler">固定量尺（同一組 96 局、10 血對 10 血、{"對"+e(HELL_NAME) if neural else "4 秒"}）</h2>',
            f'<p class="muted">每次都用同一批牌局，最適合看趨勢；從第 {epoch:,} 次更新起（換對手之前對舊地獄的量尺最後約 86～92/96，不能直接比較）。</p>',
            line_chart([('量尺','#2a78d6',[(r['update'],r['win_rate'],f'{r["wins"]}/{r["games"]}') for r in ruler if r['update']>=epoch])],0,1,
                       xrange=(epoch,now_update),label_last=True,marks=marks)]
    if ruler:
        items+=['<table><thead><tr><th>更新</th><th>勝／局</th><th>勝率</th><th>95% 區間</th></tr></thead><tbody>']
        for r in reversed(ruler[-8:]):
            low,high=r['wilson95']
            items+=[f'<tr><td>{r["update"]}</td><td>{r["wins"]}/{r["games"]}</td><td>{r["win_rate"]:.1%}</td><td>{low:.0%}～{high:.0%}</td></tr>']
        items+=['</tbody></table>']
    nxt=(now_update//recipe.get('ruler_every',100)+1)*recipe.get('ruler_every',100) if recipe.get('ruler_every') else None
    if nxt:items+=[f'<p class="muted">下一次固定量尺：第 {nxt:,} 次更新（與正式驗證同時到期時排隊，依序跑完）。</p>']
    # --- opponents, the search, play concepts
    items+=opponent_section(data,marks,epoch)
    items+=teacher_section(data,marks)
    items+=render_learning_reports(data.get('learning_reports'),e,continuous_only=CONTINUOUS_ONLY)
    items+=concept_section(data)
    items+=guided_section(data,marks)
    if not CONTINUOUS_ONLY:
        items+=attribution_section(data)
        items+=signal_pilot_section(data)
    # --- learning health
    floor=recipe.get('entropy_floor')
    items+=['<h2 id="health">學習診斷</h2>',
            '<p class="muted">探索程度（entropy）越低，模型越只走同一種下法；虛線數字是版本變更。'
            f'{f"熵低於下限 {floor} 時，探索獎勵會自動調高（第二張圖）。" if floor else ""}</p>',
            line_chart([('探索程度 entropy','#2a78d6',[(r['update'],r['metrics'].get('entropy',0),f'{r["metrics"].get("entropy",0):.3f}') for r in m if r.get('metrics')])],0,1,fmt='{:.2f}',
                       refs=[(floor,f'熵下限 {floor}')] if floor else (),marks=marks)]
    bonus=[(r['update'],r['entropy_bonus'],f'{r["entropy_bonus"]:.4f}') for r in m if r.get('entropy_bonus') is not None]
    if bonus:
        items+=[line_chart([('探索獎勵係數','#7a5195',bonus)],0,max(.06,max(y for _,y,_ in bonus)),fmt='{:.3f}',
                           refs=[(recipe.get('entropy'),f'基本 {recipe.get("entropy")}')]+([(recipe['entropy_max'],f'上限 {recipe["entropy_max"]}')] if recipe.get('entropy_max') else []),
                           xrange=(bonus[0][0]-1,now_update),label_last=True,marks=marks)]
    items+=[line_chart([('勝負估計誤差','#eb6834',[(r['update'],r['metrics'].get('value_loss',0),f'{r["metrics"].get("value_loss",0):.3f}') for r in m if r.get('metrics')])],0,.6,fmt='{:.2f}',marks=marks)]
    items+=['<h3>最近的更新</h3><table><thead><tr><th>更新</th><th>時間</th><th>耗時</th><th>自我對局</th><th>地獄局</th><th>雙模型局</th><th>雙模型份量</th><th>訓練樣本</th>'
            '<th>對過去自己</th><th>熵</th><th>KL</th></tr></thead><tbody>']
    for r in reversed(m[-10:]):
        x=r.get('metrics') or {};vr=r.get('versus_win_rate');ent=x.get('entropy');kl=x.get('approx_kl');share=x.get('duo_policy_share')
        items+=[f'<tr><td>{r["update"]}</td><td>{e(r["time"][11:16])}</td><td>{r.get("batch_seconds",0):.0f} 秒</td><td>{r.get("games",0)}</td>'
                f'<td>{(r.get("cpp_hell_games") or 0)+(r.get("cpp_hell_extra_games") or 0)}</td><td>{r.get("duo_games") or 0}</td><td>{"—" if share is None else f"{share:.1%}"}</td>'
                f'<td>{r.get("rows",0):,}</td><td>{"—" if vr is None else f"{vr:.0%}"}</td><td>{"—" if ent is None else f"{ent:.3f}"}</td><td>{"—" if kl is None else f"{kl:.4f}"}</td></tr>']
    items+=['</tbody></table>']
    # --- settings and history
    day=recipe.get('day_cpp_threads') or recipe.get('day_hell_threads')
    if recipe.get('hell_net'):
        hell_text=(f'；{HELL_NAME}（每步選最高分）同時 {recipe.get("cpp_hell_concurrent")} 局，每次更新最多取 {recipe.get("cpp_hell_backlog")} 局、佔策略梯度 {recipe.get("hell_share",0):.0%}'
                   f'（每列最多 {recipe.get("hell_weight_cap",8):g} 倍）')
    elif recipe.get('cpp_hell_threads'):
        hell_text=f'；C++ 舊地獄同時 {recipe.get("cpp_hell_concurrent")} 局（虛擬時鐘預算 {recipe.get("cpp_hell_budget",.5)} 秒）'
    else:
        hell_text=f'；背景 {recipe.get("baseline_workers")} 個程序對舊地獄（每步 {recipe.get("baseline_budget")} 秒）'
    threads=(f'白天自我對局 {recipe.get("day_cpp_threads") or "依 CPU 預算"} 條、地獄局 {recipe.get("day_hell_threads") or recipe.get("cpp_hell_threads")} 條 C++ 執行緒；'
             '平日 18:00～02:00 全部程序合計限用一半 CPU，自動減少' if day else
             f'地獄局 {recipe.get("cpp_hell_threads")} 條 C++ 執行緒，自我對局依 CPU 預算；平日 18:00～02:00 全部程序合計限用一半 CPU' if recipe.get('cpp_hell_threads') else '')
    rules=(s.get('rules') or {}).get('version','—')
    migration=data.get('migration');rules_link=''
    if migration:
        report=data['root']/'docs/V1120_WORK.md'
        rules_link=f'；<a href="{quote(str(report.relative_to(data["root"].parent)).replace(chr(92),"/"))}">規則修正與驗證紀錄</a>'
    finished=sorted([v for v in vals+data.get('rulers',[]) if v.get('backend_stats')],key=lambda v:v['update'])
    stats=finished[-1]['backend_stats'] if finished else {}
    eval_text=(f'每 {recipe.get("eval_every")} 次更新正式驗證一次、每 {recipe.get("ruler_every")} 次跑固定量尺；'
               +(f'規則由 C++ 結算，受測模型與{HELL_NAME}在獨立 GPU 程序批次推論、每步選分數最高的選項，每個選擇另以 CPU 精度核對；驗證用 {recipe.get("eval_workers")} 條 C++ 執行緒、GPU 同時 {recipe.get("eval_concurrent")} 局，不寫入訓練資料'
                 if cpp_eval else '正式驗證與固定量尺另用程序跑，不寫入訓練資料')
               +(f'；最近一批 {stats.get("done",0)} 局 {stats.get("seconds",0):.0f} 秒' if stats else ''))
    items+=['<h2 id="settings">設定與紀錄</h2><table><tbody>',
            f'<tr><td>學習</td><td>學習率 {recipe.get("learning_rate")}、探索 {recipe.get("entropy")}'
            f'{"（熵下限 "+str(recipe["entropy_floor"])+"：低於下限時自動調高，最高 "+str(recipe.get("entropy_max"))+"）" if recipe.get("entropy_floor") else ""}'
            f'、每批 {recipe.get("epochs")} 遍 × {recipe.get("minibatch")} 筆、勝負估計權重 {recipe.get("value_weight")}（額外練 {recipe.get("value_epochs")} 遍）、PPO 裁切 {recipe.get("clip")}</td></tr>',
            f'<tr><td>對局</td><td>每次更新 {recipe.get("games_per_update")} 局 C++（同時 {recipe.get("concurrent")} 局，其中約 {recipe.get("versus_share",0):.0%} 對過去的自己'
            f'{"、約 "+format(recipe["human_share"],".0%")+" 從人類收尾前局面開局" if recipe.get("human_share") else ""}）{hell_text}</td></tr>',
            *([f'<tr><td>雙模型對手</td><td>另用 CPU 跑「主模型＋搜尋（只在自己回合往後看一回合）」當對手的整局，我方照最新存檔抽樣出手；'
               f'每次更新最多取 {recipe.get("duo_backlog")} 局、存檔落後超過 {recipe.get("duo_max_age")} 次更新的不用，加權到約佔策略梯度 {recipe.get("duo_share",0):.0%}'
               f'（每列最多 {recipe.get("duo_weight_cap") or recipe.get("hell_weight_cap",8):g} 倍）；正式驗證進行時暫停</td></tr>'] if recipe.get('duo_feed') else []),
            *([f'<tr><td>CPU</td><td>{threads}</td></tr>'] if threads else []),
            f'<tr><td>血量</td><td>{"約 "+format(recipe["enemy_hp_share"],".0%")+" 的訓練對局讓敵人加血（上限：目前血量 − 4，至少 2），模型維持目前這一級的血量；正式驗證永遠敵人 10 血" if recipe.get("enemy_hp_share") else "訓練對局都是目前這一級的考試條件（敵人 10 血）"}</td></tr>',
            f'<tr><td>評分與權重</td><td>{"優勢由訓練專用的完整資訊價值網路計算（只用來評分，策略網路輸入不變）" if recipe.get("critic")=="full" else "優勢由策略網路自己的價值頭計算"}'
            f'{"；正式驗證與量尺評權重的移動平均（每次更新 "+str(recipe["ema"])+"）" if recipe.get("ema") else ""}</td></tr>',
            f'<tr><td>玩家提示</td><td>{e(tips["text"])}；提示不直接加報酬。</td></tr>',
            f'<tr><td>評估</td><td>{e(eval_text)}；<a href="prototype/docs/CPP_GPU_EVALUATION.md">C++／GPU 驗證說明</a></td></tr>',
            f'<tr><td>規則</td><td>{e(rules)}（C++ 移植版已驗證與 Python 逐步一致）{rules_link}</td></tr>',
            f'<tr><td>起點</td><td>{e(s.get("init_from") or "—")}</td></tr>',
            network_row(s),'</tbody></table>']
    if versions:
        items+=[f'<details><summary>版本紀錄（共 {len(versions)} 版；編號對應圖上的虛線）</summary>',
                '<p class="muted">每次改設定（重新啟動時生效）；「技術細節」是設定檔裡改動的項目（舊值 → 新值）。</p>',
                '<table><thead><tr><th>#</th><th>從第幾次更新後</th><th>時間</th><th>內容</th><th>技術細節</th></tr></thead><tbody>']
        for v in reversed(versions):
            detail='、'.join(f'{k}: {"—" if a is None else a} → {"—" if b is None else b}' for k,(a,b) in v['changes'].items())
            items+=[f'<tr><td>{v["number"]}</td><td>{v["update"]}</td><td>{e(v.get("at") or "—")}</td><td>{e(v["label"])}</td><td class="muted">{e(detail or "—")}</td></tr>']
        items+=['</tbody></table></details>']
    notices=data['focus'].get('notices',[])
    if len(notices)>1:
        items+=[f'<details><summary>歷史事件紀錄（{len(notices)-1} 則，新的在上；當時狀態，現行設定以上方為準）</summary>']
        items+=[f'<p class="muted">{e(notice)}</p>' for notice in notices[1:]]
        items+=['</details>']
    audit=data['root']/'docs/REPORT_CONTENT_AUDIT_20261112.md'
    if audit.exists():items+=['<p class="muted"><a href="prototype/docs/REPORT_CONTENT_AUDIT_20261112.md">報告內容校核紀錄（2026-11-12）</a></p>']
    style=('body{font:16px/1.7 "Segoe UI","Microsoft JhengHei",sans-serif;margin:0;background:#f2f5f8;color:#172c39}main{max-width:1120px;margin:30px auto;padding:30px;background:white;border-radius:16px}'
           'h1{margin-top:0}h2{margin-top:36px;border-bottom:1px solid #dae3e9;padding-bottom:6px;scroll-margin-top:12px}h3{margin-top:24px}.muted{color:#587080;font-size:14px}'
           '.banner{background:#e6f0fb;border-left:5px solid #2367a5;padding:15px}.note{background:#fff8e6;border-left:4px solid #c9a227;padding:10px 14px;font-size:15px}'
           '.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin-top:22px}.cards div{background:#f0f5f7;border-radius:10px;padding:16px}'
           '.cards span,.cards strong{display:block}.cards strong{font-size:22px;margin-top:6px}'
           '.toc{display:flex;flex-wrap:wrap;gap:6px 14px;margin:18px 0 0;padding:10px 14px;background:#f6f8fa;border-radius:10px;font-size:14px}.toc a{color:#2367a5;text-decoration:none}.toc a:hover{text-decoration:underline}'
           'table{border-collapse:collapse;width:100%;font-size:14px;margin:10px 0}th,td{padding:9px;text-align:left;border-bottom:1px solid #dde5eb;vertical-align:top}th{background:#f2f6f9}td.num{white-space:nowrap}'
           'details{margin:12px 0}summary{cursor:pointer;font-weight:600;color:#2367a5}'
           '.chart{width:100%;height:auto;max-width:760px;display:block}.tick{font-size:11px;fill:#52514e}.legend{font-size:14px}.legend span{margin-right:16px;white-space:nowrap}'
           '.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}.marktext{font-size:10px;fill:#8a6d3b;font-weight:600}'
           '.good{color:#1d7a46;font-weight:600}.bad{color:#b4462d;font-weight:600}@media(max-width:650px){main{margin:0;padding:16px}table{display:block;overflow:auto;white-space:nowrap}}')
    return '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="15"><title>宣戰訓練報告</title><style>'+style+'</style></head><body><main>'+''.join(items)+'</main></body></html>'


CODE=hashlib.sha256(Path(__file__).read_bytes()+Path(__file__).with_name('learning_report_section.py').read_bytes()).hexdigest()  # layout changes redraw even when data did not change


def stable_ygo(data):
    """The ygo report data without what changes on its own between training results (2026-11-10, user: rewrite the file
    only when there is a new training result): another watcher's heartbeat (every ~15 s) and the progress counter of a
    running evaluation. A 1.3 MB page rewritten every ~20 s kept reloading in the VS Code editor until the window ran
    out of memory. The page still shows these values; they refresh with the next training update."""
    data=copy.deepcopy(data)
    watcher=(data.get('learning_reports') or {}).get('watcher')
    if isinstance(watcher,dict):watcher.pop('heartbeat',None)
    guardian=data.get('guardian')
    if isinstance(guardian,dict):guardian.pop('updated',None)
    pending=(data.get('status') or {}).get('pending_validation')
    if isinstance(pending,dict):pending.pop('done',None)
    # The CUDA worker updates its heartbeat after each step. Redraw on actual
    # training/evaluation commits, not this transient progress stream.
    data.pop('evaluation_active',None)
    return data


def refresh(root=ROOT):
    root=Path(root).resolve();focus=read(root/'ai_lab/reporting/focus.json')
    if focus and focus.get('mode')=='ygo':
        data=collect_ygo(root,focus)
        digest=hashlib.sha256((CODE+str(CONTINUOUS_ONLY)+json.dumps(stable_ygo(data),default=str,sort_keys=True,ensure_ascii=False)).encode()).hexdigest()
        folder=root/'ai_lab/reporting';folder.mkdir(parents=True,exist_ok=True);state=read(folder/'state.json',{});output=root.parent/NAME
        if state.get('digest')!=digest or not output.exists():
            atomic(output,render_ygo(data));atomic(folder/'state.json',json.dumps(dict(digest=digest,updated=datetime.now(TZ).isoformat(),output=str(output)),ensure_ascii=False,indent=2))
        return output
    rounds=focus and focus.get('mode')=='rounds'
    data=collect_rounds(root,focus) if rounds else collect_focus(root,focus) if focus else collect(root)
    # Generated timestamp is presentation only; do not rewrite unchanged data.
    digest=hashlib.sha256((CODE+json.dumps(data,default=str,sort_keys=True,ensure_ascii=False)).encode()).hexdigest()
    folder=root/'ai_lab/reporting';folder.mkdir(parents=True,exist_ok=True);state=read(folder/'state.json',{})
    output=root.parent/NAME
    if state.get('digest')!=digest or not output.exists():
        atomic(output,render_rounds(data) if rounds else render_focus(data) if focus else render(data));atomic(folder/'state.json',json.dumps(dict(digest=digest,updated=datetime.now(TZ).isoformat(),output=str(output)),ensure_ascii=False,indent=2))
    return output


def ensure_running(root=ROOT):
    root=Path(root).resolve();folder=root/'ai_lab/reporting';folder.mkdir(parents=True,exist_ok=True)
    refresh(root)
    if busy(folder/'report.lock'):return None
    with (folder/'stdout.log').open('a',encoding='utf-8') as out,(folder/'stderr.log').open('a',encoding='utf-8') as err:
        return subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'watch','--root',str(root)],cwd=root,
                                stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0).pid


def watch(root=ROOT,interval=5):
    folder=Path(root)/'ai_lab/reporting';folder.mkdir(parents=True,exist_ok=True)
    try:
        with RunLock(folder/'report.lock'):
            while True:
                try:refresh(root)
                except (OSError,ValueError,KeyError) as exc:
                    atomic(folder/'last-error.json',json.dumps(dict(at=datetime.now(TZ).isoformat(),error=str(exc)),ensure_ascii=False))
                time.sleep(interval)
    except RuntimeError:return  # Another observer already owns this workspace.


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('once','watch','start'),default='once',nargs='?')
    parser.add_argument('--root',type=Path,default=ROOT);args=parser.parse_args()
    if args.action=='watch':watch(args.root)
    elif args.action=='start':print('報告：',refresh(args.root));print('新增程序：',ensure_running(args.root))
    else:print(refresh(args.root))
