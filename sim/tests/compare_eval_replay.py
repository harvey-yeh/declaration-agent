"""Locate the first Python/C++ public-command replay divergence."""
import argparse
import json
import os
from pathlib import Path
import sys
import types
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO)]


def main():
    p=argparse.ArgumentParser();p.add_argument('--folder',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    job=json.loads((a.folder/'job.json').read_text(encoding='utf-8'));os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];sys.path[:0]=[job['rules_dir'],job['build']]
    import engine,xz_engine
    engine.time=types.SimpleNamespace(time=lambda:0.)
    from rl_duel.environment import DuelEnv
    rows=[]
    for path in sorted(a.folder.glob('private-trace-*.json')):
        idx=int(path.stem.split('-')[-1]);data=json.loads(path.read_text(encoding='utf-8'));case=job['cases'][idx]
        env=DuelEnv(case['seed'],case['hp'],case['seat']);c=xz_engine.Game(case['seed']);c.add_player('A','rl-simulation-a');c.add_player('B','rl-simulation-b');c.set_hp(case['seat'],case['hp'])
        found=[]
        for n,item in enumerate(data['commands']):
            try:
                if item['type']=='timer':env.game.timer(env.game.stack[-1]['deadline']+.001);c.resolve_top()
                elif item['type']=='action':env.execute(item['actor'],item['action']);c.transact(item['actor'],item['action'])
                elif item['type'] in ('pass','guess_rejected'):continue
                else:raise RuntimeError(item['type'])
                if (env.game.prompt or {}).get('actor')!=(c.prompt or {}).get('actor') or (env.game.prompt or {}).get('id')!=(c.prompt or {}).get('id'):
                    found.append(dict(step=n,kind='prompt',command=item,python=env.game.prompt,cpp=c.prompt));break
                for seat in (0,1):
                    for zone in ('hand','front','back','grave','deck'):
                        py=env.game.players[seat][zone];cpp=c.zone(seat,zone)
                        if py!=cpp:
                            event=dict(step=n,kind='zone',zone=zone,seat=seat,same_set=set(py)==set(cpp),python=py,cpp=cpp,command=item,log=env.game.log[-8:])
                            found.append(event)
                    if found:break
                if found:break
            except Exception as exc:found.append(dict(step=n,kind='error',error=repr(exc),command=item));break
        rows.append(dict(index=idx,seed=case['seed'],first=found))
    a.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(games=len(rows),divergences=[dict(index=r['index'],seed=r['seed'],first=r['first'][0]) for r in rows if r['first']]),ensure_ascii=False)[:6000])


if __name__=='__main__':main()
