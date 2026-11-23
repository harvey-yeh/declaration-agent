"""Time the C++ Hell's decisions in whole games (random learner moves), compared with the game's Python-side cost."""
import importlib.util
import os
from pathlib import Path
import random
import sys
import time

rules = sys.argv[1]; games = int(sys.argv[2]) if len(sys.argv) > 2 else 4; budget = float(sys.argv[3]) if len(sys.argv) > 3 else .5
build = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(__file__).resolve().parents[1] / 'build_next'
os.environ['XUANZHAN_RULES_DIR'] = rules
sys.path.insert(0, str(Path(__file__).resolve().parent))
spec = importlib.util.spec_from_file_location('xz_engine', next(build.glob('xz_engine*.pyd')))
xz = importlib.util.module_from_spec(spec); spec.loader.exec_module(xz)
import reference as ref
knowledge = ref.knowledge(); total = 0.; count = 0; worst = 0.
for n in range(games):
    seed = 7_600_000_001 + 2 * n; seat = n % 2; rng = random.Random(seed)
    env = xz.DuelEnv(seed, 10, seat, 4000); bot = xz.HellBot(knowledge, f'paired-seed-{seed}', 1 - seat, seed * 2 + 1 - seat, budget)
    obs = env.observation(); started = time.perf_counter(); hell = 0.
    while obs is not None:
        if obs['actor'] == 1 - seat:
            t = time.perf_counter(); action = bot.act(env); dt = time.perf_counter() - t
            hell += dt; total += dt; count += 1; worst = max(worst, dt)
            obs = env.external_step(1 - seat, action); bot.after(action, False)
        else:
            obs = env.step(rng.randrange(len(obs['options'])))
    print(f'game {n}: {time.perf_counter() - started:.2f}s total, hell {hell:.2f}s over its decisions, result {env.result()["winner"]}', flush=True)
print(f'{count} hell decisions: mean {1000 * total / count:.1f} ms, worst {1000 * worst:.0f} ms')
profile = xz.profile()
for name, (seconds, calls) in sorted(profile.items(), key=lambda kv: -kv[1][0]):
    if calls: print(f'  {name:16} {seconds:7.2f}s {calls:9d} calls {1e6 * seconds / calls:9.1f} us/call')
