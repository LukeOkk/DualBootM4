Set-Location C:\Users\<usuario>\dbm
$ErrorActionPreference = 'Continue'
cmd /c "C:\msys64\clangarm64\bin\glslangValidator.exe -V vk-swz.comp -x -o vk-swz.spv.h 2>&1" | select -Last 2
$env:PATH = 'C:\msys64\clangarm64\bin;' + $env:PATH
cmd /c "C:\msys64\clangarm64\bin\clang.exe -O2 -w -o vk-swz.exe vk-swz.c 2>&1" | select -Last 5
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
cmd /c "$b\x86_64-w64-mingw32-clang.exe -O2 -w -static -I C:/msys64/clangarm64/include -o vk-swz-x64.exe vk-swz.c 2>&1" | select -Last 5
"--- arm64"; if (Test-Path vk-swz.exe) { cmd /c "vk-swz.exe 2>&1" | ? { $_ -notmatch '^MESA\[' } | select -Last 10 }
"--- x64"; if (Test-Path vk-swz-x64.exe) { cmd /c "vk-swz-x64.exe 2>&1" | ? { $_ -notmatch '^MESA\[' } | select -Last 10 }
