$a = [datetime]"2026-12-17T01:30:00"; $b = [datetime]"2026-12-17T02:03:00"
"--- System 01:30-02:03"
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$a; EndTime=$b} -ErrorAction SilentlyContinue | Sort-Object TimeCreated | Select-Object -Last 25 | ForEach-Object { $m = ($_.Message -split "`n")[0]; "{0:HH:mm:ss} {1} {2} {3}" -f $_.TimeCreated, $_.Id, $_.ProviderName, $m.Substring(0, [Math]::Min(100, $m.Length)) }
"--- Kernel-Power 41 / bugcheck desde 01:00"
Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,1001,6008; StartTime=[datetime]"2026-12-17T01:00:00"} -ErrorAction SilentlyContinue | ForEach-Object { $m = ($_.Message -split "`n")[0]; "{0:HH:mm:ss} {1} {2} {3}" -f $_.TimeCreated, $_.Id, $_.ProviderName, $m.Substring(0, [Math]::Min(140, $m.Length)) }
"--- audio ahora"
Get-Content C:\ProgramData\DualBootM4\audio-arranque.log -Tail 6
(Get-ScheduledTaskInfo -TaskName "DualBootM4 Audio") | Format-List LastRunTime, LastTaskResult | Out-String
