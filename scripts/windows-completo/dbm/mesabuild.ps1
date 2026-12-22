foreach ($d in 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d','C:\Users\<usuario>\dbm-windows\mesa-out') {
  if (Test-Path "$d\build.ninja") { "$d build.ninja " + (Get-Item "$d\build.ninja").LastWriteTime; Select-String -Path "$d\build.ninja" -Pattern 'AuroraD3D11.dll' -List | % { $_.Line.Substring(0,[Math]::Min(200,$_.Line.Length)) } }
}
Get-ChildItem C:\msys64\clangarm64\bin\ninja.exe,C:\msys64\clangarm64\bin\meson*,C:\msys64\usr\bin\bash.exe -EA 0 | % FullName
(Get-Content 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d\meson-info\intro-buildoptions.json' -EA 0 -TotalCount 1).Length
