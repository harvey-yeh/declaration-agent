"""Replay committed evaluation commands without using or modifying a policy."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO)]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--folder',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();job=json.loads((a.folder/'job.json').read_text(encoding='utf-8'))
    os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];sys.path.insert(0,job['rules_dir'])
    from rl_duel.environment import DuelEnv
    records=[]
    for path in sorted(a.folder.glob('private-trace-*.json')):
        index=int(path.stem.split('-')[-1]);data=json.loads(path.read_text(encoding='utf-8'));case=job['cases'][index]
        env=DuelEnv(case['seed'],case['hp'],case['seat']);last=[]
        try:
            for step,item in enumerate(data['commands']):
                last.append(dict(step=step,command=item,prompt=env.game.prompt,stack=[(f['id'],f['kind']) for f in env.game.stack]));last=last[-5:]
                if item['type']=='timer':
                    assert env.game.stack and env.game.stack[-1]['id']==item['frame']
                    env.game.timer(env.game.stack[-1]['deadline']+.001);env.observe_all()
                elif item['type'] in ('action','pass'):env.execute(item['actor'],item.get('action') or dict(type='pass'))
                elif item['type']!='guess_rejected':raise RuntimeError('Unexpected command')
            assert env.game.winner==data['result']['winner'] and [p['hp'] for p in env.game.players]==data['result']['hp']
            records.append(dict(index=index,seed=case['seed'],passed=True,steps=len(data['commands'])))
        except Exception as exc:
            records.append(dict(index=index,seed=case['seed'],passed=False,error=repr(exc),step=step,context=last,traceback=traceback.format_exc()))
    a.output.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    failed=[r for r in records if not r['passed']];print(json.dumps(dict(games=len(records),failures=len(failed),details=[dict(index=r['index'],seed=r['seed'],error=r['error'],step=r['step']) for r in failed])))
    if failed:raise SystemExit(1)


if __name__=='__main__':main()
