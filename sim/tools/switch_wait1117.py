"""Switch the paused main run to the club_six_wait encouragement (2026-11-17, user: 「照你的建議執行」).
Only launch.json changes: --encourage-rules gains club_six_wait and XZ_ENGINE_BUILD points at the build that knows the
rule (rules unchanged). The checkpoint, optimiser, EMA, RNG and progress are not touched, so no audited migration is
needed; the trainer records the recipe change in status.json recipe_history by itself.
Usage: switch_wait1117.py <run> <build dir>     (the run must be paused_by_user with no pending validation)"""
import json, shutil, sys
from pathlib import Path

run = Path(sys.argv[1]).resolve(); build = Path(sys.argv[2]).resolve()
status = json.loads((run / 'status.json').read_text(encoding='utf-8'))
if status['status'] != 'paused_by_user' or status.get('pending_validation'): raise SystemExit(f"run is {status['status']}, pending {status.get('pending_validation')}")
if not list(build.glob('xz_engine*.pyd')): raise SystemExit('no xz_engine build in ' + str(build))
path = run / 'launch.json'; launch = json.loads(path.read_text(encoding='utf-8')); argv = launch['argv']
backup = run / f"launch-before-wait1117-u{status['updates']:06d}.json"
if not backup.exists(): shutil.copy2(path, backup)
at = argv.index('--encourage-rules'); rules = [r for r in argv[at + 1].split(',') if r]
if 'club_six' not in rules: raise SystemExit('club_six is not encouraged: the wait rule needs its counterpart')
if 'club_six_wait' not in rules: rules.append('club_six_wait')
before = dict(encourage_rules=argv[at + 1], build=(launch.get('env') or {}).get('XZ_ENGINE_BUILD'))
argv[at + 1] = ','.join(rules); launch.setdefault('env', {})['XZ_ENGINE_BUILD'] = str(build)
path.write_text(json.dumps(launch, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(dict(update=status['updates'], backup=str(backup), before=before, after=dict(encourage_rules=argv[at + 1], build=str(build))), ensure_ascii=False))
