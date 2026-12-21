Set-Location C:\Users\<usuario>\dbm
$ErrorActionPreference = 'Continue'
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-allocmem.exe vk-allocmem.c -lpsapi 2>&1" | select -Last 5
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
cmd /c "$b\x86_64-w64-mingw32-clang.exe -O2 -w -static -I C:/msys64/clangarm64/include -o vk-allocmem-x64.exe vk-allocmem.c -lpsapi 2>&1" | select -Last 5
"--- arm64 (driver 0.2.1.2)"; cmd /c "vk-allocmem.exe 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
Remove-Item x64am.txt -EA 0
Set-Content x64am.cmd "@echo off`r`ncd /d C:\Users\<usuario>\dbm`r`nvk-allocmem-x64.exe > x64am.txt 2>&1`r`necho FIN >> x64am.txt"
$a = New-ScheduledTaskAction -Execute "C:\Users\<usuario>\dbm\x64am.cmd"
$p = New-ScheduledTaskPrincipal -UserId "<usuario>" -LogonType Interactive
Register-ScheduledTask -TaskName "dbm-x64t" -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName "dbm-x64t"
for ($i = 0; $i -lt 100; $i++) { Start-Sleep 3; if ((Get-Content x64am.txt -EA 0) -match 'FIN') { break } }
"--- x64 (driver de diagnostico)"; Get-Content x64am.txt -EA 0 | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
