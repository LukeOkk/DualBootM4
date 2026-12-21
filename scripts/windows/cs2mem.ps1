$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Get-Process cs2 -EA 0 | Stop-Process -Force; Start-Sleep 3
Remove-Item "$c\game\csgo\console.log", C:\Users\<usuario>\dbm\vkerr.txt -EA 0
$a = New-ScheduledTaskAction -Execute 'C:\Program Files (x86)\Steam\steam.exe' -Argument '-applaunch 730 -vulkan -windowed -w 1280 -h 720 -novid -condebug'
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Register-ScheduledTask -TaskName 'dbm-cs2' -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName 'dbm-cs2'
for ($i = 0; $i -lt 26; $i++) {
  Start-Sleep 5
  $o = Get-CimInstance Win32_OperatingSystem
  $p = Get-Process cs2 -EA 0
  "t={0,3}s libreMB={1,6} commitLibreMB={2,6} cs2WS={3,5} cs2Priv={4,5}" -f (($i+1)*5), [int]($o.FreePhysicalMemory/1024), [int]($o.FreeVirtualMemory/1024), $(if($p){[int]($p.WorkingSet64/1MB)}else{0}), $(if($p){[int]($p.PrivateMemorySize64/1MB)}else{0})
  if (-not $p -and $i -gt 8) { break }
}
Get-Content C:\Users\<usuario>\dbm\vkerr.txt -EA 0 | select -First 2
