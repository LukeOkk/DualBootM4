$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
New-ItemProperty -Path $k -Name AgxwRenderArm -PropertyType DWord -Value 0x47313652 -Force | Out-Null
pnputil /restart-device 'ACPI\AURA8132\0' | Select-Object -Last 1
Start-Sleep 20
$p = Get-Item $k
'Status=' + (Get-PnpDevice -InstanceId 'ACPI\AURA8132\0').Status + ' Problem=' + (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_ProblemCode).Data
'RenderArm presente=' + ($p.GetValueNames() -contains 'AgxwRenderArm') + ' WorkOnce presente=' + ($p.GetValueNames() -contains 'AgxwG16rWorkOnce') + ' G16rSession=' + $p.GetValue('AgxwG16rSession')
