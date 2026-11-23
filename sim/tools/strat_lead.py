"""The strategy model as a lead predictor (2026-11-22).

What looking ahead measures is real: the rule applied to four of the eight worlds picks moves whose lead comes back at
75% on the other four (91% are still ahead), and one option's lead on the two halves correlates 0.77 -- the 8-world lead
is about 0.93 of the true one (analysis/teacher_halves.py).  So the lead is a property of the decision, and a network
can be asked for it directly instead of for the teacher's pick (which taught hedging) or a tilted policy (which hides the
lead behind the main model's own probability, 0.0000 at the median for the move the teacher takes).

A copy of the main network reads the decision as the main model did (state row, option rows, the seat's memory) and a new
head on the activations its policy head scores gives each option a number; the number minus that of the main model's move
is the predicted lead.  It is fitted to the teacher's lead of every option (paired over the worlds both were played in),
clipped to [--lo, --hi]: how bad a bad option is does not matter.  It plays beside the main model: at a main decision the
option with the best predicted lead replaces the main model's move when the lead is at least `gap` (chosen on the
development deals by what looking ahead says the changes gain there).

Deals are split by seed as everywhere: seed % 5 == 0 test (never fitted on, never used to choose), 1 development.

  strat_lead.py fit --data DIR[,DIR..] --fill DIR[,..] --out FILE.pt [--train none|policy|all] [--train-share 0.5]
Two-stage work only: trains nothing in the main run (the base checkpoint is read, never written).
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strat_tune as ST  # noqa: E402
SN = ST.SN;T = SN.T;ks = SN.ks

GAPS = (.005, .01, .015, .02, .03, .05, .08, .12)  # not 0: an option that looks exactly like the main model's move (a second copy of a card) predicts exactly 0


def fit(args):
    import numpy as np, torch
    cfg = json.loads((Path(args.config) / 'config.json').read_text(encoding='utf-8'))
    rules = cfg['rules'];os.environ['XUANZHAN_RULES_DIR'] = rules;sys.path[:0] = [rules, str(ks.SIM), str(ks.PROTO)]
    import engine  # noqa: F401  (the run's rules copy, before the live game's)
    from rl_duel.checkpoint import load, state_hash
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);t0 = time.time();base = Path(args.base or cfg['checkpoint'])
    D = ST.load_data([d for d in args.data.split(',') if d], [d for d in (args.fill or '').split(',') if d], args.tactic_model, args.cache or out.parent / 'cache')
    fold = D['fold'];dec = {name: np.flatnonzero(m) for name, m in (('test', fold == SN.TEST_FOLD), ('dev', fold == SN.DEV_FOLD), ('train', (fold != SN.TEST_FOLD) & (fold != SN.DEV_FOLD)))}
    rng = np.random.default_rng(args.seed)
    if args.train_share < 1.:  # a learning curve: fewer deals to fit on, the same development and test deals
        seeds = np.unique(D['seed'][dec['train']]);keep = set(rng.permutation(seeds)[:max(1, int(len(seeds) * args.train_share))].tolist())
        dec['train'] = np.array([d for d in dec['train'] if int(D['seed'][d]) in keep])
    dev = torch.device('cuda' if torch.cuda.is_available() and args.device == 'cuda' else 'cpu');torch.manual_seed(args.seed)
    net, payload = load(base, strict_engine=False);net.to(dev)
    if args.init:
        old = torch.load(args.init, map_location='cpu', weights_only=False);net.load_state_dict(old['model'])
    head = torch.nn.Sequential(torch.nn.Linear(net.width, args.hidden), torch.nn.GELU(), torch.nn.Linear(args.hidden, 1)).to(dev) if args.hidden else torch.nn.Linear(net.width, 1).to(dev)
    if args.init:head.load_state_dict(old['lead_head'])
    else:
        last = head[-1] if args.hidden else head;torch.nn.init.zeros_(last.weight);torch.nn.init.zeros_(last.bias)
    for name, p in net.named_parameters():p.requires_grad = args.train == 'all' or (args.train == 'policy' and name.split('.')[0] in ST.POLICY_LAYERS)
    body = [p for p in net.parameters() if p.requires_grad];trained = body + list(head.parameters())
    opti = torch.optim.AdamW([dict(params=body, lr=args.lr), dict(params=list(head.parameters()), lr=args.head_lr)], weight_decay=args.weight_decay)
    box = [];net.logit.register_forward_hook(lambda module, inputs, output: box.append(output))
    first = D['first'];cnt = D['n'];top = D['top'];lead = D['lead'];target = np.clip(np.nan_to_num(lead, nan=0.), args.lo, args.hi).astype(np.float32)
    valid = (~np.isnan(lead)).astype(np.float32)
    for d in range(len(cnt)):valid[first[d] + top[d]] = 0.  # the main model's own move is the zero point
    def run(ds):
        """Decisions ds through the copy: the predicted lead of each option over the main model's move; the batch's rows."""
        rows = np.concatenate([np.arange(first[d], first[d] + cnt[d]) for d in ds]);sizes = cnt[ds];owner = np.repeat(np.arange(len(ds)), sizes)
        start = np.concatenate([[0], np.cumsum(sizes)[:-1]]);tt = lambda x, kind=torch.float32: torch.as_tensor(np.asarray(x), dtype=kind, device=dev)
        own = tt(owner, torch.long);top_row = tt((start + top[ds])[owner], torch.long);box.clear()
        net(tt(D['state'][ds]), tt(D['acts'][rows]), own, counts=np.asarray(sizes), memory=(tt(D['mh'][ds]), tt(D['mc'][ds])))
        score = head(torch.nn.functional.gelu(box[0]).float()).squeeze(-1)
        return score - score[top_row], rows, tt(target[rows]), tt(valid[rows])
    def loss_of(pred, tgt, ok):
        return (torch.nn.functional.huber_loss(pred, tgt, reduction='none', delta=args.delta) * ok).sum() / ok.sum().clamp(min=1.)
    def measure(ds):
        net.eval();head.eval();pred = np.full(len(lead), -9., dtype=np.float32);total = 0.;n = 0.
        with torch.no_grad():
            for i in range(0, len(ds), 512):
                p, rows, tgt, ok = run(ds[i:i + 512]);pred[rows] = p.cpu().numpy();total += float((torch.nn.functional.huber_loss(p, tgt, reduction='none', delta=args.delta) * ok).sum());n += float(ok.sum())
        return total / max(1., n), pred
    def describe(ds, pred):
        """How well the predicted lead follows the teacher's on decisions ds, and what each gap would change."""
        rows = np.concatenate([np.arange(first[d], first[d] + cnt[d]) for d in ds]);ok = valid[rows] > 0;x = pred[rows][ok];y = lead[rows][ok];near = np.abs(y) < .1
        best_p = [];best_t = []
        for d in ds:
            a = int(first[d]);k = int(cnt[d]);m = valid[a:a + k] > 0
            if m.any():best_p.append(float(np.where(m, pred[a:a + k], -9.).max()));best_t.append(float(np.where(m, lead[a:a + k], -9.).max()))
        corr = lambda u, v: round(float(np.corrcoef(u, v)[0, 1]), 4) if len(u) > 2 and np.std(u) > 0 and np.std(v) > 0 else None
        gates = [dict(gap=g, **SN.pick_eval(D, ds, pred, g)) for g in GAPS];teacher = SN.pick_eval(D, ds, None, 0., choice=D['live'])
        return dict(follows=dict(all_options=corr(x, np.clip(y, args.lo, args.hi)), near_options=corr(x[near], y[near]), best_option=corr(np.array(best_p), np.array(best_t))),
                    gates=gates, looking_ahead=teacher)
    best = None;bad = 0;history = [];floor = measure(dec['dev'])[0]
    print(json.dumps(dict(train_decisions=int(len(dec['train'])), dev_loss_before=round(floor, 6))), flush=True)
    for epoch in range(1, args.epochs + 1):
        net.train(args.train != 'none');head.train();order = rng.permutation(dec['train']);total = 0.;steps = 0
        for i in range(0, len(order), args.batch):
            opti.zero_grad();p, _, tgt, ok = run(order[i:i + args.batch]);loss = loss_of(p, tgt, ok);loss.backward();torch.nn.utils.clip_grad_norm_(trained, 1.);opti.step()
            total += float(loss);steps += 1
        a, pred = measure(dec['dev']);info = describe(dec['dev'], pred);g = max(info['gates'], key=lambda q: q['ahead_gain'])
        history.append(dict(epoch=epoch, train=round(total / max(1, steps), 6), dev=round(a, 6), follows=info['follows'], best_gap=g['gap'], switched=g['switched_all'],
                            gain_share=round(g['ahead_gain'] / max(1e-9, info['looking_ahead']['ahead_gain']), 4)))
        print(json.dumps(history[-1]), flush=True)
        if best is None or a < best[0] - 1e-7:
            best = (a, epoch, {k: v.detach().clone() for k, v in net.state_dict().items()}, {k: v.detach().clone() for k, v in head.state_dict().items()});bad = 0
        else:
            bad += 1
            if bad >= args.patience:break
    net.load_state_dict(best[2]);head.load_state_dict(best[3]);res = {}
    for name in ('dev', 'test'):
        a, pred = measure(dec[name]);res[name] = dict(loss=round(a, 6), **describe(dec[name], pred))
    rows = [g for g in res['dev']['gates'] if g['switched_all'] >= 20];chosen = max(rows, key=lambda g: g['ahead_gain']) if rows else None
    gap = chosen['gap'] if chosen else None;usable = bool(chosen and chosen['ahead_gain'] > 0)
    pick = lambda name: next((g for g in res[name]['gates'] if g['gap'] == gap), None)
    for name in ('dev', 'test'):  # the fields two_stage_loop.py reads of a version (as strat_tune.py writes them)
        g = pick(name) or SN.pick_eval(D, dec[name], None, 0., choice=top);hits = round(g['same_as_looking_ahead'] * g['switched_all'])
        res[name].update(picks={k: v for k, v in g.items() if k != 'gap'}, found=int(hits), found_share=round(hits / max(1, res[name]['looking_ahead']['switched_all']), 4), teacher_pick_loss=None)
    state = {k: v.detach().cpu() for k, v in net.state_dict().items()}
    new = dict(payload, model=state, optimizer=None, weight_hash=state_hash(state), lead_head={k: v.detach().cpu() for k, v in head.state_dict().items()}, lead_hidden=args.hidden)
    tmp = out.with_suffix('.tmp');torch.save(new, tmp);tmp.replace(out);load(out, strict_engine=False)
    share = lambda name: round(pick(name)['ahead_gain'] / max(1e-9, res[name]['looking_ahead']['ahead_gain']), 4) if gap is not None else 0.
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), kind='lead predictor on a copy of the main network', base=str(base), train=args.train, hidden=args.hidden,
                  trained_parameters=int(sum(p.numel() for p in trained)), data=args.data, deals=int(len(np.unique(D['seed']))), decisions=int(len(cnt)), options=int(len(lead)),
                  split={name: dict(deals=int(len(np.unique(D['seed'][idx]))), decisions=int(len(idx)), whole=int(D['whole'][idx].sum())) for name, idx in dec.items()},
                  train_share=args.train_share, epochs=best[1], lr=args.lr, head_lr=args.head_lr, weight_decay=args.weight_decay, lo=args.lo, hi=args.hi, delta=args.delta, init=args.init,
                  rule='lead', gap=gap, usable=usable, gain_share=dict(dev=share('dev'), test=share('test')), dev=res['dev'], test=res['test'], history=history,
                  plays='beside the main model: asked at main decisions only (tactics.py --agents copy)', seconds=round(time.time() - t0, 1),
                  note='follows: correlation of the predicted lead with the teacher\'s (all options that are not the main model\'s move; those within 0.1 of it; the best one of '
                       'each decision).  gates: the option with the best predicted lead replaces the main model\'s move when the lead is at least gap -- ahead_gain is what '
                       'looking ahead says that gains per decision, gain_share the same as a share of what the teacher\'s own picks gain; switched / switched_pick / '
                       'switched_model: whole games on the decisions that have them.  test: seed % 5 == 0, never fitted on and never used to choose.')
    out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    brief = lambda name: dict(follows=res[name]['follows'], gate=pick(name), gain_share=share(name))
    print(json.dumps(dict(deals=report['deals'], decisions=report['decisions'], epochs=report['epochs'], gap=gap, usable=usable, dev=brief('dev'), test=brief('test'), seconds=report['seconds']), ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('fit',))
    ap.add_argument('--data', required=True);ap.add_argument('--out', required=True);ap.add_argument('--fill', default='');ap.add_argument('--cache', default=None)
    ap.add_argument('--config', default=None, help='a run folder whose config.json names the rules copy and the base checkpoint (default: the first --data folder)')
    ap.add_argument('--base', default=None);ap.add_argument('--tactic-model', default=str(SN.DEFAULT_TACTIC));ap.add_argument('--train', choices=('none', 'policy', 'all'), default='all')
    ap.add_argument('--device', default='cuda');ap.add_argument('--lr', type=float, default=1e-4);ap.add_argument('--head-lr', type=float, default=1e-3);ap.add_argument('--weight-decay', type=float, default=.01)
    ap.add_argument('--hidden', type=int, default=128, help='width of the new head\'s hidden layer (0: one linear layer)')
    ap.add_argument('--lo', type=float, default=-.2, help='leads are clipped to [lo, hi] as targets');ap.add_argument('--hi', type=float, default=.5);ap.add_argument('--delta', type=float, default=.05)
    ap.add_argument('--epochs', type=int, default=20);ap.add_argument('--patience', type=int, default=3);ap.add_argument('--batch', type=int, default=256);ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--train-share', type=float, default=1., help='fit on this share of the training deals (a learning curve)');ap.add_argument('--init', default=None, help='start from this earlier version')
    args = ap.parse_args()
    if not args.config:args.config = args.data.split(',')[0]
    fit(args)


if __name__ == '__main__':
    main()
