$r = 'C:\Users\<usuario>\dbm-windows\x64dep'; New-Item -ItemType Directory -Force "$r\include\sys","$r\lib" | Out-Null
Copy-Item C:\Users\<usuario>\dbm\x64\mman.h "$r\include\sys\mman.h" -Force
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
& "$b\x86_64-w64-mingw32-clang.exe" -O2 -I "$r\include" -c C:\Users\<usuario>\dbm\x64\mman.c -o "$r\mman.o" 2>&1
& "$b\llvm-ar.exe" rcs "$r\lib\libmman.a" "$r\mman.o"; "ar rc=$LASTEXITCODE"
Copy-Item C:\Users\<usuario>\dbm\x64\cross-x64.ini "$r\cross-x64.ini" -Force
Get-ChildItem "$r\lib" | % { $_.Name + ' ' + $_.Length }
