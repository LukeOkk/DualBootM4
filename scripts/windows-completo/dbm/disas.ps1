param([string]$Start, [string]$Stop)
$b = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin'
$dll = 'C:\Users\<usuario>\dbm-windows\mesa-out-x64\src\aurora\vulkan\vulkan_aurora.dll'
& "$b\llvm-objdump.exe" -d --no-show-raw-insn --start-address=$Start --stop-address=$Stop $dll 2>&1 | Select-Object -Skip 6
