param([string]$Rvas)
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
$dll = 'C:\Users\<usuario>\dbm-windows\mesa-out-x64\src\aurora\vulkan\vulkan_aurora.dll'
$ib = (& "$b\llvm-readobj.exe" --file-headers $dll | Select-String 'ImageBase:' | Select-Object -First 1).Line -replace '.*ImageBase:\s*',''
"imagebase $ib"
$base = [Convert]::ToUInt64($ib.Replace('0x',''), 16)
$addrs = $Rvas.Split(' ') | % { '0x{0:x}' -f ($base + [Convert]::ToUInt64($_.Replace('0x',''),16)) }
& "$b\llvm-symbolizer.exe" --obj=$dll --functions=linkage --inlining=false $addrs 2>&1 | ? { $_ -ne '' } | % { $_ -replace '.*mesa-src[\\/]','' }
