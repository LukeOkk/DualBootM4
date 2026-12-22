param([string]$Archivo, [string]$Patron)
$b = [IO.File]::ReadAllBytes($Archivo)
$u = [Text.Encoding]::Unicode.GetString($b); $a = [Text.Encoding]::ASCII.GetString($b)
$r = [regex]('[\x20-\x7e]{0,60}(' + $Patron + ')[\x20-\x7e]{0,60}')
($r.Matches($u) + $r.Matches($a)) | % { $_.Value.Trim() } | sort -Unique | select -First 60
