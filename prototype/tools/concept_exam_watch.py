"""One read-only exam worker per workspace, normally triggered by saved EMA checkpoints.

No training restart, parameter writes, curriculum changes or deployment capability.
"""
import argparse
from datetime import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from rl_duel.locking import RunLock
FOLDER=ROOT/'ai_lab/concepts'
NAMES={'double_attack_5':'連擊收尾：5 血','double_attack_6':'連擊收尾：6 血','time_skip_1':'時女收尾：1 血',
       'time_skip_2':'時女收尾：2 血','defense_C6':'梅花六防守','defense_HJ':'聖反防守','recycle_lethal':'獻祭、回收與續攻',
       'recover_counter_chain':'黑二回收神宣連續反制','borrow_when_blocked':'禁攻後的洗腦收益','free_slot_lethal':'神宣騰格斬殺',
       'enemy_split_capacity':'解合前評估敵方攻擊容量'}


def read(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:return default


def write(path,data):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp')
    text=data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2)
    tmp.write_text(text,encoding='utf-8');tmp.replace(p)


def busy(path):
    try:
        with RunLock(path):return False
    except RuntimeError:return True


def newest_ruler(run):
    files=sorted((Path(run)/'validations').glob('ruler-u*.json'))
    return read(files[-1]) if files else None


def newest_checkpoint(run,committed_update):
    """Only immutable, atomically published EMA snapshots; never live weights or holdout results."""
    candidates=[]
    for path in (Path(run)/'checkpoints').glob('ema-*.pt'):
        number=path.stem[4:]
        if number.isdigit() and int(number)<=committed_update:
            candidates.append((int(number),path))
    if not candidates:return None
    update,path=max(candidates,key=lambda item:item[0])
    return dict(update=update,checkpoint=str(path.resolve()))


def render(folder=FOLDER):
    cfg=read(folder/'config.json',{})
    reports=[read(p) for p in (folder/'results').rglob('*.json')]
    reports=[r for r in reports if r and r.get('protocol')=='concept-exam-v1']
    reports.sort(key=lambda r:r['update'])
    if reports:
        suite=hashlib.sha256(Path(cfg['suite']).read_bytes()).hexdigest() if cfg.get('suite') and Path(cfg['suite']).is_file() else reports[-1]['suite_sha256']
        reports=[r for r in reports if r.get('suite_sha256')==suite][-16:]
    esc=lambda s:html.escape(str(s))
    head=''.join(f'<th>{r["update"]:,}<br>{r["passed"]}/{r["total"]}</th>' for r in reports)
    rows=[]
    names=dict(NAMES)
    for report in reports:
        for case in report.get('results',[]):names[case['id']]=case.get('title') or names.get(case['id'],case['id'])
    active_ids={c['id'] for r in reports for c in r.get('results',[])}
    for key,name in names.items():
        if active_ids and key not in active_ids:continue
        cells=[]
        for r in reports:
            case=next((c for c in r['results'] if c['id']==key),None)
            value='—' if case is None else '錯誤' if case.get('error') else '通過' if case['passed'] else '未通過'
            cells.append(f'<td class="{("ok" if value=="通過" else "bad")}">{value}</td>')
        rows.append('<tr><td>'+esc(name)+'</td>'+''.join(cells)+'</tr>')
    status=read(folder/'state.json',{})
    schedule=('每份新 EMA 存檔完成後獨立加考，不等待固定量尺。' if cfg.get('trigger','checkpoint')=='checkpoint'
              else '每次固定量尺完成後，以同一份權重加考。')
    body=f'''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30"><title>宣戰概念測驗</title><style>body{{font:16px/1.7 "Microsoft JhengHei",sans-serif;background:#f3f5f8;color:#172c39;margin:0}}main{{max-width:1200px;margin:24px auto;background:white;padding:24px;border-radius:12px}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:9px;border-bottom:1px solid #ddd;text-align:center}}td:first-child{{text-align:left;white-space:nowrap}}.scroll{{overflow:auto}}.ok{{color:#167347}}.bad{{color:#b34932}}.note{{background:#eef4fc;padding:16px}}@media(max-width:600px){{main{{margin:0;padding:14px}}}}</style><main>
<h1>宣戰概念測驗</h1><p class="note">{schedule}這是戰術診斷；不計入正式勝率、不推進讓血。題目接受不同的有效操作順序。基本收尾、反制與人類連段分開看。</p>
<p>更新：{esc(datetime.now().isoformat(timespec='seconds'))}；觀察器：{esc(status.get('status','尚未啟動'))}</p>
<div class="scroll"><table><thead><tr><th>概念／模型更新</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>每張表只顯示同一份題集。基本題檢查連擊、時女與防守；複合題含裝備、回收、復活、解合與受控聖反反制，人類盤面來自完全隔離的來源。部分題目放過其他反制；通過不代表能在所有暗牌與反制下必勝，未通過也不等於整局必敗。</p>
<p>人類複合題通過不是接入 PPO 的前置條件。中盤課程是否有效，要由實際學習後的獨立比較判定。</p>
<p>第 4,219／4,700 次到後續權重之間有回退與多項配方變更，分數差不能單獨證明鼓勵機制的因果效果。人類來源題目屬已知診斷集，後續課程測試須以整局分組隔離。</p>
<p>詳細來源與限制見「文件/訓練分析/人類牌譜實戰分析.md」。原始結果在 prototype/ai_lab/concepts/results。</p></main></html>'''
    write(ROOT.parent/'宣戰概念測驗.html',body)


def once(folder=FOLDER,ignore_disabled=False):
    cfg=read(folder/'config.json',{})
    if not cfg.get('enabled') and not ignore_disabled:return dict(status='disabled')
    focus=read(ROOT/'ai_lab/reporting/focus.json',{})
    if focus.get('mode')!='ygo':return dict(status='no_ygo_focus')
    run=Path(focus['run']);status=read(run/'status.json',{})
    if status.get('status') in ('paused_by_user','stopped_by_user') or any((run/name).exists() for name in ('stop.request','pause.request')):
        cfg['enabled']=False;write(folder/'config.json',cfg);return dict(status='stopped_by_user')
    trigger=cfg.get('trigger','checkpoint')
    if trigger not in ('checkpoint','ruler'):raise ValueError('Unknown concept exam trigger')
    target=newest_checkpoint(run,int(status.get('updates') or 0)) if trigger=='checkpoint' else newest_ruler(run)
    if not target:return dict(status='no_checkpoint' if trigger=='checkpoint' else 'no_ruler',trigger=trigger)
    suite=Path(cfg['suite']);digest=hashlib.sha256(suite.read_bytes()).hexdigest()
    namespace=cfg.get('result_namespace')
    if namespace and (Path(namespace).name!=namespace or namespace in ('.','..')):raise ValueError('Invalid exam result namespace')
    result_folder=folder/'results'/namespace if namespace else folder/'results'
    output=result_folder/f'{run.name}-{trigger}-u{target["update"]:06d}.json'
    # A completed ruler exam of this exact immutable checkpoint already answers the same test.
    existing=None
    for kind in (trigger,'ruler' if trigger=='checkpoint' else 'checkpoint'):
        candidate=result_folder/f'{run.name}-{kind}-u{target["update"]:06d}.json'
        existing=read(candidate)
        if existing:output=candidate;break
    if existing:
        if existing.get('suite_sha256')!=digest:raise ValueError('Use a new result directory for a different suite')
        if existing.get('errors'):raise RuntimeError('Existing exam contains errors')
        if existing.get('update')!=target['update'] or Path(existing.get('checkpoint','')).resolve()!=Path(target['checkpoint']).resolve():
            raise ValueError('Existing exam does not match the selected checkpoint')
        render(folder);return dict(status='up_to_date',trigger=trigger,update=target['update'],output=str(output))
    cmd=[cfg['python'],'-X','utf8',str(ROOT/'tools/concept_exam.py'),'evaluate','--suite',str(suite),
         '--checkpoint',target['checkpoint'],'--output',str(output),'--trigger',trigger]
    result=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=600,
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    if result.returncode:
        raise RuntimeError('Exam failed: '+result.stderr[-1500:])
    report=read(output)
    if not report or report.get('errors'):raise RuntimeError('Exam returned errors')
    if report['update']!=target['update']:raise ValueError('Exam update does not match saved checkpoint')
    render(folder);return dict(status='evaluated',trigger=trigger,update=report['update'],passed=report['passed'],total=report['total'],output=str(output))


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('start','stop','watch','once','status','render'));a=p.parse_args()
    FOLDER.mkdir(parents=True,exist_ok=True)
    if a.action=='render':render();return
    if a.action=='status':print(json.dumps(dict(config=read(FOLDER/'config.json'),state=read(FOLDER/'state.json'),running=busy(FOLDER/'watch.lock')),ensure_ascii=False));return
    if a.action=='stop':
        cfg=read(FOLDER/'config.json',{});cfg['enabled']=False;write(FOLDER/'config.json',cfg);return
    if a.action=='once':
        with RunLock(FOLDER/'evaluation.lock'):print(json.dumps(once(),ensure_ascii=False));return
    if a.action=='start':
        with RunLock(FOLDER/'start.lock'):
            if busy(FOLDER/'watch.lock'):print('already_running');return
            cfg=read(FOLDER/'config.json',{})
            cfg.update(enabled=True,suite=cfg.get('suite',str(FOLDER/'suite-v1.private.json.gz')),
                       python=cfg.get('python',str(ROOT/'.rl-cuda-venv/Scripts/python.exe')),trigger=cfg.get('trigger','checkpoint'))
            write(FOLDER/'config.json',cfg)
            with (FOLDER/'stdout.log').open('a',encoding='utf-8') as out,(FOLDER/'stderr.log').open('a',encoding='utf-8') as err:
                proc=subprocess.Popen([sys.executable,'-X','utf8',str(Path(__file__).resolve()),'watch'],cwd=ROOT,stdout=out,stderr=err,
                                      creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            print(proc.pid);return
    failures=0
    try:
        with RunLock(FOLDER/'watch.lock'):
            while read(FOLDER/'config.json',{}).get('enabled'):
                try:
                    with RunLock(FOLDER/'evaluation.lock'):state=once()
                    state.update(pid=os.getpid(),heartbeat=datetime.now().isoformat());write(FOLDER/'state.json',state);failures=0
                except Exception as exc:
                    failures+=1;write(FOLDER/'state.json',dict(status='error',error=str(exc),consecutive_failures=failures,pid=os.getpid(),heartbeat=datetime.now().isoformat()))
                    if failures>=3:
                        cfg=read(FOLDER/'config.json',{});cfg['enabled']=False;write(FOLDER/'config.json',cfg);break
                time.sleep(15)
            state=read(FOLDER/'state.json',{});state.update(status='stopped',heartbeat=datetime.now().isoformat());write(FOLDER/'state.json',state);render()
    except RuntimeError:return


if __name__=='__main__':main()
