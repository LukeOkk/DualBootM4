param([int]$Segundos = 600, [int]$MinCommitMB = 1200, [string]$Api = 'vulkan')
$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
$log = 'C:\Users\<usuario>\dbm\cs2long.txt'
Get-Process cs2 -EA 0 | Stop-Process -Force; for ($w = 0; $w -lt 90 -and (Get-Process cs2 -EA 0); $w++) { Start-Sleep 1 }; Start-Sleep 5
if (Get-Process cs2 -EA 0) { Add-Content $log 'cs2 anterior no termina; no lanzo'; return }
Remove-Item "$c\game\csgo\console.log", C:\Users\<usuario>\dbm\vkerr.txt, C:\Users\<usuario>\dbm\views.txt, $log -EA 0
$a = New-ScheduledTaskAction -Execute 'C:\Program Files (x86)\Steam\steam.exe' -Argument "-applaunch 730 -$Api -windowed -w 1280 -h 720 -novid -condebug +cl_showfps 1"
# Las opciones de lanzamiento de Steam llevan -vulkan (va al final y gana): D3D11 se lanza directo
$tn = 'dbm-cs2'
if ($Api -eq 'dx11') { $a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\Users\<usuario>\dbm\cs2dx11.cmd'; $tn = 'dbm-cs2dx' }
if ($Api -eq 'vkd') { $a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\Users\<usuario>\dbm\cs2vk.cmd'; $tn = 'dbm-cs2vk' }
if ($Api -eq 'vkl') { $a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c C:\Users\<usuario>\dbm\cs2vklog.cmd'; $tn = 'dbm-cs2vkl' }
$p = New-ScheduledTaskPrincipal -UserId '<usuario>' -LogonType Interactive
Add-Content $log ("api={0}" -f $Api)
# Prioridad 4 (normal): por defecto las tareas van a 7 (por debajo de lo normal) y el juego cae a nucleos E
$st = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $tn -Action $a -Principal $p -Settings $st -Force | Out-Null
Start-ScheduledTask -TaskName $tn
for ($w = 0; $w -lt 12 -and -not (Get-Process cs2 -EA 0); $w++) { Start-Sleep 5 }
if (-not (Get-Process cs2 -EA 0)) { Add-Content $log 'reintento lanzamiento'; Start-Sleep 15; Start-ScheduledTask -TaskName $tn }
$t0 = Get-Date
$prevGc = 0; $dumped = $false
while (((Get-Date) - $t0).TotalSeconds -lt $Segundos) {
  Start-Sleep 5
  $o = Get-CimInstance Win32_OperatingSystem
  $p = Get-Process cs2 -EA 0
  $pf = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory -EA 0)
  $gs = 0; $gd = 0; $gc = 0
  if ($p) { $id = $p.Id; $gp = Get-CimInstance Win32_PerfRawData_GPUPerformanceCounters_GPUProcessMemory -EA 0 | ? { $_.Name -like "pid_${id}_*" }
    foreach ($g in $gp) { $gs += $g.SharedUsage; $gd += $g.DedicatedUsage; $gc += $g.TotalCommitted } }
  $line = "{0:HH:mm:ss} libre={1} commitLibre={2} pagesIn/s={3} cs2Priv={4} gpuShared={5} gpuDed={6} gpuCommit={7} handles={8} resp={9}" -f (Get-Date), [int]($o.FreePhysicalMemory/1024), [int]($o.FreeVirtualMemory/1024), $pf.PagesInputPersec, $(if($p){[int]($p.PrivateMemorySize64/1MB)}else{0}), [int]($gs/1MB), [int]($gd/1MB), [int]($gc/1MB), $(if($p){$p.HandleCount}else{0}), $(if($p){$p.Responding}else{'-'})
  $all = Get-Process; $sp = ($all | Measure-Object PrivateMemorySize64 -Sum).Sum
  $line += " | commitTot={0} sumPriv={1} noPriv={2} npp={3} pp={4}" -f [int]($pf.CommittedBytes/1MB), [int]($sp/1MB), [int](($pf.CommittedBytes - $sp)/1MB), [int]($pf.PoolNonpagedBytes/1MB), [int]($pf.PoolPagedBytes/1MB)
  Add-Content $log $line
  # Dispositivo perdido (memoria GPU de cs2 a 0 con cs2 vivo): volcar el diario del KMD ANTES de que otra app use la GPU
  if ($p -and $gs -eq 0 -and $gc -eq 0 -and $prevGc -gt 0 -and -not $dumped) {
    powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\<usuario>\dbm\regdump.ps1 -Tag tdr
    Add-Content $log ("DISPOSITIVO PERDIDO hacia {0:HH:mm:ss}: registro volcado en dbm\regdump-tdr.txt" -f (Get-Date)); $dumped = $true }
  $prevGc = $gc
  # Seguridad: los dos bugcheck 0x116 con CS2 llegaron con el commit casi agotado.
  if ($p -and $MinCommitMB -gt 0 -and [int]($o.FreeVirtualMemory/1024) -lt $MinCommitMB) {
    Add-Content $log ("PARADA DE SEGURIDAD: commit libre < {0} MB, cierro cs2" -f $MinCommitMB)
    $all | Sort-Object PrivateMemorySize64 -Descending | Select-Object -First 10 | % { Add-Content $log ("   {0,-24} {1,6} MB" -f $_.ProcessName, [int]($_.PrivateMemorySize64/1MB)) }
    cmd /c "C:\Users\<usuario>\dbm\vmscan.exe $($p.Id) 2>&1" | % { Add-Content $log $_ }
    Stop-Process -Id $p.Id -Force; for ($w = 0; $w -lt 90 -and (Get-Process -Id $p.Id -EA 0); $w++) { Start-Sleep 1 }; Add-Content $log ("cs2 terminado tras {0} s" -f $w); break }
  if (-not $p -and ((Get-Date) - $t0).TotalSeconds -gt 60) { Add-Content $log 'cs2 terminado'; break }
}
$q = Get-Process cs2 -EA 0
if ($q) { Stop-Process -Id $q.Id -Force; for ($w = 0; $w -lt 90 -and (Get-Process -Id $q.Id -EA 0); $w++) { Start-Sleep 1 }; Add-Content $log ("fin de tanda: cs2 cerrado tras {0} s" -f $w) }
Get-Content $log -Tail 6
