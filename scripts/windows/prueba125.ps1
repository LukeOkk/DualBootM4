$d=Join-Path $env:USERPROFILE dbm
Set-Location $d
$ctl="$env:USERPROFILE\dbm-windows\build\AppleDisplayExt-20261218-085531\AppleDisplayExt\dispext_ctl.exe"
$log="$d\resultado125.txt"
function Read-Status {
 Get-Date
 Get-NetAdapter | Format-Table Name,Status,LinkSpeed
 Get-NetIPAddress -AddressFamily IPv4 | Format-Table InterfaceAlias,IPAddress
 Get-PnpDevice -PresentOnly | Where-Object InstanceId -match 'AURA8182|AURA8132|VEN_14E4&DEV_1682|ROOT\\DISPLAY'|Format-Table FriendlyName,Problem
 & $ctl status |Select-Object -First 8
}
Unregister-ScheduledTask dbm-prueba125 -Confirm:$false
Start-Sleep 18
& {
 Read-Status
 if(!((Get-PnpDevice -InstanceId 'ACPI\AURA8182\0').Present)){return}
 & .\hdmi.exe
 $previous=Get-Content hdmi.txt
 $previous | Select-String 'DISPLAY|current|target='
 $wasSingle=($previous -match 'AppleDisplayExtIdd|Display 2 flags=0$') -and @($previous -match '^target=').Count -eq 1
 if($wasSingle){
  Start-Process "$env:SystemRoot\System32\DisplaySwitch.exe" -ArgumentList '/extend'
  Start-Sleep 12
 }
 try {
  Read-Status
  & .\hdmi.exe
  Get-Content hdmi.txt
  & .\HDMI-ARM64.exe --1080p
  "TestResult=$LASTEXITCODE"
 }finally{
  if($wasSingle){
   Start-Process "$env:SystemRoot\System32\DisplaySwitch.exe" -ArgumentList '/internal'
   Start-Sleep 6
   Read-Status
  }
 }
} *>&1 | Out-File $log -Width 220
