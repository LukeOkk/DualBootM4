Set-Location C:\Users\<usuario>\dbm
$ErrorActionPreference = 'Continue'
cmd /c "C:\msys64\clangarm64\bin\glslangValidator.exe -V vk-blend.vert -x -o vk-blend.vert.h 2>&1" | select -Last 1
cmd /c "C:\msys64\clangarm64\bin\glslangValidator.exe -V vk-blend.frag -x -o vk-blend.frag.h 2>&1" | select -Last 1
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
Remove-Item vk-blend.exe -EA 0
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-blend.exe vk-blend.c 2>&1" | select -Last 8
if (Test-Path vk-blend.exe) { cmd /c "vk-blend.exe 2>&1" | ? { $_ -notmatch '^MESA\[|^agxw-v6' } | select -Last 16 }
