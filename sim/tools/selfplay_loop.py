"""The self-play loop (2026-11-23): round after round, N_k + the teacher play both seats, selfplay_fit.py trains N_{k+1}
and S_{k+1}, and N_{k+1} ALONE -- one inference a decision, as the game would run it -- is checked against Hell.

User, 2026-11-23: 「為何不用雙模型互打的方式自我訓練」, 「那目前目標就是把搜尋學到的東西練進一次推論的網路」.

Round k (folder OUT/rNN):
  play    OUT/rNN/play: --games deals from seed --play-seed0 + k * 100000 (outside every validation and data range), both seats
          the teacher (tactic), --record-rows, --checkpoint N_k, --tactic-model S_k
  fit     selfplay_fit.py fit --data <this round's play and the last --window rounds'> --base N_k -> OUT/versions/vNNN.pt (+ .tactic.npz)
          (only layers after the decision summary are trained, so the memories kept in older rounds are still exact)
  check   N_{k+1} alone against Hell (tactics.py play --agents model,model --checkpoint vNNN --opponent-checkpoint Hell):
            fixed  the 400 deals every candidate has played -- a screen, paired with --ref-main (the main model alone)
            fresh  400 deals nobody has played (--check-seed0 + k * 1000 ..), the main model alone and N_k alone play them too
                   -- the pass: only N_{k+1} won more deals than only the main model won, sign test p < 0.05
  next    N_{k+1}, S_{k+1} play round k+1 unless N_{k+1} alone lost clearly to N_k alone on the fresh deals (p < 0.05); then
          N_k plays again (the next fit has more data).
Each round adds a row to OUT/history.jsonl.  OUT/stop.request stops the loop and the step that runs.
Two-stage work only: nothing in the main run is written; nothing goes into the game.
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
TEACHER = ['--tactic-gate', '0', '--gap', '0.03', '--tactic-gamma', '0.98', '--even-only', '--even-worlds', '0', '--even-z', '2', '--race', '2,0.02', '--even-batch', '64']


def note(out, text):
    with open(out / 'loop.log', 'a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}\n')


def games(folder):
    out = {};path = Path(folder) / 'games.jsonl'
    if not path.exists():return out
    raw = path.read_bytes();raw = raw[:raw.rfind(b'\n') + 1]
    for line in raw.splitlines():
        try:g = json.loads(line)
        except ValueError:continue
        if g.get('status') == 'done' and g.get('winner') is not None:out[(g['seed'], g['focus'])] = g
    return out


def sign_p(b, c):
    k = b + c
    return 1. if not k else min(1., 2 * sum(math.comb(k, i) for i in range(min(b, c) + 1)) / 2 ** k)


def paired(a, b):
    keys = sorted(set(a) & set(b));n = len(keys)
    gain = sum(a[k]['won'] and not b[k]['won'] for k in keys);harm = sum(b[k]['won'] and not a[k]['won'] for k in keys)
    return dict(paired=n, rate=round(sum(a[k]['won'] for k in keys) / max(1, n), 4), reference_rate=round(sum(b[k]['won'] for k in keys) / max(1, n), 4),
                only_candidate=gain, only_reference=harm, p=round(sign_p(gain, harm), 5))


def run(out, cmd, log, stop_dir=None):
    """A step as its own process; OUT/stop.request is passed on to the step's run folder (or ends the step)."""
    with open(log, 'ab') as f:
        p = subprocess.Popen(cmd, cwd=str(TOOLS.parent), stdout=f, stderr=subprocess.STDOUT)
        while p.poll() is None:
            time.sleep(15)
            if (out / 'stop.request').exists():
                if stop_dir:Path(stop_dir).mkdir(parents=True, exist_ok=True);(Path(stop_dir) / 'stop.request').touch()
                else:p.terminate()
    return p.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True);ap.add_argument('--base', required=True, help='N_0: the network the loop starts from (the main model)')
    ap.add_argument('--tactic', required=True, help='S_0: its value as P(win) (S-v2.npz)');ap.add_argument('--hell', required=True, help='the shipped Hell checkpoint')
    ap.add_argument('--ref-main', required=True, help='the main model alone against Hell on the fixed deals (h1-main-hell)')
    ap.add_argument('--games', type=int, default=1200, help='self-play deals a round');ap.add_argument('--rounds', type=int, default=99)
    ap.add_argument('--window', type=int, default=1, help='the fit also reads this many earlier rounds\' self-play');ap.add_argument('--fit-args', default='')
    ap.add_argument('--play-seed0', type=int, default=8000001);ap.add_argument('--check-seed0', type=int, default=7820001);ap.add_argument('--fixed-seeds', default='7800001-7800400')
    ap.add_argument('--workers', type=int, default=16);ap.add_argument('--evening-workers', type=int, default=8);ap.add_argument('--evening-first-cpu', type=int, default=0)
    ap.add_argument('--gpu-workers', type=int, default=8)
    args = ap.parse_args()
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);(out / 'versions').mkdir(exist_ok=True)
    state_path = out / 'state.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else dict(round=0, net=str(Path(args.base).resolve()), tactic=str(Path(args.tactic).resolve()), phase='idle')
    (out / 'config.json').write_text(json.dumps(dict(vars(args), updated=time.strftime('%Y-%m-%d %H:%M:%S')), ensure_ascii=False, indent=1), encoding='utf-8')
    def save(**kw):
        state.update(kw, updated=time.strftime('%Y-%m-%d %H:%M:%S'));state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8')
    pace = ['--workers', str(args.workers), '--evening-workers', str(args.evening_workers), '--evening-first-cpu', str(args.evening_first_cpu), '--gpu-workers', str(args.gpu_workers)]
    tactics = str(TOOLS / 'tactics.py')
    while not (out / 'stop.request').exists() and state['round'] < args.rounds:
        k = state['round'];rd = out / f'r{k:02d}';rd.mkdir(exist_ok=True);play = rd / 'play';s0 = args.play_seed0 + k * 100000
        save(phase='play', playing=str(play))
        note(out, f'round {k}: self-play {args.games} deals ({s0}-{s0 + args.games - 1}) with {Path(state["net"]).name} and {Path(state["tactic"]).name}')
        code = run(out, [PY, '-X', 'utf8', tactics, 'play', '--out', str(play), '--seeds', f'{s0}-{s0 + args.games - 1}', '--agents', 'tactic,tactic', '--record-rows',
                         '--checkpoint', state['net'], '--tactic-model', state['tactic']] + TEACHER + pace, rd / 'play.log', stop_dir=play)
        if (out / 'stop.request').exists():save(phase='stopped');note(out, 'stopped during the self-play');break
        if code:save(phase='failed', problem=f'self-play exited {code}');note(out, f'self-play exited {code}');break
        data = [str(out / f'r{j:02d}' / 'play') for j in range(max(0, k - args.window), k + 1) if (out / f'r{j:02d}' / 'play' / 'rows').exists()]
        name = f'v{k + 1:03d}';net = out / 'versions' / f'{name}.pt';tac = out / 'versions' / f'{name}.tactic.npz';save(phase='fit', fitting=name)
        note(out, f'round {k}: fit {name} on {len(data)} round(s) of self-play')
        code = run(out, [PY, '-X', 'utf8', str(TOOLS / 'selfplay_fit.py'), 'fit', '--data', ','.join(data), '--base', state['net'], '--out', str(net), '--tactic-out', str(tac)]
                   + [a for a in args.fit_args.split() if a], rd / 'fit.log')
        if (out / 'stop.request').exists():save(phase='stopped');note(out, 'stopped during the fit');break
        if code or not net.exists():save(phase='failed', problem=f'fit exited {code}');note(out, f'fit exited {code}');break
        # the checks: N_{k+1} alone on the fixed deals; N_{k+1}, the main model and N_k alone on fresh deals
        c0 = args.check_seed0 + k * 1000;fresh = f'{c0}-{c0 + 399}';checks = {'fixed': (rd / 'check-fixed', str(net), args.fixed_seeds),
                                                                              'fresh': (rd / 'check-fresh', str(net), fresh), 'fresh-main': (rd / 'check-fresh-main', args.base, fresh)}
        if state['net'] != str(Path(args.base).resolve()):checks['fresh-before'] = (rd / 'check-fresh-before', state['net'], fresh)
        save(phase='check', checking=name)
        for key, (folder, ckpt, seeds) in checks.items():
            note(out, f'round {k}: check {key} ({Path(ckpt).name} alone against Hell, {seeds})')
            code = run(out, [PY, '-X', 'utf8', tactics, 'play', '--out', str(folder), '--seeds', seeds, '--agents', 'model,model', '--checkpoint', ckpt,
                             '--opponent-checkpoint', args.hell] + pace, rd / 'check.log', stop_dir=folder)
            if (out / 'stop.request').exists() or code:break
        if (out / 'stop.request').exists():save(phase='stopped');note(out, 'stopped during the checks');break
        if code:save(phase='failed', problem=f'check exited {code}');note(out, f'check exited {code}');break
        fitrep = json.loads(net.with_suffix('.json').read_text(encoding='utf-8'))
        G = {key: games(folder) for key, (folder, _, _) in checks.items()}
        res = dict(fixed=paired(G['fixed'], games(args.ref_main)), fresh=paired(G['fresh'], G['fresh-main']))
        if 'fresh-before' in G:res['fresh_before'] = paired(G['fresh'], G['fresh-before'])
        passed = res['fresh']['only_candidate'] > res['fresh']['only_reference'] and res['fresh']['p'] < .05
        # N_k alone on the fresh deals: check-fresh-before, or -- while N_k is still the main model (round 0, or after every version
        # so far lost) -- check-fresh-main, which is the same network.  (Until 2026-11-24 10:10 only fresh_before was looked at, so
        # v001 went on to round 1 although it lost to N_0 = the main model 50 to 79, p 0.013.)
        vs_before = res.get('fresh_before', res['fresh'])
        worse = vs_before['only_reference'] > vs_before['only_candidate'] and vs_before['p'] < .05
        selfplay = games(play);moves = [d for g in selfplay.values() for s in ('0', '1') for d in (g['decisions'].get(s) or [])]
        row = dict(round=k, version=name, at=time.strftime('%Y-%m-%d %H:%M:%S'), net=str(net), tactic=str(tac), played_with=state['net'], games=len(selfplay),
                   changed_per_game=round(sum(bool(d.get('changed')) for d in moves) / max(1, len(selfplay)), 2),
                   minutes_per_game=round(sum(g['seconds'] for g in selfplay.values()) / 60 / max(1, len(selfplay)), 2),
                   fit=dict(games=fitrep['games'], decisions=fitrep['decisions'], searched=fitrep['searched'], epochs=fitrep['epochs'], dev=fitrep['dev'], test=fitrep['test'],
                            calibration=fitrep['calibration']), checks=res, passed=passed, promoted=not worse)
        with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:f.write(json.dumps(row, ensure_ascii=False) + '\n')
        note(out, f'round {k}: {name} alone -- fixed {res["fixed"]["rate"]:.3f} vs main {res["fixed"]["reference_rate"]:.3f} (p {res["fixed"]["p"]}), fresh '
                  f'{res["fresh"]["rate"]:.3f} vs main {res["fresh"]["reference_rate"]:.3f} (p {res["fresh"]["p"]}); {"PASSED" if passed else "not passed"}; '
                  f'{"plays the next round" if not worse else "lost to the last version: it plays again"}')
        save(round=k + 1, phase='idle', **(dict(net=str(net), tactic=str(tac)) if not worse else {}))
    if (out / 'stop.request').exists() and state.get('phase') not in ('stopped', 'failed'):save(phase='stopped')


if __name__ == '__main__':
    main()
