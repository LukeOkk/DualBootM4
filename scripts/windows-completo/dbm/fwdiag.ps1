# Vuelca en una línea por valor los diagnósticos binarios del firmware/PB que publica el KMD (>= 0.2.2.13).
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$b = Get-ItemProperty ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
foreach ($n in 'AgxwFwEventKinds','AgxwFwEventTail','AgxwFwLogTail','AgxwPbFault','AgxwQFault','AgxwG15FaultLog') { if ($b.$n) { $n + ' ' + (($b.$n | % { $_.ToString('x2') }) -join '') } }
'DWORDS faltas=' + $b.AgxwG15ContextFaults + ' recup=' + $b.AgxwG15Recoveries + ' depthLive=' + $b.AgxwPipelineDepthLive + ' driver=' + $b.DriverVersion
