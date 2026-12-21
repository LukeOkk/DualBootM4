Get-ChildItem -Recurse -Filter 'libmman*' C:\msys64\clangarm64\lib, C:\Users\<usuario>\dbm-windows -EA 0 -Depth 6 | select -First 5 | % FullName
Get-ChildItem C:\Users\<usuario>\dbm-windows\*.ps1, C:\Users\<usuario>\dbm-windows\*.sh, C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d\*.ps1 -EA 0 | % FullName
