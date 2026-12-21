Set-Location C:\Users\<usuario>\dbm
$ErrorActionPreference = 'Continue'
cmd /c "C:\msys64\clangarm64\bin\glslangValidator.exe -V vk-pipemem.frag -x -o vk-pipemem.frag.h 2>&1" | select -Last 1
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-pipemem.exe vk-pipemem.c -lpsapi 2>&1" | select -Last 5
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
cmd /c "$b\x86_64-w64-mingw32-clang.exe -O2 -w -static -I C:/msys64/clangarm64/include -o vk-pipemem-x64.exe vk-pipemem.c -lpsapi 2>&1" | select -Last 5
"--- arm64 (driver 0.2.1.2)"; cmd /c "vk-pipemem.exe 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
Remove-Item x64pm.txt -EA 0
Set-Content x64pm.cmd "@echo off`r`ncd /d C:\Users\<usuario>\dbm`r`nvk-pipemem-x64.exe > x64pm.txt 2>&1`r`necho FIN >> x64pm.txt"
$a = New-ScheduledTaskAction -Execute "C:\Users\<usuario>\dbm\x64pm.cmd"
$p = New-ScheduledTaskPrincipal -UserId "<usuario>" -LogonType Interactive
Register-ScheduledTask -TaskName "dbm-x64t" -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName "dbm-x64t"
for ($i = 0; $i -lt 100; $i++) { Start-Sleep 3; if ((Get-Content x64pm.txt -EA 0) -match 'FIN') { break } }
"--- x64 (driver de diagnostico)"; Get-Content x64pm.txt -EA 0 | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
