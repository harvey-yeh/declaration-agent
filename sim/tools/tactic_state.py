"""The turn model's output as a state, and how the state changes from turn to turn -- 2026-11-20.

User: 「我原本預想是回合模型輸出是一種狀態，而回合跟回合的關係就是狀態的改變，策略模型就是預先計算可能的狀態，並選擇最好結果
的路」 and 「進攻力跟防守力是相對的，對方用甚麼方式進攻，就可以相對方式應對，所以對牌也會是一種防守」.

state():   one seat's own view (tactics.own_view) + which cards the public log has shown used -> a fixed list of numbers:
           its resources, what it can answer with, what the other seat is known to have to attack with, and the two set
           against each other.  The table of what answers what below is a DRAFT (from the rule book) until the user has
           corrected it; changing it needs no new data.
change:    from the explore runs recorded with --explore-cards (base games, turn by turn): the state a seat passed its
           turn on  ->  the state at its first decision of its next turn (the other seat's turn in between).  Standard
           answer: what the state really was.  Scored on deals not fitted on against "nothing changes" and "the average
           change".
    python tactic_state.py change --data DIR[,DIR..] --out FILE.json      (the training venv python)
Analysis only: trains nothing in the main run.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

CARD = r'([SHDC](?:10|[2-9AJQK]))'
ACT = re.compile(r'^玩家(\d) 發動 ' + CARD + r' (\S+?)(（虛擬）)?(?: → .*)?$')
# DRAFT: what answers what (rule book 2026-08-14, chapters 4 and 8)
STOP = ('C6', 'HJ')            # answer an attack declaration: no more attacks this turn (HJ also destroys the attackers)
WALL = ('SJ', 'CJ')            # 光輝屏障: no attacks on its user for two turns of the other seat
NEGATE = ('H2',)               # 神之宣諭: negates anything, 2 hp, from hand at any time
SEAL = ('HK', 'DK')            # 奇策封鎖: negates a scroll / device being activated, 1 hp, must have been set a turn
BOOST = ('S5', 'C5', 'H5', 'D5', 'S4', 'C4')  # 連擊, 震盪, 矛, 惑心: more or stronger attacks, or a blocker taken away
REVIVE = ('H4', 'D4', 'S2', 'C2')             # 喚醒, 轉生, 復甦: a monster or a scroll back
NAMES = (('hp', '自己的血'), ('hand', '自己的手牌'), ('front', '自己前場戰靈數'), ('back', '自己後場張數'), ('best', '自己最大的擋牌攻擊力'),
         ('stop', '擋攻擊的牌（梅花6在手、紅心J蓋好、屏障生效）'), ('negate', '能無效對方的牌（宣可用、封蓋好）'),
         ('o_hp', '對方的血'), ('o_hand', '對方手牌'), ('o_front', '對方能攻擊的戰靈數'), ('o_best', '對方最大的攻擊力'), ('o_back', '對方後場張數'),
         ('o_boost', '對方還沒用掉的加強攻擊牌'), ('o_negate', '對方還沒用掉的無效牌'),
         ('open', '自己前場是空的'), ('through', '對方現在打得進來的戰靈數'))
KEYS = tuple(k for k, _ in NAMES);LABEL = dict(NAMES)


def note_used(lines, used):
    """used[seat]: the cards the public log has shown that seat activate (a mirrored copy does not use up the real card)."""
    for line in lines or []:
        m = ACT.match(line)
        if m and not m.group(4):used[int(m.group(1))].add(m.group(2))


def state(view, used_other):
    """view: tactics.own_view of a seat; used_other: the other seat's cards the public log has shown used."""
    hand = set(view['hand']);back = {b[0]: b for b in view['back']};mine = [m[1] or 0 for m in view['front']]
    theirs = [m[1] or 0 for m in view['o_front'] if not m[3]];best = max(mine) if mine else 0;hp = view['hp'][0]
    ready = lambda c: c in back and bool(back[c][1])
    stop = int('C6' in hand) + int(ready('HJ')) + int(any(c in back and back[c][2] for c in WALL))
    negate = int(hp > 2 and any(c in hand or c in back for c in NEGATE)) + (sum(1 for c in SEAL if ready(c)) if hp > 1 else 0)
    through = len(theirs) if not mine else sum(1 for a in theirs if a > best)
    out = dict(hp=hp, hand=len(view['hand']), front=len(mine), back=len(view['back']), best=best, stop=stop, negate=negate,
               o_hp=view['hp'][1], o_hand=view['o_hand'] or 0, o_front=len(theirs), o_best=max(theirs) if theirs else 0, o_back=len(view['o_back']),
               o_boost=sum(1 for c in BOOST if c not in used_other), o_negate=sum(1 for c in NEGATE + SEAL if c not in used_other),
               open=int(not mine), through=through)
    return [float(out[k]) for k in KEYS]


def base_games(dirs):
    for d in dirs:
        with open(Path(d) / 'games.jsonl', 'rb') as f:
            for line in f:
                if not line.endswith(b'\n'):break
                g = json.loads(line)
                if g.get('status') == 'done' and g.get('turns') and g['turns'][0].get('cards1') is not None:yield g


def transitions(dirs):
    """(seed, state the turn was passed on, state at the first decision of the next own turn, the summary the main model's
    critic read at the last decision of the passed turn) -- the other seat's turn lies in between."""
    rows = []
    for g in base_games(dirs):
        turns = g['turns'];used = [set(), set()];ends = {}
        for t, r in enumerate(turns):
            m = r['mover']
            if r.get('first') and r['first'].get('cards') and t - 2 in ends and turns[t - 1]['mover'] != m:
                e, s = ends[t - 2];rows.append(dict(seed=g['seed'], turn=t, a=e, b=state(r['first']['cards'], used[1 - m]), s=s))
            note_used(r.get('log'), used)
            if r.get('winner') is None and r.get('cards1'):ends[t] = (state(r['cards1'], used[1 - m]), (r.get('last') or {}).get('s'))
    return rows


def change(args):
    import numpy as np
    import tactics as T
    rows = transitions(args.data.split(','));seeds = [r['seed'] for r in rows];ids = sorted(set(seeds));fold = {s: i % 5 for i, s in enumerate(ids)}
    f = np.array([fold[s] for s in seeds]);A = np.array([r['a'] for r in rows], dtype=np.float32);B = np.array([r['b'] for r in rows], dtype=np.float32)
    S = np.stack([T.unpack(r['s']) if r['s'] else np.zeros(256, dtype=np.float32) for r in rows])
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), deals=len(ids), changes=len(rows), parts=[])
    lines = [f'# how the state changes over the other seat\'s turn ({report["created"]})', '', f'{len(ids)} deals, {len(rows)} changes; 5 folds by deal.', '',
             '| part of the state | before | after | changed | error: nothing changes | error: the average change | error: from the state | from the state, hidden 64 | from the model\'s summary |',
             '|---|---|---|---|---|---|---|---|---|']
    for j, key in enumerate(KEYS):
        y = B[:, j];d = y - A[:, j];pred = {}
        for name, X, hidden in (('state', A, 0), ('state64', A, 64), ('summary', np.concatenate([S, A[:, [0, 1, 2, 3, 7, 8, 11]]], 1), 0)):
            p = np.zeros(len(y), dtype=np.float32)
            for k in range(5):
                tr = f != k;p[~tr] = A[~tr, j] + T.predict(T.train_head(X[tr], d[tr], 'real', hidden, 1e-3), X[~tr])
            pred[name] = float(((p - y) ** 2).mean())
        mean = np.zeros(len(y), dtype=np.float32)
        for k in range(5):mean[f == k] = A[f == k, j] + d[f != k].mean()
        part = dict(key=key, label=LABEL[key], before=float(A[:, j].mean()), after=float(y.mean()), changed=float((d != 0).mean()), same=float((d ** 2).mean()),
                    average=float(((mean - y) ** 2).mean()), state=pred['state'], state64=pred['state64'], summary=pred['summary'])
        report['parts'].append(part)
        lines.append(f'| {key} | {part["before"]:.2f} | {part["after"]:.2f} | {part["changed"]:.0%} | {part["same"]:.3f} | {part["average"]:.3f} | {part["state"]:.3f} | '
                     f'{part["state64"]:.3f} | {part["summary"]:.3f} |')
    lines += ['', 'error = mean squared difference from what the state really was, on deals not fitted on (smaller is better).',
              '"from the model\'s summary": the 256 numbers the main model\'s critic reads plus the plain counts, as the yardstick.']
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


def human_turns(root=None, since=(1, 12, 0)):
    """The recorded human games (read only), every seat from its own view -- user, 2026-11-20: 「可以的話可以參考牌譜中人類視角
    進行模型訓練」.  Finished games of version `since` on: against Hell (seat 0 the human; every finished one on file is a human
    win) and human against human.  Per turn of a seat: who it is, the state at its first frame of the turn, the state once the
    turn had passed, hp before and after, and (when the game went on) the state at its next turn."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'prototype'))
    import replays
    import tactics as T
    root = Path(root) if root else Path(__file__).resolve().parents[2] / '牌譜';rows = []
    ver = lambda t: tuple(int(x) for x in t.lstrip('v').split('.')[:3])
    for p in sorted(root.glob('*' + replays.SUFFIX)):
        try:r = replays.decode(p.read_bytes())
        except Exception:continue
        if r.get('status') != 'finished' or ver(r['game_version']) < since or r.get('winner') not in (0, 1):continue
        if r['mode'] == 'solo' and r.get('difficulty') == 'hell':who = {0: 'human vs Hell', 1: 'Hell vs human'}
        elif r['mode'] == 'multi':who = {0: 'human vs human', 1: 'human vs human'}
        else:continue
        fr = r['frames'];segs = [];used = [set(), set()];known = {}
        for i, f in enumerate(fr):
            s = f['states'][0];key = (s['round'], s['turn'])
            if not segs or segs[-1][0] != key:
                segs.append([key, i, i]);known[i] = [set(used[0]), set(used[1])]  # shown used before this turn began
            else:segs[-1][2] = i
            # a card that is activated is shown to both seats; the log of a recorded game names players, and two players
            # may have the same name, so the recorded action and its actor are read instead
            act = f.get('action') or {};who_acts = f.get('actor')
            if i and who_acts in (0, 1) and act.get('type') in ('play', 'activate') and act.get('card'):
                own = fr[i - 1]['states'][who_acts]['players'][who_acts]
                card = next((c for zone in ('hand', 'back') for c in (own.get(zone) or []) if c and c.get('id') == act['card']), None)
                if card and card.get('base') and not card.get('virtual'):used[who_acts].add(card['base'])
            if s.get('winner') is not None:break
        names = [pl.get('name') for pl in fr[0]['states'][0]['players']]
        for n, ((rnd, m), a, b) in enumerate(segs):
            nxt = segs[n + 1][1] if n + 1 < len(segs) else None;s0 = fr[a]['states'][m];v0 = T.view_of(s0, m)
            if nxt is None or fr[nxt]['states'][m].get('winner') is not None:end = None
            else:end = state(T.view_of(fr[nxt]['states'][m], m), known[nxt][1 - m])
            rows.append(dict(game=r['id'][:16], version=r['game_version'], who=who[m], seat=m, turn=n, won=int(r['winner'] == m), a=a, nxt=nxt, name=names[m],
                             start=state(v0, known[a][1 - m]), attack=attack_part(v0, known[a][1 - m]), end=end, kill=int(n == len(segs) - 1 and r['winner'] == m),
                             hp0=[s0['players'][0]['hp'], s0['players'][1]['hp']], hp1=[fr[b]['states'][m]['players'][0]['hp'], fr[b]['states'][m]['players'][1]['hp']],
                             event=str(fr[a].get('event') or '')[:80]))
    return rows


def model_turns(dirs):
    """The same rows from the base games of explore runs recorded with --explore-cards (the model on both seats)."""
    rows = []
    for g in base_games(dirs):
        used = [set(), set()]
        for n, r in enumerate(g['turns']):
            m = r['mover'];before = [set(used[0]), set(used[1])];note_used(r.get('log'), used)
            if not (r.get('first') and r['first'].get('cards')):continue
            rows.append(dict(game=g['seed'], who='model vs model', seat=m, turn=n, won=int(g.get('winner') == m), start=state(r['first']['cards'], before[1 - m]),
                             attack=attack_part(r['first']['cards'], before[1 - m]), kill=int(r.get('winner') == m),
                             end=state(r['cards1'], used[1 - m]) if r.get('winner') is None and r.get('cards1') else None, hp0=r['hp0'], hp1=r['hp1']))
    return rows


def replaycheck(args):
    """The turn model on the recorded human games, beside the replay viewer's win-rate analysis (user, 2026-11-20: the
    viewer reads both views, the turn model one seat's; both judge the board in front of them -- human against human
    boards test it hardest).  The turn model's heads are fitted on the model's own games only (explore base games), then
    read the humans' own views: P(the game is won) at a turn's start, P(won in this turn), and at the turn's end P(hp is
    lost in the other seat's turn).  --replay: analysis/replay_values.py output (own-view and both-views lines per frame)."""
    import numpy as np
    import tactics as T
    R = json.loads(Path(args.replay).read_text(encoding='utf-8'));M = model_turns(args.data.split(','));H = human_turns()
    after = {(r['game'], r['turn']): r for r in M + H}
    def hit(r):
        o = after.get((r['game'], r['turn'] + 1))
        return None if r['end'] is None or o is None or o['seat'] == r['seat'] else int(o['hp0'][r['seat']] - o['hp1'][r['seat']] > 0)
    XS = lambda rows: np.array([r['start'] + r['attack'] for r in rows], dtype=np.float32);XE = lambda rows: np.array([r['end'] for r in rows], dtype=np.float32)
    col = lambda rows, k: np.array([r[k] for r in rows], dtype=np.float32)
    win = T.train_head(XS(M), col(M, 'won'), 'binary', 0, 1e-3);kill_h = T.train_head(XS(M), col(M, 'kill'), 'binary', 64, 1e-3)
    Mh = [r for r in M if hit(r) is not None];hit_h = T.train_head(XE(Mh), np.array([hit(r) for r in Mh], dtype=np.float32), 'binary', 64, 1e-3)
    for r, p, q in zip(H, T.predict(win, XS(H)), T.predict(kill_h, XS(H))):
        r['p_win'] = float(p);r['p_kill'] = float(q);pt = (R['games'].get(r['game']) or {}).get('points', {}).get(str(r['a']))
        r['own'] = None if pt is None else pt[r['seat']];r['full'] = None if pt is None or pt[2] is None else (pt[2] if r['seat'] == 0 else 1 - pt[2])
    Hh = [r for r in H if hit(r) is not None]
    for r, p in zip(Hh, T.predict(hit_h, XE(Hh))):r['p_hit'] = float(p);r['hit'] = hit(r)
    brier = lambda y, p: float(((np.asarray(p) - np.asarray(y)) ** 2).mean())
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), replay_model=R['meta'], model_turns=len(M), human_turns=len(H), groups=[], events=[], apart=[])
    lines = [f'# the turn model on human games, beside the replay viewer\'s win rates ({report["created"]})', '',
             f'Turn model fitted on {len(M)} turns of the model\'s own games; read on {len(H)} turns of recorded human games.', '',
             '| games | whose turns | turns | reads | tells who wins (AUC) | squared error | mean | agrees with both views (correlation) |', '|---|---|---|---|---|---|---|---|']
    for name, sel in (('human vs human', lambda r: r['who'] == 'human vs human'), ('human vs Hell, both seats', lambda r: 'Hell' in r['who'])):
        for part, cut in (('all turns', lambda r: True), ('first half of the game', lambda r: r['turn'] < r['_half']), ('second half', lambda r: r['turn'] >= r['_half'])):
            last = {}
            for r in H:last[r['game']] = max(last.get(r['game'], 0), r['turn'])
            for r in H:r['_half'] = (last[r['game']] + 1) / 2
            rs = [r for r in H if sel(r) and cut(r) and r['full'] is not None and r['own'] is not None]
            if len(rs) < 20:continue
            y = col(rs, 'won');full = col(rs, 'full');g = dict(games=name, part=part, turns=len(rs), ways=[])
            for label, key in (('turn model (one seat, relative state)', 'p_win'), ('replay analysis, one seat', 'own'), ('replay analysis, both views', 'full')):
                p = col(rs, key);w = dict(reads=label, auc=T.auc(y, p), brier=brier(y, p), mean=float(p.mean()), with_full=float(np.corrcoef(p, full)[0, 1]))
                g['ways'].append(w);lines.append(f'| {name} | {part} | {len(rs)} | {label} | {w["auc"]:.3f} | {w["brier"]:.3f} | {w["mean"]:.3f} | {w["with_full"]:.2f} |')
            report['groups'].append(g)
    lines += ['', '| games | what the turn model says | turns | happened | AUC | when it says under 5% | when it says over 50% |', '|---|---|---|---|---|---|---|']
    for name, sel in (('human vs human', lambda r: r['who'] == 'human vs human'), ('human vs Hell: the human', lambda r: r['who'] == 'human vs Hell'), ('human vs Hell: Hell', lambda r: r['who'] == 'Hell vs human')):
        for label, key, truth, rows in (('the game is won in this turn', 'p_kill', 'kill', H), ('hp is lost in the other seat\'s next turn', 'p_hit', 'hit', Hh)):
            rs = [r for r in rows if sel(r)]
            if len(rs) < 20:continue
            y = col(rs, truth);p = col(rs, key);lo = p < .05;hi = p >= .5
            e = dict(games=name, says=label, turns=len(rs), rate=float(y.mean()), auc=T.auc(y, p) if 0 < y.sum() < len(y) else None, low=[int(lo.sum()), float(y[lo].mean()) if lo.any() else None],
                     high=[int(hi.sum()), float(y[hi].mean()) if hi.any() else None])
            report['events'].append(e)
            lines.append(f'| {name} | {label} | {len(rs)} | {e["rate"]:.1%} | {"－" if e["auc"] is None else format(e["auc"], ".3f")} | {e["low"][0]} turns: {0 if e["low"][1] is None else e["low"][1]:.1%} | '
                         f'{e["high"][0]} turns: {0 if e["high"][1] is None else e["high"][1]:.1%} |')
    pv = sorted([r for r in H if r['who'] == 'human vs human' and r['full'] is not None], key=lambda r: -abs(r['p_win'] - r['full']))[:12]
    lines += ['', 'Human against human, the turns where the turn model and the both-views line are furthest apart:', '',
              '| game | turn | player | hp (own, other) | hand | turn model | replay, one seat | replay, both views | won the game |', '|---|---|---|---|---|---|---|---|---|']
    for r in pv:
        report['apart'].append({k: r[k] for k in ('game', 'turn', 'seat', 'name', 'p_win', 'own', 'full', 'won', 'start', 'event')})
        lines.append(f'| {r["game"][:8]} | {r["turn"] + 1} | {r["name"]} (seat {r["seat"]}) | {r["start"][0]:.0f}, {r["start"][7]:.0f} | {r["start"][1]:.0f} | {r["p_win"]:.2f} | {r["own"]:.2f} | {r["full"]:.2f} | {"yes" if r["won"] else "no"} |')
    out = Path(args.out);out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


def humans(args):
    """How the state a turn is passed on differs between humans and the model, and what the next turn of the other seat
    then costs: per group the mean of every part of the turn-end state, and the hp lost in the other seat's next turn."""
    import numpy as np
    H = human_turns();M = model_turns(args.data.split(','));groups = {}
    for r in H + M:groups.setdefault(r['who'] + (' (won)' if r['won'] else ' (lost)') if r['who'] == 'model vs model' else r['who'], []).append(r)
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), groups=[])
    lines = [f'# the state a turn is passed on: humans and the model ({report["created"]})', '', '| who | games | turns | ' + ' | '.join(KEYS) + ' | hp lost in the other turn |', '|---|---|---|' + '---|' * (len(KEYS) + 1)]
    allrows = {(r['game'], r['turn']): r for r in H + M}  # the other seat's turn right after is the next row of the same game
    for name in sorted(groups):
        rs = [r for r in groups[name] if r['end'] is not None];E = np.array([r['end'] for r in rs], dtype=float);lost = []
        for r in rs:
            o = allrows.get((r['game'], r['turn'] + 1))
            if o is not None and o['seat'] != r['seat']:lost.append(max(0, o['hp0'][r['seat']] - o['hp1'][r['seat']]))
        g = dict(name=name, games=len({r['game'] for r in rs}), turns=len(rs), state={k: float(E[:, j].mean()) for j, k in enumerate(KEYS)},
                 lost=float(np.mean(lost)) if lost else None, hit=float(np.mean([x > 0 for x in lost])) if lost else None)
        report['groups'].append(g)
        lines.append(f'| {name} | {g["games"]} | {g["turns"]} | ' + ' | '.join(f'{g["state"][k]:.2f}' for k in KEYS) + f' | {g["lost"]:.3f} ({g["hit"]:.0%} of turns) |')
    out = Path(args.out);out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


ATTACK = (('mine', '自己能攻擊的戰靈數'), ('mine_best', '自己最大的攻擊力'), ('o_block', '對方前場戰靈數'), ('o_block_best', '對方最大的擋牌'), ('clear', '現在就打得進去的戰靈數'),
          ('need', '還差幾血打死對方'), ('boost', '手上／後場的加強攻擊牌'), ('summon', '手上的戰靈'), ('revive', '手上的喚醒／轉生／復甦'), ('own_negate', '自己能無效對方應對的牌'),
          ('o_stop_left', '對方還沒用掉的擋攻擊牌（梅花6、紅心J）'), ('o_wall', '對方屏障生效中'), ('o_back', '對方後場蓋牌數'), ('o_hand', '對方手牌'))


def attack_part(view, used_other):
    """The other half of the relative state (DRAFT): what this seat can attack with this turn against what the other seat
    shows and may still hold to answer it."""
    hand = list(view['hand']);back = {b[0]: b for b in view['back']};mine = [m[1] or 0 for m in view['front'] if not m[3]]
    theirs = [m[1] or 0 for m in view['o_front']];wall = int(any(b[0] in WALL and b[2] for b in view['o_back']));best = max(theirs) if theirs else 0
    rank = lambda c: c[1:];hp = view['hp'][0]
    out = dict(mine=len(mine), mine_best=max(mine) if mine else 0, o_block=len(theirs), o_block_best=best, clear=len(mine) if not theirs else sum(1 for a in mine if a > best),
               need=view['hp'][1], boost=sum(1 for c in BOOST if c in hand or c in back), summon=sum(1 for c in hand if rank(c) in ('6', '7', '8', '9', '10')),
               revive=sum(1 for c in REVIVE if c in hand or c in back), own_negate=int(hp > 2 and any(c in hand or c in back for c in NEGATE)) + sum(1 for c in SEAL if c in back and back[c][1]),
               o_stop_left=sum(1 for c in STOP if c not in used_other), o_wall=wall, o_back=len(view['o_back']), o_hand=view['o_hand'] or 0)
    return [float(out[k]) for k, _ in ATTACK]


def kill(args):
    """Can the turn model tell at the start of a turn whether the game is won in it?  Base games of explore runs (the model
    on both seats): the state at the mover's first decision -> did it win in this turn.  Read from: counts; the relative
    state; that + the attack half; the main model's summary + counts + its own estimate (what the first turn model read).
    Also inside bands of the other seat's hp, where a head that reads hp alone says nothing."""
    import numpy as np
    import tactics as T
    rows = []
    for g in base_games(args.data.split(',')):
        used = [set(), set()]
        for r in g['turns']:
            m = r['mover'];f = r.get('first')
            if f and f.get('cards'):
                v = f['cards'];rows.append(dict(seed=g['seed'], y=int(r.get('winner') == m), a=state(v, used[1 - m]), b=attack_part(v, used[1 - m]), s=T.unpack(f['s']), v=f['v'],
                                                  c=[v['hp'][0], v['hp'][1], len(v['hand']), len(v['front']), len(v['back']), v['o_hand'] or 0, len(v['o_front']), len(v['o_back'])]))
            note_used(r.get('log'), used)
    seeds = [r['seed'] for r in rows];ids = sorted(set(seeds));fold = {s: i % 5 for i, s in enumerate(ids)};f = np.array([fold[s] for s in seeds])
    y = np.array([r['y'] for r in rows], dtype=np.float32);C = np.array([r['c'] for r in rows], dtype=np.float32);A = np.array([r['a'] for r in rows], dtype=np.float32)
    Bq = np.array([r['b'] for r in rows], dtype=np.float32);S = np.stack([np.concatenate([r['s'], [r['v']]]) for r in rows]).astype(np.float32);ohp = C[:, 1]
    sets = (('counts', C, 0), ('relative state', A, 0), ('relative state + attack half', np.concatenate([A, Bq], 1), 0), ('relative state + attack half, hidden 64', np.concatenate([A, Bq], 1), 64),
            ('summary + counts + estimate', np.concatenate([S, C], 1), 0), ('all', np.concatenate([S, C, A, Bq], 1), 0))
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), deals=len(ids), turns=len(rows), kills=int(y.sum()), rate=float(y.mean()), ways=[])
    lines = [f'# a win in this turn, from the state at its start ({report["created"]})', '', f'{len(ids)} deals, {len(rows)} turns, {int(y.sum())} won in the turn ({y.mean():.2%}); 5 folds by deal.', '',
             '| reads | AUC | other seat at 1-2 hp | at 3-4 hp | at 5+ hp | said under 2% : happened | said over 50% : happened |', '|---|---|---|---|---|---|---|']
    for name, X, hidden in sets:
        p = np.zeros(len(y), dtype=np.float32)
        for k in range(5):
            tr = f != k;p[~tr] = T.predict(T.train_head(X[tr], y[tr], 'binary', hidden, 1e-3), X[~tr])
        band = lambda lo, hi: T.auc(y[(ohp >= lo) & (ohp <= hi)], p[(ohp >= lo) & (ohp <= hi)])
        low = p < .02;high = p >= .5
        w = dict(name=name, auc=T.auc(y, p), hp12=band(1, 2), hp34=band(3, 4), hp5=band(5, 99), low=[int(low.sum()), float(y[low].mean()) if low.any() else None],
                 high=[int(high.sum()), float(y[high].mean()) if high.any() else None])
        report['ways'].append(w)
        lines.append(f'| {name} | {w["auc"]:.4f} | {w["hp12"]:.3f} | {w["hp34"]:.3f} | {w["hp5"]:.3f} | {w["low"][0]} turns : {0 if w["low"][1] is None else w["low"][1]:.2%} | '
                     f'{w["high"][0]} turns : {0 if w["high"][1] is None else w["high"][1]:.1%} |')
    n12 = int(((ohp >= 1) & (ohp <= 2)).sum());lines += ['', f'Turns with the other seat at 1-2 hp: {n12}, won in the turn {y[(ohp >= 1) & (ohp <= 2)].mean():.1%}.',
                                                          'The standard answer here is what the model did in that turn: a kill it could have had and did not take counts as no.']
    out = Path(args.out);out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


def load_options(dirs):
    """The kept decisions of explore runs recorded with --explore-cards.  Per option: the board its seat passed the turn on
    in the true deal (state, critic value, summary) with whether the whole game was won, and the same board in every
    resampled world.  Returns (decisions, X, y, SX): rows of X / SX are [state (16), critic value, summary (256)];
    decisions index them like tactics.load_explore (rows; sampled: row, -1 lost inside the turn, -2 won inside it, -3 nothing)."""
    import numpy as np
    import tactics as T
    B = [];X = [];y = [];SX = []
    row = lambda a, used: np.concatenate([state(a['cards'], used), [a['v']], T.unpack(a['s'])]).astype(np.float32)
    for g in base_games(dirs):
        turns = g['turns'];before = [];used = [set(), set()]
        for r in turns:
            before.append((r['round'], r['mover'], [set(used[0]), set(used[1])]));note_used(r.get('log'), used)
        for b in g['branches']:
            opts = b['options'];seat = b['seat'];mover = seat if b['own'] else 1 - seat
            if any(o.get('won') is None for o in opts):continue
            known = next((u for rd, mv, u in before if rd == b['round'] and mv == mover), [set(used[0]), set(used[1])])  # shown used before this turn
            item = dict(seed=g['seed'], seat=seat, own=b['own'], top=b['top'], types=[o['type'] for o in opts], won=[o['won'] for o in opts], rows=[], sampled=[])
            for o in opts:
                a = o['after']
                if a is None or not a.get('cards'):item['rows'].append(None)
                else:
                    u = [set(known[0]), set(known[1])];note_used(a.get('log'), u)
                    item['rows'].append(len(X));X.append(row(a, u[1 - seat]));y.append(o['won'])
                marks = []
                for s in o['sampled']:
                    a = s['after']
                    if a is None or not a.get('cards'):marks.append(-2 if s['inside'] == 'won' else (-1 if s['inside'] == 'lost' else -3))
                    else:
                        marks.append(len(SX));SX.append(row(a, known[1 - seat]).astype(np.float16))
                item['sampled'].append(marks)
            B.append(item)
    return B, np.stack(X), np.array(y, dtype=np.float32), np.stack(SX)


def value(args):
    """Does the relative state make a better judge of a turn end than the main model's own win estimate?  The value of the
    board a turn is passed on (P(the whole game is won), fitted on whole games, 5 folds by deal) read from: the critic's
    value alone; the state alone; state + critic value; summary + critic value; all.  Then the test that matters
    (tactics.pick_test): the move each of them would pick from the resampled worlds against the model's own move, both
    played out to the end of the game in the true deal."""
    import numpy as np
    import tactics as T
    B, X, y, SX = load_options(args.data.split(','));n = len(KEYS);seeds = sorted({b['seed'] for b in B});fold = {s: i % 5 for i, s in enumerate(seeds)}
    xf = np.zeros(len(X), dtype=int);sf = np.zeros(len(SX), dtype=int)
    for b in B:
        for r in b['rows']:
            if r is not None:xf[r] = fold[b['seed']]
        for marks in b['sampled']:
            for m in marks:
                if m >= 0:sf[m] = fold[b['seed']]
    cols = dict(value=[n], state=list(range(n)), **{'state+value': list(range(n + 1)), 'summary+value': list(range(n, n + 257)), 'all': list(range(n + 257))})
    ways = (('value', 0, 1e-4), ('state', 0, 1e-3), ('state', 64, 1e-3), ('state+value', 0, 1e-3), ('state+value', 64, 1e-3), ('summary+value', 0, 1e-2), ('all', 0, 1e-2), ('all', 64, 1e-2))
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), deals=len(seeds), decisions=len(B), boards=len(X), resampled=len(SX), won=float(y.mean()), ways=[])
    lines = [f'# the value of a turn end read from the relative state ({report["created"]})', '', f'{len(seeds)} deals, {len(B)} kept decisions, {len(X)} boards; 5 folds by deal.', '',
             '| reads | tells won from lost boards (AUC) | switched | switched: its move wins | switched: the model\'s move wins | gain per decision | z (by deal) | most frequent switches |', '|---|---|---|---|---|---|---|---|']
    for what, hidden, decay in ways:
        c = cols[what];p = np.zeros(len(X), dtype=np.float32);sp = np.zeros(len(SX), dtype=np.float32)
        for k in range(5):
            h = T.train_head(X[xf != k][:, c], y[xf != k], 'binary', hidden, decay);p[xf == k] = T.predict(h, X[xf == k][:, c])
            sp[sf == k] = T.predict(h, SX[sf == k][:, c].astype(np.float32))
        score = lambda b, i, sp=sp: [sp[m] if m >= 0 else (1. if m == -2 else (0. if m == -1 else float('nan'))) for m in b['sampled'][i]]
        t = T.pick_test(B, score, 'gap', args.gap, args.z);name = f'{what}/{hidden}'
        report['ways'].append(dict(name=name, auc=T.auc(y, p), **t))
        lines.append(f'| {name} | {T.auc(y, p):.4f} | {t["switched"]} of {t["decisions"]} | {t["switched_pick"]:.1%} | {t["switched_model"]:.1%} | {t["gain_per_decision"]:+.4f} | {t["z"]:+.2f} | '
                     f'{", ".join(f"{k} {v}" for k, v in list(t["kinds"].items())[:4])} |')
    lines += ['', 'Rule: the move replaces the model\'s only when its mean lead over the same resampled worlds is at least the gap and z standard errors.',
              'Every number is on deals the head was not fitted on.']
    out = Path(args.out);out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('change', 'value', 'humans', 'kill', 'replaycheck'));ap.add_argument('--data', required=True);ap.add_argument('--out', required=True)
    ap.add_argument('--gap', type=float, default=.03);ap.add_argument('--z', type=float, default=2.);ap.add_argument('--replay', default=None)
    args = ap.parse_args();dict(change=change, value=value, humans=humans, kill=kill, replaycheck=replaycheck)[args.command](args)


if __name__ == '__main__':
    main()
