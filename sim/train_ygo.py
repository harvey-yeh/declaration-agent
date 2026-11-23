"""ygo-agent style training for 宣戰: launcher. The trainer is ygo_trainer.py (its docstring has the method).

This file stays light on purpose (2026-11-07): spawned old-Hell workers re-import the main script as __mp_main__,
so with the trainer's imports here every worker loaded CUDA torch and the C++ engine it never uses. A worker started
with another interpreter (--worker-python, e.g. the CPU-only .rl-venv) inherits the trainer's sys.path; it is pointed
back at that interpreter's own site-packages before anything imports torch.

Run with <repo>\\prototype\\.rl-cuda-venv:  python -X utf8 train_ygo.py --name ygo03 ...
The previous single-file trainer is kept in runs/ygo03/code-backup-20261107/train_ygo.py."""
import sys

if __name__=='__mp_main__':
    import site
    own=site.getsitepackages()
    sys.path[:]=own+[p for p in sys.path if p not in own and 'site-packages' not in p.replace('\\','/').lower()]


def __getattr__(name):  # `import train_ygo as ty; ty.infer_batch(...)` (tools/bench_net.py) still works
    import ygo_trainer
    return getattr(ygo_trainer,name)


if __name__=='__main__':
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from ygo_trainer import main
    main()
