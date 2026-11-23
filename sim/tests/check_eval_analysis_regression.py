"""Reanalyze committed games against a C++ replay, retaining every tip counter."""
import argparse
import json
import os
from pathlib import Path
import sys
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM),str(PROTO)]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--folder',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
    job=json.loads((a.folder/'job.json').read_text(encoding='utf-8'));os.environ['XUANZHAN_RULES_DIR']=job['rules_dir'];sys.path[:0]=[job['rules_dir'],job['build']]
    import xz_engine
    from cpp_eval_worker import analyze_trace
    rows=[]
    for path in sorted(a.folder.glob('private-trace-*.json')):
        index=int(path.stem.split('-')[-1]);data=json.loads(path.read_text(encoding='utf-8'));case=job['cases'][index]
        game=xz_engine.Game(case['seed']);game.add_player('A','rl-simulation-a');game.add_player('B','rl-simulation-b');game.set_hp(case['seat'],case['hp'])
        for command in data['commands']:
            if command['type']=='timer':game.resolve_top()
            elif command['type']=='action':game.transact(command['actor'],command['action'])
            elif command['type'] not in ('pass','guess_rejected'):raise RuntimeError('Unexpected command')
        assert game.winner==data['result']['winner']
        assert [p['hp'] for p in game.state()['players']]==data['result']['hp']
        tips=analyze_trace(dict(trace=data['commands'],decision_audit=data['decision_audit'],final_state=game.state()),case)
        if tips!=data['result']['tips']:raise AssertionError('Tip counters changed at '+path.name)
        rows.append(dict(index=index,seed=case['seed'],seat=case['seat'],commands=len(data['commands']),passed=True))
    proof=dict(passed=True,games=len(rows),commands=sum(x['commands'] for x in rows),all_tip_counters_identical=True,cases=rows)
    a.output.write_text(json.dumps(proof,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in proof.items() if k!='cases'}))


if __name__=='__main__':main()
