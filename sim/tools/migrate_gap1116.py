"""Audited continuation for the 2026-11-16 human/model gap changes (user-approved): the main run keeps its model, Adam,
EMA, random streams, HP stage and validation records; only the training setup changes:

* the club-six encouragement is recommended at the opponent's attack declaration only (new C++ build, src/advice.cpp);
* 5% of the games start from human "pre-kill" positions (pool-v7-prekill, stage <= 2) with the learner on both seats;
* versus games may draw their opponent from a league folder of exploiter snapshots (empty until the exploiter passes its gate).

Run while the trainer is paused (status paused_by_user, no request files). Usage:
  python -X utf8 tools/migrate_gap1116.py --pool <pool dir> --league <dir> --build <build dir> [--share .05 --stage 2 --league-share .3]
Records and backups go to <run>/training-migrations/gap1116-<time>/."""
import argparse, copy, hashlib, json, os, shutil, sys, time
from pathlib import Path
SIM = Path(__file__).resolve().parents[1]; PROTO = SIM.parent / 'prototype'
sys.path[:0] = [str(SIM / 'tools'), str(SIM), str(PROTO)]


def main():
    p = argparse.ArgumentParser(); p.add_argument('--pool', type=Path, required=True); p.add_argument('--league', type=Path, required=True)
    p.add_argument('--build', type=Path, required=True); p.add_argument('--share', type=float, default=.05); p.add_argument('--stage', type=int, default=2)
    p.add_argument('--league-share', type=float, default=.3); p.add_argument('--opponent', default='self'); a = p.parse_args()
    run = Path(json.loads((PROTO / 'ai_lab/reporting/focus.json').read_text(encoding='utf-8'))['run'])
    launch = json.loads((run / 'launch.json').read_text(encoding='utf-8'))
    rules_dir = json.loads((run / 'status.json').read_text(encoding='utf-8'))['rules']['directory']
    os.environ['XUANZHAN_RULES_DIR'] = rules_dir; sys.path[:0] = [rules_dir, str(a.build)]
    import torch
    from migrate_rules1120 import digest, sha
    from human_course import HumanCourse, PROTOCOL
    from rl_duel.guardian import busy
    from rl_duel.locking import RunLock
    from rl_duel.checkpoint import learner_hashes

    def prints():
        c = torch.load(run / 'latest.pt', map_location='cpu', weights_only=True); e = torch.load(run / 'ema.pt', map_location='cpu', weights_only=True)
        return dict(policy=digest(c['model']), adam=digest(c['optimizer']), torch_rng=digest(c['torch_rng']), cuda_rng=digest(c['cuda_rng']),
                    python_rng=digest(c['python_rng']), ema=digest(e['model']))

    with RunLock(run.parent / f'{run.name}.lock'):
        if busy(run / 'guardian/runner.lock'): raise RuntimeError('Wait for the paused fault watcher to exit')
        if any((run / n).exists() for n in ('pause.request', 'stop.request')): raise RuntimeError('A request file is still present')
        status = json.loads((run / 'status.json').read_text(encoding='utf-8'))
        if status['status'] != 'paused_by_user': raise RuntimeError('Expected a clean user pause, found ' + status['status'])
        if status.get('pending_validation'): raise RuntimeError('A formal evaluation is pending; let it finish first')
        if not (a.build / 'xz_engine.cp310-win_amd64.pyd').exists(): raise RuntimeError('Build folder has no xz_engine')
        course = HumanCourse(a.pool, a.share, a.stage, run / 'human-learning')  # loads the pool under the run's rules; refuses a mismatch
        payload = torch.load(run / 'latest.pt', map_location='cpu', weights_only=True); progress = payload['progress']
        if progress['updates'] != status['updates']: raise RuntimeError('Checkpoint/status mismatch')
        before = prints(); previous = copy.deepcopy(progress.get('human_learning') or {})
        folder = run / 'training-migrations' / f'gap1116-{time.time_ns()}'; folder.mkdir(parents=True)
        files = {n: sha(run / n) for n in ('latest.pt', 'ema.pt', 'status.json', 'launch.json') if (run / n).exists()}
        for n in files: shutil.copy2(run / n, folder / n)
        (folder / 'progress.before.json').write_text(json.dumps(progress, ensure_ascii=False, default=str), encoding='utf-8')
        history = previous.get('dataset_history', [])
        if previous:
            history = history + [dict(pool=previous.get('pool'), pool_sha256=previous.get('pool_sha256'), share=previous.get('share'), stage=previous.get('stage'),
                                      opponent=previous.get('opponent'), start_update=previous.get('dataset_start_update', previous.get('start_update')), end_update=progress['updates'],
                                      games=previous.get('actual_midgame_games', 0) - previous.get('dataset_initial_games', 0),
                                      rows=previous.get('actual_midgame_rows', 0) - previous.get('dataset_initial_rows', 0))]
        manifest = course.pool.manifest
        learning = dict(previous, protocol=PROTOCOL, scope='main', pool=str(course.path), pool_sha256=course.sha256, share=a.share, stage=a.stage,
                        opponent_mode=a.opponent, opponent='learner_on_both_seats' if a.opponent == 'self' else a.opponent,
                        start_update=previous.get('start_update', progress['updates']), dataset_start_update=progress['updates'], dataset_history=history,
                        source_counts={s: sum(x['split'] == s for x in manifest['sources']) for s in ('train', 'validation')}, positions=len(course.pool.positions),
                        selection=manifest.get('selection'), actual_midgame_games=previous.get('actual_midgame_games', 0),
                        actual_midgame_rows=previous.get('actual_midgame_rows', 0), updates_with_midgames=previous.get('updates_with_midgames', 0),
                        dataset_initial_games=previous.get('actual_midgame_games', 0), dataset_initial_rows=previous.get('actual_midgame_rows', 0),
                        forced_human_actions=0, imitation_weight=0., source_game_split=True, hidden_sampling=manifest['sampling_protocol'],
                        formal_starts='standard_only', no_automatic_stage_promotion=True)
        learning.pop('last_batch', None)
        progress['human_learning'] = learning
        migration = dict(at=time.time(), kind='gap1116', update=progress['updates'], reason='User approved the 2026-11-16 human/model gap plan',
                         pool_sha256=course.sha256, share=a.share, stage=a.stage, opponent=a.opponent, league=str(a.league), league_share=a.league_share,
                         build=str(a.build), previous_human_learning=previous, preserved=before, files=files,
                         note='Start states, the club-six encouragement condition and the opponent pool changed. No imitation, forced actions or acceptance changes.')
        progress.setdefault('training_migrations', []).append(migration)
        payload['learner_hashes'] = learner_hashes(); temporary = run / 'latest.gap1116.tmp'; torch.save(payload, temporary); os.replace(temporary, run / 'latest.pt')
        after = prints()
        if after != before: raise AssertionError('Policy/Adam/EMA/RNG changed')
        if sha(run / 'ema.pt') != files['ema.pt']: raise AssertionError('EMA bytes changed')
        # launch.json: the same arguments with the new course, league and build
        shutil.copy2(run / 'launch.json', run / f'launch-before-gap1116-u{progress["updates"]:06d}.json')
        argv = list(launch['argv'])
        def put(flag, value):
            if flag in argv: argv[argv.index(flag) + 1] = str(value)
            else: argv.extend([flag, str(value)])
        put('--human-share', a.share); put('--human-pool', a.pool.resolve()); put('--human-stage', a.stage); put('--human-opponent', a.opponent)
        a.league.mkdir(parents=True, exist_ok=True); put('--league', a.league.resolve()); put('--league-share', a.league_share)
        launch['argv'] = argv; launch.setdefault('env', {})['XZ_ENGINE_BUILD'] = str(a.build.resolve())
        launch['gap1116_note'] = ('2026-11-16: build_gap1116 (club_six recommended at the attack declaration only); human pre-kill starts '
                                  f'{a.share:.0%} (stage <= {a.stage}, learner on both seats); league folder for exploiter snapshots (share {a.league_share}, empty at first)')
        (run / 'launch.json').write_text(json.dumps(launch, ensure_ascii=False, indent=2), encoding='utf-8')
        record = dict(migration, folder=str(folder), fingerprints_after=after, launch_argv=argv)
        (folder / 'migration.json').write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
        print(json.dumps(dict(update=progress['updates'], folder=str(folder), preserved=after == before, pool=str(course.path), positions=len(course.pool.positions)), ensure_ascii=False))


if __name__ == '__main__': main()
