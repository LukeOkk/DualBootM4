param([int]$Segundos = 600, [string]$Dxgi = "0")
$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
$log = 'C:\Users\<usuario>\dbm\cs2long.txt'
Get-Process cs2 -EA 0 | Stop-Process -Force; Start-Sleep 3
Remove-Item "$c\game\csgo\console.log", C:\Users\<usuario>\dbm\vkerr.txt, C:\Users\<usuario>\dbm\views.txt, $log -EA 0
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument ('/c C:\Users\<usuario>\dbm\cs2env.cmd ' + $Dxgi)
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Register-ScheduledTask -TaskName 'dbm-cs2' -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName 'dbm-cs2'
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt $Segundos) {
  Start-Sleep 5
  $o = Get-CimInstance Win32_OperatingSystem
  $p = Get-Process cs2 -EA 0
  $pf = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory -EA 0)
  $line = "{0:HH:mm:ss} libre={1} commitLibre={2} pagesIn/s={3} cs2Priv={4} resp={5}" -f (Get-Date), [int]($o.FreePhysicalMemory/1024), [int]($o.FreeVirtualMemory/1024), $pf.PagesInputPersec, $(if($p){[int]($p.PrivateMemorySize64/1MB)}else{0}), $(if($p){$p.Responding}else{'-'})
  Add-Content $log $line
  if (-not $p -and ((Get-Date) - $t0).TotalSeconds -gt 60) { Add-Content $log 'cs2 terminado'; break }
}
Get-Content $log -Tail 6
