$ctl="$env:USERPROFILE\dbm-windows\build\AppleDisplayExt-20261218-085531\AppleDisplayExt\dispext_ctl.exe"
Get-PnpDevice -InstanceId 'ACPI\AURA8182\0','ACPI\AURA8132\0','ROOT\DISPLAY\0000'|ft FriendlyName,Present,Status,Problem
Get-CimInstance Win32_PnPSignedDriver|Where-Object DeviceID -in 'ACPI\AURA8182\0','ROOT\DISPLAY\0000'|ft DeviceName,DriverVersion,InfName
& $ctl status |Select-Object -First 8
Get-NetAdapter | Format-Table Name,Status,LinkSpeed
Get-PnpDevice -PresentOnly -Class Monitor|ft FriendlyName,InstanceId
Get-ChildItem "$env:USERPROFILE\dbm-windows\toolchain\deps\wdk-arm64-*\package\c\Include\*\um\iddcx" |ForEach-Object Name
Get-PnpDevice -PresentOnly |Where-Object FriendlyName -match '\bCEC\b'|ft FriendlyName,InstanceId
