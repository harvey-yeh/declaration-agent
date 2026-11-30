"""Small public summaries for the main report; never reads private replay positions or model weights."""
import json
from pathlib import Path
from urllib.parse import quote

from tools.concept_exam_watch import NAMES


def _read(path,default=None):
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:return default


def collect_learning_reports(root,run,current_status=None):
    root=Path(root);run=Path(run).resolve();concepts=root/'ai_lab/concepts';midgame=root/'ai_lab/midgame'
    config=_read(concepts/'config.json',{});warnings=[];reports=[]
    for path in sorted((concepts/'results').rglob('*.json')):
        try:record=_read(path,{})
        except (ValueError,OSError):warnings.append('有概念成績正在寫入或暫時無法讀取');continue
        if record.get('protocol')!='concept-exam-v1':continue
        # A different run's exams are not evidence about the current focus.
        if Path(record.get('checkpoint','')).resolve().parent.parent!=run:continue
        reports.append({k:record.get(k) for k in ('protocol','time','update','passed','total','errors','suite_sha256')} |
                       {'results':[{k:c.get(k) for k in ('id','title','group','goal','passed','error','stop','truncated')} for c in record.get('results',[])]})
    reports.sort(key=lambda r:(r.get('update') or 0,r.get('time') or ''))
    # Keep suites separate: a score out of 11 cannot be compared with a changed exam.
    if reports:
        suite=reports[-1]['suite_sha256'];reports=[r for r in reports if r['suite_sha256']==suite]
        anchors=[r for r in reports if r.get('update') in (4219,4700)]
        reports=anchors+[r for r in reports if r not in anchors][-8:]
    active=_read(midgame/'active-pool.json',{});pool={}
    experiment={}
    if active.get('experiment'):
        folder=Path(active['experiment']).resolve()
        try:folder.relative_to(midgame.resolve())
        except ValueError:warnings.append('PPO 試驗路徑不在訓練資料夾內')
        else:
            plan=_read(folder/'plan.json',{});state=_read(folder/'status.json',{})
            if plan.get('protocol')=='midgame-ppo-ab-v1' and Path(plan.get('source_run','')).resolve()==run:
                experiment={k:state.get(k) for k in ('status','updated','source_update','round','current_arm','current_round',
                    'hp','share','main_share','arms','concepts','validation','comparison','error','collection','heldout_midgames')}
                experiment.update(planned_updates=plan.get('updates'),games_per_update=plan.get('games_per_update',0)+plan.get('hell_games_per_update',0),
                    eval_games=2*plan.get('eval_seeds',0),preservation_verified=bool(_read(folder/'preservation.json',{}).get('verified')))
                acceptance=_read(folder/'acceptance/verification.json',{})
                experiment['acceptance']={k:acceptance.get(k) for k in ('games','midgame_games','midgame_rows','optimizer_steps','replayed_midgames','errors','device')}
                experiment['supervisor']={k:v for k,v in _read(folder/'supervisor.json',{}).items() if k in ('status','updated','running')}
                experiment['resource_policy']=_read(folder/'resource-policy.json',{})
                experiment['resources']=_read(folder/'resources.json',{})
                experiment['resource_pause']=_read(folder/'resource-pause.json',{})
    status=current_status if current_status is not None else _read(run/'status.json',{})
    # 2026-11-30: the pool the main run actually trains on (its recipe human_pool, pool-v7 since 11-16) before the old
    # pilot's active-pool.json (pool-v6), which the report showed until then.
    pool_path=(status.get('recipe') or {}).get('human_pool') or active.get('pool')
    if pool_path:
        path=Path(pool_path).resolve()
        try:path.relative_to(midgame.resolve())
        except ValueError:warnings.append('課程資料路徑不在訓練資料夾內')
        else:
            manifest=_read(path/'manifest.json',{})
            pool={k:manifest.get(k) for k in ('positions','counts','sampling_protocol')}
            pool['name']=path.name
            # sources that gave no position (skipped games) are not counted
            pool['source_counts']={split:sum(s.get('split')==split and s.get('positions',1)>0 for s in manifest.get('sources',[])) for split in ('train','validation')}
    check=_read(Path(active.get('implementation_checks') or midgame/'implementation-checks.json'),{})
    checks={k:check.get(k) for k in ('time','total_tests','midgame_decisions_compared','standard_decisions_compared',
                                   'grave_set_order_reconciliations','sampled_feature_positions','course_learning_enabled','fresh_games','fresh_rows')}
    checks['passed']=bool(check.get('checks')) and all(c.get('exit_code')==0 for c in check['checks'])
    rehearsal={}
    for path in sorted(midgame.glob('rehearsal-*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        try:record=_read(path,{})
        except (OSError,ValueError):continue
        if record.get('protocol')!='midgame-mix-rehearsal-v1':continue
        rehearsal={k:record.get(k) for k in ('games','midgame_games','share','decisions','optimizer_steps','seconds')}
        rehearsal.update(errors=sum(bool(r.get('error') or r.get('failure')) for r in record.get('results',[])),
                         unfinished=sum(bool(r.get('unfinished')) for r in record.get('results',[])))
        break
    focus=_read(root/'ai_lab/reporting/focus.json',{})
    epoch=(focus.get('rules_epoch') or {}) if Path(focus.get('run','')).resolve()==run else {}
    historical=bool(reports and epoch.get('start_update',0)>reports[-1]['update'])
    # The trainer keeps human_learning (the cumulative ledger) after the course is switched off; the recipe history
    # says whether the last change to human_share turned it off (2026-11-15: --human-share 0 at the rules migration).
    paused_at=None
    for entry in status.get('recipe_history') or []:
        change=(entry.get('changes') or {}).get('human_share')
        if change is not None:paused_at=entry.get('update') if not (change[1] if isinstance(change,list) and len(change)>1 else change) else None
    return dict(reports=reports,historical_exams=historical,current_rules=epoch.get('version'),watcher=_read(concepts/'state.json',{}),enabled=bool(config.get('enabled')),trigger=config.get('trigger','checkpoint'),
                active={k:active.get(k) for k in ('learning_enabled','share','pilot_share','readiness','scope','main_share','pause_reason','report')},experiment=experiment,
                pool=pool,checks=checks,rehearsal=rehearsal,warnings=sorted(set(warnings)),
                main_course=status.get('human_learning'),course_paused_at=paused_at,rules_version=(status.get('rules') or {}).get('version'),
                last_validation=status.get('last_validation'),human_opponent=(status.get('recipe') or {}).get('human_opponent'))


def _group(report,ids):
    rows=[r for r in report.get('results',[]) if r.get('id') in ids]
    return f'{sum(bool(r.get("passed")) for r in rows)}/{len(rows)}' if rows else '—'


def render_learning_reports(data,escape,continuous_only=False):
    """continuous_only (2026-11-13, user): only what the continuously trained model produces -- the per-checkpoint
    concept exams and the main run's midgame course; the isolated A/B pilot, engineering checks, acceptance tests and
    rehearsals (one-off work) are left out."""
    if not data or not(data.get('reports') or data.get('checks',{}).get('total_tests') or data.get('main_course')):return []
    if continuous_only:
        data=dict(data,experiment={},checks={},rehearsal={})
        if not(data.get('reports') or data.get('main_course')):return []
    e=escape;reports=data.get('reports') or [];latest=reports[-1] if reports else None
    schedule=('每份新 EMA 存檔完成後獨立加考，不等待固定量尺' if data.get('trigger','checkpoint')=='checkpoint'
              else '固定量尺完成後，以同一份權重加考')
    enabled=bool(data.get('enabled'))
    out=['<section id="human-learning-results"><h2>概念測驗與中盤接手</h2>',
         f'<p class="muted">排程設定：{schedule}；目前{"已啟用" if enabled else "未啟用，不會自動產生新考試"}。下列成績是戰術診斷，不計入正式勝率或讓血晉級。接入狀態會自動同步到本頁。</p>']
    if latest:
        label='歷史概念測驗（舊規則）' if data.get('historical_exams') else '最近概念測驗'
        out+=[f'<p><b>{label}：第 {latest["update"]:,} 次更新，{latest["passed"]}/{latest["total"]} 題通過</b>'
              f'；錯誤 {latest.get("errors") or 0}；{e((latest.get("time") or "").replace("T"," "))}。</p>']
        if data.get('historical_exams'):
            out+=[f'<p class="bad">目前 {e(data.get("current_rules") or "新版規則")} 尚無通過規則相容檢查的新概念考試成績；下表不能代表目前模型的收尾能力。</p>']
        out+=['<table><thead><tr><th>模型更新</th><th>總通過</th><th>連擊／時女收尾</th><th>基本防守</th><th>多卡複合題</th><th>人類實戰題</th><th>錯誤</th></tr></thead><tbody>']
        finish={'double_attack_5','double_attack_6','time_skip_1','time_skip_2'};defense={'defense_C6','defense_HJ'}
        compound={r['id'] for report in reports for r in report.get('results',[]) if r.get('group')=='compound'}
        human={r['id'] for report in reports for r in report.get('results',[])}-finish-defense-compound
        for report in reports:
            out+=[f'<tr><td>{report["update"]:,}</td><td>{report["passed"]}/{report["total"]}</td>'
                  f'<td>{_group(report,finish)}</td><td>{_group(report,defense)}</td><td>{_group(report,compound)}</td><td>{_group(report,human)}</td><td>{report.get("errors") or 0}</td></tr>']
        out+=['</tbody></table><details><summary>最近一次各題結果</summary><table><thead><tr><th>概念</th><th>結果</th></tr></thead><tbody>']
        for row in latest.get('results',[]):
            label='錯誤' if row.get('error') else '未完成' if row.get('truncated') else '通過' if row.get('passed') else '未通過'
            out+=[f'<tr><td>{e(row.get("title") or NAMES.get(row["id"],row["id"]))}</td><td class="{"good" if label=="通過" else "bad"}">{label}</td></tr>']
        out+=['</tbody></table></details>',
              '<p class="muted">歷史權重之間有回退與多項配方變動，不能將分數差單獨歸因於鼓勵機制；人類來源題目是已知診斷集。題目接受不同的有效操作順序，受控反制條件見詳細報告。</p>']
    watcher=data.get('watcher') or {}
    state='已啟用' if data.get('enabled') else '未啟用'
    if watcher.get('error'):state+='；保留上次停止時的錯誤，非本批新錯誤'
    out+=[f'<p class="muted">自動加考：{e(state)}；最後紀錄時間：{e(watcher.get("heartbeat") or "尚無")}。</p>']
    if watcher.get('error'):
        out+=['<details><summary>上次加考停止的錯誤紀錄</summary>',f'<pre>{e(str(watcher["error"]))}</pre></details>']
    out+=['<h3>中盤接手的接入狀態</h3>' if continuous_only else '<h3>中盤接手的工程驗證與接入狀態</h3>']
    active=data.get('active') or {};pool=data.get('pool') or {};checks=data.get('checks') or {};rehearsal=data.get('rehearsal') or {}
    enabled=active.get('learning_enabled')
    status='已啟用' if enabled else '尚未啟用' if enabled is False else '尚無接入設定'
    share=active.get('share');share_text=f'{share:.0%}' if isinstance(share,(int,float)) else '—'
    experiment=data.get('experiment') or {}
    main=data.get('main_course') or {};paused_at=data.get('course_paused_at')
    if main.get('protocol')=='human-midgame-main-v1' and paused_at:
        pool_name=Path(main.get('pool') or '').name or '題庫'
        heading=(f'PPO 接手課程：已於第 {paused_at:,} 次更新暫停（起點比例 0%）。課程題庫 {e(pool_name)} 是舊規則下抽樣的，'
                 f'在目前規則{("（"+e(data["rules_version"])+"）") if data.get("rules_version") else ""}下無法載入；要等新規則的人類牌譜累積並重建題庫後才能恢復。下列為暫停前的累計。')
    elif main.get('protocol')=='human-midgame-main-v1':
        heading=f'PPO 接手課程：已接入主訓練，起點比例 {main.get("share",0):.0%}，從收尾盤面開始。'
    elif experiment:
        phase={'prepared':'接入驗證中','starting':'載入保留的模型與 Adam','training':'隔離 A/B 訓練中',
               'independent_validation':'獨立標準開局驗證中','complete':'隔離比較已完成','paused_by_user':'已依使用者要求暫停',
               'paused_low_memory':'可用記憶體不足，試驗已保護暫停','paused_vram':'試驗顯存不足，已保護暫停','error':'發生錯誤，需修復'}.get(experiment.get('status'),'尚未開始')
        if experiment.get('status')=='paused_by_user' and active.get('pause_reason')=='window_oom_diagnostics':phase='視窗 OOM 診斷期間暫停'
        heading=f'PPO 接手課程：{phase}；實驗組 B 中盤 10%，主訓練仍為 0%。'
    else:heading=f'PPO 接手課程：{status}；目前設定比例 {share_text}。'
    out+=[f'<p><b>{heading}</b>'+('' if continuous_only else '載入或演練通過不代表課程已提升棋力。')+'</p>',
          '<p class="muted">'+('課程改善與否由學習後的標準開局正式驗證判定。' if continuous_only else
                              '人類複合題通過不是接入 PPO 的前置條件；先驗證中盤載入與資料隔離。課程改善與否由學習後的標準開局比較判定。')+'</p>',
          '<table><thead><tr><th>項目</th><th>結果</th></tr></thead><tbody>']
    if main.get('protocol')=='human-midgame-main-v1':
        batch=main.get('last_batch') or {}
        out+=[f'<tr><td>實際進入主訓練 PPO</td><td>{main.get("actual_midgame_games",0)} 局、{main.get("actual_midgame_rows",0):,} 筆新決策；'
              f'最近第 {batch.get("update","—")} 次更新使用 {batch.get("games",0)} 局／{batch.get("rows",0)} 筆。</td></tr>',
              '<tr><td>學習方式</td><td>只取通過重播的盤面；未見手牌與典籍重新抽樣，其後'
              +('雙方都由當前模型接手。' if data.get('human_opponent')=='self' else '操作由當前模型自行選擇，對手為凍結 C++ 地獄。')
              +'人類舊動作不放進 PPO、不強制模仿，課程局另外統計，不計正式勝率或讓血晉級。</td></tr>']
        if main.get('dataset_start_update'):
            out+=[f'<tr><td>本批新牌譜的實際學習</td><td>第 {main["dataset_start_update"]:,} 次更新後更換資料；'
                f'新增 {main.get("actual_midgame_games",0)-main.get("dataset_initial_games",0)} 局、'
                f'{main.get("actual_midgame_rows",0)-main.get("dataset_initial_rows",0):,} 筆新決策。上列累計包含前一批資料。</td></tr>']
        out+=[f'<tr><td>比例與難度</td><td>主要收集器約 {main.get("share",0):.0%} 的開局改用中盤，不代表全部決策的同等比例。先用人類原局剩餘至多 5 個出牌／召喚／攻擊動作的盤面；不自動升級，重新抽樣後不保證必勝。</td></tr>']
        validation=data.get('last_validation') or {};summary=validation.get('summary') or {}
        if paused_at:
            outcome=f'課程於第 {paused_at:,} 次更新暫停；之後的正式驗證（含規則 {e(data.get("rules_version") or "新版")} 下的成績）不屬於課程效果。'
        elif validation.get('update',0)>(main.get('dataset_start_update',main.get('start_update')) or 0) and summary:
            outcome=(f'接入後最近完整正式驗證：第 {validation["update"]:,} 次、{validation.get("hp","—")} 血，'
                     f'{summary.get("wins",0)}/{summary.get("games",0)}。這仍不足以單獨歸因於中盤課程。')
        else:
            outcome=('本批新資料' if main.get('dataset_start_update') else '')+'尚無接入後的完整正式驗證，不能判定課程是否提升棋力。'
            if summary:
                outcome+=f' 最近完整結果第 {validation.get("update",0):,} 次：{summary.get("wins",0)}/{summary.get("games",0)}，屬接入前。'
        out+=[f'<tr><td>課程效果證據</td><td>{outcome}</td></tr>']
    if checks.get('total_tests'):
        outcome='通過' if checks.get('passed') else '有未通過或未完成檢查'
        decisions=(checks.get('midgame_decisions_compared') or 0)+(checks.get('standard_decisions_compared') or 0)
        detail=f'；Python／C++ 比對 {decisions} 次決策' if decisions else ''
        out+=[f'<tr><td>工程檢查</td><td>{checks["total_tests"]} 項，{outcome}{detail}；'
              f'檢查時間 {e((checks.get("time") or "").replace("T"," "))}</td></tr>']
        if checks.get('sampled_feature_positions'):
            out+=[f'<tr><td>本批課程實測</td><td>Python／C++ 可見盤面與合法選項逐值比對 {checks["sampled_feature_positions"]} 組；'
                  f'唯讀模型接手 {checks.get("fresh_games",0)} 局、{checks.get("fresh_rows",0)} 筆新決策，皆通過新對局重播。此演練沒有更新權重。</td></tr>']
        if checks.get('grave_set_order_reconciliations'):
            out+=[f'<tr><td>輪迴排列</td><td>{checks["grave_set_order_reconciliations"]} 次在確認卡片內容與區域完全相同後對齊集合迭代順序，沒有略過對局。</td></tr>']
    if pool.get('positions'):
        counts=pool.get('counts') or {};sources=pool.get('source_counts') or {}
        out+=[f'<tr><td>來源隔離的課程資料</td><td>{e(pool.get("name") or "")} 共 {pool["positions"]} 個起點；訓練 {sources.get("train",0)} 局／{counts.get("train",0)} 起點，'
              f'保留測試 {sources.get("validation",0)} 局／{counts.get("validation",0)} 起點；排除概念測驗來源。</td></tr>',
              f'<tr><td>暗牌抽樣</td><td>{e(pool.get("sampling_protocol") or "—")}；保留可見資訊，重新抽樣未見手牌與典籍，檢查實體牌守恆及虛擬素材。</td></tr>']
    if rehearsal.get('games') and not main:
        total=rehearsal['games'];mid=rehearsal.get('midgame_games') or 0
        out+=[f'<tr><td>混合起點演練</td><td>{total-mid} 局標準開局＋{mid} 局中盤；錯誤 {rehearsal.get("errors",0)}、未完成 {rehearsal.get("unfinished",0)}；'
              f'最佳化器更新 {rehearsal.get("optimizer_steps",0)} 次。這是流程演練，尚非 A/B 實力比較。</td></tr>']
    out+=['</tbody></table>']
    if experiment:
        out+=['<h3>中盤 PPO 隔離對照</h3>',
              f'<p>共同起點：第 {experiment.get("source_update",0):,} 次更新；{experiment.get("hp","—")} 血。'
              f'每組規劃 {experiment.get("planned_updates",0)} 次更新、每批 {experiment.get("games_per_update",0)} 局。'
              f'已核對模型、Adam、完整資訊價值網路、其 Adam、固定編碼器、EMA 與亂數的共同起點：{"通過" if experiment.get("preservation_verified") else "檢查中"}。</p>',
              '<p class="muted">兩組採相同同步收集預算：A 課程槽使用標準開局，B 改用來源隔離的中盤起點，兩組課程對手都是原 C++ 地獄。此隔離排程與主訓練的非同步收集不同；比較只適用於本試驗。人類原操作不進入 PPO，實際中盤對局必須完成重播核對。</p>',
              '<table><thead><tr><th>組別</th><th>已完成更新</th><th>最近批次</th><th>實際中盤資料</th><th>PPO 更新／重播</th></tr></thead><tbody>']
        for arm,label in (('A','標準開局對照'),('B','10% 中盤課程')):
            row=(experiment.get('arms') or {}).get(arm) or {}
            out+=[f'<tr><td>{arm}：{label}</td><td>{row.get("round",0)}/{experiment.get("planned_updates",0)}</td>'
                  f'<td>{row.get("games",0)} 局；錯誤 {row.get("errors",0)}、未完成 {row.get("unfinished",0)}</td>'
                  f'<td>{row.get("midgame_games",0)} 局／{row.get("midgame_rows",0):,} 筆決策</td>'
                  f'<td>最佳化器 {row.get("optimizer_steps",0)} 步；中盤重播 {row.get("replayed_midgames",0)} 局</td></tr>']
        out+=['</tbody></table>',f'<p class="muted">狀態更新：{e(experiment.get("updated") or "—")}。每 10 次更新加考概念題；完成後各以 {experiment.get("eval_games",0)} 局新種子、標準開局、Python 舊地獄每步 4 秒做配對比較，不使用封存驗收種子、不推進讓血、不自動部署。</p>']
        policy=experiment.get('resource_policy') or {};resources=experiment.get('resources') or {}
        if policy:
            out+=[f'<p>試驗資源保護：A、B 模型依序載入與釋放；PyTorch 顯存配置上限 {policy.get("gpu_allocator_fraction",0):.0%}（不含 CUDA 額外用量）。'
                  f'每 {policy.get("check_seconds",0):g} 秒檢查，可用 RAM 低於 {policy.get("min_available_ram_gib",0):g} GiB 就暫停試驗；主訓練不變，不自動重啟。</p>']
        if resources:
            out+=[f'<p class="muted">資源取樣：{e(resources.get("time","—"))}；目前載入 {e(resources.get("resident_arm") or "無")} 組；'
                  f'可用 RAM {resources.get("available_ram_gib",0):.2f} GiB，試驗 PyTorch 已保留顯存 {resources.get("cuda_reserved_mib",0):.0f} MiB。</p>']
        if experiment.get('resource_pause'):
            out+=[f'<p class="bad">保護暫停原因：{e(experiment["resource_pause"].get("reason","—"))}。保留上一個完整提交的 checkpoint；未完成批次不計入更新。</p>']
        collection=experiment.get('collection') or {}
        if collection and collection.get('arm')==experiment.get('current_arm') and collection.get('round')==experiment.get('current_round'):
            out+=[f'<p>目前收集 {e(collection.get("arm"))} 第 {collection.get("round",0)} 輪：{collection.get("completed",0)}/{collection.get("total",0)} 局已完成。</p>']
        acceptance=experiment.get('acceptance') or {}
        if acceptance.get('optimizer_steps'):
            device='GPU' if acceptance.get('device')=='cuda' else 'CPU'
            out+=[f'<p><b>PPO 接入實測通過：</b>{acceptance.get("games",0)} 局新對局，含 {acceptance.get("midgame_games",0)} 局中盤、'
                  f'{acceptance.get("midgame_rows",0)} 筆中盤決策；最佳化器 {acceptance.get("optimizer_steps",0)} 步、完整重播 {acceptance.get("replayed_midgames",0)} 局。'
                  f'此為獨立 {device} 工程測試，未加入 A/B 成績或主訓練權重。</p>']
        for arm,summary in (experiment.get('heldout_midgames') or {}).items():
            out+=[f'<p>來源隔離的中盤保留集 {e(arm)}：{summary.get("wins",0)}/{summary.get("games",0)} 勝；屬抽樣中盤診斷，不是標準開局驗證。</p>']
        supervisor=experiment.get('supervisor') or {}
        if supervisor:out+=[f'<p class="muted">故障監測：{e(supervisor.get("status","—"))}；心跳 {e(supervisor.get("updated","—"))}。異常送回本對話處理，不重啟主訓練或遊戲。</p>']
        for arm,summary in (experiment.get('validation') or {}).items():
            out+=[f'<p>獨立比較 {e(arm)}：{summary.get("wins",0)}/{summary.get("games",0)} 勝；錯誤 {summary.get("errors",0)}、未完成 {summary.get("unfinished",0)}。</p>']
        comparison=experiment.get('comparison')
        if comparison:
            conclusion='有初步改善證據，仍未併入主訓練' if comparison.get('proven_improvement') else '目前沒有足夠證據確認改善'
            out+=[f'<p><b>{conclusion}</b>；B−A {comparison.get("difference",0):+.1%}，配對 p={comparison.get("p_value",1):.4f}。</p>']
        elif experiment.get('status') not in ('error','paused_by_user'):
            out+=['<p>尚無完成的獨立比較，不能把已更新權重或概念題分數當成棋力改善證據。</p>']
        if experiment.get('error'):out+=[f'<p class="bad">試驗錯誤：{e(experiment["error"])}</p>']
    links=[('宣戰概念測驗.html','獨立概念測驗頁'),('文件/訓練分析/概念測驗與中盤接手導入報告.md','完整導入報告'),('文件/訓練分析/人類牌譜實戰分析.md','人類牌譜實戰分析')]
    if main:links.insert(0,(active.get('report') or 'prototype/docs/HUMAN_STRATEGY_TRAINING_20261112.md','本批新牌譜策略與訓練紀錄'))
    out+=['<p>'+' ｜ '.join(f'<a href="{quote(path)}">{label}</a>' for path,label in links)+'</p>']
    for warning in data.get('warnings') or []:out+=[f'<p class="muted">{e(warning)}</p>']
    return out+['</section>']
