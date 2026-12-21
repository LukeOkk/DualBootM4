param([string]$Tag = 'x')
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver -EA 0).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
$p = Get-ItemProperty $k
$out = "C:\Users\<usuario>\dbm\regdump-$Tag.txt"
$lines = foreach ($pr in ($p.PSObject.Properties | ? { $_.Name -like 'Agxw*' })) {
  $v = $pr.Value
  if ($v -is [byte[]]) { "{0}=b:{1}" -f $pr.Name, (($v | % { $_.ToString('x2') }) -join '') }
  elseif ($v -is [int] -or $v -is [uint32] -or $v -is [long]) { "{0}=d:{1:x8}" -f $pr.Name, ([uint32]([int64]$v -band 0xffffffff)) }
}
Set-Content $out $lines
