"""Quick real-rule random rollout without importing the neural training stack."""
import json,random,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.environment import DuelEnv
from rl_duel.features import STATE_DIM,ACTION_DIM

if __name__=='__main__':
    results=[];began=time.perf_counter()
    for seed in range(6):
        env=DuelEnv(600000+seed,max_decisions=1500);rng=random.Random(seed);obs=env.observation()
        while obs is not None:obs=env.step(rng.randrange(len(obs.options)),obs)
        results.append(env.result())
        print(json.dumps(results[-1],ensure_ascii=False),flush=True)
    print(json.dumps(dict(state_dim=STATE_DIM,action_dim=ACTION_DIM,seconds=time.perf_counter()-began,games=results),ensure_ascii=False,indent=2))
