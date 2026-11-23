"""Switch the paused main run to the hoarding opponent and the measured hold table (2026-11-17, user: 「按照你的建議都執行」).
Only launch.json changes:
  --hoard-share S        that share of the versus games gives the opponent network the hoarding habit (rl_duel/hoarder.py);
  --hold-table FILE      <run>/hold_probe/hold_table.json, written by tools/hold_probe.py (missing or empty: no effect);
  --encourage-rules      gains hold_wait (marks nothing while the table is empty);
  XZ_ENGINE_BUILD        the build that knows both (rules unchanged).
The checkpoint, optimiser, EMA, RNG and progress are not touched, so no audited migration is needed; the trainer
records the recipe change in status.json recipe_history by itself.
Usage: switch_hoard1117.py <run> <build dir> <hoard share>   (the run must be paused_by_user with no pending validation)"""
import json, shutil, sys
from pathlib import Path

run = Path(sys.argv[1]).resolve(); build = Path(sys.argv[2]).resolve(); share = float(sys.argv[3])
if not 0 <= share <= 1: raise SystemExit('hoard share must be in [0, 1] (0: no hoarding opponent, only the hold table)')
status = json.loads((run / 'status.json').read_text(encoding='utf-8'))
if status['status'] != 'paused_by_user' or status.get('pending_validation'): raise SystemExit(f"run is {status['status']}, pending {status.get('pending_validation')}")
if not list(build.glob('xz_engine*.pyd')): raise SystemExit('no xz_engine build in ' + str(build))
path = run / 'launch.json'; launch = json.loads(path.read_text(encoding='utf-8')); argv = launch['argv']
backup = run / f"launch-before-hoard1117-u{status['updates']:06d}.json"
if not backup.exists(): shutil.copy2(path, backup)
at = argv.index('--encourage-rules'); rules = [r for r in argv[at + 1].split(',') if r]
before = dict(encourage_rules=argv[at + 1], build=(launch.get('env') or {}).get('XZ_ENGINE_BUILD'),
              hoard_share=argv[argv.index('--hoard-share') + 1] if '--hoard-share' in argv else None,
              hold_table=argv[argv.index('--hold-table') + 1] if '--hold-table' in argv else None)
if 'hold_wait' not in rules: rules.append('hold_wait')
argv[at + 1] = ','.join(rules)
table = run / 'hold_probe' / 'hold_table.json'; table.parent.mkdir(exist_ok=True)
for flag, value in (('--hoard-share', str(share)), ('--hold-table', str(table))):
    if flag == '--hoard-share' and share == 0 and flag not in argv: continue
    if flag in argv: argv[argv.index(flag) + 1] = value
    else: argv += [flag, value]
launch.setdefault('env', {})['XZ_ENGINE_BUILD'] = str(build)
launch['hoard1117_note'] = ('2026-11-17: build_hoard1117 (rules unchanged; hoarding habit for the versus opponent, hold_wait rule fed by the hold table); '
                            + (f'--hoard-share {share} of the versus games; ' if share else 'no hoarding opponent (--hoard-share 0); ')
                            + 'the hold table starts empty and is filled by tools/hold_probe.py')
path.write_text(json.dumps(launch, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(dict(update=status['updates'], backup=str(backup), before=before,
                      after=dict(encourage_rules=argv[at + 1], build=str(build), hoard_share=share, hold_table=str(table))), ensure_ascii=False))
