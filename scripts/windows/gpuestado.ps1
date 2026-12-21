$d = Get-PnpDevice -InstanceId "ACPI\AURA8132\0"; $d.Status + " " + $d.Problem + " " + $d.FriendlyName
Get-PnpDeviceProperty -InstanceId "ACPI\AURA8132\0" -KeyName DEVPKEY_Device_ProblemCode | % Data
Set-Location C:\Users\<usuario>\dbm; .\dx11-clear.exe 2>&1 | select -Last 1
. .\cnt.ps1
Get-WinEvent -FilterHashtable @{LogName="System"; StartTime=(Get-Date).AddMinutes(-40)} -MaxEvents 8 -EA 0 | ? { $_.ProviderName -match "Display|dxg|Kernel-PnP|AppleAgx" } | % { $_.TimeCreated.ToString("HH:mm:ss") + " " + $_.ProviderName + " " + $_.Id + " " + (($_.Message -replace "\s+"," ").Substring(0,[Math]::Min(150,($_.Message -replace "\s+"," ").Length))) }
