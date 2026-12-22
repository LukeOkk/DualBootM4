$dir = "C:\ProgramData\DualBootM4"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Copy-Item -Force "C:\Users\<usuario>\dbm\audio-arranque.ps1" "$dir\audio-arranque.ps1"
icacls $dir /inheritance:r /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F" "Users:(OI)(CI)RX" | Out-Null
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$dir\audio-arranque.ps1`""
$t = New-ScheduledTaskTrigger -AtStartup; $t.Delay = "PT45S"
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
Register-ScheduledTask -TaskName "DualBootM4 Audio" -Action $a -Trigger $t -Settings $s -User "SYSTEM" -RunLevel Highest -Force | Out-Null
Get-ScheduledTask -TaskName "DualBootM4 Audio" | Format-List TaskName, State | Out-String
(Get-FileHash "$dir\audio-arranque.ps1").Hash.Substring(0,8)
