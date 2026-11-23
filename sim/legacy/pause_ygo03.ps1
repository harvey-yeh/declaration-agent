# Pause ygo03 now: it finishes the current update (up to about a minute), saves and exits; the next start resumes normally.
New-Item -ItemType File -Path '<repo>\sim\runs\ygo03\pause.request' -Force | Out-Null
'Pause requested; training stops after the current update.'