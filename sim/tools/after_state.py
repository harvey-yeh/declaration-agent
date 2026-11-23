"""A state evaluator for one step of looking ahead (2026-11-22).

User, 2026-11-20: 「回合模型輸出是一種狀態，而回合跟回合的關係就是狀態的改變，策略模型就是預先計算可能的狀態，並選擇最好結果的路」.
The verified strategy side plays every option on to the end of the turn (about 20 moves a line) because the main model's
own value in the middle of a turn does not say where the turn will end: the lead of an option by that value at the seat's
next main decision correlates 0.35 with its lead at the end of the turn, and the moves it would change gain nothing
(analysis/one_step.py).  No network learned to foresee the end of the turn from the decision itself (strat_net.py,
strat_tune.py, strat_lead.py: at most 4% of the teacher's gain).

So the engine does the step and a model judges the state it leads to: the option is played and the other seat answers
(about 2 moves), and at the seat's next main decision ('root' of every line an explore run plays, tactics.play_on) the
evaluator reads what the main model worked out there -- its summary of the board, hp and visible counts, its own value --
and says where the turn will end: the strategy value of the board the turn is passed on, which is what the teacher
measured by playing the line out.  A line whose turn ends before another main decision is at the end already.

Fitted on single lines (the value at the end of the turn) and on pairs (an option against the main model's move in the
same world: only that difference decides).  Deals are split by seed as everywhere: seed % 5 == 0 test, 1 development.

  after_state.py fit --data DIR[,DIR..] --out FILE.pt [--at root|first]
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strat_net as SN  # noqa: E402
T = SN.T


def calibrate(A, v):
    import numpy as np
    h = A['win'];z = (np.asarray(v, dtype=np.float32).reshape(-1, 1) - h['mean']) / h['std']
    for w, b in h['layers'][:-1]:z = np.maximum(z @ w + b, 0.)
    w, b = h['layers'][-1];y = (z @ w + b).reshape(-1)
    return 1. / (1. + np.exp(-np.clip(y, -30., 30.))) if h['kind'] == 'binary' else y


def read(dirs, at, A, note=print, raw_rows=False, cache_dir=None, stamp=''):
    """Lines of the explore runs that keep the next-decision state.  Per line: decision, option, world, the value at the
    end of the turn, the features at the state `at` (or none: the turn ended first) and the main model's value there.
    raw_rows: only deals that keep what the main network itself reads there (explore --explore-after: the state row, still
    compressed, and the seat's memory), for --model net."""
    import numpy as np
    t0 = time.time();whole = None  # stamp: the strategy value the turn ends are scored with -- a cache made with another one is read again
    for d in dirs:
        path = Path(d) / 'games.jsonl'
        if not path.exists():continue
        cache = Path(cache_dir) / f'{Path(d).name}-after-{at}{"-raw" if raw_rows else ""}.npz' if cache_dir else None;old = None;start = 0
        if cache is not None and cache.exists():
            old = dict(np.load(cache, allow_pickle=False))
            if int(old['version']) != CACHE_VERSION or str(old['tactic']) != stamp:old = None
            else:start = int(old['offset']);old = {k: old[k] for k in PART}
        if start < path.stat().st_size:
            new, offset = read_new(path, at, A, raw_rows, start);part = new if old is None else join(old, new)
            note(f'{Path(d).name}: {len(new["dec"])} new decisions from byte {start}')
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True);tmp = cache.with_suffix('.tmp.npz');np.savez(tmp, offset=np.array(offset), version=np.array(CACHE_VERSION), tactic=np.array(stamp), **part);tmp.replace(cache)
        else:part = old
        if part is not None and len(part['dec']):whole = part if whole is None else join(whole, part)
    if whole is None:raise SystemExit('no lines with a next-decision state yet')
    L = whole['lines'];off = whole['zs_off'];blob = whole['zs_blob']
    note(f'{len(whole["dec"])} decisions, {len(L)} lines, {len(whole["X"])} with a state at the next {at} decision ({time.time() - t0:.0f} s)')
    return dict(dec=whole['dec'], k=L[:, 0].astype(np.int64), option=L[:, 1].astype(np.int64), world=L[:, 2].astype(np.int64), end=L[:, 3].astype(np.float32), row=L[:, 4].astype(np.int64),
                v=L[:, 5].astype(np.float32), steps=L[:, 6], near=L[:, 7], X=whole['X'], zs=(lambda i: blob[off[i]:off[i + 1]].tobytes()) if raw_rows else None,
                mh=whole['mh'] if raw_rows else None, mc=whole['mc'] if raw_rows else None)


CACHE_VERSION = 1
PART = ('dec', 'lines', 'X', 'zs_blob', 'zs_off', 'mh', 'mc')


def read_new(path, at, A, raw_rows, start):
    """The lines of an explore run from byte `start` on, as arrays (a part); and the byte it read up to."""
    import base64
    import numpy as np
    dec = [];lines = [];feats = [];zs = [];mh = [];mc = [];f16 = lambda t: np.frombuffer(base64.b64decode(t), dtype=np.float16);offset = start
    with open(path, 'rb') as f:
        f.seek(start)
        while True:
            raw = f.readline()
            if not raw.endswith(b'\n'):break
            offset = f.tell()
            if b'"first"' not in raw or (raw_rows and b'"zs"' not in raw) or (at == 'root2' and b'"root2"' not in raw):continue
            g = json.loads(raw)
            if g.get('status') != 'done':continue
            for b in g['branches']:
                opts = b['options']
                if not all(at in s for o in opts for s in o['sampled']):continue  # a deal recorded before that state was kept
                k = len(dec);dec.append((g['seed'], len(opts), int(b['top']), int(bool(b['own']))))
                for i, o in enumerate(opts):
                    for j, s in enumerate(o['sampled']):
                        if s['after'] is None:
                            if s['inside'] not in ('won', 'lost'):continue
                            end = 1. if s['inside'] == 'won' else 0.
                        else:end = float(calibrate(A, [s['after']['v']])[0])
                        st = s[at];row = -1
                        if st is not None:
                            row = len(feats);feats.append(T.vector('full', T.unpack(st['s']), st['v'], st['hp'], st['board']))
                            if raw_rows:zs.append(base64.b64decode(st['zs']));mh.append(f16(st['mh']));mc.append(f16(st['mc']))
                        lines.append((k, i, j, end, row, st['v'] if st is not None else 0., s['steps'], st['n'] if st is not None else s['steps']))
    sizes = np.array([len(z) for z in zs], dtype=np.int64)
    part = dict(dec=np.array(dec, dtype=np.int64).reshape(-1, 4), lines=np.array(lines, dtype=np.float64).reshape(-1, 8),
                X=np.stack(feats).astype(np.float32) if feats else np.zeros((0, 265), dtype=np.float32),
                zs_blob=np.frombuffer(b''.join(zs), dtype=np.uint8).copy(), zs_off=np.concatenate([[0], np.cumsum(sizes)]).astype(np.int64),
                mh=np.stack(mh) if mh else np.zeros((0, 1), dtype=np.float16), mc=np.stack(mc) if mc else np.zeros((0, 1), dtype=np.float16))
    return part, offset


def join(a, b):
    """Two parts as one: the second part's decision and state numbers move on behind the first's."""
    import numpy as np
    if not len(a['dec']):return b
    if not len(b['dec']):return a
    L = b['lines'].copy();L[:, 0] += len(a['dec']);L[:, 4] = np.where(L[:, 4] >= 0, L[:, 4] + len(a['X']), -1)
    cat = lambda k: np.concatenate([a[k], b[k]]) if a[k].shape[1:] == b[k].shape[1:] else (a[k] if len(a[k]) else b[k])
    return dict(dec=np.concatenate([a['dec'], b['dec']]), lines=np.concatenate([a['lines'], L]), X=np.concatenate([a['X'], b['X']]), zs_blob=np.concatenate([a['zs_blob'], b['zs_blob']]),
                zs_off=np.concatenate([a['zs_off'], b['zs_off'][1:] + a['zs_off'][-1]]), mh=cat('mh'), mc=cat('mc'))


def decisions(R, value, idx):
    """Per decision of idx: (options x worlds) tables of the value at the end of the turn and of `value` (per line)."""
    import numpy as np
    out = {};order = np.argsort(R['k'], kind='stable');ks_ = R['k'][order];cuts = np.flatnonzero(np.diff(ks_)) + 1;want = set(int(x) for x in idx)
    for part in np.split(order, cuts):
        k = int(R['k'][part[0]])
        if k not in want:continue
        n = int(R['dec'][k, 1]);w = int(R['world'][part].max()) + 1;E = np.full((n, w), np.nan);P = np.full((n, w), np.nan)
        E[R['option'][part], R['world'][part]] = R['end'][part];P[R['option'][part], R['world'][part]] = value[part];out[k] = (E, P, int(R['dec'][k, 2]))
    return out


def rule(S, top, gap=.03, zmin=2.):
    import numpy as np
    lead = S - S[top];ok = ~np.isnan(lead);cnt = ok.sum(1)
    with np.errstate(all='ignore'):mean = np.where(cnt > 0, np.nansum(lead, 1) / np.maximum(cnt, 1), -np.inf)
    mean[top] = -np.inf;best = int(np.argmax(mean))
    if not mean[best] >= gap:return top, mean
    x = lead[best][ok[best]]
    if len(x) < 2:return top, mean
    se = x.std(ddof=1) / math.sqrt(len(x))
    return (top if se > 0 and mean[best] / se < zmin else best), mean


def judge(R, value, idx, gaps=(.02, .03, .05, .08)):
    """What one step with `value` does on decisions idx against the teacher (the end of the turn)."""
    import numpy as np
    tabs = decisions(R, value, idx);x = [];y = [];n_t = 0;gain_t = 0.;res = {}
    picks = {}
    for k, (E, P, top) in tabs.items():
        pt, mt = rule(E, top);_, mo = rule(P, top);picks[k] = (pt, mt)
        if pt != top:n_t += 1;gain_t += float(mt[pt])
        for i in range(len(mt)):
            if i != top and np.isfinite(mt[i]) and np.isfinite(mo[i]):x.append(mo[i]);y.append(mt[i])
    x = np.array(x);y = np.array(y);near = np.abs(y) < .1;corr = lambda a, b: round(float(np.corrcoef(a, b)[0, 1]), 4) if len(a) > 2 and a.std() > 0 and b.std() > 0 else None
    res.update(decisions=len(tabs), lead_follows=dict(all_options=corr(x, y), near_options=corr(x[near], y[near])), teacher=dict(changes=n_t, lead=round(gain_t, 2)), gates=[])
    for gap in gaps:
        n_o = both = 0;gain = 0.
        for k, (E, P, top) in tabs.items():
            po, _ = rule(P, top, gap=gap);pt, mt = picks[k]
            if po != top:n_o += 1;both += po == pt;gain += float(mt[po]) if np.isfinite(mt[po]) else 0.
        res['gates'].append(dict(gap=gap, changes=n_o, share=round(n_o / max(1, len(tabs)), 4), the_teachers=both, lead=round(gain, 2), gain_share=round(gain / max(1e-9, gain_t), 4)))
    return res


def fit(args):
    import numpy as np, torch
    A = T.load_tactic(args.tactic_model);dirs = [d for d in args.data.split(',') if d]
    R = read(dirs, args.at, A, raw_rows=args.model == 'net', cache_dir=args.cache, stamp=SN.ks.sha256(args.tactic_model)[:16]);fold = R['dec'][:, 0] % SN.FOLDS
    parts = {name: np.flatnonzero(m) for name, m in (('test', fold == SN.TEST_FOLD), ('dev', fold == SN.DEV_FOLD), ('train', (fold != SN.TEST_FOLD) & (fold != SN.DEV_FOLD)))}
    has = R['row'] >= 0;line_fold = fold[R['k']];base = np.where(has, calibrate(A, R['v']), R['end']).astype(np.float32)  # one step with the main model's own value
    tr = np.flatnonzero(has & (line_fold != SN.TEST_FOLD) & (line_fold != SN.DEV_FOLD));dv = np.flatnonzero(has & (line_fold == SN.DEV_FOLD))
    mean = R['X'][R['row'][tr]].mean(0);std = R['X'][R['row'][tr]].std(0) + 1e-6
    dev = torch.device('cuda' if torch.cuda.is_available() and args.device == 'cuda' else 'cpu');torch.manual_seed(args.seed);rng = np.random.default_rng(args.seed)
    end = torch.as_tensor(R['end'], device=dev);start = torch.as_tensor(np.log(np.clip(base, 1e-4, 1 - 1e-4) / (1 - np.clip(base, 1e-4, 1 - 1e-4))), device=dev)
    if args.model == 'head':  # a small network on what the main model worked out there (its summary, hp and counts, its value)
        X = torch.as_tensor((R['X'] - mean) / std, device=dev)
        net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], args.hidden), torch.nn.GELU(), torch.nn.Dropout(args.dropout), torch.nn.Linear(args.hidden, args.hidden // 2), torch.nn.GELU(),
                                  torch.nn.Linear(args.hidden // 2, 1)).to(dev)
        torch.nn.init.zeros_(net[-1].weight);torch.nn.init.zeros_(net[-1].bias)  # it starts as the main model's own value and learns the correction
        delta = lambda rows: net(X[rows]).squeeze(-1);params = list(net.parameters());groups = [dict(params=params, lr=args.lr)];parts_ = (net,)
    else:  # a copy of the main network reads the state row itself (and the seat's memory there); every layer on the way to its summary is trained
        import os, zlib
        cfg = json.loads((Path(args.config or dirs[0]) / 'config.json').read_text(encoding='utf-8'));rules = cfg['rules'];os.environ['XUANZHAN_RULES_DIR'] = rules
        sys.path[:0] = [rules, str(SN.ks.SIM), str(SN.ks.PROTO)]
        import engine  # noqa: F401  (the run's rules copy, before the live game's)
        from rl_duel.checkpoint import load, state_hash
        body, payload = load(args.base or cfg['checkpoint'], strict_engine=False);body.to(dev)
        net = torch.nn.Sequential(torch.nn.Linear(body.width, args.hidden), torch.nn.GELU(), torch.nn.Linear(args.hidden, 1)).to(dev)
        torch.nn.init.zeros_(net[-1].weight);torch.nn.init.zeros_(net[-1].bias)
        mem = lambda name, idx: torch.as_tensor(R[name][idx].astype(np.float32), device=dev)  # the memories stay in RAM as 16-bit: on the GPU they would take it all
        if args.init:  # go on from an earlier version (one network keeps training, as in the main run)
            old = torch.load(args.init, map_location='cpu', weights_only=True);body.load_state_dict(old['model']);net.load_state_dict(old['after_head'])
        amp = dev.type == 'cuda' and not args.no_amp
        def delta(rows):
            idx = rows.cpu().numpy();states = torch.as_tensor(np.stack([np.frombuffer(zlib.decompress(R['zs'](i)), dtype=np.float16) for i in idx]).astype(np.float32), device=dev)
            with torch.autocast('cuda', dtype=torch.bfloat16, enabled=amp):  # as the main run trains; the memory step stays 32-bit inside remember()
                summary = body.encode_states(states)[2];summary = body.remember(summary, (mem('mh', idx), mem('mc', idx)))[0]
            return net(summary.float()).squeeze(-1)
        used = [p for name, p in body.named_parameters() if name.split('.')[0] not in ('action_base', 'roles', 'query', 'key', 'value_projection', 'attended', 'action_norm', 'logit', 'logit_out', 'critic', 'belief')]
        params = used + list(net.parameters());groups = [dict(params=used, lr=args.body_lr), dict(params=list(net.parameters()), lr=args.lr)];parts_ = (net, body)
    opti = torch.optim.AdamW(groups, weight_decay=args.weight_decay)
    def mode(train):
        for m in parts_:m.train(train)
    # pairs: a line and the main model's move in the same world of the same decision
    key = {};top_line = np.full(len(R['k']), -1, dtype=np.int64)
    for i in range(len(R['k'])):
        if R['option'][i] == R['dec'][R['k'][i], 2]:key[(int(R['k'][i]), int(R['world'][i]))] = i
    for i in range(len(R['k'])):
        j = key.get((int(R['k'][i]), int(R['world'][i])), -1)
        if j != i:top_line[i] = j
    row = torch.as_tensor(R['row'], device=dev);has_t = torch.as_tensor(has, device=dev)
    def value(lines):
        """The evaluator's value of lines (indices): the correction on top of the main model's value; the known end where the turn ended first."""
        li = torch.as_tensor(lines, device=dev, dtype=torch.long);out = end[li].clone();m = has_t[li]
        if bool(m.any()):out[m] = torch.sigmoid(start[li][m] + delta(row[li][m]))
        return out
    wide = 65536 if args.model == 'head' else 1024
    def all_values(lines=None):
        mode(False);lines = np.arange(len(R['k'])) if lines is None else lines;out = np.zeros(len(R['k']), dtype=np.float32)
        with torch.no_grad():
            for i in range(0, len(lines), wide):
                idx = lines[i:i + wide];out[idx] = value(idx).cpu().numpy()
        return out
    pair_tr = np.array([i for i in np.flatnonzero((line_fold != SN.TEST_FOLD) & (line_fold != SN.DEV_FOLD)) if top_line[i] >= 0 and (has[i] or has[top_line[i]])])
    print(json.dumps(dict(train_lines=int(len(tr)), dev_lines=int(len(dv)), train_pairs=int(len(pair_tr)), decisions={k: int(len(v)) for k, v in parts.items()})), flush=True)
    # an epoch is judged on the development deals only, and with --dev-decisions on the first that many of them (the same ones every epoch and every version)
    dev_dec = parts['dev'][:args.dev_decisions] if args.dev_decisions else parts['dev'];keep_dev = np.zeros(len(R['dec']), dtype=bool);keep_dev[dev_dec] = True
    eval_lines = np.flatnonzero(keep_dev[R['k']]);dv = np.flatnonzero(has & keep_dev[R['k']])
    def dev_loss(values):
        return float(((values[dv] - R['end'][dv]) ** 2).mean()) if len(dv) else 0.
    best = None;bad = 0;history = [];before = judge(R, base, dev_dec);print(json.dumps(dict(main_model_value=dict(dev_mse=round(dev_loss(base), 6), **before))), flush=True)
    if args.init:  # where the version it goes on from stands on these development deals
        vals = all_values(eval_lines);a = dev_loss(vals);best = (a, 0, [{k: v.detach().clone() for k, v in m.state_dict().items()} for m in parts_])
        print(json.dumps(dict(epoch=0, dev_mse=round(a, 6), lead_follows=judge(R, vals, dev_dec)['lead_follows'])), flush=True)
    for epoch in range(1, args.epochs + 1):
        mode(True);order = rng.permutation(tr);po = rng.permutation(pair_tr);total = 0.;steps = 0;pp = 0
        if args.epoch_lines:order = order[:args.epoch_lines]  # with much data an epoch is a random part of it: the development deals are asked more often
        for i in range(0, len(order), args.batch):
            opti.zero_grad();part = order[i:i + args.batch];pb = po[pp:pp + args.batch];pp = (pp + args.batch) % max(1, len(po) - args.batch);tb = top_line[pb]
            vals = value(np.concatenate([part, pb, tb]));e = end[torch.as_tensor(np.concatenate([part, pb, tb]), device=dev)];a_ = len(part);b_ = a_ + len(pb)  # one pass for the lines and the pairs
            loss = ((vals[:a_] - e[:a_]) ** 2).mean()
            if len(pb):loss = loss + args.pair * torch.nn.functional.huber_loss(vals[a_:b_] - vals[b_:], e[a_:b_] - e[b_:], delta=.1)
            loss.backward();torch.nn.utils.clip_grad_norm_(params, 1.);opti.step();total += float(loss);steps += 1
        vals = all_values(eval_lines);a = dev_loss(vals);info = judge(R, vals, dev_dec);g = max(info['gates'], key=lambda q: q['lead'])
        history.append(dict(epoch=epoch, train=round(total / max(1, steps), 6), dev_mse=round(a, 6), lead_follows=info['lead_follows'], best_gap=g['gap'], changes=g['changes'], gain_share=g['gain_share']))
        print(json.dumps(history[-1]), flush=True)
        score = -g['gain_share'] if args.stop == 'gain' else a
        if best is None or score < best[0] - 1e-7:best = (score, epoch, [{k: v.detach().clone() for k, v in m.state_dict().items()} for m in parts_]);bad = 0
        else:
            bad += 1
            if bad >= args.patience:break
    for m, state in zip(parts_, best[2]):m.load_state_dict(state)
    final = {name: parts[name][:args.dev_decisions] if args.dev_decisions else parts[name] for name in ('dev', 'test')}  # the same first decisions of each every version
    keep_final = np.zeros(len(R['dec']), dtype=bool);keep_final[np.concatenate([final['dev'], final['test']])] = True;values = all_values(np.flatnonzero(keep_final[R['k']]))
    res = {name: dict(main_model_value=judge(R, base, final[name]), evaluator=judge(R, values, final[name])) for name in ('dev', 'test')}
    rows = [g for g in res['dev']['evaluator']['gates'] if g['changes'] >= 20];chosen = max(rows, key=lambda g: g['lead'])['gap'] if rows else None
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True)
    if args.model == 'head':
        torch.save(dict(kind='after-state evaluator', at=args.at, state={k: v.cpu() for k, v in net.state_dict().items()}, mean=torch.as_tensor(mean), std=torch.as_tensor(std), hidden=args.hidden,
                        dropout=args.dropout, gap=chosen, tactic_model=str(args.tactic_model)), out)
    else:  # a checkpoint like any other (the copy's weights) with the head beside them
        state = {k: v.detach().cpu() for k, v in body.state_dict().items()}
        torch.save(dict(payload, model=state, optimizer=None, weight_hash=state_hash(state), after_head={k: v.cpu() for k, v in net.state_dict().items()}, after_hidden=args.hidden, after_at=args.at,
                        after_gap=chosen), out)
        load(out, strict_engine=False)
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), kind='after-state evaluator', model=args.model, at=args.at, data=args.data, decisions=int(len(R['dec'])), lines=int(len(R['k'])), with_state=int(has.sum()),
                  moves_a_line=dict(to_the_end_of_the_turn=round(float(R['steps'].mean()), 2), to_that_state=round(float(R['near'].mean()), 2)),
                  split={k: int(len(v)) for k, v in parts.items()}, epochs=best[1], hidden=args.hidden, lr=args.lr, pair=args.pair, gap=chosen, dev=res['dev'], test=res['test'], history=history,
                  note='lead_follows: correlation of an option\'s lead by one step with its lead at the end of the turn.  gates: the rule of looking ahead (lead >= gap and 2 standard errors over '
                       'the worlds) applied to one-step values -- lead: what those changes are worth at the end of the turn, gain_share: as a share of the teacher\'s own changes.  '
                       'main_model_value: one step with the main model\'s own value; evaluator: with the fitted one.')
    out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    for name in ('dev', 'test'):
        for who in ('main_model_value', 'evaluator'):
            r = res[name][who];print(f'{name} {who}: lead follows {r["lead_follows"]}; teacher {r["teacher"]}; ' + '; '.join(f'gap {g["gap"]}: {g["changes"]} changes, {g["the_teachers"]} the teacher\'s, {g["gain_share"]:.0%}' for g in r['gates']))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('fit',));ap.add_argument('--data', required=True);ap.add_argument('--out', required=True)
    ap.add_argument('--at', choices=('root', 'first', 'root2'), default='root', help='root: the seat\'s next main decision; first: its next decision of any kind; root2: its second main '
                    'decision (two steps of looking ahead: tactics.py play --step-depth 2)')
    ap.add_argument('--tactic-model', default=str(SN.DEFAULT_TACTIC));ap.add_argument('--device', default='cuda');ap.add_argument('--hidden', type=int, default=256)
    ap.add_argument('--dropout', type=float, default=.1);ap.add_argument('--lr', type=float, default=1e-3);ap.add_argument('--weight-decay', type=float, default=.01)
    ap.add_argument('--pair', type=float, default=1., help='weight of the pair loss (an option against the main model\'s move in the same world)')
    ap.add_argument('--epochs', type=int, default=40);ap.add_argument('--patience', type=int, default=5);ap.add_argument('--batch', type=int, default=2048);ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--stop', choices=('mse', 'gain'), default='mse', help='what the development deals stop the fit on')
    ap.add_argument('--model', choices=('head', 'net'), default='head', help='head: a small network on the main model\'s summary of the state; net: a copy of the main network reads the '
                    'state row itself (needs explore --explore-after data)')
    ap.add_argument('--body-lr', type=float, default=1e-4, help='--model net: learning rate of the copy\'s own layers');ap.add_argument('--base', default=None);ap.add_argument('--config', default=None)
    ap.add_argument('--init', default=None, help='--model net: go on from this earlier version');ap.add_argument('--no-amp', action='store_true', help='--model net: 32-bit instead of bf16 autocast')
    ap.add_argument('--cache', default=None, help='a folder that keeps what was read of each explore run (only the new deals are read next time)')
    ap.add_argument('--epoch-lines', type=int, default=0, help='lines of one epoch (0: all the training lines)')
    ap.add_argument('--dev-decisions', type=int, default=0, help='development decisions an epoch is judged on (0: all)')
    args = ap.parse_args();fit(args)


if __name__ == '__main__':
    main()
