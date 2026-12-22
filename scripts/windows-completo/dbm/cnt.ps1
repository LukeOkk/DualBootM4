$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
foreach ($n in 'AgxwRefusalCount','AgxwRefusedFenceSeen','AgxwRefusedFenceCompleted','AgxwContainedLoses','AgxwContainedCommands','AgxwGlobalLoses','AgxwContainedLastSite','AgxwLegacyGlobalLose','AgxwG15Recoveries','AgxwG15ContextFaults','AgxwHwComputeCount','AgxwHwRenderCount','AgxwHwOtherCompCount','AgxwFaultPid','AgxwSubmitOutOfOrder','AgxwNoProducerRefused','AgxwPmcStatus') { $n + '=' + $k.GetValue($n) }
