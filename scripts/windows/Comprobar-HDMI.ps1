$ErrorActionPreference='Continue'
$d=Join-Path $env:USERPROFILE 'dbm'
$log=Join-Path $PSScriptRoot ("estado-"+(Get-Date -Format yyyyMMdd-HHmmss)+'.txt')
$ctl=Join-Path $env:USERPROFILE 'dbm-windows\build\AppleDisplayExt-20261218-085531\AppleDisplayExt\dispext_ctl.exe'
& {
 Get-Date
 hostname
 Get-NetIPAddress -AddressFamily IPv4 | Format-Table InterfaceAlias,IPAddress
 Get-Service sshd | Format-Table Status,Name
 Get-CimInstance Win32_PnPSignedDriver | Where-Object DeviceID -in 'ACPI\AURA8182\0','ROOT\DISPLAY\0000','ACPI\AURA8132\0' |Format-Table DeviceName,DriverVersion,InfName
 Get-PnpDevice -PresentOnly -Class Monitor,Display|Format-Table FriendlyName,Problem
 if(Test-Path $ctl){ & $ctl status | Select-Object -First 8 }
 Push-Location $d
 try {
  $cc=Get-ChildItem "$env:USERPROFILE\dbm-windows\toolchain\llvm-*\bin\aarch64-w64-mingw32-clang++.exe" | Select-Object -First 1
  if($cc){
   & $cc.FullName -std=c++17 -static "$PSScriptRoot\hdmi.cpp" -o hdmi-local.exe -luser32
   if($LASTEXITCODE -eq 0){ & .\hdmi-local.exe; if($LASTEXITCODE -eq 0){Get-Content hdmi.txt} }
  }
  if((Get-PnpDevice -InstanceId 'ACPI\AURA8132\0').Status -eq 'OK' -and (Test-Path .\dx11-tri-x64.exe)){ & .\dx11-tri-x64.exe }
 } finally { Pop-Location }
 Start-Sleep 3
 if(Test-Path $ctl){ & $ctl status | Select-Object -First 8 }
} *>&1 | Out-String -Width 200 | Tee-Object -FilePath $log
Write-Host "Resultado guardado en $log"
