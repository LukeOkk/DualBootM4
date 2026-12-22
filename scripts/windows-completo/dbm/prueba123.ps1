$d=Join-Path $env:USERPROFILE dbm
Set-Location $d
$ctl="$env:USERPROFILE\dbm-windows\build\AppleDisplayExt-20261218-085531\AppleDisplayExt\dispext_ctl.exe"
$log="$d\resultado123.txt"
function Read-Status {
 Get-Date
 Get-NetAdapter | Format-Table Name,Status,LinkSpeed
 Get-NetIPAddress -AddressFamily IPv4 | Format-Table InterfaceAlias,IPAddress
 Get-PnpDevice -PresentOnly | Where-Object InstanceId -match 'AURA8182|AURA8132|VEN_14E4&DEV_1682|ROOT\\DISPLAY'|Format-Table FriendlyName,Problem
 & $ctl status |Select-Object -First 8
}
& {
 Unregister-ScheduledTask -TaskName dbm-prueba123 -Confirm:$false
 Start-Sleep 15
 Read-Status
 $nic=@(Get-PnpDevice -PresentOnly |Where-Object InstanceId -like 'PCI\VEN_14E4&DEV_1682&*')
 if(!$nic.Count){pnputil /scan-devices; Start-Sleep 4; $nic=@(Get-PnpDevice -PresentOnly|Where-Object InstanceId -like 'PCI\VEN_14E4&DEV_1682&*')}
 if($nic.Count -eq 1){
  $a=Get-NetAdapter|Where-Object PnPDeviceID -eq $nic[0].InstanceId
  $ip=if($a){Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue|Where-Object IPAddress -NotLike '169.254.*'}
  if(!$ip){
   pnputil /restart-device $nic[0].InstanceId
   Start-Sleep 12
   $a=Get-NetAdapter|Where-Object PnPDeviceID -eq $nic[0].InstanceId
   if($a -and $a.Status -eq 'Up'){ipconfig /renew $a.Name}
  }
 }
 Read-Status
 if((Get-PnpDevice -InstanceId 'ACPI\AURA8182\0').Present){
  & .\hdmi.exe
  Get-Content hdmi.txt
  & .\HDMI-ARM64.exe --1080p
  "TestResult=$LASTEXITCODE"
 }
} *>&1 |Out-File $log -Width 220
