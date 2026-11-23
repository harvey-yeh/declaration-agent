"""Build the sim extensions into ./build:  powershell -File build.ps1
(MSVC x64 developer environment + the training venv's Python)."""
from setuptools import setup
from pybind11.setup_helpers import Pybind11Extension

ARGS=dict(cxx_std=17,include_dirs=['src'],extra_compile_args=['/O2','/utf-8','/bigobj','/EHsc','/openmp'])
ENGINE=['src/value.cpp','src/cards.cpp','src/engine.cpp','src/engine_play.cpp','src/engine_turn.cpp','src/controls.cpp','src/decision.cpp','src/advice.cpp','src/runner.cpp',
        'src/hell_bot.cpp','src/hell_assess.cpp','src/hell_search.cpp','src/state.cpp']
setup(name='xuanzhan-sim',ext_modules=[
    Pybind11Extension('xz_random_test',['src/bind_random_test.cpp'],**ARGS),
    Pybind11Extension('xz_engine',['src/bind_engine.cpp']+ENGINE,**ARGS),
])
