# Estado de la GPU en una hoja: dispositivo, reserva de memoria, cuentas, faltas y lo último que dijo Windows.
$d = Get-PnpDevice -InstanceId 'ACPI\AURA8132\0'
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$b = Get-Item $k
'{0:HH:mm:ss} {1} codigo={2} version={3}' -f (Get-Date), $d.Status, (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName DEVPKEY_Device_ProblemCode).Data, $b.GetValue('DriverVersion')
foreach ($n in 'AgxwLocalPoolState','AgxwLocalPoolMb','AgxwPerfState','AgxwHwRenderCount','AgxwHwComputeCount','AgxwHwOtherCompCount','AgxwRefusalCount','AgxwContainedLoses','AgxwGlobalLoses','AgxwG15Recoveries','AgxwLatchedRecoveries','AgxwDropsSkipped','AgxwG15ContextFaults','AgxwFaultAddr','AgxwFaultPid','AgxwSubmitOutOfOrder','AgxwNoProducerRefused','AgxwSubmitAvgUs','AgxwSubmitSyncAvgUs','AgxwGroupsShadowWc','AgxwShadowCopyPages','AgxwPmcStatus') {
  $v = $b.GetValue($n); if ($null -ne $v) { if ($v -is [int] -and $v -lt 0) { $v = $v -band 0xffffffffL }; "$n=$v" } }
foreach ($n in 'AgxwG16rSession','AgxwG16rTrace','AgxwFwEventKinds','AgxwFwEventTail','AgxwFwLogTail','AgxwPbFault','AgxwQFault','AgxwG15FaultLog','AgxwG15RecoverDiag') {
  $v = $b.GetValue($n); if ($v -is [byte[]]) { $n + ' ' + (($v | % { $_.ToString('x2') }) -join '') } elseif ($null -ne $v) { "$n=$v" } }
Get-WinEvent -FilterHashtable @{ LogName = 'System'; StartTime = (Get-Date).AddMinutes(-20) } -MaxEvents 200 -EA 0 | ? { $_.ProviderName -match 'Display|dxg|Kernel-PnP|AppleAgx|WER-SystemErrorReporting' } |
  select -First 12 | % { $m = $_.Message -replace '\s+', ' '; $_.TimeCreated.ToString('HH:mm:ss') + ' ' + $_.ProviderName + ' ' + $_.Id + ' ' + $m.Substring(0, [Math]::Min(220, $m.Length)) }
