"""Live page of the two-model work of tactics.py: 宣戰兩段式訓練報告.html at the workspace root.

User, 2026-11-19: 「寫一份新HTML報告去即時追蹤當前模型的訓練結果」.
User, 2026-11-23: 「目前雙模型的訓練架構是甚麼，幫我在報告中畫出來，並幫我把沒用到的結果都從報告中移出」 -- the page is now
what runs now, the training layout drawn as a flow, every approach side by side on the same validation (the fixed 400
deals to screen, 400 fresh deals to confirm), and the compute in use.  The earlier sections (turn-model checks, state
changes, whole-game data, the 11-20/21 paired games, every per-version table) left the page; their record is in
sim/HISTORY.md, and the page as it was is kept in the scratchpad backup only.

2026-11-23 15:10 on (user: 「那目前目標就是把搜尋學到的東西練進一次推論的網路」): the layout drawn is the self-play loop
(selfplay/loop, selfplay_loop.py); each checked loop version joins the side-by-side table (self_rows), its fresh deals
paired with the main model alone on the same batch.

Reads <run>/diagnostics/tactics-20261119/: the run folders listed in APPROACHES (games.jsonl, progress.json), the data
line's run.log, selfplay/loop (state.json, history.jsonl, the round's play run.log), loop/state.json and
after/loop/state.json.  Nothing is computed that needs the engine or torch: any python 3.

  python tactics_report.py                 once
  python tactics_report.py --watch 120     rebuild every 120 s (the page reloads itself)
"""
import argparse
import datetime
import html
import json
import math
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'sim' / 'runs' / 'ygo04-rules1120' / 'diagnostics' / 'tactics-20261119'
OUT = ROOT / '宣戰兩段式訓練報告.html'
E = lambda s: html.escape(str(s), quote=True)


# ---------------------------------------------------------------- data
def read_json(path, default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):return default


def sign_p(b, c):
    k = b + c
    if not k:return 1.
    return min(1., 2 * sum(math.comb(k, i) for i in range(min(b, c) + 1)) / 2 ** k)


# ---------------------------------------------------------------- html pieces
def pct(x, d=1):return f'{100 * x:.{d}f}%'


def tile(label, val, note=''):
    return (f'<div class="tile"><div class="tile-label">{E(label)}</div><div class="tile-value">{val}</div>'
            + (f'<div class="tile-note">{note}</div>' if note else '') + '</div>')


def segbar(parts, aria, unit='副'):
    total = sum(c for _, c, _ in parts) or 1;blocks = [];legend = []
    for label, c, cls in parts:
        legend.append(f'<li><span class="sw {cls}"></span>{E(label)} <b>{c:g}</b></li>')
        if not c:continue
        share = c / total;txt = f'{c:g}' if share >= .06 else ''
        blocks.append(f'<div class="seg {cls}" style="flex:{c} 1 0" tabindex="0" data-tip="{E(f"{c:g} {unit}（{pct(share)}）")}&#10;{E(label)}"><span>{txt}</span></div>')
    return f'<div class="segbar" role="img" aria-label="{E(aria)}">{"".join(blocks)}</div><ul class="legend">{"".join(legend)}</ul>'


def table(head, rows, num=(), cls=''):
    th = ''.join(f'<th class="{"n" if i in num else ""}">{E(h)}</th>' for i, h in enumerate(head))
    body = ''.join('<tr>' + ''.join(f'<td class="{"n" if i in num else ""}">{c}</td>' for i, c in enumerate(r)) + '</tr>' for r in rows)
    return f'<div class="tw {cls}"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def badge(text):
    cls = {'完成': 'done', '進行中': 'live', '過關': 'done', '沒過': 'bad', '沒有回應': 'bad', '超過': 'bad', '生效中': 'live', '通過': 'ok', '弱點': 'bad',
           '部分完成': 'live', '還沒做': 'idle', '暫停': 'idle', '複驗中': 'live', '篩選過，待複驗': 'live', '沒接上': 'bad', '對照': 'idle',
           '互打中': 'live', '訓練新一版': 'live', '驗證中': 'live', '換下一輪': 'live', '暫停中': 'idle', '出錯': 'bad'}.get(text, 'idle')
    return f'<span class="badge {cls}">{E(text)}</span>'


# ---------------------------------------------------------------- compute in use right now
SAMPLE = dict(t=0., cpu={}, system=None)  # the previous build's cpu seconds per process: usage = the change since then


def evening(now=None):
    """kill_search.evening: weekday 18:00-02:00, when all jobs together may use half of the CPU."""
    shifted = (now or datetime.datetime.now()) - datetime.timedelta(hours=2)
    return shifted.weekday() < 5 and shifted.hour >= 16


def gpu_now():
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    def ask(args):return subprocess.run(['nvidia-smi'] + args, capture_output=True, text=True, timeout=15, creationflags=flags).stdout.strip()
    try:
        utils = [];name = used = total = None
        for i in range(3):  # utilisation jumps from one moment to the next: three looks
            name, util, used, total = [x.strip() for x in ask(['--query-gpu=name,utilization.gpu,memory.used,memory.total', '--format=csv,noheader,nounits']).splitlines()[0].split(',')]
            utils.append(float(util))
            if i < 2:time.sleep(.4)
        pids = {int(x) for x in ask(['--query-compute-apps=pid', '--format=csv,noheader']).split() if x.strip().isdigit()}
        return dict(name=name, util=sum(utils) / len(utils), used=float(used) / 1024, total=float(total) / 1024, pids=pids)
    except Exception:
        return None


def job_of(cmd, runs):
    """(key, label) of a python process this page knows, else None."""
    text = ' '.join(cmd)
    if 'tactics_report.py' in text:return 'page', '這一頁的自動更新'
    if 'tactics.py' in text:
        name = Path(cmd[cmd.index('--out') + 1]).name if '--out' in cmd and cmd.index('--out') + 1 < len(cmd) else None
        if ' fit' in f' {text} ' and '--data' in text:return 'fit', '訓練回合模型'
        if 'strategy' in cmd:return 'strategy', '訓練策略模型'
    if 'tactic_state.py' in text:return 'state', '訓練狀態的改變'
    if 'selfplay_recheck.py' in text:return 'recheck', '量老師換步有多少是抽樣雜訊（同一步換新世界重搜）'
    if 'selfplay_fit.py' in text:
        if 'probe-r00' in text:return 'selffit-probe', '試訓練配方（同一份互打資料）'
        return ('selffit-prior', '比較另一種訓練目標：訓練中') if 'prior' in cmd else ('selffit', '互打迴圈：訓練新一版網路')
    if 'prior_r00.py' in text:return 'priorctl', '比較另一種訓練目標（主控程序）'
    if 'selfplay_loop.py' in text:return 'selfloop', '互打迴圈（主控程序）'
    if any(k in text for k in ('strat_tune.py', 'after_state.py', 'after_loop.py', 'two_stage_loop.py', 'strat_net.py')):return 'student', '訓練學生（策略網路／評估模型）'
    if 'tactics.py' in text:
        if 'explore' in cmd:return f'explore:{name}', '資料線：老師打整場、收訓練資料'  # its games file is large: not read here
        if name:
            try:rel = Path(cmd[cmd.index('--out') + 1]).resolve().relative_to(BASE.resolve()).as_posix()
            except ValueError:rel = name
            for a in approaches():
                for which, where in (('fixed', '固定牌'), ('fresh', '新牌'), ('fresh_ref', '新牌，只用主模型對照')):
                    if a.get(which) == rel:return f'run:{rel}', f'驗證對打：{a["name"]}（{where}）'
            if rel.startswith(SELF + '/') and rel.endswith('/play'):return f'run:{rel}', '互打迴圈：主模型＋老師雙方互打、記錄每個決策'
            if rel.startswith(SELF + '/'):return f'run:{rel}', '互打迴圈：驗證對打'
            return f'run:{rel}', f'{"重播" if "replay" in cmd else "對打"}'
    if 'train_ygo' in text:return 'main', '主訓練'
    if any(k in text for k in ('hold_probe', 'training_report.py', 'concept_exam_watch', 'ygo_training_watch', 'run_exploiter', 'cpp_eval_worker')):
        return 'aux', '主訓練周邊（報告看守、留牌實測等）'
    if 'mcts_calibrate' in text or 'kill_search' in text:return 'search', '其他搜尋分析'
    return None


def compute_now(runs):
    """Per job: python processes, cores in use (cpu seconds since the previous build / the time between), memory, how many
    of them infer on the GPU, how many cores they are allowed.  None without psutil."""
    try:import psutil
    except ImportError:return None
    def snapshot():
        procs = {}
        for p in psutil.process_iter(['pid', 'ppid', 'name', 'create_time', 'cpu_times', 'memory_info']):
            i = p.info;ct = i.get('cpu_times')
            procs[i['pid']] = dict(ppid=i.get('ppid'), name=(i.get('name') or '').lower(), born=i.get('create_time') or 0., cpu=(ct.user + ct.system) if ct else None,
                                   rss=i['memory_info'].rss if i.get('memory_info') else 0, at=time.time())  # at: when this process was read
        st = psutil.cpu_times();total = sum(st);return procs, (total - st.idle, total), time.time()
    if not SAMPLE['cpu'] or time.time() - SAMPLE['t'] > 900:  # nothing to compare with yet: a five-second look
        procs, system, t = snapshot();SAMPLE.update(t=t, cpu={pid: (p['born'], p['cpu'], p['at']) for pid, p in procs.items()}, system=system);time.sleep(5.)
    procs, system, t = snapshot();window = max(t - SAMPLE['t'], 1e-6);ncpu = psutil.cpu_count() or 1
    busy = (system[0] - SAMPLE['system'][0]) / max(system[1] - SAMPLE['system'][1], 1e-9) * ncpu
    jobs = {};owner = {}
    for pid, p in procs.items():
        if not p['name'].startswith('python'):continue
        try:found = job_of(psutil.Process(pid).cmdline(), runs)
        except (psutil.Error, OSError, ValueError):found = None
        if found:owner[pid] = found
    def job(pid, depth=0):
        if pid in owner:return owner[pid]
        p = procs.get(pid)
        return job(p['ppid'], depth + 1) if p and p['ppid'] in procs and depth < 8 else None
    gpu = gpu_now()
    for pid, p in procs.items():
        if not p['name'].startswith('python'):continue
        found = job(pid)
        if not found:continue
        j = jobs.setdefault(found[0], dict(label=found[1], n=0, cores=0., rss=0, gpu=0, allowed=set()))
        j['n'] += 1;j['rss'] += p['rss'];before = SAMPLE['cpu'].get(pid)
        if before and before[0] == p['born'] and before[1] is not None and p['cpu'] is not None:
            j['cores'] += max(0., p['cpu'] - before[1]) / max(p['at'] - before[2], 1e-6)
        if gpu and pid in gpu['pids']:j['gpu'] += 1
        try:j['allowed'].add(len(psutil.Process(pid).cpu_affinity()))
        except (psutil.Error, OSError, AttributeError):pass
    SAMPLE.update(t=t, cpu={pid: (p['born'], p['cpu'], p['at']) for pid, p in procs.items()}, system=system)
    mem = psutil.virtual_memory()
    return dict(jobs=jobs, busy=busy, ncpu=ncpu, window=window, gpu=gpu, ram_used=mem.used / 2 ** 30, ram_total=mem.total / 2 ** 30)


def compute_section(runs):
    c = compute_now(runs)
    if c is None:return '<section class="card"><h2>現在用了多少算力</h2><p class="lede">產生這一頁的 python 沒有 psutil，列不出來。</p></section>'
    n = c['ncpu'];ours = min(sum(j['cores'] for j in c['jobs'].values()), c['busy']);others = max(0., c['busy'] - ours);idle = max(0., n - c['busy']);late = evening()
    main = read_json(ROOT / 'sim' / 'runs' / 'ygo04-rules1120' / 'status.json', {}) or {}
    limit = (f'生效中：這一頁的工作合計 {ours:.1f} 顆，上限 {n // 2} 顆' if late else '現在沒有限制')
    over = late and ours > n / 2 + .75
    tiles = [tile('CPU', pct(c['busy'] / n, 0), f'{c["busy"]:.1f}／{n} 顆核心在忙'),
             tile('顯示卡', pct(c['gpu']['util'] / 100, 0) if c['gpu'] else '－', E(c['gpu']['name'].replace('NVIDIA GeForce ', '')) if c['gpu'] else '讀不到 nvidia-smi'),
             tile('顯示卡記憶體', f'{c["gpu"]["used"]:.1f} GB' if c['gpu'] else '－', f'共 {c["gpu"]["total"]:.0f} GB，含桌面和其他程式' if c['gpu'] else ''),
             tile('記憶體', f'{c["ram_used"]:.0f} GB', f'共 {c["ram_total"]:.0f} GB'),
             tile('平日晚上的 CPU 限制', badge('超過' if over else ('生效中' if late else '沒有限制')), E(limit if late else '平日 18:00～隔天 02:00 才限制一半'))]
    r1 = lambda x: round(x, 1)
    bar = segbar([('這一頁的工作', r1(ours), 'gain'), ('其他程式', r1(others), 'both'), ('閒置', r1(idle), 'neither')], f'{n} 顆 CPU 核心現在的用途', unit='顆核心')
    def cores_allowed(j):
        if not j['allowed']:return '－'
        return f'全部 {n} 顆' if min(j['allowed']) >= n else f'限 {min(j["allowed"])} 顆'
    def share(x, cls=''):
        return f'<div class="share"><span>{pct(x / n, 0)}</span><div class="mini {cls}"><i style="width:{min(100., 100 * x / n):.1f}%"></i></div></div>'
    rows = [[E(j['label']) + (f' <span class="sub">{E(k[4:])}</span>' if k.startswith('run:') else ''), j['n'], f'{j["cores"]:.1f}', share(j['cores']), j['gpu'] if c['gpu'] else '－',
             f'{j["rss"] / 2 ** 30:.1f} GB', cores_allowed(j)] for k, j in sorted(c['jobs'].items(), key=lambda kv: -kv[1]['cores'])]
    if 'main' not in c['jobs']:
        rows.append([E(f'主訓練（{"暫停" if str(main.get("status", "")).startswith("paused") else main.get("status", "沒有在跑")}，u{main.get("updates", "?")}）'), 0, '0.0', share(0.), 0 if c['gpu'] else '－', '0 GB', '－'])
    rows.append(['其他程式 <span class="sub">系統、瀏覽器、編輯器等</span>', '－', f'{others:.1f}', share(others, 'other'), '－', '－', '－'])
    rows.append(['<b>全機合計</b>', '－', f'<b>{c["busy"]:.1f}</b>', share(c['busy'], 'other'), '－', f'{c["ram_used"]:.0f} GB', f'共 {n} 顆'])
    return ('<section class="card"><h2>現在用了多少算力</h2>'
            f'<p class="lede">CPU 是過去 {c["window"]:.0f} 秒的平均，顯示卡是產生這一頁當下看 3 次的平均。一個搜尋程序用一顆核心；「用顯示卡推論」的程序只有模型計算放在顯示卡，其餘仍在 CPU。</p>'
            f'<div class="tiles">{"".join(tiles)}</div>{bar}'
            + table(['工作', '程序數', '用掉的核心', '佔全機 CPU', '用顯示卡推論', '記憶體', '可用核心'], rows, num=(1, 2, 4, 5), cls='wrap1')
            + '<p class="note">顯示卡記憶體在 Windows 上分不出每個程序各用多少，只有總數。記憶體是各程序的實體用量相加，共用的部分會重複算到一點。</p></section>')


# ---------------------------------------------------------------- sections
_CHECK = {}


def check_games(folder):
    """A play run by (seed, focus): won, moves changed, seconds of thinking.  Read again only when the file has grown."""
    path = BASE / folder / 'games.jsonl'
    try:size = path.stat().st_size
    except OSError:return {}
    hit = _CHECK.get(str(path))
    if hit and hit[0] == size:return hit[1]
    out = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            try:g = json.loads(line)
            except ValueError:continue
            if g.get('status') != 'done':continue
            ds = (g.get('decisions') or {}).get(str(g['focus'])) or []
            out[(g['seed'], g['focus'])] = (bool(g['won']), sum(1 for x in ds if x.get('changed')), sum(x.get('seconds', 0) for x in ds))
    _CHECK[str(path)] = (size, out);return out


def progress(folder):
    """tasks / done of a run folder, and whether it is still playing (updated within 30 minutes, not stopped)."""
    p = read_json(BASE / folder / 'progress.json', {}) or {}
    try:age = (datetime.datetime.now() - datetime.datetime.strptime(p.get('updated', ''), '%Y-%m-%d %H:%M:%S')).total_seconds()
    except ValueError:age = 1e9
    tasks = p.get('tasks') or 0;done = p.get('done') or 0
    return dict(tasks=tasks, done=done, live=bool(tasks) and done < tasks and age < 1800 and not (BASE / folder / 'stop.request').exists())


def data_line(name='x5-teach'):
    """The teacher's data line from its log (its games file is too large to read every two minutes)."""
    d = BASE / name;deals = failed = 0;times = []
    try:log = (d / 'run.log').read_text(encoding='utf-8').splitlines()
    except OSError:log = []
    for l in log:
        if ': winner ' in l:
            deals += 1
            try:times.append(datetime.datetime.strptime(l[1:20], '%Y-%m-%d %H:%M:%S'))
            except ValueError:pass
        elif ' failed' in l:failed += 1
    now = datetime.datetime.now();recent = [t for t in times if (now - t).total_seconds() <= 3600]
    p = progress(name);stopped = (d / 'stop.request').exists() or (bool(log) and log[-1].rstrip().endswith(' ended'))
    state = '還沒開始' if not log else ('暫停' if stopped else ('進行中' if p['live'] else '沒有回應'))
    rate = len(recent) / max(600., (now - min(recent)).total_seconds()) * 3600 if len(recent) >= 5 else None
    return dict(deals=deals, failed=failed, state=state, rate=rate)


FIXED = 'h1-main-hell';FRESH = 'after/n1-main-hell-new'  # the main model alone against Hell: on the fixed 400 deals / on the fresh 400 deals
# Every approach side by side on the same validation (user, 2026-11-22 23:46: 「原本的之前的做法V8不是有比較高的勝率」).  fixed: seeds
# 7800001-7800400, played by every candidate since 11-21 -- a screen only, its best score is picked over a dozen times; fresh: seeds
# 7810001-7810400, unplayed before 11-23 06:21 -- a pass counts only here (four steps: 65.5% fixed, 58.8% fresh).
APPROACHES = [
    dict(key='main', name='只用主模型', how='主模型 u13516 自己打，什麼都不加。其他每一列都和它逐副比', train='', fixed=FIXED, fresh=FRESH),
    dict(key='teacher', name='老師：往後看到回合結束', how='每個選項在 8 個假想世界由主模型替雙方打到回合結束，用盤面評分比較。新牌這一格是省時版（先試 2 個世界，有希望的才補到 8 個；互打迴圈用的就是它）',
         train='不用訓練；現場算，太慢，只在訓練時用', fixed='h2-strat-hell', fresh='after/n2-teach-race-hell-new'),
    dict(key='step4', name='看四步', how='引擎把每個選項往下走 4 個決策，用主模型的估計值評分；只在出手的步之間比', train='不用訓練', fixed='after/s4-step4-main-hell',
         fresh='after/n4-step4-main-hell-new'),
    dict(key='studentA', name='學生 A：策略網路（第 9 版）', how='主模型的複本學老師的分數；打牌時主模型照打，只在主要決策問它，夠有把握才換。第 8 版同樣 239 勝', train='訓練過 9 版，暫停',
         fixed='loop/v009-hell', fresh=None),
    dict(key='studentB1', name='學生 B：評估模型，走一步（第 2 版）', how='引擎把每個選項走一步，評估模型（學老師量到的回合結束結果）評走完的盤面；只在出手的步之間比',
         train='訓練過 2 版，暫停', fixed='after/a2-same-v002-hell', fresh=None),
    dict(key='studentB2', name='學生 B：評估模型，看兩步', how='同上，走兩步再評分', train='試訓練 1 版', fixed='after/r2-root2-a-hell', fresh=None),
]


SELF = 'selfplay/loop'  # the self-play loop (selfplay_loop.py, 2026-11-23 15:10 on)
PRIOR = 'selfplay/prior-r00'  # round 0's rows fitted with --target prior (2026-11-24), checked on round 0's fresh deals


def self_history():
    try:return [json.loads(l) for l in (BASE / SELF / 'history.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    except (OSError, ValueError):return []


def self_rows():
    """One APPROACHES row per checked (or checking) loop version.  Its fresh deals are a batch of its own, so its reference
    there is the main model alone on that batch (fresh_ref), not FRESH."""
    st = read_json(BASE / SELF / 'state.json', {}) or {};done = {h['round'] for h in self_history()};out = []
    for k in sorted(done | ({st['round']} if st.get('phase') == 'check' else set())):
        r = f'{SELF}/r{k:02d}'
        out.append(dict(key=f'self{k + 1}', name=f'互打第 {k + 1} 版：網路自己打（一次推論）', how=('主模型' if k == 0 else f'互打第 {k} 版') + '加老師雙方互打，再從互打記錄訓練出來的網路；打牌時只用它，不往後看'
                        '（就是放進遊戲時的樣子）。新牌是這一輪自己的一批，和只用主模型在同一批比', train=('驗證中' if k not in done else '互打迴圈產生'),
                        fixed=f'{r}/check-fixed', fresh=f'{r}/check-fresh', fresh_ref=f'{r}/check-fresh-main'))
    if (BASE / PRIOR).exists():  # 2026-11-24: the same round-0 rows fitted with the other target, to choose the recipe
        out.append(dict(key='self1prior', name='互打第 1 版（另一種訓練目標）', how='同一份第 0 輪互打記錄，改用「主模型的選項機率，按老師的分數加權」當訓練目標'
                        '（互打第 1 版用的是「老師改掉的那一步」）。同一批新牌比，用來決定之後用哪一種目標', train='比較用，練 1 版',
                        fixed=f'{PRIOR}/check-fixed', fresh=f'{PRIOR}/check-fresh', fresh_ref=f'{SELF}/r00/check-fresh-main'))
    return out


def approaches():return APPROACHES + self_rows()


def selfplay_line():
    """The loop's state, its round, and how far that round's self-play is (from the play run.log, like data_line)."""
    st = read_json(BASE / SELF / 'state.json', {}) or {};k = st.get('round', 0)
    D = data_line(f'{SELF}/r{k:02d}/play');p = progress(f'{SELF}/r{k:02d}/play');stopped = (BASE / SELF / 'stop.request').exists()
    phase = st.get('phase', '')
    label = {'play': '互打中', 'fit': '訓練新一版', 'check': '驗證中', 'idle': '換下一輪', 'stopped': '暫停', 'failed': '出錯'}.get(phase, '還沒開始')
    if stopped and phase not in ('stopped', 'failed'):label = '暫停中'
    return dict(round=k, phase=phase, label=label, deals=D['deals'], failed=D['failed'], rate=D['rate'], tasks=p['tasks'] or 0, hist=self_history(),
                net=Path(st.get('net') or '').name, checking=st.get('checking'))


def versus(cand, ref):
    """cand against the main model alone on the same (seed, seat); None before they share a deal."""
    keys = sorted(set(cand) & set(ref))
    if not keys:return None
    n = len(keys);oa = sum(cand[k][0] and not ref[k][0] for k in keys);ob = sum(ref[k][0] and not cand[k][0] for k in keys)
    return dict(n=n, wins=sum(cand[k][0] for k in keys), ref_wins=sum(ref[k][0] for k in keys), only=oa, only_ref=ob, p=sign_p(oa, ob), think=sum(cand[k][2] for k in keys) / n)


def board_rows():
    ref = dict(fixed=check_games(FIXED), fresh=check_games(FRESH));rows = []
    good = lambda v: bool(v) and v['only'] > v['only_ref'] and v['p'] < .05
    for a in approaches():
        fx = versus(check_games(a['fixed']), ref['fixed'])
        fr = versus(check_games(a['fresh']), check_games(a['fresh_ref']) if a.get('fresh_ref') else ref['fresh']) if a['fresh'] else None
        fp = progress(a['fixed']);rp = progress(a['fresh']) if a['fresh'] else dict(live=False, done=0, tasks=0)
        if a['key'] == 'main':v = '對照'
        elif a['fresh'] and (rp['live'] or (fr and fr['n'] < 300)):v = '複驗中'
        elif a['fresh'] and fr:v = '過關' if good(fr) else '沒過'
        elif fx and fx['n'] >= 200:v = '篩選過，待複驗' if good(fx) else '沒過'
        else:v = '資料不夠'
        rows.append(dict(a, fx=fx, fr=fr, fp=fp, rp=rp, verdict=v))
    return rows


def minutes(sec):
    if sec is None:return '—'
    return '幾乎不用' if sec < 3 else (f'{sec:.0f} 秒' if sec < 90 else f'{sec / 60:.1f} 分鐘')


def board_section(rows):
    hh = versus(check_games('h0-hell-hell'), check_games(FIXED))
    def cell(r, which):
        v = r[which];pr = r['fp'] if which == 'fx' else r['rp']
        if not v:return '<span class="sub">' + ('剛開始' if pr['live'] else '沒有打') + '</span>'
        out = f'<b>{pct(v["wins"] / v["n"])}</b> <span class="sub">{v["wins"]}／{v["n"]} 副</span>'
        if r['key'] == 'main':
            if which == 'fx' and hh:out += f'<div class="sub">地獄對地獄 {pct(hh["wins"] / hh["n"])}</div>'
        else:
            out += (f'<div class="sub">只用主模型 {pct(v["ref_wins"] / v["n"])}<br>只有它贏 {v["only"]}、只有主模型贏 {v["only_ref"]}，'
                    + ('p &lt; 0.001' if v['p'] < 1e-3 else f'p = {v["p"]:.2g}') + '</div>')
        if pr['live']:out += f'<div class="sub">打到 {pr["done"]}／{pr["tasks"]}</div>'
        return out
    def think(r):
        if r['key'] == 'main':return '—'
        a = r['fx']['think'] if r['fx'] else None;b = r['fr']['think'] if r['fr'] else None
        if a is not None and b is not None and abs(a - b) > .3 * max(a, b, 1):return f'{minutes(a)}<div class="sub">新牌這一格 {minutes(b)}</div>'
        return minutes(a if a is not None else b)
    body = [[f'<b>{E(r["name"])}</b><div class="sub">{E(r["how"])}' + (f'<br>{E(r["train"])}' if r['train'] else '') + '</div>', cell(r, 'fx'), cell(r, 'fr'), think(r), badge(r['verdict'])]
            for r in rows]
    return ('<section class="card"><h2>各做法並列：同一套驗證</h2>'
            '<p class="lede">全部對遊戲裡現在的地獄 u11712，每一格都和「只用主模型」在同一副牌、同一個座位逐副比。<b>過關只看新牌</b>：只有它贏的副數明顯比只有主模型贏的多（p &lt; 0.05）。'
            '固定的 400 副被十幾個候選重複用過，挑出來的最高分會偏高（看四步在固定牌 65.5%、新牌 58.8%），所以只拿來篩選。'
            '互打迴圈的每一版各自另開一批新牌，新牌那一格比的是只用主模型在<b>同一批</b>的成績。</p>'
            + table(['做法', '篩選：固定 400 副', '複驗：新 400 副', '每局多想', '判定'], body, cls='board')
            + '<p class="note">每局多想：自己的決策加起來多花的時間，機器全滿時量的。學生 A 只多一次推論，幾乎不花時間；老師原版約 18 分鐘、省時版約 7 分鐘。</p></section>')


def status_section(rows, D):
    R = {r['key']: r for r in rows};loop = read_json(BASE / 'loop' / 'state.json', {}) or {};after = read_json(BASE / 'after' / 'loop' / 'state.json', {}) or {}
    main = read_json(ROOT / 'sim' / 'runs' / 'ygo04-rules1120' / 'status.json', {}) or {};t = R['teacher'];tv = t['fr']
    paused = str(main.get('status', '')).startswith('paused');S = selfplay_line()
    sp = (f'第 {S["round"]} 輪互打（{"主模型" if S["round"] == 0 else "第 " + str(S["round"]) + " 版"}＋老師）：<b>{S["deals"]:,}</b>／{S["tasks"] or "?"} 副'
          + (f'，最近一小時約 {S["rate"]:.0f} 副' if S['rate'] and S['phase'] == 'play' else '') + (f'；失敗 {S["failed"]} 筆' if S['failed'] else '')
          + (f'；已驗證 {len(S["hist"])} 版' if S['hist'] else '；還沒有訓練出來的版本'))
    tiles = [tile('互打迴圈（現在的主要工作）', badge(S['label']), sp),
             tile('老師在新牌複驗', badge(t['verdict']), (f'打到 {t["rp"]["done"]}／{t["rp"]["tasks"]}；' if t['rp']['live'] else '')
                  + (f'{pct(tv["wins"] / tv["n"])}，只用主模型 {pct(tv["ref_wins"] / tv["n"])}（{tv["n"]} 副）' if tv else '')),
             tile('之前的做法', badge('暫停'), f'資料線 <code>x5-teach</code> 收了 {D["deals"]:,} 副後停下（換成互打）；學生 A 停在第 {loop.get("version", "?")} 版、學生 B 停在第 {after.get("version", "?")} 版'),
             tile('主訓練', badge('暫停' if paused else str(main.get('status', '?'))), f'u{main.get("updates", "?")}；要您明說才重啟'),
             tile('遊戲裡的地獄', badge('不動'), 'u11712；您說過先不放進遊戲')]
    said = [];base = rows[0]
    for r in rows[1:]:
        v = r['fr'] or r['fx'];where = '新牌' if r['fr'] else '固定牌'
        if r['verdict'] == '過關':said.append(f'<b>{E(r["name"])}</b>：新牌複驗過關（{pct(v["wins"] / v["n"])}）')
        elif r['verdict'] == '複驗中':said.append(f'<b>{E(r["name"])}</b>：固定牌 {pct(r["fx"]["wins"] / r["fx"]["n"])}，正在新牌複驗' if r['fx'] else f'<b>{E(r["name"])}</b>：正在新牌複驗')
        elif v:said.append(f'<b>{E(r["name"])}</b>：{where} {pct(v["wins"] / v["n"])}（同樣的牌只用主模型 {pct(v["ref_wins"] / v["n"])}），'
                           + ('比只用主模型差' if v['only_ref'] > v['only'] and v['p'] < .05 else ('篩選過、待複驗' if r['verdict'].startswith('篩選過') else '分不出比只用主模型好')))
    passed = [r for r in rows if r['verdict'] == '過關']
    head = ('<b>在新牌複驗過關的：' + '、'.join(E(r['name']) for r in passed) + '。</b>') if passed else '<b>到目前還沒有任何做法在新牌複驗過關。</b>'
    return (f'<section class="card"><h2>現在的狀況</h2><div class="tiles st">{"".join(tiles)}</div><p class="now2">{head}</p>'
            '<ul class="said">' + ''.join(f'<li>{s}</li>' for s in said) + '</ul></section>')


def architecture_section(rows, D):
    R = {r['key']: r for r in rows};loop = read_json(BASE / 'loop' / 'state.json', {}) or {};after = read_json(BASE / 'after' / 'loop' / 'state.json', {}) or {}
    tt = (R['teacher']['fr'] or {}).get('think');S = selfplay_line();k = S['round']
    def node(title, tag, text, cls=''):return f'<div class="node {cls}"><div class="nh"><b>{title}</b>{tag}</div><p>{text}</p></div>'
    def edge(text):return f'<div class="edge"><span>{text}</span></div>'
    step = lambda ph: badge(S['label']) if S['phase'] == ph else ''
    net_k = '主模型 u13516' if k == 0 else f'互打第 {k} 版'
    last = S['hist'][-1] if S['hist'] else None
    flow = ''.join([
        node(f'網路 N<sub>k</sub>（現在 k = {k}：{E(net_k)}）', badge('起點是主模型 u13516'),
             '一次推論就出牌的網路，和主模型同一個架構、同一套記憶。第 0 輪用主模型；之後每一輪換成上一輪訓練出來的版本（比上一版明顯差就不換）。', 'base'),
        edge('雙方都由「網路 N<sub>k</sub>＋老師」出牌'),
        node('老師：往後看到回合結束', badge('只在訓練時用'),
             '只用自己看得到的資訊，重抽假想世界（對方的手牌、牌堆順序）；每個選項由網路 N<sub>k</sub> 替雙方打到這個回合結束，用盤面評分（N<sub>k</sub> 的估計值校正成勝率）比較；'
             '明顯比較好（領先 0.03、可信度 z ≥ 2）才換。'
             + (f'每局多想約 {minutes(tt)}，' if tt else '每局要多想好幾分鐘，') + '所以不放進遊戲。'
             + (f'新牌複驗：{pct(R["teacher"]["fr"]["wins"] / R["teacher"]["fr"]["n"])}，只用主模型 {pct(R["teacher"]["fr"]["ref_wins"] / R["teacher"]["fr"]["n"])}。' if R['teacher']['fr'] else '')),
        edge('每一輪互打一批牌（第 0 輪 1,000 副），每個有選擇的決策都記下：盤面、記憶、每個選項比網路那一步好多少、最後誰贏'),
        node('互打記錄', step('play'), f'這一輪已打 {S["deals"]:,}／{S["tasks"] or "?"} 副' + (f'，最近一小時約 {S["rate"]:.0f} 副' if S['rate'] and S['phase'] == 'play' else '') + '。'),
        edge('訓練'),
        node(f'訓練出 N<sub>k+1</sub>', step('fit'),
             '只訓練「盤面摘要之後」的幾層，記憶和 N<sub>k</sub> 完全一樣，可以自己打整局。出牌：老師有把握換掉的步，學成老師選的那一步；其他決策維持原樣。'
             '估計值：學互打實際打完的勝負。然後重新校正成勝率，下一輪的老師就用它評分。', 'key'),
        edge('N<sub>k+1</sub> 自己打（一次推論、不往後看），對遊戲裡現在的地獄'),
        node('驗證', step('check'), '① 篩選：固定的 400 副，和只用主模型逐副比；② 複驗：這一輪另開 400 副沒打過的新牌，主模型自己、上一版自己也打同一批。'
             '新牌上明顯贏過只用主模型（p &lt; 0.05）才算過關。'
             + (f'最近一版（{E(last["version"])}）：新牌 {pct(last["checks"]["fresh"]["rate"])}，只用主模型 {pct(last["checks"]["fresh"]["reference_rate"])}。' if last else '還沒有版本驗證完。'), 'check'),
        edge('N<sub>k+1</sub> 和它的老師打下一輪；過關也先不放（您 11-22 說先專注訓練）'),
        node('遊戲裡的地獄 u11712', badge('不動'), '要放進遊戲的會是一次推論的網路，不是老師；換之前會先問您。', 'game')])
    plan = [['回合模型：看當前牌面，輸出「狀態」', '網路的估計值（只有一個數：會不會贏），每一輪用互打的勝負重新訓練。另外訓練過的回合模型（這回合打不打得死、交回合後會不會被打死）沒有接進現在的流程', badge('部分完成')],
            ['狀態的改變：回合和回合之間會怎麼變', '自己回合用引擎實際走；對方回合用重抽的假想世界。還沒有學出來的「狀態的改變」模型（MuZero 那種），排在互打之後', badge('還沒做')],
            ['策略模型：預先算出可能的狀態，選最好的路', '老師現場算（只看到這個回合結束）；互打迴圈把老師的選擇練進一次推論的網路，練出來的網路再當下一輪老師的底', badge('進行中')],
            ['往後推好幾個回合', '一輪一輪疊：網路變強，老師在回合結束時的評分也跟著變準，等於看得更遠。看四步（不用訓練）新牌複驗沒過', badge('進行中')]]
    return ('<section class="card"><h2>雙模型訓練架構（現在實際在用的：互打迴圈）</h2>'
            '<p class="lede">遊戲裡只放<b>一次推論的網路</b>。<b>老師</b>（往後看到回合結束）太慢，只在訓練時用：網路加老師雙方互打，再把老師的選擇和實際勝負練回網路；'
            '新網路變成下一輪的底，老師跟著變強。和 AlphaGo Zero 同一個想法。</p>'
            f'<div class="flow">{flow}</div>'
            f'<p class="note">之前的做法（11-23 15:10 停）：主模型打整場、老師替 30 個決策打分（資料線 <code>x5-teach</code>，{D["deals"]:,} 副），學生 A（策略網路）和學生 B（評估模型）去學。'
            '學不起來的主因：學生要學的分數全都是「主模型打到回合結束、再看主模型的估計值」，主模型本身不會變強；而且學生 A 的訓練目標要老師領先約 0.15 才會改首選，老師 0.03 就換。結果仍在下一區並列。</p>'
            '<h3>和您原本構想的對應</h3>' + table(['構想', '現在由誰做', '狀態'], plan, cls='checks') + '</section>')


CSS = """
:root{color-scheme:light;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--grid:#e1e0d9;--axis:#c3c2b7;
--border:rgba(11,11,11,.10);--s1:#2a78d6;--s2:#eb6834;--g1:#898781;--g2:#d6d5ce;--g1-ink:#ffffff;--g2-ink:#0b0b0b;--code:#f0efec}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;
--muted:#898781;--grid:#2c2c2a;--axis:#383835;--border:rgba(255,255,255,.10);--s1:#3987e5;--s2:#d95926;--g1:#898781;--g2:#45443f;--g1-ink:#0b0b0b;
--g2-ink:#f0efec;--code:#2c2c2a}}
:root[data-theme="dark"]{color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;
--border:rgba(255,255,255,.10);--s1:#3987e5;--s2:#d95926;--g1:#898781;--g2:#45443f;--g1-ink:#0b0b0b;--g2-ink:#f0efec;--code:#2c2c2a}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.7 system-ui,-apple-system,"Segoe UI","Microsoft JhengHei","PingFang TC",sans-serif}
main{max-width:980px;margin:0 auto;padding:32px 16px 64px}
header h1{font-size:28px;line-height:1.3;margin:0 0 6px;font-weight:650}
header .sub{color:var(--ink2);margin:0}
.status{display:inline-block;margin-top:12px;padding:2px 10px;border-radius:999px;border:1px solid var(--border);color:var(--ink2);font-size:13px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:20px 22px;margin:18px 0}
.card h2{font-size:19px;margin:0 0 8px;font-weight:650}
.card h3{font-size:15px;margin:22px 0 8px;color:var(--ink2);font-weight:600}
.lede{color:var(--ink2);margin:0 0 14px}
.note{color:var(--ink2);font-size:14px;margin:10px 0 0}
.sub{color:var(--muted);font-size:12.5px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile{border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.tile-label{font-size:13px;color:var(--ink2)}
.tile-value{font-size:26px;font-weight:650;line-height:1.3;margin-top:2px}
.tile-note{font-size:12.5px;color:var(--muted);margin-top:2px}
.badge{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12.5px;border:1px solid var(--border);color:var(--ink2);white-space:nowrap}
.badge.live::before,.badge.done::before,.badge.bad::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;vertical-align:1px}
.badge.live::before{background:var(--s1)}.badge.done::before{background:var(--g1)}.badge.bad::before{background:var(--s2)}
.tile-value .badge{font-size:15px;font-weight:600;padding:2px 12px;white-space:normal}
.share{display:flex;align-items:center;gap:8px;justify-content:flex-end}.share span{min-width:36px;text-align:right;font-variant-numeric:tabular-nums}
.tw.wrap1 th:first-child,.tw.wrap1 td:first-child{white-space:normal;min-width:190px}.tw.wrap1 td:last-child{white-space:nowrap}
.mini{width:64px;height:6px;border-radius:3px;background:var(--grid);overflow:hidden}.mini i{display:block;height:100%;border-radius:3px;background:var(--s1)}
.mini.other i{background:var(--g1)}
.segbar{display:flex;gap:2px;height:28px;margin-top:12px}
.seg{border-radius:4px;display:flex;align-items:center;padding:0 8px;font-size:13px;font-weight:600;min-width:3px;white-space:nowrap;outline-offset:2px}
.seg.both{background:var(--g1);color:var(--g1-ink)}.seg.gain{background:var(--s1);color:#fff}.seg.harm{background:var(--s2);color:#fff}
.seg.neither{background:var(--g2);color:var(--g2-ink)}
.seg:hover,.seg:focus-visible{filter:brightness(1.1)}
.legend{list-style:none;display:flex;flex-wrap:wrap;gap:6px 18px;padding:0;margin:10px 0 0;font-size:13.5px;color:var(--ink2)}
.legend b{color:var(--ink);font-weight:650;margin-left:2px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.sw.both{background:var(--g1)}.sw.gain{background:var(--s1)}.sw.harm{background:var(--s2)}.sw.neither{background:var(--g2)}
.tw{overflow-x:auto;margin-top:10px}
table{border-collapse:collapse;width:100%;min-width:560px;font-size:14px}
.now2{margin:14px 0 0;font-size:15px}
.tiles.st{grid-template-columns:repeat(auto-fit,minmax(min(250px,100%),1fr))}
.said{margin:6px 0 0;padding-left:20px;color:var(--ink2);font-size:14.5px}.said li{margin:4px 0}.said b{color:var(--ink);font-weight:600}
.flow{margin-top:10px}
.node{border:1px solid var(--border);border-radius:10px;padding:10px 14px;background:var(--surface);min-width:0}
.node .nh{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;font-size:15.5px}
.node p{margin:4px 0 0;color:var(--ink2);font-size:14px}
.node.base{background:var(--code)}.node.key{border:1.5px solid var(--s1)}.node.game{border-style:dashed}
.edge{position:relative;margin:0 0 0 26px;padding:7px 0 13px 16px;border-left:2px solid var(--axis);font-size:13px;color:var(--ink2)}
.edge::after{content:"";position:absolute;left:-7px;bottom:-1px;border-left:6px solid transparent;border-right:6px solid transparent;border-top:8px solid var(--axis)}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:10px;margin-top:10px}
.pair .node{background:var(--page)}
.tw.board table{min-width:760px}.tw.board td{white-space:normal;font-size:13.5px}.tw.board td:first-child{min-width:230px;white-space:normal}
.tw.board td:nth-child(2),.tw.board td:nth-child(3){min-width:170px}.tw.board td:last-child{white-space:nowrap}
@media (max-width:640px){.tw.board thead{display:none}.tw.board table,.tw.board tbody{display:block;min-width:0}
.tw.board tr{display:flex;flex-wrap:wrap;gap:6px 14px;padding:11px 0;border-bottom:1px solid var(--grid)}
.tw.board td{display:block;border:0;padding:0;min-width:0}.tw.board td:first-child{flex-basis:100%;min-width:0}
.tw.board td:nth-child(2),.tw.board td:nth-child(3){flex:1 1 40%;min-width:0}
.tw.board td:nth-child(2)::before{content:"篩選：固定 400 副";display:block;font-size:12px;color:var(--muted)}
.tw.board td:nth-child(3)::before{content:"複驗：新 400 副";display:block;font-size:12px;color:var(--muted)}
.tw.board td:nth-child(4)::before{content:"每局多想 ";color:var(--muted)}}
.tw.checks table{min-width:0}.tw.checks td{white-space:normal;font-size:13.5px}.tw.checks td:first-child{min-width:120px;white-space:normal}
.tw.checks td:last-child{white-space:nowrap}
.badge.ok::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;vertical-align:1px;background:var(--s1)}
.badge.idle{color:var(--muted)}
@media (max-width:640px){.tw.checks thead{display:none}.tw.checks table,.tw.checks tbody{display:block}
.tw.checks tr{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;padding:9px 0;border-bottom:1px solid var(--grid)}
.tw.checks td{display:block;border:0;padding:0}.tw.checks td:nth-child(1){order:1;flex:1 1 60%}.tw.checks td:nth-child(3){order:2}
.tw.checks td:nth-child(2){order:3;flex-basis:100%;color:var(--ink2)}}
th:first-child,td:first-child{white-space:nowrap}
th{font-weight:600;color:var(--ink2);text-align:left;padding:6px 10px;border-bottom:1px solid var(--axis);white-space:nowrap}
td{padding:6px 10px;border-bottom:1px solid var(--grid);vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
code{background:var(--code);padding:1px 5px;border-radius:4px;font-size:13px}
#tip{position:fixed;z-index:10;pointer-events:none;background:var(--surface);color:var(--ink2);border:1px solid var(--border);border-radius:8px;
padding:6px 10px;font-size:13px;box-shadow:0 4px 16px rgba(0,0,0,.12);max-width:260px}
#tip .tip-strong{color:var(--ink);font-weight:650}
footer{color:var(--muted);font-size:12.5px;margin-top:28px}
"""

JS = """
(() => {
  const tip = document.getElementById('tip');
  const show = (el, x, y) => {
    tip.textContent = '';
    el.dataset.tip.split('\\n').forEach((line, i) => {
      const d = document.createElement('div'); d.textContent = line; if (i === 0) d.className = 'tip-strong'; tip.appendChild(d);
    });
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    let left = x + 14, top = y + 14;
    if (left + r.width > innerWidth - 8) left = x - r.width - 14;
    if (top + r.height > innerHeight - 8) top = y - r.height - 14;
    tip.style.left = Math.max(8, left) + 'px'; tip.style.top = Math.max(8, top) + 'px';
  };
  document.querySelectorAll('[data-tip]').forEach(el => {
    el.addEventListener('pointermove', e => show(el, e.clientX, e.clientY));
    el.addEventListener('pointerleave', () => { tip.hidden = true; });
    el.addEventListener('focus', () => { const r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top); });
    el.addEventListener('blur', () => { tip.hidden = true; });
  });
})();
"""


def build(every=0):
    now = datetime.datetime.now();rows = board_rows();D = data_line()
    status = f'更新於 {now:%Y-%m-%d %H:%M:%S}' + (f' · 每 {every} 秒重新產生，頁面會自己重新載入' if every else ' · 單次產生')
    body = ''.join([
        '<header><h1>宣戰兩段式訓練</h1><p class="sub">網路加老師雙方互打，把老師往後看的判斷練進一次推論的網路；每個做法都過同一套驗證</p>'
        f'<span class="status">{E(status)}</span></header>',
        status_section(rows, D), architecture_section(rows, D), board_section(rows), compute_section({}),
        # 2026-11-23, user: 「把沒用到的結果都從報告中移出」 -- turn-model checks, state changes, whole-game data, the 11-20/21 paired
        # games and every per-version table are no longer shown (2026-11-20 the same: 「報告中過去不能用的數據都能刪掉」).  The record is sim/HISTORY.md.
        f'<footer>主訓練（<code>ygo04-rules1120</code>）仍暫停在 u13516，這一頁的對打不會動到它。資料：<code>{E(BASE)}</code>；'
        f'產生：<code>{E(Path(__file__).resolve())}</code>。</footer>'])
    refresh = f'<meta http-equiv="refresh" content="{every}">' if every else ''
    page = (f'<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh}'
            f'<title>宣戰兩段式訓練</title><style>{CSS}</style></head><body><main>{body}</main><div id="tip" hidden></div><script>{JS}</script></body></html>')
    tmp = OUT.with_suffix('.html.tmp');tmp.write_text(page, encoding='utf-8');tmp.replace(OUT)
    return OUT


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--watch', type=int, default=0, help='rebuild every this many seconds (0: once)')
    args = ap.parse_args()
    if not args.watch:print(build());return
    state = BASE / 'report-watch.json'
    while True:
        try:
            build(args.watch);state.write_text(json.dumps(dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), every=args.watch, page=str(OUT)), ensure_ascii=False), encoding='utf-8')
        except Exception as exc:  # the page must keep coming back after a bad read
            state.write_text(json.dumps(dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), error=f'{type(exc).__name__}: {exc}'), ensure_ascii=False), encoding='utf-8')
        if (BASE / 'report-watch.stop').exists():break
        time.sleep(args.watch)


if __name__ == '__main__':
    main()
