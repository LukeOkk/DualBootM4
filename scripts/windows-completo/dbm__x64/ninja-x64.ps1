$w = 'C:\Users\<usuario>\dbm-windows'; Set-Location $w
$env:Path = "$w\x64dep\tools;$w\toolchain\msys64\clangarm64\bin;$w\toolchain\mesa\venv\Scripts;$w\toolchain\mesa\winflexbison;$w\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin;$w\toolchain\msys64\clangarm64\bin;$w\toolchain\msys64\usr\bin;$env:Path"
ninja -C mesa-out-x64 -j8 -k 30 src/gallium/targets/aurora_d3d11/AuroraD3D11.dll src/aurora/vulkan/vulkan_aurora.dll > C:\Users\<usuario>\dbm\x64\ninja.log 2>&1
"rc=$LASTEXITCODE"
Select-String -Path C:\Users\<usuario>\dbm\x64\ninja.log -Pattern 'error:|FAILED' | select -First 25 | % Line
Get-Content C:\Users\<usuario>\dbm\x64\ninja.log -Tail 3
