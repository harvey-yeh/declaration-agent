"""Turn-level replay annotations. Original archives, rules and training stay unchanged."""
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3
import time
import uuid
from engine import RuleError

MAX_TEXT=2000
MAX_AUTHOR=40
MAX_NOTES=512
MAX_DATABASE_BYTES=64*1024*1024
KEY=re.compile(r'^[A-Za-z0-9_-]{43,128}$')
NOTE_ID=re.compile(r'^[0-9a-f]{32}$')
PUBLIC_FIELDS=('id','round','player','frame','author','text','revision','created_at','updated_at')


class NoteConflict(RuleError):pass


def source_key(record):
    body={k:record.get(k) for k in ('id','game_version','mode','status','winner','frames')}
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def owner_key(value):
    if not isinstance(value,str) or not KEY.fullmatch(value):raise RuleError('註解編輯識別不合法，請重新開啟回放')
    return hashlib.sha256(value.encode()).hexdigest()


def validate_anchor(record,frame,round_number=None,player=None):
    if type(frame) is not int or not 0<=frame<len(record['frames']):raise RuleError('註解步數不合法')
    state=record['frames'][frame]['states'][0];r=state['round'];p=state['turn']
    if type(r) is not int or not 0<=r<=1_000_000 or type(p) is not int or p not in (0,1):raise RuleError('牌譜回合資料不合法')
    if round_number is not None and (type(round_number) is not int or round_number!=r):raise RuleError('註解回合與牌譜步數不符')
    if player is not None and (type(player) is not int or player!=p):raise RuleError('註解玩家與該回合不符')
    return r,p


def imported_notes(record):
    result=[];ids=set();items=record.get('annotations',[])
    if not isinstance(items,list) or len(items)>MAX_NOTES:raise RuleError('牌譜註解格式或數量不合法')
    for item in items:
        if not isinstance(item,dict):raise RuleError('牌譜註解格式不合法')
        note={k:item.get(k) for k in PUBLIC_FIELDS}
        if not isinstance(note['id'],str) or not NOTE_ID.fullmatch(note['id']) or note['id'] in ids:raise RuleError('牌譜註解識別不合法')
        validate_anchor(record,note['frame'],note['round'],note['player'])
        if not isinstance(note['text'],str) or not note['text'].strip() or len(note['text'])>MAX_TEXT:raise RuleError('牌譜註解內容不合法')
        if not isinstance(note['author'],str) or len(note['author'])>MAX_AUTHOR:raise RuleError('牌譜註解者名稱不合法')
        if type(note['revision']) is not int or note['revision']<1:raise RuleError('牌譜註解版本不合法')
        for key in ('created_at','updated_at'):
            if not isinstance(note[key],(int,float)) or not 0<=note[key]<10**12:raise RuleError('牌譜註解時間不合法')
        ids.add(note['id']);note['imported']=True;result.append(note)
    return result


class ReplayNotes:
    def __init__(self,root):self.path=Path(root)/'註解'/'notes.sqlite3'

    def connect(self,create=False):
        if create:self.path.parent.mkdir(parents=True,exist_ok=True)
        connection=sqlite3.connect(self.path,timeout=5)
        connection.row_factory=sqlite3.Row
        if create:
            connection.execute('PRAGMA max_page_count='+str(MAX_DATABASE_BYTES//connection.execute('PRAGMA page_size').fetchone()[0]))
            connection.execute('''CREATE TABLE IF NOT EXISTS annotations(
                id TEXT PRIMARY KEY, source TEXT NOT NULL, owner TEXT NOT NULL,
                round INTEGER NOT NULL, player INTEGER NOT NULL, frame INTEGER NOT NULL,
                author TEXT NOT NULL, text TEXT NOT NULL, revision INTEGER NOT NULL,
                created_at REAL NOT NULL, updated_at REAL NOT NULL,
                UNIQUE(source,owner,round,player))''')
            connection.commit()
        return connection

    def read(self,record,editor=None):
        source=source_key(record);exported=imported_notes(record)
        rows=[]
        if self.path.exists():
            connection=self.connect()
            try:rows=connection.execute('SELECT * FROM annotations WHERE source=? ORDER BY round,created_at,id',(source,)).fetchall()
            finally:connection.close()
        stored={r['id']:dict((k,r[k]) for k in PUBLIC_FIELDS) for r in rows if r['text']}
        known_ids={r['id'] for r in rows}
        # Embedded annotations are portable, read-only copies. Credentials are never exported.
        for item in exported:
            if item['id'] not in known_ids:stored[item['id']]=item
        if len(stored)>MAX_NOTES:raise RuleError('本局註解已達上限')
        mine=owner_key(editor) if editor is not None else None
        return dict(source=source,annotations=sorted(stored.values(),key=lambda n:(n['round'],n['created_at'],n['id'])),
                    own_ids=[r['id'] for r in rows if r['text'] and mine is not None and hmac.compare_digest(r['owner'],mine)])

    def save(self,record,body):
        source=source_key(record);owner=owner_key(body.get('editor_key'));round_number,player=validate_anchor(record,body.get('frame'),body.get('round'),body.get('player'))
        operation=body.get('op');revision=body.get('revision');note_id=body.get('note_id')
        if operation not in ('save','delete'):raise RuleError('未知註解操作')
        if type(revision) is not int or revision<0:raise RuleError('註解版本不合法')
        if note_id is not None and (not isinstance(note_id,str) or not NOTE_ID.fullmatch(note_id)):raise RuleError('註解識別不合法')
        text=body.get('text','');author=body.get('author','')
        if not isinstance(text,str) or len(text)>MAX_TEXT:raise RuleError('註解最多2000字')
        if not isinstance(author,str) or len(author)>MAX_AUTHOR:raise RuleError('註解者名稱最多40字')
        text=text.strip();author=author.strip() or '回放者'
        if operation=='save' and not text:raise RuleError('請先輸入註解')
        imported=imported_notes(record)
        connection=self.connect(create=True)
        try:
            connection.execute('BEGIN IMMEDIATE')
            existing=connection.execute('SELECT * FROM annotations WHERE source=? AND owner=? AND round=? AND player=?',
                                        (source,owner,round_number,player)).fetchone()
            if existing and existing['text']:
                if revision!=existing['revision'] or note_id!=existing['id']:raise NoteConflict('註解已在其他頁面變更；請重新讀取後再儲存，草稿仍保留')
            elif existing:
                if revision!=0 or note_id is not None:raise NoteConflict('這份註解已被刪除；請重新讀取')
            elif revision!=0 or note_id is not None:raise NoteConflict('找不到這份可編輯註解，或已被刪除；請重新讀取')
            if operation=='save' and (not existing or not existing['text']):
                all_rows=connection.execute('SELECT id,text FROM annotations WHERE source=?',(source,)).fetchall()
                known={r['id'] for r in all_rows};live={r['id'] for r in all_rows if r['text']}
                live.update(n['id'] for n in imported if n['id'] not in known)
                if len(live)>=MAX_NOTES:raise RuleError('本局註解已達512筆上限')
            now=time.time()
            if operation=='delete':
                if not existing or not existing['text']:raise RuleError('沒有自己的註解可刪除')
                connection.execute('UPDATE annotations SET text=?,revision=revision+1,updated_at=? WHERE id=? AND owner=?',('',now,existing['id'],owner))
            elif existing:
                connection.execute('UPDATE annotations SET frame=?,author=?,text=?,revision=revision+1,updated_at=? WHERE id=? AND owner=?',
                                   (body['frame'],author,text,now,existing['id'],owner))
            else:
                connection.execute('INSERT INTO annotations VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                   (uuid.uuid4().hex,source,owner,round_number,player,body['frame'],author,text,1,now,now))
            connection.commit()
        except Exception:
            connection.rollback();raise
        finally:connection.close()
        return self.read(record,body['editor_key'])


def attach(record,root):
    result=ReplayNotes(root).read(record)
    record['annotations']=result['annotations'];record['annotation_source']=result['source']
    return record
