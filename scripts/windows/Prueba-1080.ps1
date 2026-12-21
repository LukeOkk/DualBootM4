$ErrorActionPreference='Stop'
$dir="$env:USERPROFILE\dbm-windows\build\AppleDisplayExt-20261218-085531\AppleDisplayExt"
$cc=Get-ChildItem "$env:USERPROFILE\dbm-windows\toolchain\llvm-*\bin\aarch64-w64-mingw32-clang++.exe"|Select-Object -First 1
$exe="$env:USERPROFILE\dbm\test-mode.exe"
Push-Location $dir
try {
 $s=& .\dispext_ctl.exe status
 $s|Select-Object -First 8
 if(!($s -match '\(STREAMING\)')){throw 'HDMI sin flujo activo. Se conserva el modo de arranque.'}
 & $cc.FullName -std=c++17 -static "$PSScriptRoot\test-mode.cpp" -o $exe -luser32
 if($LASTEXITCODE){throw 'Fallo de compilacion'}
 & $exe
 "Resultado $LASTEXITCODE"
} finally {Pop-Location}
