$drv = (Get-PnpDeviceProperty -InstanceId "ACPI\AURA8132\0" -KeyName DEVPKEY_Device_Driver).Data
$k = Get-Item ("HKLM:\SYSTEM\CurrentControlSet\Control\Class\" + $drv)
$b = $k.GetValue("AgxwAtomicAllocationTrace"); if ($b) { [BitConverter]::ToString($b) } else { "sin traza" }
