$b = 'C:\Users\<usuario>\dbm-windows\mesa-out-g16-d3d'
'traza en DLL: ' + [bool](Select-String -Path "$b\src\gallium\targets\aurora_d3d11\AuroraD3D11.dll" -Pattern 'DBM screen_d3dkmt' -SimpleMatch -List)
Select-String -Path "$b\build.ninja" -Pattern 'agx_device_d3dkmt\.c' | select -First 4 | % { $_.Line.Substring(0, [Math]::Min(200, $_.Line.Length)) }
