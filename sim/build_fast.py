"""Incremental development build of the sim extensions (2026-11-07), for the old-Hell port's many iterations.

setup.py (build.ps1) recompiles every source with whole-program optimisation on each change; this compiles only the
.cpp files that changed (all of them when a header changed), in parallel, without /GL, and links into an output
folder (default build_next, so the copy loaded by a running trainer in build/ is never touched).
Release builds for training still go through build.ps1 / setup.py.
Usage: python build_fast.py [out_dir] [--clean]"""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys

SIM = Path(__file__).resolve().parent; SRC = SIM / 'src'
VCVARS = r'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat'
VENV = SIM.parent / 'prototype' / '.rl-cuda-venv'
ENGINE = ['value', 'cards', 'engine', 'engine_play', 'engine_turn', 'controls', 'decision', 'advice', 'runner', 'state']
EXTENSIONS = {'xz_engine': ['bind_engine'] + ENGINE + [n for n in ('hell_bot', 'hell_assess', 'hell_search') if (SRC / f'{n}.cpp').exists()],
              'xz_random_test': ['bind_random_test']}
FLAGS = ['/c', '/nologo', '/O2', '/W3', '/DNDEBUG', '/MD', '/EHsc', '/bigobj', '/std:c++17', '/utf-8', '/openmp', '/Zc:__cplusplus']


def msvc_environment(cache):
    if cache.exists():return json.loads(cache.read_text(encoding='utf-8'))
    out = subprocess.run(f'cmd /c ""{VCVARS}" >nul && set"', capture_output=True, shell=True, text=True, encoding='mbcs', errors='replace').stdout
    env = dict(line.split('=', 1) for line in out.splitlines() if '=' in line)
    cache.write_text(json.dumps(env), encoding='utf-8'); return env


def python_paths():
    import sysconfig
    base = Path(sys.base_prefix)
    pybind = VENV / 'Lib' / 'site-packages' / 'pybind11' / 'include'
    return [str(SRC), str(pybind), str(base / 'include')], [str(base / 'libs')]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    out = SIM / (args[0] if args else 'build_next'); temp = SIM / 'build' / 'temp_fast'
    out.mkdir(parents=True, exist_ok=True); temp.mkdir(parents=True, exist_ok=True)
    if '--clean' in sys.argv:
        for obj in temp.glob('*.obj'):obj.unlink()
    env = msvc_environment(temp / 'msvc_env.json'); includes, libs = python_paths()
    import shutil  # CreateProcess searches this process's PATH, not env's: resolve the MSVC tools from env
    search = env.get('Path') or env.get('PATH'); cl = shutil.which('cl.exe', path=search); link = shutil.which('link.exe', path=search)
    if not cl or not link:sys.exit('cl.exe / link.exe not found in the vcvars64 environment')
    headers = max((p.stat().st_mtime for p in list(SRC.glob('*.hpp')) + list(SRC.glob('*.inc'))), default=0)
    def compile_one(name):
        source = SRC / f'{name}.cpp'; obj = temp / f'{name}.obj'
        if obj.exists() and obj.stat().st_mtime > max(source.stat().st_mtime, headers):return name, None
        command = [cl, *FLAGS, *[f'-I{p}' for p in includes], f'/Tp{source}', f'/Fo{obj}']
        result = subprocess.run(command, env=env, capture_output=True, text=True, encoding='mbcs', errors='replace')
        if result.returncode:return name, result.stdout + result.stderr
        return name, ''
    names = sorted({n for sources in EXTENSIONS.values() for n in sources})
    failed = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
        for name, error in pool.map(compile_one, names):
            if error:print(f'--- {name}.cpp failed:\n{error[-6000:]}');failed = True
            elif error == '':print(f'compiled {name}.cpp')
    if failed:sys.exit(1)
    for module, sources in EXTENSIONS.items():
        target = out / f'{module}.cp310-win_amd64.pyd'
        objects = [temp / f'{n}.obj' for n in sources]
        if target.exists() and target.stat().st_mtime > max(o.stat().st_mtime for o in objects):continue
        command = [link, '/nologo', '/INCREMENTAL:NO', '/DLL', '/MANIFEST:EMBED,ID=2', '/MANIFESTUAC:NO',
                   *[f'/LIBPATH:{p}' for p in libs], f'/EXPORT:PyInit_{module}', *map(str, objects), f'/OUT:{target}', f'/IMPLIB:{temp / (module + ".lib")}']
        result = subprocess.run(command, env=env, capture_output=True, text=True, encoding='mbcs', errors='replace')
        if result.returncode:print(f'--- link {module} failed:\n{(result.stdout + result.stderr)[-6000:]}');sys.exit(1)
        print(f'linked {target.relative_to(SIM)}')


if __name__ == '__main__':main()
