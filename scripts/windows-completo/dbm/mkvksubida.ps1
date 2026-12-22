Set-Location C:\Users\<usuario>\dbm
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
$inc = (Get-ChildItem C:\msys64\clangarm64\include\vulkan\vulkan.h -EA 0 | select -First 1).Directory.Parent.FullName
& "$b\x86_64-w64-mingw32-clang.exe" -O2 -w -static -I $inc -o vk-subida-x64.exe vk-subida.c 2>&1 | select -First 8
& "$b\aarch64-w64-mingw32-clang.exe" -O2 -w -static -I $inc -o vk-subida.exe vk-subida.c 2>&1 | select -First 8
Get-ChildItem vk-subida*.exe | % { $_.Name + ' ' + $_.Length }
