$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'; Set-Location C:\Users\<usuario>\dbm
foreach ($t in @(@('aarch64',''),@('x86_64','-x64'))) {
  & "$b\$($t[0])-w64-mingw32-clang++.exe" -O2 -static -o "dx11-tri$($t[1]).exe" dx11-tri.cpp -ld3d11 -ldxgi 2>&1 | select -First 5
  if ($t[1]) {
    & "$b\$($t[0])-w64-mingw32-clang++.exe" -O2 -static -o "dx11-clear$($t[1]).exe" dx11-clear.cpp -ld3d11 -ldxgi 2>&1 | select -First 5
    & "$b\$($t[0])-w64-mingw32-clang.exe" -O2 -static -o "vk-fill$($t[1]).exe" vk-fill.c -lvulkan-1 2>&1 | select -First 5
  }
}
Get-ChildItem dx11-*.exe, vk-fill*.exe | % { $_.Name + ' ' + $_.Length }
