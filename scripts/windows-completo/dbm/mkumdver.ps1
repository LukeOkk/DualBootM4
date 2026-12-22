$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'; Set-Location C:\Users\<usuario>\dbm
& "$b\aarch64-w64-mingw32-windres.exe" agxwumdver.rc -O coff -o agxwumdver.res.o 2>&1 | select -First 4
& "$b\aarch64-w64-mingw32-clang.exe" -O2 -shared -nostdlib '-Wl,--entry=DllMain' -o AgxwUmdVersion.dll agxwumdver.c agxwumdver.res.o -lkernel32 2>&1 | select -First 4
& "$b\aarch64-w64-mingw32-clang.exe" -O2 -w -static -o adaptadores.exe adaptadores.c -lgdi32 2>&1 | select -First 4
'stub: ' + (Get-Item AgxwUmdVersion.dll).Length + ' bytes, version ' + (Get-Item AgxwUmdVersion.dll).VersionInfo.FileVersion
