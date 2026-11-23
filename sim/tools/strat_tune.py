"""The strategy model as a copy of the main network (2026-11-22).

User: 「無法用原本主模型的形式做成目前的雙模型嗎」「目前都以雙模型訓練為主要，可以參考主模型訓練方式，有固定驗證看結果」.
A small network beside the main model (strat_net.py) could not tell which moves looking ahead would change: with twice the
data it learned almost nothing more -- what it read did not hold the answer.  So the strategy model is a copy of the main
network itself, trained on the teacher's picks (looking ahead one turn: every option played to the end of the turn in 8
resampled worlds): at each kept decision the copy reads exactly what the main model read (state row, option rows, the
seat's memory) and is pushed towards what the teacher measured there.  The result is a checkpoint like any other.

How it plays (since v008, 2026-11-22): beside the main model.  The main model plays the seat -- its memory, every decision
that is not a main one -- and at each main decision the copy is asked once (tactics.py --agents copy --copy-model): its
move replaces the main model's when the copy is `gap` surer of it (log probability; chosen on the development deals).  One
more inference a main decision, nothing played out.  v003-v007 played the whole seat alone and got worse with more data
(53% -> 42% against Hell): the trained layers also encode the board's context token, so the copy's memory drifted from the
one it was trained on, and the decisions that are not main ones were never in its data.

What it learns (--target): 'prior' (default since v008) -- the main model's own policy tilted by the teacher's leads,
target ~ p_main * exp(lead / tau).  'pick' -- the teacher's bare pick (v003-v007): the many picks the copy could not
foresee only taught it to trust the main model's move less everywhere (0.92 -> 0.83), and its changes were noise at every
level of sureness (analysis/copy_margin.py).

--train policy (default): only the layers that score the options are trained (the option encoder, its attention to the
board, the scoring head).  --train all: every layer.

Deals are split by seed as in strat_net.py: seed % 5 == 0 the fixed test set, seed % 5 == 1 development, the rest fitted.

  strat_tune.py fit --data DIR[,DIR..] --fill DIR[,..] --out FILE.pt [--base CHECKPOINT]
Two-stage work only: trains nothing in the main run (the base checkpoint is read, never written).
"""
import argparse
import collections
import json
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strat_net as SN  # noqa: E402
T = SN.T;ks = SN.ks

CACHE_VERSION = 2  # 2: + lead (paired over the worlds both options were played in)
POLICY_LAYERS = ('action_base', 'roles', 'query', 'key', 'value_projection', 'attended', 'action_norm', 'logit', 'logit_out')
GATES = (0., .1, .25, .5, 1., 1.5, 2., 3.)  # how far above the main model's move (log probability) the copy's move must be


def load_fill(dirs):
    """{(seed, seat, k): (state, h, c, option rows)} from strat_net.py backfill --need-state runs, as 16-bit arrays."""
    import numpy as np
    f16 = lambda t: np.frombuffer(__import__('base64').b64decode(t), dtype=np.float16)
    fill = {}
    for d in dirs:
        p = Path(d) / 'games.jsonl'
        if not p.exists():continue
        with open(p, 'rb') as f:
            for line in f:
                if not line.endswith(b'\n'):break
                g = json.loads(line)
                if g.get('status') != 'done':continue
                for r in g['rows']:
                    if r['ok'] and r.get('st') and r.get('mh'):fill[(g['seed'], r['seat'], r['k'])] = (f16(r['st']), f16(r['mh']), f16(r['mc']), np.stack([f16(a) for a in r['a']]))
    return fill


def read_new(path, A, start, fill):
    """Kept decisions of an explore run from byte `start` on, with what the main network read there and the teacher's
    answers (as strat_net.read_new works them out)."""
    import numpy as np
    f16 = lambda t: np.frombuffer(__import__('base64').b64decode(t), dtype=np.float16)
    out = [];skipped = collections.Counter();offset = start
    with open(path, 'rb') as f:
        f.seek(start)
        while True:
            line = f.readline()
            if not line.endswith(b'\n'):break
            offset = f.tell();g = json.loads(line)
            if g.get('status') != 'done':continue
            rows = [];boards = []
            for b in g['branches']:
                opts = b['options']
                if b.get('st') and b.get('mh') and all(o.get('a') for o in opts):raw = (f16(b['st']), f16(b['mh']), f16(b['mc']), np.stack([f16(o['a']) for o in opts]))
                else:raw = fill.get((g['seed'], b['seat'], b['k']))
                if raw is None or len(raw[3]) != len(opts):skipped['no state row'] += 1;continue
                marks = []
                for o in opts:
                    m = []
                    for s in o['sampled']:
                        a = s['after']
                        if a is None:m.append(-2 if s['inside'] == 'won' else (-1 if s['inside'] == 'lost' else -3))
                        else:
                            m.append(len(boards));boards.append(T.vector('full', T.unpack(a['s']), a['v'], a['hp'], a['board']))
                    marks.append(m)
                rows.append((b, raw, marks))
            score = SN.win_scores(A, np.stack(boards)) if boards else np.zeros(0)
            for b, raw, marks in rows:
                opts = b['options'];n = len(opts);w = max((len(m) for m in marks), default=0);S = np.full((n, w), np.nan)
                for i, m in enumerate(marks):
                    for j, x in enumerate(m):S[i, j] = score[x] if x >= 0 else (1. if x == -2 else (0. if x == -1 else np.nan))
                # lead: each option against the main model's move over the worlds both were played in (an option dropped by
                # explore --race has its first worlds only, so the plain difference of the two means would mix worlds)
                with np.errstate(all='ignore'):
                    teach = np.nanmean(S, 1) if w else np.full(n, np.nan);lead = np.nanmean(S - S[int(b['top'])], 1) if w else np.full(n, np.nan)
                out.append(dict(seed=g['seed'], seat=b['seat'], k=b['k'], top=int(b['top']), live=SN.live_choice(S, int(b['top'])),
                                whole=int(all(o.get('won') is not None for o in opts)), state=raw[0], mh=raw[1], mc=raw[2], acts=raw[3],
                                won=np.array([np.nan if o.get('won') is None else o['won'] for o in opts], dtype=np.float32), teach=teach.astype(np.float32),
                                lead=lead.astype(np.float32)))
    return out, offset, skipped


def load_data(dirs, fill_dirs, tactic, cache_dir, note=print):
    import numpy as np
    A = T.load_tactic(tactic);fill = None;parts = [];stamp = ks.sha256(tactic)[:16];keys = ('seed', 'seat', 'k', 'top', 'live', 'whole')
    names = keys + ('n', 'state', 'mh', 'mc', 'acts', 'won', 'teach', 'lead')
    for d in dirs:
        d = Path(d);path = d / 'games.jsonl';cache = Path(cache_dir) / f'{d.name}-tune.npz';old = None;start = 0
        if not path.exists():continue  # a run that has not finished a deal yet
        if cache.exists():
            old = dict(np.load(cache, allow_pickle=False))
            if int(old['version']) != CACHE_VERSION or str(old['tactic']) != stamp:old = None
            else:start = int(old['offset'])
        if start < path.stat().st_size:
            if fill is None:fill = load_fill(fill_dirs);note(f'{len(fill)} decisions in the backfill runs')
            new, offset, skipped = read_new(path, A, start, fill);note(f'{d.name}: {len(new)} new decisions from byte {start} ({dict(skipped)})')
            if new:
                arr = {k: np.array([r[k] for r in new], dtype=np.int64) for k in keys};arr['n'] = np.array([len(r['won']) for r in new], dtype=np.int64)
                for k in ('state', 'mh', 'mc'):arr[k] = np.stack([r[k] for r in new])
                for k in ('acts', 'won', 'teach', 'lead'):arr[k] = np.concatenate([r[k] for r in new])
                if old is not None and len(old['seed']):arr = {k: np.concatenate([old[k], arr[k]]) for k in names}
            else:arr = {k: old[k] for k in names} if old is not None else None
            if arr is not None:
                # the offset moves on only when nothing was skipped: a deal whose state rows are still being backfilled is read again next time
                keep = offset if not skipped else start
                if skipped and new:note(f'{d.name}: decisions without a state row -- the cache keeps its place so they are read again')
                save = dict(arr, offset=np.array(keep), version=np.array(CACHE_VERSION), tactic=np.array(stamp))
                if not skipped:
                    cache.parent.mkdir(parents=True, exist_ok=True);np.savez(cache, **save)
                old = arr
        if old is not None and len(old['seed']):parts.append({k: old[k] for k in names})
    if not parts:raise SystemExit('no decisions with state rows yet')
    D = {k: np.concatenate([p[k] for p in parts]) for k in names}
    D['first'] = np.concatenate([[0], np.cumsum(D['n'])[:-1]]);D['owner'] = np.repeat(np.arange(len(D['n'])), D['n']);D['fold'] = D['seed'] % SN.FOLDS
    return D


def fit(args):
    import numpy as np, torch
    cfg = json.loads((Path(args.config) / 'config.json').read_text(encoding='utf-8'))
    rules = cfg['rules'];os.environ['XUANZHAN_RULES_DIR'] = rules;sys.path[:0] = [rules, str(ks.SIM), str(ks.PROTO)]
    import engine  # noqa: F401  (the run's rules copy, before the live game's)
    from rl_duel.checkpoint import load, state_hash
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);t0 = time.time();base = Path(args.base or cfg['checkpoint'])
    D = load_data([d for d in args.data.split(',') if d], [d for d in (args.fill or '').split(',') if d], args.tactic_model, args.cache or out.parent / 'cache')
    top_all = D['top'];fold = D['fold'];dec = {name: np.flatnonzero(m) for name, m in (('test', fold == SN.TEST_FOLD), ('dev', fold == SN.DEV_FOLD), ('train', (fold != SN.TEST_FOLD) & (fold != SN.DEV_FOLD)))}
    dev = torch.device('cuda' if torch.cuda.is_available() and args.device == 'cuda' else 'cpu');torch.manual_seed(args.seed);rng = np.random.default_rng(args.seed)
    net, payload = load(base, strict_engine=False);net.to(dev);ref, _ = load(base, strict_engine=False);ref.to(dev).eval()
    if args.init:  # go on from an earlier version (as the main run keeps training one network); the main model stays the reference
        net.load_state_dict(load(args.init, strict_engine=False)[0].state_dict())
    # soft targets: the teacher's values of all options as a distribution (softmax of value / --soft), not only its pick --
    # every option of every decision teaches, and the teacher's noise (8 worlds) averages out over many decisions
    target = np.zeros(len(D['won']), dtype=np.float32)
    for d in range(len(D['n'])):
        a = int(D['first'][d]);k = int(D['n'][d]);v = D['teach'][a:a + k];ok = ~np.isnan(v)
        if args.soft > 0 and ok[top_all[d]] and ok.sum() > 1:
            e = np.where(ok, np.exp((np.nan_to_num(v) - v[ok].max()) / args.soft), 0.);target[a:a + k] = e / e.sum()
        else:target[a + int(D['live'][d])] = 1.
    # the teacher's changes count by their lead: a change with a large lead is worth far more whole games than a small one
    # (lead >= 0.2: 56.8% against 39.3%; 0.03-0.05: 48.5% against 47.4%; analysis/teacher_noise.py, 2026-11-22)
    weight = np.ones(len(D['n']), dtype=np.float32)
    if args.lead_unit > 0:
        for d in np.flatnonzero(D['live'] != D['top']):
            a = int(D['first'][d]);lead = float(D['teach'][a + int(D['live'][d])] - D['teach'][a + int(D['top'][d])])
            if lead == lead:weight[d] = min(max(lead / args.lead_unit, 1.), args.lead_cap)
    # --target prior (2026-11-22, after v004-v007): the target is the main model's own policy tilted by what the teacher
    # measured, target(option) ~ main model's probability * exp(lead / tau), lead = the option's value at the end of the turn
    # minus the main model's move's (0 where the teacher has no value).  Where the teacher saw nothing the target IS the main
    # model's policy, a small lead (mostly noise of the 8 worlds) moves it a little and only a large lead turns the choice
    # over.  The teacher's bare pick as the target (--target pick) made the copy lower its trust in the main model's move
    # everywhere (0.92 -> 0.83): the picks it could not foresee only taught it to hedge, and its changes were noise.
    lead = np.clip(np.nan_to_num(D['lead'], nan=0.), -1., 1.).astype(np.float32)
    prior = args.target == 'prior'
    if prior:weight[:] = 1.
    for name, p in net.named_parameters():p.requires_grad = args.train == 'all' or name.split('.')[0] in POLICY_LAYERS
    trained = [p for p in net.parameters() if p.requires_grad];opti = torch.optim.AdamW(trained, lr=args.lr, weight_decay=args.weight_decay)
    first = D['first'];cnt = D['n'];top = D['top']
    def run(model, ds):
        """Decisions ds through a network: per option its log probability among its decision's options; plus the batch's indices."""
        rows = np.concatenate([np.arange(first[d], first[d] + cnt[d]) for d in ds]);sizes = cnt[ds];owner = np.repeat(np.arange(len(ds)), sizes)
        start = np.concatenate([[0], np.cumsum(sizes)[:-1]]);tt = lambda x, kind=torch.float32: torch.as_tensor(np.asarray(x), dtype=kind, device=dev)
        own = tt(owner, torch.long);top_row = tt((start + top[ds])[owner], torch.long)
        logits = model(tt(D['state'][ds]), tt(D['acts'][rows]), own, counts=np.asarray(sizes), memory=(tt(D['mh'][ds]), tt(D['mc'][ds])))[0].float()
        x = (logits - logits[top_row]).clamp(-30., 30.);s = torch.zeros(len(ds), device=dev).index_add_(0, own, torch.exp(x))
        return x - torch.log(s[own]), tt(start + D['live'][ds], torch.long), tt(target[rows]), own, rows, start, tt(weight[ds]), tt(lead[rows]), top_row
    def tilted(log0, lead_rows, own, top_row, n):
        """log of the tilted target: the main model's log probabilities + lead / tau, normalised over each decision's options."""
        # --floor: the main model gives the option looking ahead moves to a probability of 0.0000 at the median (it is sure of
        # its own move almost everywhere), so tilting that bare probability never turns a choice over; an option counts as at
        # least `floor` likely before the tilt, and a lead of tau * ln(p_top / floor) is what turns the target over
        y = (log0.clamp(min=math.log(args.floor)) if args.floor > 0 else log0) + lead_rows / args.tau
        y = (y - y[top_row]).clamp(-30., 30.);s = torch.zeros(n, device=dev).index_add_(0, own, torch.exp(y))
        return y - torch.log(s[own])
    def objective(logq, log0, pack, n):
        """Per decision: what the copy is trained to make small (the bare pick: cross entropy; the tilted target: its KL to the copy)."""
        _, pick, soft, own, _, _, _, lead_rows, top_row = pack
        if not prior:return torch.zeros(n, device=dev).index_add_(0, own, -(soft * logq))
        logt = tilted(log0, lead_rows, own, top_row, n)
        return torch.zeros(n, device=dev).index_add_(0, own, torch.exp(logt) * (logt - logq))
    def measure(ds):
        """On decisions ds: the copy's objective and the main model's, both losses on the teacher's pick, the copy's own pick
        at each decision and how far it puts that pick above the main model's move (log probability)."""
        net.eval();a = b = c = e = 0.;choice = np.zeros(len(D['n']), dtype=np.int64);margin = np.zeros(len(D['n']), dtype=np.float32)
        with torch.no_grad():
            for i in range(0, len(ds), 512):
                part = ds[i:i + 512];pack = run(net, part);logq = pack[0];pick = pack[1];start = pack[5];log0 = run(ref, part)[0]
                a += float(objective(logq, log0, pack, len(part)).sum());b += float(objective(log0, log0, pack, len(part)).sum())
                c += float(-logq[pick].sum());e += float(-log0[pick].sum());q = logq.cpu().numpy()
                for j, d in enumerate(part):
                    row = q[start[j]:start[j] + cnt[d]];choice[d] = int(np.argmax(row));margin[d] = float(row[choice[d]] - row[top[d]])
        n = max(1, len(ds))
        return dict(loss=a / n, loss_main=b / n, pick=c / n, pick_main=e / n, choice=choice, margin=margin)
    def gated(m, level):
        """The copy's move where it is at least `level` above the main model's move, else the main model's."""
        return np.where((m['choice'] != top) & (m['margin'] >= level), m['choice'], top)
    best = None;bad = 0;history = []
    for epoch in range(1, args.epochs + 1):
        net.train();order = rng.permutation(dec['train']);total = 0.
        for i in range(0, len(order), args.batch):
            part = order[i:i + args.batch];opti.zero_grad();pack = run(net, part);logq = pack[0];wt = pack[6]
            with torch.no_grad():log0 = run(ref, part)[0]
            # towards the target; and close to the main model's own policy over all options (it is right about most of them)
            obj = objective(logq, log0, pack, len(part))
            loss = (wt * obj).sum() / wt.sum() + args.keep * (torch.exp(log0) * (log0 - logq)).sum() / len(part)
            loss.backward();torch.nn.utils.clip_grad_norm_(trained, 1.);opti.step();total += float(obj.sum())
        m = measure(dec['dev']);ev = SN.pick_eval(D, dec['dev'], None, 0., choice=m['choice'])
        history.append(dict(epoch=epoch, train=round(total / max(1, len(order)), 5), dev=round(m['loss'], 5), dev_main=round(m['loss_main'], 5), switched=ev['switched_all'],
                            ahead_gain=ev['ahead_gain'], same=ev['same_as_looking_ahead']))
        print(json.dumps(history[-1]), flush=True)
        if best is None or m['loss'] < best[0] - 1e-6:best = (m['loss'], epoch, {k: v.detach().clone() for k, v in net.state_dict().items()});bad = 0
        else:
            bad += 1
            if bad >= args.patience:break
    net.load_state_dict(best[2]);res = {};ms = {name: measure(dec[name]) for name in ('dev', 'test')}
    # how sure the copy must be before its move replaces the main model's: chosen on the development deals by what looking
    # ahead says the changes gain there (at least 20 changes); none with a gain -> the best of them is still played in the
    # fixed games (usable False says so), because every version gets its fixed validation
    gates = {name: [dict(margin=level, **SN.pick_eval(D, dec[name], None, 0., choice=gated(ms[name], level))) for level in GATES] for name in ('dev', 'test')}
    rows = [g for g in gates['dev'] if g['switched_all'] >= 20];chosen = max(rows, key=lambda g: g['ahead_gain'])['margin'] if rows else 0.
    for name in ('dev', 'test'):
        m = ms[name];choice = gated(m, chosen);ev = SN.pick_eval(D, dec[name], None, 0., choice=choice);teacher = SN.pick_eval(D, dec[name], None, 0., choice=D['live'])
        hits = int(sum(choice[d] == D['live'][d] != top[d] for d in dec[name]))
        res[name] = dict(teacher_pick_loss=dict(network=round(m['pick'], 4), main_model=round(m['pick_main'], 4)), objective=dict(network=round(m['loss'], 5), main_model=round(m['loss_main'], 5)),
                         picks=ev, looking_ahead=teacher, found=hits, found_share=round(hits / max(1, teacher['switched_all']), 4), gates=gates[name])
    state = {k: v.detach().cpu() for k, v in net.state_dict().items()}
    new = dict(payload, model=state, optimizer=None, weight_hash=state_hash(state));tmp = out.with_suffix('.tmp');torch.save(new, tmp);tmp.replace(out)
    load(out, strict_engine=False)  # it must load as any checkpoint does
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), kind='copy of the main network', base=str(base), train=args.train, trained_parameters=int(sum(p.numel() for p in trained)),
                  data=args.data, deals=int(len(np.unique(D['seed']))), decisions=int(len(D['n'])), options=int(len(D['won'])), whole_decisions=int(D['whole'].sum()),
                  split={name: dict(deals=int(len(np.unique(D['seed'][idx]))), decisions=int(len(idx)), whole=int(D['whole'][idx].sum())) for name, idx in dec.items()},
                  epochs=best[1], lr=args.lr, keep=args.keep, soft=args.soft, lead_unit=args.lead_unit, lead_cap=args.lead_cap, init=args.init, state_dim=int(D['state'].shape[1]),
                  target=args.target, tau=args.tau, floor=args.floor, plays='beside the main model: asked at main decisions only (tactics.py --agents copy)',
                  usable=bool(res['dev']['picks']['switched_all'] >= 20 and res['dev']['picks']['ahead_gain'] > 0),
                  rule='margin', gap=float(chosen), dev=res['dev'], test=res['test'], history=history, seconds=round(time.time() - t0, 1),
                  note='test: deals with seed % 5 == 0, never fitted on and never used to choose anything.  picks: the decisions where the copy\'s move is not the '
                       'main model\'s and it is at least `gap` surer of it (log probability; chosen on the development deals) -- ahead_gain: what looking ahead says '
                       'they gain per decision; switched / switched_pick / switched_model: on decisions whose options were all played to the end of the game, the '
                       'whole game of its move against the main model\'s.  found: the teacher\'s changes it makes too.  gates: the same for every level of sureness.')
    out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(deals=report['deals'], decisions=report['decisions'], epochs=report['epochs'], usable=report['usable'], dev=res['dev'], test=res['test'],
                          seconds=report['seconds']), ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('fit',))
    ap.add_argument('--data', required=True);ap.add_argument('--out', required=True);ap.add_argument('--fill', default='');ap.add_argument('--cache', default=None)
    ap.add_argument('--config', default=None, help='a run folder whose config.json names the rules copy and the base checkpoint (default: the first --data folder)')
    ap.add_argument('--base', default=None, help='the checkpoint that is copied (default: the one the data was played with)')
    ap.add_argument('--tactic-model', default=str(SN.DEFAULT_TACTIC));ap.add_argument('--train', choices=('policy', 'all'), default='policy')
    ap.add_argument('--device', default='cuda');ap.add_argument('--lr', type=float, default=3e-4);ap.add_argument('--weight-decay', type=float, default=0.)
    ap.add_argument('--lead-unit', type=float, default=.05, help='a change of the teacher weighs lead / this (at least 1, at most --lead-cap); 0: all decisions alike');ap.add_argument('--lead-cap', type=float, default=6.)
    ap.add_argument('--epochs', type=int, default=30);ap.add_argument('--patience', type=int, default=4);ap.add_argument('--batch', type=int, default=256)
    ap.add_argument('--keep', type=float, default=.1, help='weight of staying close to the main model\'s own policy');ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--target', choices=('prior', 'pick'), default='prior', help='prior: the main model\'s policy tilted by the teacher\'s leads (exp(lead / --tau)); '
                    'pick: the teacher\'s bare pick (v003-v007: it taught the copy to hedge)')
    ap.add_argument('--tau', type=float, default=.05, help='--target prior: a lead of this much multiplies an option\'s probability by e')
    ap.add_argument('--floor', type=float, default=0., help='--target prior: every option counts as at least this likely before the tilt (0: the main model\'s bare probability)')
    ap.add_argument('--soft', type=float, default=0., help='temperature of soft targets from the teacher\'s values (0: the teacher\'s pick only; .03 on 8,000 decisions changed 14%% of the moves for the worse, 2026-11-22)');ap.add_argument('--init', default=None, help='start from this earlier version')
    args = ap.parse_args()
    if not args.config:args.config = args.data.split(',')[0]
    fit(args)


if __name__ == '__main__':
    main()
