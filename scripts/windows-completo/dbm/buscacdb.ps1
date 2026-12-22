Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\Debuggers", "C:\Program Files\Windows Kits\10\Debuggers", "C:\Program Files\WindowsApps" -Recurse -Filter cdb.exe -EA 0 | Select-Object -First 4 | % FullName
Get-ChildItem C:\Users\<usuario>\dbm-windows\toolchain -Directory | % Name
Get-ChildItem C:\Users\<usuario>\dbm-windows\toolchain -Recurse -Filter llvm-objdump.exe -EA 0 | Select-Object -First 1 | % FullName
