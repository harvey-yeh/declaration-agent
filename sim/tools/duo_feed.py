"""The two-model opponent of the main run (2026-11-29; user: 「加入雙模型對手」).

On 2026-11-26 the lighter two-model player was measured offline (runs/ygo04-rules1120/diagnostics/opponent-20261126): the
main network plus the teacher's search (every option to the end of the turn in worlds resampled from its own view, one
turn of looking ahead, own turns only; nothing hidden is read).  Here it plays training games for the trainer
(ygo_trainer.py --duo-feed DIR):

  * one game per tactics.py process (`play --agents learn,tactic`): the learning seat samples from the newest raw policy
    snapshot of the run and is recorded the way the trainer's C++ Runner records its own seats; the other seat is the
    same snapshot plus the teacher's search (teacher_feed.TEACHER, --tactic-own-only, S = the teacher feed's newest
    calibration); the learner starts at the run's current HP, the opponent at 10; the true deal (no resampled opening);
    the run's engine build (--build, default build_dj1125) and rules copy (the full-game run's, the main run's v1.15.0);
  * up to --workers games at once, --evening-workers on weekday evenings 18:00-02:00, each of those pinned to one CPU
    inside the trainer's 10 (--evening-cpus); a new game takes the newest snapshot, so the lag is the game's own length;
  * a new game starts only while the trainer trains and the memory commit leaves --min-commit-gb;
  * while a formal evaluation runs every game process is suspended (as the teacher feed);
  * a finished game's file goes to OUT/games/; the trainer moves it to used/ (or stale/).
  * later on 2026-11-29 (user: 「按照你的建議做」, lean on the two-model opponent): --day-priority normal starts the daytime
    games at normal priority (evening games stay below normal); when a weekday evening begins, games still running are
    pinned to --evening-cpus and lowered to below normal, so the 50 % rule holds while they finish.
  * memory (2026-11-29 21:20, the first 8-game start left 6 GB of commit while the user played a game): a game holds about
    1 GB of commit, so a start counts --game-gb for every game started in the last 2 minutes (still loading) against
    --min-commit-gb; below --kill-below-gb the newest game is dropped (the trainer and the user's programs come first).
OUT/stop.request stops it (running games are dropped); OUT/state.json, OUT/feed.log, OUT/history.jsonl.

    anaconda python -X utf8 tools/duo_feed.py --run runs/ygo04-rules1120
"""
import argparse
import ctypes
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SIM = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SIM / 'tools'))
import teacher_feed as tf  # noqa: E402  (evaluating, tree, TEACHER, PY, TACTICS)
import psutil  # noqa: E402


def note(out, text):
    line = f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}'
    with open(out / 'feed.log', 'a', encoding='utf-8') as f:f.write(line + '\n')
    print(line, flush=True)


def evening(now=None):
    """Weekday evening 18:00-02:00 (the 50 % CPU rule), as kill_search.evening."""
    shifted = (now or datetime.datetime.now()) - datetime.timedelta(hours=2)
    return shifted.weekday() < 5 and shifted.hour >= 16


class _Status(ctypes.Structure):
    _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]


def commit_free_gb():
    s = _Status();s.dwLength = ctypes.sizeof(_Status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):return float('inf')
    return s.ullAvailPageFile / 2 ** 30


def shaping_of(run):
    """The trainer's --shaping (the rows' potentials must be the ones its own games carry)."""
    argv = json.loads((run / 'launch.json').read_text(encoding='utf-8')).get('argv') or []
    return float(argv[argv.index('--shaping') + 1]) if '--shaping' in argv else .05


def newest_snapshot(run, out, keep, in_use):
    pols = sorted((run / 'checkpoints').glob('policy-*.pt'))
    if not pols:return None, None
    src = pols[-1];dst = out / 'snapshots' / src.name
    if not dst.exists():
        tmp = dst.with_suffix('.tmp');shutil.copy2(src, tmp);os.replace(tmp, dst)
    for f in sorted((out / 'snapshots').glob('policy-*.pt'))[:-keep]:
        if str(f) not in in_use:f.unlink(missing_ok=True)
    return dst, int(src.stem.split('-')[1])


def newest_tactic(run):
    found = sorted((run / 'teacher' / 'tactic').glob('S-r*.npz'))
    return found[-1] if found else run / 'diagnostics' / 'tactics-20261119' / 'S-v2.npz'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', required=True);ap.add_argument('--out', default=None, help='default: <run>/duo')
    ap.add_argument('--workers', type=int, default=3);ap.add_argument('--evening-workers', type=int, default=2)
    ap.add_argument('--evening-cpus', default='6,7', help='weekday evenings: the CPUs the games are pinned to, one each (inside the trainer\'s 10)')
    ap.add_argument('--seed0', type=int, default=9800101);ap.add_argument('--keep-snapshots', type=int, default=6)
    ap.add_argument('--build', default=str(SIM / 'build_dj1125'));ap.add_argument('--min-commit-gb', type=float, default=6.)
    ap.add_argument('--day-priority', choices=('below', 'normal'), default='below', help='priority of the games started outside weekday evenings')
    ap.add_argument('--game-gb', type=float, default=1.2, help='commit a starting game is assumed to take while it loads')
    ap.add_argument('--kill-below-gb', type=float, default=3., help='drop the newest game while the free commit is below this')
    args = ap.parse_args()
    run = Path(args.run).resolve();out = Path(args.out).resolve() if args.out else run / 'duo'
    for d in ('snapshots', 'play', 'games', 'failed'):(out / d).mkdir(parents=True, exist_ok=True)
    (out / 'driver.pid').write_text(str(os.getpid()), encoding='utf-8')
    cpus = [int(x) for x in args.evening_cpus.split(',') if x.strip()]
    state_path = out / 'state.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else dict(next_seed=args.seed0, launched=0, finished=0, failed=0, games=0)
    shaping = shaping_of(run)
    (out / 'config.json').write_text(json.dumps(dict(vars(args), teacher=tf.TEACHER, shaping=shaping, started=time.strftime('%Y-%m-%d %H:%M:%S')),
                                                ensure_ascii=False, indent=1), encoding='utf-8')
    note(out, f'duo feed started (pid {os.getpid()}): {args.workers} games at once ({args.evening_workers} on weekday evenings, CPUs {cpus}), '
              f'next seed {state["next_seed"]}, shaping {shaping}')
    running = {};suspended = False;since = None;quiet = None

    def save():
        state.update(updated=time.strftime('%Y-%m-%d %H:%M:%S'), running={str(k): dict(slot=r['slot'], snapshot=r['snapshot'].name, hp=r['hp'],
                                                                                         started=r['at']) for k, r in running.items()},
                     suspended=suspended)
        tmp = state_path.with_suffix('.tmp');tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8');os.replace(tmp, state_path)

    def harvest(seed, r):
        play = r['play'];files = sorted((play / 'learn').glob('*.npz')) if (play / 'learn').exists() else []
        files = [f for f in files if not f.name.endswith('.tmp.npz')]
        game = None
        try:
            lines = (play / 'games.jsonl').read_text(encoding='utf-8').splitlines();game = json.loads(lines[-1]) if lines else None
        except OSError:pass
        minutes = (time.time() - r['t0']) / 60
        if r['proc'].returncode or not files:
            state['failed'] += 1;dest = out / 'failed' / play.name
            shutil.move(str(play), str(dest)) if not dest.exists() else None
            note(out, f'seed {seed}: no game file (exit {r["proc"].returncode}, status {(game or {}).get("status")}, winner {(game or {}).get("winner")}); '
                      f'kept in failed/ ({minutes:.1f} min)')
            return
        for f in files:os.replace(f, out / 'games' / f.name)
        state['finished'] += 1;state['games'] += len(files)
        row = dict(seed=seed, at=time.strftime('%Y-%m-%d %H:%M:%S'), snapshot=r['snapshot'].name, update=r['update'], hp=r['hp'], tactic=r['tactic'].name,
                   minutes=round(minutes, 1), winner=(game or {}).get('winner'), learner=(game or {}).get('focus'), final_hp=(game or {}).get('final_hp'),
                   search_seconds=(game or {}).get('search_seconds'), learn_rows=(game or {}).get('learn_rows'),
                   changed=sum(bool(d.get('changed')) for d in ((game or {}).get('decisions') or {}).get(str(1 - (game or {}).get('focus', 0)), [])))
        with open(out / 'history.jsonl', 'a', encoding='utf-8') as f:f.write(json.dumps(row, ensure_ascii=False) + '\n')
        shutil.rmtree(play, ignore_errors=True)
        note(out, f'seed {seed}: learner {"won" if row["winner"] == row["learner"] else "lost" if row["winner"] is not None else "-"} at {row["hp"]} HP '
                  f'(hp {row["final_hp"]}), {row["learn_rows"]} rows, opponent changed {row["changed"]} moves, {minutes:.1f} min, {r["snapshot"].name}')

    while True:
        stop = (out / 'stop.request').exists()
        if stop:
            for r in running.values():
                (r['play'] / 'stop.request').touch()
                if suspended:
                    for p in tf.tree(r['proc']):
                        try:p.resume()
                        except psutil.NoSuchProcess:pass
            deadline = time.time() + 600
            while any(r['proc'].poll() is None for r in running.values()) and time.time() < deadline:time.sleep(5)
            for seed, r in running.items():
                if r['proc'].poll() is None:
                    for p in reversed(tf.tree(r['proc'])):
                        try:p.kill()
                        except psutil.NoSuchProcess:pass
                shutil.rmtree(r['play'], ignore_errors=True)
            running.clear();suspended = False;save();note(out, 'stopped (stop.request)');break
        busy = tf.evaluating()
        if busy and not suspended and running:
            for r in running.values():
                for p in tf.tree(r['proc']):
                    try:p.suspend()
                    except psutil.NoSuchProcess:pass
            suspended = True;since = time.time();note(out, f'formal evaluation running -> {len(running)} games suspended')
        elif suspended and not busy:
            for r in running.values():
                for p in tf.tree(r['proc']):
                    try:p.resume()
                    except psutil.NoSuchProcess:pass
            suspended = False;note(out, f'evaluation over -> resumed after {(time.time() - since) / 60:.1f} min')
        for seed, r in list(running.items()):
            if r['proc'].poll() is not None:harvest(seed, r);del running[seed]
        if running and commit_free_gb() < args.kill_below_gb:
            seed = max(running, key=lambda k: running[k]['t0']);r = running.pop(seed)
            for p in reversed(tf.tree(r['proc'])):
                try:p.kill()
                except psutil.NoSuchProcess:pass
            try:r['proc'].wait(timeout=30)
            except subprocess.TimeoutExpired:pass
            shutil.rmtree(r['play'], ignore_errors=True)
            note(out, f'seed {seed}: dropped, memory commit {commit_free_gb():.1f} GB free < {args.kill_below_gb}')
        late = evening()
        if late and cpus:
            # games started before the evening began: onto the evening CPUs, below normal, until they finish
            for seed, r in running.items():
                if r.get('pinned'):continue
                for p in tf.tree(r['proc']):
                    try:p.cpu_affinity(cpus);p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):pass
                r['pinned'] = True;note(out, f'seed {seed}: weekday evening -> pinned to CPUs {cpus}, below normal')
        if not busy:
            allowed = args.evening_workers if late else args.workers
            while len(running) < allowed:
                try:status = json.loads((run / 'status.json').read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):status = {}
                why = None;loading = sum(time.time() - r['t0'] < 120 for r in running.values())
                if status.get('status') != 'training':why = f'trainer status {status.get("status")}'
                elif commit_free_gb() - loading * args.game_gb < args.min_commit_gb:
                    why = f'memory commit {commit_free_gb():.1f} GB free ({loading} games loading) < {args.min_commit_gb}'
                if why:
                    if quiet != why.split()[0]:note(out, f'not starting a game: {why}');quiet = why.split()[0]
                    break
                quiet = None
                snap, update = newest_snapshot(run, out, args.keep_snapshots, {str(r['snapshot']) for r in running.values()})
                if snap is None:break
                tactic = newest_tactic(run);hp = int(status['current_hp']);seed = state['next_seed'];state['next_seed'] += 1;state['launched'] += 1
                used = {r['slot'] for r in running.values()};slot = next(k for k in range(64) if k not in used)
                cpu = cpus[slot % len(cpus)] if cpus else 0;play = out / 'play' / str(seed)
                if play.exists():shutil.rmtree(play, ignore_errors=True)
                play.mkdir(parents=True)
                cmd = [str(tf.PY), '-X', 'utf8', str(tf.TACTICS), 'play', '--out', str(play), '--seeds', f'{seed}-{seed}', '--agents', 'learn,tactic',
                       '--hp', str(hp), '--checkpoint', str(snap), '--tactic-model', str(tactic), '--build', args.build, '--device', 'cpu', '--gpu-workers', '0',
                       '--seat-seconds', '86400', '--workers', '1', '--evening-workers', '1', '--evening-first-cpu', str(cpu), '--tactic-own-only',
                       '--learn-shaping', str(shaping)] + tf.TEACHER
                normal = args.day_priority == 'normal' and not late
                with open(play / 'tactics.log', 'ab') as log:
                    # 2026-11-30: CREATE_NO_WINDOW - the feed runs without a console, so without it every game opened a terminal window
                    proc = subprocess.Popen(cmd, cwd=str(SIM), stdout=log, stderr=subprocess.STDOUT,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                                            | (0 if normal else getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)))
                running[seed] = dict(proc=proc, slot=slot, play=play, snapshot=snap, update=update, tactic=tactic, hp=hp, t0=time.time(),
                                     at=time.strftime('%Y-%m-%d %H:%M:%S'), pinned=late)
                note(out, f'seed {seed}: started (slot {slot}, {snap.name}, {tactic.name}, {hp} HP{", normal priority" if normal else ""})')
        save();time.sleep(15)


if __name__ == '__main__':
    main()
