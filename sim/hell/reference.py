"""Python reference for the C++ port of the frozen old Hell (baselines/hell_v1_9_1), 2026-11-07.

The frozen Hell's search stops on wall-clock deadlines (time.perf_counter in f191_hell_ai), so two runs of the
same position can differ. For a bit-exact comparison the C++ port and this reference both use a virtual clock:
every perf_counter() call advances it by a fixed step, so the search budget becomes a budget of clock reads.
install_clock() swaps the clock seen by f191_hell_ai only; the frozen files are never modified.

Also: make_bot() builds the Hell exactly as rl_duel.rollout.episode does (knowledge, match id, seed, profile
override), and play() runs one game in the Python DuelEnv with the learner seat driven by a callable."""
import copy
import json
from pathlib import Path
import sys
import types

SIM = Path(__file__).resolve().parents[1]
PROTO = SIM.parent / 'prototype'
BASELINE = PROTO / 'baselines' / 'hell_v1_9_1'
if str(PROTO) not in sys.path: sys.path.insert(0, str(PROTO))


def baseline_modules():
    """The frozen Opponent class and the f191_hell_ai module (imported the way load_policy does)."""
    from ai_lab import load_policy
    cls = load_policy(BASELINE)
    import f191_hell_ai
    return cls, f191_hell_ai


def knowledge():
    return json.loads((BASELINE / 'knowledge.json').read_text(encoding='utf-8'))


class VirtualClock:
    """perf_counter() returns ticks * step after counting one more tick (ticks start at 0 per clock)."""
    def __init__(self, step):
        self.step = step; self.ticks = 0
    def perf_counter(self):
        self.ticks += 1
        return self.ticks * self.step


class CountingClock:
    """Real perf_counter, counting the calls (calibration of the virtual step)."""
    def __init__(self):
        import time
        self.real = time.perf_counter; self.ticks = 0
    def perf_counter(self):
        self.ticks += 1
        return self.real()


def install_clock(clock):
    """Make f191_hell_ai read `clock` instead of the time module; returns the previous module object."""
    _, hell = baseline_modules()
    previous = hell.time
    hell.time = types.SimpleNamespace(perf_counter=clock.perf_counter)
    return previous


def install_ordered_observe():
    """Opponent.observe stores `previous_front` as list(set), whose order follows Python's per-process string hashing
    (PYTHONHASHSEED); it decides the order in which departed enemy cards enter possible_grave. The C++ port keeps the
    enemy's front order instead; this makes the reference do the same (same cards, deterministic order)."""
    cls, _ = baseline_modules()
    if getattr(cls.observe, '_ordered', False): return
    original = cls.observe
    def observe(self, v):
        original(self, v)
        enemy = v['players'][1 - v['you']]; ordered = []
        for c in enemy['front']:
            if c['id'] not in ordered: ordered.append(c['id'])
        self.memory['previous_front'] = ordered
    observe._ordered = True
    cls.observe = observe


def make_bot(seat, seed, budget):
    """The Hell opponent of rollout.episode for learner seat `seat` and game seed `seed`."""
    cls, _ = baseline_modules()
    from ai_lab import LabStore
    bot = cls('hell', LabStore(knowledge()), f'paired-seed-{seed}', player=1 - seat, seed=seed * 2 + 1 - seat)
    bot.profile = dict(bot.profile, search_seconds=budget, reaction_seconds=budget * .4, delay=0)
    return bot


def hell_turn(env, bot, obs):
    """rollout.episode's handling of one Hell decision: (action, view, error)."""
    from rl_duel.rollout import legacy_action
    action = legacy_action(env, bot, obs); view = obs.view
    following = env.external_step(obs.actor, action)
    if not env.error:
        bot.memory['decisions'] += 1; bot.last_action = copy.deepcopy(action); bot.record_combination(view, action)
        if action['type'] not in ('choose', 'pass'): bot.turn_actions += 1
    return action, following


def play(seed, seat, hp, learner, budget, on_hell=None, max_decisions=4000):
    """One game in the Python DuelEnv: learner(obs) -> option index for the learner seat, the Hell for the other.
    on_hell(env, bot, obs, action) is called after each Hell decision. Returns (result, hell_actions)."""
    from rl_duel.environment import DuelEnv
    from rl_duel.rollout import advance
    env = DuelEnv(seed, hp, seat, max_decisions=max_decisions); bot = make_bot(seat, seed, budget)
    obs = env.observation(); actions = []
    while obs is not None:
        if obs.actor != seat:
            before = obs
            action, obs = hell_turn(env, bot, obs); actions.append(action)
            if on_hell: on_hell(env, bot, before, action)
            continue
        obs = advance(env, obs, learner(obs))
    return env.result(), actions
