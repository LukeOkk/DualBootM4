$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
Remove-ItemProperty -Path $k -Name AgxwFirstDrawAll -EA 0
Stop-Process -Name explorer -Force; Start-Sleep 6
if (-not (Get-Process explorer -EA 0)) { Start-Process explorer.exe; Start-Sleep 4 }
Set-Location C:\Users\<usuario>\dbm
.\vk-fill.exe 2>&1 | select-string 'RESULTADO|espera|submit'
$b = (Get-Item $k).GetValue('AgxwDdiJournal'); [IO.File]::WriteAllBytes('C:\Users\<usuario>\dbm\j.bin', $b)
