"""Freeze the currently deployed Hell policy and read-only aggregate knowledge."""
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ai_lab import freeze_policy,read_knowledge,verify_policy

def main():
    folder=ROOT/'baselines'/'hell_v1_9_1'
    if (folder/'policy-manifest.json').exists():
        verify_policy(folder);print('Existing immutable baseline verified:',folder);return
    database=Path(os.environ['LOCALAPPDATA'])/'PokerDuel/single_player.sqlite3'
    knowledge=read_knowledge(database)
    manifest=freeze_policy(folder,'f191_')
    (folder/'knowledge.json').write_text(json.dumps(knowledge,ensure_ascii=False,indent=2),encoding='utf-8')
    (folder/'README.md').write_text('# 舊地獄 v1.9.1 基準\n\n固定策略程式、參數與匯總組合，不含玩家存檔、姓名或憑證。後續比較須驗證 policy-manifest.json，禁止覆寫。\n',encoding='utf-8')
    print(json.dumps(dict(baseline=str(folder),files=len(manifest['source_hashes']),cards=len(knowledge['cards']),priors=len(knowledge['lines']),profile=knowledge['profiles']['hell']),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
