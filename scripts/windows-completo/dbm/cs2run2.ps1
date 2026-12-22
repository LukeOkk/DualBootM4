$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Remove-Item "$c\game\csgo\console.log", C:\Users\<usuario>\dbm\vkerr.txt -EA 0
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\Users\<usuario>\dbm\cs2direct.cmd'
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Register-ScheduledTask -TaskName 'dbm-cs2' -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName 'dbm-cs2'
Start-Sleep 120
& C:\Users\<usuario>\dbm\cs2state.ps1
Get-Content "$c\game\csgo\console.log" -EA 0 | Select-String 'GPU Memory|gpu_mem_level|CommandLine' | select -First 4 | % Line
