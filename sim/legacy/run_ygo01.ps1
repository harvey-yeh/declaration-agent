# Launches ygo01 inside its daily window (02:00-19:00; the GPU stays free 19:00-02:00). train_ygo.py exits at once if it is outside 2-19,
# already running, or a stop.request exists; at 19:00 it saves and exits by itself.
$python='<repo>\prototype\.rl-cuda-venv\Scripts\python.exe'
$sim='<repo>\sim'
Set-Location $sim
& $python -X utf8 "$sim\train_ygo.py" --name ygo01 --active-hours 2-19 --log "$sim\runs\ygo01.log"