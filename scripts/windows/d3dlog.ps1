$drv = (Get-PnpDeviceProperty -InstanceId "ACPI\AURA8132\0" -KeyName DEVPKEY_Device_Driver).Data
$k = "HKLM:\SYSTEM\CurrentControlSet\Control\Class\" + $drv
"antes: " + (Get-ItemProperty $k).AgxwFirstDrawLog
Set-ItemProperty $k -Name AgxwFirstDrawLog -Type String -Value "C:\Users\<usuario>\dbm\d3d11log.txt"
"ahora: " + (Get-ItemProperty $k).AgxwFirstDrawLog
$p = Get-ItemProperty $k; "Umd=" + $p.AgxwFirstDrawUmd + " Test=" + $p.AgxwFirstDrawTest + " All=" + $p.AgxwFirstDrawAll + " Present=" + $p.AgxwFirstDrawPresent
Get-Acl C:\Users\<usuario>\dbm | % { $_.Access | ? { $_.IdentityReference -match 'Users|Usuarios|<usuario>|Everyone|Todos' } | % { $_.IdentityReference.ToString() + " " + $_.FileSystemRights } }
