Set-Location C:\Users\<usuario>\dbm
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vmscan.exe vmscan.c -lpsapi 2>&1" | select -Last 5
$p = Get-Process steamwebhelper -EA 0 | Select-Object -First 1
cmd /c "vmscan.exe $($p.Id) 2>&1"
