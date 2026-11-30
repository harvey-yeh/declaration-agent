"""Portable, bounded, snapshot-based replay archives. No engine execution on load."""
import gzip
from datetime import datetime,timedelta
import json
import math
from pathlib import Path
import re
import time
import uuid
import zlib
from engine import RuleError
from runtime_paths import APP_VERSION,replay_root,data_root
from replay_journal import capture_private,JOURNAL_SUFFIX

FORMAT='xuanwar-replay'
SUFFIX='.xuanwar.json.gz'
LIMIT=30
MAX_BYTES=64*1024*1024
LEGACY_ID=re.compile(r'^[0-9a-f]{32}$')
TIMESTAMP=re.compile(r'^\d{8}_\d{6}_\d{6}$')
ID=LEGACY_ID

def hell_player_victory(mode,difficulty,winner):
    # Standard solo rooms always seat the human at 0 and the computer at 1.
    return mode=='solo' and difficulty=='hell' and type(winner) is int and winner==0

def retention(record):
    # The board displays round + 1, including turns skipped by Time Goddess.
    turns=max((frame['states'][0]['round']+1 for frame in record['frames']),default=0)
    reasons=[]
    if record.get('mode')=='multi':reasons.append('pvp_game')
    if turns>20:reasons.append('long_game')
    if record.get('status')=='finished' and hell_player_victory(record.get('mode'),record.get('difficulty'),record.get('winner')):reasons.append('hell_player_victory')
    record.update(turn_count=turns,permanent=bool(reasons),permanent_reasons=reasons)
    return record

def clean(value):
    if isinstance(value,dict):return {k:clean(v) for k,v in value.items() if k not in ('token','editor_key','random_state','rng','password','authorization')}
    if isinstance(value,list):return [clean(v) for v in value]
    return value

def decode(raw):
    try:
        if raw[:2]==b'\x1f\x8b':
            import io
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError()
        record=json.loads(raw.decode('utf-8-sig'))
        if record.get('format')!=FORMAT or record.get('schema')!=1 or not ID.fullmatch(record.get('id','')):raise ValueError()
        if record.get('mode') not in ('solo','multi','custom') or record.get('status') not in ('recording','incomplete','finished'):raise ValueError()
        if not isinstance(record['players'],list) or len(record['players'])!=2 or not all(isinstance(n,str) for n in record['players']):raise ValueError()
        for key in ('started_at','updated_at'):
            if not isinstance(record[key],(int,float)) or not math.isfinite(record[key]):raise ValueError()
        if not isinstance(record['game_version'],str) or record['winner'] not in (None,0,1,'draw'):raise ValueError()
        frames=record['frames']
        if not isinstance(frames,list) or not 1<=len(frames)<=20000:raise ValueError()
        for frame in frames:
            if not isinstance(frame['event'],str):raise ValueError()
            if len(frame['states'])!=2:raise ValueError()
            for perspective,state in enumerate(frame['states']):
                if len(state['players'])!=2 or state['you']!=perspective:raise ValueError()
                if state['turn'] not in (0,1) or not isinstance(state['round'],int) or state['winner'] not in (None,0,1,'draw'):raise ValueError()
                if not isinstance(state['log'],list) or not all(isinstance(v,str) for v in state['log']):raise ValueError()
                if not isinstance(state['effects'],list) or not all(isinstance(v,dict) for v in state['effects']):raise ValueError()
                if not isinstance(state['stack'],list):raise ValueError()
                for effect in state['stack']:
                    if effect['actor'] not in (0,1) or not isinstance(effect['label'],str):raise ValueError()
                if state['prompt'] is not None:
                    if state['prompt']['actor'] not in (0,1) or not isinstance(state['prompt']['text'],str):raise ValueError()
                    for option in state['prompt'].get('options',[]):
                        if not isinstance(option['label'],str):raise ValueError()
                for j,player in enumerate(state['players']):
                    if not isinstance(player['name'],str) or not isinstance(player['hp'],(int,float)) or not isinstance(player['reserve'],list):raise ValueError()
                    for key in ('deck','hand_count','grave_count'):
                        if not isinstance(player[key],int) or not 0<=player[key]<=1000:raise ValueError()
                    for zone in ('front','back','hand','grave'):
                        cards=player[zone]
                        if cards is None:
                            if zone in ('front','back') or j==perspective:raise ValueError()
                            continue
                        if not isinstance(cards,list):raise ValueError()
                        for card in cards:
                            if not isinstance(card['id'],str):raise ValueError()
                            if not card.get('hidden'):
                                if any(not isinstance(card[k],str) for k in ('suit','rank','name','text','category')):raise ValueError()
                    if any(not isinstance(o['label'],str) for o in player['reserve']):raise ValueError()
        record=retention(clean(record));record['frame_count']=len(frames)
        return record
    except (ValueError,TypeError,KeyError,AttributeError,OSError,EOFError,UnicodeError,RecursionError,zlib.error) as exc:
        raise RuleError('無法讀取牌譜：格式不支援、資料損毀或檔案過大') from exc

def summary(record):
    keys=('id','filename','game_version','mode','difficulty','started_at','updated_at','finished_at','status','winner','players','frame_count','partial','turn_count','permanent','permanent_reasons')
    return {k:record.get(k) for k in keys}

def event_label(game,actor,action,prompt=None):
    name=game.players[actor]['name'] if actor is not None else ''
    kind=action.get('type');uid=action.get('card')
    card=game.label(uid) if uid in game.cards else ''
    labels={'play':'發動','summon':'召喚','set':'蓋伏','attack':'宣告攻擊','end':'結束回合',
            'start_operation':'開始操作','end_operation':'操作結束','pass':'不插入','release_domain':'放棄維持域','discard_equip':'捨棄矛','revert':'還原定義'}
    if kind=='choose':
        q=prompt or game.prompt
        if q and q.get('context',{}).get('kind')=='recover' and q['context'].get('base') in ('S2','C2'):
            return f'{name} 選擇回收卷軸（不公開目標）'
        if q and q.get('context',{}).get('kind') in ('discard','end_discard','ritual_save'):
            return f'{name} 捨棄手牌 {len(action.get("values",[]))} 張（不公開牌名）'
        selected=[o['label'] for o in q.get('options',[]) if o['value'] in action.get('values',[])] if q else []
        return f'{name} 選擇：'+('、'.join(selected) if selected else '不選／放棄')
    return f'{name} {labels.get(kind,"完成操作")}'+(' · '+card if card else '')

class ReplayStore:
    def __init__(self,root=None,settings=None):
        self.default=Path(root) if root is not None else replay_root()
        self.settings=Path(settings) if settings is not None else data_root()/'replay_settings.json'
        self.root=self.default.resolve();self.last_error=None;self.evicted=set();self._catalog_cache={};self._paths={}
        try:
            config=json.loads(self.settings.read_text(encoding='utf-8'))
            candidate=Path(config['directory']).expanduser().resolve()
            if candidate.is_dir():self.root=candidate
        except (OSError,ValueError,KeyError,TypeError):pass
        self.migrate_filenames()

    def timestamp_id(self,started_at):
        stamp=datetime.fromtimestamp(started_at)
        while True:
            identifier=stamp.strftime('%Y%m%d_%H%M%S_%f')
            if not (self.root/(identifier+SUFFIX)).exists():return identifier
            stamp+=timedelta(microseconds=1)

    def migrate_filenames(self):
        # Keep internal UUIDs so existing saved games and old links still resume.
        for path in self.root.glob('*'+SUFFIX):
            identifier=path.name[:-len(SUFFIX)]
            if not LEGACY_ID.fullmatch(identifier):continue
            try:
                if path.stat().st_size>MAX_BYTES:continue
                record=decode(path.read_bytes())
                if record['id']!=identifier:continue
                destination=self.root/(self.timestamp_id(record['started_at'])+SUFFIX)
                path.rename(destination);self._paths[identifier]=destination
            except (RuleError,OSError,ValueError,OverflowError):continue

    def path(self,identifier):
        if not isinstance(identifier,str) or not ID.fullmatch(identifier):raise RuleError('無效的牌譜編號')
        path=self.root/(identifier+SUFFIX)
        if path.resolve().parent!=self.root:raise RuleError('無效的牌譜路徑')
        if not path.exists() and LEGACY_ID.fullmatch(identifier):
            cached=self._paths.get(identifier)
            if cached and cached.parent==self.root and cached.exists():return cached
            # A moved folder has no sidecar index: rebuild IDs from the archives.
            for candidate in self.root.glob('*'+SUFFIX):
                if not TIMESTAMP.fullmatch(candidate.name[:-len(SUFFIX)]):continue
                try:
                    if candidate.stat().st_size<=MAX_BYTES and decode(candidate.read_bytes())['id']==identifier:
                        self._paths[identifier]=candidate;return candidate
                except (RuleError,OSError):continue
        return path

    def read(self,identifier):
        path=self.path(identifier)
        try:
            if path.stat().st_size>MAX_BYTES:raise RuleError('牌譜檔案過大')
            record=decode(path.read_bytes())
            if record['id']!=identifier:raise RuleError('牌譜編號與檔名不符')
            record['filename']=path.name
            return record
        except FileNotFoundError as exc:raise RuleError('找不到牌譜，可能已被最新三十筆規則清除或移動') from exc

    def catalog(self):
        self.migrate_filenames()
        records=[]
        for path in self.root.glob('*'+SUFFIX):
            if not (ID.fullmatch(path.name[:-len(SUFFIX)]) or TIMESTAMP.fullmatch(path.name[:-len(SUFFIX)])):continue
            try:
                stat=path.stat();key=str(path);stamp=(stat.st_mtime_ns,stat.st_size)
                cached=self._catalog_cache.get(key)
                if cached and cached[0]==stamp:item=cached[1]
                else:
                    if stat.st_size>MAX_BYTES:continue
                    record=decode(path.read_bytes());identifier=record['id'];filename_id=path.name[:-len(SUFFIX)]
                    if identifier!=filename_id and not (TIMESTAMP.fullmatch(filename_id) and LEGACY_ID.fullmatch(identifier)):continue
                    self._paths[identifier]=path;record['filename']=path.name
                    item=summary(record);self._catalog_cache[key]=(stamp,item)
                records.append(item)
            except (RuleError,OSError):continue
        records.sort(key=lambda r:(float(r.get('started_at') or 0),r['filename']),reverse=True)
        return records

    def select_directory(self,value):
        if not isinstance(value,str) or not value.strip():raise RuleError('請輸入完整的牌譜資料夾路徑')
        root=Path(value.strip()).expanduser()
        if not root.is_absolute():raise RuleError('請使用完整的絕對路徑')
        root=root.resolve();root.mkdir(parents=True,exist_ok=True)
        probe=root/('.replay-write-test-'+uuid.uuid4().hex)
        try:probe.write_text('',encoding='utf-8')
        finally:
            if probe.exists():probe.unlink()
        self.settings.parent.mkdir(parents=True,exist_ok=True)
        temporary=self.settings.with_suffix('.tmp')
        temporary.write_text(json.dumps(dict(directory=str(root)),ensure_ascii=False),encoding='utf-8');temporary.replace(self.settings)
        self.root=root;self.last_error=None;self._paths={};self._catalog_cache={};self.migrate_filenames()

    def _save(self,record):
        self.root.mkdir(parents=True,exist_ok=True)
        retention(record)
        record['frame_count']=len(record['frames'])
        path=self._paths.get(record['id'])
        if path is None or path.parent!=self.root:path=self.path(record['id'])
        if not path.exists() and path.name==record['id']+SUFFIX:path=self.root/(self.timestamp_id(record['started_at'])+SUFFIX)
        self._paths[record['id']]=path;record['filename']=path.name
        raw=json.dumps(record,ensure_ascii=False,separators=(',',':')).encode('utf-8')
        if len(raw)>MAX_BYTES or len(record['frames'])>20000:raise RuleError('此局牌譜超過儲存上限')
        temporary=path.with_suffix('.tmp')
        temporary.write_bytes(gzip.compress(raw,compresslevel=1));temporary.replace(path)
        stat=path.stat();self._catalog_cache[str(path)]=((stat.st_mtime_ns,stat.st_size),summary(record))
        # Only managed replay files are candidates; unrelated folder files stay untouched.
        ordinary=[r for r in self.catalog() if not r['permanent'] and r['status']!='recording']
        for old in ordinary[LIMIT:]:
            self.path(old['id']).unlink(missing_ok=True);self.evicted.add(old['id'])

    def capture(self,room,label='盤面更新',actor=None,action=None,disconnected=False):
        game=room['game']
        if room.get('mode')=='puzzle' or not game.started or len(game.players)!=2:return
        identifier=getattr(game,'replay_id',None)
        if identifier in self.evicted and room.get('mode')!='multi' and game.round+1<=20 and not hell_player_victory(room.get('mode'),room.get('difficulty'),game.winner):return
        directory=str(self.root)
        connected=any(not s.closed for s in room['sockets'].values()) if 'sockets' in room else True
        status='finished' if game.winner is not None else 'incomplete' if disconnected or not connected else 'recording'
        if room.get('_replay_version')==game.version and room.get('_replay_directory')==directory and room.get('_replay_status')==status:return
        record=None
        if identifier:
            try:record=self.read(identifier)
            except (RuleError,OSError):pass
        now=time.time()
        if record is None:
            partial=identifier is not None
            identifier=uuid.uuid4().hex;game.replay_id=identifier
            self._paths[identifier]=self.root/(self.timestamp_id(now)+SUFFIX)
            record=dict(format=FORMAT,schema=1,id=identifier,game_version=APP_VERSION,mode=room.get('mode','multi'),
                        difficulty=room.get('difficulty'),started_at=now,updated_at=now,finished_at=None,
                        status='recording',winner=None,players=[p['name'] for p in game.players],partial=partial,frames=[])
        record['updated_at']=now;record['winner']=game.winner
        if game.winner is not None:
            record['status']='finished';record['finished_at']=record['finished_at'] or now
        else:record['status']=status
        states=[clean(game.snapshot(i)) for i in (0,1)]
        # Private engine/deck/RNG data is never part of the public replay API.
        capture_private(self.root/'訓練重播'/(record['id']+JOURNAL_SUFFIX),game,len(record['frames']),actor,clean(action) if action else None)
        record['frames'].append(dict(index=len(record['frames']),at=now,event=label,actor=actor,action=clean(action) if action else None,states=states))
        self._save(record)
        room['_replay_version']=game.version;room['_replay_directory']=directory;room['_replay_status']=status
        self.last_error=None

    def recover_interrupted(self,active=()):
        # A recording left by a previous stopped process is a readable partial replay.
        for item in self.catalog():
            if item['status']=='recording' and item['id'] not in active:
                record=self.read(item['id']);record['status']='incomplete';self._save(record)
