Set-Location C:\Users\<usuario>\dbm
$ErrorActionPreference = 'Continue'
cmd /c "C:\msys64\clangarm64\bin\glslangValidator.exe -V vk-tex.comp -x -o vk-tex.spv.h 2>&1"
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -o vk-tex.exe vk-tex.c 2>&1"
if (Test-Path vk-tex.exe) { cmd /c "vk-tex.exe 2>&1" | ? { $_ -notmatch '^MESA\[1\]' } | select -Last 12 }
