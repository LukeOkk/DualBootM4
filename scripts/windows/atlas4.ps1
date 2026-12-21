Set-Location C:\Users\<usuario>\dbm
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
Remove-Item vk-atlas.exe -EA 0
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-atlas.exe vk-atlas.c 2>&1" | select -Last 8
"--- arm64 1024, subida WC + lastre 40 x 32 MiB"; cmd /c "vk-atlas.exe 1024 wc 40 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6: (?!explicit)' } | select -First 16
