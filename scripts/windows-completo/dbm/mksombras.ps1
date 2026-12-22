$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'; Set-Location C:\Users\<usuario>\dbm
& "$b\aarch64-w64-mingw32-clang++.exe" -O2 -static -o sombras.exe sombras.cpp -ldxgi -lgdi32 2>&1 | select -First 6
(Get-Item sombras.exe).Length
