Set-Location C:\Users\<usuario>\dbm
Get-Process cs2 -EA 0 | Stop-Process -Force; Start-Sleep 8
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
Remove-Item vk-atlas.exe -EA 0
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-atlas.exe vk-atlas.c 2>&1" | select -Last 8
"--- arm64 1024 (0.2.1.2)"; cmd /c "vk-atlas.exe 1024 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' }
"--- arm64 1024 nocompress"; $env:ASAHI_MESA_DEBUG = 'nocompress'; cmd /c "vk-atlas.exe 1024 2>&1" | ? { $_ -match 'parciales|RESULTADO' }
