$c = Get-ChildItem C:\Users\<usuario>\AppData\Local\mesa_shader_cache -Recurse -File -EA 0 | Measure-Object Length -Sum
"cache: " + $c.Count + " archivos " + [int]($c.Sum / 1MB) + " MB"
Get-Content C:\Users\<usuario>\dbm\cs2long.txt | Select-Object -Index 3,10,20,35 | ForEach-Object { ($_ -replace 'pagesIn/s=\d+ ', '') }
if (Test-Path C:\Users\<usuario>\dbm\vkerr.txt) { "vkerr lineas: " + (Get-Content C:\Users\<usuario>\dbm\vkerr.txt).Count; Get-Content C:\Users\<usuario>\dbm\vkerr.txt | Select-Object -Last 3 }
$con = Get-ChildItem "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\console.log" -EA 0
if ($con) { "console.log " + $con.LastWriteTime.ToString("HH:mm:ss") + " " + $con.Length; Get-Content $con.FullName -Tail 6 }
