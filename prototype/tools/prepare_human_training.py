import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from rl_duel.human import prepare_dataset

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--directory',type=Path,default=Path('../牌譜'));parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();report=prepare_dataset(args.directory,args.output)
    print(json.dumps({k:v for k,v in report.items() if k not in ('accepted','rejected','files')},ensure_ascii=False,indent=2))
    print(json.dumps(report['rejected'],ensure_ascii=False,indent=2))
