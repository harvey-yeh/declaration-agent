"""The search as the main run's standing teacher (2026-11-25).

User, 2026-11-25: 「讓搜尋在主訓練裡持續當老師」.  B (the self-play student as the main run's starting point) put 2-5% on the
teacher's kind of moves once; PPO took it back within ~80 updates and paired games found no difference.  Here the teacher
keeps labelling boards of the CURRENT main network, and the trainer (ygo_trainer.py --teacher-feed) keeps a term that
raises the teacher's move where the search found it better -- PPO's own sampled games then decide what stays.

A round:
  1. the newest raw policy snapshot of the run (checkpoints/policy-NNNNNN.pt) is copied to OUT/snapshots/;
  2. the turn-end value S (tactics.py --tactic-model) is calibrated on the last rounds' games of this feed (P(win) from the
     network's value, selfplay_fit.calibrate's fit); S-v2 until there are enough games;
  3. tactics.py play --agents tactic,tactic --label-only --record-rows on --games new deals at the run's current HP: at
     every main decision of both seats every option is played to the end of the turn in 8 worlds resampled from that
     seat's own view (nothing hidden is read), the race of the 2026-11-22 teacher (2 worlds, then on for a +0.02 lead),
     and the model's own move is played -- the boards are the ones the main network reaches by itself;
  4. OUT/feed/rNNNN.npz: every searched decision with more than one option; where the search would change the move (lead
     >= 0.03 and 2 standard errors) the target mass of its move m = (p tilted by the leads, the move first raised to the
     floor) -- tau 0.05 and floor 0.05 give m ~ 12% at a lead of 0.05, 28% at 0.10, 74% at 0.20.  The trainer pushes
     log P(move) up to log m (a hinge) and never past it, and measures every new file on the network before training on it.
While a formal evaluation runs (a cpp_eval_worker process: the wall-clock Hell gets weaker when the CPU is busy) the
round's processes are suspended.  Weekday evenings the workers are pinned inside the trainer's 10 CPUs (--evening-*).
OUT/stop.request stops the feed (the running round keeps its finished games); OUT/state.json, OUT/feed.log.

    anaconda python -X utf8 tools/teacher_feed.py --run runs/ygo04-rules1120
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
try:import psutil  # the driver (anaconda python); target_mass / build_feed are also imported from the training venv, which has none
except ImportError:psutil = None

SIM = Path(__file__).resolve().parent.parent
PY = SIM.parent / 'prototype' / '.rl-cuda-venv' / 'Scripts' / 'python.exe'
TACTICS = SIM / 'tools' / 'tactics.py'
TEACHER = ['--tactic-gate', '0', '--gap', '0.03', '--tactic-gamma', '0.98', '--even-only', '--even-worlds', '0', '--even-z', '2', '--race', '2,0.02', '--even-batch', '64']


def note(out, text):
    line = f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}'
    with open(out / 'feed.log', 'a', encoding='utf-8') as f:f.write(line + '\n')
    print(line, flush=True)


_TRAINERS = dict(pids=[], at=0.)


def evaluating():
    """A formal evaluation of the main run is under way: its C++ evaluation workers (children of the trainer, cpp_eval_worker)
    exist only then.  The trainer processes are looked up every 10 minutes (a scan of every command line costs ~1 s of CPU);
    in between only their children are read."""
    if time.time() - _TRAINERS['at'] > 600 or not _TRAINERS['pids']:
        found = []
        for p in psutil.process_iter(['name', 'cmdline']):
            try:
                if 'python' in (p.info['name'] or '').lower() and 'train_ygo.py' in ' '.join(p.info['cmdline'] or ()):found.append(p)
            except (psutil.NoSuchProcess, psutil.AccessDenied):pass
        _TRAINERS.update(pids=found, at=time.time())
    for t in _TRAINERS['pids']:
        try:
            for c in t.children(recursive=True):
                try:
                    if 'cpp_eval_worker' in ' '.join(c.cmdline()):return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):pass
        except psutil.NoSuchProcess:_TRAINERS['at'] = 0.
    return False


def tree(proc):
    try:
        root = psutil.Process(proc.pid);return [root] + root.children(recursive=True)
    except psutil.NoSuchProcess:return []


def calibrate(values, z):
    """P(win) = sigmoid(w * (v - mean) / std + b) by Newton steps (selfplay_fit.calibrate, the S-v2 format)."""
    m = float(values.mean());s = float(values.std() or 1.);x = (values - m) / s;y = (z > 0).astype(float);w = 1.;b = 0.
    for _ in range(50):
        p = 1 / (1 + np.exp(-(w * x + b)));g = np.array([((p - y) * x).sum(), (p - y).sum()]);h = p * (1 - p)
        H = np.array([[(h * x * x).sum(), (h * x).sum()], [(h * x).sum(), h.sum()]]) + 1e-6 * np.eye(2);step = np.linalg.solve(H, g);w -= step[0];b -= step[1]
        if abs(step).max() < 1e-8:break
    p = 1 / (1 + np.exp(-(w * x + b)));ll = float(-(y * np.log(p + 1e-9) + (1 - y) * np.log(1 - p + 1e-9)).mean())
    return dict(mean=m, std=s, w=float(w), b=float(b), logloss=ll)


def write_tactic(path, c):
    np.savez(path, heads=np.array(['win']), **{'win/kind': np.array('binary'), 'win/what': np.array('value'), 'win/mean': np.array([c['mean']]),
                                              'win/std': np.array([c['std']]), 'win/layers': np.array(1), 'win/w0': np.array([[c['w']]]), 'win/b0': np.array([c['b']])})


def target_mass(prob, leads, lw, top, pick, tau, floor):
    """The share the tilted policy gives the search's move: p, the move raised to `floor` first, times exp(lead / tau)
    (leads measured in at least 2 worlds; the model's own move leads by 0)."""
    lead = np.where(lw >= 2, np.nan_to_num(leads, nan=0.), 0.).astype(np.float64);lead[top] = 0.
    w = prob.astype(np.float64).copy();w[pick] = max(w[pick], floor);w = w * np.exp(np.clip(lead, -1., 1.) / tau)
    return float(w[pick] / w.sum()), float(lead[pick])


def build_feed(play, path, tau, floor, update):
    """OUT/feed/rNNNN.npz from a round's rows: the searched decisions with a choice, split into the ones the search would
    change (c_*) and the ones it keeps (k_*, for the held-out check only)."""
    parts = {'c': [], 'k': []};games = 0;searched = 0
    for f in sorted((play / 'rows').glob('*.npz')):
        if f.name.endswith('.tmp.npz'):continue
        try:z = dict(np.load(f))
        except Exception:continue
        if 'pick' not in z or 'prob' not in z:continue
        games += 1;n = z['n'];first = np.concatenate([[0], np.cumsum(n)[:-1]])
        for d in range(len(n)):
            if not z['root'][d] or n[d] < 2:continue
            searched += 1;sl = slice(first[d], first[d] + n[d]);top = int(z['top'][d]);pick = int(z['pick'][d])
            m, lead = target_mass(z['prob'][sl], z['leads'][sl], z['lw'][sl], top, pick, tau, floor) if pick != top else (1., 0.)
            parts['c' if pick != top else 'k'].append(dict(st=z['st'][d], mh=z['mh'][d], mc=z['mc'][d], acts=z['acts'][sl], n=int(n[d]), top=top, pick=pick,
                                                          m=m, lead=lead, p_pick=float(z['prob'][sl][pick]), seed=int(z['seed'])))
    # the kept boards only serve the held-out check (does the network still play the move the search agreed with?): about
    # 25 a game, so at most twice the changes are kept (a round of 40 games has ~10,000 of them, ~120 MB of state rows)
    searched_kept = len(parts['k'])
    if len(parts['k']) > 2 * max(1, len(parts['c'])):
        keep = np.random.default_rng(update).choice(len(parts['k']), size=2 * max(1, len(parts['c'])), replace=False);parts['k'] = [parts['k'][i] for i in sorted(keep)]
    arrays = {}
    for key, rows in parts.items():
        if not rows:continue
        arrays.update({f'{key}_st': np.stack([r['st'] for r in rows]), f'{key}_mh': np.stack([r['mh'] for r in rows]), f'{key}_mc': np.stack([r['mc'] for r in rows]),
                       f'{key}_acts': np.concatenate([r['acts'] for r in rows]), **{f'{key}_{k}': np.array([r[k] for r in rows]) for k in ('n', 'top', 'pick', 'm', 'lead', 'p_pick', 'seed')}})
    arrays['update'] = np.array(update);arrays['games'] = np.array(games)
    tmp = path.with_suffix('.tmp.npz');np.savez_compressed(tmp, **arrays);tmp.replace(path)
    return dict(games=games, searched=searched, changed=len(parts['c']), kept=searched_kept, kept_stored=len(parts['k']),
                mean_m=round(float(np.mean([r['m'] for r in parts['c']])), 4) if parts['c'] else None)


def recent_values(out, rounds):
    """(value, z) of every recorded decision of the last finished rounds, for the calibration of S."""
    vs = [];zs = [];games = 0
    for rd in rounds:
        for f in sorted((out / 'rounds' / rd / 'play' / 'rows').glob('*.npz')):
            if f.name.endswith('.tmp.npz'):continue
            try:z = np.load(f);w = int(z['winner'])
            except Exception:continue
            if w < 0:continue
            games += 1;vs.append(z['value'].astype(np.float64));zs.append(np.where(z['seat'] == w, 1., -1.))
    return (np.concatenate(vs), np.concatenate(zs), games) if vs else (None, None, 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', required=True);ap.add_argument('--out', default=None, help='default: <run>/teacher')
    ap.add_argument('--games', type=int, default=40, help='deals a round (both seats labelled)');ap.add_argument('--seed0', type=int, default=9000001)
    ap.add_argument('--rounds', type=int, default=0, help='0: until stop.request')
    ap.add_argument('--workers', type=int, default=4);ap.add_argument('--evening-workers', type=int, default=2);ap.add_argument('--evening-first-cpu', type=int, default=8)
    ap.add_argument('--tau', type=float, default=.05);ap.add_argument('--floor', type=float, default=.05)
    ap.add_argument('--calibrate-games', type=int, default=30, help='games of the last rounds needed before S is calibrated on this feed (else S-v2)')
    ap.add_argument('--s0', default=None, help='the first S (default: diagnostics/tactics-20261119/S-v2.npz)')
    args = ap.parse_args()
    run = Path(args.run).resolve();out = Path(args.out).resolve() if args.out else run / 'teacher'
    for d in ('snapshots', 'rounds', 'feed', 'tactic'):(out / d).mkdir(parents=True, exist_ok=True)
    (out / 'driver.pid').write_text(str(os.getpid()), encoding='utf-8')
    state_path = out / 'state.json';state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else dict(round=0)
    s0 = Path(args.s0) if args.s0 else run / 'diagnostics' / 'tactics-20261119' / 'S-v2.npz'
    (out / 'config.json').write_text(json.dumps(dict(vars(args), teacher=TEACHER, s0=str(s0), started=time.strftime('%Y-%m-%d %H:%M:%S')), ensure_ascii=False, indent=1), encoding='utf-8')

    def save(**kw):
        state.update(kw, updated=time.strftime('%Y-%m-%d %H:%M:%S'));state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8')

    note(out, f'teacher feed started (pid {os.getpid()}), round {state["round"]}')
    while not (out / 'stop.request').exists() and (not args.rounds or state['round'] < args.rounds):
        k = state['round'];name = f'r{k:04d}';rd = out / 'rounds' / name;play = rd / 'play'
        status = json.loads((run / 'status.json').read_text(encoding='utf-8-sig'))
        # 'stopped' mid-round (stop.request while playing) resumes the same round too: same snapshot / HP / S as its play/config.json
        if state.get('phase') in ('play', 'stopped') and state.get('playing') == name and (play / 'config.json').exists():
            snap = Path(state['snapshot']);hp = int(state['hp']);update = int(state['snapshot_update']);tactic = Path(state['tactic'])  # resume the same round
        else:
            pols = sorted((run / 'checkpoints').glob('policy-*.pt'))
            if not pols:note(out, 'no policy snapshot yet');time.sleep(300);continue
            src = pols[-1];update = int(src.stem.split('-')[1]);snap = out / 'snapshots' / src.name
            if not snap.exists():shutil.copy2(src, snap)
            hp = int(status['current_hp'])
            # S: calibrated on this feed's last rounds once there are enough games, else S-v2 (u13516's)
            done = [f'r{j:04d}' for j in range(max(0, k - 3), k)];v, z, n = recent_values(out, done)
            if n >= args.calibrate_games:
                c = calibrate(v, z);tactic = out / 'tactic' / f'S-{name}.npz';write_tactic(tactic, c)
                note(out, f'{name}: S calibrated on {n} games of {",".join(done)} (logloss {c["logloss"]:.4f})')
            else:tactic = s0
            save(phase='play', playing=name, snapshot=str(snap), snapshot_update=update, hp=hp, tactic=str(tactic))
        s = args.seed0 + k * 1000
        note(out, f'{name}: {args.games} deals ({s}-{s + args.games - 1}) at {hp} HP, {snap.name}, S {tactic.name}')
        cmd = [str(PY), '-X', 'utf8', str(TACTICS), 'play', '--out', str(play), '--seeds', f'{s}-{s + args.games - 1}', '--agents', 'tactic,tactic',
               '--record-rows', '--label-only', '--hp', str(hp), '--checkpoint', str(snap), '--tactic-model', str(tactic), '--device', 'cpu', '--gpu-workers', '0',
               '--seat-seconds', '86400', '--workers', str(args.workers), '--evening-workers', str(args.evening_workers),
               '--evening-first-cpu', str(args.evening_first_cpu)] + TEACHER
        t0 = time.time();held = 0.;suspended = False;since = None
        if evaluating():  # never start (and spawn workers) while a formal evaluation runs
            note(out, f'{name}: formal evaluation running -> waiting to start');since = time.time()
            while evaluating() and not (out / 'stop.request').exists():time.sleep(20)
            held += time.time() - since;note(out, f'{name}: evaluation over -> starting after {(time.time() - since) / 60:.1f} min')
            if (out / 'stop.request').exists():save(phase='stopped');note(out, f'{name}: stopped');break
        with open(rd.parent / f'{name}.log', 'ab') as log:
            # 2026-11-30: CREATE_NO_WINDOW - the feed runs without a console, so without it every round opened a terminal window
            proc = subprocess.Popen(cmd, cwd=str(SIM), stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0))
            while proc.poll() is None:
                time.sleep(20)
                if (out / 'stop.request').exists():
                    play.mkdir(parents=True, exist_ok=True);(play / 'stop.request').touch()
                    if suspended:
                        for p in tree(proc):
                            try:p.resume()
                            except psutil.NoSuchProcess:pass
                        suspended = False
                busy = evaluating() and not (out / 'stop.request').exists()
                if busy and not suspended:
                    for p in tree(proc):
                        try:p.suspend()
                        except psutil.NoSuchProcess:pass
                    suspended = True;since = time.time();note(out, f'{name}: formal evaluation running -> suspended')
                elif suspended and not busy:
                    for p in tree(proc):
                        try:p.resume()
                        except psutil.NoSuchProcess:pass
                    suspended = False;held += time.time() - since;note(out, f'{name}: evaluation over -> resumed after {(time.time() - since) / 60:.1f} min')
        if (out / 'stop.request').exists():save(phase='stopped');note(out, f'{name}: stopped');break
        if proc.returncode:save(phase='failed', problem=f'tactics exited {proc.returncode}');note(out, f'{name}: tactics exited {proc.returncode}');break
        res = build_feed(play, out / 'feed' / f'{name}.npz', args.tau, args.floor, update)
        minutes = (time.time() - t0) / 60
        row = dict(round=k, name=name, at=time.strftime('%Y-%m-%d %H:%M:%S'), snapshot_update=update, hp=hp, tactic=str(tactic), minutes=round(minutes, 1),
                   suspended_minutes=round(held / 60, 1), **res)
        with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:f.write(json.dumps(row, ensure_ascii=False) + '\n')
        note(out, f'{name}: {res["games"]} games, {res["searched"]} searched decisions, {res["changed"]} changes (mean target {res["mean_m"]}), '
                  f'{minutes:.0f} min ({held / 60:.0f} suspended)')
        save(round=k + 1, phase='idle')
    if (out / 'stop.request').exists() and state.get('phase') != 'stopped':save(phase='stopped')


if __name__ == '__main__':
    main()
