#Requires -RunAsAdministrator
$ErrorActionPreference='Stop'
function Get-BcmEthernet {
 Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'PCI\VEN_14E4&DEV_1682&*' }
}
function Show-LocalNetwork {
 Get-NetAdapter | Format-Table Name,Status,InterfaceDescription,LinkSpeed
 Get-NetIPAddress -AddressFamily IPv4 | Format-Table InterfaceAlias,IPAddress,PrefixOrigin
 Get-Service sshd -ErrorAction SilentlyContinue | Format-Table Name,Status
}
Show-LocalNetwork
$dev=@(Get-BcmEthernet)
if(!$dev.Count){
 pnputil /scan-devices
 Start-Sleep 4
 $dev=@(Get-BcmEthernet)
}
if($dev.Count -ne 1){throw "Adaptadores BCM57762 detectados: $($dev.Count)"}
$id=$dev[0].InstanceId
$dev[0]|Format-List FriendlyName,InstanceId,Status,Problem
$code=(Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_ProblemCode).Data
if($code -eq 22){
 Enable-PnpDevice -InstanceId $id -Confirm:$false
}elseif($code -eq 28){
 $inf=@(Get-ChildItem "$env:USERPROFILE\dbm-windows\build" -Filter AuroraBcm5776xNet.inf -Recurse |Where-Object {
  (Select-String -Path $_.FullName -SimpleMatch 'PCI\VEN_14E4&DEV_1682' -Quiet) -and
  (Test-Path (Join-Path $_.DirectoryName 'AuroraBcm5776xNet.cat')) -and
  ((Get-AuthenticodeSignature (Join-Path $_.DirectoryName 'AuroraBcm5776xNet.cat')).Status -eq 'Valid')
 })
 if($inf.Count -ne 1){throw 'No hay un paquete local firmado inequivoco para BCM57762'}
 pnputil /add-driver $inf[0].FullName /install
}elseif($code -in 10,31,37,39,43){
 pnputil /restart-device $id
}elseif($code -ne 0){throw "Codigo PnP $code. Sin cambios."}
if($code){Start-Sleep 8}
Get-BcmEthernet|Format-List FriendlyName,Status,Problem
Show-LocalNetwork
