# Extra night session for ygo03 (when the GPU is free 19:00-02:00); stops by itself at 02:00, after which the normal 02:00-19:00 schedule continues. Pause any time with pause_ygo03.ps1.
# Launches ygo03 (card network 256x3, distilled from ygo01) inside its daily window (02:00-19:00; the GPU stays free 19:00-02:00).
# train_ygo.py exits at once if it is outside 2-19, already running, or a stop.request exists; at 19:00 it saves and exits by itself.
$python='<repo>\prototype\.rl-cuda-venv\Scripts\python.exe'
$sim='<repo>\sim'
Set-Location $sim
$new=@()
if (-not (Test-Path "$sim\runs\ygo03\latest.pt")) { $new=@('--init-from',"$sim\runs\ygo01\latest.pt",'--width','256','--layers','3','--heads','8') }
& $python -X utf8 "$sim\train_ygo.py" --name ygo03 @new --learning-rate 2e-4 --minibatch 256 --active-hours 19-2 --log "$sim\runs\ygo03.log"