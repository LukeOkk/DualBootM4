$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
foreach ($f in 'C:\Users\<usuario>\dbm-windows\mesa-out-x64\src\gallium\targets\aurora_d3d11\AuroraD3D11.dll','C:\Users\<usuario>\dbm-windows\mesa-out-x64\src\aurora\vulkan\vulkan_aurora.dll') {
  '== ' + $f.Split('\')[-1] + ' ' + (Get-Item $f).Length
  & "$b\llvm-readobj.exe" --file-headers $f 2>&1 | Select-String 'Machine:' | % Line
  & "$b\llvm-objdump.exe" -p $f 2>&1 | Select-String 'DLL Name' | % { $_.Line.Trim() } | sort -Unique
}
