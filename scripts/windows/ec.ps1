$t = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64'
Get-ChildItem $t | % Name
'ec bins: ' + (Get-ChildItem "$t\bin\arm64ec-*" -EA 0).Count
Get-ChildItem "$t\bin\arm64ec-*clang*" -EA 0 | select -First 3 | % Name
'x86_64 bins: ' + (Get-ChildItem "$t\bin\x86_64-*" -EA 0).Count
Set-Content $env:TEMP\t.c 'int f(int x){return x+1;}'
& "$t\bin\clang.exe" --target=arm64ec-w64-mingw32 -c $env:TEMP\t.c -o $env:TEMP\t.o 2>&1; "rc=$LASTEXITCODE"
