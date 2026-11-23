"""Monte Carlo tree search calibration on the anchored kill-search worlds (2026-11-18; user: 「先做校正，接受學搜尋的答案」).

Question: before search answers are used as training targets, can MCTS (the model's policy as prior, the model playing
the rest) find kills faster than the model's own, (a) when it knows the world ('peek'), and (b) when it only knows the
player's own view ('nopeek')?  The anchored exhaustive search (diagnostics/kill-search-anchor-20261118) is the key.

True game: a world of the anchored run (stage 0 position, seed), the model's own game known (its kill turn = anchor).
The searched seat plays it decision by decision; each own decision with more than one option is chosen by MCTS; the
other seat is the frozen model (argmax, memory from zero at the position, carried).  The game stops at a kill, a loss,
or once own turn min(anchor, max_turns) is over: 'faster' = a kill strictly earlier than the model's.

Search: one information-set tree per decision (single-observer ISMCTS).  Tree nodes are the searched seat's decisions,
keyed by what the player sees of each option (kill_search.describe); every simulation is played in one world:
  * nopeek: K worlds sampled from the player's current view (rl_duel.midgame.sample_position) at every main ('root')
    decision; a world whose own options differ from the true ones once the other seat's pending answers are played
    (the model would have answered where the true game shows no answer) contradicts what the player saw and is
    rejected.  The other seat's network memory in a sampled world starts from zero (its true one would leak its hand).
  * peek: the true world only (K = 1).
Simulations run in batches (virtual loss spreads them); simulation i uses world i mod K, so what one world finds is
shared through the tree.  Selection: PUCT with availability counts (sqrt of how often the option was available); prior
= the model's probabilities (optionally mixed with uniform); an option not tried yet counts as `fpu`.  A new (node,
world) is evaluated by a rollout of the model on both seats.  Reward: a win in own turn k (k + 0.5 in the other turn
after it) scores gamma ** k; a line cut at the horizon scores shaping x share of the other seat's hp taken; a loss 0.
A follow-up decision of the same action (plan / cost / prompt: not restorable from a position) continues in the tree.
Analysis only: trains nothing; the visit distributions it records are what training targets would be.

  mcts_calibrate.py run     [--out DIR] [options]     (resumable per task; OUT/stop.request stops it)
  mcts_calibrate.py summary [--out DIR]
"""
import argparse
import collections
import concurrent.futures as cf
import json
import math
import multiprocessing
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kill_search as ks  # noqa: E402

RUN = ks.RUN
DEFAULT_OUT = RUN / 'diagnostics' / 'mcts-calibration-20261118'
ANCHOR_OUT = RUN / 'diagnostics' / 'kill-search-anchor-20261118'
PROTOCOL = 'mcts-calibration-v2'  # v2: one information-set tree shared by the worlds (v1's tree per world was too shallow)


# ---------------------------------------------------------------- batched requests
# Every generator yields a LIST of requests (state, actions, memory) and receives the list of answers (probs, memory).
def ask(env, memory):
    state, actions = env.features()
    answers = yield [(state, actions, memory)]
    return answers[0][:2]


def ask_v(env, memory):
    """Like ask, plus the network's value for the player to move (its training return: discounted +1 win / -1 loss,
    minus the shaping potential)."""
    state, actions = env.features()
    answers = yield [(state, actions, memory)]
    return answers[0][:3]


def ask_s(env, memory, who=None):
    """Like ask_v, plus the decision summary the critic reads (None unless G['want_summary']; tactics.py, 2026-11-19).
    who: the name of another network in G (e.g. 'opp_model', a different checkpoint playing the other seat)."""
    state, actions = env.features()
    answers = yield [(state, actions, memory) if who is None else (state, actions, memory, who)]
    return answers[0]


def gather(gens):
    """Run generators side by side; their requests go out as one list.  Returns their values in order."""
    gens = list(gens);values = [None] * len(gens);pending = {}
    for i, g in enumerate(gens):
        try:pending[i] = next(g)
        except StopIteration as stop:values[i] = stop.value
    while pending:
        order = list(pending);flat = [];sizes = []
        for i in order:flat += pending[i];sizes.append(len(pending[i]))
        answers = yield flat;at = 0
        for i, size in zip(order, sizes):
            part = answers[at:at + size];at += size
            try:pending[i] = gens[i].send(part)
            except StopIteration as stop:
                values[i] = stop.value;del pending[i]
    return values


def infer(requests):
    """Requests may name another network as a 4th element (ask_s(..., who)); each network gets its own batch."""
    keys = [r[3] if len(r) > 3 else None for r in requests]
    if not any(keys):return _infer(ks.G['model'], requests)
    out = [None] * len(requests)
    for key in dict.fromkeys(keys):
        idx = [i for i, k in enumerate(keys) if k == key]
        for i, a in zip(idx, _infer(ks.G['model'] if key is None else ks.G[key], [requests[i] for i in idx])):out[i] = a
    return out


def _infer(net, requests):
    G = ks.G;np = G['np'];torch = G['torch'];dev = G['device'];want = G.get('want_summary')
    counts = [r[1].shape[0] for r in requests]
    with torch.no_grad():
        ct = torch.as_tensor(counts, device=dev);owners = torch.repeat_interleave(torch.arange(len(requests), device=dev), ct)
        summ = [] if want else None
        out = net(torch.as_tensor(np.stack([r[0] for r in requests]), device=dev), torch.as_tensor(np.concatenate([r[1] for r in requests]), device=dev),
                  owners, summary_out=summ, counts=np.asarray(counts),
                  memory=(torch.cat([r[2][0] for r in requests]), torch.cat([r[2][1] for r in requests])))
        logits = out[0].float().cpu().numpy();values = out[1].float().cpu().numpy().reshape(-1);h, c = out[2]
        # the decision summary after the memory read-out: exactly what the critic reads (own view only)
        s = (summ[0].float() + net.recall(h).float()).cpu().numpy() if want else None
    answers = [];at = 0
    for k, n in enumerate(counts):
        lg = logits[at:at + n];at += n;p = np.exp(lg - lg.max());p /= p.sum()
        answers.append((p, (h[k:k + 1].clone(), c[k:k + 1].clone()), float(values[k]), s[k] if want else None))
    return answers


def drive(gen):
    try:requests = next(gen)
    except StopIteration as stop:return stop.value
    while True:
        try:requests = gen.send(infer(requests))
        except StopIteration as stop:return stop.value


# ---------------------------------------------------------------- search
class Ctx:
    def __init__(self, seat, gamma, cpuct, fpu='zero', shaping=0., opp_hp0=1, prior_mix=0., rollout_mix=0., rng=None, leaf='rollout',
                 turn_gamma=.98, potential_weight=.05):
        self.seat = seat;self.gamma = gamma;self.cpuct = cpuct;self.horizon = 1;self.fpu = fpu;self.shaping = shaping
        self.opp_hp0 = max(1, opp_hp0);self.prior_mix = prior_mix;self.rollout_mix = rollout_mix;self.rng = rng
        self.leaf = leaf;self.turn_gamma = turn_gamma;self.potential_weight = potential_weight
        self.base = 1  # own turn of the decision being searched: kills are discounted from it (2026-11-18 evening, full games)
        self.kills = collections.Counter()  # per decide(): simulations through each option of the searched decision that won inside the horizon
        self.tactic = None  # tactics.py: f(summary at the last own decision of the turn, hp at the cut) replaces the hp shaping at a cut


class WS:
    """One world's state at a tree node: an own decision (env, memories, prior, option descriptors, the network's value)
    or an end value (won: the searched seat won; cut: the line was cut at the horizon with the game still going)."""
    __slots__ = ('env', 't', 'own', 'opp', 'P', 'own_after', 'descs', 'index', 'value', 'v', 'phi', 's', 'won', 'cut', 'hp')


class IS:
    """Information-set node: statistics per option descriptor, children per descriptor, one state per world."""
    __slots__ = ('N', 'W', 'A', 'children', 'states')

    def __init__(self):
        self.N = collections.Counter();self.W = collections.defaultdict(float);self.A = collections.Counter();self.children = {};self.states = {}


PENDING = object()


def reward(ctx, env, t, winner):
    """rollout leaves (the calibration): a win in own turn k scores gamma ** (k - base + 1) -- k counted from the
    searched decision's own turn `base`, so a kill this turn is gamma whatever turn of the game it is (with base 1 this
    is exactly the calibration's scoring); a line cut at the horizon scores shaping x share of hp taken; a loss 0.
    value leaves (full games): a win scores turn_gamma ** (k - base + 1) (win first, then fast); a loss 0; a game
    stopped without a result 0.5."""
    if winner == ctx.seat:
        k = ks.kill_depth(env, ctx.seat, t) - ctx.base + 1
        return (ctx.turn_gamma if ctx.leaf == 'value' else ctx.gamma) ** k
    if winner is not None:return 0.
    if ctx.leaf == 'value':return .5
    if not ctx.shaping:return 0.
    return ctx.shaping * max(0., ctx.opp_hp0 - env.hp[1 - ctx.seat]) / ctx.opp_hp0


def leaf_value(ctx, ws):
    """The network's estimate for the searched seat at its own decision: value + shaping potential ~ the discounted
    +1 / -1 outcome, mapped to 0..1."""
    return min(1., max(0., (ws.v + ws.phi + 1.) / 2.))


def option_descs(env, seat):
    seen = ks.visible(env, seat);out = [];count = collections.Counter()
    for i in range(env.n_options):
        d = ks.describe(env, i, seen);count[d] += 1
        out.append(d if count[d] == 1 else f'{d}#{count[d]}')  # identical-looking options stay apart in order
    return out


def make_state(ctx, env, t, own, opp):
    """Settle the other seat's decisions (model argmax): the state at the next own decision, or an end value."""
    ws = WS();ws.value = None;ws.won = False;ws.cut = False;ws.s = None;ws.hp = None
    while True:
        w = env.winner
        if w is not None:ws.value = reward(ctx, env, t, w);ws.won = w == ctx.seat;return ws
        if not env.live or ks.past(env, ctx.seat, t, ctx.horizon):
            ws.value = reward(ctx, env, t, None);ws.cut = bool(env.live);ws.hp = tuple(env.hp)
            if ctx.tactic is not None:ws.env = env  # the board the turn passed on, for the evaluator
            return ws
        if env.actor != ctx.seat:
            p, opp = yield from ask(env, opp);env.advance(int(p.argmax()));t = ks.sync(env, ctx.seat, t);continue
        break
    p, own_after, v, s = yield from ask_s(env, own)
    if ctx.prior_mix:p = (1 - ctx.prior_mix) * p + ctx.prior_mix / len(p)
    ws.env = env;ws.t = t;ws.own = own;ws.opp = opp;ws.P = p;ws.own_after = own_after;ws.s = s
    ws.v = v;ws.phi = env.potential(ctx.seat, ctx.potential_weight) if ctx.leaf == 'value' else 0.
    ws.descs = option_descs(env, ctx.seat);ws.index = {d: i for i, d in enumerate(ws.descs)}
    return ws


def select(ctx, node, ws):
    if ctx.fpu == 'max':first = 1. if ctx.leaf == 'value' else ctx.gamma ** max(1, ws.t[1] - ctx.base + 1)
    elif ctx.fpu == 'parent':
        n = sum(node.N[d] for d in ws.descs);first = sum(node.W[d] for d in ws.descs) / n if n else 0.
    else:first = 0.
    best = None;score = -1e9
    for i, d in enumerate(ws.descs):
        n = node.N[d];q = node.W[d] / n if n else first
        u = q + ctx.cpuct * ws.P[i] * math.sqrt(node.A[d]) / (1 + n)
        if u > score:best = d;score = u
    return best


def rollout(ctx, ws):
    """(value, won inside the horizon).  With ctx.tactic a line cut at the horizon is scored from the summary at its last
    own decision (the board the turn was ended on) instead of the hp shaping."""
    env = ws.env.clone();t = ws.t;own = ws.own_after;opp = ws.opp;s = ws.s;v = ws.v
    env.advance(int(ws.P.argmax()));t = ks.sync(env, ctx.seat, t)
    while True:
        w = env.winner
        if w is not None:return reward(ctx, env, t, w), w == ctx.seat
        if not env.live or ks.past(env, ctx.seat, t, ctx.horizon):
            if env.live and ctx.tactic is not None and s is not None:return ctx.tactic(ctx, s, v, env), False
            return reward(ctx, env, t, None), False
        if env.actor == ctx.seat:
            p, own, v, s = yield from ask_s(env, own)
            if ctx.rollout_mix:
                q = (1 - ctx.rollout_mix) * p + ctx.rollout_mix / len(p);env.advance(int(ctx.rng.choice(len(q), p=q / q.sum())))
            else:env.advance(int(p.argmax()))
        else:
            p, opp = yield from ask(env, opp);env.advance(int(p.argmax()))
        t = ks.sync(env, ctx.seat, t)


def simulate(ctx, root, k, first=None):
    """first: the option this simulation takes at the root (the paired comparison of decide()) instead of the selection."""
    ws = root.states.get(k)
    if ws is None or ws is PENDING:return None
    node = root;path = [];won = False
    while True:
        if ws.value is not None:v = ws.value;won = ws.won;break
        for d in ws.descs:node.A[d] += 1
        d = first if first is not None and node is root else select(ctx, node, ws)
        node.N[d] += 1;path.append((node, d))  # visit counted now: a virtual loss for the batch
        child = node.children.get(d)
        if child is None:child = node.children[d] = IS()
        cs = child.states.get(k)
        if cs is PENDING:  # another simulation of this world is creating it
            for n, dd in path:n.N[dd] -= 1
            return None
        if cs is None:
            child.states[k] = PENDING
            env = ws.env.clone();env.advance(ws.index[d]);t = ks.sync(env, ctx.seat, ws.t)
            cs = yield from make_state(ctx, env, t, ws.own_after, ws.opp);child.states[k] = cs
            if cs.value is not None:
                if cs.cut and ctx.tactic is not None and ws.s is not None:
                    cs.value = ctx.tactic(ctx, ws.s, ws.v, cs.env);cs.env = None  # ws: the last own decision of the turn
                v = cs.value;won = cs.won
            elif ctx.leaf == 'value':v = leaf_value(ctx, cs)
            else:v, won = yield from rollout(ctx, cs)
            break
        node, ws = child, cs
    for n, dd in path:n.W[dd] += v
    if won and path:ctx.kills[path[0][1]] += 1
    return v


def search(ctx, root, sims, batch):
    worlds = sorted(root.states);done = 0;counter = 0
    while done < sims:
        n = min(batch, sims - done)
        yield from gather([simulate(ctx, root, worlds[(counter + i) % len(worlds)]) for i in range(n)])
        counter += n;done += n


def decide(ctx, cfg, mode, env, t, own, opp, p_true, state, position, salt):
    np = ks.G['np'];true_desc = option_descs(env, ctx.seat)
    info = dict(phase=env.phase, options=env.n_options, rejected=0, sample_errors=0);top = int(p_true.argmax())
    if env.phase == 'root':state['skip'] = False
    elif state.get('skip'):  # kill_only: the main decision's probe saw no kill, its follow-ups are the model's too
        info.update(gated=True, choice=true_desc[top][:200], model_top=true_desc[top][:200], changed=False);return top, info
    if env.phase == 'root' or state.get('root') is None:
        root = IS()
        if mode == 'peek':
            ws = yield from make_state(ctx, env.clone(), t, own, opp)
            if ws.value is None and ws.descs == true_desc:root.states[0] = ws
        else:
            pos = dict(env.position(), actor=ctx.seat, id=position['id'], stage=position['stage']);tries = 0
            while len(root.states) < cfg['worlds'] and tries < 3 * cfg['worlds']:
                seed = salt * 1000 + tries;tries += 1
                try:w = ks.world_env(ks.G['sample_position'](pos, seed), seed, ctx.seat)
                except Exception:
                    info['sample_errors'] += 1;continue
                ws = yield from make_state(ctx, w, t, own, ks.zeros())
                if ws.value is not None or ws.descs != true_desc:
                    info['rejected'] += 1;continue
                root.states[len(root.states)] = ws
        sims = cfg['sims'];info['resampled'] = True
    else:
        old = state['root'];d = state['choice'];child = old.children.get(d) or IS();todo = []
        for k, ws in old.states.items():
            if ws is PENDING or ws.value is not None or d not in ws.index:continue
            cs = child.states.get(k)
            if cs is None or cs is PENDING:
                e = ws.env.clone();e.advance(ws.index[d]);todo.append((k, make_state(ctx, e, ks.sync(e, ctx.seat, ws.t), ws.own_after, ws.opp)))
        made = yield from gather([g for _, g in todo])
        for (k, _), cs in zip(todo, made):child.states[k] = cs
        child.states = {k: cs for k, cs in child.states.items() if cs is not PENDING and cs.value is None and cs.descs == true_desc}
        root = child;sims = cfg['sub_sims'];info['resampled'] = False
    info['worlds'] = len(root.states)
    if not root.states:
        state['root'] = None;info.update(fallback=True, choice=true_desc[int(p_true.argmax())][:200], changed=False)
        return int(p_true.argmax()), info
    # kill_only (2026-11-19, tactics.py; user: the hp shaping only rewards attack and spends the hand): the search may
    # leave the model's own move only for a kill inside the horizon.  probe_sims: a short search first; the full one
    # only if a simulation of the probe won.
    # gap (tactic agent): the search may leave the model's move only if its own estimate of the move it prefers is
    # at least `gap` above its estimate of the model's move; the probe goes on only if that looks possible.
    ctx.kills = collections.Counter();kill_only = cfg.get('kill_only');probe = cfg.get('probe_sims') or 0;gap = cfg.get('gap')
    def lead():
        n = np.array([root.N[d] for d in true_desc], dtype=float);w = np.array([root.W[d] for d in true_desc]);b = int(np.argmax(n + 1e-6 * p_true))
        return b, (float(w[b] / n[b] - w[top] / n[top]) if n[b] and n[top] else None)
    # even_only (2026-11-20): no tree search at all -- the paired comparison below is the whole decision (one turn of looking
    # ahead: every option once in every sampled world, then the model to the end of the turn), and the follow-ups of the
    # move are the model's own, as that comparison assumed.
    even_only = bool(cfg.get('even_only') and cfg.get('root_even') and gap is not None and info['resampled'] and mode != 'peek')
    if even_only:pass
    elif probe and probe < sims and info['resampled'] and (kill_only or gap is not None):
        yield from search(ctx, root, probe, cfg['batch'])
        if kill_only:more = bool(sum(ctx.kills.values()))
        else:
            b, ahead = lead();more = b != top and (ahead is None or ahead >= gap / 2)
        if more:yield from search(ctx, root, sims - probe, cfg['batch'])
        else:info['probe_only'] = True
    else:yield from search(ctx, root, sims, cfg['batch'])
    visits = np.array([root.N[d] for d in true_desc], dtype=float);value = np.array([root.W[d] for d in true_desc])
    choice = int(np.argmax(visits + 1e-6 * p_true))
    if kill_only:
        rate = ctx.kills[true_desc[choice]] / visits[choice] if visits[choice] else 0.
        info.update(kill_rate=round(float(rate), 3), kills=int(sum(ctx.kills.values())))
        if choice != top and rate < cfg.get('kill_rate', .4):
            info.update(gated=True, search_choice=true_desc[choice][:200]);choice = top
    elif gap is not None and choice != top:
        ahead = lead()[1];info['ahead'] = None if ahead is None else round(ahead, 4)
        if ahead is not None and ahead < gap:
            info.update(gated=True, search_choice=true_desc[choice][:200]);choice = top
    if info.get('probe_only'):
        state['skip'] = True
        if choice != top:info.update(gated=True, search_choice=true_desc[choice][:200]);choice = top
    # root_even (2026-11-20, the tactic agent): in the first paired run the strategy side changed 0.7 moves a game --
    # 94% of its searches stopped at the probe with the model's own move ahead on visits, and the visits follow the
    # model's prior.  So when the search above keeps the model's move, every option is tried once in every sampled
    # world, each followed by the model to the end of the horizon (a simulation's first visit: nothing explored below,
    # so an option with a deep subtree is not marked down against one that ends the turn).  The option that is best on
    # average is compared with the model's move over the same worlds: a lead of gap / 2 buys `even_worlds` more worlds
    # for the two, and it replaces the model's move when the mean difference is at least `gap` and `even_z` standard
    # errors.  The follow-ups of a move chosen this way are searched from this tree.
    if cfg.get('root_even') and gap is not None and info['resampled'] and mode != 'peek' and choice == top and len(true_desc) > 1:
        fair = IS();fair.states = dict(root.states);vals = {};mine = true_desc[top]
        width = int(cfg.get('even_batch') or cfg['batch'])  # lines side by side: each is one option in one world, they share nothing
        def run(pairs):
            for i in range(0, len(pairs), width):
                part = pairs[i:i + width];got = yield from gather([simulate(ctx, fair, k, first=d) for d, k in part])
                for key, v in zip(part, got):
                    if v is not None:vals[key] = v
        def versus(d):
            x = np.array([vals[(d, k)] - vals[(mine, k)] for k in fair.states if (d, k) in vals and (mine, k) in vals], dtype=float)
            return (float(x.mean()), float(x.std(ddof=1) / math.sqrt(len(x))), len(x)) if len(x) >= 2 else (None, None, len(x))
        # race [W, LEAD] (2026-11-22): every option in the first W worlds; the other worlds only for the options that lead the
        # model's move by LEAD over those W, and for the model's move.  On 27,379 decisions with whole games "2 worlds, then
        # on with +0.02" kept all of the games looking ahead gains with 37% of the lines (analysis/lookahead_budget.py).
        order = sorted(fair.states);race = cfg.get('race');on = None
        if race and len(order) > race[0]:
            head = order[:race[0]];yield from run([(d, k) for k in head for d in true_desc]);on = []
            for i, d in enumerate(true_desc):
                x = [vals[(d, k)] - vals[(mine, k)] for k in head if (d, k) in vals and (mine, k) in vals]
                if i != top and x and sum(x) / len(x) >= race[1]:on.append(i)
            if on:yield from run([(d, k) for k in order[race[0]:] for d in [true_desc[i] for i in on] + [mine]])
        else:yield from run([(d, k) for k in order for d in true_desc])
        # even_skip (2026-11-22): kinds of options the comparison may not change to.  An option that ends the turn is scored
        # with the critic's value of this very decision -- which counts on the model's own move -- and stopping again every
        # turn is never doing it: one step with the evaluator lost 13 points against Hell with those changes and none
        # without (after/a1-noend-v002-hell); the teacher's own games with 5 or more of them lost to the main model alone.
        best = None;skip = cfg.get('even_skip') or ();kinds = list(env.option_types()) if skip else None
        for i, d in enumerate(true_desc):
            if on is not None and i not in on:continue  # dropped after the first worlds
            if skip and kinds[i] in skip:continue
            m, se, n = versus(d) if i != top else (None, None, 0)
            if m is not None and (best is None or m > best[1]):best = (i, m, se, n)
        even = dict(stage=1, changed=False)
        if on is not None:even['on'] = len(on)
        even['lines'] = len(vals)
        if best is not None and best[1] >= gap / 2:
            extra = int(cfg.get('even_worlds') or 0);tries = 0;new = [];rival = true_desc[best[0]]
            pos = dict(env.position(), actor=ctx.seat, id=position['id'], stage=position['stage'])
            while len(new) < extra and tries < 3 * extra:
                seed = salt * 1000 + 500 + tries;tries += 1
                try:w = ks.world_env(ks.G['sample_position'](pos, seed), seed, ctx.seat)
                except Exception:continue
                ws = yield from make_state(ctx, w, t, own, ks.zeros())
                if ws.value is not None or ws.descs != true_desc:continue
                fair.states[1000 + len(new)] = ws;new.append(1000 + len(new))
            yield from run([(d, k) for k in new for d in (rival, mine)])
            m, se, n = versus(rival);best = (best[0], m, se, n);even['stage'] = 2
            if m is not None and m >= gap and m >= float(cfg.get('even_z') or 0.) * se:
                choice = best[0];root = fair;state['skip'] = False;even['changed'] = True
        if best is not None:
            even.update(best=true_desc[best[0]][:200], lead=None if best[1] is None else round(best[1], 4),
                        se=None if best[2] is None else round(best[2], 4), worlds=best[3])
        if cfg.get('record_rows'):
            # self-play rows (2026-11-23, the network learns what the search found): every option's lead over the model's move,
            # paired over the worlds both were played in (an option dropped by the race has its first worlds only), and how many
            # worlds that is.  Nothing is decided from these.
            got = [versus(d) if i != top else (0., 0., sum(1 for k in fair.states if (d, k) in vals)) for i, d in enumerate(true_desc)]
            even['leads'] = [None if m is None else round(m, 5) for m, _, _ in got];even['lead_worlds'] = [int(n) for _, _, n in got]
        info['even'] = even
    if even_only:state['skip'] = True
    state['root'] = root;state['choice'] = true_desc[choice]
    total = visits.sum();dist = visits / total if total else visits;nz = dist[dist > 0]
    info.update(sims=int(total), choice=true_desc[choice][:200], model_top=true_desc[top][:200],
                changed=bool(choice != top), prior_of_choice=round(float(p_true[choice]), 5),
                visit_share=round(float(dist[choice]), 3) if total else None, entropy=round(float(-(nz * np.log(nz)).sum()), 3),
                q_choice=round(float(value[choice] / visits[choice]), 4) if visits[choice] else None,
                q_model_top=round(float(value[int(p_true.argmax())] / visits[int(p_true.argmax())]), 4) if visits[int(p_true.argmax())] else None,
                target=[[true_desc[i][:120], int(visits[i])] for i in np.argsort(-visits)[:6] if visits[i] > 0])
    return choice, info


# ---------------------------------------------------------------- one true game
def game(cfg, position, seed, mode, row):
    """One true game.  The searched seat's decisions in own turns 1..top are made by MCTS.  Without play_out the game
    stops there; with play_out (2026-11-18 evening: the paired win-rate test) the model then plays both seats to the end,
    exactly as in the model's own game of the anchored run, so the two results pair up world by world."""
    seat = position['actor'];env = ks.world_env(ks.G['sample_position'](position, seed), seed, seat)
    ctx = Ctx(seat, cfg['gamma'], cfg['cpuct'], fpu=cfg['fpu'], shaping=cfg['shaping'], opp_hp0=env.hp[1 - seat], prior_mix=cfg['prior_mix'],
              rollout_mix=cfg['rollout_mix'], rng=ks.G['np'].random.default_rng(seed * 7 + (0 if mode == 'nopeek' else 1)),
              leaf=cfg.get('leaf', 'rollout'), turn_gamma=cfg.get('turn_gamma', .98), potential_weight=cfg.get('potential_weight', .05))
    own = ks.zeros();opp = ks.zeros();t = ks.start(env, seat);t0 = time.time();deadline = t0 + cfg['game_seconds']
    play_out = cfg.get('play_out', False);anchor = row.get('anchor')
    top = min(max(anchor, 1) if anchor is not None else 1, cfg['max_turns'])  # a model-first world (anchor 0) is searched in turn 1 too
    state = {};decisions = [];status = None;searching = True;searched_status = None;timed_out = False
    while True:
        w = env.winner
        if w is not None:break
        if not env.live:status = 'ended';break
        if searching and ks.past(env, seat, t, top):
            searched_status = 'not_faster'
            if not play_out:status = 'not_faster';break
            searching = False
        if searching and time.time() > deadline:
            timed_out = True
            if not play_out:status = 'timeout';break
            searching = False
        if ks.stop_requested():status = 'stopped';break
        if env.actor != seat:
            p, opp = yield from ask(env, opp);env.advance(int(p.argmax()));t = ks.sync(env, seat, t);continue
        p, own_after = yield from ask(env, own)
        if env.n_options == 1:choice = 0
        elif not searching:choice = int(p.argmax())  # play-out: the model's own move
        else:
            # simulations stop after own turn (current + horizon_turns); an answer in the other turn looks to the next own turn
            ctx.base = max(1, t[1])
            if ctx.leaf == 'value':ctx.horizon = 10 ** 6  # value leaves: no cut, the tree ends where the simulations reach
            else:ctx.horizon = t[1] + max(cfg['horizon_turns'], 1 if env.turn != seat else 0)
            t1 = time.time()
            salt = seed * 100000 + len(decisions) * 7 + (0 if mode == 'nopeek' else 50000)
            choice, info = yield from decide(ctx, cfg, mode, env, t, own, opp, p, state, position, salt)
            info['seconds'] = round(time.time() - t1, 2);info['turn'] = t[1];decisions.append(info)
        env.advance(choice);own = own_after;t = ks.sync(env, seat, t)
    w = env.winner;depth = ks.kill_depth(env, seat, t) if w == seat else None
    model = row['model'];md = model['depth'] if model['won'] else None
    in_search = searched_status is None and not timed_out  # the game ended while the search was still playing
    faster = depth is not None and in_search and (md is None or depth < md)
    if status is None:
        if faster:status = 'faster'
        elif play_out:status = 'won' if w == seat else ('lost' if w is not None else 'no_result')
        else:status = 'won_not_faster' if w == seat else 'lost'
    out = dict(protocol=PROTOCOL, id=position['id'], seed=seed, mode=mode, status=status, faster=faster, kill_depth=depth, model_depth=md,
               anchor=anchor, top=top, decisions=decisions, searched=len(decisions), changed=sum(d['changed'] for d in decisions),
               fallbacks=sum(1 for d in decisions if d.get('fallback')), seconds=round(time.time() - t0, 1), device=str(ks.G['device']))
    if play_out:
        out.update(play_out=True, won=w == seat, winner=w, model_won=bool(model['won']), search_timed_out=timed_out, final_hp=list(env.hp))
    return out


def task(spec):
    cfg = ks.G['cfg'];position = ks.G['positions'][spec['id']]
    gens = [game(cfg, position, g['seed'], spec['mode'], g['row']) for g in spec['games']]
    return drive(gather(gens))


# ---------------------------------------------------------------- driver
def worker_init(cfg, counter):
    cfg = dict(cfg)
    with counter.get_lock():
        index = counter.value;counter.value += 1
    if cfg['device'] == 'cuda' and 0 <= cfg['gpu_workers'] <= index:cfg['device'] = 'cpu'  # gpu_workers < 0: every worker on the GPU
    ks.setup(cfg)


def plan(cfg):
    rows = ks.read_jsonl(ANCHOR_OUT / 'worlds.jsonl');specs = collections.defaultdict(list)
    only = set(cfg['only'].split(',')) if cfg.get('only') else None;first_seeds = set(cfg.get('model_first_seeds') or [])
    for r in rows:
        if r['seed'] not in cfg['seeds'] or (only and r['id'] not in only):continue
        if r['status'] == 'model_first' and r['seed'] not in first_seeds:continue  # model-first worlds: only as a "does search hurt" check
        specs[r['id']].append(dict(seed=r['seed'], row=dict(anchor=r.get('anchor'), model=r['model'])))
    out = []
    for mode in cfg['modes']:
        for pid in sorted(specs):
            games = sorted(specs[pid], key=lambda g: g['seed'])
            for at in range(0, len(games), cfg['games_per_task']):
                part = games[at:at + cfg['games_per_task']]
                out.append(dict(key=f'{pid}/{mode}/{part[0]["seed"]}', id=pid, mode=mode, games=part))
    return out


def config(args):
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);path = out / 'config.json'
    if path.exists():
        cfg = json.loads(path.read_text(encoding='utf-8'));cfg.update(workers=args.workers, evening_workers=args.evening_workers, out=str(out))
        return cfg
    anchor_cfg = json.loads((ANCHOR_OUT / 'config.json').read_text(encoding='utf-8'))
    cfg = dict(protocol=PROTOCOL, created=time.strftime('%Y-%m-%d %H:%M:%S'), rules=anchor_cfg['rules'], build=anchor_cfg['build'],
               checkpoint=anchor_cfg['checkpoint'], checkpoint_sha256=anchor_cfg['checkpoint_sha256'], pool=anchor_cfg['pool'],
               anchor_run=str(ANCHOR_OUT), seeds=[int(s) for s in args.seeds.split(',')], modes=args.modes.split(','), worlds=args.worlds,
               sims=args.sims, sub_sims=args.sub_sims, batch=args.batch, gamma=args.gamma, cpuct=args.cpuct, fpu=args.fpu, shaping=args.shaping,
               horizon_turns=args.horizon_turns, prior_mix=args.prior_mix, rollout_mix=args.rollout_mix, max_turns=args.max_turns,
               game_seconds=args.game_seconds, games_per_task=args.games_per_task, device=args.device, gpu_fraction=args.gpu_fraction,
               gpu_workers=args.gpu_workers, workers=args.workers, evening_workers=args.evening_workers, out=str(out), only=args.only,
               play_out=args.play_out, model_first_seeds=[int(s) for s in args.model_first_seeds.split(',')] if args.model_first_seeds else [],
               trains_nothing=True, opponent='frozen model, argmax, memory from zero')
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    return cfg


def run(args):
    cfg = config(args);out = Path(cfg['out']);results = out / 'games.jsonl'
    if (out / 'stop.request').exists():raise SystemExit(f'{out / "stop.request"} exists')
    done = {(r['id'], r['mode'], r['seed']) for r in ks.read_jsonl(results)}
    specs = [s for s in plan(cfg) if any((s['id'], s['mode'], g['seed']) not in done for g in s['games'])]
    log = out / 'run.log'
    def note(text):
        with open(log, 'a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}\n')
    note(f'run: {len(specs)} tasks to do ({len(done)} games done)');pending = collections.deque(specs);running = {}
    ctx = multiprocessing.get_context('spawn');counter = ctx.Value('i', 0)
    with cf.ProcessPoolExecutor(max_workers=max(cfg['workers'], cfg['evening_workers']), mp_context=ctx, initializer=worker_init,
                                initargs=(cfg, counter)) as pool:
        while pending or running:
            stop = (out / 'stop.request').exists();allowed = cfg['evening_workers'] if ks.evening() else cfg['workers']
            while pending and not stop and len(running) < allowed:
                s = pending.popleft();running[pool.submit(task, s)] = s
            if not running:break
            complete, _ = cf.wait(list(running), timeout=30, return_when=cf.FIRST_COMPLETED)
            for f in complete:
                s = running.pop(f)
                try:games = f.result()
                except Exception as exc:
                    note(f'{s["key"]} failed: {type(exc).__name__}: {exc}');continue
                if any(g['status'] == 'stopped' for g in games):note(f'{s["key"]} stopped');continue
                ks.append_jsonl(results, games)
                note(f'{s["key"]}: {sum(g["faster"] for g in games)}/{len(games)} faster, {sum(g["seconds"] for g in games):.0f} game-s on {games[0]["device"]}')
            (out / 'progress.json').write_text(json.dumps(dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), planned=len(specs), running=len(running),
                                                               queued=len(pending)), indent=1), encoding='utf-8')
            if stop and not running:break
    note('run ended');summary(cfg)


# ---------------------------------------------------------------- summary
def answer_key(max_turns=99):
    """Per (id, seed): exhaustive faster (peeking), policy-pruned faster, one line that also works without peeking --
    kills within own turn max_turns (or the other turn right after it) only, like the calibration games."""
    rows = {(r['id'], r['seed']): r for r in ks.read_jsonl(ANCHOR_OUT / 'worlds.jsonl')};limit = max_turns + .5
    full = {k for k, r in rows.items() if r.get('kill') and r['kill'].get('kill_depth') is not None and r['kill']['kill_depth'] <= limit}
    pruned = set();pp = ANCHOR_OUT / 'pruning-20261118' / 'pruned.json'
    if pp.exists():
        for p in json.loads(pp.read_text(encoding='utf-8')):
            r = rows[(p['id'], p['seed'])];md = r['model']['depth'] if r['model']['won'] else 99;k = p.get('kill')
            if k and k['killed'] and k['kill_depth'] is not None and k['kill_depth'] < md and k['kill_depth'] <= limit:pruned.add((p['id'], p['seed']))
    robust = set();lines = collections.defaultdict(lambda: collections.defaultdict(set))
    for m in ks.read_jsonl(ANCHOR_OUT / 'transfer.jsonl'):
        r = rows[(m['id'], m['seed'])];md = r['model']['depth'] if r['model']['won'] else 99
        for x in m.get('results') or []:
            if x['killed'] and x['depth'] is not None and x['depth'] < md and x['depth'] <= limit:lines[m['id']][x['line']].add(m['seed'])
    for pid, by in lines.items():
        best = max(by.values(), key=len);robust |= {(pid, s) for s in best}
    caps = {k for k, r in rows.items() if r['status'] == 'cap'}
    return dict(full=full, pruned=pruned, robust=robust, cap=caps)


def summary(cfg):
    out = Path(cfg['out']);games = ks.read_jsonl(out / 'games.jsonl');key = answer_key(cfg['max_turns']);res = {}
    for mode in cfg['modes']:
        gs = [g for g in games if g['mode'] == mode];ids = {(g['id'], g['seed']) for g in gs};fast = {(g['id'], g['seed']) for g in gs if g['faster']}
        known = ids & (key['full'] | key['pruned'])
        dec = [d for g in gs for d in g['decisions']];secs = sorted(g['seconds'] for g in gs)
        res[mode] = dict(worlds=len(gs), faster=len(fast), statuses=dict(collections.Counter(g['status'] for g in gs)),
                         known_faster=len(known), found_of_known=len(fast & known), new_beyond_known=len(fast - known),
                         robust_in_set=len(ids & key['robust']), found_of_robust=len(fast & key['robust']),
                         caps_in_set=len(ids & key['cap']), found_in_caps=len(fast & key['cap']),
                         decisions=len(dec), changed=sum(d['changed'] for d in dec), fallbacks=sum(1 for d in dec if d.get('fallback')),
                         rejected=sum(d.get('rejected', 0) for d in dec), worlds_per_decision=round(sum(d.get('worlds', 0) for d in dec) / max(1, len(dec)), 2),
                         seconds_median=secs[len(secs) // 2] if secs else None, seconds_max=secs[-1] if secs else None,
                         seconds_per_decision=round(sum(d['seconds'] for d in dec) / max(1, len(dec)), 2))
    both = {}
    if len(cfg['modes']) == 2:
        a, b = cfg['modes'];fa = {(g['id'], g['seed']) for g in games if g['mode'] == a and g['faster']};fb = {(g['id'], g['seed']) for g in games if g['mode'] == b and g['faster']}
        both = {f'{a}_and_{b}': len(fa & fb), f'only_{a}': len(fa - fb), f'only_{b}': len(fb - fa)}
    result = dict(protocol=PROTOCOL, updated=time.strftime('%Y-%m-%d %H:%M:%S'), config={k: v for k, v in cfg.items() if k != 'out'}, modes=res, overlap=both)
    (out / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    lines = [f'# 蒙地卡羅校正（{result["updated"]}）', '',
             f'每個決策：{cfg["worlds"]} 個世界共用一棵樹（知道世界的模式只有真實世界）、主要決策 {cfg["sims"]} 次模擬、後續步驟 {cfg["sub_sims"]} 次、'
             f'每批 {cfg["batch"]} 個；獎勵＝贏的話 {cfg["gamma"]} 的回合數次方（沒打死：{cfg["shaping"]} × 打掉的血比例）；沒試過的選項估 {cfg["fpu"]}；'
             f'模型機率混入 {cfg["prior_mix"]} 平均；最多看 {cfg["max_turns"]} 個自己的回合、模擬看到第 {cfg["horizon_turns"]} 個之後的回合；種子 {cfg["seeds"]}。', '',
             '| 模式 | 世界 | 比模型快 | 窮舉已知有更快（含刪路版） | 其中找到 | 窮舉沒找到卻找到 | 不偷看也成立的已知路線 | 其中找到 | 窮舉沒搜完的 | 其中找到 | 每個決策秒數 | 改變模型首選的決策 |',
             '|---|---|---|---|---|---|---|---|---|---|---|---|']
    for mode, m in res.items():
        lines.append(f'| {mode} | {m["worlds"]} | {m["faster"]} | {m["known_faster"]} | {m["found_of_known"]} | {m["new_beyond_known"]} | {m["robust_in_set"]} | '
                     f'{m["found_of_robust"]} | {m["caps_in_set"]} | {m["found_in_caps"]} | {m["seconds_per_decision"]} | {m["changed"]}/{m["decisions"]} |')
    if both:lines += ['', '兩種模式重疊：' + '、'.join(f'{k} {v}' for k, v in both.items())]
    played = [g for g in games if g.get('play_out') and g['status'] not in ('stopped',)]
    if played:
        result['paired'] = {}
        lines += ['', '## 打到結束的成對勝率（搜尋打前面的回合、之後模型打完 vs 模型從頭打到尾，同一個世界）', '',
                  '| 模式 | 世界 | 模型自己打贏 | 搜尋後贏 | 只有搜尋後贏 | 只有模型自己贏 | 符號檢定 p |', '|---|---|---|---|---|---|---|']
        for mode in cfg['modes']:
            for label, sel in (('全部', lambda g: True), ('模型第 1 回合沒打死的世界', lambda g: g['anchor'] != 0), ('模型第 1 回合就打死的世界', lambda g: g['anchor'] == 0)):
                gs = [g for g in played if g['mode'] == mode and sel(g)]
                if not gs:continue
                pr = paired([(g['model_won'], g['won']) for g in gs]);result['paired'][f'{mode}/{label}'] = pr
                lines.append(f'| {mode}（{label}） | {pr["worlds"]} | {pr["model_wins"]} | {pr["search_wins"]} | {pr["gain"]} | {pr["harm"]} | {pr["sign_test_p"]} |')
        (out / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return result


# ---------------------------------------------------------------- paired win rate
def paired(rows):
    """rows: (model_won, search_won) per world.  Exact two-sided sign test on the worlds where the two differ."""
    n = len(rows);model = sum(a for a, _ in rows);search = sum(b for _, b in rows)
    gain = sum(1 for a, b in rows if b and not a);harm = sum(1 for a, b in rows if a and not b);d = gain + harm
    p = 1. if not d else min(1., 2 * sum(math.comb(d, k) for k in range(min(gain, harm) + 1)) / 2 ** d)
    return dict(worlds=n, model_wins=model, search_wins=search, gain=gain, harm=harm, sign_test_p=round(p, 4),
                model_rate=round(model / n, 4) if n else None, search_rate=round(search / n, 4) if n else None)


def replay_out(cfg, position, g):
    """Generator: replay a calibration game's recorded choices (search turns), then the model plays both seats to the end."""
    seat = position['actor'];env = ks.world_env(ks.G['sample_position'](position, g['seed']), g['seed'], seat)
    own = ks.zeros();opp = ks.zeros();t = ks.start(env, seat);queue = [d.get('choice') for d in g['decisions']];used = 0
    searching = True;problem = None;kill_in_search = False
    while True:
        w = env.winner
        if w is not None:
            kill_in_search = searching and w == seat;break
        if not env.live:break
        if searching and ks.past(env, seat, t, g['top']):
            searching = False
            if used != len(queue):problem = f'{len(queue) - used} recorded choices left at the end of the searched turns';break
        if env.actor != seat:
            p, opp = yield from ask(env, opp);env.advance(int(p.argmax()));t = ks.sync(env, seat, t);continue
        p, own_after = yield from ask(env, own)
        if env.n_options == 1:choice = 0
        elif searching:
            if used >= len(queue):problem = 'a searched decision that was not recorded';break
            want = queue[used];used += 1
            if want is None:choice = int(p.argmax())  # an old fallback record: the model's own move
            else:
                hits = [i for i, d in enumerate(option_descs(env, seat)) if d[:200] == want]
                if len(hits) != 1:problem = f'recorded choice matched {len(hits)} options';break
                choice = hits[0]
        else:choice = int(p.argmax())
        env.advance(choice);own = own_after;t = ks.sync(env, seat, t)
    if problem is None and g['faster'] and not kill_in_search:problem = 'the recorded kill did not happen again'
    w = env.winner
    return dict(id=g['id'], seed=g['seed'], mode=g['mode'], calibration_status=g['status'], problem=problem, won=w == seat, winner=w,
                kill_in_search=kill_in_search, final_hp=list(env.hp))


def continue_games(args):
    """`continue`: the games of a finished calibration run (without play-out) replayed and played to the end by the
    model, paired with the model's own game of the same world.  Writes OUT/continued.jsonl and OUT/continued.json."""
    out = Path(args.out);cfg = json.loads((out / 'config.json').read_text(encoding='utf-8'));cfg.update(out=str(out), device=args.device,
                                                                                                         gpu_fraction=max(args.gpu_fraction, .1))
    ks.setup(cfg);rows = {(r['id'], r['seed']): r for r in ks.read_jsonl(ANCHOR_OUT / 'worlds.jsonl')}
    games = [g for g in ks.read_jsonl(out / 'games.jsonl') if g['mode'] == 'nopeek']
    results = drive(gather([replay_out(cfg, ks.G['positions'][g['id']], g) for g in games]))
    for r in results:r['model_won'] = bool(rows[(r['id'], r['seed'])]['model']['won'])
    (out / 'continued.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in results), encoding='utf-8')
    ok = [r for r in results if r['problem'] is None]
    report = dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), games=len(results), replay_problems=len(results) - len(ok),
                  problems=[(r['id'], r['seed'], r['problem']) for r in results if r['problem']], paired=paired([(r['model_won'], r['won']) for r in ok]))
    (out / 'continued.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- whole games (2026-11-18 evening)
def model_game(env, seat):
    """Generator: the model on both seats (argmax, memories from zero) to the end; the result for `seat`."""
    mem = {0: ks.zeros(), 1: ks.zeros()};t = ks.start(env, seat);n = 0
    while env.live and env.winner is None:
        a = env.actor;p, mem[a] = yield from ask(env, mem[a]);env.advance(int(p.argmax()));t = ks.sync(env, seat, t);n += 1
    w = env.winner
    return dict(winner=w, won=w == seat, depth=ks.kill_depth(env, seat, t) if w == seat else None, decisions=n, hp=list(env.hp))


def fullgame_pair(cfg, seed):
    """One deal from the standard opening (hidden cards and deck order resampled from the searched seat's view, so both
    games below play the identical world): the model's own game, then the searched seat by MCTS against the model."""
    seat = seed % 2  # the searched seat alternates, like the formal validation's learner seat
    env0 = ks.G['xz'].DuelEnv(seed, cfg['hp'], seat, 4000, 2000);env0.use_virtual_reveal_time();env0.observation()
    position = dict(env0.position(), actor=seat, id=f'opening-{seed}', stage=-1)
    base = yield from model_game(ks.world_env(ks.G['sample_position'](position, seed), seed, seat), seat)
    res = yield from game(cfg, position, seed, 'nopeek', dict(anchor=10 ** 6, model=dict(won=base['won'], depth=base['depth'])))
    per_turn = {}
    for d in res['decisions']:
        k = str(d['turn']);per_turn.setdefault(k, [0, 0.]);per_turn[k][0] += 1;per_turn[k][1] += d['seconds']
    res.update(kind='fullgame', seat=seat, baseline=base, model_won=base['won'], per_turn={k: [n, round(s, 1)] for k, (n, s) in per_turn.items()})
    return res


def fullgame_task(spec):
    return drive(gather([fullgame_pair(ks.G['cfg'], s) for s in spec['seeds']]))


def parse_seeds(text):
    out = []
    for part in text.split(','):
        if '-' in part:
            a, b = part.split('-');out += list(range(int(a), int(b) + 1))
        elif part:out.append(int(part))
    return out


def cap_cpu(pids, n, first=0):
    """Pin the worker processes to n logical CPUs starting at `first` (n = 0: every CPU).  Weekday evenings allow 50 % of
    the CPU; fewer new games are started then, but games already running would keep every core busy for up to two hours,
    so the workers are pinned at 18:00 and released at 02:00 (2026-11-19).  `first` lets two runs share the allowed half
    without sitting on the same cores."""
    import ctypes, os
    if os.name != 'nt' or not pids:return
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p;k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t];k.SetProcessAffinityMask.restype = ctypes.c_int
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    total = min(os.cpu_count() or 1, 64);mask = (1 << (min(n, total) if n else total)) - 1
    if n and first:mask = (mask << min(first, max(0, total - n))) & ((1 << total) - 1)
    for pid in pids:
        h = k.OpenProcess(0x0200 | 0x0400, 0, pid)  # PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION
        if h:k.SetProcessAffinityMask(h, mask);k.CloseHandle(h)


def fullgame_run(args):
    out = Path(args.out);out.mkdir(parents=True, exist_ok=True);path = out / 'config.json'
    if path.exists():
        cfg = json.loads(path.read_text(encoding='utf-8'));cfg.update(workers=args.workers, evening_workers=args.evening_workers, out=str(out))
        if args.gpu_workers_set:cfg.update(gpu_workers=args.gpu_workers)  # where inference runs: speed only, the games are the same
    else:
        anchor_cfg = json.loads((ANCHOR_OUT / 'config.json').read_text(encoding='utf-8'))
        cfg = dict(protocol=PROTOCOL + '-fullgame', created=time.strftime('%Y-%m-%d %H:%M:%S'), rules=anchor_cfg['rules'], build=anchor_cfg['build'],
                   checkpoint=anchor_cfg['checkpoint'], checkpoint_sha256=anchor_cfg['checkpoint_sha256'], pool=anchor_cfg['pool'],
                   seeds=parse_seeds(args.seeds), hp=args.hp, worlds=args.worlds, sims=args.sims, sub_sims=args.sub_sims, batch=args.batch,
                   gamma=args.gamma, cpuct=args.cpuct, fpu=args.fpu, shaping=args.shaping, horizon_turns=args.horizon_turns, prior_mix=args.prior_mix,
                   rollout_mix=args.rollout_mix, leaf=args.leaf, turn_gamma=args.turn_gamma, potential_weight=.05, max_turns=10 ** 6,
                   game_seconds=args.game_seconds, play_out=True, games_per_task=args.games_per_task, device=args.device, gpu_fraction=args.gpu_fraction,
                   gpu_workers=args.gpu_workers, workers=args.workers, evening_workers=args.evening_workers, out=str(out), trains_nothing=True,
                   opponent='frozen model, argmax, memory from zero', modes=['nopeek'])
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    results = out / 'games.jsonl'
    if (out / 'stop.request').exists():raise SystemExit(f'{out / "stop.request"} exists')
    done = {r['seed'] for r in ks.read_jsonl(results)};todo = [s for s in cfg['seeds'] if s not in done]
    specs = [dict(key=f'seeds {todo[i]}..', seeds=todo[i:i + cfg['games_per_task']]) for i in range(0, len(todo), cfg['games_per_task'])]
    log = out / 'run.log'
    def note(text):
        with open(log, 'a', encoding='utf-8') as f:f.write(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {text}\n')
    note(f'fullgame: {len(todo)} deals to play ({len(done)} done; {cfg["workers"]} workers, {cfg["evening_workers"]} on weekday evenings, '
         f'{cfg["gpu_workers"]} on the GPU)');pending = collections.deque(specs);running = {};pinned = None
    ctx = multiprocessing.get_context('spawn');counter = ctx.Value('i', 0)
    with cf.ProcessPoolExecutor(max_workers=max(cfg['workers'], cfg['evening_workers']), mp_context=ctx, initializer=worker_init,
                                initargs=(cfg, counter)) as pool:
        while pending or running:
            stop = (out / 'stop.request').exists();evening = ks.evening();allowed = cfg['evening_workers'] if evening else cfg['workers']
            while pending and not stop and len(running) < allowed:
                s = pending.popleft();running[pool.submit(fullgame_task, s)] = s
            if not running:break
            state = (evening, frozenset(pool._processes or ()))
            if state != pinned:
                cap_cpu(state[1], cfg['evening_workers'] if evening else 0)
                if pinned is None or pinned[0] != evening:note(f'workers on {cfg["evening_workers"] if evening else "all"} CPUs ({len(state[1])} processes)')
                pinned = state
            complete, _ = cf.wait(list(running), timeout=30, return_when=cf.FIRST_COMPLETED)
            for f in complete:
                s = running.pop(f)
                try:games = f.result()
                except Exception as exc:
                    note(f'{s["key"]} failed: {type(exc).__name__}: {exc}');continue
                games = [g for g in games if g['status'] != 'stopped']
                ks.append_jsonl(results, games)
                for g in games:
                    note(f'seed {g["seed"]} seat {g["seat"]}: search {"won" if g["won"] else "lost"}, model {"won" if g["model_won"] else "lost"}, '
                         f'{g["searched"]} searched, {g["changed"]} changed, {g["fallbacks"]} fallbacks, {g["seconds"] / 60:.1f} min on {g["device"]}')
            (out / 'progress.json').write_text(json.dumps(dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), deals=len(cfg['seeds']),
                                                               done=len({r['seed'] for r in ks.read_jsonl(results)}), running=len(running), queued=len(pending)),
                                                          indent=1), encoding='utf-8')
            if stop and not running:break
    note('fullgame ended');fullgame_summary(cfg)


def fullgame_summary(cfg):
    out = Path(cfg['out']);rows = [g for g in ks.read_jsonl(out / 'games.jsonl') if g.get('kind') == 'fullgame']
    # void deal: either game stopped with no winner.  Seen 2026-11-19 (seed 7400021): the opening world is resampled from
    # the searched seat's view while the other seat's pending emergency prompt (「手牌與場上皆無怪獸」) is kept, so the
    # resampled hand can contradict the prompt and the engine ends the game after it.  Both games share that world; the
    # deal says nothing about search vs model and is left out of the paired test (counted as `void`).
    void = [g['seed'] for g in rows if g.get('winner') is None or (g.get('baseline') or {}).get('winner') is None]
    games = [g for g in rows if g['seed'] not in void]
    pr = paired([(g['model_won'], g['won']) for g in games]);by_seat = {}
    for seat in (0, 1):
        gs = [g for g in games if g['seat'] == seat]
        if gs:by_seat[str(seat)] = paired([(g['model_won'], g['won']) for g in gs])
    dec = [d for g in games for d in g['decisions']];mins = sorted(g['seconds'] / 60 for g in games)
    result = dict(updated=time.strftime('%Y-%m-%d %H:%M:%S'), games=len(games), void=void, paired=pr, by_seat=by_seat,
                  decisions=len(dec), changed=sum(g['changed'] for g in games), fallbacks=sum(g['fallbacks'] for g in games),
                  timed_out=sum(1 for g in games if g.get('search_timed_out')),
                  minutes_per_game=dict(median=round(mins[len(mins) // 2], 1), max=round(mins[-1], 1)) if mins else None,
                  config={k: v for k, v in cfg.items() if k not in ('out', 'seeds')})
    (out / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    seat_name = {'0': '先手', '1': '後手'}
    lines = [f'# 整局蒙地卡羅（{result["updated"]}）', '',
             f'一方每一步用不偷看的蒙地卡羅（{cfg["worlds"]} 個世界共用一棵樹、{cfg["sims"]}／{cfg["sub_sims"]} 次模擬、葉子用{"模型的勝率估計" if cfg["leaf"] == "value" else "模擬到回合結束"}），'
             f'另一方是模型；同一副牌（同一個重抽世界）再讓模型替兩方各打一次當對照。雙方 {cfg["hp"]} 血。', '',
             '| | 局數 | 模型自己打贏 | 搜尋那方贏 | 只有搜尋贏 | 只有模型贏 | 符號檢定 p |', '|---|---|---|---|---|---|---|',
             f'| 全部 | {pr["worlds"]} | {pr["model_wins"]} | {pr["search_wins"]} | {pr["gain"]} | {pr["harm"]} | {pr["sign_test_p"]} |']
    for seat, p in by_seat.items():
        lines.append(f'| {seat_name[seat]} | {p["worlds"]} | {p["model_wins"]} | {p["search_wins"]} | {p["gain"]} | {p["harm"]} | {p["sign_test_p"]} |')
    lines += ['', f'搜尋的決策 {result["decisions"]}，改變模型首選 {result["changed"]}，重抽失敗改用模型 {result["fallbacks"]}，搜尋超時 {result["timed_out"]} 局；'
              f'每局 {result["minutes_per_game"]} 分鐘。']
    if void:lines += ['', f'不算的副牌 {len(void)} 副（重抽出的開局世界和對方待回答的提示矛盾，引擎在開局就結束、沒有勝負；兩邊是同一個世界）：{void}']
    (out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('run', 'summary', 'continue', 'fullgame', 'fullgame-summary'))
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    ap.add_argument('--seeds', default='1,2,3,4');ap.add_argument('--modes', default='nopeek,peek')
    ap.add_argument('--worlds', type=int, default=8, help='worlds sampled per main decision (nopeek)')
    ap.add_argument('--sims', type=int, default=256, help='simulations at a main decision')
    ap.add_argument('--sub-sims', type=int, default=64, help='simulations at a follow-up decision (plan / cost / prompt)')
    ap.add_argument('--batch', type=int, default=8, help='simulations run together (virtual loss)')
    ap.add_argument('--gamma', type=float, default=.5);ap.add_argument('--cpuct', type=float, default=1.5)
    ap.add_argument('--fpu', choices=('zero', 'parent', 'max'), default='max', help='value of an option not tried yet')
    ap.add_argument('--shaping', type=float, default=.2, help='a line cut without a kill scores this times the share of hp taken')
    ap.add_argument('--horizon-turns', type=int, default=0, help='simulations stop after own turn (current + this)')
    ap.add_argument('--prior-mix', type=float, default=.5, help='share of uniform mixed into the prior at every node')
    ap.add_argument('--rollout-mix', type=float, default=0., help='0: rollouts take the top play; >0: own plays sampled from the policy mixed with uniform')
    ap.add_argument('--max-turns', type=int, default=1);ap.add_argument('--game-seconds', type=int, default=3 * 3600)
    ap.add_argument('--games-per-task', type=int, default=1)
    ap.add_argument('--workers', type=int, default=20);ap.add_argument('--evening-workers', type=int, default=10)
    ap.add_argument('--gpu-workers', type=int, default=6);ap.add_argument('--device', default='cuda');ap.add_argument('--gpu-fraction', type=float, default=.04)
    ap.add_argument('--only', default=None, help='comma-separated position ids')
    ap.add_argument('--play-out', action='store_true', help='after the searched turns the model plays both seats to the end (paired win-rate test)')
    ap.add_argument('--model-first-seeds', default='', help='also play the model-first worlds of these seeds (does search ever hurt?)')
    ap.add_argument('--leaf', choices=('rollout', 'value'), default='rollout', help='leaf evaluation: model rollout to the horizon, or the network value')
    ap.add_argument('--turn-gamma', type=float, default=.98, help='value leaves: a win k own turns from the decision scores turn_gamma ** k')
    ap.add_argument('--hp', type=int, default=10, help='fullgame: starting hp of both seats')
    args = ap.parse_args();sys.setrecursionlimit(20000);args.gpu_workers_set = '--gpu-workers' in sys.argv
    if args.command == 'run':run(args)
    elif args.command == 'continue':continue_games(args)
    elif args.command == 'fullgame':
        if args.out == str(DEFAULT_OUT):raise SystemExit('fullgame: give --out')
        fullgame_run(args)
    elif args.command == 'fullgame-summary':
        cfg = json.loads((Path(args.out) / 'config.json').read_text(encoding='utf-8'));cfg['out'] = args.out
        print(json.dumps(fullgame_summary(cfg), ensure_ascii=False, indent=1))
    else:
        cfg = json.loads((Path(args.out) / 'config.json').read_text(encoding='utf-8'));cfg['out'] = args.out
        print(json.dumps(summary(cfg)['modes'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
