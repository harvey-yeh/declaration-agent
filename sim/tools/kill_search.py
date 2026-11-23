"""Kill search from human pre-kill positions (2026-11-17; user: 「照預設開始先把程式寫好，我說開始在開始」).

Question: from the turn a human started the final wave (pool stage 0) or 1-2 own turns before it (stage 1), is there a
line that kills within 1..3 own turns, and does the model find it?  For every pool position the hidden cards are
resampled from the human's own view (rl_duel.midgame.sample_position, the information-safe sampler of the midgame
course) into K worlds.  In each world:
  * search: every option of the human seat is tried, depth first, with iterative deepening over own turns 1..max (the
    first depth with a kill is the fastest kill).  The other seat is the frozen model (argmax; its network memory
    starts from zero at the position and is carried along every branch).  Own decisions include the human seat's
    answers in the other player's turn.  In a response window 'pass' is tried first and 'start_operation' last (order
    only: every option is still tried).  A position already searched without a kill at the same own-turn depth is not
    searched again (same game state; public memories and network memories are ignored there, so a merge can only hide
    a kill, never invent one).  A cap on own decisions (and on seconds) per world marks the world 'cap', not 'none'.
  * a kill line is replayed from a fresh copy of the world and must kill again ('verified').
  * the model plays the same world itself (argmax on both seats): does it win, and in which own turn.
Anchor (default since 2026-11-18, the user's idea): the model's own game is played first in each (fixed-seed) world;
if it kills in own turn k, only own turns 1..k-1 are searched (iterative deepening stops at the first kill, so a found
line is strictly faster than the model; nothing from turn k on is ever searched); k = 1 needs no search at all
('model_first'); a world the model does not win is searched up to --max-turns.  Every depth also counts how many
lines ran out of own turns and how many later own turns were opened, to measure what one more own turn costs.
Per position, every verified line is then replayed in the position's other worlds by what it does (cards the human
can see by name, unseen cards by slot; response windows the line never met are let pass).  The best single line's
share of worlds is a lower bound for a player who only sees their own cards; the share of worlds with any kill an
upper bound (inside one world the search knows that world's hidden cards and deck order).

One task = one position: its worlds advance together in one process and the model's decisions of all of them are
inferred as one batch (the same argmax policy; batching can only move float rounding).

Analysis only: trains nothing, not a formal win rate, no imitation material, never in the training report.

  kill_search.py check   [--out DIR]                 self-tests (clone/fingerprint determinism, model play vs Runner,
                                                     a small search twice, merge on/off) -- writes OUT/check.json
  kill_search.py run     [--out DIR] [options]       the search (resumable per position; OUT/stop.request stops it)
  kill_search.py summary [--out DIR]                 OUT/summary.json and OUT/summary.md from the result files
"""
import argparse
import collections
import concurrent.futures as cf
import datetime
import gzip
import hashlib
import json
import math
import multiprocessing
import os
import random
import shutil
import sys
import time
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]; PROTO = SIM.parent / 'prototype'
RUN = SIM / 'runs' / 'ygo04-rules1120'
DEFAULT_OUT = RUN / 'diagnostics' / 'kill-search-anchor-20261118'
PLAIN_OUT = RUN / 'diagnostics' / 'kill-search-20261117'  # --anchor none
DEFAULT_POOL = PROTO / 'ai_lab' / 'midgame' / 'pool-v7-prekill-rules1150'
DEFAULT_BUILD = SIM / 'build_search1117'
DEFAULT_CHECKPOINT = RUN / 'checkpoints' / 'ema-013516.pt'
PROTOCOL = 'kill-search-v2'  # v2 (2026-11-18): anchor on the model's own kill, leaf / turn-start counts per depth
ACTS = ('play', 'summon', 'set', 'attack', 'release_domain', 'discard_equip', 'revert')
G = {}  # per-process state (worker or main): modules, model, positions


# ---------------------------------------------------------------- setup
def setup(cfg, model=True):
    """Rules copy first on sys.path, the search build, the frozen model.  Called once per process."""
    if G.get('ready'):return
    sys.setrecursionlimit(200000)  # nested generators along a search line (search_position runs on a large stack)
    rules = cfg['rules']
    os.environ['XUANZHAN_RULES_DIR'] = rules; os.environ['XZ_ENGINE_BUILD'] = cfg['build']
    os.environ.setdefault('OMP_NUM_THREADS', '1')
    sys.path[:0] = [rules, str(SIM), str(PROTO)]
    import engine  # noqa: F401  (the run's rules copy)
    if Path(engine.__file__).resolve().parent != Path(rules).resolve():raise RuntimeError('The live engine shadowed the rules copy')
    import numpy as np
    import torch
    import ygo_trainer as yt
    import xz_engine
    from rl_duel.midgame import sample_position
    from tools.paired_eval import lower_priority
    if Path(xz_engine.__file__).resolve().parent != Path(cfg['build']).resolve():raise RuntimeError(f'xz_engine loaded from {xz_engine.__file__}')
    for attr in ('clone', 'advance', 'features', 'key', 'option_types'):
        if not hasattr(xz_engine.DuelEnv, attr):raise RuntimeError(f'{cfg["build"]} has no DuelEnv.{attr}: build sim/build_search1117')
    lower_priority(); torch.set_num_threads(1)
    G.update(np=np, torch=torch, yt=yt, xz=xz_engine, sample_position=sample_position, cfg=cfg)
    if model:
        from rl_duel.checkpoint import load
        device = torch.device(cfg['device'] if cfg['device'] != 'cuda' or torch.cuda.is_available() else 'cpu')
        if device.type == 'cuda':torch.cuda.set_per_process_memory_fraction(cfg['gpu_fraction'])
        net, payload = load(cfg['checkpoint'], strict_engine=False); net.to(device).eval()
        G.update(model=net, device=device, memory_size=getattr(net, 'memory', 0) or 0, update=payload['progress']['updates'])
    G['positions'] = {p['id']: p for p in load_pool(cfg['pool'])}
    G['ready'] = True


def load_pool(pool):
    with gzip.open(Path(pool) / 'positions.private.json.gz', 'rt', encoding='utf-8') as f:data = json.load(f)
    return data['positions'] if isinstance(data, dict) else data


def worker_init(cfg, counter=None):
    """The first cfg['gpu_workers'] worker processes infer on the GPU, the others on the CPU (the GPU is shared)."""
    cfg = dict(cfg)
    if counter is not None:
        with counter.get_lock():
            index = counter.value;counter.value += 1
        if cfg['device'] == 'cuda' and index >= cfg.get('gpu_workers', 3):cfg['device'] = 'cpu'
    setup(cfg)


def stop_requested():
    return (Path(G['cfg']['out']) / 'stop.request').exists()


# ---------------------------------------------------------------- the model's decisions, batched across worlds
class Cap(Exception):
    pass


class Stopped(Exception):
    pass


def zeros():
    size = G['memory_size']
    if not size:return None
    t = G['torch'].zeros(1, size, device=G['device']);return (t, t.clone())


def net(env, memory):
    """Generator step: the frozen model chooses at env's pending decision (argmax) -- the driver infers it in a batch."""
    state, actions = env.features()
    choice, new = yield (state, actions, memory)
    env.advance(choice)
    return new


def drive(jobs):
    """Run generators {name: gen} to completion; their model requests are inferred together.  Returns {name: value}."""
    np = G['np'];torch = G['torch'];yt = G['yt'];pending = {};done = {}
    def step(name, value=None, first=False):
        try:pending[name] = next(jobs[name]) if first else jobs[name].send(value)
        except StopIteration as stop:
            done[name] = stop.value;pending.pop(name, None)
    for name in list(jobs):step(name, first=True)
    while pending:
        names = list(pending);reqs = [pending[n] for n in names];counts = [r[1].shape[0] for r in reqs]
        memory = None
        if reqs[0][2] is not None:memory = (torch.cat([r[2][0] for r in reqs]), torch.cat([r[2][1] for r in reqs]))
        out = yt.infer(G['model'], np.stack([r[0] for r in reqs]), np.concatenate([r[1] for r in reqs]), counts, deterministic=True, memory=memory)
        choices = out[0];new = out[3] if memory is not None else None
        for k, name in enumerate(names):
            step(name, (int(choices[k]), (new[0][k:k + 1].clone(), new[1][k:k + 1].clone()) if new is not None else None))
    return done


# ---------------------------------------------------------------- one world
def sync(env, seat, t):
    """t = ((round, turn), own turn index): the index grows when a new turn of `seat` starts."""
    key = (env.round, env.turn)
    if key == t[0]:return t
    return (key, t[1] + 1 if env.turn == seat else t[1])


def start(env, seat):
    return ((env.round, env.turn), 1 if env.turn == seat else 0)


def past(env, seat, t, depth):
    """Own turn `depth` is over: the other player's turn after it, or a later own turn (the other turn was skipped)."""
    return t[1] > depth or (env.turn != seat and t[1] >= depth)


def kill_depth(env, seat, t):
    """Own-turn depth of a finished game won by `seat`: k inside own turn k, k + 0.5 in the other turn after it."""
    return t[1] if env.turn == seat else t[1] + .5


def order(env):
    """Every option, 'pass' first and 'start_operation' last (search order only)."""
    types = env.option_types();n = len(types)
    first = [i for i in range(n) if types[i] == 'pass'];last = [i for i in range(n) if types[i] == 'start_operation']
    return first + [i for i in range(n) if types[i] not in ('pass', 'start_operation')] + last


MAX_LINE = 1500  # own decisions on one line; deeper is a 'cap' (a guard: cycles are cut separately)


class Search:
    def __init__(self, seat, depth, cap, deadline, merge=True):
        self.seat = seat; self.depth = depth; self.cap = cap; self.deadline = deadline; self.merge = merge
        self.failed = set(); self.path = set(); self.nodes = 0; self.merged = 0; self.cycles = 0; self.network_calls = 0
        # size of one more own turn: lines that ran out of own turns (leaves) and first decisions of a later own turn
        self.leaf_visits = 0; self.leaves = set(); self.start_visits = 0; self.starts = set()

    def run(self, env, memory, t, line):
        seat = self.seat; entry = t[1]
        while True:
            w = env.winner
            if w is not None:return list(line) if w == seat else None
            if not env.live:return None
            if past(env, seat, t, self.depth):
                self.leaf_visits += 1; self.leaves.add(env.key()); return None
            if env.actor != seat:
                memory = yield from net(env, memory); self.network_calls += 1; t = sync(env, seat, t); continue
            break
        self.nodes += 1
        if self.nodes > self.cap:raise Cap('nodes')
        if len(line) > MAX_LINE:raise Cap('line')
        if not self.nodes % 1024:
            if time.time() > self.deadline:raise Cap('seconds')
            if stop_requested():raise Stopped()
        key = (env.key(), t[1])
        if t[1] > entry:self.start_visits += 1; self.starts.add(key)  # first own decision of a later own turn on this line
        if key in self.path:self.cycles += 1;return None  # back to a position of this very line (e.g. set, then take back)
        if self.merge and key in self.failed:self.merged += 1;return None
        self.path.add(key)
        try:
            options = order(env)
            for n, i in enumerate(options):
                child = env.clone() if n < len(options) - 1 else env  # the last option reuses this node's copy
                child.advance(i)
                found = yield from self.run(child, memory, sync(child, seat, t), line + [i])
                if found is not None:return found
        finally:
            self.path.discard(key)
        if self.merge:self.failed.add(key)
        return None


def visible(env, seat):
    """Card id -> 'owner:code' for every card `seat` can see by name now."""
    view = env.snapshot(seat);out = {}
    for owner, p in enumerate(view['players']):
        for zone, cards in p.items():
            if not isinstance(cards, list):continue
            for c in cards:
                if isinstance(c, dict) and c.get('id') and c.get('base'):out[c['id']] = f'{owner}:{c["base"]}'
    for f in view.get('stack') or []:
        if f.get('card') and f.get('base') and f['card'] not in out:out[f['card']] = f'{f.get("actor")}:{f["base"]}'
    return out


def canon(value, seen, env):
    if isinstance(value, str):
        return (seen.get(value) or 'slot:' + value) if env.base(value) is not None else value
    if isinstance(value, list):return [canon(v, seen, env) for v in value]
    if isinstance(value, dict):return {k: canon(v, seen, env) for k, v in value.items() if not str(k).startswith('_')}
    return value


def describe(env, index, seen):
    option = env.option(index);d = canon(option, seen, env)
    if option.get('type') == 'pick_prompt':
        prompt = env.prompt() or {};choices = prompt.get('options') or [];k = option.get('_index')
        d['value'] = canon(choices[k].get('value'), seen, env) if isinstance(k, int) and k < len(choices) else None
    return json.dumps(d, sort_keys=True, ensure_ascii=False)


def act_of(env, index, seen):
    """('play', 'S5') for an own root action that uses a card, else None."""
    if env.phase != 'root':return None
    o = env.option(index)
    if o.get('type') not in ACTS:return None
    card = o.get('card');return (o['type'], (seen.get(card) or '?').split(':')[-1] if isinstance(card, str) else None)


def replay(env, seat, depth, line=None, descriptors=None):
    """Generator: follow a line from env (indices in the world it came from, or descriptors in another world); the
    model plays the other seat from zero memory.  Returns dict(killed, depth, descriptors, acts, broken)."""
    memory = zeros();t = start(env, seat);queue = list(line if line is not None else descriptors);taken = [];acts = []
    while True:
        w = env.winner
        if w is not None:
            d = kill_depth(env, seat, t)
            return dict(killed=w == seat and d <= depth, depth=d if w == seat else None, descriptors=taken, acts=acts, broken=False)
        if not env.live or past(env, seat, t, depth):
            return dict(killed=False, depth=None, descriptors=taken, acts=acts, broken=False)
        if env.actor != seat:
            memory = yield from net(env, memory);t = sync(env, seat, t);continue
        seen = visible(env, seat)
        if line is not None:
            if not queue:return dict(killed=False, depth=None, descriptors=taken, acts=acts, broken=True)
            index = queue.pop(0)
        else:
            names = [describe(env, i, seen) for i in range(env.n_options)]
            if queue and queue[0] in names:index = names.index(queue.pop(0))
            else:
                types = env.option_types();passing = types.index('pass') if 'pass' in types else None
                if passing is None:return dict(killed=False, depth=None, descriptors=taken, acts=acts, broken=True)
                index = passing  # a response window the line never met: let it pass
        taken.append(describe(env, index, seen));a = act_of(env, index, seen)
        if a:acts.append(a)
        env.advance(index);t = sync(env, seat, t)


def play_model(env, seat, limit=4000):
    """Generator: the model on both seats (argmax, memories from zero) until the game ends."""
    memories = [zeros(), zeros()];t = start(env, seat);n = 0
    while env.live and env.winner is None and n < limit:
        a = env.actor;memories[a] = yield from net(env, memories[a]);t = sync(env, seat, t);n += 1
    w = env.winner
    return dict(winner=w, won=w == seat, depth=kill_depth(env, seat, t) if w == seat else None, decisions=n, hp=list(env.hp))


def world_env(sampled, seed, seat):
    env = G['xz'].DuelEnv.from_position(sampled['world'], sampled['memories'], seed, seat, 4000)
    env.use_virtual_reveal_time();env.observation();env.clear_trace()
    return env


def anchor_of(model):
    """Own turns worth searching when the model's own game is the anchor: only kills strictly before the model's.
    The model kills in own turn k (or in the other turn after it, k + 0.5) -> own turns 1..ceil(k) - 1.  None: no win."""
    if not model['won'] or model['depth'] is None:return None
    return math.ceil(model['depth']) - 1


def world_job(position, seed, sampled, settings):
    """Generator for one world: (anchor: the model's own game first) iterative deepening search, verification, the
    model's own game."""
    seat = position['actor'];t0 = time.time();depths = [];kill = None;model = None;anchor = None;top = settings['max_turns']
    out = dict(id=position['id'], seed=seed, stage=position['stage'], split=position['split'], seat=seat, protocol=PROTOCOL,
               turns_before_wave=position.get('turns_before_wave'))
    if settings.get('anchor'):
        model = yield from play_model(world_env(sampled, seed, seat), seat);anchor = anchor_of(model)
        if anchor is not None:top = anchor  # the user's anchor (2026-11-18): turns from the model's kill on are never searched
        out.update(anchor=anchor, model_seconds=round(time.time() - t0, 1))
    out['top'] = top;deadline = time.time() + settings['seconds']
    try:
        for depth in range(1, top + 1):
            s = Search(seat, depth, settings['cap'], deadline, merge=settings['merge']);t1 = time.time()
            root = world_env(sampled, seed, seat)
            try:
                line = yield from s.run(root, zeros(), start(root, seat), []);status = 'kill' if line is not None else 'none'
            except Cap as exc:
                line = None;status = 'cap:' + str(exc)
            depths.append(dict(depth=depth, status=status, nodes=s.nodes, merged=s.merged, cycles=s.cycles, network_calls=s.network_calls,
                               seconds=round(time.time() - t1, 2), leaf_visits=s.leaf_visits, distinct_leaves=len(s.leaves),
                               start_visits=s.start_visits, distinct_starts=len(s.starts)))
            if line is not None:
                check = yield from replay(world_env(sampled, seed, seat), seat, depth, line=line)
                kill = dict(depth=depth, line=line, verified=check['killed'], kill_depth=check['depth'], descriptors=check['descriptors'],
                            acts=check['acts'], first=check['descriptors'][0] if check['descriptors'] else None)
                break
            if status.startswith('cap'):break
    except Stopped:
        out.update(status='stopped');return out
    if model is None:model = yield from play_model(world_env(sampled, seed, seat), seat)
    status = 'kill' if kill else ('cap' if depths and depths[-1]['status'].startswith('cap') else 'none')
    if settings.get('anchor') and top == 0:status = 'model_first'  # the model kills in its first own turn: nothing can be faster
    out.update(status=status, depths=depths, kill=kill, model=model, seconds=round(time.time() - t0, 1))
    return out


def transfer_lines(results):
    """Distinct verified kill lines of one position's worlds."""
    lines = [];seen = set()
    for r in sorted(results, key=lambda r: r['seed']):
        k = r.get('kill')
        if not k or not k.get('verified'):continue
        key = tuple(k['descriptors'])
        if key in seen:continue
        seen.add(key);lines.append(dict(index=len(lines), seed=r['seed'], depth=k['depth'], descriptors=k['descriptors']))
    return lines


def transfer_job(position, seed, sampled, lines):
    seat = position['actor'];results = []
    for line in lines:
        r = yield from replay(world_env(sampled, seed, seat), seat, line['depth'], descriptors=line['descriptors'])
        results.append(dict(line=line['index'], killed=r['killed'], broken=r['broken'], depth=r['depth']))
    return dict(id=position['id'], seed=seed, status='done', results=results)


def big_stack(fn, *args):
    """Run fn in a thread with a large stack: a line of a few hundred own decisions nests that many generators."""
    import threading
    box = {}
    def target():
        try:box['value'] = fn(*args)
        except BaseException as exc:box['error'] = exc
    old = threading.stack_size(128 * 1024 * 1024)  # Windows allows at most 256 MB
    try:
        thread = threading.Thread(target=target, daemon=True);thread.start()
    finally:
        threading.stack_size(old)
    thread.join()
    if 'error' in box:raise box['error']
    return box['value']


def search_position(task):
    """One position: all its worlds searched together, then every verified line replayed in every world."""
    return big_stack(_search_position, task)


def _search_position(task):
    cfg = G['cfg'];position = G['positions'][task['id']]
    settings = dict(max_turns=task.get('max_turns', cfg['max_turns']), cap=task.get('cap', cfg['node_cap']),
                    seconds=task.get('seconds', cfg['world_seconds']), merge=task.get('merge', True),
                    anchor=task.get('anchor', cfg.get('anchor') == 'model'))
    worlds = {};errors = []
    for seed in task['seeds']:
        try:worlds[seed] = G['sample_position'](position, seed)
        except Exception as exc:
            errors.append(dict(id=position['id'], seed=seed, stage=position['stage'], split=position['split'], status='sample_error',
                               error=f'{type(exc).__name__}: {exc}', protocol=PROTOCOL))
    t0 = time.time()
    results = drive({seed: world_job(position, seed, sampled, settings) for seed, sampled in worlds.items()})
    if any(r['status'] == 'stopped' for r in results.values()):return dict(id=position['id'], status='stopped')
    lines = transfer_lines(results.values());moved = []
    if lines:
        moved = list(drive({seed: transfer_job(position, seed, sampled, lines) for seed, sampled in worlds.items()}).values())
    return dict(id=position['id'], status='done', worlds=errors + [results[s] for s in sorted(results)], transfer=sorted(moved, key=lambda m: m['seed']),
                lines=len(lines), seconds=round(time.time() - t0, 1), device=str(G['device']))


# ---------------------------------------------------------------- driver
def evening(now=None):
    """Weekday evening 18:00-02:00 (the 50 % CPU rule): shifted two hours back it is 16:00-24:00 of a weekday."""
    shifted = (now or datetime.datetime.now()) - datetime.timedelta(hours=2)
    return shifted.weekday() < 5 and shifted.hour >= 16


def read_jsonl(path):
    if not path.exists():return []
    out = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            try:out.append(json.loads(line))
            except ValueError:pass
    return out


def append_jsonl(path, items):
    with open(path, 'a', encoding='utf-8') as f:
        for item in items:f.write(json.dumps(item, ensure_ascii=False) + '\n')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):h.update(block)
    return h.hexdigest()


def config(args):
    """OUT/config.json: written on the first run, then fixed (a resumed run must use the same settings)."""
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);path = out / 'config.json'
    if path.exists():
        cfg = json.loads(path.read_text(encoding='utf-8'))
        cfg.update(workers=args.workers, evening_workers=args.evening_workers, gpu_workers=args.gpu_workers, out=str(out))  # pacing may change
        return cfg
    status = json.loads((RUN / 'status.json').read_text(encoding='utf-8-sig'))
    frozen = out / ('model-' + Path(args.checkpoint).name)
    if not frozen.exists():shutil.copy2(args.checkpoint, frozen)
    worlds = {int(k): int(v) for k, v in (item.split(':') for item in args.worlds.split(','))}
    cfg = dict(protocol=PROTOCOL, created=time.strftime('%Y-%m-%d %H:%M:%S'), rules=status['rules']['directory'], rules_version=status['rules']['version'],
               build=str(Path(args.build).resolve()), checkpoint=str(frozen), checkpoint_source=str(args.checkpoint), checkpoint_sha256=sha256(frozen),
               pool=str(Path(args.pool).resolve()), stages=sorted(worlds), worlds=worlds, max_turns=args.max_turns, node_cap=args.node_cap,
               world_seconds=args.world_seconds, device=args.device, gpu_fraction=args.gpu_fraction, workers=args.workers,
               evening_workers=args.evening_workers, gpu_workers=args.gpu_workers, out=str(out), only=args.only, anchor=args.anchor,
               opponent='frozen model, argmax, memory from zero',
               trains_nothing=True, not_formal_win_rate=True, no_imitation=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    return cfg


def plan(cfg):
    stages = {int(s) for s in cfg['stages']};worlds = {int(k): v for k, v in cfg['worlds'].items()}
    positions = [p for p in load_pool(cfg['pool']) if p['stage'] in stages]
    if cfg.get('only'):
        wanted = set(cfg['only'].split(','));positions = [p for p in positions if p['id'] in wanted]
    return [(p['id'], list(range(1, worlds[p['stage']] + 1))) for p in sorted(positions, key=lambda p: (p['stage'], p['id']))]


def run(args):
    cfg = config(args);out = Path(cfg['out']);worlds_file = out / 'worlds.jsonl';transfer_file = out / 'transfer.jsonl'
    if (out / 'stop.request').exists():raise SystemExit(f'{out / "stop.request"} exists: delete it to run')
    tasks = plan(cfg);done = {r['id'] for r in read_jsonl(worlds_file)}
    pending = collections.deque((pid, seeds) for pid, seeds in tasks if pid not in done)
    log = out / 'run.log';started = time.time();finished = 0
    def note(text):
        with open(log, 'a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}\n')
    note(f'run: {len(tasks)} positions planned, {len(done)} already done, workers {cfg["workers"]} (evening {cfg["evening_workers"]})')
    ctx = multiprocessing.get_context('spawn');running = {};counter = ctx.Value('i', 0)
    with cf.ProcessPoolExecutor(max_workers=max(cfg['workers'], cfg['evening_workers']), mp_context=ctx, initializer=worker_init,
                                initargs=(cfg, counter)) as pool:
        while pending or running:
            stop = (out / 'stop.request').exists()
            allowed = cfg['evening_workers'] if evening() else cfg['workers']
            while pending and not stop and len(running) < allowed:
                pid, seeds = pending.popleft();running[pool.submit(search_position, dict(id=pid, seeds=seeds))] = pid
            if not running:break
            complete, _ = cf.wait(list(running), timeout=30, return_when=cf.FIRST_COMPLETED)
            for f in complete:
                pid = running.pop(f)
                try:result = f.result()
                except Exception as exc:
                    note(f'{pid} failed: {type(exc).__name__}: {exc}');continue
                if result.get('status') != 'done':note(f'{pid} {result.get("status")}');continue
                append_jsonl(worlds_file, result['worlds']);append_jsonl(transfer_file, result['transfer']);finished += 1
                note(f'{pid}: {sum(1 for w in result["worlds"] if w["status"] == "kill")}/{len(result["worlds"])} worlds with a kill, '
                     f'{result["lines"]} lines, {result["seconds"]} s on {result.get("device")}')
            hours = (time.time() - started) / 3600
            (out / 'progress.json').write_text(json.dumps(dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), positions_done=len(tasks) - len(pending) - len(running),
                                                               planned=len(tasks), running=len(running), queued=len(pending),
                                                               positions_per_hour=round(finished / hours, 2) if hours > 0 else None,
                                                               stop_requested=stop), ensure_ascii=False, indent=1), encoding='utf-8')
            if stop and not running:break
    note(f'run ended: {len({r["id"] for r in read_jsonl(worlds_file)})}/{len(tasks)} positions' + (' (stop.request)' if (out / 'stop.request').exists() else ''))
    summary(cfg)


# ---------------------------------------------------------------- summary
def summary(cfg):
    out = Path(cfg['out']);worlds = read_jsonl(out / 'worlds.jsonl');moves = read_jsonl(out / 'transfer.jsonl')
    positions = {p['id']: p for p in load_pool(cfg['pool'])}
    rows = collections.defaultdict(list)
    for r in worlds:rows[r['id']].append(r)
    transfers = collections.defaultdict(list)
    for m in moves:transfers[m['id']].append(m)
    per_position = [];stages = collections.defaultdict(collections.Counter);combos = collections.defaultdict(collections.Counter)
    firsts = collections.defaultdict(collections.Counter);anchored = collections.defaultdict(list)
    for pid, rs in sorted(rows.items(), key=lambda kv: (positions[kv[0]]['stage'], kv[0])):
        stage = positions[pid]['stage'];ok = [r for r in rs if r['status'] in ('kill', 'none', 'cap', 'model_first')]
        anchored[stage] += [r for r in ok if 'anchor' in r]
        kills = [r for r in ok if r['kill'] and r['kill']['verified']];caps = [r for r in ok if r['status'] == 'cap']
        lines = transfer_lines(rs);best = None
        if lines and transfers.get(pid):
            share = collections.Counter()
            for m in transfers[pid]:
                for x in m.get('results') or []:share[x['line']] += bool(x['killed'])
            best = max(share.values()) / len(ok) if ok else None
        model_in = [r for r in kills if r['model']['won'] and r['model']['depth'] is not None and r['model']['depth'] <= r['kill']['depth']]
        model_any = [r for r in kills if r['model']['won'] and r['model']['depth'] is not None and r['model']['depth'] <= cfg['max_turns']]
        depth_counts = collections.Counter(r['kill']['depth'] for r in kills)
        item = dict(id=pid, stage=stage, split=positions[pid]['split'], worlds=len(ok), sample_errors=len(rs) - len(ok), kill_worlds=len(kills),
                    cap_worlds=len(caps), upper=round(len(kills) / len(ok), 3) if ok else None, lower=round(best, 3) if best is not None else None,
                    kill_depths={str(k): v for k, v in sorted(depth_counts.items())},
                    model_kills_as_fast=len(model_in), model_kills_within_max=len(model_any),
                    model_wins=sum(r['model']['won'] for r in ok), turns_before_wave=positions[pid].get('turns_before_wave'),
                    unverified=sum(1 for r in ok if r['kill'] and not r['kill']['verified']))
        if any('anchor' in r for r in ok):
            item.update(anchor_stats([r for r in ok if 'anchor' in r], brief=True))
        per_position.append(item)
        c = stages[stage]
        c['positions'] += 1;c['worlds'] += len(ok);c['kill_worlds'] += len(kills);c['cap_worlds'] += len(caps)
        c['model_as_fast'] += len(model_in);c['model_within_max'] += len(model_any);c['model_wins'] += item['model_wins'];c['unverified'] += item['unverified']
        for d, v in depth_counts.items():c[f'kill_depth_{d}'] += v
        for r in kills:
            cards = sorted({a[1] for a in r['kill']['acts'] if a[1]})
            combos[stage][' + '.join(cards) or '(不出牌)'] += 1
            if r['kill']['acts']:firsts[stage]['%s %s' % tuple(r['kill']['acts'][0])] += 1
    result = dict(protocol=PROTOCOL, updated=time.strftime('%Y-%m-%d %H:%M:%S'), config={k: v for k, v in cfg.items() if k != 'out'},
                  stages={str(k): dict(v) for k, v in sorted(stages.items())}, positions=per_position,
                  combos={str(k): v.most_common(30) for k, v in combos.items()}, first_actions={str(k): v.most_common(20) for k, v in firsts.items()})
    if any(anchored.values()):result['anchor'] = {str(s): anchor_stats(rs) for s, rs in sorted(anchored.items()) if rs}
    (out / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'summary.md').write_text(markdown(result, cfg), encoding='utf-8')
    return result


def quantiles(values):
    if not values:return None
    v = sorted(values);at = lambda q: v[min(len(v) - 1, int(q * (len(v) - 1) + .5))]
    return dict(n=len(v), median=round(at(.5), 1), p90=round(at(.9), 1), max=round(v[-1], 1), total=round(sum(v), 1))


def anchor_stats(rs, brief=False):
    """Anchored worlds: the model's own kill sets the bound (own turns before it).  Outcome per world:
    model_first (the model kills in its first own turn), fastest (the search proved nothing kills earlier), faster (a
    verified earlier kill), cap (not finished), no_anchor (the model did not win: searched up to max_turns)."""
    out = collections.Counter();saved = collections.Counter();timing = collections.defaultdict(list);estimates = []
    for r in rs:
        a = r.get('anchor');k = r.get('kill')
        if a is None:out['no_anchor'] += 1
        # A replayed kill in the other player's turn right after own turn k (k + 0.5: they died before acting, e.g. a
        # domain released at the end of the turn) is not 'verified' for depth k, but it still beats a model kill later.
        late = bool(k and not k.get('verified') and k.get('kill_depth') is not None and k['kill_depth'] == k['depth'] + .5
                    and (a is None or k['kill_depth'] < r['model']['depth']))
        if r['status'] == 'model_first':out['model_first'] += 1
        elif k and (k.get('verified') or late):
            out['faster'] += 1;out['faster_at_turn_change'] += late
            if a is not None and k.get('kill_depth') is not None:saved[f'{r["model"]["depth"] - k["kill_depth"]:g}'] += 1
        elif k:out['kill_not_reproduced'] += 1
        elif r['status'] == 'cap':out['cap'] += 1
        elif a is not None:out['fastest'] += 1
        else:out['none_no_anchor'] += 1
        if k and not k.get('verified'):out['unverified'] += 1
        if brief:continue
        bucket = 'no_anchor' if a is None else (str(a) if a < 3 else '3+')
        timing[bucket].append(r['seconds'] - r.get('model_seconds', 0))
        timing['all'].append(r['seconds'])
        d = {x['depth']: x for x in r.get('depths') or []}
        if 1 in d and 2 in d and d[1]['status'] == 'none' and d[2]['status'].startswith('cap') and d[2].get('start_visits'):
            # one more own turn: every line that ran out of own turns at depth 1 opens an own turn 2 at depth 2
            estimates.append(dict(id=r['id'], seed=r['seed'], depth1_seconds=d[1]['seconds'], depth1_leaf_visits=d[1]['leaf_visits'],
                                  depth2_seconds=d[2]['seconds'], depth2_turn2_starts=d[2]['start_visits'],
                                  depth2_full_hours=round(d[2]['seconds'] * d[1]['leaf_visits'] / d[2]['start_visits'] / 3600, 1)))
    if brief:return {f'anchor_{k}': v for k, v in out.items()}
    return dict(worlds=len(rs), outcome=dict(out), turns_saved=dict(saved), search_seconds={k: quantiles(v) for k, v in timing.items()},
                depth2_estimates=estimates)


def pct(a, b):
    return f'{a}/{b}（{a / b:.0%}）' if b else '—'


def anchor_markdown(result, cfg):
    lines = ['', '## 以模型自己打的回合數當上限（錨定，2026-11-18）', '',
             '每個世界先讓模型自己打（兩邊都選機率最高的一步），它在第 k 個自己的回合打死，就只搜第 1～k−1 回合（逐層加深，找到就停）；'
             '模型第 1 回合就打死的世界不用搜。', '',
             '| 階段 | 世界 | 模型第 1 回合就打死 | 證明模型已是最快 | 找到比模型快的打法 | 沒搜完 | 模型沒贏（無上限，搜到最多回合數） |', '|---|---|---|---|---|---|---|']
    for stage, a in result['anchor'].items():
        o = a['outcome'];w = a['worlds']
        lines.append(f'| {stage} | {w} | {pct(o.get("model_first", 0), w)} | {pct(o.get("fastest", 0), w)} | {pct(o.get("faster", 0), w)} | '
                     f'{pct(o.get("cap", 0), w)} | {o.get("no_anchor", 0)} |')
    for stage, a in result['anchor'].items():
        o = a['outcome']
        if o.get('faster_at_turn_change'):
            lines += ['', f'階段 {stage}「找到比模型快的打法」含 {o["faster_at_turn_change"]} 個世界是自己回合結束、對方回合一開始還沒動作就死'
                      '（重播重現，死在第 k＋0.5 回合，仍早於模型）。']
        if o.get('kill_not_reproduced'):lines += ['', f'階段 {stage} 有 {o["kill_not_reproduced"]} 個世界找到的路線重播沒有重現，不計入。']
        if o.get('none_no_anchor'):lines += ['', f'階段 {stage} 模型沒贏的世界裡，{o["none_no_anchor"]} 個搜完 {cfg["max_turns"]} 回合也打不死。']
    for stage, a in result['anchor'].items():
        lines += ['', f'### 階段 {stage}：每個世界花多久（秒，不含模型自己打的那局；同一局面的世界在同一個程序裡一起跑）', '',
                  '| 要搜幾個回合 | 世界 | 中位數 | 九成在內 | 最長 |', '|---|---|---|---|---|']
        names = {'0': '0（模型第 1 回合就打死）', '1': '1', '2': '2', '3+': '3 以上', 'no_anchor': '模型沒贏', 'all': '全部（含模型那局）'}
        for key in ('0', '1', '2', '3+', 'no_anchor', 'all'):
            q = a['search_seconds'].get(key)
            if q:lines.append(f'| {names[key]} | {q["n"]} | {q["median"]} | {q["p90"]} | {q["max"]} |')
        if a['turns_saved']:
            lines += ['', '比模型快幾回合：' + '、'.join(f'{k} 回合 {v} 個世界' for k, v in sorted(a['turns_saved'].items(), key=lambda kv: float(kv[0])))]
        if a['depth2_estimates']:
            lines += ['', '多搜一個回合要多久（第 1 回合搜完沒有打死、第 2 回合沒搜完的世界，用第 1 回合走到底的路線數 × 第 2 回合每條路線花的時間估計）：', '']
            lines += [f'- {e["id"]} 世界 {e["seed"]}：第 1 回合 {e["depth1_leaf_visits"]:,} 條路線走到回合結束，第 2 回合 {e["depth2_seconds"]:.0f} 秒只展開 '
                      f'{e["depth2_turn2_starts"]:,} 條 → 全搜完約 {e["depth2_full_hours"]:,} 小時' for e in a['depth2_estimates']]
    return lines


def markdown(result, cfg):
    if cfg.get('anchor') == 'model' and result.get('anchor'):
        lines = [f'# 收尾窮舉結果（錨定，{result["updated"]}）', '',
                 f'模型：`{Path(cfg["checkpoint"]).name}`（對手每次選機率最高的一步）；每個局面的世界數 {cfg["worlds"]}；'
                 f'每個世界每層最多 {cfg["node_cap"]:,} 個自己的決策點、{cfg["world_seconds"]} 秒（模型沒贏的世界最多搜 {cfg["max_turns"]} 回合）。']
        lines += anchor_markdown(result, cfg)
        lines += ['', '## 每個局面', '', '「同一套打法」：把找到的每條路線照出牌內容拿到這個局面的每個世界重播（看不到的牌不偷看），'
                  '最好的一條在幾成世界也在同樣回合數內打死（含模型本來就第 1 回合打死的世界）。', '',
                  '| 局面 | 世界 | 模型第 1 回合就打死 | 證明模型最快 | 找到更快的 | 沒搜完 | 同一套打法在幾成世界打死 |', '|---|---|---|---|---|---|---|']
        for p in result['positions']:
            lines.append(f'| {p["id"]} | {p["worlds"]} | {p.get("anchor_model_first", 0)} | {p.get("anchor_fastest", 0)} | {p.get("anchor_faster", 0)} | '
                         f'{p.get("anchor_cap", 0)} | {p["lower"] if p["lower"] is not None else "—"} |')
        for stage, items in result['combos'].items():
            lines += ['', f'## 階段 {stage}：比模型快的打死路線用到的牌（前 30）', '']
            lines += [f'- {name}：{n}' for name, n in items]
        return '\n'.join(lines) + '\n'
    lines = [f'# 收尾窮舉結果（{result["updated"]}）', '',
             f'模型：`{Path(cfg["checkpoint"]).name}`（對手每次選機率最高的一步）；每個局面的世界數 {cfg["worlds"]}；最多 {cfg["max_turns"]} 個自己的回合；'
             f'每個世界每層最多 {cfg["node_cap"]:,} 個自己的決策點、{cfg["world_seconds"]} 秒。', '',
             '| 階段 | 局面 | 世界 | 搜到打得死 | 沒搜完 | 模型一樣快打死 | 模型在上限內打死 | 模型最後贏 |', '|---|---|---|---|---|---|---|---|']
    for stage, c in result['stages'].items():
        w = c.get('worlds', 0);k = c.get('kill_worlds', 0)
        lines.append(f'| {stage} | {c.get("positions", 0)} | {w} | {pct(k, w)} | {c.get("cap_worlds", 0)} | {pct(c.get("model_as_fast", 0), k)} | '
                     f'{pct(c.get("model_within_max", 0), k)} | {pct(c.get("model_wins", 0), w)} |')
    lines += ['', '「模型一樣快打死」：搜到打得死的世界裡，模型自己打也在同樣的回合數內打死的比例（收尾轉換率）。', '',
              '## 每個局面', '', '| 局面 | 階段 | 世界 | 打得死（上限） | 不偷看也打得死（下限） | 最快幾回合 | 模型一樣快 | 沒搜完 |', '|---|---|---|---|---|---|---|---|']
    for p in result['positions']:
        lines.append(f'| {p["id"]} | {p["stage"]} | {p["worlds"]} | {p["upper"] if p["upper"] is not None else "—"} | '
                     f'{p["lower"] if p["lower"] is not None else "—"} | {p["kill_depths"] or "—"} | {p["model_kills_as_fast"]}/{p["kill_worlds"]} | {p["cap_worlds"]} |')
    for stage, items in result['combos'].items():
        lines += ['', f'## 階段 {stage}：打死路線用到的牌（前 30）', '']
        lines += [f'- {name}：{n}' for name, n in items]
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- self-tests
def config_for_check(args):
    status = json.loads((RUN / 'status.json').read_text(encoding='utf-8-sig'))
    return dict(rules=status['rules']['directory'], build=str(Path(args.build).resolve()), checkpoint=str(args.checkpoint), pool=str(Path(args.pool).resolve()),
                device=args.device, gpu_fraction=args.gpu_fraction, out=str(args.out), max_turns=args.check_turns, node_cap=args.check_cap,
                world_seconds=args.check_seconds)


def check(args):
    """Small self-tests on the main process: nothing here is part of the result files."""
    cfg = config_for_check(args);setup(cfg);out = Path(args.out);out.mkdir(parents=True, exist_ok=True)
    report = dict(started=time.strftime('%Y-%m-%d %H:%M:%S'), build=cfg['build'], checkpoint=cfg['checkpoint'])
    stage0 = sorted((p for p in G['positions'].values() if p['stage'] == 0), key=lambda p: p['id'])
    # 1. clone and fingerprint determinism under a random line
    mismatches = 0;steps = 0;rng = random.Random(5)
    for p in stage0[:3]:
        sampled = G['sample_position'](p, 1);a = world_env(sampled, 1, p['actor']);trail = [];b = None
        for k in range(400):
            if not a.live:break
            if k == 25:b = a.clone()
            i = rng.randrange(a.n_options);trail.append(i);a.advance(i)
            if b is not None:
                b.advance(i);steps += 1
                if a.key() != b.key() or a.n_options != b.n_options or a.actor != b.actor:mismatches += 1
        c = world_env(sampled, 1, p['actor'])
        for i in trail:c.advance(i)
        if c.key() != a.key():mismatches += 1
    report['clone'] = dict(positions=3, steps=steps, mismatches=mismatches)
    # 2. the model's own game (batched here) against Runner + MemoryBank (the evaluation path)
    yt = G['yt'];np = G['np'];jobs = {}
    for n, p in enumerate(stage0[:6]):jobs[900001 + n] = (p, G['sample_position'](p, 1))
    envs = {seed: world_env(s, seed, p['actor']) for seed, (p, s) in jobs.items()}
    drive({seed: play_model(env, jobs[seed][0]['actor']) for seed, env in envs.items()})
    runner = G['xz'].Runner(2);runner.virtual_reveal = True;seeds = list(jobs)
    runner.start_positions([jobs[s][1] for s in seeds], seeds, [jobs[s][0]['actor'] for s in seeds], hell=False, versus=True, shaping=0., max_decisions=4000)
    bank = yt.MemoryBank([G['model'], G['model']], record=False);theirs = {}
    while True:
        for game in bank.finish(runner.collect()):theirs[game['result']['seed']] = game['result']
        if not runner.active():break
        batch = runner.batch();memory = bank.fetch(0, batch['seeds'], batch['actors'], G['device'])
        c, l, v, new = yt.infer(G['model'], batch['states'], batch['actions'], batch['counts'], deterministic=True, memory=memory)
        for k, (seed, actor) in enumerate(zip(batch['seeds'], batch['actors'])):bank.state[(0, int(seed), int(actor))] = (new[0][k], new[1][k])
        runner.act(c.tolist(), l.tolist(), v.tolist())
    compared = []
    for seed in seeds:
        a = envs[seed].result();b = theirs.get(seed) or {};keys = ('winner', 'hp', 'decisions', 'turns')
        compared.append(dict(seed=seed, same=all(a.get(k) == b.get(k) for k in keys), mine={k: a.get(k) for k in keys}, runner={k: b.get(k) for k in keys}))
    report['model_vs_runner'] = dict(games=len(seeds), agree=sum(c['same'] for c in compared), detail=compared)
    # 3. a small search: the same two positions twice with merging (determinism), once without
    small = {}
    for p in stage0[:args.check_positions]:
        for label, merge in (('a', True), ('b', True), ('nomerge', False)):
            r = search_position(dict(id=p['id'], seeds=list(range(1, args.check_worlds + 1)), max_turns=args.check_turns, cap=args.check_cap,
                                     seconds=args.check_seconds, merge=merge, anchor=False))
            small[f'{p["id"]}/{label}'] = r
    same = all(json.dumps([(w.get('status'), w.get('depths') and [(d['status'], d['nodes']) for d in w['depths']], (w.get('kill') or {}).get('line'))
                           for w in small[f'{p["id"]}/a']['worlds']]) ==
               json.dumps([(w.get('status'), w.get('depths') and [(d['status'], d['nodes']) for d in w['depths']], (w.get('kill') or {}).get('line'))
                           for w in small[f'{p["id"]}/b']['worlds']]) for p in stage0[:args.check_positions])
    report['search_repeatable'] = same
    report['search'] = {k: dict(seconds=v['seconds'], lines=v['lines'],
                                worlds=[dict(seed=w['seed'], status=w['status'], depths=w.get('depths'), verified=(w.get('kill') or {}).get('verified'),
                                             acts=(w.get('kill') or {}).get('acts'), model=w.get('model')) for w in v['worlds']],
                                transfer=v['transfer']) for k, v in small.items()}
    if G['device'].type == 'cuda':report['gpu_peak_mb'] = round(G['torch'].cuda.max_memory_allocated() / 2 ** 20)
    report['finished'] = time.strftime('%Y-%m-%d %H:%M:%S')
    (out / 'check.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(clone=report['clone'], model_vs_runner=dict(games=len(seeds), agree=report['model_vs_runner']['agree']),
                          search_repeatable=same, search={k: dict(seconds=v['seconds'], lines=v['lines'],
                                                                  worlds=[(w['seed'], w['status'], [d['nodes'] for d in w.get('depths') or []]) for w in v['worlds']])
                                                          for k, v in small.items()}), ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('check', 'run', 'summary'))
    ap.add_argument('--out', default=None, help=f'default {DEFAULT_OUT} (anchor model) or {PLAIN_OUT} (anchor none)')
    ap.add_argument('--anchor', choices=('model', 'none'), default='model',
                    help="model (2026-11-18, the user's idea): the model's own game first; only own turns before its kill are searched")
    ap.add_argument('--pool', default=str(DEFAULT_POOL))
    ap.add_argument('--build', default=str(DEFAULT_BUILD))
    ap.add_argument('--checkpoint', default=str(DEFAULT_CHECKPOINT))
    # Defaults after the 2026-11-17 size probe: one own turn already reaches 75k-150k own decisions in some worlds,
    # so deeper searches (and stage 1) cannot finish; see HISTORY 2026-11-17 night.
    ap.add_argument('--worlds', default='0:16', help='stage:worlds per position, e.g. 0:16 or 0:16,1:8')
    ap.add_argument('--max-turns', type=int, default=1)
    ap.add_argument('--node-cap', type=int, default=200000, help='own decisions per world and depth')
    ap.add_argument('--world-seconds', type=int, default=6 * 3600, help='wall seconds per world (the worlds of a position share one process)')
    ap.add_argument('--workers', type=int, default=16)
    ap.add_argument('--evening-workers', type=int, default=10, help='weekday 18:00-02:00 (50 %% of the CPU)')
    ap.add_argument('--gpu-workers', type=int, default=3, help='worker processes inferring on the GPU; the others use the CPU')
    ap.add_argument('--device', default='cuda')
    ap.add_argument('--gpu-fraction', type=float, default=.04)
    ap.add_argument('--only', default=None, help='comma-separated position ids')
    ap.add_argument('--check-turns', type=int, default=1)
    ap.add_argument('--check-cap', type=int, default=3000)
    ap.add_argument('--check-seconds', type=int, default=300)
    ap.add_argument('--check-positions', type=int, default=2)
    ap.add_argument('--check-worlds', type=int, default=4)
    args = ap.parse_args();sys.setrecursionlimit(20000)
    if args.out is None:args.out = str(DEFAULT_OUT if args.anchor == 'model' else PLAIN_OUT)
    if args.command == 'check':check(args)
    elif args.command == 'run':run(args)
    else:
        cfg = json.loads((Path(args.out) / 'config.json').read_text(encoding='utf-8'));cfg['out'] = args.out
        r = summary(cfg);print(json.dumps(r['stages'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
