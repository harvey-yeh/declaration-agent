"""Visible-information replay critic. Analysis/feedback never mutates archives or PPO state."""
import copy
import gzip
import hashlib
import json
import math
import re
from pathlib import Path
import threading
import time
import uuid
import numpy as np
from engine import RuleError
from neural_policy import NeuralPolicy
from rl_duel.features import PublicMemory,encode_state,STATE_DIM
from runtime_paths import RESOURCE_ROOT

PROTOCOL='replay-value-v2'
MAX_POINTS=128           # stored feedback examples per game and seat (storage as in v1)
MAX_CHART_POINTS=1200    # the chart evaluates every step up to this many; longer games are sampled evenly
MAX_CACHE_BYTES=512*1024*1024
LOW_AUC=.60              # a quarter of the game whose validation AUC is below this is drawn as "not enough information"
MODEL=RESOURCE_ROOT/'data'/'neural'/'replay-value-v1.npz'      # the policy's own value head (uncalibrated)
MODEL_V2=RESOURCE_ROOT/'data'/'neural'/'replay-value-v2.npz'   # heads fitted to actual outcomes and calibrated
_lock=threading.Lock()
_models={}


def default_model():
    return MODEL_V2 if MODEL_V2.is_file() else MODEL


def digest(record):
    # Filename, retention and download metadata may change when a folder is moved.
    body={k:record.get(k) for k in ('id','game_version','mode','status','winner','frames')}
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def actor_view(frame,seat):
    view=copy.deepcopy(frame['states'][seat])
    if view.get('you')!=seat:raise RuleError('牌譜視角不一致')
    # Use one recorded perspective only. No engine/private journal/opponent perspective/future draws.
    enemy=view['players'][1-seat]
    if not view.get('revealed'):enemy['hand']=None
    return view


def load_model(path):
    path=Path(path)
    if not path.is_file():raise RuleError('尚未安裝牌譜分析模型')
    stamp=(str(path.resolve()),path.stat().st_mtime_ns,path.stat().st_size)
    if stamp not in _models:
        model=NeuralPolicy(path)
        if not model.meta.get('replay_value') or model.meta.get('memory') or model.meta.get('state_dim')!=STATE_DIM:
            raise RuleError('牌譜分析模型格式不相容')
        _models.clear();_models[stamp]=(model,hashlib.sha256(path.read_bytes()).hexdigest())
    return _models[stamp]


def low_quarters(model):
    """Quarters of a game (by step) where the model's validation says its estimate carries little information."""
    quarters=(model.meta.get('validation') or {}).get('by_quarter')
    if not isinstance(quarters,list) or len(quarters)!=4:return [0]  # measured for the v1 head: first quarter AUC 0.55
    return [n for n,q in enumerate(quarters) if isinstance(q,dict) and isinstance(q.get('auc'),(int,float)) and q['auc']<LOW_AUC]


def source_facts(record):
    """Who played and whether the archive was kept because of its result (never a reason to trust an outcome label)."""
    mode=record.get('mode');difficulty=record.get('difficulty')
    seats=['human','ai:'+str(difficulty or 'easy')] if mode=='solo' else ['human','human'] if mode=='multi' else ['unknown','unknown']
    # Player wins against Hell are kept forever while the losses rotate out of the latest 30 archives.
    return dict(mode=mode,difficulty=difficulty,seats=seats,outcome_selected=bool(mode=='solo' and difficulty=='hell' and record.get('winner')==0))


def atomic_write(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:temp.write_bytes(raw);temp.replace(path)
    finally:temp.unlink(missing_ok=True)


def drop_superseded(folder,model_sha):
    """At the quota only: remove chart caches of an older protocol or model (they can never be served again).
    Feedback files, current charts and anything that is not one of our charts stay."""
    owned=re.compile(r'^[0-9a-f]{64}\.json$')
    for path in folder.glob('*.json'):
        if not owned.fullmatch(path.name):continue
        try:cached=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):continue
        if not isinstance(cached,dict) or not str(cached.get('protocol','')).startswith('replay-value-'):continue
        if cached.get('protocol')!=PROTOCOL or (cached.get('model') or {}).get('sha256')!=model_sha:path.unlink(missing_ok=True)


def analyze(record,root,model_path=None):
    """Bounded, serialized CPU analysis; source split keys prevent leakage into evaluation."""
    if record['status']=='recording':raise RuleError('進行中的對局不可分析')
    with _lock:
        model,model_sha=load_model(model_path or default_model())
        try:source_sha=digest(record)
        except (ValueError,TypeError) as exc:raise RuleError('牌譜包含無效數值') from exc
        key=hashlib.sha256((PROTOCOL+source_sha+model_sha).encode()).hexdigest()
        folder=Path(root)/'分析';chart_path=folder/(key+'.json');feedback_path=folder/(key+'.feedback.json.gz')
        if chart_path.exists() and feedback_path.exists():
            try:
                cached=json.loads(chart_path.read_text(encoding='utf-8'))
                if cached.get('protocol')==PROTOCOL and cached.get('source_sha256')==source_sha and cached.get('model',{}).get('sha256')==model_sha:return cached
            except (OSError,ValueError):pass
        # Public imported archives must not create an unbounded offline-feedback store.
        owned=re.compile(r'^[0-9a-f]{64}(?:\.feedback\.json\.gz|\.json)$')
        usage=lambda:sum(p.stat().st_size for p in folder.glob('*') if p.is_file() and owned.fullmatch(p.name))
        used=usage()
        if used>=MAX_CACHE_BYTES:drop_superseded(folder,model_sha);used=usage()
        if used>=MAX_CACHE_BYTES:raise RuleError('分析資料夾已達512MB，請先備份或整理分析檔；原始牌譜不受影響')
        frames=record['frames'];count=len(frames)
        if not 1<=count<=20000:raise RuleError('牌譜步數超過分析上限')
        charted=set(range(count)) if count<=MAX_CHART_POINTS else set(np.linspace(0,count-1,MAX_CHART_POINTS,dtype=int).tolist())
        stored=set(np.linspace(0,count-1,min(MAX_POINTS,count),dtype=int).tolist())
        fitted=model.meta.get('replay_value')==2;low=low_quarters(model)
        memories=[PublicMemory(),PublicMemory()];previous=[None,None];points=[];examples=[]
        winner=record.get('winner')
        finished=record['status']=='finished' and winner in (0,1,'draw')
        started=time.monotonic()
        for index,frame in enumerate(frames):
            if time.monotonic()-started>90:raise RuleError('牌譜分析逾時，請稍後重試')
            vectors=[None,None];views=[None,None]
            for seat in (0,1):
                view=actor_view(frame,seat);memory=memories[seat]
                if previous[seat] is not None and frame.get('actor')==seat and isinstance(frame.get('action'),dict):
                    memory.own_action(previous[seat],frame['action'])
                memory.update(view);previous[seat]=view;views[seat]=view
                if index not in charted:continue
                vector=encode_state(view,memory)
                if vector.shape!=(STATE_DIM,) or not np.isfinite(vector).all():raise RuleError('牌譜盤面含無效數值，無法分析')
                vectors[seat]=vector
            if index not in charted:continue
            if fitted:
                summaries=[model.replay_summary(v) for v in vectors]
                outputs=[model.replay_from_summaries(summaries[seat],summaries[1-seat]) for seat in (0,1)]
                own=[float(o['own']) for o in outputs];both=[o.get('full') for o in outputs];raw=[None,None]
            else:
                raw=[float(model.replay_value(v)) for v in vectors];own=[float(np.clip((r+1)/2,0,1)) for r in raw];both=[None,None]
            if not all(math.isfinite(p) for p in own) or any(b is not None and not math.isfinite(b) for b in both):raise RuleError('分析模型輸出非有限數值')
            estimates=[]
            for seat in (0,1):
                view=views[seat]
                terminal=finished and index==count-1 and view.get('winner')==winner
                outcome=.5 if winner=='draw' else float(winner==seat) if finished else None
                probability=outcome if terminal else own[seat]
                estimate=dict(seat=seat,probability=probability,terminal=terminal)
                if raw[seat] is not None:estimate['value']=raw[seat]
                estimates.append(estimate)
                if finished and view.get('winner') is None and index in stored:
                    examples.append(dict(frame=index,seat=seat,state=vectors[seat].tolist(),outcome=outcome,
                                         estimated_probability=probability,decision_actor=frame.get('actor'),event=frame.get('event','')[:240]))
            point=dict(frame=index,turn=frame['states'][0]['round']+1,event=frame.get('event','')[:240],estimates=estimates,
                       low=min(3,4*index//count) in low)
            if all(b is not None for b in both) and not any(e['terminal'] for e in estimates):
                # One line from both players' own views: the two readings are averaged so the pair sums to 1.
                first=float(np.clip((both[0]+1-both[1])/2,0,1));point['full']=[first,1-first]
            points.append(point)
        swings=[]
        for before,after in zip(points,points[1:]):
            if before['low'] and after['low']:continue
            for seat in (0,1):
                if after['estimates'][seat]['terminal']:continue
                delta=after['estimates'][seat]['probability']-before['estimates'][seat]['probability']
                swings.append(dict(seat=seat,from_frame=before['frame'],to_frame=after['frame'],turn=after['turn'],delta=delta,event=after['event']))
        facts=source_facts(record);rules=model.meta.get('rules_version')
        # Only the few numbers the viewer shows; the model file's full validation record stays in the file.
        measured=model.meta.get('validation') if isinstance(model.meta.get('validation'),dict) else {}
        number=lambda v:round(float(v),4) if isinstance(v,(int,float)) and math.isfinite(v) else None
        pair=lambda item:dict(brier=number(item.get('brier')),auc=number(item.get('auc'))) if isinstance(item,dict) else None
        validation=dict(own=pair(measured.get('own')),full=pair(measured.get('full')),
                        by_quarter=[pair(q) for q in measured['by_quarter']] if isinstance(measured.get('by_quarter'),list) else None) if measured else None
        result=dict(protocol=PROTOCOL,source_sha256=source_sha,frame_count=count,sampled=len(points),complete=len(points)==count,
                    players=record['players'],game_version=record['game_version'],calibrated=bool(fitted and model.meta.get('calibrated')),
                    version_match=None if not rules else rules==record['game_version'],low_quarters=low,both_views=fitted,
                    model=dict(sha256=model_sha,update=model.meta.get('update'),label=Path(model_path or default_model()).stem,rules_version=rules,
                               source_sha256=model.meta.get('source_sha256'),engine_hashes=model.meta.get('engine_hashes'),validation=validation),
                    note='各玩家的線只讀該玩家當時可見的資訊，兩條線可能不相加為100%；變化不等於該步造成輸贏。'
                         +('估計以模型自我對戰的實際勝負擬合並校準，代表「之後由模型續打」的勝率；對真人續打的勝負沒有驗證過。'
                           if fitted and model.meta.get('calibrated') else '數值未校準，只是局勢分數，不是勝率。'),
                    points=points,swings=sorted(swings,key=lambda x:abs(x['delta']),reverse=True)[:12],
                    feedback=dict(saved=True,examples=len(examples),eligible=finished,automatic_training=False,outcome_selected=facts['outcome_selected'],
                                  use='離線價值校準／概念題候選；依整局來源分組，估計值不可當成PPO勝負獎勵'))
        feedback=dict(protocol=PROTOCOL,source_sha256=source_sha,split_group=source_sha,source=facts,
                      model_sha256=model_sha,game_version=record['game_version'],status=record['status'],winner=winner,
                      eligible=finished,automatic_training=False,requires_review=True,examples=examples)
        feedback_bytes=gzip.compress(json.dumps(feedback,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode(),mtime=0)
        chart_bytes=json.dumps(result,ensure_ascii=False,allow_nan=False).encode()
        if used+len(feedback_bytes)+len(chart_bytes)>MAX_CACHE_BYTES:raise RuleError('分析空間不足，請先備份或整理分析檔；原始牌譜不受影響')
        atomic_write(feedback_path,feedback_bytes)
        atomic_write(chart_path,chart_bytes)
        return result


def feedback_rows(path,include_outcome_selected=False):
    """Offline reader: returns only outcome-labelled visible states, never alleged PPO samples.
    Archives kept because of their result (player wins against Hell) are skipped unless asked for: every one of
    them has the same winner, so they cannot teach or validate a value estimate."""
    with gzip.open(path,'rt',encoding='utf-8') as stream:payload=json.load(stream)
    if payload.get('protocol') not in ('replay-value-v1',PROTOCOL) or not payload.get('eligible'):return
    source=payload.get('source') or {}
    if source.get('outcome_selected') and not include_outcome_selected:return
    for row in payload['examples']:
        state=np.asarray(row['state'],np.float32)
        if state.shape!=(STATE_DIM,) or not np.isfinite(state).all() or row.get('outcome') not in (0,.5,1):
            raise ValueError('Invalid replay feedback')
        kinds=source.get('seats') or ['unknown','unknown']
        yield dict(row,source_sha256=payload['source_sha256'],split_group=payload['split_group'],game_version=payload['game_version'],
                   mode=source.get('mode'),seat_kind=kinds[row['seat']],outcome_selected=bool(source.get('outcome_selected')))
