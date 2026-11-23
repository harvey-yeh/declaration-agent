"""Reconstruct a saved synthetic game to inspect/recheck its final decision."""
import argparse
import gzip
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Game


def restore(path):
    with gzip.open(path,'rt',encoding='utf-8') as handle:record=json.load(handle)
    result=record['result'];game=Game(result['seed']);game.add_player('A','rl-simulation-a');game.add_player('B','rl-simulation-b')
    game.players[result['learner_seat']]['hp']=result['start_hp'];game.players[1-result['learner_seat']]['hp']=10
    if 'initial_state' in record:
        from replay_journal import restore_state
        game=restore_state(record['initial_state'])
    for command in record['commands']:
        if command['type']=='action':game.transact(command['actor'],command['action'])
        elif command['type']=='timer':
            if not game.stack or game.stack[-1]['id']!=command['frame']:raise ValueError('Frame mismatch')
            game.timer(game.stack[-1]['deadline']+.001)
        elif command['type']=='rejected':break
    if [p['hp'] for p in game.players]!=result['hp']:raise ValueError('Final HP mismatch')
    return game,record


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--trace',type=Path,required=True);args=parser.parse_args()
    game,record=restore(args.trace);actor=1-record['result']['learner_seat'];view=game.snapshot(actor)
    print(json.dumps(dict(result=record['result'],actor=actor,available=view['available'],stack=view['stack'],
        own_front=view['players'][actor]['front'],own_back=view['players'][actor]['back'],
        own_nine_ten=[game.base(u) for u in game.players[actor]['deck'] if game.rank(u) in (9,10)]),ensure_ascii=False))


if __name__=='__main__':main()
