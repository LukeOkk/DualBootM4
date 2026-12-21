# Muestra el rastro persistente de asignaciones de pantalla del KMD (struct agxw_display_allocation_trace).
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$i = Get-Item ('HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv)
$b = $i.GetValue('AgxwDisplayAllocationTrace'); if (-not $b) { 'sin rastro'; return }
$n = 'StdCalls','StdStatus','StdType','StdPtrMask','StdSupplied','StdReturned','CreateCalls','CreateStatus','CreateFlags','CreateCount','CreatePrivSizes','CreateOutSize','OpenCalls','OpenStatus','OpenFlags','OpenCount','OpenSubres','OpenHandle','DescCalls','DescStatus','DescW','DescH','DescFmt'
($n | % { $k = [array]::IndexOf($n, $_); $_ + '=' + ('{0:x}' -f [BitConverter]::ToUInt32($b, 12 + 4 * $k)) }) -join ' '
$a = $i.GetValue('AgxwAdmissionTrace'); if ($a) { 'admision: ' + ((0..6 | % { '{0:x}' -f [BitConverter]::ToUInt32($a, 12 + 4 * $_) }) -join ' ') }
