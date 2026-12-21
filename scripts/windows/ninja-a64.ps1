# Compila las variantes ARM64 nativas del driver de usuario desde mesa-src (mismo entorno que toolchain\mesa\build.ps1,
# más LIBRARY_PATH para -lregex). NO lanzar ninja desde el bash de C:\msys64: mezcla dos MSYS2 y rompe las cabeceras de libc++.
$w = 'C:\Users\<usuario>\dbm-windows'; Set-Location $w
$env:Path = "$w\toolchain\mesa\venv\Scripts;$w\toolchain\mesa\winflexbison;$w\toolchain\msys64\clangarm64\bin;$w\toolchain\msys64\usr\bin;$env:Path"
$env:CC = 'clang'; $env:CXX = 'clang++'
$env:PKG_CONFIG_PATH = "$w\toolchain\msys64\clangarm64\lib\pkgconfig;$w\toolchain\msys64\clangarm64\share\pkgconfig"
$env:LIBRARY_PATH = "$w\toolchain\msys64\clangarm64\lib"
& $env:ComSpec /c "ninja -C mesa-out -j8 -k 10 src/aurora/vulkan/vulkan_aurora.dll > C:\Users\<usuario>\dbm\ninja-a64-vk.log 2>&1"; "vk rc=$LASTEXITCODE"
& $env:ComSpec /c "ninja -C mesa-out-g16-d3d -j8 -k 10 src/gallium/targets/aurora_d3d11/AuroraD3D11.dll > C:\Users\<usuario>\dbm\ninja-a64-d3d.log 2>&1"; "d3d11 rc=$LASTEXITCODE"
foreach ($l in 'ninja-a64-vk.log','ninja-a64-d3d.log') { Select-String -Path "C:\Users\<usuario>\dbm\$l" -Pattern 'error:|FAILED' | select -First 6 | % { $_.Line.Substring(0, [Math]::Min(220, $_.Line.Length)) }; Get-Content "C:\Users\<usuario>\dbm\$l" -Tail 1 }
foreach ($f in "$w\mesa-out\src\aurora\vulkan\vulkan_aurora.dll","$w\mesa-out-g16-d3d\src\gallium\targets\aurora_d3d11\AuroraD3D11.dll") { if (Test-Path $f) { $i = Get-Item $f; $i.Name + ' ' + $i.Length + ' ' + $i.LastWriteTime.ToString('MM-dd HH:mm') + ' diag=' + [bool](Select-String -Path $f -Pattern 'hkmem.txt','layout.txt','evict.txt' -SimpleMatch -List) } else { 'FALTA ' + $f } }
