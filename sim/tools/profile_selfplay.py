"""Profile self-play episodes of the Python stack: where does a non-baseline game spend its time?
Usage: python -X utf8 profile_selfplay.py <prototype dir> <checkpoint> <rules dir> [games]"""
import cProfile,os,pstats,sys,time,collections
proto,checkpoint,rules=sys.argv[1:4];games=int(sys.argv[4]) if len(sys.argv)>4 else 4
os.environ['XUANZHAN_RULES_DIR']=rules;sys.path.insert(0,proto);sys.path.insert(0,rules)
import torch;torch.set_num_threads(1)
import rl_duel.rollout as rollout
profile=cProfile.Profile();started=time.perf_counter();decisions=0
for n in range(games):
    case=dict(seed=1000000000+2*n,seat=n%2,hp=10,mode='self',checkpoint=checkpoint,shaping=.05,tips=.1)
    profile.enable();result=rollout.episode(case);profile.disable();decisions+=len(result['rows'])
elapsed=time.perf_counter()-started
stats=pstats.Stats(profile);own=collections.Counter()
for (path,line,name),(cc,nc,tt,ct,callers) in stats.stats.items():
    p=path.replace('\\','/')
    key=('torch' if '/torch/' in p else 'engine.py' if p.endswith('/engine.py') else p.split('/')[-1] if '/rl_duel/' in p or p.endswith('.py') and proto.replace('\\','/') in p else 'python-builtin/other')
    own[key]+=tt
total=sum(own.values())
print(f'games={games} decisions={decisions} seconds={elapsed:.1f} per_decision_ms={1000*elapsed/max(1,decisions):.2f}')
for key,value in own.most_common(14):print(f'{key:28s} {value:7.2f}s {value/total:6.1%}')
print('--- top functions by own time')
rows=sorted(stats.stats.items(),key=lambda kv:-kv[1][2])[:25]
for (path,line,name),(cc,nc,tt,ct,callers) in rows:print(f'{tt:7.2f}s {nc:9d} calls  {path.replace(chr(92),"/").split("/")[-1]}:{line} {name}')
print('--- top cumulative (callers we own)')
for (path,line,name),(cc,nc,tt,ct,callers) in sorted(stats.stats.items(),key=lambda kv:-kv[1][3])[:25]:
    p=path.replace(chr(92),'/')
    if '/torch/' in p or p.startswith('~'):continue
    print(f'{ct:7.2f}s cum {p.split("/")[-1]}:{line} {name}')
