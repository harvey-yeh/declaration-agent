"""Keep a running job inside the weekday-evening CPU rule (18:00-02:00: all training together at most half of the CPU).

2026-11-25: the main run restarted alone uses about 15.5 of the 20 logical CPUs (50 s per update) and the trainer has no
evening logic of its own.  This watcher pins every process whose command line contains --match, and all their child
processes, to --cores logical CPUs starting at --first while kill_search.evening() is true, and gives them every CPU back
outside it.  The C++ runner's threads live inside the trainer process, so the mask covers them; child processes started
later are picked up on the next pass.  It touches nothing else and stops when <--stop> exists.

    anaconda python -X utf8 tools/evening_cap.py --match train_ygo.py --cores 10 --log runs/ygo04-rules1120/evening_cap.log
"""
import argparse, datetime, os, time
from pathlib import Path
import psutil


def evening(now=None):  # = kill_search.evening
    shifted = (now or datetime.datetime.now()) - datetime.timedelta(hours=2)
    return shifted.weekday() < 5 and shifted.hour >= 16


def targets(match):
    found = {}
    for p in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:  # python processes only: a shell whose command line merely mentions the script is not the job
            if p.pid != os.getpid() and 'python' in (p.info['name'] or '').lower() and match in ' '.join(p.info['cmdline'] or ()):
                found[p.pid] = p
                for c in p.children(recursive=True):found[c.pid] = c
        except (psutil.NoSuchProcess, psutil.AccessDenied):pass
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--match', default='train_ygo.py');ap.add_argument('--cores', type=int, default=10);ap.add_argument('--first', type=int, default=0)
    ap.add_argument('--interval', type=float, default=60);ap.add_argument('--log', type=Path, required=True)
    ap.add_argument('--stop', type=Path, help='stop file (default: <log>.stop)');ap.add_argument('--once', action='store_true')
    ap.add_argument('--mode', choices=('auto', 'evening', 'day'), default='auto', help='testing: force one side')
    a = ap.parse_args();stop = a.stop or a.log.with_suffix('.stop');total = psutil.cpu_count()
    allowed = list(range(a.first, min(total, a.first + a.cores)));every = list(range(total));last = None
    if not a.once:a.log.with_suffix('.pid').write_text(str(os.getpid()), encoding='utf-8')

    def note(s):
        with a.log.open('a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {s}\n')
    note(f'start: match {a.match!r}, evening cores {allowed[0]}-{allowed[-1]} of {total}')
    while not stop.exists():
        night = evening() if a.mode == 'auto' else a.mode == 'evening'
        want = allowed if night else every;changed = 0;procs = targets(a.match)
        for p in procs.values():
            try:
                if p.cpu_affinity() != want:p.cpu_affinity(want);changed += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):pass
        mode = 'evening' if night else 'day'
        if mode != last or changed:note(f'{mode}: {len(procs)} processes, {changed} re-pinned to {len(want)} CPUs');last = mode
        if a.once:break
        time.sleep(a.interval)
    note('stopped')


if __name__ == '__main__':
    main()
