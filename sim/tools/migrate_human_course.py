"""Audited curriculum-only continuation; never resets a model or acceptance gate."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import time
SIM=Path(__file__).resolve().parents[1];PROTO=SIM.parent/'prototype'
sys.path[:0]=[str(SIM/'tools'),str(SIM),str(PROTO)]
import torch
from migrate_rules1120 import fingerprints,sha,arguments
from human_course import HumanCourse,PROTOCOL
from rl_duel.guardian import read,write,busy
from rl_duel.locking import RunLock
from rl_duel.checkpoint import learner_hashes


def learning_state(previous,course,share,stage,update,source_counts):
    previous=copy.deepcopy(previous or {})
    history=previous.get('dataset_history',[])
    if previous:
        history=history+[dict(pool=previous['pool'],pool_sha256=previous['pool_sha256'],
            source_counts=previous.get('source_counts'),positions=previous.get('positions'),
            start_update=previous.get('dataset_start_update',previous['start_update']),end_update=update,
            games=previous.get('actual_midgame_games',0)-previous.get('dataset_initial_games',0),
            rows=previous.get('actual_midgame_rows',0)-previous.get('dataset_initial_rows',0))]
    return dict(previous,protocol=PROTOCOL,scope='main',pool=str(course.path),pool_sha256=course.sha256,share=share,stage=stage,
        start_update=previous.get('start_update',update),dataset_start_update=update,dataset_history=history,
        source_counts=source_counts,positions=len(course.pool.positions),
        actual_midgame_games=previous.get('actual_midgame_games',0),actual_midgame_rows=previous.get('actual_midgame_rows',0),
        updates_with_midgames=previous.get('updates_with_midgames',0),
        dataset_initial_games=previous.get('actual_midgame_games',0),dataset_initial_rows=previous.get('actual_midgame_rows',0),
        forced_human_actions=0,imitation_weight=0.,source_game_split=True,hidden_sampling=course.pool.manifest['sampling_protocol'],
        formal_starts='standard_only',opponent='frozen_cpp_hell_0.5s_virtual',no_automatic_stage_promotion=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pool',type=Path,required=True);parser.add_argument('--verification',type=Path,required=True)
    parser.add_argument('--share',type=float,default=.05);parser.add_argument('--stage',type=int,default=0)
    parser.add_argument('--request',type=Path,default=PROTO/'ai_lab/human/current-rules-20261112/transition-request.json')
    parser.add_argument('--replace-course',action='store_true');a=parser.parse_args()
    run=Path(read(PROTO/'ai_lab/reporting/focus.json')['run']);request=read(a.request)
    with RunLock(run.parent/f'{run.name}.lock'):
        if busy(run/'guardian/runner.lock'):raise RuntimeError('Wait for the paused fault watcher to exit')
        if any((run/n).exists() for n in ('pause.request','stop.request')):raise RuntimeError('User stop wins')
        status=read(run/'status.json')
        if status['status']!='paused_by_user' or request['run']!=str(run) or request['before_status']['status']!='training':
            raise RuntimeError('Expected the authorized checkpoint-boundary pause')
        course=HumanCourse(a.pool,a.share,a.stage,run/'human-learning');verified=read(a.verification)
        if not verified.get('passed') or verified['pool_sha256']!=course.sha256 or not verified['fresh_games'] or not verified['fresh_rows']:
            raise RuntimeError('Fresh-course verification is required')
        payload=torch.load(run/'latest.pt',map_location='cpu',weights_only=True);p=payload['progress']
        if p['updates']!=status['updates']:raise RuntimeError('Checkpoint/status mismatch')
        previous=p.get('human_learning') or {}
        if previous.get('protocol')==PROTOCOL:
            if not a.replace_course:raise RuntimeError('Course already migrated; explicit replacement required')
            if previous['pool_sha256']==course.sha256:raise RuntimeError('This dataset is already active')
            manifest=course.pool.manifest
            if manifest.get('previous_pool_sha256')!=previous['pool_sha256']:raise RuntimeError('Dataset lineage mismatch')
            old_pool=read(Path(previous['pool'])/'manifest.json')
            current_roles={s['source']:s['split'] for s in manifest['sources']}
            if any(current_roles.get(s['source'])!=s['split'] for s in old_pool['sources']):raise RuntimeError('Source partition changed')
            if a.share!=previous['share'] or a.stage!=previous['stage']:raise RuntimeError('Dataset replacement cannot also change share/stage')
        elif previous:raise RuntimeError('Unknown prior human learning protocol')
        before=fingerprints(run);old=copy.deepcopy(p['recipe'])
        folder=run/'training-migrations'/f'human-course-{time.time_ns()}';folder.mkdir(parents=True)
        files={n:sha(run/n) for n in ('latest.pt','critic.pt','ema.pt','status.json','launch.json','preflight.json')}
        for n in files:shutil.copy2(run/n,folder/n)
        write(folder/'progress.before.json',p)
        recipe=dict(old,human_pool=str(course.path),human_share=a.share,human_stage=a.stage)
        source_counts={split:sum(s['split']==split for s in course.pool.manifest['sources']) for split in ('train','validation')}
        learning=learning_state(previous,course,a.share,a.stage,p['updates'],source_counts)
        p['recipe']=recipe;p['human_learning']=learning
        p.setdefault('recipe_history',[]).append(dict(update=p['updates'],at=time.strftime('%Y-%m-%d %H:%M:%S'),previous=old,recipe=recipe))
        if status.get('pending_validation'):
            p['evaluation_resume']=status['pending_validation']['worker_directory']
        migration=dict(at=time.time(),protocol=PROTOCOL,update=p['updates'],reason='User requested new human replay strategies in training',
            old_recipe=old,new_recipe=recipe,pool_sha256=course.sha256,verification=str(a.verification.resolve()),previous_human_learning=previous,
            preserved=before,files=files,target_sha256=sha(PROTO/'ai_lab/target.json'),pending=status.get('pending_validation'),
            note='Only start-state curriculum changed. No imitation, old PPO rows, forced human actions or acceptance changes.')
        p.setdefault('training_migrations',[]).append(migration)
        payload['learner_hashes']=learner_hashes();temporary=run/'latest.human-migration.tmp';torch.save(payload,temporary);os.replace(temporary,run/'latest.pt')
        if fingerprints(run)!=before:raise AssertionError('Policy/Adam/critic/EMA/RNG changed')
        for n in ('critic.pt','ema.pt'):
            if sha(run/n)!=files[n]:raise AssertionError('Auxiliary checkpoint bytes changed')
        launch=read(run/'launch.json');launch['argv']=arguments(run.name,recipe);write(run/'launch.json',launch)
        status.update(status='paused_for_human_course_migration',recipe=recipe,human_learning=learning,updated=time.strftime('%Y-%m-%d %H:%M:%S'))
        write(run/'status.json',status)
        proof=dict(migration,passed=True,after=fingerprints(run),source_counts=source_counts)
        write(folder/'preservation.json',proof);write(run/'human-course-migration.json',proof)
        print(json.dumps(dict(passed=True,update=p['updates'],hp=p['current_hp'],pool=str(course.path),share=a.share,source_counts=source_counts)))


if __name__=='__main__':main()
