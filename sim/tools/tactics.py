"""Board evaluator (model A) and the strategy search that reads it (model B) -- 2026-11-19.

User: 「有個模型評估當前自己牌面的狀態，包括當前牌力能打的最高血量、防守能力、牌力血量資源管理及對面已知的牌力，這個模型只負責當前
盤面的評估，而後面一個模型則利用前面模型的資訊評估出防守策略及跨回合的策略」, then 「停掉當前訓練，用這個架構下去執行與驗證」.
It answers the two holes of the 11-19 full-game search (its score counted only a kill this turn and the hp taken: no
defence, and nothing for cards kept for the next turn).

A (evaluates the board, nothing else): small heads on the frozen policy network's decision summary -- the vector its
  critic reads, own view only -- plus both hp:
    at the first own decision of an own turn:  a kill this turn?  the hp taken this turn            (attack now)
    at the last own decision of an own turn:   killed in the other seat's next turn?  hp lost in it (defence)
                                               a win by the end of the next own turn?               (next-turn kill)
                                               neither: the game won in the end?                    (hp / cards as resources)
  Labels are what happened in real games in which the side that moves next is strong: the `kill` agent (the same
  information-set search, but it may leave the model's own move only for a kill inside its horizon).  The yardstick is
  the critic's own value fed to the same heads.
B (defence and across turns): the search again, but a kill inside the horizon scores ~1 and a line cut at the end of an
  own turn is scored by A on the board the turn passed on:
      P(win) = P(win by the end of the next own turn) + (1 - that - P(killed in the other turn)) x P(win later),
  so a board that dies in the other turn scores low and cards kept for a kill next turn can beat a little damage now.
  B leaves the model's own move only when its estimate is `gap` better (a short probe first, the full search if needed).

  tactics.py replay  --out DIR                      the finished full-game deals again, turn by turn, plus the model
                                                    playing each searched turn instead from the same board
  tactics.py play    --out DIR --seeds A-B --agents kill,kill    real games with turn records (first agent = the deal's
                                                    focus seat, seed % 2; agents: model, kill, tactic, search, learn)
      agent `learn` (2026-11-29, the main run's two-model opponent; user: 「加入雙模型對手」): the seat samples from the
      network's policy and keeps its decisions the way the trainer's C++ Runner records a learning seat (state, options,
      choice, logp, value, potential, version, decision steps, memory before the decision) -> OUT/learn/<seed>.npz, read
      by ygo_trainer.py --duo-feed.  It plays the true deal (no resampled opening).  tools/duo_feed.py runs these games.
  tactics.py fit     --data DIR[,DIR..] --out FILE  A's heads, cross-validated by deal, against the critic's own value
  tactics.py leaf    --data DIR[,DIR..] --out FILE  the win chance B builds from those heads at a turn end, against who won
                                                    (on deals the heads were not fitted on; adds to FILE's .json report)
  tactics.py compare --a DIR --b DIR                focus-seat wins paired by deal
  tactics.py turns   --data DIR[,DIR..]             what the turn records say (kills, deaths, hp per turn by who moved)
OUT/stop.request stops a run; it resumes by seed.  Analysis only: trains nothing in the main run.
"""
import argparse
import base64
import collections
import concurrent.futures as cf
import json
import math
import multiprocessing
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kill_search as ks  # noqa: E402
import mcts_calibrate as mc  # noqa: E402

FULLGAME = mc.DEFAULT_OUT / 'fullgame-rollout'
DEFAULT_OUT = ks.RUN / 'diagnostics' / 'tactics-20261119'
PROTOCOL = 'tactics-v1'
SEARCHERS = ('kill', 'tactic', 'search')


# ---------------------------------------------------------------- turn records
def pack(a):
    np = ks.G['np'];return base64.b64encode(np.asarray(a, dtype=np.float16).tobytes()).decode('ascii')


def unpack(text):
    import numpy as np
    return np.frombuffer(base64.b64decode(text), dtype=np.float16).astype(np.float32)


def board(env, seat):
    """What `seat` sees in numbers: [hand, front, back, deck] of itself and of the other seat."""
    view = env.snapshot(seat);out = []
    for p in (view['players'][seat], view['players'][1 - seat]):
        zone = lambda k: sum(1 for c in p[k] if c) if isinstance(p.get(k), list) else 0
        out.append([int(p.get('hand_count') or 0), zone('front'), zone('back'), int(p.get('deck') or 0)])
    return out


class Turns:
    """One real game turn by turn: who moved, hp before and after, and the mover's first and last own decision in it
    (the summary its critic reads, the critic's value, the visible counts, the hp then)."""

    def __init__(self, env):
        self.rows = [];self.cur = None;self._open(env)

    def _open(self, env):
        self.cur = dict(n=len(self.rows), round=env.round, mover=env.turn, hp0=list(env.hp), first=None, last=None, decisions=0, searched=0,
                        changed=0, policy=None, strong=None)

    def see(self, env, actor, answer, choice, policy, strong, info):
        c = self.cur
        if actor != c['mover']:return
        point = dict(s=pack(answer[3]), v=round(float(answer[2]), 4), board=board(env, actor), hp=list(env.hp), type=env.option_types()[choice])
        if c['first'] is None:c['first'] = point;c['strong'] = bool(strong)
        c['last'] = point;c['decisions'] += 1;c['policy'] = policy;c['strong'] = bool(c['strong'] and strong)
        if info is not None:c['searched'] += 1;c['changed'] += bool(info.get('changed'))

    def after(self, env):
        c = self.cur;over = env.winner is not None or not env.live
        if over or (env.round, env.turn) != (c['round'], c['mover']):
            c['hp1'] = list(env.hp);c['winner'] = env.winner if over else None;c['close'] = board(env, c['mover']);self.rows.append(c)
            if over:self.cur = None
            else:self._open(env)


# ---------------------------------------------------------------- A inside the search
def vector(what, s, v, hp, counts):
    """A head's input.  hp = [own, other]; counts = board(): [hand, front, back, deck] of own and of the other seat.
    'value': the critic's value alone; 'counts': hp and visible counts; 'summary': the decision summary and hp; 'full': all."""
    import numpy as np
    small = [hp[0] / 10., hp[1] / 10.] + [c / 10. for side in counts for c in side[:3]]
    if what == 'value':return np.array([v], dtype=np.float32)
    if what == 'counts':return np.array(small, dtype=np.float32)
    if what == 'value+counts':return np.array([v] + small, dtype=np.float32)
    if what == 'summary':return np.concatenate([s, small[:2]]).astype(np.float32)
    return np.concatenate([s, small, [v]]).astype(np.float32)


def tactic_value(ctx, s, v, env):
    """B's score of a line cut at the end of own turn ctx.horizon: A on the board the turn passed on (the summary and the
    critic's value at the last own decision of the turn, hp and visible counts once it passed)."""
    A = ks.G['tactic'];seat = ctx.seat;hp = [env.hp[seat], env.hp[1 - seat]];counts = board(env, seat)
    f = lambda name: head(A[name], vector(A[name]['what'], s, v, hp, counts))
    turns = ctx.horizon + 1 - ctx.base + 1  # own turns from the searched decision to the next own turn, counted like reward()
    if 'win' in A:  # the strategy model fitted on whole games (tactics.py strategy): P(the whole game is won) from this board
        np = ks.G['np'];h = A['win'];x = vector('full', s, v, hp, counts)
        if 'turn' in h['what']:x = np.concatenate([x, [f('die'), f('win2'), f('later')]]).astype(np.float32)  # it also reads the turn model's answers
        return float(ctx.gamma ** turns * head(h, x[columns(h['what'])]))
    die = f('die');win = f('win2');later = f('later')
    # P(win) from this board: a kill by the end of the next own turn, or surviving the other turn and winning later
    return float(ctx.gamma ** turns * min(1., win + max(0., 1. - win - die) * later))


def head(h, x):
    """One head: standardise, one hidden layer (or none), sigmoid for a yes / no head."""
    z = (x - h['mean']) / h['std']
    for w, b in h['layers'][:-1]:z = ks.G['np'].maximum(z @ w + b, 0.)
    w, b = h['layers'][-1];y = float((z @ w + b).reshape(-1)[0])
    return 1. / (1. + math.exp(-max(-30., min(30., y)))) if h['kind'] == 'binary' else y


def load_tactic(path):
    import numpy as np
    data = np.load(path, allow_pickle=True);out = {}
    for name in data['heads'].tolist():
        n = int(data[f'{name}/layers'])
        out[name] = dict(kind=str(data[f'{name}/kind']), what=str(data[f'{name}/what']), mean=data[f'{name}/mean'], std=data[f'{name}/std'],
                         layers=[(data[f'{name}/w{i}'], data[f'{name}/b{i}']) for i in range(n)])
    return out


# ---------------------------------------------------------------- one real game
def agent_cfg(cfg, kind):
    """kill: the hp-shaping search, but it leaves the model's move only for a kill.  tactic: a kill inside the horizon
    scores tactic_gamma ^ turns (win first, then fast) and a line cut at the turn end scores A's P(win) of that board; it
    leaves the model's move only when that is `gap` better.  search: the 11-19 full-game search unchanged."""
    c = dict(cfg)
    if kind == 'kill':c.update(kill_only=True, gap=None, root_even=False, even_only=False)
    elif kind == 'tactic':c.update(kill_only=False, gap=cfg.get('gap', .03), gamma=cfg.get('tactic_gamma', .98))
    else:c.update(kill_only=False, probe_sims=0, gap=None)
    return c


def model_turn(env, mem):
    """Generator: the model (argmax) on both seats from here until this turn passes or the game ends."""
    key = (env.round, env.turn);mem = list(mem)
    while env.winner is None and env.live and (env.round, env.turn) == key:
        a = env.actor;p, mem[a] = yield from mc.ask(env, mem[a]);env.advance(int(p.argmax()))
    return dict(hp1=list(env.hp), winner=env.winner)


def real_game(cfg, seed, agents, record=None, counter=False):
    """Generator: the deal `seed` (the opening world resampled from the focus seat's view, seed % 2, as in the full-game
    test) played once.  agents[seat]: 'model' (argmax), 'kill' / 'tactic' / 'search' (searches, see the module text) or
    'recorded' (record = this deal's row of the full-game run: its choices again, then the model once they run out).
    counter: at the first decision of every searched turn the model also plays that turn from a copy of the board."""
    G = ks.G;np = G['np'];focus = seed % 2;t0 = time.time()
    env0 = G['xz'].DuelEnv(seed, cfg['hp'], focus, 4000, 2000);env0.use_virtual_reveal_time();env0.observation()
    position = dict(env0.position(), actor=focus, id=f'opening-{seed}', stage=-1)
    learning = [agents[s] == 'learn' for s in (0, 1)]
    if any(learning):
        # training games (--duo-feed): the true deal, as the trainer's own games -- no opening resampled from the focus view
        if not cfg.get('learn_rows'):raise ValueError('a learn seat needs learn_rows')
        env = env0;env.clear_trace();lrng = np.random.default_rng(seed * 7919 + 17);learned = {0: [], 1: []}
    else:env = ks.world_env(G['sample_position'](position, seed), seed, focus)
    mem = [ks.zeros(), ks.zeros()];t = [ks.start(env, 0), ks.start(env, 1)];turns = Turns(env)
    ctx = {};state = {0: {}, 1: {}};decisions = {0: [], 1: []};spent = [0., 0.];timed_out = [False, False]
    searching = [agents[s] in SEARCHERS + ('recorded',) for s in (0, 1)]
    for s in (0, 1):
        if agents[s] not in SEARCHERS:continue
        c = agent_cfg(cfg, agents[s])
        ctx[s] = (mc.Ctx(s, c['gamma'], c['cpuct'], fpu=c['fpu'], shaping=c['shaping'], opp_hp0=env.hp[1 - s], prior_mix=c['prior_mix'],
                         rollout_mix=c['rollout_mix'], rng=np.random.default_rng(seed * 7 + s * 13), leaf='rollout'), c)
        if agents[s] == 'tactic':ctx[s][0].tactic = tactic_value
    queue = [d.get('choice') for d in record['decisions']] if record else [];used = 0;status = 'done';problem = None;moves = 0;rows = []
    # --opponent-checkpoint: the seat that is not the deal's focus plays that network (it must be a plain 'model' seat)
    other = (1 - focus) if G.get('opp_model') is not None else None
    if other is not None and (agents[other] != 'model' or counter):raise ValueError('--opponent-checkpoint needs a plain model on the other seat')
    while env.winner is None and env.live:
        if ks.stop_requested():status = 'stopped';break
        a = env.actor;answer = yield from mc.ask_s(env, mem[a], 'opp_model' if a == other else None)
        p = answer[0];top = int(p.argmax());kind = agents[a];info = None;cur = turns.cur
        if counter and searching[a] and a == cur['mover'] and cur['first'] is None:
            cur['model_instead'] = yield from model_turn(env.clone(), mem)
        lrow = None
        if kind == 'learn':
            # sampled from the policy (the C++ Runner's learner: Gumbel-max over the same probabilities), every decision kept --
            # one-option ones too, as the Runner records them -- with what the trainer needs to replay it (Runner::act's Row)
            q = np.asarray(p, dtype=np.float64).reshape(-1);q = q / q.sum()
            choice = 0 if env.n_options == 1 else int(lrng.choice(len(q), p=q))
            st, acts = env.features()[:2]
            lrow = dict(state=np.asarray(st, dtype=np.float32), actions=np.asarray(acts, dtype=np.float32), n=int(env.n_options), choice=choice,
                        logp=float(np.log(max(float(p[choice]), 1e-30))), value=float(answer[2]), potential=float(env.potential(a, cfg['learn_shaping'])),
                        version=int(env.version), memory=G['torch'].cat(mem[a], -1).half().cpu().numpy()[0])
        elif env.n_options == 1:choice = 0
        elif kind == 'recorded' and searching[a]:
            if used >= len(queue):searching[a] = False;choice = top  # the recorded search had timed out: the model played on
            else:
                want = queue[used];used += 1;hits = [i for i, d in enumerate(mc.option_descs(env, a)) if d[:200] == want]
                if len(hits) != 1:problem = f'recorded choice {used} matched {len(hits)} options';status = 'diverged';break
                choice = hits[0];info = dict(changed=choice != top)
        elif a in ctx and searching[a]:
            if spent[a] > cfg['seat_seconds']:searching[a] = False;timed_out[a] = True;choice = top
            elif kind == 'kill' and env.turn != a and not cfg.get('kill_other_turn'):
                # the finisher looks for a kill in its own turns only: in the first games the probes in the other seat's
                # turn took half of the time and led to 3 full searches in 87 (2026-11-19)
                choice = top
            elif kind == 'tactic' and cfg.get('tactic_own_only') and env.turn != a and env.phase == 'root':
                # --tactic-own-only (2026-11-26, a lighter two-stage opponent for the main run; user: 「先做第1步」): no search at a
                # main decision in the other seat's turn.  In the teacher's rounds r0009-r0011 those took 37-55% of the search
                # time for 6-13% of its changes.  Same bookkeeping as the A gate below: the follow-ups are the model's too.
                choice = top;state[a]['skip'] = True;state[a]['root'] = None
            else:
                c, acfg = ctx[a];c.base = max(1, t[a][1]);c.horizon = t[a][1] + max(acfg['horizon_turns'], 1 if env.turn != a else 0)
                t1 = time.time();salt = seed * 100000 + len(decisions[a]) * 7 + a * 3;chance = None;limit = 0.
                if (G.get('tactic') or G.get('gate')) and env.phase == 'root':
                    # A first.  kill: is a kill inside the horizon possible at all from this board (own turn: this turn; the
                    # other seat's turn: by the end of the next own turn)?  tactic: is anything tactical in sight -- a kill
                    # now, a win by the end of the next own turn, or being killed in the other turn?  If not, the model's
                    # move without a search.  The finisher's gate reads --gate-model when one is given, so the finisher
                    # stays the same player in runs whose strategy side reads a newer A.
                    hp2 = [env.hp[a], env.hp[1 - a]];counts = board(env, a)
                    f = lambda A, name: head(A[name], vector(A[name]['what'], answer[3], answer[2], hp2, counts))
                    if kind == 'kill' and acfg.get('kill_gate'):
                        A = G.get('gate') or G['tactic'];chance = f(A, 'kill' if env.turn == a else 'win2');limit = acfg['kill_gate']
                    elif kind == 'tactic' and acfg.get('tactic_gate') and G.get('tactic'):
                        A = G['tactic'];chance = max(f(A, 'kill') if env.turn == a else 0., f(A, 'win2'), f(A, 'die'));limit = acfg['tactic_gate']
                if chance is not None and chance < limit:
                    choice = top;state[a]['skip'] = True;state[a]['root'] = None
                    info = dict(phase=env.phase, options=env.n_options, a_gate=round(chance, 5), gated=True, changed=False)
                else:
                    choice, info = yield from mc.decide(c, acfg, 'nopeek', env, t[a], mem[a], None, p, state[a], position, salt)
                    if chance is not None:info['a_gate'] = round(chance, 5)
                pick = int(choice)
                if cfg.get('label_only'):
                    # --label-only (2026-11-25, the teacher of the main run; user: 「讓搜尋在主訓練裡持續當老師」): the search only
                    # labels the decision -- its move is kept as `pick` -- and the model's own move is played, so the labelled
                    # boards are the ones the main model reaches by itself and nothing is forced on the game.  The follow-ups
                    # stay the model's (even_only marks them skipped).
                    choice = top;info['label_only'] = True;info['pick_changed'] = pick != top
                if cfg.get('record_rows'):
                    # every decision of the seat with a choice: the searched main ones carry every option's lead (root 1), the
                    # others (targets, follow-ups) are kept so the trained network is held to the model's own policy there.
                    # pick: the search's move (= choice unless --label-only); prob: the network's probabilities of the options.
                    st, acts = env.features()[:2];leads = (info.get('even') or {}).get('leads');root = int(leads is not None and env.phase == 'root')
                    rows.append(dict(seat=a, k=moves, turn=t[a][1], own=int(env.turn == a), top=top, choice=int(choice), pick=pick, value=float(answer[2]), root=root,
                                     st=np.asarray(st, dtype=np.float16), mh=mem[a][0].float().cpu().numpy()[0].astype(np.float16),
                                     mc=mem[a][1].float().cpu().numpy()[0].astype(np.float16), acts=np.asarray(acts, dtype=np.float16),
                                     prob=np.asarray(p, dtype=np.float32).reshape(-1),
                                     leads=np.array([np.nan if x is None else x for x in leads] if root else [np.nan] * env.n_options, dtype=np.float32),
                                     lw=np.array((info['even'].get('lead_worlds') if root else None) or [0] * env.n_options, dtype=np.int16)))
                info['seconds'] = round(time.time() - t1, 2);info['turn'] = t[a][1];info['own'] = bool(env.turn == a);spent[a] += info['seconds']
                info.pop('target', None);decisions[a].append(info)
        elif kind == 'strat' and env.phase == 'root':
            # the strategy model as a network (strat_net.py, 2026-11-22): one inference, nothing is played out
            choice, info = G['strat'].choose(answer, [env.hp[a], env.hp[1 - a]], board(env, a), option_z(*env.features(), mem[a]), env.turn == a)
            info['turn'] = t[a][1];info['own'] = bool(env.turn == a);decisions[a].append(info)
        elif kind == 'copy' and env.phase == 'root':
            # the strategy model as a copy of the main network (strat_tune.py), played as it was trained (2026-11-22): the main
            # model plays the seat -- its memory, every decision that is not a main one -- and at a main decision the copy scores
            # the options once from what the main model read there; its move replaces the main model's when the copy puts it at
            # least copy_margin (in log probability) above the main model's.  A copy playing the whole seat alone drifted: the
            # layers that were trained also encode the board's context token, so its memory left the main model's during a game,
            # and it had never been trained on the decisions that are not main ones (v005-v007: 42-46% against Hell).
            q = copy_scores(*env.features(), mem[a])
            if G.get('copy_head') is not None:  # a lead predictor: the best predicted lead among the other options (the gap may be below 0)
                q = q - q[top];q[top] = -np.inf
            pick = int(q.argmax());margin = float(q[pick] - q[top]) if G.get('copy_head') is None else float(q[pick])
            choice = pick if pick != top and margin >= cfg.get('copy_margin', 0.) else top
            info = dict(changed=bool(choice != top), margin=round(margin, 3), turn=t[a][1], own=bool(env.turn == a));decisions[a].append(info)
        elif kind == 'step' and env.phase == 'root':
            # one step of looking ahead with a state evaluator (after_state.py, 2026-11-22): see step_decide
            choice, info = yield from step_decide(cfg, env, a, mem, answer, position, seed, moves)
            info['turn'] = t[a][1];info['own'] = bool(env.turn == a);spent[a] += info['seconds'];decisions[a].append(info)
        elif kind != 'learn':choice = top
        turns.see(env, a, answer, choice, kind, searching[a], info)
        if lrow is not None:env.clear_trace()  # the trace then holds this step only (Runner::act's decision_steps)
        env.advance(choice);mem[a] = answer[1];t = [ks.sync(env, s, t[s]) for s in (0, 1)];turns.after(env);moves += 1
        if lrow is not None:
            lrow['steps'] = int(any(c.get('actor') == a and c.get('type') in ('action', 'pass') for c in env.trace));learned[a].append(lrow)
    w = env.winner
    out = dict(protocol=PROTOCOL, seed=seed, focus=focus, agents=list(agents), status=status, problem=problem, winner=w,
               won=w == focus if w is not None else None, final_hp=list(env.hp), turns=turns.rows, decisions={str(s): decisions[s] for s in (0, 1)},
               search_seconds=[round(x, 1) for x in spent], timed_out=timed_out, seconds=round(time.time() - t0, 1), device=str(G['device']))
    if cfg.get('record_rows') and status == 'done' and rows:
        # one file a finished game (a stopped game keeps none): the decisions in order, their option rows end to end
        d = Path(cfg['out']) / 'rows';d.mkdir(parents=True, exist_ok=True);tmp = d / f'{seed}.tmp.npz'
        np.savez_compressed(tmp, **{k: np.array([r[k] for r in rows]) for k in ('seat', 'k', 'turn', 'own', 'top', 'choice', 'pick', 'value', 'root')},
                            n=np.array([len(r['leads']) for r in rows]), st=np.stack([r['st'] for r in rows]), mh=np.stack([r['mh'] for r in rows]),
                            mc=np.stack([r['mc'] for r in rows]), acts=np.concatenate([r['acts'] for r in rows]), leads=np.concatenate([r['leads'] for r in rows]),
                            lw=np.concatenate([r['lw'] for r in rows]), prob=np.concatenate([r['prob'] for r in rows]),
                            winner=np.array(-1 if w is None else w), focus=np.array(focus), seed=np.array(seed),
                            label_only=np.array(bool(cfg.get('label_only'))), hp=np.array(int(cfg['hp'])))
        tmp.replace(d / f'{seed}.npz');out['rows'] = len(rows)
    if any(learning) and status == 'done' and w is not None:
        # a cut-off game (no winner) keeps none: the trainer would need the end position's encoding to bootstrap it
        d = Path(cfg['out']) / 'learn';d.mkdir(parents=True, exist_ok=True)
        for s in (0, 1):
            rs = learned[s]
            if not learning[s] or not rs:continue
            tmp = d / f'{seed}-{s}.tmp.npz'
            np.savez_compressed(tmp, states=np.stack([r['state'] for r in rs]), actions=np.concatenate([r['actions'] for r in rs]),
                                counts=np.array([r['n'] for r in rs], dtype=np.int32), choices=np.array([r['choice'] for r in rs], dtype=np.int32),
                                logps=np.array([r['logp'] for r in rs], dtype=np.float32), values=np.array([r['value'] for r in rs], dtype=np.float32),
                                potentials=np.array([r['potential'] for r in rs], dtype=np.float64), versions=np.array([r['version'] for r in rs], dtype=np.int64),
                                decision_steps=np.array([r['steps'] for r in rs], dtype=np.int32), memories=np.stack([r['memory'] for r in rs]),
                                seat=np.array(s), winner=np.array(2 if w == 'draw' else int(w)), seed=np.array(seed), final_version=np.array(int(env.version)),
                                hp=np.array([int(cfg['hp']) if s == focus else 10, int(cfg['hp']) if s != focus else 10]), final_hp=np.array(list(env.hp)),
                                update=np.array(int(G.get('update') or 0)), opponent=np.array(agents[1 - s]), shaping=np.array(float(cfg['learn_shaping'])),
                                opponent_searched=np.array(len(decisions[1 - s])), opponent_changed=np.array(sum(bool(x.get('changed')) for x in decisions[1 - s])),
                                seconds=np.array(round(time.time() - t0, 1)))
            tmp.replace(d / f'{seed}-{s}.npz')
        out['learn_rows'] = {str(s): len(learned[s]) for s in (0, 1) if learning[s]}
    if record is not None:
        out['replay_ok'] = bool(problem is None and status == 'done' and used == len(queue) and w == record.get('winner')
                                and list(env.hp) == list(record.get('final_hp') or []))
        out['recorded'] = dict(winner=record.get('winner'), final_hp=record.get('final_hp'), searched=record.get('searched'), used=used,
                               timed_out=record.get('search_timed_out'), device=record.get('device'))
    return out


def play_task(spec):
    cfg = ks.G['cfg'];out = []
    for seed in spec['seeds']:  # one game at a time: a replay must see the same single-request batches as the recorded game
        focus = seed % 2;agents = [None, None];agents[focus] = spec['agents'][0];agents[1 - focus] = spec['agents'][1]
        out.append(mc.drive(real_game(cfg, seed, agents, record=spec.get('record'), counter=spec.get('counter', False))))
    return out


# ---------------------------------------------------------------- driver
def worker_init(cfg, counter):
    mc.worker_init(cfg, counter);ks.G['want_summary'] = True
    if cfg.get('opponent_checkpoint'):  # the other seat plays another checkpoint (2026-11-21: against the shipped Hell)
        from rl_duel.checkpoint import load
        net, payload = load(cfg['opponent_checkpoint'], strict_engine=False);net.to(ks.G['device']).eval()
        if (getattr(net, 'memory', 0) or 0) != ks.G['memory_size']:raise RuntimeError('the opponent checkpoint has another memory size')
        ks.G['opp_model'] = net;ks.G['opp_update'] = payload['progress']['updates']
    if cfg.get('tactic_model'):ks.G['tactic'] = load_tactic(cfg['tactic_model'])
    if cfg.get('gate_model'):ks.G['gate'] = load_tactic(cfg['gate_model'])
    if cfg.get('strat_model'):
        import strat_net
        ks.G['strat'] = strat_net.Strat(cfg['strat_model'])
    if cfg.get('after_model'):ks.G['after_eval'] = AfterEval(cfg['after_model'])  # the state evaluator of agent 'step'
    if cfg.get('copy_model'):  # the strategy model as a copy of the main network: asked at main decisions only (agent 'copy')
        from rl_duel.checkpoint import load
        net, payload = load(cfg['copy_model'], strict_engine=False);net.to(ks.G['device']).eval()
        if (getattr(net, 'memory', 0) or 0) != ks.G['memory_size']:raise RuntimeError('the copy has another memory size')
        ks.G['copy'] = net;ks.G['copy_head'] = None
        if payload.get('lead_head') is not None:  # strat_lead.py: a head that predicts each option's lead
            nn = ks.G['torch'].nn;hidden = int(payload.get('lead_hidden') or 0)
            head = (nn.Sequential(nn.Linear(net.width, hidden), nn.GELU(), nn.Linear(hidden, 1)) if hidden else nn.Linear(net.width, 1)).to(ks.G['device'])
            head.load_state_dict(payload['lead_head']);head.eval();box = [];net.logit.register_forward_hook(lambda module, inputs, output: box.append(output))
            ks.G['copy_head'] = (head, box)


def base_config(args, out):
    full = json.loads((FULLGAME / 'config.json').read_text(encoding='utf-8'))
    keep = ('rules', 'build', 'checkpoint', 'checkpoint_sha256', 'pool', 'hp', 'worlds', 'sims', 'sub_sims', 'batch', 'gamma', 'cpuct', 'fpu',
            'shaping', 'horizon_turns', 'prior_mix', 'rollout_mix', 'gpu_fraction')
    cfg = {k: full[k] for k in keep}
    if args.checkpoint:cfg.update(checkpoint=str(Path(args.checkpoint).resolve()), checkpoint_sha256=ks.sha256(args.checkpoint))
    if args.opponent_checkpoint:cfg.update(opponent_checkpoint=str(Path(args.opponent_checkpoint).resolve()), opponent_checkpoint_sha256=ks.sha256(args.opponent_checkpoint))
    if getattr(args, 'build', None):cfg['build'] = str(Path(args.build).resolve())  # e.g. the main run's engine (duo_feed: build_dj1125)
    cfg.update(protocol=PROTOCOL, created=time.strftime('%Y-%m-%d %H:%M:%S'), device=args.device, gpu_workers=args.gpu_workers,
               workers=args.workers, evening_workers=args.evening_workers, evening_first_cpu=args.evening_first_cpu, out=str(out),
               probe_sims=args.probe_sims, kill_rate=args.kill_rate,
               seat_seconds=args.seat_seconds, tactic_model=args.tactic_model, gap=args.gap, tactic_gamma=args.tactic_gamma,
               gate_model=args.gate_model, kill_gate=args.kill_gate if (args.tactic_model or args.gate_model) else 0.,
               kill_other_turn=bool(args.kill_other_turn), root_even=bool(args.root_even or args.even_only), even_only=bool(args.even_only),
               even_worlds=args.even_worlds, even_z=args.even_z,
               tactic_gate=args.tactic_gate, trains_nothing=True)
    if getattr(args, 'strat_model', None):cfg.update(strat_model=str(Path(args.strat_model).resolve()), strat_model_sha256=ks.sha256(args.strat_model))
    if getattr(args, 'copy_model', None):
        cfg.update(copy_model=str(Path(args.copy_model).resolve()), copy_model_sha256=ks.sha256(args.copy_model), copy_margin=float(args.copy_margin))
    if getattr(args, 'after_model', None):cfg.update(after_model=str(Path(args.after_model).resolve()), after_model_sha256=ks.sha256(args.after_model))
    return cfg


def run_pool(cfg, specs, label, task=None, line=None):
    """The run loop of mcts_calibrate.fullgame_run: weekday evenings fewer tasks and the workers pinned to that many CPUs.
    task: the worker function (default play_task); line: its own log text for one finished game."""
    task = task or play_task
    out = Path(cfg['out']);results = out / 'games.jsonl';log = out / 'run.log'
    if (out / 'stop.request').exists():raise SystemExit(f'{out / "stop.request"} exists')
    def note(text):
        with open(log, 'a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}\n')
    note(f'{label}: {len(specs)} tasks ({cfg["workers"]} workers, {cfg["evening_workers"]} on weekday evenings, {cfg["gpu_workers"]} on the GPU)')
    pending = collections.deque(specs);running = {};pinned = None;total = len(specs);done = 0
    ctx = multiprocessing.get_context('spawn');counter = ctx.Value('i', 0)
    with cf.ProcessPoolExecutor(max_workers=max(cfg['workers'], cfg['evening_workers']), mp_context=ctx, initializer=worker_init,
                                initargs=(cfg, counter)) as pool:
        while pending or running:
            stop = (out / 'stop.request').exists();evening = ks.evening();allowed = cfg['evening_workers'] if evening else cfg['workers']
            while pending and not stop and len(running) < allowed:
                s = pending.popleft();running[pool.submit(task, s)] = s
            if not running:break
            state = (evening, frozenset(pool._processes or ()))
            if state != pinned:
                first = int(cfg.get('evening_first_cpu') or 0);mc.cap_cpu(state[1], cfg['evening_workers'] if evening else 0, first)
                if pinned is None or pinned[0] != evening:
                    note(f'workers on {str(cfg["evening_workers"]) + (f" (from CPU {first})" if first else "") if evening else "all"} CPUs ({len(state[1])} processes)')
                pinned = state
            complete, _ = cf.wait(list(running), timeout=30, return_when=cf.FIRST_COMPLETED)
            for f in complete:
                s = running.pop(f);done += 1
                try:games = f.result()
                except Exception as exc:
                    note(f'{s["key"]} failed: {type(exc).__name__}: {exc}');continue
                games = [g for g in games if g['status'] != 'stopped']
                ks.append_jsonl(results, games)
                for g in games:
                    if line is not None:
                        note(line(g));continue
                    hp = g['final_hp'];extra = '' if g.get('replay_ok') is None else f', replay {"ok" if g["replay_ok"] else "DIFFERS: " + str(g["problem"])}'
                    note(f'seed {g["seed"]} focus {g["focus"]} {"/".join(g["agents"])}: winner {g["winner"]} hp {hp}, {len(g["turns"])} turns, '
                         f'search {g["search_seconds"]} s, {g["seconds"] / 60:.1f} min on {g["device"]}{extra}')
            (out / 'progress.json').write_text(json.dumps(dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), tasks=total, done=done, running=len(running),
                                                               queued=len(pending)), indent=1), encoding='utf-8')
            if stop and not running:break
    note(f'{label} ended')


def play(args):
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);path = out / 'config.json';agents = args.agents.split(',')
    if len(agents) != 2 or any(a not in SEARCHERS + ('model', 'strat', 'copy', 'step', 'learn') for a in agents):raise SystemExit('--agents FOCUS,OTHER from model, kill, tactic, search, strat, copy, step, learn')
    if 'step' in agents and not path.exists() and not args.tactic_model:raise SystemExit('step needs --tactic-model (the strategy value a turn end is scored with)')
    if 'strat' in agents and not path.exists() and not args.strat_model:raise SystemExit('strat needs --strat-model')
    if 'copy' in agents and not path.exists() and not args.copy_model:raise SystemExit('copy needs --copy-model')
    if path.exists():
        cfg = json.loads(path.read_text(encoding='utf-8'))
        cfg.update(workers=args.workers, evening_workers=args.evening_workers, evening_first_cpu=args.evening_first_cpu, out=str(out))  # pacing may change
        if '--gpu-workers' in sys.argv:cfg['gpu_workers'] = args.gpu_workers
        if cfg['agents'] != agents:raise SystemExit(f'{out} holds {cfg["agents"]} games')
    else:
        if 'tactic' in agents and not args.tactic_model:raise SystemExit('tactic needs --tactic-model')
        cfg = base_config(args, out);cfg.update(agents=agents, seeds=mc.parse_seeds(args.seeds))
        if args.race:  # tactic --even-only: the first W worlds for every option, the rest for the options still ahead (mcts_calibrate.decide)
            first, lead = args.race.split(',');cfg['race'] = [int(first), float(lead)]
        if args.even_batch:cfg['even_batch'] = int(args.even_batch)
        if args.step_depth:cfg['step_depth'] = int(args.step_depth)
        if args.step_shadow:cfg['step_shadow'] = float(args.step_shadow)
        if args.even_skip:cfg['even_skip'] = [x for x in args.even_skip.split(',') if x]
        if args.tactic_own_only:cfg['tactic_own_only'] = True
        if args.worlds:cfg['worlds'] = int(args.worlds)
        if args.line_opponent:cfg['line_opponent'] = True
        if args.shadow_opponent:cfg['shadow_opponent'] = True
        if args.step_skip:cfg['step_skip'] = [x for x in args.step_skip.split(',') if x]
        if args.step_only:cfg['step_only'] = [x for x in args.step_only.split(',') if x]
        if args.step_same:cfg['step_same'] = [x for x in args.step_same.split(',') if x]
        if args.record_rows:
            if 'tactic' not in agents:raise SystemExit('--record-rows keeps the decisions of tactic seats')
            cfg['record_rows'] = True
        if args.label_only:
            if not args.record_rows:raise SystemExit('--label-only only makes sense with --record-rows')
            cfg['label_only'] = True
        if args.hp:cfg['hp'] = int(args.hp)  # the focus seat's starting HP (the main run's current stage); default the full-game run's
        if 'learn' in agents:
            # the trainer's shaping weight (ygo_trainer --shaping): the rows' potentials must be the ones its own games carry
            cfg.update(learn_rows=True, learn_shaping=float(args.learn_shaping), trains_nothing=False)
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    done = {r['seed'] for r in ks.read_jsonl(out / 'games.jsonl')}
    specs = [dict(key=f'seed {s}', seeds=[s], agents=agents) for s in cfg['seeds'] if s not in done]
    run_pool(cfg, specs, f'play {"/".join(agents)}')


# ---------------------------------------------------------------- whole games for the strategy model (2026-11-20)
# User: 「策略模型如果要訓練就跑整場的，用收尾根本無法展現策略」.  The first paired run showed it: a strategy side that judges a
# move by the board at the end of the turn (A's next-turn events + a "win later" no better than the critic) changed 0.7
# moves a game, and 6 moves in 4 games even with every option compared evenly.  So the strategy model learns from whole
# games: the model plays both seats; at some decisions of each seat every option is played once and the game played out
# to the end (model on both seats).  What the strategy model reads is the board that seat passed its turn on after the
# option; what it learns is who won the whole game.  Next to it, for an honest test on deals it has not seen: the same
# options in worlds resampled from the seat's own view, each to the end of the turn only -- what the strategy side can
# know when it chooses -- so "the move it would pick" can be scored by that move's whole game in the true deal.
def own_view(env, seat):
    """What `seat` sees card by card (user, 2026-11-20: 「進攻力跟防守力是相對的，對方用甚麼方式進攻，就可以相對方式應對，所以
    對牌也會是一種防守」 -- the state has to say which cards answer which, so the counts of board() are not enough): its own
    hand / front / back / grave; the other seat's front, what shows of its back and how many cards it holds unseen.
    front: [card, attack, has attacked, cannot attack, equipment]; back: [card or '?', ready, active, mode]."""
    return view_of(env.snapshot(seat), seat)


def view_of(view, seat):
    """own_view from a view already taken: env.snapshot(seat), or a seat's state in a frame of a recorded human game
    (prototype/replays.py: the same structure)."""
    me = view['players'][seat];op = view['players'][1 - seat]
    def mon(c):
        return [c.get('base'), c.get('attack'), int(bool(c.get('used'))), int(bool(c.get('no_attack') or c.get('passive'))),
                [(e.get('base') if isinstance(e, dict) else str(e).split(' ')[0]) for e in (c.get('equip') or [])]]
    rear = lambda c: [c.get('base') or '?', int(bool(c.get('ready'))), int(bool(c.get('active'))), c.get('mode')]
    names = lambda zone: [c.get('base') for c in (zone or []) if c]
    return dict(hp=[me.get('hp'), op.get('hp')], hand=names(me.get('hand')), front=[mon(c) for c in (me.get('front') or []) if c],
                back=[rear(c) for c in (me.get('back') or []) if c], grave=names(me.get('grave')), deck=me.get('deck'),
                o_front=[mon(c) for c in (op.get('front') or []) if c], o_back=[rear(c) for c in (op.get('back') or []) if c],
                o_hand=op.get('hand_count'), o_grave=op.get('grave_count'), o_deck=op.get('deck'))


def public_log(env):
    """The game's public log so far (what both seats are told happened: who activated, summoned, attacked what)."""
    return env.position()['world']['log']


class TurnLog:
    """Turn by turn, for the state and its change from turn to turn (user, 2026-11-20: 「回合模型輸出是一種狀態，而回合跟回合
    的關係就是狀態的改變」): per turn of either seat the mover's first and last own decision (the summary its critic reads,
    the critic's value; at the first one also what it sees in numbers), the kinds of moves it made, hp before and after and
    what it sees once the turn has passed.  limit: only that many turns.  cards: also what the mover sees card by card at
    its first decision and once the turn has passed (own_view), and the public log of the turn."""

    def __init__(self, env, limit=None, cards=False):
        self.rows = [];self.limit = limit;self.cards = cards;self.cur = None;self._open(env)

    def _open(self, env):
        self.cur = dict(round=env.round, mover=env.turn, hp0=list(env.hp), first=None, last=None, types=collections.Counter())
        if self.cards:self.at = len(public_log(env))

    def see(self, env, actor, answer, choice):
        c = self.cur
        if c is None or actor != c['mover']:return
        if c['first'] is None:
            c['first'] = dict(s=pack(answer[3]), v=round(float(answer[2]), 4), board=board(env, actor))
            if self.cards:c['first']['cards'] = own_view(env, actor)
        c['last'] = (answer[3], answer[2]);c['types'][env.option_types()[choice]] += 1

    def after(self, env):
        c = self.cur
        if c is None:return
        over = env.winner is not None or not env.live
        if over or (env.round, env.turn) != (c['round'], c['mover']):
            c['last'] = None if c['last'] is None else dict(s=pack(c['last'][0]), v=round(float(c['last'][1]), 4))
            c['types'] = dict(c['types']);c['hp1'] = list(env.hp);c['winner'] = env.winner if over else None;c['close'] = board(env, c['mover'])
            if self.cards:c['cards1'] = own_view(env, c['mover']);c['log'] = public_log(env)[self.at:]
            self.rows.append(c);self.cur = None
            if not over and (self.limit is None or len(self.rows) < self.limit):self._open(env)


def zpack(a):
    np = ks.G['np'];return base64.b64encode(zlib.compress(np.asarray(a, dtype=np.float16).tobytes(), 6)).decode('ascii')


def zunpack(text):
    import numpy as np
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype=np.float16).astype(np.float32)


class AfterEval:
    """The state evaluator of one step of looking ahead (after_state.py fit): the main model's own value of the state plus
    a learned correction, as the strategy value of the board the turn will be passed on."""

    def __init__(self, path):
        torch = ks.G['torch'];nn = torch.nn;d = torch.load(path, map_location='cpu', weights_only=True);self.torch = torch
        if 'after_head' in d:  # --model net: a copy of the main network reads the state row itself, a small head gives the correction
            from rl_duel.checkpoint import load
            self.kind = 'net';self.body = load(path, strict_engine=False)[0].to(ks.G['device']).eval();h = int(d['after_hidden']);self.at = d.get('after_at', 'root')
            self.net = nn.Sequential(nn.Linear(self.body.width, h), nn.GELU(), nn.Linear(h, 1)).to(ks.G['device']);self.net.load_state_dict(d['after_head']);self.net.eval()
            return
        self.kind = 'head';h = int(d['hidden'])
        self.net = nn.Sequential(nn.Linear(len(d['mean']), h), nn.GELU(), nn.Dropout(float(d.get('dropout') or 0.)), nn.Linear(h, h // 2), nn.GELU(), nn.Linear(h // 2, 1))
        self.net.load_state_dict(d['state']);self.net.eval();self.mean = d['mean'].numpy();self.std = d['std'].numpy();self.at = d.get('at', 'root')

    def many(self, raws, bases):
        """--model net, the lines of one decision in one pass.  raws: (state row, the seat's memory before that decision) of each line."""
        torch = self.torch;np = ks.G['np'];dev = ks.G['device']
        with torch.no_grad():
            states = torch.as_tensor(np.stack([r[0] for r in raws]).astype(np.float32), device=dev)
            summary = self.body.encode_states(states)[2];summary = self.body.remember(summary, (torch.cat([r[1][0].float() for r in raws]), torch.cat([r[1][1].float() for r in raws])))[0]
            y = self.net(summary.float()).squeeze(-1).cpu().numpy()
        out = []
        for b, d in zip(bases, y):
            b = min(1 - 1e-4, max(1e-4, b));out.append(1. / (1. + math.exp(-(math.log(b / (1 - b)) + float(d)))))
        return out

    def __call__(self, x, base):
        b = min(1 - 1e-4, max(1e-4, base))
        with self.torch.no_grad():y = float(self.net(self.torch.as_tensor(((x - self.mean) / self.std)[None], dtype=self.torch.float32))[0, 0])
        return 1. / (1. + math.exp(-(math.log(b / (1 - b)) + y)))


def line_value(r):
    """What a line of step_decide is worth to the seat: won / lost inside the turn; the strategy value of the board the turn
    was passed on; or, cut at the seat's next main decision, the evaluator's value of that state (without an evaluator the
    main model's own value there)."""
    G = ks.G;np = G['np'];A = G['tactic']
    if r['after'] is not None:return head(A['win'], np.array([r['after']['v']], dtype=np.float32))
    if r['inside'] in ('won', 'lost'):return 1. if r['inside'] == 'won' else 0.
    st = r['root'];trail = r.get('trail') or []
    if st is None or not trail:return float('nan')
    base = head(A['win'], np.array([trail[-1][1]], dtype=np.float32));ev = G.get('after_eval')  # the main model's value where the line was cut
    if ev is None or len(trail) != 1 or ev.kind == 'net':return base  # a network evaluator scores the lines of a decision together (line_values)
    return ev(vector('full', unpack(st['s']), st['v'], st['hp'], st['board']), base)


def line_values(rs):
    """line_value of every line; with a network evaluator the lines that were cut at the next main decision go through it in one pass."""
    ev = ks.G.get('after_eval');out = [line_value(r) for r in rs]
    if ev is not None and ev.kind == 'net':
        idx = [i for i, r in enumerate(rs) if r['after'] is None and r['inside'] not in ('won', 'lost') and r.get('cut_raw') is not None]  # cut at the depth the evaluator judges
        if idx:
            for i, v in zip(idx, ev.many([rs[i]['cut_raw'] for i in idx], [out[i] for i in idx])):out[i] = v
    return out


def step_decide(cfg, env, a, mem, answer, position, seed, k):
    """Generator: one step of looking ahead at a main decision of seat `a` (2026-11-22; user: 「策略模型就是預先計算可能的狀態，
    並選擇最好結果的路」).  In worlds resampled from the seat's own view every option is played and the other seat answers,
    up to the seat's next main decision (about 2 moves; the verified strategy side plays about 20, to the end of the turn);
    the state evaluator says what each of those states is worth (line_value).  The rule is the strategy side's: the option
    with the best mean lead over the main model's move replaces it when the lead is at least `gap` and `even_z` standard
    errors over the worlds; with `race` the later worlds are played only for the options ahead after the first ones."""
    G = ks.G;np = G['np'];top = int(answer[0].argmax());descs = mc.option_descs(env, a);n = len(descs);race = cfg.get('race');t1 = time.time()
    pos = dict(env.position(), actor=a, id=position['id'], stage=position['stage']);ws = [];tries = 0;want = cfg['worlds']
    while len(ws) < want and tries < 3 * want:
        s = seed * 100000 + k * 97 + a * 13 + tries;tries += 1
        try:
            w = ks.world_env(G['sample_position'](pos, s), s, a)
            if w.actor != a or mc.option_descs(w, a) != descs:raise ValueError('another decision')
        except Exception:continue
        ws.append(w)
    ev = G.get('after_eval');keep = getattr(ev, 'kind', None) == 'net'  # a network evaluator reads the state row itself
    # main decisions of the seat a line is played to: an evaluator fitted at the second one (after_state.py --at root2) is asked there
    depth = max(1, int(cfg.get('step_depth') or (2 if getattr(ev, 'at', 'root') == 'root2' else 1)))
    S = np.full((n, max(1, len(ws))), np.nan)
    def lines(pairs):
        jobs = [later(lambda i=i, j=j: play_on(ws[j].clone(), [ks.zeros() if s != a else mem[a] for s in (0, 1)], a, answer, i, whole=False, until_root=depth, keep_raw=keep,
                                               other='opp_model' if cfg.get('line_opponent') and G.get('opp_model') is not None else None))
                for i, j in pairs]
        got = yield from rolling(jobs, int(cfg.get('even_batch') or 64))
        for (i, j), v in zip(pairs, line_values(got)):S[i, j] = v
    first = race[0] if race and len(ws) > race[0] else len(ws);on = None
    yield from lines([(i, j) for j in range(first) for i in range(n)])
    if first < len(ws):
        with np.errstate(all='ignore'):m = np.nanmean(S[:, :first] - S[top, :first], 1)
        on = [i for i in range(n) if i != top and m[i] == m[i] and m[i] >= race[1]]
        if on:yield from lines([(i, j) for j in range(first, len(ws)) for i in on + [top]])
    lead = S - S[top];ok = ~np.isnan(lead);cnt = ok.sum(1);choice = top;best = None
    with np.errstate(all='ignore'):mean = np.where(cnt > 0, np.nansum(lead, 1) / np.maximum(cnt, 1), -np.inf)
    mean[top] = -np.inf
    if on is not None:mean = np.array([mean[i] if i in on else -np.inf for i in range(n)])
    # step_skip / step_only (2026-11-22, a check): kinds of options it may not / may only change to.  Half of what one step
    # changes against Hell is "end the turn / pass instead of acting" -- level at the end of the turn by the strategy value
    # (an option that ends the turn is scored with the critic's value of the decision itself, which counts on the model's own
    # move), and those games are lost.
    types = list(env.option_types());skip = cfg.get('step_skip') or ();only = cfg.get('step_only') or ()
    if skip or only:mean = np.array([mean[i] if types[i] not in skip and (not only or types[i] in only) else -np.inf for i in range(n)])
    # step_same (2026-11-22 22:30): no change across these kinds -- neither to one of them nor away from one.  A line that
    # ends the turn at once is scored exactly (the strategy value), a line that goes on by the evaluator's estimate; the
    # estimate's error at a decision is the same in every world, so 2 standard errors over the worlds do not guard that
    # comparison (a1-noend-v002-hell: without the changes to end / pass 55.5% against 45.0% with them, p 0.01).
    same = cfg.get('step_same') or ()
    if same:mean = np.array([mean[i] if (types[i] in same) == (types[top] in same) else -np.inf for i in range(n)])
    if n > 1 and np.isfinite(mean).any():
        best = int(np.argmax(mean));x = lead[best][ok[best]];gap = cfg.get('gap') or 0.
        if len(x) >= 2 and mean[best] >= gap and mean[best] >= float(cfg.get('even_z') or 0.) * x.std(ddof=1) / math.sqrt(len(x)):choice = best
    info = dict(changed=bool(choice != top), worlds=len(ws), lines=int((~np.isnan(S)).sum()), lead=None if best is None else round(float(mean[best]), 4), seconds=round(time.time() - t1, 2))
    if choice != top:info['kind'] = [types[top], types[choice]]  # the model's move -> its move
    share = float(cfg.get('step_shadow') or 0.)  # a check, not part of the decision: what the look to the end of the turn says there (shadow)
    if share and n > 1 and len(ws) >= 2 and (choice != top or np.random.default_rng(seed * 1009 + k).random() < share):
        info['shadow'] = yield from shadow(cfg, a, mem, answer, pos, descs, top, choice, seed, k)
    return choice, info


def shadow(cfg, a, mem, answer, pos, descs, top, choice, seed, k):
    """Generator: the teacher's look at a decision step_decide has made (2026-11-22) -- every option to the end of the turn in
    worlds other than the ones it chose on.  Against Hell one step with the evaluator loses about 10 points to the main model
    alone while the explore deals call its changes a small gain; this asks the teacher about the very moves it changed in
    real games (and, at a share of the other decisions, what the teacher would have changed).  It changes nothing: the
    game goes on with step_decide's choice."""
    G = ks.G;np = G['np'];A = G['tactic'];want = cfg['worlds'];ws = [];tries = 0;n = len(descs)
    while len(ws) < want and tries < 3 * want:
        s = seed * 100000 + k * 97 + a * 13 + 5000 + tries;tries += 1
        try:
            w = ks.world_env(G['sample_position'](pos, s), s, a)
            if w.actor != a or mc.option_descs(w, a) != descs:raise ValueError('another decision')
        except Exception:continue
        ws.append(w)
    if len(ws) < 2:return None
    pairs = [(i, j) for j in range(len(ws)) for i in range(n)]
    other = 'opp_model' if cfg.get('shadow_opponent') and G.get('opp_model') is not None else None  # the teacher told who the seat is really playing against
    jobs = [later(lambda i=i, j=j: play_on(ws[j].clone(), [ks.zeros() if s != a else mem[a] for s in (0, 1)], a, answer, i, whole=False, other=other)) for i, j in pairs]
    got = yield from rolling(jobs, int(cfg.get('even_batch') or 64));S = np.full((n, len(ws)), np.nan)
    for (i, j), r in zip(pairs, got):
        if r['after'] is not None:S[i, j] = head(A['win'], np.array([r['after']['v']], dtype=np.float32))
        elif r['inside'] in ('won', 'lost'):S[i, j] = 1. if r['inside'] == 'won' else 0.
    lead = S - S[top]
    def one(i):
        x = lead[i][~np.isnan(lead[i])]
        return (round(float(x.mean()), 4), round(float(x.std(ddof=1) / math.sqrt(len(x))), 4)) if len(x) >= 2 else (None, None)
    rows = [(i,) + one(i) for i in range(n) if i != top];rows = [r for r in rows if r[1] is not None];pick = top;best = max(rows, key=lambda r: r[1]) if rows else None
    if best is not None and best[1] >= .03 and best[1] >= 2. * best[2]:pick = best[0]  # the rule of looking ahead one turn
    out = dict(worlds=len(ws), options=n, best_lead=None if best is None else best[1], teacher_changes=bool(pick != top), prior_top=round(float(answer[0][top]), 4))
    if choice != top:
        m, se = one(choice);out.update(lead=m, se=se, same=bool(pick == choice), prior=round(float(answer[0][choice]), 5), type=descs[choice][:60], type_top=descs[top][:60])
    return out


def play_on(env, mem, seat, answer, option, whole=True, limit=4000, keep=0, cards=False, raw=False, until_root=False, keep_raw=False, other=None):
    """Generator: `option` at `seat`'s pending decision (answer: the model's answer there), then the model (argmax) on both
    seats -- to the end of the game (whole), or until `seat` has passed the turn of the horizon (its current turn; from a
    decision in the other seat's turn its next own turn, as the search counts).  after: the board that turn was passed on,
    as A's turn-end examples describe it (the summary and the critic's value at the last own decision before it, hp and
    visible counts once it passed); inside: the game ended before that.  keep: the next that many turns after it, turn by
    turn (TurnLog) -- how the state went on."""
    mem = list(mem);t = ks.start(env, seat);last = (answer[3], answer[2]);after = None;n = 0;log = None;at = len(public_log(env)) if cards and whole else 0;first = root = root2 = cut_raw = None;trail = []
    env.advance(option);mem[seat] = answer[1];t = ks.sync(env, seat, t)
    while env.winner is None and env.live and n < limit:
        if after is None and ks.past(env, seat, t, 1):
            after = dict(s=pack(last[0]), v=round(float(last[1]), 4), hp=[env.hp[seat], env.hp[1 - seat]], board=board(env, seat))
            if cards:after['cards'] = own_view(env, seat)
            if cards and whole:after['log'] = public_log(env)[at:]  # what happened from the option to the end of the turn, answers of the other seat included
            if not whole:break
            if keep:log = TurnLog(env, keep, cards)
        # other (2026-11-22, a check): the name of another network in G that answers for the other seat ('opp_model': the
        # checkpoint the seat is really playing against) -- by default a line counts on the other seat playing as the model does
        a = env.actor;ans = yield from mc.ask_s(env, mem[a], other if a != seat else None);choice = int(ans[0].argmax())
        if a == seat and after is None:
            last = (ans[3], ans[2])
            # first (2026-11-22): the seat's next own decision after the option, still inside the turn -- the state one step of
            # looking ahead reaches (the option, then the other seat's answers).  Kept to see whether a state evaluator there
            # can stand in for playing the line to the end of the turn; n: how many moves were played to get there.
            # root: the same at its next MAIN decision (the option's own follow-up choices -- targets, costs -- are behind it).
            if first is None or (root is None and env.phase == 'root'):
                here = dict(s=pack(ans[3]), v=round(float(ans[2]), 4), hp=[env.hp[seat], env.hp[1 - seat]], board=board(env, seat), n=n, phase=env.phase)
                if first is None:first = here
                if root is None and env.phase == 'root':
                    root = here
                    # raw (explore --explore-after): what the main network itself reads there -- the state row (zlib: 3% of it is
                    # not zero) and the seat's memory before that decision -- so that a copy of the network can be trained as the
                    # evaluator of that state, not only a head on the main model's summary (after_state.py)
                    if raw:root = dict(here, zs=zpack(env.features()[0]), mh=pack(mem[a][0].float().cpu().numpy()[0]), mc=pack(mem[a][1].float().cpu().numpy()[0]))
            # trail: the main model's value at every main decision of the seat along the line (how many moves in, the value) --
            # how deep a line must be played before its value says where the turn ends (analysis/depth.py)
            if env.phase == 'root':
                trail.append([n, round(float(ans[2]), 4)])
                # root2: the second main decision, kept like root (an evaluator there has less of the turn left to foresee;
                # with the main model's own value two steps are worth about 20% of the teacher's changes, one step nothing)
                if raw and len(trail) == 2:
                    root2 = dict(s=pack(ans[3]), v=round(float(ans[2]), 4), hp=[env.hp[seat], env.hp[1 - seat]], board=board(env, seat), n=n, zs=zpack(env.features()[0]),
                                 mh=pack(mem[a][0].float().cpu().numpy()[0]), mc=pack(mem[a][1].float().cpu().numpy()[0]))
                # cut_raw: what the network reads where the line is cut, for the evaluator at once (step_decide), not for a record
                if keep_raw and len(trail) == until_root:cut_raw = (ks.G['np'].array(env.features()[0], dtype=ks.G['np'].float32), mem[a])
            if until_root and len(trail) >= until_root:break  # looking ahead that many main decisions only: the line is cut there
        if log is not None:log.see(env, a, ans, choice)
        env.advance(choice);mem[a] = ans[1];t = ks.sync(env, seat, t);n += 1
        if log is not None:log.after(env)
    w = env.winner
    return dict(after=after, inside=None if after is not None or w is None else ('won' if w == seat else 'lost'),
                won=None if w is None or (after is not None and not whole) else int(w == seat), hp=list(env.hp), steps=n, first=first, root=root, root2=root2, cut_raw=cut_raw, trail=trail,
                turns=log.rows if log is not None else [])


def option_z(state, actions, memory):
    """What the main model has worked out about each option at a decision: the activations its policy head scores
    (CardNet: gelu(logit(option + what it attends to on the board, the decision summary, the other options))), one row an
    option.  The strategy network reads these (strat_net.py, 2026-11-22): the raw option rows alone were only memorised.
    One pass of its own, outside the batches -- it runs at kept decisions and at the strategy network's decisions only."""
    G = ks.G;np = G['np'];torch = G['torch'];net = G['model'];dev = G['device'];box = [];n = int(np.asarray(actions).shape[0])
    hook = net.logit.register_forward_hook(lambda module, inputs, output: box.append(output))
    try:
        with torch.no_grad():
            net(torch.as_tensor(np.asarray(state)[None], device=dev), torch.as_tensor(np.asarray(actions), device=dev), torch.zeros(n, dtype=torch.long, device=dev),
                counts=np.asarray([n]), memory=memory)
    finally:hook.remove()
    return torch.nn.functional.gelu(box[0]).float().cpu().numpy()


def copy_scores(state, actions, memory):
    """The copy of the main network (strat_tune.py) asked at one decision: it reads what the main model read there -- the
    state row, the option rows, the main model's memory of the seat before the decision (the copy keeps no memory of its
    own: it was trained on the main model's) -- and returns its log probability of each option.  32-bit, as it was trained."""
    G = ks.G;np = G['np'];torch = G['torch'];net = G['copy'];dev = G['device'];n = int(np.asarray(actions).shape[0]);lead = G.get('copy_head')
    with torch.no_grad():
        if lead is not None:lead[1].clear()
        logits = net(torch.as_tensor(np.asarray(state, dtype=np.float32)[None], device=dev), torch.as_tensor(np.asarray(actions, dtype=np.float32), device=dev),
                     torch.zeros(n, dtype=torch.long, device=dev), counts=np.asarray([n]), memory=(memory[0].float(), memory[1].float()))[0].float()
        # a lead predictor (strat_lead.py): its head on the activations the policy head scores gives each option a number; the
        # number minus that of the main model's move is the predicted lead (the caller subtracts)
        if lead is not None:return lead[0](torch.nn.functional.gelu(lead[1][0]).float()).squeeze(-1).cpu().numpy()
    return torch.log_softmax(logits, 0).cpu().numpy()


def raw_inputs(state, memory):
    """What the main network itself reads at a decision, kept so that a copy of it can be trained on the decision
    (strat_tune.py, 2026-11-22): the state row and the seat's memory before the decision (16-bit floats)."""
    out = dict(st=pack(state))
    if memory is not None:out.update(mh=pack(memory[0].float().cpu().numpy()[0]), mc=pack(memory[1].float().cpu().numpy()[0]))
    return out


def later(make):
    """A generator that builds its real one (and the board copy that needs) only when it starts."""
    return (yield from make())


def rolling(gens, width):
    """mc.gather, but at most `width` generators run at a time and a finished one is replaced at once: whole games and
    turn-long lines side by side keep the batch full."""
    gens = list(gens);values = [None] * len(gens);pending = {};nxt = 0
    def fill():
        nonlocal nxt
        while len(pending) < width and nxt < len(gens):
            i = nxt;nxt += 1
            try:pending[i] = next(gens[i])
            except StopIteration as stop:values[i] = stop.value
    fill()
    while pending:
        order = list(pending);flat = [];sizes = []
        for i in order:flat += pending[i];sizes.append(len(pending[i]))
        answers = yield flat;at = 0
        for i, size in zip(order, sizes):
            part = answers[at:at + size];at += size
            try:pending[i] = gens[i].send(part)
            except StopIteration as stop:
                values[i] = stop.value;del pending[i]
        fill()
    return values


def explore_game(cfg, seed):
    """Generator: one deal (opened like real_game).  The model plays both seats; of each seat's main decisions with a choice
    cfg['branches'] are kept at random, and from each of them every option is played out (see above)."""
    G = ks.G;np = G['np'];focus = seed % 2;t0 = time.time();rng = np.random.default_rng(seed * 31 + 5);want = cfg['branches']
    env0 = G['xz'].DuelEnv(seed, cfg['hp'], focus, 4000, 2000);env0.use_virtual_reveal_time();env0.observation()
    position = dict(env0.position(), actor=focus, id=f'opening-{seed}', stage=-1)
    env = ks.world_env(G['sample_position'](position, seed), seed, focus)
    mem = [ks.zeros(), ks.zeros()];kept = {0: [], 1: []};seen = [0, 0];n = 0;keep = int(cfg.get('explore_turns') or 0);cards = bool(cfg.get('explore_cards'))
    log = TurnLog(env, None, cards) if keep else None
    while env.winner is None and env.live and n < 4000:
        a = env.actor;answer = yield from mc.ask_s(env, mem[a]);top = int(answer[0].argmax())
        if log is not None:log.see(env, a, answer, top)
        if env.phase == 'root' and env.n_options > 1:
            seen[a] += 1;slot = None
            if len(kept[a]) < want:slot = len(kept[a]);kept[a].append(None)
            else:
                j = int(rng.integers(seen[a]));slot = j if j < want else None  # reservoir: every such decision equally likely
            if slot is not None:
                kept[a][slot] = dict(env=env.clone(), mem=list(mem), answer=answer, top=top, k=n, nth=seen[a], own=bool(env.turn == a), round=env.round,
                                     hp=[env.hp[a], env.hp[1 - a]], descs=mc.option_descs(env, a), types=list(env.option_types()), board=board(env, a),
                                     cards=own_view(env, a) if cards else None,
                                     acts=np.array(env.features()[1], dtype=np.float32),  # what the network reads of each option (strat_net.py, 2026-11-22)
                                     z=option_z(*env.features(), mem[a]), state=np.array(env.features()[0], dtype=np.float32) if cfg.get('explore_state') else None)
        env.advance(top);mem[a] = answer[1];n += 1
        if log is not None:log.after(env)
    out = dict(protocol='explore-v2' if keep else 'explore-v1', seed=seed, focus=focus, status='done', winner=env.winner, final_hp=list(env.hp), decisions=n,
               main_decisions=list(seen), turns=log.rows if log is not None else [], branches=[], device=str(G['device']))
    if ks.stop_requested():out['status'] = 'stopped';return out
    jobs = [];index = [];worlds = cfg.get('explore_worlds', 8);whole = cfg.get('explore_whole', True)
    # --race W,LEAD (2026-11-22): every option is played out in the first W worlds only; the other worlds are played for the
    # options that lead the main model's move by LEAD or more over those W (and for the main model's move).  On x3-explore
    # "2 worlds, then on with +0.02" kept all of the whole games looking ahead gains with 37% of the lines
    # (analysis/lookahead_budget.py); an option that was dropped keeps its W values.
    race = cfg.get('explore_race');after_raw = bool(cfg.get('explore_after'))
    for a in (0, 1):
        for b in kept[a]:
            b['late'] = []
            b['rows'] = [dict(desc=d[:160], type=b['types'][i], prior=round(float(b['answer'][0][i]), 5), a=pack(b['acts'][i]), z=pack(b['z'][i]), sampled=[])
                         for i, d in enumerate(b['descs'])]
            for i in range(len(b['descs'])):
                # --no-whole (teacher data for the strategy network): only the resampled worlds to the end of the turn
                if whole:jobs.append(later(lambda b=b, a=a, i=i: play_on(b['env'].clone(), b['mem'], a, b['answer'], i, keep=keep, cards=cards)));index.append((b, i, None))
            pos = dict(b['env'].position(), actor=a, id=position['id'], stage=position['stage']);got = 0;tries = 0;b['world_errors'] = 0
            while got < worlds and tries < 3 * worlds:
                ws = seed * 100000 + b['k'] * 97 + a * 13 + tries;tries += 1
                try:
                    w = ks.world_env(G['sample_position'](pos, ws), ws, a)
                    if w.actor != a or mc.option_descs(w, a) != b['descs']:raise ValueError('another decision')
                except Exception:
                    b['world_errors'] += 1;continue
                if race and got >= race[0]:b['late'].append(w)
                else:
                    for i in range(len(b['descs'])):
                        jobs.append(later(lambda b=b, a=a, i=i, w=w: play_on(w.clone(), [ks.zeros() if s != a else b['mem'][a] for s in (0, 1)], a, b['answer'], i,
                                                                             whole=False, cards=cards, raw=after_raw)))
                        index.append((b, i, got))
                got += 1
            b['worlds'] = got
    results = yield from rolling(jobs, cfg.get('explore_batch', 48))
    for (b, i, world), r in zip(index, results):
        if world is None:b['rows'][i].update(after=r['after'], inside=r['inside'], won=r['won'], final_hp=r['hp'], steps=r['steps'], turns=r['turns'])
        else:b['rows'][i]['sampled'].append(dict(after=r['after'], inside=r['inside'], first=r['first'], root=r['root'], root2=r['root2'], steps=r['steps'], trail=r['trail']))
    if race:
        A = G['tactic'];jobs = [];index = []
        def score(s):  # as strat_net.win_scores scores a line: won / lost inside the turn, else the strategy value of the board the turn was passed on
            if s['after'] is None:return 1. if s['inside'] == 'won' else (0. if s['inside'] == 'lost' else float('nan'))
            return head(A['win'], np.array([s['after']['v']], dtype=np.float32))
        for a in (0, 1):
            for b in kept[a]:
                top = b['top'];first = [score(s) for s in b['rows'][top]['sampled']];on = []
                for i, row in enumerate(b['rows']):
                    if i == top:continue
                    d = [x for x in (score(s) - t0 for s, t0 in zip(row['sampled'], first)) if x == x]
                    if d and sum(d) / len(d) >= race[1]:on.append(i)
                b['on'] = on
                for w in (b['late'] if on else []):
                    for i in on + [top]:
                        jobs.append(later(lambda b=b, a=a, i=i, w=w: play_on(w.clone(), [ks.zeros() if s != a else b['mem'][a] for s in (0, 1)], a, b['answer'], i,
                                                                             whole=False, cards=cards, raw=after_raw)))
                        index.append((b, i))
                b['late'] = []
        results = yield from rolling(jobs, cfg.get('explore_batch', 48))
        for (b, i), r in zip(index, results):b['rows'][i]['sampled'].append(dict(after=r['after'], inside=r['inside'], first=r['first'], root=r['root'], root2=r['root2'], steps=r['steps'], trail=r['trail']))
    for a in (0, 1):
        for b in kept[a]:
            out['branches'].append(dict(seat=a, k=b['k'], nth=b['nth'], own=b['own'], round=b['round'], hp=b['hp'], board=b['board'], cards=b['cards'], v=round(float(b['answer'][2]), 4),
                                        s=pack(b['answer'][3]), top=b['top'], worlds=b['worlds'], world_errors=b['world_errors'], options=b['rows'],
                                        **(dict(race=dict(first=race[0], lead=race[1], on=b['on'])) if race else {}),
                                        **(raw_inputs(b['state'], b['mem'][a]) if b['state'] is not None else {})))
    out['seconds'] = round(time.time() - t0, 1)
    return out


def explore_task(spec):
    cfg = ks.G['cfg'];out = []
    for seed in spec['seeds']:
        if ks.stop_requested():break
        try:out.append(mc.drive(explore_game(cfg, seed)))
        except Exception as exc:  # one bad deal does not lose the others of the task
            out.append(dict(protocol='explore-v1', seed=seed, status='failed', problem=f'{type(exc).__name__}: {exc}'[:300]))
    return out


def explore(args):
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);path = out / 'config.json'
    if path.exists():
        cfg = json.loads(path.read_text(encoding='utf-8'))
        cfg.update(workers=args.workers, evening_workers=args.evening_workers, evening_first_cpu=args.evening_first_cpu, out=str(out))
        if '--gpu-workers' in sys.argv:cfg['gpu_workers'] = args.gpu_workers
        if args.explore_state:cfg['explore_state'] = True  # may be switched on for the deals still to come
        if args.explore_after:cfg['explore_after'] = True
    else:
        cfg = base_config(args, out);cfg.update(agents=['model', 'model'], seeds=mc.parse_seeds(args.seeds), branches=args.branches, explore_turns=args.explore_turns,
                                                explore_state=bool(args.explore_state), explore_after=bool(args.explore_after),
                                                explore_cards=bool(args.explore_cards), explore_whole=not args.no_whole,
                                                explore_worlds=args.explore_worlds, explore_batch=args.explore_batch, gpu_fraction=args.gpu_fraction or cfg['gpu_fraction'])
        if args.race:
            first, lead = args.race.split(',');cfg['explore_race'] = [int(first), float(lead)]
            if not args.tactic_model:raise SystemExit('--race needs --tactic-model (the strategy value the lines are scored with)')
            if load_tactic(args.tactic_model)['win']['what'] != 'value':raise SystemExit('--race scores a line by the critic\'s value alone: the strategy value must read \'value\'')
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    done = {r['seed'] for r in ks.read_jsonl(out / 'games.jsonl')};todo = [s for s in cfg['seeds'] if s not in done];n = max(1, args.chunk)
    specs = [dict(key=f'seeds {todo[i]}-{todo[min(i + n, len(todo)) - 1]}', seeds=todo[i:i + n]) for i in range(0, len(todo), n)]
    def line(g):
        if g['status'] != 'done':return f'seed {g["seed"]} {g["status"]}: {g.get("problem")}'
        rolls = sum(len(b['options']) for b in g['branches'])
        return (f'seed {g["seed"]}: winner {g["winner"]} hp {g["final_hp"]}, {g["decisions"]} decisions, {len(g["branches"])} branches, '
                f'{rolls} {"whole games" if cfg.get("explore_whole", True) else "options looked ahead"}, '
                f'{g["seconds"]:.0f} s on {g["device"]}')
    run_pool(cfg, specs, 'explore', task=explore_task, line=line)


def replay(args):
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);path = out / 'config.json'
    rows = [g for g in ks.read_jsonl(FULLGAME / 'games.jsonl') if g.get('kind') == 'fullgame' and g.get('winner') is not None
            and (g.get('baseline') or {}).get('winner') is not None]
    if args.only_device:rows = [g for g in rows if g['device'] == args.only_device]
    if path.exists():
        cfg = json.loads(path.read_text(encoding='utf-8'));cfg.update(workers=args.workers, evening_workers=args.evening_workers, out=str(out))
    else:
        cfg = base_config(args, out);cfg.update(agents=['recorded', 'model'], source=str(FULLGAME), counter=True)
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    done = {r['seed'] for r in ks.read_jsonl(out / 'games.jsonl')}
    specs = [dict(key=f'seed {g["seed"]}', seeds=[g['seed']], agents=['recorded', 'model'], counter=True,
                  record=dict(decisions=[dict(choice=d.get('choice')) for d in g['decisions']], winner=g['winner'], final_hp=g['final_hp'],
                              searched=g['searched'], search_timed_out=g['search_timed_out'], device=g['device']))
             for g in rows if g['seed'] not in done]
    run_pool(cfg, specs, 'replay')


# ---------------------------------------------------------------- reading the turn records
def load_games(dirs):
    games = []
    for d in dirs:
        for g in ks.read_jsonl(Path(d) / 'games.jsonl'):
            if g.get('status') != 'done' or g.get('winner') is None:continue
            if g.get('replay_ok') is False:continue
            g['source'] = Path(d).name;games.append(g)
    return games


def examples(games):
    """(start, end) examples.  start: the first own decision of a turn -> kill / hp taken in it.  end: the last own
    decision of a turn that did not end the game -> killed in the other seat's turn, hp lost in it, a win by the end of the
    next own turn.  `strong` says whether the side that produced the label was searching (not the bare model)."""
    start = [];end = []
    for g in games:
        rows = g['turns']
        for i, r in enumerate(rows):
            m = r['mover'];o = 1 - m
            if r['first'] is not None:
                start.append(dict(seed=g['seed'], source=g['source'], turn=i, mover=m, hp0=r['hp0'], s=r['first']['s'], v=r['first']['v'], hp=[r['first']['hp'][m], r['first']['hp'][o]],
                                  board=r['first']['board'], strong=bool(r['strong']), policy=r['policy'], kill=int(r['winner'] == m),
                                  taken=r['hp0'][o] - r['hp1'][o], model_instead=r.get('model_instead')))
            if r['last'] is None or r['winner'] is not None or i + 1 >= len(rows):continue
            nxt = rows[i + 1]
            if nxt['mover'] != o:continue  # the other turn was skipped: no defence label
            after = rows[i + 2] if i + 2 < len(rows) and rows[i + 2]['mover'] == m else None
            win2 = int(nxt['winner'] == m or (after is not None and after['winner'] == m))
            known = nxt['winner'] is not None or after is not None  # the next own turn was played (or the game ended before it)
            end.append(dict(seed=g['seed'], source=g['source'], turn=i, s=r['last']['s'], v=r['last']['v'], hp=[r['hp1'][m], r['hp1'][o]],
                            board=r.get('close') or r['last']['board'], type=r['last']['type'], policy=r['policy'], attacker=nxt['policy'], attacker_strong=bool(nxt['strong']),
                            die=int(nxt['winner'] == o), lost=r['hp1'][m] - nxt['hp1'][m], win2=win2 if known else None,
                            own_strong=bool(after['strong']) if after is not None else None, won=int(g['winner'] == m)))
    return start, end


def turns_report(args):
    games = load_games(args.data.split(','));start, end = examples(games);lines = [f'{len(games)} games, {len(start)} turn starts, {len(end)} turn ends']
    def rate(rows, key):return f'{sum(r[key] for r in rows)}/{len(rows)} = {sum(r[key] for r in rows) / len(rows):.1%}' if rows else '0/0'
    for label, sel in (('searching side moves', lambda r: r['strong']), ('model moves', lambda r: not r['strong'])):
        rows = [r for r in start if sel(r)]
        if rows:lines.append(f'turn starts, {label}: kill this turn {rate(rows, "kill")}, hp taken per turn {sum(r["taken"] for r in rows) / len(rows):.3f}')
    paired = [r for r in start if r.get('model_instead')]
    if paired:
        mk = [int(r['model_instead']['winner'] == r['mover']) for r in paired];sk = [r['kill'] for r in paired]
        mt = [r['hp0'][1 - r['mover']] - r['model_instead']['hp1'][1 - r['mover']] for r in paired];st = [r['taken'] for r in paired]
        lines.append(f'same board, {len(paired)} searched turns: the search kills in {sum(sk)}, the model playing that turn instead in {sum(mk)} '
                     f'(only the search {sum(a and not b for a, b in zip(sk, mk))}, only the model {sum(b and not a for a, b in zip(sk, mk))}); '
                     f'hp taken per turn {sum(st) / len(st):.3f} vs {sum(mt) / len(mt):.3f}')
    for label, sel in (('a searching side attacks next', lambda r: r['attacker_strong']), ('the model attacks next', lambda r: not r['attacker_strong'])):
        rows = [r for r in end if sel(r)]
        if rows:lines.append(f'turn ends, {label}: killed in the other turn {rate(rows, "die")}, hp lost {sum(r["lost"] for r in rows) / len(rows):.3f}')
    print('\n'.join(lines))


# ---------------------------------------------------------------- A: fit and cross-validate
def auc(y, p):
    import numpy as np
    y = np.asarray(y);p = np.asarray(p);pos = p[y == 1];neg = p[y == 0]
    if not len(pos) or not len(neg):return float('nan')
    order = np.argsort(np.concatenate([pos, neg]), kind='mergesort');ranks = np.empty(len(order));ranks[order] = np.arange(1, len(order) + 1)
    allp = np.concatenate([pos, neg])  # average ranks of ties
    for value in np.unique(allp):
        same = allp == value
        if same.sum() > 1:ranks[same] = ranks[same].mean()
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def train_head(X, y, kind, hidden, weight_decay, seed=0):
    """Standardised inputs -> (hidden ->) one output; logistic or squared loss plus weight_decay x squared weights, fitted
    to convergence (L-BFGS without a hidden layer, Adam with one) so the yes / no heads give usable probabilities."""
    import numpy as np, torch
    torch.manual_seed(seed);mean = X.mean(0);std = X.std(0) + 1e-3
    x = torch.as_tensor(((X - mean) / std).astype(np.float32));t = torch.as_tensor(np.asarray(y, dtype=np.float32))
    dims = [X.shape[1]] + ([hidden] if hidden else []) + [1];layers = []
    for a, b in zip(dims[:-1], dims[1:]):layers += [torch.nn.Linear(a, b), torch.nn.ReLU()]
    net = torch.nn.Sequential(*layers[:-1]);lin = [m for m in net if isinstance(m, torch.nn.Linear)]
    rate = float(min(max(t.mean(), 1e-3), 1 - 1e-3))
    with torch.no_grad():
        lin[-1].bias.fill_(math.log(rate / (1 - rate)) if kind == 'binary' else float(t.mean()))
        if not hidden:lin[-1].weight.zero_()
    loss_fn = torch.nn.BCEWithLogitsLoss() if kind == 'binary' else torch.nn.MSELoss()
    def total():return loss_fn(net(x).squeeze(-1), t) + weight_decay * sum((m.weight ** 2).sum() for m in lin)
    if hidden:
        opt = torch.optim.Adam(net.parameters(), lr=1e-2)
        for _ in range(800):
            opt.zero_grad();loss = total();loss.backward();opt.step()
    else:
        opt = torch.optim.LBFGS(net.parameters(), lr=1., max_iter=400, tolerance_grad=1e-8, tolerance_change=1e-12, line_search_fn='strong_wolfe')
        def closure():
            opt.zero_grad();loss = total();loss.backward();return loss
        opt.step(closure)
    return dict(kind=kind, mean=mean.astype(np.float32), std=std.astype(np.float32),
                layers=[(m.weight.detach().numpy().T.copy(), m.bias.detach().numpy().copy()) for m in lin])


def predict(h, X):
    import numpy as np
    z = (X - h['mean']) / h['std']
    for w, b in h['layers'][:-1]:z = np.maximum(z @ w + b, 0.)
    w, b = h['layers'][-1];y = (z @ w + b).reshape(-1)
    return 1. / (1. + np.exp(-np.clip(y, -30, 30))) if h['kind'] == 'binary' else y


def cross_validate(X, y, groups, kind, hidden, weight_decay, folds=5):
    import numpy as np
    seeds = sorted(set(groups));fold = {s: i % folds for i, s in enumerate(seeds)};g = np.array([fold[s] for s in groups]);pred = np.zeros(len(y), dtype=np.float32)
    for k in range(folds):
        test = g == k
        if not test.any() or test.all():continue
        pred[test] = predict(train_head(X[~test], np.asarray(y)[~test], kind, hidden, weight_decay), X[test])
    return pred


def features(rows, what):
    import numpy as np
    return np.stack([vector(what, unpack(r['s']), r['v'], r['hp'], r['board']) for r in rows])


def scrutiny(rows, y, pred, groups, hp_index):
    """Is a yes / no head more than the hp it reads?  Its score inside bands of the hp that drives the event (own hp for
    being killed, the other seat's hp for a kill) beside a head that reads hp only -- the strategy search compares ways of
    ending a turn at much the same hp, so this is the part it needs.  And: do its probabilities come true?"""
    import numpy as np
    hp_only = np.array([[r['hp'][0] / 10., r['hp'][1] / 10.] for r in rows], dtype=np.float32);p_hp = cross_validate(hp_only, y, groups, 'binary', 0, 1e-3)
    hp = np.array([r['hp'][hp_index] for r in rows]);bands = []
    for lo, hi in ((1, 2), (3, 4), (5, 99)):
        m = (hp >= lo) & (hp <= hi);yes = int(y[m].sum());enough = yes >= 5 and int(m.sum()) - yes >= 5
        bands.append(dict(lo=lo, hi=hi, turns=int(m.sum()), yes=yes, head=auc(y[m], pred[m]) if enough else None, hp_only=auc(y[m], p_hp[m]) if enough else None))
    said = []
    for lo, hi in ((0., .02), (.02, .1), (.1, .3), (.3, 1.01)):
        m = (pred >= lo) & (pred < hi)
        if m.any():said.append(dict(lo=lo, hi=min(hi, 1.), turns=int(m.sum()), predicted=float(pred[m].mean()), happened=float(y[m].mean())))
    return dict(hp='own' if hp_index == 0 else 'other', hp_only=auc(y, p_hp), bands=bands, said=said)


def fit(args):
    import numpy as np
    games = load_games(args.data.split(','));start, end = examples(games);report = dict(games=len(games), sources=dict(collections.Counter(g['source'] for g in games)))
    tasks = [('kill', 'binary', [r for r in start if r['strong']], 'kill', 'turn start, a searching side moves: kill this turn'),
             ('taken', 'real', [r for r in start if r['strong']], 'taken', 'turn start, a searching side moves: hp taken this turn'),
             ('die', 'binary', [r for r in end if r['attacker_strong']], 'die', 'turn end, a searching side attacks next: killed in the other turn'),
             ('lost', 'real', [r for r in end if r['attacker_strong']], 'lost', 'turn end, a searching side attacks next: hp lost in the other turn'),
             ('win2', 'binary', [r for r in end if r['win2'] is not None and r['own_strong'] is not False], 'win2', 'turn end: a win by the end of the next own turn'),
             ('later', 'binary', [r for r in end if r['win2'] == 0 and r['die'] == 0], 'won', 'turn end, neither of the two happened: the game won in the end')]
    wd = args.weight_decay
    candidates = (('value', 0, 1e-4), ('counts', 0, 1e-3), ('value+counts', 0, 1e-3), ('summary', 0, wd), ('full', 0, wd), ('full', 64, wd))
    heads = {};lines = [f'# A: board evaluator ({time.strftime("%Y-%m-%d %H:%M:%S")})', '', f'{len(games)} games ({report["sources"]}); 5 folds by deal.', '',
                        '| head | examples | yes rate / mean | critic value alone | hp + counts | value + hp + counts | summary + hp | all | all, hidden 64 | used | its mean prediction | its error vs always the mean |',
                        '|---|---|---|---|---|---|---|---|---|---|---|---|']
    report['heads'] = {}
    for name, kind, rows, key, text in tasks:
        if len(rows) < 50:lines.append(f'| {name} | {len(rows)} | too few | | | | | | | | | |');continue
        y = np.array([r[key] for r in rows], dtype=np.float32);groups = [r['seed'] for r in rows];scores = {};preds = {}
        for what, hidden, decay in candidates:
            pred = cross_validate(features(rows, what), y, groups, kind, hidden, decay);preds[f'{what}/{hidden}'] = pred
            scores[f'{what}/{hidden}'] = auc(y, pred) if kind == 'binary' else float(1 - ((pred - y) ** 2).mean() / max(y.var(), 1e-9))
        best = max(candidates[1:], key=lambda c: scores[f'{c[0]}/{c[1]}'])  # the critic's value alone is only the yardstick
        pred = preds[f'{best[0]}/{best[1]}'];skill = float(((pred - y) ** 2).mean() / max(((y.mean() - y) ** 2).mean(), 1e-9))  # < 1: better than the base rate
        report['heads'][name] = dict(text=text, examples=len(rows), mean=float(y.mean()), metric='auc' if kind == 'binary' else 'r2', scores=scores,
                                     used=f'{best[0]}/{best[1]}', mean_prediction=float(pred.mean()), squared_error_vs_base_rate=skill)
        if name in ('kill', 'die', 'win2'):report['heads'][name]['scrutiny'] = scrutiny(rows, y, pred, groups, 0 if name == 'die' else 1)
        lines.append(f'| {name}: {text} | {len(rows)} | {y.mean():.3f} | ' + ' | '.join(f'{scores[f"{c[0]}/{c[1]}"]:.3f}' for c in candidates)
                     + f' | {best[0]}/{best[1]} | {pred.mean():.3f} | {skill:.2f} |')
        heads[name] = train_head(features(rows, best[0]), y, kind, best[1], best[2]);heads[name]['what'] = best[0]
    lines += ['', 'yes / no heads: AUC (0.5 = no information); hp heads: share of variance explained.  Every number is on deals the head was not fitted on.',
              'Last column: squared error of the used head / squared error of always answering the base rate (below 1 = it adds something).']
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);arrays = dict(heads=np.array(list(heads), dtype=object))
    for name, h in heads.items():
        arrays[f'{name}/kind'] = h['kind'];arrays[f'{name}/what'] = h['what'];arrays[f'{name}/mean'] = h['mean'];arrays[f'{name}/std'] = h['std']
        arrays[f'{name}/layers'] = len(h['layers'])
        for i, (w, b) in enumerate(h['layers']):arrays[f'{name}/w{i}'] = w.astype(np.float32);arrays[f'{name}/b{i}'] = b.astype(np.float32)
    np.savez(out, **arrays)
    out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


def leaf(args):
    """Is the number the strategy search compares turn ends by any good?  On every real turn end: P(win by the end of the
    next own turn) + (1 - that - P(killed in the other turn)) x P(win later), each head fitted without the deal it is
    asked about, against who won the game.  Adds 'leaf' to the fit report next to --out; the heads file is not touched."""
    import numpy as np
    path = Path(args.out).with_suffix('.json');report = json.loads(path.read_text(encoding='utf-8'))
    games = load_games(args.data.split(','));_, end = examples(games)
    sets = dict(die=([r for r in end if r['attacker_strong']], 'die'), win2=([r for r in end if r['win2'] is not None and r['own_strong'] is not False], 'win2'),
                later=([r for r in end if r['win2'] == 0 and r['die'] == 0], 'won'))
    decay = lambda what: 1e-4 if what == 'value' else (1e-3 if what in ('counts', 'value+counts') else args.weight_decay)
    seeds = sorted({r['seed'] for r in end});fold = {s: i % 5 for i, s in enumerate(seeds)};g = np.array([fold[r['seed']] for r in end])
    pred = {}
    for name, (rows, key) in sets.items():
        what, hidden = report['heads'][name]['used'].split('/');X = features(rows, what);y = np.array([r[key] for r in rows], dtype=np.float32)
        gr = np.array([fold[r['seed']] for r in rows]);every = features(end, what);pred[name] = np.zeros(len(end), dtype=np.float32)
        for k in range(5):
            pred[name][g == k] = predict(train_head(X[gr != k], y[gr != k], 'binary', int(hidden), decay(what)), every[g == k])
    value = np.minimum(1., pred['win2'] + np.maximum(0., 1. - pred['win2'] - pred['die']) * pred['later'])
    won = np.array([r['won'] for r in end], dtype=np.float32);critic = np.array([r['v'] for r in end], dtype=np.float32);bands = []
    for lo, hi in ((0., .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
        m = (value >= lo) & (value < hi)
        if m.any():bands.append(dict(lo=lo, hi=min(hi, 1.), turns=int(m.sum()), predicted=float(value[m].mean()), happened=float(won[m].mean())))
    report['leaf'] = dict(turns=len(end), games=len(games), mean=float(value.mean()), won=float(won.mean()), auc=auc(won, value), critic=auc(won, critic), bands=bands)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8');print(json.dumps(report['leaf'], indent=1))


# ---------------------------------------------------------------- the strategy model: fitted on whole games (2026-11-20)
FULL = 265  # vector('full'): summary 256, hp 2, visible counts 6, critic value


def columns(what):
    """The columns of vector('full', ...) that vector(what, ...) holds, in its order.  'turn' / 'full+turn' (the strategy
    model only): three more columns after them -- the turn model's answers for that board (killed in the other turn, a win
    by the end of the next own turn, a win later)."""
    s = list(range(256));small = list(range(256, 264));v = [264];turn = [265, 266, 267]
    return {'value': v, 'counts': small, 'value+counts': v + small, 'summary': s + small[:2], 'full': s + small + v, 'turn': v + small + turn,
            'full+turn': s + small + v + turn}[what]


def load_explore(dirs):
    """The explore runs as arrays.  X / y: the board a seat passed its turn on after an option (true deal) and whether it won
    the whole game.  SX: the same after the option in a resampled world.  branches: per kept decision the row of each
    option in X (None: the game ended before the turn did) and, per resampled world, its row in SX (-1: lost inside the
    turn, -2: won inside it, -3: nothing)."""
    import numpy as np
    B = [];X = [];y = [];SX = []
    for d in dirs:
        with open(Path(d) / 'games.jsonl', 'rb') as f:
            for line in f:
                if not line.endswith(b'\n'):break
                g = json.loads(line)
                if g.get('status') != 'done':continue
                for b in g['branches']:
                    opts = b['options']
                    if any(o.get('won') is None for o in opts):continue
                    row = dict(seed=g['seed'], seat=b['seat'], own=b['own'], top=b['top'], hp=b['hp'], types=[o['type'] for o in opts], won=[o['won'] for o in opts],
                               inside=[o['inside'] for o in opts], prior=[o['prior'] for o in opts], rows=[], sampled=[])
                    for o in opts:
                        a = o['after']
                        if a is None:row['rows'].append(None)
                        else:
                            row['rows'].append(len(X));X.append(vector('full', unpack(a['s']), a['v'], a['hp'], a['board']));y.append(o['won'])
                        marks = []
                        for s in o['sampled']:
                            a = s['after']
                            if a is None:marks.append(-2 if s['inside'] == 'won' else (-1 if s['inside'] == 'lost' else -3))
                            else:
                                marks.append(len(SX));SX.append(vector('full', unpack(a['s']), a['v'], a['hp'], a['board']).astype(np.float16))
                        row['sampled'].append(marks)
                    B.append(row)
    return B, np.stack(X).astype(np.float32), np.array(y, dtype=np.float32), np.stack(SX) if SX else np.zeros((0, FULL), dtype=np.float16)


def pick_test(B, score, rule, gap=.03, z=2.):
    """What a way of choosing wins on kept decisions it was not fitted on.  score(branch, option) -> its value in every
    resampled world (nan: nothing).  rule 'best': the option with the best mean; 'gap': it replaces the model's move only
    when its mean lead over the same worlds is >= gap and z standard errors.  The answer is the whole game of the chosen
    option in the true deal against the whole game of the model's own move there."""
    import numpy as np
    n = switched = 0;pick_won = top_won = 0;sw_pick = sw_top = 0;per_deal = collections.defaultdict(float);kinds = collections.Counter();by = collections.defaultdict(lambda: [0, 0, 0])
    for b in B:
        k = len(b['won']);top = b['top'];S = np.array([score(b, i) for i in range(k)], dtype=float)
        if S.shape[1] < 2 or np.isnan(S[top]).all():continue
        lead = S - S[top];ok = ~np.isnan(lead);cnt = ok.sum(1);mean = np.where(cnt > 0, np.nansum(lead, 1) / np.maximum(cnt, 1), -np.inf);mean[top] = 0.
        best = int(np.argmax(mean));choice = top
        if best != top:
            if rule == 'best':choice = best
            else:
                x = lead[best][ok[best]]
                if len(x) >= 2 and mean[best] >= gap and mean[best] >= z * x.std(ddof=1) / math.sqrt(len(x)):choice = best
        n += 1;pick_won += b['won'][choice];top_won += b['won'][top]
        if choice != top:
            switched += 1;sw_pick += b['won'][choice];sw_top += b['won'][top];per_deal[b['seed']] += b['won'][choice] - b['won'][top]
            kinds[f'{b["types"][top]} -> {b["types"][choice]}'] += 1
            cell = by['own turn' if b['own'] else 'other turn'];cell[0] += 1;cell[1] += b['won'][choice];cell[2] += b['won'][top]
    diff = sum(per_deal.values());se = math.sqrt(sum(v * v for v in per_deal.values()))  # deals are independent, decisions of one deal are not
    return dict(decisions=n, switched=switched, all_pick=pick_won / max(1, n), all_model=top_won / max(1, n), switched_pick=sw_pick / max(1, switched),
                switched_model=sw_top / max(1, switched), gain_per_decision=diff / max(1, n), z=diff / se if se else 0.,
                kinds=dict(kinds.most_common(12)), by={k: dict(switched=v[0], pick=v[1] / max(1, v[0]), model=v[2] / max(1, v[0])) for k, v in by.items()})


def strategy(args):
    """The strategy model's value of a turn end, fitted on whole games (explore runs): P(the whole game is won) from the
    board a seat passed its turn on.  Cross-validated by deal: how well it tells won from lost boards beside the critic's
    own value, and -- the test that matters -- whether the move it would pick from resampled worlds wins the whole game in
    the true deal more often than the model's own move.  --tactic-model: an A whose heads are kept in the written file (its
    gates) and whose turn-end score (the first strategy side) is tested the same way.  Writes --out (.npz, .json, .md)."""
    import numpy as np
    B, X, y, SX = load_explore(args.data.split(','));seeds = sorted({b['seed'] for b in B});fold = {s: i % 5 for i, s in enumerate(seeds)}
    bf = np.array([fold[b['seed']] for b in B]);xf = np.zeros(len(X), dtype=int);sf = np.zeros(len(SX), dtype=int)
    for b, f in zip(B, bf):
        for r in b['rows']:
            if r is not None:xf[r] = f
        for marks in b['sampled']:
            for m in marks:
                if m >= 0:sf[m] = f
    report = dict(deals=len(seeds), decisions=len(B), options=int(sum(len(b['won']) for b in B)), boards=len(X), resampled_boards=len(SX), won=float(y.mean()),
                  differ=sum(len(set(b['won'])) > 1 for b in B) / len(B),
                  model_lost_other_won=sum(b['won'][b['top']] == 0 and max(b['won']) == 1 for b in B) / len(B),
                  model_won_other_lost=sum(b['won'][b['top']] == 1 and min(b['won']) == 0 for b in B) / len(B))
    wd = args.weight_decay;candidates = (('value', 0, 1e-4), ('value+counts', 0, 1e-3), ('summary', 0, wd), ('full', 0, wd), ('full', 64, wd))
    if args.tactic_model:  # the user's design: the strategy model reads what the turn model says about the board
        A = load_tactic(args.tactic_model)
        def answers(M):
            if not len(M):return np.zeros((0, 3), dtype=np.float32)
            return np.stack([predict(A[n], M[:, columns(A[n]['what'])]) for n in ('die', 'win2', 'later')], 1).astype(np.float32)
        X = np.concatenate([X, answers(X)], 1);SX = SX.astype(np.float32);SX = np.concatenate([SX, answers(SX)], 1)
        candidates += (('turn', 0, 1e-3), ('full+turn', 0, wd), ('full+turn', 64, wd))
    pred = {};spred = {};scores = {}
    for what, hidden, decay in candidates:
        name = f'{what}/{hidden}';c = columns(what);pred[name] = np.zeros(len(X), dtype=np.float32);spred[name] = np.zeros(len(SX), dtype=np.float32)
        for k in range(5):
            h = train_head(X[xf != k][:, c], y[xf != k], 'binary', hidden, decay)
            pred[name][xf == k] = predict(h, X[xf == k][:, c])
            if (sf == k).any():spred[name][sf == k] = predict(h, SX[sf == k][:, c].astype(np.float32))
        scores[name] = auc(y, pred[name])
    report['auc'] = scores
    def scorer(p):
        def score(b, i):return [p[m] if m >= 0 else (1. if m == -2 else (0. if m == -1 else float('nan'))) for m in b['sampled'][i]]
        return score
    ways = {name: scorer(p) for name, p in spred.items()}
    if args.tactic_model:
        A = load_tactic(args.tactic_model);f = lambda n: predict(A[n], SX[:, columns(A[n]['what'])].astype(np.float32)) if len(SX) else np.zeros(0)
        die = f('die');win = f('win2');later = f('later');ways['turn model (first strategy side)'] = scorer(np.minimum(1., win + np.maximum(0., 1. - win - die) * later))
    rng = np.random.default_rng(0);noise = rng.random(len(SX));ways['at random'] = scorer(noise)
    report['picks'] = {name: dict(best=pick_test(B, sc, 'best'), gap=pick_test(B, sc, 'gap', args.gap, args.even_z)) for name, sc in ways.items()}
    best = max(candidates[1:], key=lambda c: report['picks'][f'{c[0]}/{c[1]}']['gap']['gain_per_decision'])
    if args.use:best = next(c for c in candidates if f'{c[0]}/{c[1]}' == args.use)
    report['used'] = f'{best[0]}/{best[1]}'
    head = train_head(X[:, columns(best[0])], y, 'binary', best[1], best[2]);head['what'] = best[0];heads = dict(win=head)
    if args.tactic_model:heads.update({k: v for k, v in load_tactic(args.tactic_model).items() if k != 'win'})
    bands = [];p = pred[report['used']]
    for lo, hi in ((0., .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
        m = (p >= lo) & (p < hi)
        if m.any():bands.append(dict(lo=lo, hi=min(hi, 1.), boards=int(m.sum()), predicted=float(p[m].mean()), happened=float(y[m].mean())))
    report['bands'] = bands
    out = Path(args.out);out.parent.mkdir(parents=True, exist_ok=True);arrays = dict(heads=np.array(list(heads), dtype=object))
    for name, h in heads.items():
        arrays[f'{name}/kind'] = h['kind'];arrays[f'{name}/what'] = h['what'];arrays[f'{name}/mean'] = h['mean'];arrays[f'{name}/std'] = h['std']
        arrays[f'{name}/layers'] = len(h['layers'])
        for i, (w, b) in enumerate(h['layers']):arrays[f'{name}/w{i}'] = np.asarray(w, dtype=np.float32);arrays[f'{name}/b{i}'] = np.asarray(b, dtype=np.float32)
    np.savez(out, **arrays);out.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    lines = [f'# strategy model: value of a turn end from whole games ({time.strftime("%Y-%m-%d %H:%M:%S")})', '',
             f'{report["deals"]} deals, {report["decisions"]} kept decisions, {report["options"]} whole games; 5 folds by deal.',
             f'Decisions whose options end the game differently: {report["differ"]:.1%} (the model\'s move lost and another won {report["model_lost_other_won"]:.1%}, '
             f'the model\'s move won and another lost {report["model_won_other_lost"]:.1%}).', '',
             '| reads | tells won from lost boards (AUC) |', '|---|---|'] + [f'| {k} | {v:.4f} |' for k, v in scores.items()] + ['',
             '| chooses by | rule | decisions | switched | switched: its move wins | switched: the model\'s move wins | gain per decision | z (by deal) |', '|---|---|---|---|---|---|---|---|']
    for name, r in report['picks'].items():
        for rule in ('best', 'gap'):
            t = r[rule];lines.append(f'| {name} | {rule} | {t["decisions"]} | {t["switched"]} | {t["switched_pick"]:.1%} | {t["switched_model"]:.1%} | {t["gain_per_decision"]:+.4f} | {t["z"]:+.2f} |')
    lines += ['', f'used: {report["used"]}', '', 'Every number is on deals the head was not fitted on.  "switched": the decisions where the way of choosing leaves the model\'s move;',
              'its move and the model\'s move are both played out to the end of the game in the true deal.']
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf-8');print('\n'.join(lines))


def compare(args):
    a = {g['seed']: g for g in load_games([args.a])};b = {g['seed']: g for g in load_games([args.b])};both = sorted(set(a) & set(b))
    pr = mc.paired([(bool(a[s]['won']), bool(b[s]['won'])) for s in both])
    print(json.dumps(dict(a=args.a, b=args.b, deals=len(both), a_wins=pr['model_wins'], b_wins=pr['search_wins'], only_b=pr['gain'], only_a=pr['harm'],
                          sign_test_p=pr['sign_test_p']), ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('replay', 'play', 'explore', 'fit', 'leaf', 'strategy', 'compare', 'turns'))
    ap.add_argument('--branches', type=int, default=6, help='explore: decisions of each seat per deal from which every option is played out')
    ap.add_argument('--explore-worlds', type=int, default=8, help='explore: resampled worlds per kept decision (each option to the end of the turn)')
    ap.add_argument('--explore-batch', type=int, default=48, help='explore: lines played side by side in one process')
    ap.add_argument('--explore-cards', action='store_true', help='explore: also keep what the seat sees card by card and the public log (own_view)')
    ap.add_argument('--explore-turns', type=int, default=0, help='explore: also keep the base game turn by turn and this many turns after each played-out '
                    'option (the state and its change from turn to turn); 0: not kept')
    ap.add_argument('--chunk', type=int, default=5, help='explore: deals per task')
    ap.add_argument('--explore-state', action='store_true', help='explore: also keep what the main network reads at each kept decision (state row, memory), for strat_tune.py')
    ap.add_argument('--explore-after', action='store_true', help='explore: also keep what the main network reads at the next main decision of every sampled line (state row, '
                    'memory), for an evaluator of that state (after_state.py)')
    ap.add_argument('--no-whole', action='store_true', help='explore: no whole games, only the resampled worlds to the end of the turn (teacher data, about 4x the decisions)')
    ap.add_argument('--race', default='', help='explore, play tactic --even-only: W,LEAD -- every option in the first W worlds, the other worlds only for the options '
                    'that lead the main model\'s move by LEAD over those (explore needs --tactic-model); "2,0.02" keeps looking ahead\'s gain with about 37%% of the lines')
    ap.add_argument('--even-batch', type=int, default=0, help='play tactic --even-only: lines of the paired comparison played side by side (default: the search\'s batch, 8)')
    ap.add_argument('--gpu-fraction', type=float, default=None, help='explore: GPU memory share of one process (default: the full-game run\'s)')
    ap.add_argument('--out', default=None);ap.add_argument('--seeds', default='');ap.add_argument('--agents', default='kill,kill')
    ap.add_argument('--data', default='');ap.add_argument('--a', default='');ap.add_argument('--b', default='')
    ap.add_argument('--workers', type=int, default=20);ap.add_argument('--evening-workers', type=int, default=10)
    ap.add_argument('--gpu-workers', type=int, default=8);ap.add_argument('--device', default='cuda')
    ap.add_argument('--evening-first-cpu', type=int, default=0, help='weekday evenings: the first of the CPUs this run is pinned to (two runs side by side)')
    ap.add_argument('--probe-sims', type=int, default=64, help='kill: simulations before deciding whether the full search is worth it (0: always full)')
    ap.add_argument('--kill-rate', type=float, default=.4, help='kill: share of the chosen move\'s simulations that must win for it to replace the model\'s move')
    ap.add_argument('--seat-seconds', type=int, default=3 * 3600, help='search time per seat and game; after it the model plays that seat')
    ap.add_argument('--tactic-model', default=None, help='A\'s heads (tactics.py fit --out) for the tactic agent')
    ap.add_argument('--gate-model', default=None, help='kill: the A whose kill chance gates its search (default: --tactic-model)')
    ap.add_argument('--strat-model', default=None, help='strat: the strategy network (strat_net.py fit --out); one inference a decision, nothing played out')
    ap.add_argument('--copy-model', default=None, help='copy: the strategy model as a copy of the main network (strat_tune.py fit --out); the main model plays the seat and '
                    'the copy is asked once at each main decision')
    ap.add_argument('--step-depth', type=int, default=0, help='step: play each line to that many main decisions of the seat (default 1; the turn end if it comes first)')
    ap.add_argument('--even-skip', default='', help='tactic: kinds of options looking ahead may not change to, e.g. end,end_operation,pass')
    ap.add_argument('--line-opponent', action='store_true', help='step, a check: in its lines the other seat is played by --opponent-checkpoint, not by the main model')
    ap.add_argument('--shadow-opponent', action='store_true', help='step --step-shadow, a check: in the teacher\'s lines of the shadow the other seat is played by --opponent-checkpoint')
    ap.add_argument('--step-skip', default='', help='step, a check: kinds of options it may not change to, e.g. end,end_operation,pass')
    ap.add_argument('--step-only', default='', help='step, a check: the only kinds of options it may change to')
    ap.add_argument('--step-same', default='', help='step: no change to or away from these kinds (e.g. end,end_operation,pass: only moves that act are compared with each other)')
    ap.add_argument('--step-shadow', type=float, default=0., help='step, a check only: at every move it changes -- and at this share of its other main decisions -- every option is also '
                    'played to the end of the turn in other worlds and what the teacher says there is kept with the decision')
    ap.add_argument('--after-model', default=None, help='step: the state evaluator (after_state.py fit --out); without it the main model\'s own value judges the state one step ahead')
    ap.add_argument('--copy-margin', type=float, default=0., help='copy: its move replaces the main model\'s only when the copy puts it this far above (log probability)')
    ap.add_argument('--kill-gate', type=float, default=.002, help='kill (with --tactic-model): no search when A gives a kill inside the horizon less than this')
    ap.add_argument('--tactic-gate', type=float, default=.01, help='tactic: no search when A sees no kill, no next-turn win and no death above this (0: always search)')
    ap.add_argument('--kill-other-turn', action='store_true', help='kill: also search at decisions in the other seat\'s turn (slow, rarely matters)')
    ap.add_argument('--tactic-own-only', action='store_true', help='play, tactic: search only at decisions in its own turns (2026-11-26, a lighter opponent)')
    ap.add_argument('--worlds', type=int, default=0, help='play: resampled worlds per searched decision (default: the full-game run\'s, 8)')
    ap.add_argument('--gap', type=float, default=.03, help='tactic: how much better (in P(win)) the search\'s move must look than the model\'s to replace it')
    ap.add_argument('--tactic-gamma', type=float, default=.98, help='tactic: a kill k own turns from the decision scores this ^ k')
    ap.add_argument('--root-even', action='store_true', help='tactic: when the search keeps the model\'s move, also compare every option with it over the '
                    'same sampled worlds (each followed by the model to the end of the turn); see mcts_calibrate.decide')
    ap.add_argument('--checkpoint', default=None, help='play: the network of both seats (and of the searches) instead of the full-game run\'s')
    ap.add_argument('--opponent-checkpoint', default=None, help='play: the seat that is not the deal\'s focus plays this network instead (a plain model seat)')
    ap.add_argument('--even-only', action='store_true', help='tactic: no tree search, the paired comparison of --root-even alone decides (one turn of looking ahead)')
    ap.add_argument('--record-rows', action='store_true', help='play, tactic seats (self-play, 2026-11-23): at every searched main decision keep what the network read, '
                    'every option\'s lead and the move played, one rows/<seed>.npz per finished game (selfplay_fit.py learns from them)')
    ap.add_argument('--label-only', action='store_true', help='play --record-rows (2026-11-25, the teacher of the main run): the tactic seats search and keep their '
                    'move as `pick`, but the model\'s own move is played')
    ap.add_argument('--hp', type=int, default=0, help='play: the focus seat\'s starting HP (default: the full-game run\'s)')
    ap.add_argument('--build', default=None, help='play: the C++ engine build (default: the full-game run\'s, build_search1117); it needs DuelEnv.clone/advance/features')
    ap.add_argument('--learn-shaping', type=float, default=.05, help='play, learn seats: the shaping weight of the rows\' potentials (the trainer\'s --shaping)')
    ap.add_argument('--use', default=None, help='strategy: write this head (e.g. value/0) instead of the one with the best gain')
    ap.add_argument('--even-worlds', type=int, default=16, help='tactic --root-even: more worlds for the leading option and the model\'s move before a change')
    ap.add_argument('--even-z', type=float, default=2., help='tactic --root-even: the lead must also be this many standard errors over the worlds')
    ap.add_argument('--only-device', default=None, help='replay: only the games recorded on this device (cpu / cuda)')
    ap.add_argument('--weight-decay', type=float, default=.01, help='fit: squared-weight penalty of the heads that read the summary')
    args = ap.parse_args();sys.setrecursionlimit(20000)
    if args.command == 'play':
        if not args.out or not args.seeds:raise SystemExit('play: give --out and --seeds')
        play(args)
    elif args.command == 'explore':
        if not args.out or not args.seeds:raise SystemExit('explore: give --out and --seeds')
        explore(args)
    elif args.command == 'strategy':strategy(args)
    elif args.command == 'replay':
        if not args.out:raise SystemExit('replay: give --out')
        replay(args)
    elif args.command == 'fit':fit(args)
    elif args.command == 'leaf':leaf(args)
    elif args.command == 'compare':compare(args)
    else:turns_report(args)


if __name__ == '__main__':
    main()
