"""Add one measured finding to a replay's turn annotations (author 「系統實測」, same editor key as replay_review.py).

  python -X utf8 tools/add_measured_note.py --file <replay file name> --frame <step - 1> --text-file note.txt

The note is anchored to the round and turn player of that frame. If this editor already has a note there, the text is
appended once (an identical sentence is not repeated). Original archives are never modified.
"""
import argparse
import gzip
import hashlib
import json
import sys
import time
from pathlib import Path

PROTO=Path(__file__).resolve().parents[2]/'prototype'


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--directory',type=Path,default=PROTO.parent/'牌譜');p.add_argument('--file',required=True)
    p.add_argument('--frame',type=int,required=True);p.add_argument('--text-file',type=Path,required=True)
    a=p.parse_args();sys.path.insert(0,str(PROTO))
    from replay_notes import ReplayNotes
    key_file=PROTO/'data'/'review_editor.key'
    if not key_file.exists():
        key_file.parent.mkdir(parents=True,exist_ok=True);key_file.write_text(hashlib.sha256(str(time.time_ns()).encode()+b'replay-review').hexdigest(),encoding='utf-8')
    editor=key_file.read_text(encoding='utf-8').strip()
    record=json.loads(gzip.decompress((a.directory/a.file).read_bytes()));notes=ReplayNotes(a.directory)
    state=record['frames'][a.frame]['states'][0];anchor=(state['round'],state['turn'])
    text=a.text_file.read_text(encoding='utf-8-sig').strip()
    current=notes.read(record,editor);own=next((n for n in current['annotations'] if n['id'] in current['own_ids'] and (n['round'],n['player'])==anchor),None)
    if own and text in own['text']:print('already present');return
    body=((own['text']+' ') if own else '')+text
    notes.save(record,dict(editor_key=editor,op='save',frame=own['frame'] if own else a.frame,round=anchor[0],player=anchor[1],text=body[:2000],author='系統實測',
                           note_id=own['id'] if own else None,revision=own['revision'] if own else 0))
    print(json.dumps(dict(file=a.file,round=anchor[0]+1,player=anchor[1],appended=bool(own)),ensure_ascii=False))


if __name__=='__main__':main()
