param([switch]$SoloCompilar)
Set-Location C:\Users\<usuario>\dbm
$ErrorActionPreference = 'Continue'
cmd /c "C:\msys64\clangarm64\bin\glslangValidator.exe -V vk-atlas.frag -x -o vk-atlas.frag.h 2>&1" | select -Last 1
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
Remove-Item vk-atlas.exe, vk-atlas-x64.exe -EA 0
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-atlas.exe vk-atlas.c 2>&1" | select -Last 8
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
cmd /c "$b\x86_64-w64-mingw32-clang.exe -O2 -w -static -I C:/msys64/clangarm64/include -o vk-atlas-x64.exe vk-atlas.c 2>&1" | select -Last 3
"compilado: arm64=" + (Test-Path vk-atlas.exe) + " x64=" + (Test-Path vk-atlas-x64.exe)
if ($SoloCompilar) { return }
"--- arm64 1024"; cmd /c "vk-atlas.exe 1024 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
"--- arm64 64"; cmd /c "vk-atlas.exe 64 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
Remove-Item x64at.txt -EA 0
Set-Content x64at.cmd "@echo off`r`ncd /d C:\Users\<usuario>\dbm`r`nvk-atlas-x64.exe 1024 > x64at.txt 2>&1`r`necho FIN >> x64at.txt"
$a = New-ScheduledTaskAction -Execute "C:\Users\<usuario>\dbm\x64at.cmd"
$p = New-ScheduledTaskPrincipal -UserId "<usuario>" -LogonType Interactive
Register-ScheduledTask -TaskName "dbm-x64t" -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName "dbm-x64t"
for ($i = 0; $i -lt 60; $i++) { Start-Sleep 3; if ((Get-Content x64at.txt -EA 0) -match 'FIN') { break } }
"--- x64 1024 (driver de diagnostico)"; Get-Content x64at.txt -EA 0 | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
