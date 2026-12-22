Get-ChildItem $env:LOCALAPPDATA -Directory -EA 0 | ? { $_.Name -match "mesa" } | % FullName
Get-ChildItem (Join-Path $env:LOCALAPPDATA "mesa_shader_cache*") -Recurse -File -EA 0 | Measure-Object Length -Sum | % { "" + $_.Count + " archivos " + [int]($_.Sum/1MB) + " MB" }
