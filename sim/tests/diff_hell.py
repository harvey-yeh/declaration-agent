"""Old-Hell port, whole games (2026-11-07): the same game in the Python DuelEnv and the C++ DuelEnv (same seed; the
learner seat makes the same seeded random choices in both), the Python Hell (hell/reference.py: virtual clock,
ordered observe) and the C++ HellBot each choosing the Hell seat's moves. Every Hell action, and the clock reads each
decision took, must be identical; the game results too.
Usage: python -X utf8 tests/diff_hell.py <rules dir> [games] [first seed] [budget] [step] [build dir]"""
import copy
import json
import importlib.util
import os
from pathlib import Path
import random
import sys
import types

rules = sys.argv[1]; games = int(sys.argv[2]) if len(sys.argv) > 2 else 4; first = int(sys.argv[3]) if len(sys.argv) > 3 else 7_500_000_001
budget = float(sys.argv[4]) if len(sys.argv) > 4 else .5; step = float(sys.argv[5]) if len(sys.argv) > 5 else .00089
build = Path(sys.argv[6]) if len(sys.argv) > 6 else Path(__file__).resolve().parents[1] / 'build_next'
os.environ['XUANZHAN_RULES_DIR'] = rules
SIM = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(SIM / 'hell'))
spec = importlib.util.spec_from_file_location('xz_engine', next(build.glob('xz_engine*.pyd')))
xz = importlib.util.module_from_spec(spec); spec.loader.exec_module(xz)
import reference as ref
from rl_duel.environment import DuelEnv
from rl_duel.rollout import legacy_action
import engine
# Both engines use the same deterministic rule clock for exact search replay.
# Production DuelEnvs retain the real 15-second public-view expiry.
engine.time=types.SimpleNamespace(time=lambda:0)
ref.install_ordered_observe(); knowledge = ref.knowledge()

failures = 0; decisions = 0
for n in range(games):
    seed = first + 2 * n; seat = (n + (int(sys.argv[7]) if len(sys.argv)>7 else 0)) % 2; hell_seat = 1 - seat; rng = random.Random(seed)
    clock = ref.VirtualClock(step); ref.install_clock(clock)
    py_env = DuelEnv(seed, 10, seat, max_decisions=4000); bot = ref.make_bot(seat, seed, budget)
    cpp_env = xz.DuelEnv(seed, 10, seat, 4000); cbot = xz.HellBot(knowledge, f'paired-seed-{seed}', hell_seat, seed * 2 + hell_seat, budget, step)
    cpp_env.use_virtual_reveal_time()
    obs = py_env.observation(); cobs = cpp_env.observation(); moves = 0; diverged = None
    while obs is not None:
        if cobs is None or cobs['actor'] != obs.actor or len(cobs['options']) != len(obs.options):
            diverged = f'observations differ at move {moves}'; break
        if obs.actor == hell_seat:
            before = clock.ticks
            action = legacy_action(py_env, bot, obs)
            caction = cbot.act(cpp_env)
            ticks = clock.ticks - before; cticks = None
            decisions += 1
            if caction != action or cbot.ticks != clock.ticks:
                folder=SIM.parent/'prototype/artifacts/v1.12.0/hell-divergence';folder.mkdir(exist_ok=True,parents=True)
                world=copy.deepcopy({k:v for k,v in py_env.game.__dict__.items() if k!='rng'});world['random_state']=py_env.game.rng.getstate()
                (folder/f'{seed}.json').write_text(json.dumps(dict(seed=seed,seat=seat,move=moves,world=world,view=obs.view,
                    python_action=action,cpp_action=caction,python_memory=bot.memory,cpp_memory=cbot.memory,
                    python_ticks=clock.ticks,cpp_ticks=cbot.ticks),ensure_ascii=False,default=list),encoding='utf-8')
                diverged = (f'hell decision {decisions} (move {moves}, round {obs.view["round"]}): python {action} after {ticks} clock reads '
                            f'(total {clock.ticks}); c++ {caction} (total {cbot.ticks})')
                break
            view = obs.view
            obs = py_env.external_step(obs.actor, action)
            rejected = bool(py_env.error)
            if not rejected:
                bot.memory['decisions'] += 1; bot.last_action = copy.deepcopy(action); bot.record_combination(view, action)
                if action['type'] not in ('choose', 'pass'): bot.turn_actions += 1
            cobs = cpp_env.external_step(hell_seat, action); cbot.after(action, rejected)
        else:
            index = rng.randrange(len(obs.options))
            obs = py_env.step(index, obs); cobs = cpp_env.step(index)
        moves += 1
    result = py_env.result(); cresult = cpp_env.result()
    if diverged is None and (result.get('error') or cresult.get('error') or result.get('truncated') or cresult.get('truncated')):
        diverged = f'incomplete or illegal game: python {result} c++ {cresult}'
    if diverged is None and (result['winner'] != cresult['winner'] or result['decisions'] != cresult['decisions']):
        diverged = f'results differ: python {result} c++ {cresult}'
    status = 'ok  ' if diverged is None else 'FAIL'
    failures += diverged is not None
    print(f'{status} seed {seed} seat {seat}: {moves} moves, hell clock reads {clock.ticks}, winner {result["winner"]}' + ('' if diverged is None else f'\n     {diverged}'), flush=True)
print(f'{games - failures}/{games} games identical, {decisions} hell decisions compared')
sys.exit(1 if failures else 0)
