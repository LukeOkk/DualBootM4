# Deriva build-g16r-h10.ps1 de h9: añade -VkA64 para empaquetar el Vulkan ARM64 compilado del árbol (en vez del upstream fijado).
$d = 'C:\Users\<usuario>\dbm-windows\deck\render-20261219-200502'
$t = [IO.File]::ReadAllText("$d\build-g16r-h9.ps1")
$a = "    [string]`$X64 = 'C:\Users\<usuario>\dbm-windows\mesa-out-x64',"
if (-not $t.Contains($a)) { throw 'ancla de parámetros' }
$t = $t.Replace($a, $a + "`r`n    [string]`$VkA64 = '',")
$b = 'Move-Item "$Out\vulkan_aurora.dll" "$Out\vulkan_aurora_a64.dll"'
if (-not $t.Contains($b)) { throw 'ancla Move-Item' }
$t = $t.Replace($b, $b + "`r`nif (`$VkA64) { Copy-Item `$VkA64 `"`$Out\vulkan_aurora_a64.dll`" -Force }")
[IO.File]::WriteAllText("$d\build-g16r-h10.ps1", $t)
(Select-String -Path "$d\build-g16r-h10.ps1" -Pattern 'VkA64').Count
