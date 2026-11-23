"""Is the game won this turn whatever the other seat answers?  -- 2026-11-20.

User: 「回放功能的勝率分析理論上是雙方都打到最好的勝率，所以當回合出現必死的情況應該就要0 和100% 了，除非有打錯，但目前勝率分析
在當回合必死的情況沒法做到」.  The replay viewer's win rate is a fitted estimate (each seat's own view, joined), not a
search, so it never says 100 %.  This is the search: both hands known (the recorded game restored from its private journal),
the seat to move tries every option, the other seat every answer it really has; the turn is a forced win when some line of
the mover wins before its turn ends against every answer.

  strict: wins that need a card drawn from a deck during the turn do not count (nobody can know the draw) -- 必殺
  actual: the true deck order is used as it lay -- "wins as the cards actually came"
A node / time cap gives 'unknown', never a guess.

    python forced_kill.py run  --out DIR [--only ID,ID] [--hp 4] [--nodes 200000] [--seconds 30]
        every finished human game recorded under the run's rules: at the first frame of each turn whose mover won in that
        turn, or whose other seat stood at --hp or less.  Writes DIR/turns.jsonl (resumable) and prints a summary.
Reads the archives and their private journals; writes nothing next to them.  Analysis only."""
import argparse
import collections
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


class Cap(Exception):
    pass


class Forced:
    """AND-OR search inside one turn of `seat` on the C++ engine (no network): OR at its decisions, AND at the other seat's."""

    # what the mover may do at a main decision, narrowest first (a proof found in a narrow search is a proof; only the widest
    # can say "no"): 0 attacks only; 1 also the cards that add or strengthen attacks, summons and opening a set card;
    # 2 every play; 3 everything (setting, discarding, releasing ...)
    LEVELS = (('attack', 'pass'), ('attack', 'pass', 'summon', 'start_operation', 'end_operation', 'boost'), ('attack', 'pass', 'summon', 'start_operation', 'end_operation', 'play'), None)
    BOOST = ('S5', 'C5', 'H5', 'D5', 'S4', 'C4', 'H4', 'S3', 'C3', 'D2', 'SK')  # 連擊 震盪 矛 惑心 喚醒 合體 儀式 回合掠奪

    def __init__(self, seat, nodes, seconds, strict, decks, level=3):
        self.seat = seat;self.cap = nodes;self.deadline = time.time() + seconds;self.strict = strict;self.decks = decks;self.level = level
        self.won = set();self.lost = set();self.path = set();self.nodes = 0;self.first = None

    def allowed(self, env, i, kind):
        allow = self.LEVELS[self.level]
        if allow is None or kind in allow:return True
        if kind == 'play' and 'boost' in allow:
            card = (env.option(i) or {}).get('card');return bool(card) and env.base(card) in self.BOOST
        return False

    def over(self, env, key0):
        return not env.live or (env.round, env.turn) != key0

    def win(self, env):
        if not self.strict:return True
        view = env.snapshot(self.seat);return [p.get('deck') for p in view['players']] == self.decks  # nothing was drawn on the way

    def run(self, env, key0, depth=0):
        w = env.winner
        if w is not None:return w == self.seat and self.win(env)
        if self.over(env, key0):return False
        key = env.key()
        if key in self.won:return True
        if key in self.lost or key in self.path:return False
        self.nodes += 1
        if self.nodes > self.cap or (not self.nodes % 512 and time.time() > self.deadline):raise Cap()
        mine = env.actor == self.seat;types = env.option_types();n = len(types)
        # the mover: attacks first, ending the turn last; the other seat: its real answers before 'pass'
        rank = (lambda i: (0 if types[i] == 'attack' else 2 if types[i] in ('end', 'pass') else 1)) if mine else (lambda i: (1 if types[i] == 'pass' else 0))
        order = sorted(range(n), key=rank);self.path.add(key);result = not mine
        if mine and env.phase == 'root':
            # ending the turn never wins; narrow: only the moves that attack or bring something to attack with (a proof found
            # this way is a proof; not finding one says nothing, the wide search follows)
            order = [i for i in order if types[i] != 'end' and self.allowed(env, i, types[i])]
        try:
            for j, i in enumerate(order):
                child = env.clone();child.advance(i);ok = self.run(child, key0, depth + 1)
                if mine and ok:
                    result = True
                    if depth == 0:self.first = types[i]
                    break
                if not mine and not ok:
                    result = False;break
        finally:
            self.path.discard(key)
        (self.won if result else self.lost).add(key)
        return result


def solve(xz, position, seat, nodes, seconds):
    """{'strict': True / False / None (cap), 'actual': ..., nodes, seconds, first move type}"""
    out = {};t0 = time.time()
    for name, strict in (('strict', True), ('actual', False)):
        out[name] = None;out[name + '_nodes'] = 0
        for level, share in ((0, .1), (1, .2), (2, .3), (3, .4)):  # narrow searches first; only the widest can say "no"
            env = xz.DuelEnv.from_position(position['world'], position['memories'], 0, seat, 4000);env.use_virtual_reveal_time();env.observation();env.clear_trace()
            if env.winner is not None or not env.live:break
            decks = [p.get('deck') for p in env.snapshot(seat)['players']];s = Forced(seat, nodes, seconds * share, strict, decks, level)
            try:found = bool(s.run(env, (env.round, env.turn)))
            except (Cap, RecursionError):found = None
            out[name + '_nodes'] += s.nodes
            if found:
                out[name] = True;out[name + '_first'] = s.first;out[name + '_how'] = level;break
            if level == 3:out[name] = found  # False: every line was tried; None: the cap
        if name == 'strict' and out[name]:out['actual'] = True;break  # a win without a draw is a win with the real deck too
    out['seconds'] = round(time.time() - t0, 2)
    return out


def run(args):
    from position_eval import Evaluator
    K = Evaluator(gpu_fraction=.05, build=Path(__file__).resolve().parents[1] / 'build_search1117')  # the search build: clone / key / advance
    for attr in ('clone', 'advance', 'key', 'option_types', 'from_position'):
        if not hasattr(K.xz_engine.DuelEnv, attr):raise RuntimeError(f'the engine build has no DuelEnv.{attr}')
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);shard, shards = (int(x) for x in args.shard.split('/'));path = out / f'turns-{shard}.jsonl';done = set()
    for old in out.glob('turns-*.jsonl'):
        for line in old.read_text(encoding='utf-8').splitlines():
            try:done.add(json.loads(line)['game'])
            except ValueError:pass
    sys.setrecursionlimit(100000);rows = [];retry = None
    if args.retry:  # only the turns an earlier run left open
        retry = set()
        for old in Path(args.retry).glob('turns-*.jsonl'):
            for line in old.read_text(encoding='utf-8').splitlines():
                r = json.loads(line)
                if not r.get('none') and not r.get('strict') and (r.get('strict') is None or r.get('actual') is None):retry.add((r['game'], r['frame']))
    for number, item in enumerate(K.games('both', args.only)):
        if number % shards != shard or item['id'][:16] in done:continue
        try:record, journal = K.load(item)
        except (FileNotFoundError, OSError, ValueError) as exc:
            print('skip', item['id'][:16], str(exc)[:80], flush=True);continue
        fr = record['frames'];segs = []
        for i, f in enumerate(fr):
            s = f['states'][0];key = (s['round'], s['turn'])
            if not segs or segs[-1][0] != key:segs.append([key, i, i])
            else:segs[-1][2] = i
            if s.get('winner') is not None:break
        want = {}
        for n, ((rnd, m), a, b) in enumerate(segs):
            s0 = fr[a]['states'][m];killed = n == len(segs) - 1 and record.get('winner') == m
            if retry is not None and (item['id'][:16], a) not in retry:continue
            if s0.get('winner') is None and (killed or s0['players'][1 - m]['hp'] <= args.hp):want[a] = (m, n, killed, [s0['players'][m]['hp'], s0['players'][1 - m]['hp']])
        if retry is not None and not want:continue
        try:events, positions = K.walk(record, journal, lambda ev, g: (want[ev['index']][0],) if ev['index'] in want else ())
        except Exception as exc:
            print('walk failed', item['id'][:16], type(exc).__name__, str(exc)[:120], flush=True);continue
        t0 = time.time();game_rows = []
        for (frame, seat), pos in sorted(positions.items()):
            m, n, killed, hp = want[frame];r = solve(K.xz_engine, pos, seat, args.nodes, args.seconds)
            game_rows.append(dict(game=item['id'][:16], version=record['game_version'], mode=record['mode'], frame=frame, turn=n, seat=seat, hp=hp, won_this_turn=bool(killed),
                                  won_game=record.get('winner') == seat, **r))
        with open(path, 'a', encoding='utf-8') as f:
            for r in game_rows:f.write(json.dumps(r, ensure_ascii=False) + '\n')
            if not game_rows:f.write(json.dumps(dict(game=item['id'][:16], none=True)) + '\n')
        rows += game_rows
        print(item['id'][:16], record['game_version'], record['mode'], len(game_rows), 'turns', sum(bool(r.get('strict')) for r in game_rows), 'forced',
              sum(r.get('strict') is None for r in game_rows), 'unknown', round(time.time() - t0), 's', flush=True)
    print('shard', args.shard, 'done', flush=True)


def summary(args):
    rows = [json.loads(l) for f in sorted(Path(args.out).glob('turns-*.jsonl')) for l in f.read_text(encoding='utf-8').splitlines() if l.strip()];rows = [r for r in rows if not r.get('none')]
    c = collections.Counter()
    for r in rows:
        kind = 'forced' if r.get('strict') else ('with the real draws' if r.get('actual') else ('unknown' if r.get('strict') is None or r.get('actual') is None else 'not forced'))
        c[('won this turn' if r['won_this_turn'] else 'did not win this turn', kind)] += 1
    print(len(rows), 'turns in', len({r['game'] for r in rows}), 'games')
    for k, v in sorted(c.items()):print(' ', k, v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('run', 'summary'));ap.add_argument('--out', required=True);ap.add_argument('--only', default=None)
    ap.add_argument('--hp', type=int, default=4);ap.add_argument('--nodes', type=int, default=200000);ap.add_argument('--seconds', type=float, default=30.)
    ap.add_argument('--retry', default=None, help='a folder of an earlier run: only its turns left unknown are searched again (with the caps given now)')
    ap.add_argument('--shard', default='0/1', help='I/N: this process takes every N-th game starting at I (run N processes side by side)')
    args = ap.parse_args();(run if args.command == 'run' else summary)(args)


if __name__ == '__main__':
    main()
