"""Half-hour local training inspections; queue reports to the existing conversation only.

This observer never starts/stops training, changes a recipe, loads model tensors or
touches the live game. The agent diagnoses actionable incidents under its skill.
"""
import argparse
from datetime import datetime,timezone,timedelta
import html
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

import psutil

PROTO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROTO))
from rl_duel.locking import RunLock

WORKSPACE=PROTO.parent
FOLDER=PROTO/'ai_lab/reporting/inspection'
TZ=timezone(timedelta(hours=8))
SKILL=Path.home()/'.codex'/'skills'/'xuanzhan-training'/'SKILL.md'


def read(path,default=None):
    for attempt in range(20):
        try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except FileNotFoundError:return default
        except PermissionError:
            if attempt==19:raise
            time.sleep(.05)  # Windows may briefly deny reads during atomic replacement.


def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    try:
        for attempt in range(20):
            try:temporary.replace(path);break
            except PermissionError:
                if attempt==19:raise
                time.sleep(.05)
    finally:temporary.unlink(missing_ok=True)


def stamp(at=None):return datetime.fromtimestamp(time.time() if at is None else at,TZ).isoformat(timespec='seconds')


def busy(path):
    if not Path(path).exists():return False
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def tail_metrics(path,limit=200):
    if not path.exists():return []
    with path.open('rb') as handle:
        size=handle.seek(0,2);offset=max(0,size-3_000_000);handle.seek(offset)
        lines=handle.read().splitlines()
    if offset:lines=lines[1:]
    rows=[]
    for line in lines[-limit:]:
        try:rows.append(json.loads(line))
        except (ValueError,UnicodeDecodeError):continue  # an in-flight final append
    return rows


def resolve_run(workspace=WORKSPACE):
    workspace=Path(workspace).resolve();proto=workspace/'prototype'
    focus=read(proto/'ai_lab/reporting/focus.json',{})
    if focus.get('mode')=='ygo':
        run=Path(focus['run']).resolve();run.relative_to((workspace/'sim/runs').resolve())
        lock=run.parent/(run.name+'.lock')
    elif focus.get('mode')=='rounds':
        raise ValueError('目前焦點已切換為大輪次；需核對新的進度來源，不能沿用 ygo 數字')
    else:
        pointer=read(proto/'ai_lab/neural/latest-run.json',{})
        run=Path(pointer['directory']).resolve();run.relative_to((proto/'ai_lab/neural').resolve())
        lock=run/'run.lock'
    return run,lock,focus


def collect(workspace=WORKSPACE,previous=None,at=None):
    workspace=Path(workspace);at=time.time() if at is None else at
    run,lock,focus=resolve_run(workspace);status=read(run/'status.json',{})
    if not status:raise ValueError('找不到主實驗 status.json')
    last=status.get('last_update') or {};metrics=tail_metrics(run/'metrics.jsonl');recent=metrics[-10:]
    live=busy(lock)
    manual=(status.get('status') in ('paused_by_user','stopped_by_user') or
            any(p.exists() for p in (run/'stop.request',run/'automation/stop.request')))
    if manual and not last.get('metrics') and metrics:last=metrics[-1]
    report=workspace/'宣戰訓練報告.html';warnings=[]
    age=max(0,at-(run/'status.json').stat().st_mtime)
    if not live and not manual:warnings.append('訓練寫入鎖未被持有；需核對程序及使用者停止意圖，不可直接重啟')
    if live and age>900:warnings.append('訓練狀態超過 15 分鐘未更新，需區分驗證等待、排程暫停或停滯')
    report_age=max(0,at-report.stat().st_mtime) if report.exists() else None
    if not report.exists():warnings.append('最外層訓練報告不存在')
    elif report_age>300 and age<180:warnings.append('訓練有更新，但最外層報告超過五分鐘未刷新')
    for key in ('failures','baseline_errors','cpp_hell_failures'):
        if last.get(key,0):warnings.append(f'最新訓練批次 {key}={last[key]}，不能當正常勝局')
    for key in ('policy_loss','value_loss','entropy','approx_kl','gradient_norm'):
        value=(last.get('metrics') or {}).get(key)
        if isinstance(value,(float,int)) and not math.isfinite(value):warnings.append('最新學習數值不是有限值：'+key)
    validation=status.get('last_validation') or {};summary=validation.get('summary') or {}
    if summary.get('errors') or summary.get('unfinished'):warnings.append('最近正式驗證有錯誤或未完成；不得據此晉級')
    old=previous if previous and previous.get('run')==str(run) else None
    delta=None
    if old:
        delta=dict(updates=status.get('updates',0)-old.get('updates',0),
                   games=sum(status.get('games',{}).values())-sum(old.get('games',{}).values()),
                   minutes=round(max(0,at-old['at'])/60,1),
                   new_validation=validation.get('number')!=(old.get('validation') or {}).get('number'))
        if delta['updates']<0:warnings.append('更新次數倒退；需核對是否更換模型或資料來源')
    advised=picked=0
    for row in recent:
        for group in ('cpp','hell'):
            g=(row.get('guided') or {}).get(group) or {}
            advised+=g.get('advised_rows',0);picked+=g.get('chose_avoided',0)
    latest_metrics=last.get('metrics') or {}
    gpu=None
    executable=shutil.which('nvidia-smi')
    if executable:
        try:
            result=subprocess.run([executable,'--query-gpu=name,utilization.gpu,memory.used,memory.total','--format=csv,noheader,nounits'],
                capture_output=True,text=True,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            if result.returncode==0:gpu=result.stdout.strip()[:300]
        except (OSError,subprocess.TimeoutExpired):pass
    return dict(at=at,time=stamp(at),run=str(run),name=status.get('name',run.name),status=status.get('status'),
                training_lock_held=live,manual_stop=manual,status_age_seconds=round(age),
                updates=status.get('updates'),games=status.get('games',{}),samples=status.get('samples'),
                hp=status.get('current_hp'),completed=status.get('completed_stage_hps',[]),
                certified=status.get('certified',False),validation=validation,pending_validation=status.get('pending_validation'),
                ruler=(status.get('ruler') or [])[-1:],delta=delta,recipe=status.get('recipe') or {},
                recent=dict(batches=len(recent),batch_seconds=last.get('batch_seconds'),rows=last.get('rows'),
                            policy_lag=last.get('policy_lag'),entropy=latest_metrics.get('entropy'),
                            kl=latest_metrics.get('approx_kl'),clip_fraction=latest_metrics.get('clip_fraction'),
                            value_loss=latest_metrics.get('value_loss'),advice_weight=latest_metrics.get('advice_weight'),
                            advised=advised,chose_avoided=picked,avoided_rate=picked/advised if advised else None,
                            avoided_mass=latest_metrics.get('avoided_mass')),
                report_age_seconds=None if report_age is None else round(report_age),gpu=gpu,warnings=warnings,
                conclusion='使用者已暫停訓練；不重啟' if status.get('status')=='paused_by_user' else
                           '使用者已停止訓練；不重啟' if manual else '需核對異常' if warnings else '未發現明顯執行異常；棋力仍看獨立驗證')


def markdown(s):
    v=s.get('validation') or {};summary=v.get('summary') or {};r=s['recent'];delta=s.get('delta')
    percent=lambda value:'—' if value is None else f'{value:.1%}'
    text=[f'# 宣戰半小時巡檢：{s["time"]}', '',f'**{s["conclusion"]}**','',
          f'- 主實驗：{s["name"]}；狀態 `{s["status"]}`，訓練寫入鎖：{"持有" if s["training_lock_held"] else "未持有"}。',
          f'- 第 {s["updates"]:,} 次更新；累計 {sum(s["games"].values()):,} 局；目前 {s["hp"]} 血對舊版 10 血。']
    if delta:text.append(f'- 距前次 {delta["minutes"]} 分鐘：更新 +{delta["updates"]:,}、對局 +{delta["games"]:,}；'+('有新正式驗證。' if delta['new_validation'] else '沒有新正式驗證結果。'))
    if summary:text.append(f'- 最近正式驗證：第 {v.get("number")} 次／更新 {v.get("update")}，{summary.get("wins")}/{summary.get("games")}（{percent(summary.get("win_rate"))}），錯誤 {summary.get("errors",0)}、未完成 {summary.get("unfinished",0)}。')
    text += [f'- {"暫停／停止前最後一批" if s["manual_stop"] else "最新批次"} {r["batch_seconds"]} 秒；entropy {r["entropy"]}；KL {r["kl"]}；裁切比例 {percent(r["clip_fraction"])}。',
             f'- 最近 {r["batches"]} 次更新：不建議選項選取 {r["chose_avoided"]:,}/{r["advised"]:,}（{percent(r["avoided_rate"])}）；最新更新時的機率質量 {percent(r["avoided_mass"])}。',
             f'- GPU 快照（名稱、使用率 %、已用／總顯存 MiB）：{s["gpu"] or "未取得；不據此判定訓練失敗"}。','',
             '## 判讀','', '這是執行健康巡檢，不是新一輪勝率驗證。訓練混合勝率、提示服從率、單批 KL 與 GPU 使用率均不能單獨證明棋力改善；不得因此擅自降低驗收門檻。','']
    if s['warnings']:text += ['## 待核對項目','']+['- '+w for w in s['warnings']]+['']
    text += ['資料來源：'+s['run']+'；詳細進度見工作區最外層「宣戰訓練報告.html」。','']
    return '\n'.join(text)


def render_latest(folder,workspace,s):
    folder=Path(folder);workspace=Path(workspace);body=markdown(s)
    # 2026-11-14: the inspection pages live with the maintenance records, not in the workspace root
    home=workspace/'文件/維護紀錄';home.mkdir(parents=True,exist_ok=True)
    (home/'宣戰巡檢回報.md').write_text(body,encoding='utf-8')
    records=[]
    for path in sorted((folder/'reports').glob('*.json'),reverse=True)[:48]:
        item=read(path,{});d=item.get('delta') or {};v=(item.get('validation') or {}).get('summary') or {}
        records.append('<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in
            (item.get('time'),item.get('updates'),d.get('updates','—'),d.get('games','—'),
             str(v.get('wins','—'))+'/'+str(v.get('games','—')),item.get('conclusion')) )+'</tr>')
    page='<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="60"><title>宣戰半小時巡檢</title><style>body{font:16px/1.8 Segoe UI,Microsoft JhengHei,sans-serif;background:#f1f4f1;color:#203c31;margin:0}main{max-width:1080px;margin:24px auto;padding:26px;background:white;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid #d9e3da;padding:8px;text-align:left}.table{overflow-x:auto}a{color:#14664a}@media(max-width:650px){main{margin:0;padding:16px}}</style><main><h1>宣戰半小時巡檢</h1><p>每 30 分鐘記錄一次，頁面每分鐘重載。電腦與本機巡檢程序須持續運作。</p><pre>'+html.escape(body)+'</pre><p><a href="../../宣戰訓練報告.html">完整訓練報告</a> · <a href="../../宣戰訓練原理.html">訓練原理</a></p><h2>最近 48 次巡檢</h2><div class="table"><table><thead><tr><th>時間</th><th>更新</th><th>新增更新</th><th>新增對局</th><th>最近驗證</th><th>判讀</th></tr></thead><tbody>'+''.join(records)+'</tbody></table></div></main></html>'
    target=home/'宣戰巡檢回報.html';temp=target.with_suffix('.tmp');temp.write_text(page,encoding='utf-8');temp.replace(target)


def take_snapshot(folder=FOLDER,workspace=WORKSPACE):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    previous=read(folder/'latest.json');snapshot=collect(workspace,previous)
    identifier=datetime.fromtimestamp(snapshot['at'],TZ).strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]
    path=folder/'reports'/(identifier+'.json');snapshot['id']=identifier
    write(path,snapshot);write(folder/'latest.json',snapshot)
    path.with_suffix('.md').write_text(markdown(snapshot),encoding='utf-8')
    render_latest(folder,workspace,snapshot)
    return path,snapshot


def queue(config,path,identifier,test=False):
    if test:
        prompt=('宣戰半小時巡檢的通知送達測試。請只確認本對話已收到通知，並繼續目前設定與驗證巡檢排程的工作；'
                '不要啟動第二個巡檢程序或訓練，不改模型參數。此次快照：'+str(path)+'。')
    else:
        prompt=(f'使用 $xuanzhan-training，先讀取 {config["skill"]}。這是使用者已授權的每半小時宣戰訓練巡檢回報，'
                f'巡檢 ID：{identifier}，快照：{path}。先確認 {path.parent.parent / "config.json"} 仍啟用且綁定本對話；'
                '若已停用只確認取消，不繼續巡檢。讀取目前 focus 指向的主訓練及最近獨立驗證，'
                '向使用者簡短回報過去半小時新增更新／局數、讓血階段、驗證勝率、錯誤、效能及不建議選項趨勢；'
                '區分新證據與舊結果，不以混合訓練勝率宣稱棋力進步。異常先依 skill 診斷並修復、驗證、寫報告；'
                '確實無法解決才記錄 needs_user 並提最少問題。不要另開代理、不要重複啟動程序；'
                '不得更動凍結基準或降低驗收標準，不重啟線上遊戲，不自動部署。使用者若停止訓練則不要重啟。'
                f'完成後以 python -X utf8 "{PROTO / "tools/training_inspection.py"}" ack --id {identifier} 記錄本對話已處理。')
    result=subprocess.run([config['codex'],'queue','--thread',config['thread'],'--message',prompt],cwd=WORKSPACE,
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=45,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    if result.returncode:raise RuntimeError((result.stderr or result.stdout)[-1500:])
    return dict(queued=True,at=stamp(),response=result.stdout.strip()[:600],test=test)


def notify_once(folder,config,path,snapshot,test=False):
    state=read(folder/'state.json',{});pending=state.get('pending')
    if pending and not test and not (folder/'receipts'/(pending+'.ack.json')).exists():
        state.update(notification='waiting_for_previous_ack',updated=stamp());write(folder/'state.json',state)
        return dict(queued=False,reason='previous inspection not acknowledged; no duplicate queue')
    identifier=snapshot['id'];receipt=folder/'receipts'/(identifier+('.test.json' if test else '.queue.json'))
    previous=read(receipt)
    if previous and previous.get('queued'):return previous
    try:
        record=queue(config,path,identifier,test)
        state.update(notification='test_queued' if test else 'queued',updated=stamp(),notification_failures=0)
        if not test:state['pending']=identifier
    except (OSError,RuntimeError,subprocess.TimeoutExpired) as exc:
        record=dict(queued=False,at=stamp(),error=str(exc))
        state.update(notification='failed',notification_error=str(exc),updated=stamp(),notification_failures=state.get('notification_failures',0)+1)
    write(receipt,record);write(folder/'state.json',state)
    return record


def watch(folder=FOLDER,workspace=WORKSPACE):
    folder=Path(folder)
    try:
        with RunLock(folder/'watch.lock'):
            state=read(folder/'state.json',{});state.update(pid=os.getpid(),status='watching',heartbeat=stamp());write(folder/'state.json',state)
            while True:
                config=read(folder/'config.json',{});state=read(folder/'state.json',{})
                if not config.get('enabled') or (folder/'stop.request').exists():
                    state.update(status='stopped',heartbeat=stamp());write(folder/'state.json',state);return
                if time.time()>=state.get('next_due',0):
                    try:
                        path,snapshot=take_snapshot(folder,workspace)
                        if state.get('notification_failures',0)<3:notify_once(folder,config,path,snapshot)
                        state=read(folder/'state.json',{})
                        state.update(last_report=str(path),last_inspection=stamp(),next_due=time.time()+config['interval_seconds'],heartbeat=stamp(),status='watching')
                        if snapshot['manual_stop']:
                            config['enabled']=False;write(folder/'config.json',config);state['status']='training_stopped'
                        write(folder/'state.json',state)
                        if snapshot['manual_stop']:return
                    except Exception as exc:
                        # Evidence remains local; ask the same agent, never restart a trainer here.
                        incident=folder/'incidents'/(datetime.now(TZ).strftime('%Y%m%d_%H%M%S')+'.json')
                        write(incident,dict(at=stamp(),error=repr(exc),workspace=str(workspace)))
                        failed=dict(id=incident.stem)
                        if state.get('notification_failures',0)<3:notify_once(folder,config,incident,failed)
                        state=read(folder/'state.json',{});state.update(status='inspection_error',error=repr(exc),heartbeat=stamp(),next_due=time.time()+config['interval_seconds'])
                        write(folder/'state.json',state)
                else:
                    state['heartbeat']=stamp();write(folder/'state.json',state)
                time.sleep(15)
    except RuntimeError as exc:
        if busy(folder/'watch.lock'):return
        raise exc


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('start','stop','status','once','watch','test-notify','ack'))
    p.add_argument('--thread');p.add_argument('--codex',type=Path);p.add_argument('--minutes',type=float,default=30);p.add_argument('--id')
    a=p.parse_args();FOLDER.mkdir(parents=True,exist_ok=True)
    if a.action=='watch':return watch()
    if a.action=='ack':
        if not a.id or Path(a.id).name!=a.id:p.error('A valid inspection ID is required')
        write(FOLDER/'receipts'/(a.id+'.ack.json'),dict(at=stamp(),thread=os.getenv('CODEX_THREAD_ID'),handled=True));print('巡檢已記錄處理');return
    if a.action=='status':
        config=read(FOLDER/'config.json',{});state=read(FOLDER/'state.json',{})
        print(json.dumps(dict(config=config,state=state,watcher_running=busy(FOLDER/'watch.lock'),next_due_taipei=stamp(state['next_due']) if state.get('next_due') else None),ensure_ascii=False,indent=2));return
    if a.action=='once':
        with RunLock(FOLDER/'snapshot.lock'):
            path,s=take_snapshot();print(json.dumps(dict(report=str(path),summary=s['conclusion']),ensure_ascii=False))
        return
    if a.action=='stop':
        config=read(FOLDER/'config.json',{});config['enabled']=False;write(FOLDER/'config.json',config)
        (FOLDER/'stop.request').touch();print('巡檢已停用；沒有更動訓練');return
    if a.action=='test-notify':
        config=read(FOLDER/'config.json',{});snapshot=read(FOLDER/'latest.json')
        if not config.get('enabled') or not snapshot:p.error('Start the inspector first')
        path=FOLDER/'reports'/(snapshot['id']+'.json');print(json.dumps(notify_once(FOLDER,config,path,snapshot,test=True),ensure_ascii=False));return
    thread=a.thread or os.getenv('CODEX_THREAD_ID');cli=a.codex or shutil.which('codex')
    if not thread or not cli or not Path(cli).is_file() or not SKILL.is_file():p.error('Existing conversation, codex executable and installed skill are required')
    if os.getenv('CODEX_THREAD_ID') and thread!=os.getenv('CODEX_THREAD_ID'):p.error('Bind only to this conversation')
    if a.minutes<1:p.error('Interval must be at least one minute')
    with RunLock(FOLDER/'start.lock'):
        old=read(FOLDER/'config.json',{});running=busy(FOLDER/'watch.lock')
        if running and old.get('thread')!=thread:p.error('Another conversation already owns this inspector')
        config=dict(enabled=True,interval_seconds=round(a.minutes*60),thread=thread,codex=str(cli),skill=str(SKILL),workspace=str(WORKSPACE))
        write(FOLDER/'config.json',config);(FOLDER/'stop.request').unlink(missing_ok=True)
        state=read(FOLDER/'state.json',{})
        if not running or old.get('interval_seconds')!=config['interval_seconds']:
            state.update(next_due=time.time()+config['interval_seconds'],status='starting',notification_failures=0);write(FOLDER/'state.json',state)
        if not running:
            path,s=take_snapshot();state.update(last_report=str(path),last_inspection=s['time']);write(FOLDER/'state.json',state)
            with (FOLDER/'stdout.log').open('a',encoding='utf-8') as out,(FOLDER/'stderr.log').open('a',encoding='utf-8') as err:
                subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'watch'],cwd=WORKSPACE,
                    stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        print(json.dumps(dict(was_already_running=running,minutes=a.minutes,next_due_taipei=stamp(state['next_due']),report=str(WORKSPACE/'文件/維護紀錄/宣戰巡檢回報.html')),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
