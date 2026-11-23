# Build the C++ extensions into sim\build with MSVC x64 and the training venv's Python.
$vcvars='C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat'
$python=Join-Path $PSScriptRoot '..\prototype\.rl-cuda-venv\Scripts\python.exe'
cmd /c "call `"$vcvars`" >nul && cd /d `"$PSScriptRoot`" && `"$python`" setup.py build_ext --build-lib build --build-temp build\temp"
exit $LASTEXITCODE
