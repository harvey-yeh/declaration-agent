"""How much of the teacher's changes is the luck of its 8 worlds? (2026-11-24)

Round 0 of the self-play loop: the network trained on the teacher's changes picked the teacher's move at 2% of them -- on
the deals it was trained on as well -- and moved off the main model's move at 2-3% of the decisions the teacher kept
(v001 lost to the main model 50 to 79 on fresh deals).  Either the changes are mostly noise of the search (8 worlds, the
best of several options, the first 2 worlds both choose the options that go on and count in their means), and nothing
can learn them, or they are real and the fit cannot.  This tool asks the teacher again at the very decisions:

  a self-play game (tactics.py play --record-rows) is replayed from its seed with the recorded choices of both seats
  (the rows: every decision with more than one option), and at chosen main decisions of the test deals (seed % 5 == 0,
  never fitted) the teacher's own decision (mcts_calibrate.decide, the play run's tactic settings) is run again:
    orig    the very salt of the game: the worlds it chose on (does the replay reproduce the decision?)
    fresh   the same procedure in new worlds (would another run of the teacher change it, and to the same move?)
    wide    new worlds, `--wide` of them, no race: every option in every world (each option's lead and its standard error)
  targets: up to --per-game decisions the teacher changed and as many it kept (with more than one option) per game.

  selfplay_recheck.py --run <play folder> --out <folder> [--games 100] [--per-game 3] [--wide 32] [--workers 4 ...]
Results: OUT/games.jsonl (one row a replayed game: every target with the three answers).  Nothing is trained or changed.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kill_search as ks  # noqa: E402
import mcts_calibrate as mc  # noqa: E402
import tactics as tx  # noqa: E402

SALT = {'orig': 0, 'fresh': 10 ** 9, 'wide': 2 * 10 ** 9}


def targets_of(run, games, per_game, seed0=0):
    """{seed: [(k, kind)]}: in the test deals, up to per_game changed and per_game kept main decisions a game."""
    import numpy as np
    rng = np.random.default_rng(seed0);out = {}
    files = sorted(p for p in (Path(run) / 'rows').glob('*.npz') if not p.name.endswith('.tmp.npz'))
    files = [p for p in files if int(p.stem) % 5 == 0]
    for p in files:
        z = np.load(p);root = z['root'].astype(bool);n = z['n'];ch = np.flatnonzero(root & (z['choice'] != z['top']));kept = np.flatnonzero(root & (z['choice'] == z['top']) & (n > 1))
        if not len(ch):continue
        pick = [(int(z['k'][i]), 'changed') for i in rng.choice(ch, min(per_game, len(ch)), replace=False)]
        pick += [(int(z['k'][i]), 'kept') for i in rng.choice(kept, min(per_game, len(kept)), replace=False)]
        out[int(z['seed'])] = sorted(pick)
        if len(out) >= games:break
    return out


def replay(cfg, seed, targets):
    """Generator: the self-play game `seed` again with its recorded choices; the teacher asked again at `targets`."""
    import numpy as np
    G = ks.G;focus = seed % 2;t0 = time.time()
    z = np.load(Path(cfg['run']) / 'rows' / f'{seed}.npz');rows = {int(k): i for i, k in enumerate(z['k'])}
    env0 = G['xz'].DuelEnv(seed, cfg['hp'], focus, 4000, 2000);env0.use_virtual_reveal_time();env0.observation()
    position = dict(env0.position(), actor=focus, id=f'opening-{seed}', stage=-1)
    env = ks.world_env(G['sample_position'](position, seed), seed, focus)
    mem = [ks.zeros(), ks.zeros()];t = [ks.start(env, 0), ks.start(env, 1)];acfg = tx.agent_cfg(cfg, 'tactic')
    ctx = {}
    for s in (0, 1):
        ctx[s] = mc.Ctx(s, acfg['gamma'], acfg['cpuct'], fpu=acfg['fpu'], shaping=acfg['shaping'], opp_hp0=env.hp[1 - s], prior_mix=acfg['prior_mix'],
                        rollout_mix=acfg['rollout_mix'], rng=np.random.default_rng(seed * 7 + s * 13), leaf='rollout');ctx[s].tactic = tx.tactic_value
    want = dict(targets);last = max(want);nd = [0, 0];moves = 0;status = 'done';problem = None;top_differs = 0;out = []
    variants = {'orig': dict(), 'fresh': dict(), 'wide': dict(worlds=int(cfg['wide']), race=None, even_worlds=0)}
    while env.winner is None and env.live and moves <= last:
        if ks.stop_requested():status = 'stopped';break
        a = env.actor;answer = yield from mc.ask_s(env, mem[a]);p = answer[0];top = int(p.argmax())
        if env.n_options == 1:
            if moves in rows:status = 'diverged';problem = f'move {moves}: one option but a recorded row';break
            choice = 0
        else:
            i = rows.get(moves)
            if i is None or int(z['seat'][i]) != a or int(z['n'][i]) != env.n_options:status = 'diverged';problem = f'move {moves}: no matching row';break
            choice = int(z['choice'][i]);top_differs += int(int(z['top'][i]) != top)
            if moves in want:
                c = ctx[a];c.base = max(1, t[a][1]);c.horizon = t[a][1] + max(acfg['horizon_turns'], 1 if env.turn != a else 0)
                salt = seed * 100000 + nd[a] * 7 + a * 3;rec = dict(k=moves, kind=want[moves], seat=a, own=bool(env.turn == a), options=env.n_options,
                                                                    top=int(z['top'][i]), top_now=top, choice=choice, types=list(env.option_types()))
                for name, extra in variants.items():
                    vc = dict(acfg, **extra);t1 = time.time()
                    ch, info = yield from mc.decide(c, vc, 'nopeek', env, t[a], mem[a], None, p, {}, position, salt + SALT[name])
                    ev = info.get('even') or {}
                    rec[name] = dict(choice=int(ch), changed=bool(ch != top), worlds=info.get('worlds'), lead=ev.get('lead'), se=ev.get('se'),
                                     leads=ev.get('leads'), lead_worlds=ev.get('lead_worlds'), seconds=round(time.time() - t1, 2))
                out.append(rec)
            nd[a] += 1
        env.advance(choice);mem[a] = answer[1];t = [ks.sync(env, s, t[s]) for s in (0, 1)];moves += 1
    return dict(seed=seed, focus=focus, status=status, problem=problem, targets=out, asked=len(want), top_differs=top_differs,
                seconds=round(time.time() - t0, 1), device=str(ks.G['device']))


def recheck_task(spec):
    return [mc.drive(replay(ks.G['cfg'], spec['seed'], spec['targets']))]


def line(g):
    if g['status'] != 'done':return f'seed {g["seed"]} {g["status"]}: {g.get("problem")}'
    ch = [r for r in g['targets'] if r['kind'] == 'changed'];kp = [r for r in g['targets'] if r['kind'] == 'kept']
    f = lambda rs, v: sum(r[v]['choice'] == r['choice'] for r in rs)
    return (f'seed {g["seed"]}: {len(ch)} changed (orig same {f(ch, "orig")}, fresh same {f(ch, "fresh")}, wide same {f(ch, "wide")}), {len(kp)} kept '
            f'(fresh changes {sum(r["fresh"]["changed"] for r in kp)}, wide changes {sum(r["wide"]["changed"] for r in kp)}), {g["seconds"]:.0f} s on {g["device"]}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--run', required=True, help='the self-play play folder (tactics.py play --record-rows)');ap.add_argument('--out', required=True)
    ap.add_argument('--games', type=int, default=100);ap.add_argument('--per-game', type=int, default=3);ap.add_argument('--wide', type=int, default=32)
    ap.add_argument('--workers', type=int, default=4);ap.add_argument('--evening-workers', type=int, default=2);ap.add_argument('--evening-first-cpu', type=int, default=8)
    ap.add_argument('--gpu-workers', type=int, default=2)
    args = ap.parse_args()
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);run = Path(args.run).resolve()
    cfg = json.loads((run / 'config.json').read_text(encoding='utf-8'))
    if cfg.get('agents') != ['tactic', 'tactic'] or not cfg.get('record_rows'):raise SystemExit('--run must be a self-play run with --record-rows')
    cfg.update(out=str(out), run=str(run), wide=args.wide, workers=args.workers, evening_workers=args.evening_workers, evening_first_cpu=args.evening_first_cpu,
               gpu_workers=args.gpu_workers, recheck=dict(games=args.games, per_game=args.per_game, created=time.strftime('%Y-%m-%d %H:%M:%S')))
    (out / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    done = {r['seed'] for r in ks.read_jsonl(out / 'games.jsonl')}
    specs = [dict(key=f'seed {s}', seed=s, targets=tg) for s, tg in targets_of(run, args.games, args.per_game).items() if s not in done]
    tx.run_pool(cfg, specs, 'recheck', task=recheck_task, line=line)


if __name__ == '__main__':
    main()
