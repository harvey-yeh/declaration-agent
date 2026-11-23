"""One-command measured review of a recorded game (2026-11-14, user: 「把你的建議都執行」).

  python -X utf8 tools/replay_review.py --game <replay id or file prefix> [--worlds 12] [--notes]

Replays the game under the run's pinned rules, then scans it systematically instead of hand-picking moments:
  * every turn start of every human seat: the human's recorded turn vs the model's own turn;
  * every response window where the model would answer differently from the human (first of each repeat).
Each comparison is played out in the same resampled worlds for both lines (tools/position_eval.py). The value curve
of the replay viewer is drawn next to the measured points, so the report shows where the curve can be trusted.
Writes review.json / review.md / review.html; --notes also writes the findings as turn annotations of the replay
(author 「系統實測」, one note per round and player, replaceable by a later run). Trains nothing; not a formal win rate.
"""
import argparse
import hashlib
import html
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from position_eval import Evaluator,find_windows,actual_script,paired,one_game,pending_text,SIM,PROTO

MEANINGFUL=('play','summon','attack','set','release_domain','discard_equip')
COLORS=('#ae570b','#087c9e')


def turn_starts(K,record,journal,seats):
    seen=set()
    def want(ev,g):
        if g.winner is None and g.turn in seats and not(g.stack or g.prompt or g.operation) and (g.round,g.turn) not in seen:
            seen.add((g.round,g.turn));return (g.turn,)
        return ()
    events,positions=K.walk(record,journal,want)
    return events,positions


def curve(K,record):
    """The replay viewer's own estimates for every step (computed in a throw-away folder: nothing is cached)."""
    from replay_analysis import analyze
    with tempfile.TemporaryDirectory() as folder:result=analyze(record,folder)
    return result


def verdict(pair,threshold):
    if not pair or not pair['worlds'] or pair['difference'] is None:return '無法比較'
    if pair['difference']>=threshold and pair['p']<=.1:return '人類較好'
    if pair['difference']<=-threshold and pair['p']<=.1:return '模型較好'
    return '沒有可確認的差別'


def review(K,a):
    it=one_game(K,a.game);record,journal=K.load(it);multi=it.get('mode')=='multi';seats=(0,1) if multi else (0,)
    opponent=a.opponent if a.opponent!='auto' else ('model' if multi else 'hell')
    out=(a.out or K.run/'diagnostics'/'replay-review'/it['id'][:12]).resolve();out.mkdir(parents=True,exist_ok=True)
    started=time.time();players=record.get('players') or ['座位 0','座位 1']
    events,positions=turn_starts(K,record,journal,seats);by_index={e['index']:e for e in events}
    turns=[]
    for (frame,seat),position in sorted(positions.items()):
        script,tokens=actual_script(events,frame,seat,'turn')
        if not any(s.get('type') in MEANINGFUL for s in script):continue
        here=by_index[frame];seed0=a.seed_start+frame*1000+seat*500_000
        result=K.evaluate(position,seat,[('human',script,'turn'),('model',[],'window')],a.worlds,seed0,opponent)
        row=dict(kind='turn',seat=seat,frame=frame,step=frame+1,round=here['round'],hp=here['hp'],
                 human=' → '.join(K.token_text(t) if t else str(s.get('type')) for s,t in zip(script,tokens)),
                 human_result={k:v for k,v in result['arms']['human'].items() if k!='results'},
                 model_result={k:v for k,v in result['arms']['model'].items() if k!='results'},
                 paired=paired(result['arms']['human'],result['arms']['model']))
        row['verdict']=verdict(row['paired'],a.gain);turns.append(row)
        print(json.dumps(dict(phase='turn',seat=seat,step=row['step'],human=row['human_result']['rate'],model=row['model_result']['rate'],
                              minutes=round((time.time()-started)/60,1)),ensure_ascii=False),flush=True)
    windows=[];repeats={};agree=differ=0
    for w,position in ([] if a.skip_reactions else find_windows(K,record,journal,seats)):
        check=K.compare(position,w['seat'],w['script'][0])
        if check['agree'] is None:continue
        if check['agree']:agree+=1;continue
        differ+=1;key=(w['seat'],w['round'],check['model'])
        if w['declined']:
            if key in repeats:continue
            repeats[key]=w['frame']
        seed0=a.seed_start+50_000_000+w['frame']*1000+w['seat']*500_000
        result=K.evaluate(position,w['seat'],[('human',w['script'],'window'),('model',[],'window')],a.worlds,seed0,opponent)
        row=dict(kind='reaction',seat=w['seat'],frame=w['frame'],step=w['frame']+1,round=w['round'],hp=w['hp'],enemy_turn=w['enemy_turn'],
                 pending=w['pending'],human='放過' if w['declined'] else ' → '.join(K.token_text(t) if t else '?' for t in w['tokens']),model=check['model'],
                 human_result={k:v for k,v in result['arms']['human'].items() if k!='results'},
                 model_result={k:v for k,v in result['arms']['model'].items() if k!='results'},
                 paired=paired(result['arms']['human'],result['arms']['model']))
        row['verdict']=verdict(row['paired'],a.gain);windows.append(row)
        print(json.dumps(dict(phase='reaction',seat=w['seat'],step=row['step'],human=row['human_result']['rate'],model=row['model_result']['rate'],
                              minutes=round((time.time()-started)/60,1)),ensure_ascii=False),flush=True)
    analysis=curve(K,record)
    estimate={p['frame']:[e['probability'] for e in p['estimates']] for p in analysis['points']}
    for row in turns+windows:row['curve']=round(estimate.get(row['frame'],[None,None])[row['seat']],3) if row['frame'] in estimate else None
    report=dict(protocol='replay-review-v1',meta=K.meta(worlds=a.worlds,opponent=opponent,gain=a.gain),game=it['id'][:12],file=it['filename'],players=players,
                mode=it.get('mode'),winner=record.get('winner'),frames=len(record['frames']),turns=turns,reactions=windows,
                reaction_windows=dict(agree=agree,differ=differ,played=len(windows)),
                curve=dict(model_update=analysis['model'].get('update'),calibrated=analysis['calibrated'],
                           points=[[p['frame']]+[round(e['probability'],4) for e in p['estimates']] for p in analysis['points'] if not any(e['terminal'] for e in p['estimates'])]),
                hp=[[e['index']]+e['hp'] for e in events],minutes=round((time.time()-started)/60,1),finished=time.strftime('%Y-%m-%d %H:%M:%S'))
    (out/'review.json').write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
    text=markdown(report);(out/'review.md').write_text(text,encoding='utf-8')
    (out/'review.html').write_text(page(report,text),encoding='utf-8')
    if a.notes:report['notes_written']=write_notes(K,it,report)
    print(json.dumps(dict(phase='done',out=str(out),turns=len(turns),reactions=len(windows),notes=report.get('notes_written'),minutes=report['minutes']),ensure_ascii=False),flush=True)


def findings(report):
    rows=[r for r in report['turns']+report['reactions'] if r['verdict'] in ('人類較好','模型較好')]
    return sorted(rows,key=lambda r:r['frame'])


def cell(result):return f"{result['wins']}/{result['games']}" if result['games'] else '—'


def markdown(report):
    meta=report['meta'];players=report['players'];name=lambda seat:players[seat]
    turns=report['turns'];windows=report['reactions'];opponent='模型自己' if meta['opponent']=='model' else '舊地獄'
    def total(rows):
        hw=sum(r['human_result']['wins'] for r in rows);hg=sum(r['human_result']['games'] for r in rows);mw=sum(r['model_result']['wins'] for r in rows);mg=sum(r['model_result']['games'] for r in rows)
        return (f'{hw/hg:.3f}' if hg else '—',f'{mw/mg:.3f}' if mg else '—')
    lines=[f'# 牌局實測檢討：{" 對 ".join(players)}（{report["file"]}）','',
           f'一次性診斷，不進訓練報告。模型第 {meta["update"]} 次更新，規則 {meta["rules_version"]}，對手：{opponent}；每個位置 {meta["worlds"]} 個重抽暗牌的世界，'
           '兩條線用同一批世界。結果是模型續打的勝率，不是正式勝率，也不是原局兩位玩家續打的結果。','',
           '## 結論','']
    found=findings(report)
    if found:
        for r in found:
            where='回合' if r['kind']=='turn' else '反應'
            lines.append(f'- 第 {r["step"]} 步，{name(r["seat"])} 的{where}：**{r["verdict"]}**。原局「{r["human"][:70]}」{cell(r["human_result"])}，'
                         +(f'模型的選擇「{r["model"][:40]}」' if r['kind']=='reaction' else '模型自己下')+f' {cell(r["model_result"])}，'
                         f'差 {r["paired"]["difference"]*100:+.0f} 個百分點（p={r["paired"]["p"]}）。')
    else:lines.append(f'- 沒有任何一步的差距達到 {meta["gain"]*100:.0f} 個百分點且 p ≤ 0.1：人類的下法與模型的下法在實測上沒有可確認的差別。')
    for seat in sorted({r['seat'] for r in turns}):
        rows=[r for r in turns if r['seat']==seat];h,m=total(rows)
        lines.append(f'- {name(seat)} 的 {len(rows)} 個回合合計：照原局 {h}，模型自己下 {m}。')
    if windows:
        h,m=total(windows);w=report['reaction_windows']
        lines.append(f'- 反應窗口：模型與人類選擇相同 {w["agree"]} 個、不同 {w["differ"]} 個；不同的窗口實測 {len(windows)} 個（同一回合重複的分歧只測第一個），照原局 {h}，照模型 {m}。')
    lines+=['','## 每個回合：照原局這個回合 vs 模型自己下','','| 步 | 回合 | 玩家 | 血量 | 原局這回合 | 照原局 | 模型 | 差距 | p | 曲線 | 判定 |','|---|---|---|---|---|---|---|---|---|---|---|']
    for r in turns:
        lines.append(f'| {r["step"]} | {r["round"]+1} | {name(r["seat"])} | {r["hp"][0]}/{r["hp"][1]} | {r["human"][:90]} | {cell(r["human_result"])} | {cell(r["model_result"])} | '
                     f'{(r["paired"]["difference"] or 0)*100:+.0f} | {r["paired"]["p"]} | {"" if r["curve"] is None else round(r["curve"]*100)} | {r["verdict"]} |')
    if windows:
        lines+=['','## 反應窗口：人類的應對 vs 模型的應對','','| 步 | 玩家 | 血量 | 待結算 | 原局 | 模型 | 照原局 | 照模型 | 差距 | p | 判定 |','|---|---|---|---|---|---|---|---|---|---|---|']
        for r in windows:
            lines.append(f'| {r["step"]} | {name(r["seat"])} | {r["hp"][0]}/{r["hp"][1]} | {pending_text(r["pending"])[:40]} | {r["human"][:50]} | {(r["model"] or "")[:50]} | '
                         f'{cell(r["human_result"])} | {cell(r["model_result"])} | {(r["paired"]["difference"] or 0)*100:+.0f} | {r["paired"]["p"]} | {r["verdict"]} |')
    lines+=['','## 讀法與限制','',
            '- 「照原局」：把該玩家這個回合（或這次反應）記錄下來的動作照做，之後交給模型；重抽後不再合法的動作就在那裡交給模型。',
            f'- 判定門檻：差距至少 {meta["gain"]*100:.0f} 個百分點且成對檢定 p ≤ 0.1。{meta["worlds"]} 局的樣本小，沒達到門檻只代表這裡量不出差別。',
            '- 「曲線」欄是回放畫面的模型估計值（0～100），與左邊的實測並列，可看出估計值在哪些位置偏離實測。',
            '- 對手暗牌是從該玩家的視角重抽的，所以雙方在同一步的實測勝率不必相加為 100%。']
    return '\n'.join(lines)+'\n'


def chart(report):
    frames=max(2,report['frames']);x=lambda f:58+f/(frames-1)*870;y=lambda p:240-p*180;players=report['players']
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 290" role="img"><rect width="960" height="290" rx="12" fill="#fffdf7"/>',
           '<g font-family="Microsoft JhengHei,Segoe UI,sans-serif" font-size="13" fill="#4b514d">']
    for value in (0,.25,.5,.75,1):parts.append(f'<line x1="58" x2="928" y1="{y(value)}" y2="{y(value)}" stroke="#cbd3ca" stroke-dasharray="4 4"/><text x="8" y="{y(value)+4}">{value*100:.0f}%</text>')
    for seat in (0,1):
        points=' '.join(f'{x(p[0]):.1f},{y(p[1+seat]):.1f}' for p in report['curve']['points'])
        parts.append(f'<polyline points="{points}" fill="none" stroke="{COLORS[seat]}" stroke-width="1.6" opacity=".55"/>')
        parts.append(f'<line x1="{64+seat*330}" x2="{84+seat*330}" y1="20" y2="20" stroke="{COLORS[seat]}" stroke-width="3"/><text x="{92+seat*330}" y="25">{html.escape(players[seat])}：細線＝畫面估計，圓點＝實測（模型接手）</text>')
    for r in report['turns']:
        m=r['model_result']
        if not m['games']:continue
        cx=x(r['frame']);low,high=m['interval'];color=COLORS[r['seat']];shown='' if r['curve'] is None else round(r['curve']*100)
        tip=html.escape('第{}步 {}：實測 {}/{}，畫面估計 {}'.format(r['step'],players[r['seat']],m['wins'],m['games'],shown));cy=y(m['rate'])
        parts.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y(low):.1f}" y2="{y(high):.1f}" stroke="{color}" stroke-width="1"/>'
                     f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{color}"><title>{tip}</title></circle>')
    parts.append(f'<text x="58" y="276">第 1 步</text><text x="928" y="276" text-anchor="end">第 {report["frames"]} 步</text></g></svg>')
    return ''.join(parts)


def render(text):
    """The few Markdown forms this report uses (headings, bullets, tables, bold): the training environment has no
    Markdown package and none is installed for a report."""
    import re
    inline=lambda s:re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',html.escape(s));out=[];mode=None
    def close():
        nonlocal mode
        if mode:out.append('</ul>' if mode=='list' else '</tbody></table>');mode=None
    for line in text.split('\n'):
        if line.startswith('|'):
            cells=[c.strip() for c in line.strip().strip('|').split('|')]
            if mode!='table':
                close();mode='table';out.append('<table><thead><tr>'+''.join('<th>'+inline(c)+'</th>' for c in cells)+'</tr></thead><tbody>')
            elif not all(set(c)<=set('-: ') for c in cells):out.append('<tr>'+''.join('<td>'+inline(c)+'</td>' for c in cells)+'</tr>')
        elif line.startswith('- '):
            if mode!='list':close();mode='list';out.append('<ul>')
            out.append('<li>'+inline(line[2:])+'</li>')
        else:
            close()
            if line.startswith('## '):out.append('<h2>'+inline(line[3:])+'</h2>')
            elif line.startswith('# '):out.append('<h1>'+inline(line[2:])+'</h1>')
            elif line.strip():out.append('<p>'+inline(line)+'</p>')
    close();return '\n'.join(out)


def page(report,text):
    body=render(text)
    css=('body{margin:0;background:#eff3ed;color:#203c32;font:16px/1.8 "Segoe UI","Microsoft JhengHei",sans-serif}main{max-width:1180px;margin:24px auto;padding:28px 40px;background:#fff;border-radius:16px}'
         'h1{font-size:26px;line-height:1.4}h2{font-size:21px;margin-top:36px;padding-top:16px;border-top:2px solid #c1d2c4;color:#15543b}table{border-collapse:collapse;width:100%;font-size:13px;margin:16px 0}'
         'th,td{padding:7px 9px;border:1px solid #d6e1d7;text-align:left;vertical-align:top}th{background:#edf4ec}tr:nth-child(even){background:#fafcf8}svg{width:100%;height:auto;display:block;margin:16px 0}'
         '.wrap{overflow-x:auto}@media(max-width:700px){main{margin:0;padding:16px;border-radius:0}table{font-size:12px}}')
    body=body.replace('<table>','<div class="wrap"><table>').replace('</table>','</table></div>')
    head,_,rest=body.partition('<h2>')
    return ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>牌局實測檢討 '
            +html.escape(report['game'])+'</title><style>'+css+'</style></head><body><main>'+head+chart(report)+'<h2>'+rest+'</main></body></html>')


def write_notes(K,it,report):
    """Findings as turn annotations of the replay (one per round and player; a later run replaces its own notes)."""
    sys.path.insert(0,str(PROTO))
    from replay_notes import ReplayNotes
    key_file=PROTO/'data'/'review_editor.key'
    if not key_file.exists():
        key_file.parent.mkdir(parents=True,exist_ok=True);key_file.write_text(hashlib.sha256(str(time.time_ns()).encode()+b'replay-review').hexdigest(),encoding='utf-8')
    editor=key_file.read_text(encoding='utf-8').strip();record=K.store.read(it['id']);notes=ReplayNotes(K.root)
    grouped={}
    for r in findings(report):
        state=record['frames'][r['frame']]['states'][0];anchor=(state['round'],state['turn'])
        where='這個回合' if r['kind']=='turn' else '這次反應'
        line=(f'第 {r["step"]} 步，{report["players"][r["seat"]]}{where}：{r["verdict"]}。原局「{r["human"][:60]}」{cell(r["human_result"])}，'
              +(f'模型的選擇「{r["model"][:40]}」' if r['kind']=='reaction' else '模型自己下')+f' {cell(r["model_result"])}，差 {r["paired"]["difference"]*100:+.0f} 個百分點（p={r["paired"]["p"]}）。')
        grouped.setdefault(anchor,dict(frame=r['frame'],lines=[]))['lines'].append(line)
    current=notes.read(record,editor);mine={(n['round'],n['player']):n for n in current['annotations'] if n['id'] in current['own_ids']};written=0
    for (round_number,player),item in grouped.items():
        own=mine.get((round_number,player))
        text=('【實測】'+' '.join(item['lines'])+f' 重抽暗牌、模型（第 {report["meta"]["update"]} 次更新）續打 {report["meta"]["worlds"]} 局，不是正式勝率。')[:2000]
        notes.save(record,dict(editor_key=editor,op='save',frame=item['frame'],round=round_number,player=player,text=text,author='系統實測',
                               note_id=own['id'] if own else None,revision=own['revision'] if own else 0))
        written+=1
    return written


def parse():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--game',required=True);p.add_argument('--run',type=Path,default=SIM/'runs/ygo04-rules1120');p.add_argument('--checkpoint',type=Path)
    p.add_argument('--directory',type=Path,default=PROTO.parent/'牌譜');p.add_argument('--threads',type=int,default=3);p.add_argument('--budget',type=float,default=.3)
    p.add_argument('--worlds',type=int,default=12);p.add_argument('--gain',type=float,default=.25);p.add_argument('--seed-start',type=int,default=7_970_000_001)
    p.add_argument('--opponent',choices=('auto','hell','model'),default='auto');p.add_argument('--skip-reactions',action='store_true')
    p.add_argument('--notes',action='store_true',help='Write the findings into the replay as turn annotations');p.add_argument('--out',type=Path)
    return p.parse_args()


def main():
    a=parse();K=Evaluator(a.run,a.checkpoint,a.threads,a.budget,a.directory);review(K,a)


if __name__=='__main__':main()
