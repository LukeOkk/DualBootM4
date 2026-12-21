Get-Process cs2 -EA 0 | Stop-Process -Force; Start-Sleep 4
$drv = (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + $drv
Set-ItemProperty $k -Name AgxwFirstDrawPresent -Type DWord -Value 0x4631334A
'present=' + ('{0:X}' -f (Get-ItemProperty $k).AgxwFirstDrawPresent)
$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive'
Remove-Item "$c\game\csgo\console.log", C:\Users\<usuario>\dbm\vkerr.txt -EA 0
Start-ScheduledTask -TaskName 'dbm-cs2'
Start-Sleep 100
& C:\Users\<usuario>\dbm\cs2state.ps1 | select -First 3
Get-Content "$c\game\csgo\console.log" -EA 0 | Select-String 'MAINMENU|swapchain|Swapchain|present|Present|DEVICE_LOST|OUT_OF' | select -First 8 | % { $_.Line.Substring(0,[Math]::Min(200,$_.Line.Length)) }
