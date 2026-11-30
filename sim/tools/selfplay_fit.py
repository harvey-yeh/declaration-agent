"""Self-play distillation: what the search found, trained into a network that plays with one inference (2026-11-23).

User, 2026-11-23: 「為何不用雙模型互打的方式自我訓練」, 「那目前目標就是把搜尋學到的東西練進一次推論的網路」.
Before this the teacher only scored options of games the main model played, and its turn ends were judged by the main
model's own value: the network could learn at most "the main model plus one turn", never what the main model does not
know.  Here the loop is the one of AlphaGo Zero, with the search we have:

  round k:  N_k + the teacher (every option played to the end of the turn in resampled worlds, turn ends scored by S_k)
            on both seats:  tactics.py play --agents tactic,tactic --record-rows --checkpoint N_k --tactic-model S_k
            -> rows/<seed>.npz: every decision of both seats, the searched ones with every option's lead
            this script:  N_{k+1} = N_k with
              * the option-scoring layers pushed, at the searched decisions, towards N_k's policy tilted by the teacher's
                leads (target ~ p * exp(lead / tau), floor: every option counts as at least that likely first -- the
                recipe of strat_tune --target prior), and held to N_k's policy at every other decision;
              * the critic pushed towards who won the self-play game (+1 / -1), held a little to N_k's value;
            S_{k+1}: N_{k+1}'s value calibrated to P(win) on the self-play games (the format of S-v2: head 'win' on 'value').
  check:    N_{k+1} alone (tactics.py play --agents model,model --checkpoint N_{k+1} --opponent-checkpoint <Hell>) on the
            fixed 400 deals, then on the fresh ones; the game would run it with one inference a decision.

Only the layers that do not feed the decision summary are trained (TRAIN below): the summary and the memory stay N_k's,
so N_{k+1} plays a whole seat alone without its memory drifting -- the copies v003-v007 of strat_tune drifted because
action_base / roles / card also encode the board's context token.
2026-11-24: on round 0 the teacher's moves had a median base logit margin of 11.6 below the first choice and the heads
moved it to ~3 -- 2-3% found, on the fitted deals too, with lr 1e-3 as well.  --layers all trains every layer; such a
network plays only with the base network carrying the seat's memory (tactics.py --agents copy: the main model plays the
seat, the new network decides the main decisions), the checkpoint names it (memory_network).  --margin: a hinge that
keeps the wanted move first (the teacher's where it changed one, else the base's): near ties of the base turned over.

Deals are split by seed: seed % 5 == 0 test (never fitted, never used to choose), == 1 development, the rest fitted.
Two-stage work only: nothing in the main run is read for writing.

  selfplay_fit.py fit --data RUN[,RUN..] --out N_next.pt [--base N_k.pt] [--tactic-out S_next.npz]
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kill_search as ks  # noqa: E402

TRAIN = ('query', 'key', 'value_projection', 'attended', 'action_norm', 'logit', 'logit_out', 'critic')
FOLDS = 5;TEST_FOLD = 0;DEV_FOLD = 1


def load_rows(dirs, note=print, keep_every=1):
    """Every finished self-play game of the runs: per decision (seed, seat, root, top, choice, z, value), its inputs, and
    per option (acts, lead, worlds).  keep_every K > 1: only the deals with (seed // 5) % K == 0 (a smaller probe that
    keeps the seed % 5 folds)."""
    import numpy as np
    parts = [];games = 0;skipped = 0
    for d in dirs:
        for p in sorted((Path(d) / 'rows').glob('*.npz')):
            if p.name.endswith('.tmp.npz'):continue
            if keep_every > 1 and p.stem.isdigit() and (int(p.stem) // FOLDS) % keep_every:continue
            try:z = dict(np.load(p))
            except Exception:skipped += 1;continue
            w = int(z['winner'])
            if w < 0:skipped += 1;continue  # no winner: nothing for the critic, and the game did not finish normally
            n = len(z['seat']);games += 1
            parts.append(dict(seed=np.full(n, int(z['seed'])), seat=z['seat'], root=z['root'], top=z['top'], choice=z['choice'], value=z['value'].astype(np.float32),
                              z=np.where(z['seat'] == w, 1., -1.).astype(np.float32), n=z['n'], st=z['st'], mh=z['mh'], mc=z['mc'], acts=z['acts'],
                              leads=z['leads'], lw=z['lw']))
    if not parts:raise SystemExit('no self-play rows yet')
    D = {k: np.concatenate([q[k] for q in parts]) for k in parts[0]}
    D['first'] = np.concatenate([[0], np.cumsum(D['n'])[:-1]]);D['fold'] = D['seed'] % FOLDS
    note(f'{games} games, {len(D["seat"]):,} decisions ({int(D["root"].sum()):,} searched), {len(D["acts"]):,} options; {skipped} files skipped'
         + (f' (every {keep_every}th group of 5 deals)' if keep_every > 1 else ''))
    return D


def calibrate(values, z):
    """P(win) = sigmoid(w * (v - mean) / std + b), fitted by Newton steps (the S-v2 format)."""
    import numpy as np
    m = float(values.mean());s = float(values.std() or 1.);x = (values - m) / s;y = (z > 0).astype(float);w = 1.;b = 0.
    for _ in range(50):
        p = 1 / (1 + np.exp(-(w * x + b)));g = np.array([((p - y) * x).sum(), (p - y).sum()]);h = p * (1 - p)
        H = np.array([[(h * x * x).sum(), (h * x).sum()], [(h * x).sum(), h.sum()]]) + 1e-6 * np.eye(2);step = np.linalg.solve(H, g);w -= step[0];b -= step[1]
        if abs(step).max() < 1e-8:break
    p = 1 / (1 + np.exp(-(w * x + b)));ll = float(-(y * np.log(p + 1e-9) + (1 - y) * np.log(1 - p + 1e-9)).mean())
    return dict(mean=m, std=s, w=float(w), b=float(b), logloss=ll)


def write_tactic(path, c):
    import numpy as np
    np.savez(path, heads=np.array(['win']), **{'win/kind': np.array('binary'), 'win/what': np.array('value'), 'win/mean': np.array([c['mean']]),
                                              'win/std': np.array([c['std']]), 'win/layers': np.array(1), 'win/w0': np.array([[c['w']]]), 'win/b0': np.array([c['b']])})


def auc(y, p):
    import numpy as np
    order = np.argsort(p);r = np.empty(len(p));r[order] = np.arange(1, len(p) + 1);pos = y > 0;n1 = pos.sum();n0 = len(y) - n1
    return float((r[pos].sum() - n1 * (n1 + 1) / 2) / max(1, n1 * n0))


def fit(args):
    import numpy as np, torch
    dirs = [d for d in args.data.split(',') if d];cfg = json.loads((Path(dirs[0]) / 'config.json').read_text(encoding='utf-8'))
    rules = cfg['rules'];os.environ['XUANZHAN_RULES_DIR'] = rules;sys.path[:0] = [rules, str(ks.SIM), str(ks.PROTO)]
    import engine  # noqa: F401  (the run's rules copy, before the live game's)
    from rl_duel.checkpoint import load, state_hash
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);t0 = time.time();base = Path(args.base or cfg['checkpoint'])
    D = load_rows(dirs, note=lambda s: print(s, flush=True), keep_every=args.keep_every);fold = D['fold']
    split = {'test': np.flatnonzero(fold == TEST_FOLD), 'dev': np.flatnonzero(fold == DEV_FOLD), 'train': np.flatnonzero((fold != TEST_FOLD) & (fold != DEV_FOLD))}
    dev = torch.device('cuda' if torch.cuda.is_available() and args.device == 'cuda' else 'cpu');torch.manual_seed(args.seed);rng = np.random.default_rng(args.seed)
    net, payload = load(base, strict_engine=False);net.to(dev);ref, _ = load(base, strict_engine=False);ref.to(dev).eval()
    for name, p in net.named_parameters():p.requires_grad = args.layers == 'all' or name.split('.')[0] in TRAIN
    trained = [p for p in net.parameters() if p.requires_grad];opti = torch.optim.AdamW(trained, lr=args.lr, weight_decay=0.)
    first = D['first'];cnt = D['n'];top = D['top'];root = D['root'].astype(bool)
    # --margin: the move to keep first at every decision with more than one option (the teacher's where it changed one,
    # else the base network's) and its rows
    want_row = first + np.where(root & (D['choice'] != top), D['choice'], top)
    multi = (cnt > 1).astype(np.float32);want_flag = np.zeros(len(D['acts']), dtype=bool);want_flag[want_row] = True
    lead = np.where(D['lw'] >= 2, np.clip(np.nan_to_num(D['leads'], nan=0.), -1., 1.), 0.).astype(np.float32)
    changed = root & (D['choice'] != top);changed_row = np.zeros(len(D['acts']), dtype=np.float32)  # the teacher's own changes, and the row of the move it played
    changed_row[(first + D['choice'])[changed]] = 1.
    tt = lambda x, kind=torch.float32: torch.as_tensor(np.asarray(x), dtype=kind, device=dev)

    def run(model, ds):
        rows = np.concatenate([np.arange(first[d], first[d] + cnt[d]) for d in ds]);sizes = cnt[ds];owner = np.repeat(np.arange(len(ds)), sizes)
        start = np.concatenate([[0], np.cumsum(sizes)[:-1]]);own = tt(owner, torch.long);top_row = tt((start + top[ds])[owner], torch.long)
        o = model(tt(D['st'][ds]), tt(D['acts'][rows]), own, counts=np.asarray(sizes), memory=(tt(D['mh'][ds]), tt(D['mc'][ds])))
        logits = o[0].float();x = (logits - logits[top_row]).clamp(-30., 30.);s = torch.zeros(len(ds), device=dev).index_add_(0, own, torch.exp(x))
        return x - torch.log(s[own]), o[1].float(), own, rows, start, top_row

    def objective(logq, log0, own, rows, top_row, ds):
        """Per decision: KL(target || network).
        prior:  at searched decisions the reference policy tilted by the leads (p * exp(lead / tau) after the floor); with
                tau .05 and floor .05 a lead must be about tau * ln(p_top / floor) ~ 0.15 before the target's first choice
                turns over, while the teacher changes a move from 0.03 (z >= 2) -- most of its changes never reach the argmax.
        change: where the teacher played another move than the reference's (it was sure: lead >= 0.03 and 2 standard
                errors), `change_mass` of the target on that move and the rest as the reference policy; the reference policy
                everywhere else.
        Decisions that were not searched: the reference policy as it is."""
        n = len(ds);r = tt(root[ds].astype(np.float32))[own]
        if args.target == 'change':
            hit = tt(changed_row[rows]);ch = tt(changed[ds].astype(np.float32))[own]
            t = torch.exp(log0) * (1 - args.change_mass * ch) + args.change_mass * hit;logt = torch.log(t.clamp(min=1e-12))
        else:
            y = (log0.clamp(min=math.log(args.floor)) if args.floor > 0 else log0) + r * tt(lead[rows]) / args.tau
            y = (y - y[top_row]).clamp(-30., 30.);s = torch.zeros(n, device=dev).index_add_(0, own, torch.exp(y));logt = y - torch.log(s[own])
            logt = torch.where(r > 0, logt, log0)
        kl = torch.zeros(n, device=dev).index_add_(0, own, torch.exp(logt) * (logt - logq))
        if args.change_weight != 1.:kl = kl * (1. + (args.change_weight - 1.) * tt(changed[ds].astype(np.float32)))
        if args.margin > 0:
            # hinge: the wanted move's log-probability at least `margin` above every other option's (the agent plays the
            # first choice; the KL alone lets near ties of the base network turn over either way)
            wf = tt(want_flag[rows], torch.bool);other = torch.full((n,), -1e4, device=dev).scatter_reduce(0, own, logq.masked_fill(wf, -1e4), 'amax')
            wanted = torch.zeros(n, device=dev).index_add_(0, own, torch.where(wf, logq, torch.zeros_like(logq)))
            kl = kl + args.margin_weight * tt(multi[ds]) * torch.relu(args.margin - (wanted - other))
        return kl, logt

    def measure(ds):
        net.eval();tot = dict(pol=0., pol_ref=0., val=0., val_ref=0.);choice = np.zeros(len(D['seat']), dtype=np.int64);v = np.zeros(len(D['seat']), dtype=np.float32)
        want = np.zeros(len(D['seat']), dtype=np.int64)
        with torch.no_grad():
            for i in range(0, len(ds), 512):
                part = ds[i:i + 512];logq, val, own, rows, start, top_row = run(net, part);log0, val0 = run(ref, part)[:2]
                o, logt = objective(logq, log0, own, rows, top_row, part);o0, _ = objective(log0, log0, own, rows, top_row, part)
                zz = tt(D['z'][part]);tot['pol'] += float(o.sum());tot['pol_ref'] += float(o0.sum())
                tot['val'] += float(((val - zz) ** 2).sum());tot['val_ref'] += float(((val0 - zz) ** 2).sum())
                q = logq.cpu().numpy();t_ = logt.cpu().numpy();v[part] = val.cpu().numpy()
                for j, d in enumerate(part):
                    choice[d] = int(np.argmax(q[start[j]:start[j] + cnt[d]]));want[d] = int(np.argmax(t_[start[j]:start[j] + cnt[d]]))
        n = max(1, len(ds));ds_root = ds[root[ds]]
        changed = ds_root[D['choice'][ds_root] != top[ds_root]];kept = ds_root[D['choice'][ds_root] == top[ds_root]];tilt = ds_root[want[ds_root] != top[ds_root]]
        others = ds[~root[ds]]
        return dict(policy=tot['pol'] / n, policy_ref=tot['pol_ref'] / n, value_mse=tot['val'] / n, value_mse_ref=tot['val_ref'] / n,
                    value_auc=auc(D['z'][ds], v[ds]), value_auc_ref=auc(D['z'][ds], D['value'][ds]),
                    teacher_changes=int(len(changed)), found=int((choice[changed] == D['choice'][changed]).sum()),
                    target_turns=int(len(tilt)), target_found=int((choice[tilt] == want[tilt]).sum()),
                    kept=int(len(kept)), moved_off=int((choice[kept] != top[kept]).sum()),
                    other_decisions=int(len(others)), other_moved=int((choice[others] != top[others]).sum()), values=v)
    history = [];best = None;bad = 0
    for epoch in range(1, args.epochs + 1):
        net.train();order = rng.permutation(split['train']);total = 0.;tv = 0.
        for i in range(0, len(order), args.batch):
            part = order[i:i + args.batch];opti.zero_grad();logq, val, own, rows, start, top_row = run(net, part)
            with torch.no_grad():log0, val0 = run(ref, part)[:2]
            o, _ = objective(logq, log0, own, rows, top_row, part);zz = tt(D['z'][part])
            vloss = ((val - zz) ** 2).mean() + args.value_keep * ((val - val0) ** 2).mean()
            loss = o.mean() + args.value_weight * vloss;loss.backward();torch.nn.utils.clip_grad_norm_(trained, 1.);opti.step()
            total += float(o.sum());tv += float(((val - zz) ** 2).sum())
            if args.progress and (i // args.batch + 1) % args.progress == 0:
                print(json.dumps(dict(epoch=epoch, batches=i // args.batch + 1, of=-(-len(order) // args.batch), seconds=round(time.time() - t0))), flush=True)
        m = measure(split['dev']);score = m['policy'] + args.value_weight * m['value_mse']
        history.append(dict(epoch=epoch, train_policy=round(total / max(1, len(order)), 5), train_value=round(tv / max(1, len(order)), 4),
                            **{k: (round(x, 5) if isinstance(x, float) else x) for k, x in m.items() if k != 'values'}))
        print(json.dumps(history[-1]), flush=True)
        if best is None or score < best[0] - 1e-6:best = (score, epoch, {k: x.detach().clone() for k, x in net.state_dict().items()});bad = 0
        else:
            bad += 1
            if bad >= args.patience:break
    net.load_state_dict(best[2]);res = {name: measure(split[name]) for name in ('dev', 'test')}
    res['fitted_third'] = measure(split['train'][D['seed'][split['train']] % 3 == 0])  # how much of the fitted deals it learned (capacity)
    # S_{k+1}: the new value as P(win), fitted on the fitted and development deals (not the test deals)
    fitted = np.concatenate([split['train'], split['dev']]);allv = measure(fitted)['values'];c = calibrate(allv[fitted], D['z'][fitted])
    tactic_out = Path(args.tactic_out or out.with_suffix('.tactic.npz'));write_tactic(tactic_out, c)
    state = {k: x.detach().cpu() for k, x in net.state_dict().items()}
    new = dict(payload, model=state, optimizer=None, weight_hash=state_hash(state))
    if args.layers == 'all':new['memory_network'] = str(payload.get('memory_network') or base)  # the summary moved: the seat's memory must be carried by this network
    tmp = out.with_suffix('.tmp');torch.save(new, tmp);tmp.replace(out)
    load(out, strict_engine=False)  # it must load as any checkpoint does
    clean = lambda m: {k: (round(x, 5) if isinstance(x, float) else x) for k, x in m.items() if k != 'values'}
    report = dict(created=time.strftime('%Y-%m-%d %H:%M:%S'), kind='self-play distillation', base=str(base), data=dirs,
                  trained_layers=list(TRAIN) if args.layers == 'heads' else 'all', memory_network=new.get('memory_network'),
                  margin=args.margin, margin_weight=args.margin_weight, change_weight=args.change_weight, fitted_third=clean(res['fitted_third']),
                  trained_parameters=int(sum(p.numel() for p in trained)), games=int(len(np.unique(D['seed']))), decisions=int(len(D['seat'])), searched=int(root.sum()),
                  split={name: dict(deals=int(len(np.unique(D['seed'][idx]))), decisions=int(len(idx))) for name, idx in split.items()},
                  epochs=best[1], lr=args.lr, target=args.target, change_mass=args.change_mass, tau=args.tau, floor=args.floor, value_weight=args.value_weight, value_keep=args.value_keep,
                  tactic=str(tactic_out), calibration=c, dev=clean(res['dev']), test=clean(res['test']), history=history, seconds=round(time.time() - t0, 1),
                  note='policy: KL of the target to the network per decision (policy_ref: the base network\'s); teacher_changes / found: searched decisions where '
                       'the teacher played another move than the base network, and how many of those the network now picks; target_turns / target_found: '
                       'where the tilted target puts another option first; moved_off: searched decisions the teacher kept where the network now moves off; '
                       'other_moved: not searched decisions where the network now moves off (should stay near 0); value_*: against who won the game.')
    out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(games=report['games'], decisions=report['decisions'], epochs=report['epochs'], dev=report['dev'], test=report['test'], calibration=c,
                          seconds=report['seconds']), ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('fit',))
    ap.add_argument('--data', required=True, help='self-play run folders (tactics.py play --record-rows), comma separated');ap.add_argument('--out', required=True)
    ap.add_argument('--base', default=None, help='the network that is trained on (default: the one the first run played with)')
    ap.add_argument('--tactic-out', default=None, help='where S_{k+1} goes (default: next to --out, .tactic.npz)')
    ap.add_argument('--device', default='cuda');ap.add_argument('--lr', type=float, default=1e-4);ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--epochs', type=int, default=20);ap.add_argument('--patience', type=int, default=3);ap.add_argument('--batch', type=int, default=256)
    ap.add_argument('--target', choices=('change', 'prior'), default='change', help='change: the teacher\'s own changes as the target (see objective); prior: the tilted policy')
    ap.add_argument('--change-mass', type=float, default=.9, help='--target change: the share of the target on the move the teacher changed to')
    ap.add_argument('--tau', type=float, default=.05, help='--target prior: a lead of this much multiplies an option\'s probability by e');ap.add_argument('--floor', type=float, default=.05)
    ap.add_argument('--value-weight', type=float, default=.5, help='weight of the critic\'s loss against the policy\'s')
    ap.add_argument('--value-keep', type=float, default=.25, help='the critic is also held this much to the base network\'s value (few games a round)')
    ap.add_argument('--layers', choices=('heads', 'all'), default='heads',
                    help='heads: only the layers after the decision summary (TRAIN); all: every layer -- the summary moves, so the new network '
                         'can only play with the base network carrying its memory (the checkpoint names it: memory_network)')
    ap.add_argument('--change-weight', type=float, default=1., help='the objective at the teacher\'s changes counts this many times')
    ap.add_argument('--margin', type=float, default=0., help='> 0: hinge, the wanted move\'s log-probability this much above every other option\'s')
    ap.add_argument('--margin-weight', type=float, default=1.)
    ap.add_argument('--keep-every', type=int, default=1, help='> 1: only every K-th group of 5 deals (a smaller probe; the folds stay)')
    ap.add_argument('--progress', type=int, default=0, help='> 0: a progress line every this many batches')
    fit(ap.parse_args())


if __name__ == '__main__':
    main()
