# Start (or resume) ygo03 at any time, in the background, in continuous mode (runs until paused with pause_ygo03.ps1).
$running=Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'train_ygo.py --name ygo03' }
if($running){'ygo03 is already training.';return}
Remove-Item '<repo>\sim\runs\ygo03\pause.request' -Force -ErrorAction SilentlyContinue
Start-Process powershell.exe -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File','<repo>\sim\run_ygo03_continuous.ps1' -WindowStyle Hidden
'ygo03 started (continuous until paused); progress: <repo>\宣戰訓練報告.html'