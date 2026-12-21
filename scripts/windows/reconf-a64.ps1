# Reconfigura los dos directorios ARM64 con el entorno del toolchain del proyecto (el de toolchain\mesa\build.ps1).
$w = 'C:\Users\<usuario>\dbm-windows'; Set-Location $w
$env:Path = "$w\toolchain\mesa\venv\Scripts;$w\toolchain\mesa\winflexbison;$w\toolchain\msys64\clangarm64\bin;$w\toolchain\msys64\usr\bin;$env:Path"
$env:CC = 'clang'; $env:CXX = 'clang++'
$env:PKG_CONFIG_PATH = "$w\toolchain\msys64\clangarm64\lib\pkgconfig;$w\toolchain\msys64\clangarm64\share\pkgconfig"
'clang: ' + (Get-Command clang).Source; 'llvm-config: ' + (Get-Command llvm-config -EA 0).Source; 'ninja: ' + (Get-Command ninja -EA 0).Source; 'meson: ' + (Get-Command meson -EA 0).Source
foreach ($d in 'mesa-out-g16-d3d','mesa-out') {
  & $env:ComSpec /c "meson setup --reconfigure --clearcache $d mesa-src > C:\Users\<usuario>\dbm\reconf-$d.log 2>&1"; "$d reconf rc=$LASTEXITCODE"
  Select-String -Path "C:\Users\<usuario>\dbm\reconf-$d.log" -Pattern 'llvm-config found|Found pkg-config|Library regex|ERROR' | % { $_.Line.Substring(0, [Math]::Min(160, $_.Line.Length)) }
}
