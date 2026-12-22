param([switch]$Ver)
$f = Get-ChildItem "C:\Program Files (x86)\Steam\userdata" -Recurse -Filter cs2_video.txt -EA 0 | Select-Object -First 1
if (-not $f) { "no hay cs2_video.txt"; return }
if (-not (Test-Path C:\Users\<usuario>\dbm\cs2_video.txt.auto)) { Copy-Item $f.FullName C:\Users\<usuario>\dbm\cs2_video.txt.auto }
$c = Get-Content $f.FullName
if (-not $Ver) {
  $set = @{ 'setting.gpu_mem_level' = '0'; 'setting.videocfg_texture_detail' = '0'; 'setting.gpu_level' = '0'; 'setting.shaderquality' = '0'; 'setting.videocfg_particle_detail' = '0'; 'setting.r_texturefilteringquality' = '0'; 'setting.msaa_samples' = '0' }
  $c = $c | % { $l = $_; foreach ($k in $set.Keys) { $pat = '("' + [regex]::Escape($k) + '"\s+)"[^"]*"'; $rep = '${1}"' + $set[$k] + '"'; if ($l -match $pat) { $l = $l -replace $pat, $rep } }; $l }
  Set-Content -Path $f.FullName -Value $c -Encoding ASCII
}
Select-String -Path $f.FullName -Pattern 'gpu_mem_level|texture_detail|gpu_level|shaderquality|particle_detail|texturefiltering|msaa_samples' | % { $_.Line.Trim() }
