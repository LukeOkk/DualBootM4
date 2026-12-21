$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'; Set-Location C:\Users\<usuario>\dbm
foreach ($t in @(@('aarch64',''),@('x86_64','-x64'))) {
  & "$b\$($t[0])-w64-mingw32-clang++.exe" -O2 -static -o "dx11-swap$($t[1]).exe" dx11-swap.cpp -ld3d11 -ldxgi -lgdi32 -luser32 2>&1 | select -First 8
}
Get-ChildItem dx11-swap*.exe | % { $_.Name + ' ' + $_.Length }
