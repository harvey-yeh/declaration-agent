"""The strategy model in the main model's form (2026-11-22).

User, 2026-11-22: 「無法用原本主模型的形式做成目前的雙模型嗎」「目前都以雙模型訓練為主要，可以參考主模型訓練方式，有固定驗證
看結果」.  The verified strategy side (one turn of looking ahead: every option played to the end of the turn in 8 resampled
worlds) is too slow for the game: 2-3 minutes a turn in long games.  So the strategy model becomes a network like the main
model -- one inference, no playing out: it reads what the seat sees at a decision (the main model's decision summary, hp
and visible counts, the critic's value, the turn model's answers) and what the main model reads of each option, and says
for each option how much better than the main model's own move it is.  It learns from the whole-game data (tactics.py
explore): `teach` = what looking ahead one turn says of the option (the mean over the resampled worlds of the strategy
value of the board the turn was passed on), `won` = the option's whole game in the true deal.  Looking ahead is the
teacher and the source of data; it does not run in the game.

Deals are split by seed for good: seed % 5 == 0 is the fixed test set (never fitted on, never used to choose anything),
seed % 5 == 1 the development set (early stopping, the rule and the gap), the rest is fitted on.

  strat_net.py backfill --data DIR --out DIR2 [--device cuda|cpu]   what the network reads of each option, for deals recorded
                                                    before tactics.py kept it (replays the base game; resumes by seed)
  strat_net.py fit --data DIR[,DIR..] --out FILE.pt [--fill DIR2[,..]] [--tactic-model S-v2.npz]
                                                    fits one version; FILE.json holds the fixed offline validation
Analysis and two-stage work only: trains nothing in the main run.
"""
import argparse
import collections
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tactics as T  # noqa: E402
ks = T.ks;mc = T.mc

TEST_FOLD = 0;DEV_FOLD = 1;FOLDS = 5
GAPS = (.005, .01, .02, .03, .05, .08, .12)
PGAPS = (0., .05, .1, .2, .3, .5)  # rule 'policy': how much more likely than the main model's move the pick must be
CACHE_VERSION = 3
DEFAULT_TACTIC = T.DEFAULT_OUT / 'S-v2.npz'   # the strategy value looking ahead scores a turn end with (the verified strategy side's)
DEFAULT_TURN = T.DEFAULT_OUT / 'A-v1.npz'     # the turn model: its answers are part of what the strategy network reads
TURN_HEADS = ('kill', 'taken', 'die', 'lost', 'win2', 'later')


# ---------------------------------------------------------------- what the heads of the turn / strategy value say
def turn_answers(A, M, names=('die', 'win2', 'later')):
    import numpy as np
    return np.stack([T.predict(A[n], M[:, T.columns(A[n]['what'])]) for n in names], 1).astype(np.float32)


def win_scores(A, M):
    """The strategy value (tactics.py strategy) of boards M (vector('full', ...) rows): P(the whole game is won)."""
    import numpy as np
    h = A['win'];X = np.concatenate([M, turn_answers(A, M)], 1) if 'turn' in h['what'] else M
    return T.predict(h, X[:, T.columns(h['what'])])


def context(turn, full, own, n):
    """The decision as the strategy network reads it: full (summary, hp and counts, critic value), the turn model's three
    answers for this board, whose turn it is and how many options there are."""
    import numpy as np
    return np.concatenate([full, turn_answers(turn, full[None], TURN_HEADS)[0], [float(own), n / 10.]]).astype(np.float32)


def option_rows(acts, prior, top):
    import numpy as np
    p = np.asarray(prior, dtype=np.float32).reshape(-1, 1);mark = np.zeros_like(p);mark[top] = 1.
    return np.concatenate([np.asarray(acts, dtype=np.float32), p, np.log(p + 1e-6) / 10., mark], 1).astype(np.float32)


def live_choice(S, top, gap=.03, z=2.):
    """What looking ahead one turn picks from the worlds' scores S (options x worlds, nan: nothing): the rule of
    tactics.pick_test 'gap' and of the verified strategy side."""
    import numpy as np
    if S.shape[1] < 2 or np.isnan(S[top]).all():return top
    lead = S - S[top];ok = ~np.isnan(lead);cnt = ok.sum(1);mean = np.where(cnt > 0, np.nansum(lead, 1) / np.maximum(cnt, 1), -np.inf);mean[top] = 0.
    best = int(np.argmax(mean))
    if best == top:return top
    x = lead[best][ok[best]]
    return best if len(x) >= 2 and mean[best] >= gap and mean[best] >= z * x.std(ddof=1) / math.sqrt(len(x)) else top


# ---------------------------------------------------------------- data
def read_new(path, A, turn, start, fill):
    """Decisions of an explore run from byte `start` on.  fill: {(seed, seat, k): packed option rows} for deals recorded
    before the option rows were kept."""
    import numpy as np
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
                packed = [o.get('z') for o in opts]  # what the main model worked out about each option (tactics.option_z)
                if any(a is None for a in packed):packed = fill.get((g['seed'], b['seat'], b['k']))
                if packed is None or len(packed) != len(opts):skipped['no option rows'] += 1;continue
                marks = []
                for o in opts:
                    m = []
                    for s in o['sampled']:
                        a = s['after']
                        if a is None:m.append(-2 if s['inside'] == 'won' else (-1 if s['inside'] == 'lost' else -3))
                        else:
                            m.append(len(boards));boards.append(T.vector('full', T.unpack(a['s']), a['v'], a['hp'], a['board']))
                    marks.append(m)
                rows.append((b, packed, marks))
            score = win_scores(A, np.stack(boards)) if boards else np.zeros(0)
            for b, packed, marks in rows:
                opts = b['options'];n = len(opts);w = max((len(m) for m in marks), default=0)
                S = np.full((n, w), np.nan)
                for i, m in enumerate(marks):
                    for j, x in enumerate(m):S[i, j] = score[x] if x >= 0 else (1. if x == -2 else (0. if x == -1 else np.nan))
                with np.errstate(all='ignore'):teach = np.nanmean(S, 1) if w else np.full(n, np.nan)
                full = T.vector('full', T.unpack(b['s']), b['v'], b['hp'], b['board'])
                out.append(dict(seed=g['seed'], seat=b['seat'], k=b['k'], own=bool(b['own']), top=int(b['top']), live=live_choice(S, int(b['top'])),
                                ctx=context(turn, full, b['own'], n), opt=option_rows(np.stack([T.unpack(a) for a in packed]), [o['prior'] for o in opts], int(b['top'])),
                                whole=int(all(o.get('won') is not None for o in opts)),
                                won=np.array([np.nan if o.get('won') is None else o['won'] for o in opts], dtype=np.float32), teach=teach.astype(np.float32)))
    return out, offset, skipped


def load_fill(dirs):
    fill = {}
    for d in dirs:
        p = Path(d) / 'games.jsonl'
        if not p.exists():continue
        for g in ks.read_jsonl(p):
            if g.get('status') != 'done':continue
            for r in g['rows']:
                if r['ok'] and r.get('z'):fill[(g['seed'], r['seat'], r['k'])] = r['z']
    return fill


def load_data(dirs, fill_dirs, tactic, turn_model, cache_dir, note=print):
    """All decisions of the explore runs as arrays; a cache per run next to the versions holds what was read already."""
    import numpy as np
    A = T.load_tactic(tactic);turn = T.load_tactic(turn_model);fill = None;parts = [];stamp = ks.sha256(tactic)[:16] + ks.sha256(turn_model)[:16]
    for d in dirs:
        d = Path(d);path = d / 'games.jsonl';cache = Path(cache_dir) / f'{d.name}.npz';old = None;start = 0
        if cache.exists():
            old = dict(np.load(cache, allow_pickle=False))
            if int(old['version']) != CACHE_VERSION or str(old['tactic']) != stamp:old = None
            else:start = int(old['offset'])
        if start < path.stat().st_size:
            if fill is None:fill = load_fill(fill_dirs)
            new, offset, skipped = read_new(path, A, turn, start, fill);note(f'{d.name}: {len(new)} new decisions from byte {start} ({dict(skipped)})')
            keys = ('seed', 'seat', 'k', 'own', 'top', 'live', 'whole')
            arr = {k: np.array([r[k] for r in new], dtype=np.int64) for k in keys}
            arr['n'] = np.array([len(r['won']) for r in new], dtype=np.int64)
            arr['ctx'] = np.stack([r['ctx'] for r in new]) if new else np.zeros((0, 0), dtype=np.float32)
            for k in ('opt', 'won', 'teach'):arr[k] = np.concatenate([r[k] for r in new]) if new else np.zeros((0,), dtype=np.float32)
            if old is not None and len(old['seed']) and new:arr = {k: np.concatenate([old[k], arr[k]]) for k in arr}
            elif old is not None and not new:arr = {k: old[k] for k in arr}
            arr['offset'] = np.array(offset);arr['version'] = np.array(CACHE_VERSION);arr['tactic'] = np.array(stamp)
            cache.parent.mkdir(parents=True, exist_ok=True);np.savez(cache, **arr);old = arr
        if old is not None and len(old['seed']):parts.append(old)
    if not parts:raise SystemExit('no decisions with option rows yet')
    D = {k: np.concatenate([p[k] for p in parts]) for k in ('seed', 'seat', 'k', 'own', 'top', 'live', 'whole', 'n', 'ctx', 'opt', 'won', 'teach')}
    D['first'] = np.concatenate([[0], np.cumsum(D['n'])[:-1]]);D['owner'] = np.repeat(np.arange(len(D['n'])), D['n'])
    D['top_row'] = (D['first'] + D['top'])[D['owner']];D['fold'] = D['seed'] % FOLDS
    return D


# ---------------------------------------------------------------- the network
def build(torch, cdim, odim, hidden=256, dropout=.2):
    nn = torch.nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.c = nn.Sequential(nn.Linear(cdim, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, 128), nn.ReLU())
            self.o = nn.Sequential(nn.Linear(odim, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, 128), nn.ReLU())
            self.j = nn.Sequential(nn.Linear(384, 128), nn.ReLU(), nn.Dropout(dropout), nn.Linear(128, 3))
            self.b = nn.Linear(128, 1)
            with torch.no_grad():self.j[-1].weight[2].zero_();self.j[-1].bias[2].zero_()  # the correction starts at 0: the main model's own policy

        def forward(self, ctx, opt, owner):
            """ctx: decisions; opt: options; owner: the decision of each option.  -> per option (the looking-ahead value
            up to a constant of its decision, the logit of winning the whole game, the correction added to the main model's
            log probability of the option)."""
            c = self.c(ctx);o = self.o(opt);cc = c[owner];adv = self.j(torch.cat([cc, o, cc * o], 1))
            return adv[:, 0], self.b(c)[owner, 0] + adv[:, 1], adv[:, 2]

    return Net()


def policy(torch, delta, logp, owner, n):
    """The corrected policy: per option its probability and log probability among the options of its decision -- the main
    model's log probabilities plus the network's correction, normalised again."""
    x = (logp + delta).clamp(-30., 30.);e = torch.exp(x);s = torch.zeros(n, device=x.device, dtype=x.dtype).index_add_(0, owner, e)
    return e / s[owner], x - torch.log(s[owner])


def leads(torch, net, ctx, opt, owner, top_row, logp, n):
    """Per option: how much better than the main model's move it looks -- by the looking-ahead value, by P(win), by the
    corrected policy (its probability minus that of the main model's move)."""
    with torch.no_grad():
        t, w, dl = net(ctx, opt, owner);p = torch.sigmoid(w);q, _ = policy(torch, dl, logp, owner, n)
        return (t - t[top_row]).cpu().numpy(), (p - p[top_row]).cpu().numpy(), (q - q[top_row]).cpu().numpy()


def pick_eval(D, idx, lead, gap, choice=None):
    """What choosing by `lead` (per option; the option with the best lead replaces the model's move when it is >= gap)
    does on the decisions idx.  Against the truth: on the decisions whose options were all played out to the end of the
    game, the whole game of the chosen option in the true deal against the model's own move there (switched_pick /
    switched_model, z by deal).  Against the teacher: how much better looking ahead one turn says its picks are
    (ahead_gain, per decision; the teacher's own picks give the most there is) and how often a pick is the teacher's.
    choice: given picks (the looking-ahead rule) instead of lead."""
    import numpy as np
    n = switched = whole = sw_whole = same = 0;sw_pick = sw_top = ahead = 0.;per_deal = collections.defaultdict(float);won = D['won'];teach = D['teach']
    for d in idx:
        a = int(D['first'][d]);k = int(D['n'][d]);top = int(D['top'][d]);n += 1;w = bool(D['whole'][d]);whole += w
        if choice is not None:c = int(choice[d])
        else:
            x = lead[a:a + k].copy();x[top] = -np.inf;best = int(np.argmax(x));c = best if x[best] >= gap else top
        if c == top:continue
        switched += 1;same += c == int(D['live'][d]);g = float(teach[a + c] - teach[a + top])
        if g == g:ahead += g
        if w:
            sw_whole += 1;sw_pick += float(won[a + c]);sw_top += float(won[a + top]);per_deal[int(D['seed'][d])] += float(won[a + c]) - float(won[a + top])
    diff = sum(per_deal.values());se = math.sqrt(sum(v * v for v in per_deal.values()))
    return dict(decisions=n, switched_all=switched, switched_share=round(switched / max(1, n), 4), ahead_gain=round(ahead / max(1, n), 5),
                same_as_looking_ahead=round(same / max(1, switched), 4), whole_decisions=whole, switched=sw_whole, switched_pick=round(sw_pick / max(1, sw_whole), 4),
                switched_model=round(sw_top / max(1, sw_whole), 4), gain_per_decision=round(diff / max(1, whole), 5), z=round(diff / se, 2) if se else 0.)


def fit(args):
    import numpy as np, torch
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);t0 = time.time()
    D = load_data([d for d in args.data.split(',') if d], [d for d in (args.fill or '').split(',') if d], args.tactic_model, args.turn_model, args.cache or out.parent / 'cache')
    fold = D['fold'];dec = {name: np.flatnonzero(m) for name, m in (('test', fold == TEST_FOLD), ('dev', fold == DEV_FOLD), ('train', (fold != TEST_FOLD) & (fold != DEV_FOLD)))}
    dev = torch.device('cuda' if torch.cuda.is_available() and args.device == 'cuda' else 'cpu');torch.manual_seed(args.seed);rng = np.random.default_rng(args.seed)
    if args.train_share < 1.:  # a learning curve: only part of the deals that are fitted on (by seed, so a larger share holds the smaller one)
        dec['train'] = dec['train'][(D['seed'][dec['train']] * 2654435761 % 1000) < 1000 * args.train_share]
    train_rows = np.isin(D['owner'], dec['train'])
    cm = D['ctx'][dec['train']].mean(0);cs = D['ctx'][dec['train']].std(0) + 1e-3;om = D['opt'][train_rows].mean(0);osd = D['opt'][train_rows].std(0) + 1e-3
    first = D['first'];cnt = D['n'];top = D['top']
    ok_t = ~np.isnan(D['teach']);ok_t &= ok_t[D['top_row']];ok_t &= D['top_row'] != np.arange(len(ok_t))  # options with a looking-ahead lead over the model's move
    ok_w = ~np.isnan(D['won']);won0 = np.nan_to_num(D['won'], nan=0.);teach0 = np.nan_to_num(D['teach'], nan=0.)
    logp = (D['opt'][:, -2] * 10.).astype(np.float32)  # the main model's log probability of each option (option_rows keeps it / 10)
    def batch(ds):
        """Decisions ds as tensors (a dict): context rows, option rows, each option's decision and its decision's top row,
        the answers and which options have one, the main model's log probabilities, the row of the teacher's pick."""
        rows = np.concatenate([np.arange(first[d], first[d] + cnt[d]) for d in ds]);sizes = cnt[ds];owner = np.repeat(np.arange(len(ds)), sizes)
        start = np.concatenate([[0], np.cumsum(sizes)[:-1]]);top_row = (start + top[ds])[owner];tt = lambda x, kind=torch.float32: torch.as_tensor(x, dtype=kind, device=dev)
        return dict(ctx=tt((D['ctx'][ds] - cm) / cs), opt=tt((D['opt'][rows] - om) / osd), owner=tt(owner, torch.long), top_row=tt(top_row, torch.long), won=tt(won0[rows]),
                    okw=tt(ok_w[rows], torch.bool), teach=tt(teach0[rows]), okt=tt(ok_t[rows], torch.bool), logp=tt(logp[rows]), pick=tt(start + D['live'][ds], torch.long),
                    rows=rows, n=len(ds))
    net = build(torch, D['ctx'].shape[1] , D['opt'].shape[1], args.hidden, args.dropout).to(dev)
    opti = torch.optim.AdamW(net.parameters(), lr=args.lr, weight_decay=args.weight_decay);bce = torch.nn.BCEWithLogitsLoss(reduction='sum');hub = torch.nn.SmoothL1Loss(reduction='sum')
    W = (args.won_weight, args.teach_weight, args.policy_weight)
    def losses(ds):
        """Sums and counts over decisions ds: the whole game (options with one), the looking-ahead lead (options with one),
        the teacher's pick under the corrected policy (decisions) -- and that last one under the main model's own policy."""
        B = batch(ds);t, w, dl = net(B['ctx'], B['opt'], B['owner']);_, logq = policy(torch, dl, B['logp'], B['owner'], B['n'])
        _, log0 = policy(torch, torch.zeros_like(dl), B['logp'], B['owner'], B['n'])
        return ((bce(w[B['okw']], B['won'][B['okw']]), int(B['okw'].sum())), (hub(10. * (t - t[B['top_row']])[B['okt']], 10. * (B['teach'] - B['teach'][B['top_row']])[B['okt']]), int(B['okt'].sum())),
                (-logq[B['pick']].sum(), B['n']), (-log0[B['pick']].sum(), B['n']))
    def measure(ds):
        net.eval();s = [0.] * 4;c = [0] * 4
        with torch.no_grad():
            for i in range(0, len(ds), 4096):
                for j, (x, k) in enumerate(losses(ds[i:i + 4096])):s[j] += float(x);c[j] += k
        return [a / max(1, k) for a, k in zip(s, c)]
    best = None;bad = 0;history = [];size = args.batch
    for epoch in range(1, args.epochs + 1):
        net.train();order = rng.permutation(dec['train']);s = [0.] * 3;c = [0] * 3
        for i in range(0, len(order), size):
            opti.zero_grad();parts = losses(order[i:i + size])[:3];sum(w * x / max(1, k) for w, (x, k) in zip(W, parts)).backward();opti.step()
            for j, (x, k) in enumerate(parts):s[j] += float(x);c[j] += k
        m = measure(dec['dev']);total = sum(w * x for w, x in zip(W, m[:3]))
        history.append([epoch] + [round(a / max(1, k), 4) for a, k in zip(s, c)] + [round(x, 4) for x in m[:3]])
        if best is None or total < best[0] - 1e-5:best = (total, epoch, {k: v.detach().clone() for k, v in net.state_dict().items()});bad = 0
        else:
            bad += 1
            if bad >= args.patience:break
    net.load_state_dict(best[2]);net.eval();lt = np.zeros(len(D['won']), dtype=np.float32);lw = np.zeros(len(D['won']), dtype=np.float32);lq = np.zeros(len(D['won']), dtype=np.float32)
    for name in ('dev', 'test'):
        ds = dec[name]
        for i in range(0, len(ds), 4096):
            B = batch(ds[i:i + 4096]);a, b, q = leads(torch, net, B['ctx'], B['opt'], B['owner'], B['top_row'], B['logp'], B['n']);lt[B['rows']] = a;lw[B['rows']] = b;lq[B['rows']] = q
    ways = {'ahead': lt, 'win': lw, 'mix': (lt + lw) / 2., 'policy': lq};final = {name: measure(dec[name]) for name in ('dev', 'test')}
    def corr(ds):  # does the predicted lead follow the teacher's lead, over the options that are not the model's move
        m = np.isin(D['owner'], ds) & ok_t;x = lt[m];y = (D['teach'] - D['teach'][D['top_row']])[m]
        return round(float(np.corrcoef(x, y)[0, 1]), 4) if m.sum() > 2 and x.std() > 0 else 0.
    grid = {f'{name}/{gap}': pick_eval(D, dec['dev'], lead, gap) for name, lead in ways.items() for gap in (PGAPS if name == 'policy' else GAPS)}
    # the rule and the gap: what the teacher values most on the development deals (whole games are too few and too noisy to
    # choose by); nothing usable there -> the network never leaves the model's move and the version is the main model
    usable = {k: v for k, v in grid.items() if k.split('/')[0] in ('ahead', 'policy') and v['switched_all'] >= 20 and v['ahead_gain'] > 0}
    chosen = args.rule or (max(usable, key=lambda k: usable[k]['ahead_gain']) if usable else 'ahead/inf');rule, gap = chosen.split('/');gap = float(gap)
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), features='z', data=args.data, deals=int(len(np.unique(D['seed']))), decisions=int(len(D['n'])), options=int(len(D['won'])),
                  whole_decisions=int(D['whole'].sum()),
                  split={name: dict(deals=int(len(np.unique(D['seed'][idx]))), decisions=int(len(idx)), whole=int(D['whole'][idx].sum())) for name, idx in dec.items()},
                  epochs=best[1], dev_loss=round(best[0], 5), rule=rule, gap=gap if gap != float('inf') else None, usable=bool(usable) or bool(args.rule),
                  hidden=args.hidden, weights=dict(won=W[0], teach=W[1], policy=W[2]), lead_follows_teacher=dict(dev=corr(dec['dev']), test=corr(dec['test'])),
                  teacher_pick_loss={name: dict(network=round(final[name][2], 4), main_model=round(final[name][3], 4)) for name in final},
                  dev=pick_eval(D, dec['dev'], ways[rule], gap), test=pick_eval(D, dec['test'], ways[rule], gap),
                  test_other_rules={k: pick_eval(D, dec['test'], ways[k.split('/')[0]], float(k.split('/')[1])) for k in grid if k.split('/')[1] == str(gap)},
                  test_looking_ahead=pick_eval(D, dec['test'], None, 0., choice=D['live']), dev_looking_ahead=pick_eval(D, dec['dev'], None, 0., choice=D['live']),
                  dev_grid=grid, tactic_model=str(args.tactic_model), turn_model=str(args.turn_model), seconds=round(time.time() - t0, 1), history=history[-15:],
                  note='test: deals with seed % 5 == 0, never fitted on and never used to choose anything; "switched": decisions where the strategy network '
                       'leaves the main model\'s move, both moves played out to the end of the game in the true deal (decisions with whole games only). '
                       'ahead_gain: what looking ahead one turn says its picks gain per decision. test_looking_ahead: the same for the teacher itself.')
    turn = T.load_tactic(args.turn_model)
    torch.save(dict(state={k: v.cpu() for k, v in net.state_dict().items()}, cdim=int(D['ctx'].shape[1]), odim=int(D['opt'].shape[1]), hidden=args.hidden, dropout=args.dropout,
                    cmean=cm, cstd=cs, omean=om, ostd=osd, rule=rule, gap=gap, heads={n: turn[n] for n in TURN_HEADS}, report=report), out)
    out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('deals', 'decisions', 'epochs', 'rule', 'gap', 'lead_follows_teacher', 'teacher_pick_loss', 'dev', 'test', 'test_looking_ahead', 'seconds')}, ensure_ascii=False))

# ---------------------------------------------------------------- the strategy network as a player (tactics.py play --agents strat,...)
class Strat:
    def __init__(self, path):
        import numpy as np, torch
        d = torch.load(path, map_location='cpu', weights_only=False);self.np = np;self.torch = torch
        self.net = build(torch, d['cdim'], d['odim'], d['hidden'], d.get('dropout', .2));self.net.load_state_dict(d['state']);self.net.eval()
        self.cm = d['cmean'];self.cs = d['cstd'];self.om = d['omean'];self.os = d['ostd'];self.rule = d['rule'];self.gap = float(d['gap']);self.heads = d['heads']

    def choose(self, answer, hp, counts, z, own):
        """answer: the main model's answer at this decision (probabilities, memory, value, summary).  -> (choice, info).
        The inputs are rounded as the data the network was fitted on (16-bit floats, the value to 4 places)."""
        np = self.np;torch = self.torch;p = answer[0];top = int(p.argmax());n = len(p)
        r16 = lambda x: np.asarray(x, dtype=np.float16).astype(np.float32)
        full = T.vector('full', r16(answer[3]), round(float(answer[2]), 4), hp, counts)
        ctx = (context(self.heads, full, own, n) - self.cm) / self.cs
        opt = (option_rows(r16(z), np.round(np.asarray(p, dtype=np.float64), 5), top) - self.om) / self.os
        owner = torch.zeros(n, dtype=torch.long);top_row = torch.full((n,), top, dtype=torch.long)
        logp = torch.as_tensor(np.log(np.round(np.asarray(p, dtype=np.float64), 5) + 1e-6), dtype=torch.float32)  # as option_rows keeps it
        lt, lw, lq = leads(torch, self.net, torch.as_tensor(ctx[None], dtype=torch.float32), torch.as_tensor(opt, dtype=torch.float32), owner, top_row, logp, 1)
        lead = dict(ahead=lt, win=lw, mix=(lt + lw) / 2., policy=lq)[self.rule].copy();lead[top] = -np.inf;best = int(np.argmax(lead))
        choice = best if lead[best] >= self.gap else top
        return choice, dict(phase='root', options=n, strat=True, changed=choice != top, lead=round(float(lead[best]), 4), prior_of_choice=round(float(p[choice]), 5))


# ---------------------------------------------------------------- option rows for deals recorded before they were kept
def backfill_game(seed, want):
    """Generator: the base game of the deal again (the model on both seats, as tactics.explore_game opens and plays it);
    at the kept decisions the option rows, checked against the recorded options and the recorded move."""
    G = ks.G;np = G['np'];focus = seed % 2;cfg = G['cfg']
    env0 = G['xz'].DuelEnv(seed, cfg['hp'], focus, 4000, 2000);env0.use_virtual_reveal_time();env0.observation()
    position = dict(env0.position(), actor=focus, id=f'opening-{seed}', stage=-1)
    env = ks.world_env(G['sample_position'](position, seed), seed, focus);mem = [ks.zeros(), ks.zeros()];n = 0;rows = []
    last = max(k for _, k in want)
    while env.winner is None and env.live and n <= last:
        a = env.actor;answer = yield from mc.ask_s(env, mem[a]);top = int(answer[0].argmax())
        w = want.get((a, n))
        if w is not None:
            descs = [d[:160] for d in mc.option_descs(env, a)];acts = np.array(env.features()[1], dtype=np.float32)
            rows.append(dict(seat=a, k=n, ok=bool(descs == w['descs'] and top == w['top'] and len(acts) == len(descs)), a=[T.pack(r) for r in acts],
                             z=[T.pack(r) for r in T.option_z(*env.features(), mem[a])], **T.raw_inputs(np.array(env.features()[0], dtype=np.float32), mem[a])))
        env.advance(top);mem[a] = answer[1];n += 1
    return dict(seed=seed, status='done', rows=rows, found=len(rows), wanted=len(want), device=str(G['device']))


def backfill_task(spec):
    out = []
    for seed, want in spec['deals']:
        if ks.stop_requested():break
        try:out.append(mc.drive(backfill_game(seed, {(s, k): w for s, k, w in want})))
        except Exception as exc:out.append(dict(seed=seed, status='failed', problem=f'{type(exc).__name__}: {exc}'[:300], rows=[]))
    return out


def backfill(args):
    src = Path(args.data);out = Path(args.out);out.mkdir(parents=True, exist_ok=True)
    cfg = json.loads((src / 'config.json').read_text(encoding='utf-8'))
    cfg.update(out=str(out), device=args.device, workers=args.workers, evening_workers=args.evening_workers, evening_first_cpu=args.evening_first_cpu,
               gpu_workers=args.workers if args.device == 'cuda' else 0)
    (out / 'config.json').write_text(json.dumps({k: v for k, v in cfg.items() if k != 'seeds'}, ensure_ascii=False, indent=1), encoding='utf-8')
    done = {r['seed'] for r in ks.read_jsonl(out / 'games.jsonl')};deals = []
    with open(src / 'games.jsonl', 'rb') as f:
        for line in f:
            if not line.endswith(b'\n'):break
            g = json.loads(line)
            if g.get('status') != 'done' or g['seed'] in done or g.get('device') != args.device:continue
            want = [(b['seat'], b['k'], dict(descs=[o['desc'] for o in b['options']], top=b['top'])) for b in g['branches'] if any(o.get('z') is None for o in b['options']) or (args.need_state and b.get('st') is None)]
            if want:deals.append((g['seed'], want))
    n = max(1, args.chunk);specs = [dict(key=f'deals {deals[i][0]}..', deals=deals[i:i + n]) for i in range(0, len(deals), n)]
    def line(g):return f'seed {g["seed"]} {g["status"]}: {g.get("found")}/{g.get("wanted")} decisions, {sum(r["ok"] for r in g["rows"])} match' + (f' ({g.get("problem")})' if g.get('problem') else '')
    T.run_pool(cfg, specs, f'backfill ({args.device})', task=backfill_task, line=line)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('fit', 'backfill'))
    ap.add_argument('--data', required=True);ap.add_argument('--out', required=True);ap.add_argument('--fill', default='')
    ap.add_argument('--tactic-model', default=str(DEFAULT_TACTIC));ap.add_argument('--turn-model', default=str(DEFAULT_TURN));ap.add_argument('--cache', default=None)
    ap.add_argument('--device', default='cuda');ap.add_argument('--hidden', type=int, default=256);ap.add_argument('--lr', type=float, default=1e-3)
    ap.add_argument('--weight-decay', type=float, default=1e-2);ap.add_argument('--epochs', type=int, default=60);ap.add_argument('--patience', type=int, default=6)
    ap.add_argument('--batch', type=int, default=1024, help='fit: decisions a step');ap.add_argument('--dropout', type=float, default=.2);ap.add_argument('--won-weight', type=float, default=.2);ap.add_argument('--policy-weight', type=float, default=1.);ap.add_argument('--train-share', type=float, default=1.)
    ap.add_argument('--teach-weight', type=float, default=1.);ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--rule', default=None, help='fit: use this rule/gap (e.g. ahead/0.03) instead of the best on the development deals')
    ap.add_argument('--workers', type=int, default=6);ap.add_argument('--evening-workers', type=int, default=3);ap.add_argument('--evening-first-cpu', type=int, default=0)
    ap.add_argument('--chunk', type=int, default=20);ap.add_argument('--need-state', action='store_true', help='backfill: also the decisions without the state row')
    args = ap.parse_args();sys.setrecursionlimit(20000)
    if args.command == 'fit':fit(args)
    else:backfill(args)


if __name__ == '__main__':
    main()
