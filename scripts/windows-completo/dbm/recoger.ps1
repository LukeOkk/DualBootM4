$ErrorActionPreference = 'SilentlyContinue'
$g = 'C:\Program Files\Git\cmd\git.exe'; $o = 'C:\Users\<usuario>\dbm\salida-final'; Remove-Item $o -Recurse -Force; New-Item -ItemType Directory -Force $o, "$o\scripts" | Out-Null
Set-Location C:\Users\<usuario>\dbm-windows\mesa-src
& $g -c core.autocrlf=false diff --no-color 080cb044b | Out-File -Encoding ascii "$o\mesa-completo.diff"
cmd /c "`"$g`" -c core.autocrlf=false diff --no-color 080cb044b > `"$o\mesa-completo.diff`""
'diff bytes=' + (Get-Item "$o\mesa-completo.diff").Length
'sin seguimiento: ' + ((& $g status --porcelain | ? { $_ -match '^\?\?' }) -join ' | ')
& $g status --porcelain | ? { $_ -match '^\?\?' } | % { $f = $_.Substring(3).Trim('"'); if (Test-Path $f -PathType Leaf) { Copy-Item $f "$o\" } }
$ext = '.ps1', '.cmd', '.bat', '.c', '.cpp', '.h', '.rc', '.py', '.sh', '.txt', '.ini', '.inf', '.inx', '.json', '.md'
$n = 0
foreach ($d in 'C:\Users\<usuario>\dbm', 'C:\Users\<usuario>\dbm\x64', 'C:\Users\<usuario>\dbm-windows\scripts', 'C:\Users\<usuario>\dbm-windows\deck\render-20261219-200502', 'C:\Users\<usuario>\dbm-windows\x64dep') {
  Get-ChildItem $d -File | ? { $ext -contains $_.Extension.ToLower() -and $_.Length -lt 300kb -and $_.Name -notmatch 'log|\.etl|cnt-|cs2v6|salida' } | % {
    $sub = ($d -replace '^C:\\Users\\<usuario>\\', '') -replace '\\', '__'; New-Item -ItemType Directory -Force "$o\scripts\$sub" | Out-Null; Copy-Item $_.FullName "$o\scripts\$sub\"; $n++ } }
'scripts copiados=' + $n
Set-Location C:\Users\<usuario>\dbm; Remove-Item salida-final.zip -Force; Compress-Archive -Path "$o\*" -DestinationPath salida-final.zip -Force; 'zip bytes=' + (Get-Item salida-final.zip).Length
'--- paquete 0237:'
Get-ChildItem C:\Users\<usuario>\dbm-windows\deck\G16R-0237 -File | % {
  $b = [IO.File]::ReadAllBytes($_.FullName); $a = [Text.Encoding]::ASCII.GetString($b); $u = [Text.Encoding]::Unicode.GetString($b)
  $c = ([regex]::Matches($a, '(?i)<usuario>')).Count + ([regex]::Matches($u, '(?i)<usuario>')).Count
  $s = (Get-AuthenticodeSignature $_.FullName)
  $_.Name + ' ' + $_.Length + ' usuario=' + $c + ' firma=' + $s.Status + ' sujeto=' + $(if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { '-' }) }
'--- otros paquetes instalados:'
Get-WindowsDriver -Online | ? { $_.ProviderName -notmatch 'Microsoft' -and $_.OriginalFileName -match 'Apple|Aurora|aura|dcp|Agx' } | % { (Split-Path (Split-Path $_.OriginalFileName) -Leaf) + ' ' + $_.Version + ' ' + $_.ClassName } | sort -Unique
