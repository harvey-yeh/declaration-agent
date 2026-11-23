"""Verified actor-perspective demonstrations and reverse human-win curricula."""
import copy
from collections import deque
import gzip
import hashlib
import json
from pathlib import Path
import random
import numpy as np
from replay_journal import replay_frames,engine_state,restore_state,JOURNAL_SUFFIX
from .actions import groups,prompt_options,cost_options,strip_meta
from .features import PublicMemory,encode_state,action_vector,cards_in,label_card,STATE_DIM,ACTION_DIM
from .checkpoint import engine_hashes,write_json


def feature_hashes():
    root=Path(__file__).resolve().parent
    return {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in ('features.py','actions.py','environment.py')}


def memory_state(memory):
    return dict(seen=memory.seen,history=[a.tolist() for a in memory.history],version=memory.version,
                previous=None if memory.previous is None else memory.previous.tolist(),fusion_materials=memory.fusion_materials,
                pending_fusion=memory.pending_fusion,previous_front=list(memory.previous_front))


def restore_memory(state):
    memory=PublicMemory()
    for key in ('seen','version','fusion_materials','pending_fusion'):setattr(memory,key,copy.deepcopy(state[key]))
    memory.history=deque((np.asarray(a,dtype=np.float32) for a in state['history']),maxlen=12)
    memory.previous=None if state['previous'] is None else np.asarray(state['previous'],dtype=np.float32)
    memory.previous_front=set(state['previous_front']);return memory


def observation_row(view,memory,options,context,choice):
    return dict(state=encode_state(view,memory,context),actions=np.stack([action_vector(view,a) for a in options]),choice=choice)


def _matches(plan,action):
    for key,value in action.items():
        if key in ('prompt','cost','expected') or value is None:continue
        if key in ('target_player','target_zone') and action.get('target'):continue
        if key=='name' and plan.get('_guess_codes'):
            if value not in plan['_guess_codes']:return False
            continue
        if key=='blind' and plan.get('_guess_random'):continue
        if key=='materials':
            if set(plan.get(key,[]))!=set(value):return False
        elif plan.get(key)!=value:return False
    return True


def compile_action(game,actor,action,memory):
    """Compile one legal submitted action into the exact hierarchy used by PPO."""
    view=game.snapshot(actor);view['known_materials']=copy.deepcopy(memory.fusion_materials);rows=[]
    if action['type']=='choose':
        prompt=game.prompt
        if not prompt or prompt['actor']!=actor:raise ValueError('Prompt owner mismatch')
        indices=sorted(n for n,o in enumerate(prompt['options']) if o['value'] in action.get('values',[]))
        selected=[];known=cards_in(view)
        for index in indices+[None]:
            options=prompt_options(prompt,selected);wanted='confirm_prompt' if index is None else 'pick_prompt'
            choice=next(n for n,o in enumerate(options) if o['type']==wanted and (index is None or o['_index']==index))
            context=dict(phase='prompt',selected_codes=[(known.get(prompt['options'][n]['value']) or label_card(prompt['options'][n]['label'])).get('base') for n in selected])
            rows.append(observation_row(view,memory,options,context,choice))
            if index is not None:selected.append(index)
        return rows
    action=copy.deepcopy(action)
    if action.get('type')=='play' and action.get('card'):
        base=game.base(action['card'])
        if base in ('H5','D5'):action.setdefault('mode','spear')
        if base in ('S3','C3'):action.setdefault('mode','fusion')
        if base=='DQ' and action.get('target') and not action.get('sacrifice'):action['sacrifice']=action.pop('target')
    roots=groups(game,actor)
    root_index=next(n for n,r in enumerate(roots) if r['type']==action['type'] and r.get('card')==action.get('card'))
    group=roots[root_index];rows.append(observation_row(view,memory,roots,dict(phase='root'),root_index))
    plans=group['_plans'];plan_index=next(n for n,p in enumerate(plans) if _matches(p,action))
    if len(plans)>1:rows.append(observation_row(view,memory,plans,dict(phase='plan',action=strip_meta(group)),plan_index))
    plan=plans[plan_index]
    if plan.get('_guess_codes'):
        base={k:v for k,v in plan.items() if k not in ('_guess_codes','_guess_random')}
        options=[dict(base,name=code) for code in plan['_guess_codes']]
        if plan.get('_guess_random'):options.append(dict(base,blind=True))
        index=next(n for n,p in enumerate(options) if _matches(p,action))
        rows.append(observation_row(view,memory,options,dict(phase='plan',action=plan),index));plan=options[index]
    selected=[];pool=game.players[actor]['hand'];known=cards_in(view)
    for uid in sorted(action.get('cost',[]),key=pool.index):
        options=cost_options(game,actor,plan,selected);index=next(n for n,p in enumerate(options) if p['value']==uid)
        rows.append(observation_row(view,memory,options,dict(phase='cost',action=plan,selected_codes=[known[u]['base'] for u in selected]),index));selected.append(uid)
    if len(selected)!=plan.get('_cost_count',0):raise ValueError('Human cost differs from legal action cost')
    return rows


def extract_game(record,journal=None):
    # Buffer all output until the whole replay passes: prefixes of invalid old
    # rule games are not mislabeled as current-rule winning demonstrations.
    memories=[PublicMemory(),PublicMemory()];demonstrations=[];values=[];positions=[]
    winner=record['winner'];humans={0,1} if record['mode']=='multi' else {0};learners=humans&{winner}
    for event in replay_frames(record,journal):
        game=event['game'];before=event['before'];actor=event['actor'];action=event['action']
        if before is not None:
            if action and actor in learners:
                try:rows=compile_action(before,actor,action,memories[actor])
                except Exception as exc:raise ValueError(f'Uncompilable human action at frame {event["index"]}: {action!r}; {type(exc).__name__}: {exc}') from exc
                for row in rows:row.update(frame=event['index'],actor=actor,kind=action['type'])
                demonstrations.extend(rows)
            if event['timed']:
                for seat in learners:
                    if before.operation or before.prompt or not before.stack or before.stack[-1].get('immediate'):continue
                    options=groups(before,seat)
                    if any(o['type']=='play' for o in options):
                        row=compile_action(before,seat,dict(type='pass'),memories[seat])[0]
                        row.update(frame=event['index'],actor=seat,kind='pass');demonstrations.append(row)
            if action and actor in (0,1):memories[actor].own_action(before.snapshot(actor),action)
        for seat in (0,1):memories[seat].update(game.snapshot(seat))
        if game.winner is None:
            for seat in (0,1):
                view=game.snapshot(seat);view['known_materials']=memories[seat].fusion_materials
                context=dict(phase='prompt' if game.prompt and game.prompt['actor']==seat else 'root')
                values.append(dict(state=encode_state(view,memories[seat],context),value_target=1. if winner==seat else -1.,actor=seat,frame=event['index']))
            if game.turn in learners and not(game.stack or game.prompt or game.operation):
                positions.append(dict(frame=event['index'],human=game.turn,world=engine_state(game),memories=[memory_state(m) for m in memories]))
    if game.winner!=winner:raise ValueError('Recorded winner differs from verified engine winner')
    for position in positions:
        position['remaining_actions']=len({r['frame'] for r in demonstrations if r['actor']==position['human'] and r['frame']>position['frame'] and r['kind']!='pass'})
    return demonstrations,values,positions


def save_rows(path,rows,value=False):
    with Path(path).open('wb') as handle:
        if value:np.savez_compressed(handle,state=np.stack([r['state'] for r in rows]),value_target=[r['value_target'] for r in rows])
        else:
            offsets=np.cumsum([0]+[len(r['actions']) for r in rows])
            np.savez_compressed(handle,state=np.stack([r['state'] for r in rows]),actions=np.concatenate([r['actions'] for r in rows]),offsets=offsets,choice=[r['choice'] for r in rows])


def prepare_dataset(directory,output):
    directory=Path(directory).resolve();output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    buckets={name:[] for name in ('bc_train','bc_validation','value_train','value_validation')};positions=[];accepted=[];rejected=[]
    for path in sorted(directory.glob('*.xuanwar.json.gz')):
        raw=path.read_bytes();record=json.loads(gzip.decompress(raw));digest=hashlib.sha256(raw).hexdigest()
        if record['status']!='finished' or not(record['mode']=='multi' or record['mode']=='solo' and record.get('difficulty')=='hell' and record['winner']==0):continue
        private=directory/'訓練重播'/(record['id']+JOURNAL_SUFFIX)
        journal=json.loads(gzip.decompress(private.read_bytes())) if private.exists() else None
        try:bc,value,seeds=extract_game(record,journal)
        except Exception as exc:
            rejected.append(dict(source=digest,error=type(exc).__name__+': '+str(exc)));continue
        split='validation' if int(digest[:8],16)%5==0 else 'train'
        if not bc:rejected.append(dict(source=digest,error='No compilable winning human actions'));continue
        buckets['bc_'+split].extend(bc)
        # Bound temporal correlation and balance winning/losing perspectives.
        for seat in (0,1):
            actor_rows=[r for r in value if r['actor']==seat];stride=max(1,len(actor_rows)//128)
            buckets['value_'+split].extend(actor_rows[::stride][:128])
        if split=='train':
            for seed in seeds:
                seed['source']=digest
                remaining=seed['remaining_actions'];seed['stage']=0 if remaining<=5 else 1 if remaining<=15 else 2
            positions.extend(seeds)
        accepted.append(dict(source=digest,version=record['game_version'],split=split,bc=len(bc),passes=sum(r['kind']=='pass' for r in bc),positions=len(seeds)))
    write_json(output/'rejections.json',rejected)
    if not buckets['bc_train'] or not positions:raise ValueError('No verified training demonstrations or midgame starts; see rejections.json')
    for name,rows in buckets.items():
        if rows:save_rows(output/(name+'.npz'),rows,name.startswith('value'))
    save_positions=output/'positions.json.gz';save_positions.write_bytes(gzip.compress(json.dumps(positions,ensure_ascii=False).encode()))
    manifest=dict(schema=1,state_dim=STATE_DIM,action_dim=ACTION_DIM,engine_hashes=engine_hashes(),feature_hashes=feature_hashes(),accepted=accepted,rejected=rejected,
                  counts={k:len(v) for k,v in buckets.items()},positions=len(positions),stage_counts={str(k):sum(s['stage']==k for s in positions) for k in (0,1,2)},
                  source_names_exported=False,validation_is_by_source_game=True,
                  files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in output.iterdir() if p.is_file()})
    write_json(output/'manifest.json',manifest);return manifest


class HumanDataset:
    def __init__(self,path):
        self.path=Path(path).resolve();self.manifest=json.loads((self.path/'manifest.json').read_text(encoding='utf-8'))
        if self.manifest['engine_hashes']!=engine_hashes() or self.manifest['state_dim']!=STATE_DIM or self.manifest['action_dim']!=ACTION_DIM:raise ValueError('Human dataset rules/features changed')
        if self.manifest.get('feature_hashes') and self.manifest['feature_hashes']!=feature_hashes():raise ValueError('Human dataset feature encoding changed')
        for name,digest in self.manifest['files'].items():
            target=(self.path/name).resolve();target.relative_to(self.path)
            if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:raise ValueError('Human dataset checksum mismatch')
        self.positions=json.loads(gzip.decompress((self.path/'positions.json.gz').read_bytes()))
        self.bc=self.rows('bc_train');self.value=self.rows('value_train',True)
    def rows(self,name,value=False):
        path=self.path/(name+'.npz')
        if not path.exists():return []
        with np.load(path,allow_pickle=False) as data:
            if value:return [dict(state=state,value_target=float(target)) for state,target in zip(data['state'],data['value_target'])]
            return [dict(state=state,actions=data['actions'][data['offsets'][n]:data['offsets'][n+1]],choice=int(data['choice'][n])) for n,state in enumerate(data['state'])]
    def choose_start(self,rng,stage):
        pool=[p for p in self.positions if p['stage']==stage] or [p for p in self.positions if p['stage']<=stage]
        if not pool:raise ValueError('No verified starts at requested reverse curriculum stage')
        source=rng.choice(sorted({p['source'] for p in pool}))
        return rng.choice([p for p in pool if p['source']==source])


def midgame(position,seed,seat):
    game=restore_state(position['world']);human=position['human'];memories=[restore_memory(m) for m in position['memories']]
    # Preserve controller/owner references in persistent effects. Standard-opening
    # validation still swaps seats; archival branches keep their original seat.
    if human!=seat:raise ValueError('A human branch must preserve its original seat')
    # Human future draw order is never reused as an oracle in fresh PPO games.
    rng=random.Random(seed)
    for person in game.players:rng.shuffle(person['deck'])
    game.rng=random.Random(seed^0x48C0FFEE)
    return game,memories
