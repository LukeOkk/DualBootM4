$r = @()
$r += Get-ChildItem "C:\Program Files (x86)\Steam\userdata" -Recurse -Filter cs2_video.txt -EA 0
$r += Get-ChildItem "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\cfg" -Filter cs2_video.txt -EA 0
foreach ($f in $r) {
  $f.FullName.Replace("C:\Program Files (x86)\Steam\userdata\", "userdata\") + " " + $f.LastWriteTime.ToString("dd HH:mm")
  Select-String -Path $f.FullName -Pattern "gpu_mem_level|texture|shaderquality" | ForEach-Object { "   " + $_.Line.Trim() }
}
