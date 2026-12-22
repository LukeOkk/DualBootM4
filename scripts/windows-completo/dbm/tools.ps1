$b = 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d'
Get-ChildItem $b -Recurse -Include mesa_clc.exe,vtn_bindgen2.exe,asahi_clc.exe,aurora_clc.exe,*_clc.exe -EA 0 | % { $_.FullName.Replace($b,'') + ' ' + $_.Length }
Get-ChildItem C:\Users\<usuario>\dbm-windows\toolchain\msys64\clangarm64\include\sys\mman.h,C:\msys64\clangarm64\include\sys\mman.h -EA 0 | % FullName
Get-ChildItem C:\Users\<usuario>\dbm-windows\toolchain\mesa -EA 0 | % Name
