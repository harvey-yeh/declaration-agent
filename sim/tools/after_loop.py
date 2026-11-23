"""The training loop of the state evaluator for one step of looking ahead (2026-11-22).

User: 「目前都以雙模型訓練為主要，可以參考主模型訓練方式，有固定驗證看結果」; 16:20: 「都先不放進遊戲專注訓練」.
What is trained now (after_state.py): the engine plays each option one step (the option and the other seat's answers,
about 2 moves) and the evaluator -- a copy of the main network that reads the state there -- says where the turn will
end.  The teacher's answer is what looking ahead to the end of the turn measured (explore --explore-after, which keeps
running separately).  Like the main run, one network keeps training: every --step new deals the next version goes on
from the last one and goes through the same fixed validation,
  1. offline, on development / test deals it never fits on: what the moves one step with the evaluator would change are
     worth at the end of the turn, as a share of the teacher's own changes (the main model's own value there: about 8%);
  2. real games against the shipped Hell on the fixed deals (--val-seeds), "main model + one step with the evaluator",
     paired with Hell against Hell and with the main model alone on those deals.
One row a version in OUT/history.jsonl (the report reads it).  OUT/stop.request stops the loop and the games it waits
for; it resumes from OUT/state.json.  Trains nothing in the main run; nothing here goes into the game.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import two_stage_loop as L

TOOLS = Path(__file__).resolve().parent
PY = sys.executable


def thinking(folder):
    """How long the step agent thought in the fixed games: per main decision and per turn of its own."""
    import statistics as st
    secs = [];turns = [];lines = []
    for g in L.games(folder).values():
        seat = g['agents'].index('step');by = {}
        for d in g['decisions'][str(seat)]:
            secs.append(d['seconds']);lines.append(d.get('lines') or 0)
            if d.get('own'):by[d['turn']] = by.get(d['turn'], 0.) + d['seconds']
        turns += list(by.values())
    if not secs:return None
    q = lambda v, p: sorted(v)[min(len(v) - 1, int(p * len(v)))]
    return dict(decision=dict(median=round(st.median(secs), 2), p90=round(q(secs, .9), 2)), own_turn=dict(median=round(st.median(turns), 1), p90=round(q(turns, .9), 1), longest=round(max(turns), 0)),
                lines_per_decision=round(sum(lines) / len(lines), 1))


def brief(side, gap):
    """One row of a version's offline check at the gap the fixed games use."""
    g = next((x for x in side['gates'] if abs(x['gap'] - gap) < 1e-9), None) or side['gates'][0]
    return dict(lead_follows=side['lead_follows'], decisions=side['decisions'], teacher_changes=side['teacher']['changes'], changes=g['changes'], the_teachers=g['the_teachers'], gain_share=g['gain_share'])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True);ap.add_argument('--data', required=True, help='explore --explore-after runs, comma separated')
    ap.add_argument('--step', type=int, default=600, help='new deals between two versions');ap.add_argument('--val-seeds', default='7800001-7800400')
    ap.add_argument('--hell', required=True);ap.add_argument('--ref-hell', required=True);ap.add_argument('--ref-main', required=True);ap.add_argument('--tactic-model', required=True)
    ap.add_argument('--gap', type=float, default=.03, help='the lead one step must show before a move is changed (the strategy side\'s rule), the same for every version')
    ap.add_argument('--val-workers', type=int, default=5);ap.add_argument('--val-evening-workers', type=int, default=3);ap.add_argument('--val-evening-first-cpu', type=int, default=7)
    ap.add_argument('--epochs', type=int, default=4);ap.add_argument('--patience', type=int, default=2);ap.add_argument('--epoch-lines', type=int, default=300000)
    ap.add_argument('--dev-decisions', type=int, default=8000);ap.add_argument('--batch', type=int, default=192);ap.add_argument('--fit-args', default='')
    ap.add_argument('--first-from', default=None, help='the first version goes on from this evaluator (default: from the main model)')
    ap.add_argument('--poll', type=int, default=300);ap.add_argument('--once', action='store_true')
    args = ap.parse_args()
    out = Path(args.out);(out / 'versions').mkdir(parents=True, exist_ok=True)
    state_path = out / 'state.json';state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else dict(version=0, lines=0, phase='idle')
    data = [Path(d) for d in args.data.split(',') if d];refs = {'hell': args.ref_hell, 'main': args.ref_main}
    (out / 'config.json').write_text(json.dumps(dict(vars(args), updated=time.strftime('%Y-%m-%d %H:%M:%S')), ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'driver.pid').write_text(str(__import__('os').getpid()), encoding='utf-8')
    def save(**kw):
        state.update(kw, updated=time.strftime('%Y-%m-%d %H:%M:%S'));state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8')
    L.note(out, f'loop started: version {state["version"]}, a new one every {args.step} deals')
    while not (out / 'stop.request').exists():
        n = sum(L.lines(d / 'games.jsonl') for d in data)
        if state.get('phase') not in ('fit', 'validate') and n - state['lines'] < args.step and state['version'] > 0:
            save(phase='waiting', lines_now=n, next_at=state['lines'] + args.step);time.sleep(args.poll);continue
        if state.get('phase') != 'validate':
            v = state['version'] + 1 if state.get('phase') != 'fit' else state['fitting'];name = f'v{v:03d}';model = out / 'versions' / f'{name}.pt'
            save(phase='fit', fitting=v, lines_now=n);L.note(out, f'{name}: fitting on {n} deals')
            prev = out / 'versions' / f'v{v - 1:03d}.pt';init = str(prev) if prev.exists() else args.first_from
            cmd = [PY, '-X', 'utf8', str(TOOLS / 'after_state.py'), 'fit', '--data', args.data, '--out', str(model), '--cache', str(out / 'cache'), '--model', 'net', '--hidden', '128',
                   '--batch', str(args.batch), '--epochs', str(args.epochs), '--patience', str(args.patience), '--epoch-lines', str(args.epoch_lines), '--dev-decisions', str(args.dev_decisions),
                   '--tactic-model', args.tactic_model] + (['--init', init] if init else []) + args.fit_args.split()
            code = L.run(out, cmd, out / 'fit.log')
            if code != 0 or not model.exists():
                L.note(out, f'{name}: fit failed (exit {code}), see fit.log');save(phase='failed', problem=f'fit exit {code}');return 1
            save(phase='validate', version=v, lines=n, validating=name)
        name = state['validating'];model = out / 'versions' / f'{name}.pt';folder = out / f'{name}-hell';rep = json.loads(model.with_suffix('.json').read_text(encoding='utf-8'))
        off = {part: dict(evaluator=brief(rep[part]['evaluator'], args.gap), main_model_value=brief(rep[part]['main_model_value'], args.gap)) for part in ('dev', 'test')}
        L.note(out, f'{name}: fitted ({rep["decisions"]} decisions, {rep["lines"]} lines, {rep["epochs"]} more epochs); one step on the test deals is worth '
                    f'{off["test"]["evaluator"]["gain_share"]:.0%} of the teacher\'s changes (the main model\'s own value {off["test"]["main_model_value"]["gain_share"]:.0%}); fixed games against Hell start')
        code = L.run(out, [PY, '-X', 'utf8', str(TOOLS / 'tactics.py'), 'play', '--out', str(folder), '--seeds', args.val_seeds, '--agents', 'step,model', '--tactic-model', args.tactic_model,
                           '--after-model', str(model), '--gap', str(args.gap), '--even-z', '2', '--race', '2,0.02', '--even-batch', '64', '--opponent-checkpoint', args.hell,
                           '--workers', str(args.val_workers), '--evening-workers', str(args.val_evening_workers), '--evening-first-cpu', str(args.val_evening_first_cpu),
                           '--gpu-workers', str(args.val_workers)], out / 'validate.log', stop_dirs=[folder])
        if (out / 'stop.request').exists():
            L.note(out, f'{name}: stopped during the fixed games');break
        if code != 0:
            L.note(out, f'{name}: the fixed games failed (exit {code}), see validate.log');save(phase='failed', problem=f'validation exit {code}');return 1
        res = L.verdict(folder, refs);res['thinking'] = thinking(folder)
        row = dict(version=name, kind='after', at=time.strftime('%Y-%m-%d %H:%M:%S'), deals=n, decisions=rep['decisions'], lines=rep['lines'], with_state=rep['with_state'], epochs=rep['epochs'],
                   gap=args.gap, moves_a_line=rep['moves_a_line'], offline=off, fixed=res)
        with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:f.write(json.dumps(row, ensure_ascii=False) + '\n')
        L.note(out, f'{name}: against Hell {res["hell"]["wins"]}/{res["hell"]["paired"]} = {res["hell"]["rate"]:.1%} (Hell against Hell {res["hell"]["reference_rate"]:.1%}, p {res["hell"]["p"]}); '
                    f'against the main model alone: only it {res["main"]["only_candidate"]}, only the main model {res["main"]["only_reference"]}, p {res["main"]["p"]}; changes {res["changed_per_game"]} moves a game')
        save(phase='idle')
        if args.once:break
    L.note(out, 'loop ended');return 0


if __name__ == '__main__':
    sys.exit(main())
