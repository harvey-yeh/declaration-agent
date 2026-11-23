"""The two-model training loop (2026-11-22).

User: 「目前都以雙模型訓練為主要，可以參考主模型訓練方式，有固定驗證看結果」.  Like the main run: data keeps coming in
(tactics.py explore, started separately), and every --step new deals a new version of the strategy network is fitted
(strat_net.py fit) and goes through the same fixed validation:
  1. offline, on the fixed test deals (seed % 5 == 0, never fitted on): where the network leaves the main model's move,
     does its move win the whole game more often than the main model's;
  2. real games against the shipped Hell on the same fixed deals every time (--val-seeds, a paired comparison with Hell
     against Hell and with the main model alone against Hell on those deals).  No playing out in these games: the
     candidate is the main model plus one inference of the strategy network a decision, as it would run in the game.
Every version adds one row to OUT/history.jsonl (the report reads it).  OUT/stop.request stops the loop (and the
validation games it is waiting for); it resumes from OUT/state.json.  Trains nothing in the main run.

The fixed deals are reused for every version, so they show the trend; a version that is to go into the game still needs
a last check on new deals.
"""
import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
PY = sys.executable
KINDS = {'copy': 'copy of the main network', 'lead': 'lead predictor on a copy of the main network'}  # the 'kind' a version's report carries


def note(out, text):
    with open(out / 'loop.log', 'a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}\n')


def lines(path):
    n = 0
    if not Path(path).exists():return 0  # a run that has not finished a deal yet
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(1 << 24)
            if not chunk:return n
            n += chunk.count(b'\n')


def games(folder):
    out = {};path = Path(folder) / 'games.jsonl'
    if not path.exists():return out
    raw = path.read_bytes();raw = raw[:raw.rfind(b'\n') + 1]
    for line in raw.splitlines():
        try:g = json.loads(line)
        except ValueError:continue
        if g.get('status') == 'done' and g.get('winner') is not None:out[g['seed']] = g
    return out


def sign_p(b, c):
    k = b + c
    return 1. if not k else min(1., 2 * sum(math.comb(k, i) for i in range(min(b, c) + 1)) / 2 ** k)


def paired(a, b, seeds):
    both = sum(a[s]['won'] and b[s]['won'] for s in seeds);gain = sum(a[s]['won'] and not b[s]['won'] for s in seeds)
    harm = sum(b[s]['won'] and not a[s]['won'] for s in seeds);n = len(seeds)
    return dict(paired=n, wins=both + gain, rate=round((both + gain) / max(1, n), 4), reference_wins=both + harm, reference_rate=round((both + harm) / max(1, n), 4),
                only_candidate=gain, only_reference=harm, p=round(sign_p(gain, harm), 5))


def verdict(folder, refs):
    """The version's fixed games against each reference run, all deals and by seat (focus 1 = second mover = Hell's seat)."""
    a = games(folder);out = dict(games=len(a))
    for name, ref in refs.items():
        b = games(ref);seeds = sorted(set(a) & set(b));row = paired(a, b, seeds)
        row['first_mover'] = paired(a, b, [s for s in seeds if a[s]['focus'] == 0]);row['second_mover'] = paired(a, b, [s for s in seeds if a[s]['focus'] == 1])
        out[name] = row
    ds = [d for g in a.values() for d in g['decisions'].get(str(g['focus'])) or []]
    out['changed_per_game'] = round(sum(bool(d.get('changed')) for d in ds) / max(1, len(a)), 2);out['changed_share'] = round(sum(bool(d.get('changed')) for d in ds) / max(1, len(ds)), 4)
    out['minutes_per_game'] = round(sum(g['seconds'] for g in a.values()) / 60 / max(1, len(a)), 2)
    return out


def run(out, cmd, log, stop_dirs=()):
    """A step of the loop as its own process; OUT/stop.request is passed on to the folders in stop_dirs."""
    with open(log, 'ab') as f:
        p = subprocess.Popen(cmd, cwd=str(TOOLS.parent), stdout=f, stderr=subprocess.STDOUT)
        while p.poll() is None:
            time.sleep(15)
            if (out / 'stop.request').exists():
                for d in stop_dirs:
                    Path(d).mkdir(parents=True, exist_ok=True);(Path(d) / 'stop.request').touch()
                if not stop_dirs:p.terminate()
    return p.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True);ap.add_argument('--data', required=True, help='explore runs, comma separated');ap.add_argument('--fill', default='')
    ap.add_argument('--step', type=int, default=300, help='new deals between two versions');ap.add_argument('--val-seeds', default='7800001-7800400')
    ap.add_argument('--hell', required=True, help='the shipped Hell checkpoint');ap.add_argument('--ref-hell', required=True, help='Hell against Hell on the fixed deals')
    ap.add_argument('--ref-main', required=True, help='the main model alone against Hell on the fixed deals')
    ap.add_argument('--val-workers', type=int, default=4);ap.add_argument('--val-evening-workers', type=int, default=3);ap.add_argument('--val-evening-first-cpu', type=int, default=7)
    ap.add_argument('--kind', choices=('copy', 'lead', 'net'), default='copy', help='copy: a copy of the main network trained on the teacher\'s picks (strat_tune.py); lead: a copy that '
                    'predicts each option\'s lead (strat_lead.py); net: the small network beside it (strat_net.py)')
    ap.add_argument('--patience', type=int, default=3, help='copy / lead: passes without a better development loss before a version stops')
    ap.add_argument('--epochs', type=int, default=12, help='copy: passes over the data for one version');ap.add_argument('--poll', type=int, default=300);ap.add_argument('--once', action='store_true', help='one version now, then stop')
    ap.add_argument('--fit-args', default='', help='copy: more arguments for strat_tune.py fit, in one string (e.g. "--target prior --tau 0.05 --keep 0")')
    ap.add_argument('--series-from', type=int, default=0, help='copy: a version goes on from the last one only from this version number on (a new way of training starts from the main model)')
    ap.add_argument('--fresh', action='store_true', help='copy: every version is trained from the main model again, never from the last version')
    ap.add_argument('--val-gpu-workers', type=int, default=-1, help='workers of the fixed games that use the graphics card (default: all of them; 0 while the card is taken)')
    args = ap.parse_args()
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);(out / 'versions').mkdir(exist_ok=True)
    state_path = out / 'state.json';state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else dict(version=0, lines=0, phase='idle')
    data = [Path(d) for d in args.data.split(',') if d];refs = {'hell': args.ref_hell, 'main': args.ref_main}
    (out / 'config.json').write_text(json.dumps(dict(vars(args), updated=time.strftime('%Y-%m-%d %H:%M:%S')), ensure_ascii=False, indent=1), encoding='utf-8')
    def save(**kw):
        state.update(kw, updated=time.strftime('%Y-%m-%d %H:%M:%S'));state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8')
    note(out, f'loop started: version {state["version"]}, a new one every {args.step} deals')
    while not (out / 'stop.request').exists():
        n = sum(lines(d / 'games.jsonl') for d in data)
        if state.get('phase') not in ('fit', 'validate') and n - state['lines'] < args.step and state['version'] > 0:
            save(phase='waiting', lines_now=n, next_at=state['lines'] + args.step);time.sleep(args.poll);continue
        if state.get('phase') != 'validate':  # a new version (an interrupted fit starts again)
            v = state['version'] + 1 if state.get('phase') != 'fit' else state['fitting'];name = f'v{v:03d}';model = out / 'versions' / f'{name}.pt'
            save(phase='fit', fitting=v, lines_now=n);note(out, f'{name}: fitting on {n} deals')
            tool = {'copy': 'strat_tune.py', 'lead': 'strat_lead.py'}.get(args.kind, 'strat_net.py');extra = []
            if args.kind in ('copy', 'lead'):  # like the main run, one network keeps training: each version starts from the last one
                extra = ['--epochs', str(args.epochs), '--patience', str(args.patience)] + args.fit_args.split();prev = out / 'versions' / f'v{v - 1:03d}.pt';pj = prev.with_suffix('.json')
                # ... of the same series: a version trained another way (--series-from, e.g. v003-v007 on the teacher's bare pick) is not carried on
                if (not args.fresh and v - 1 >= args.series_from and prev.exists() and pj.exists()
                        and json.loads(pj.read_text(encoding='utf-8')).get('kind') == KINDS[args.kind]):extra += ['--init', str(prev)]
            code = run(out, [PY, '-X', 'utf8', str(TOOLS / tool), 'fit', '--data', args.data, '--fill', args.fill, '--out', str(model), '--cache', str(out / 'cache')] + extra, out / 'fit.log')
            if code != 0 or not model.exists():
                note(out, f'{name}: fit failed (exit {code}), see fit.log');save(phase='failed', problem=f'fit exit {code}');return 1
            save(phase='validate', version=v, lines=n, validating=name)
        name = state['validating'];model = out / 'versions' / f'{name}.pt';folder = out / f'{name}-hell';rep = json.loads(model.with_suffix('.json').read_text(encoding='utf-8'))
        lead = rep.get('kind') == KINDS['lead'];copy = lead or rep.get('kind') == KINDS['copy']  # both are copies of the main network that play beside it
        test = rep['test']['picks'] if copy else rep['test'];ahead = rep['test']['looking_ahead'] if copy else rep['test_looking_ahead']
        found = dict(dev=rep['dev']['found_share'], test=rep['test']['found_share'], loss=rep['test']['teacher_pick_loss']) if copy else None
        note(out, f'{name}: fitted ({rep["deals"]} deals, {rep["decisions"]} decisions); offline test: '
                  + (f'finds {found["test"]:.1%} of the teacher\'s changes, ' if copy else f'follows the teacher {(rep.get("lead_follows_teacher") or {}).get("test")}, ')
                  + f'changes {test["switched_all"]} moves ({test["switched"]} with whole games: its move wins {test["switched_pick"]:.1%} / the model\'s {test["switched_model"]:.1%}, z {test["z"]})')
        # a copy trained since 2026-11-22 14:00 plays beside the main model: the main model plays the seat, the copy is asked at
        # main decisions only and its move counts when it is `gap` surer of it (rep['plays']); v003-v007 played the seat alone
        beside = bool(copy and rep.get('plays'))
        base = dict(version=name, kind='lead' if lead else 'copy' if copy else 'net', at=time.strftime('%Y-%m-%d %H:%M:%S'), deals=rep['deals'], decisions=rep['decisions'], fitted_deals=rep['split']['train']['deals'],
                    rule=rep['rule'], gap=rep['gap'], follows=rep.get('lead_follows_teacher'), found=found, offline=test, offline_looking_ahead=ahead)
        if copy:base.update(plays='beside' if beside else 'alone', target='lead' if lead else rep.get('target') or 'pick', train=rep.get('train'), usable=rep.get('usable'), epochs=rep.get('epochs'))
        if lead:base.update(lead_follows=dict(dev=rep['dev']['follows'], test=rep['test']['follows']))  # correlation of the predicted lead with the teacher's
        if found and ahead.get('ahead_gain'):found['value'] = round(test['ahead_gain'] / ahead['ahead_gain'], 4)  # the share of the teacher's own gain its changes hold
        same = beside and not rep['dev']['picks']['switched_all'] and not test['switched_all']  # no change at all: it is the main model
        if (rep.get('usable') is False and not copy) or same:  # it never leaves the main model's move: the fixed games would be the main model's own
            with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:f.write(json.dumps(dict(base, fixed=None, skipped='no usable rule on the development deals'), ensure_ascii=False) + '\n')
            note(out, f'{name}: no rule gains on the development deals -- it would play as the main model; no fixed games');save(phase='idle')
            if args.once:break
            continue
        note(out, f'{name}: fixed games against Hell start' + (f' (beside the main model, a change when {rep["gap"]:g} surer; gains on the development deals: {rep.get("usable")})' if beside else ''))
        who = (['--agents', 'copy,model', '--copy-model', str(model), '--copy-margin', str(rep['gap'])] if beside else
               ['--agents', 'model,model', '--checkpoint', str(model)] if copy else ['--agents', 'strat,model', '--strat-model', str(model)])
        code = run(out, [PY, '-X', 'utf8', str(TOOLS / 'tactics.py'), 'play', '--out', str(folder), '--seeds', args.val_seeds] + who + [
                         '--opponent-checkpoint', args.hell, '--workers', str(args.val_workers), '--evening-workers', str(args.val_evening_workers),
                         '--evening-first-cpu', str(args.val_evening_first_cpu), '--gpu-workers', str(args.val_workers if args.val_gpu_workers < 0 else args.val_gpu_workers)], out / 'validate.log', stop_dirs=[folder])
        if (out / 'stop.request').exists():
            note(out, f'{name}: stopped during the fixed games');break
        if code != 0:
            note(out, f'{name}: the fixed games failed (exit {code}), see validate.log');save(phase='failed', problem=f'validation exit {code}');return 1
        res = verdict(folder, refs)
        row = dict(base, at=time.strftime('%Y-%m-%d %H:%M:%S'), fixed=res)
        with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:f.write(json.dumps(row, ensure_ascii=False) + '\n')
        note(out, f'{name}: against Hell {res["hell"]["wins"]}/{res["hell"]["paired"]} = {res["hell"]["rate"]:.1%} (Hell against Hell {res["hell"]["reference_rate"]:.1%}, '
                  f'p {res["hell"]["p"]}); against the main model alone: only it {res["main"]["only_candidate"]}, only the main model {res["main"]["only_reference"]}, p {res["main"]["p"]}')
        save(phase='idle')
        if args.once:break
    note(out, 'loop ended');return 0


if __name__ == '__main__':
    sys.exit(main())
