# Una línea de estado de la tanda de CS2: memoria, GPU, contadores del driver y cuadros al monitor.
Set-Location C:\Users\<usuario>\dbm
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$a = Get-ItemProperty $k; $s1 = [int]((.\dispext_ctl.exe status | sls 'SwapCount') -replace '.*SwapCount=(\d+).*','$1'); Start-Sleep 5
$b = Get-ItemProperty $k; $s2 = [int]((.\dispext_ctl.exe status | sls 'SwapCount') -replace '.*SwapCount=(\d+).*','$1')
$p = Get-Process cs2 -EA 0 | sort WorkingSet64 -Desc | select -First 1
$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\console.log'
$ui = (Get-Content $c -EA 0 | sls 'ChangeGameUIState' | select -Last 1).Line -replace '.*-> ',''
(Get-Date).ToString('HH:mm:ss') + ' cs2=' + $(if ($p) { 'ws ' + [int]($p.WorkingSet64/1MB) + ' MB' } else { 'NO' }) + ' libre=' + [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1024) +
  ' | render/s=' + [int](($b.AgxwHwRenderCount - $a.AgxwHwRenderCount)/5) + ' monitor/s=' + [int](($s2-$s1)/5) + ' syncUs=' + $b.AgxwSubmitSyncAvgUs +
  ' | faltas=' + $b.AgxwG15ContextFaults + ' recup=' + $b.AgxwG15Recoveries + ' latch=' + $b.AgxwLatchedRecoveries + ' dropSkip=' + $b.AgxwDropsSkipped +
  ' shadowWc=' + $b.AgxwGroupsShadowWc + ' xfer=' + $b.AgxwP8OpVirtTransfer + ' sysMap=' + $b.AgxwSysMapWindow + '/' + $b.AgxwSysMapFail + ' pagFallos=' + $b.AgxwPagingFailureCount + ' ui=' + $ui
