Set-Location C:\Users\<usuario>\dbm
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
cmd /c "$b\x86_64-w64-mingw32-clang.exe -O2 -w -static -I C:/msys64/clangarm64/include -o vk-blend-x64.exe vk-blend.c 2>&1" | select -Last 3
Remove-Item x64tests.txt -EA 0
$a = New-ScheduledTaskAction -Execute "C:\Users\<usuario>\dbm\x64tests.cmd"
$p = New-ScheduledTaskPrincipal -UserId "<usuario>" -LogonType Interactive
Register-ScheduledTask -TaskName "dbm-x64t" -Action $a -Principal $p -Force | Out-Null
Start-ScheduledTask -TaskName "dbm-x64t"
for ($i = 0; $i -lt 40; $i++) { Start-Sleep 3; if ((Get-Content x64tests.txt -EA 0) -match 'FIN') { break } }
Get-Content x64tests.txt -EA 0 | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
