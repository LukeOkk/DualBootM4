Start-ScheduledTask -TaskName dbm-shot
Start-Sleep 10
(Get-ScheduledTaskInfo -TaskName dbm-shot).LastTaskResult
Get-Item C:\Users\<usuario>\dbm\shot.png -EA 0 | % { $_.LastWriteTime.ToString("HH:mm:ss") + " " + $_.Length }
