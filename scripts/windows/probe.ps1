$ErrorActionPreference='Stop'
$d="$env:USERPROFILE\dbm"
cd $d
$cc=(Resolve-Path "$env:USERPROFILE\dbm-windows\toolchain\llvm-*\bin\aarch64-w64-mingw32-clang++.exe").Path
& $cc -std=c++17 -static hdmi.cpp -o hdmi.exe -luser32
if($LASTEXITCODE){throw 'compile'}
$a=New-ScheduledTaskAction -Execute "$d\hdmi.exe" -WorkingDirectory $d
$p=New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName dbm-hdmi-lectura -Action $a -Principal $p|Out-Null
try{Start-ScheduledTask dbm-hdmi-lectura; Start-Sleep 3;gc "$d\hdmi.txt"}finally{Unregister-ScheduledTask dbm-hdmi-lectura -Confirm:$false}
