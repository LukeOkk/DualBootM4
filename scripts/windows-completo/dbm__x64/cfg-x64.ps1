$w = 'C:\Users\<usuario>\dbm-windows'; Set-Location $w
$env:Path = "$w\x64dep\tools;$w\toolchain\mesa\venv\Scripts;$w\toolchain\mesa\winflexbison;$w\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin;$w\toolchain\msys64\clangarm64\bin;$w\toolchain\msys64\usr\bin;$env:Path"
$env:PKG_CONFIG_PATH = "$w\toolchain\msys64\clangarm64\lib\pkgconfig"
& meson configure mesa-out-x64 -Dshader-cache=enabled -Dshader-cache-default=true -Dshader-cache-max-size=2G 2>&1 | select -Last 6
"configure rc=$LASTEXITCODE"
