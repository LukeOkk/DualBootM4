$s = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -EA 0).SteamPath; if (-not $s) { $s = (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam' -EA 0).InstallPath }
"steam=$s"
$libs = @($s) + (Select-String -Path "$s\steamapps\libraryfolders.vdf" -Pattern '"path"\s+"([^"]+)"' -EA 0 | % { $_.Matches[0].Groups[1].Value -replace '\\\\','\' })
foreach ($l in $libs | select -Unique) { $c = Join-Path $l 'steamapps\common\Counter-Strike Global Offensive'; if (Test-Path $c) { "cs2=$c"; Get-ChildItem "$c\game\bin\win64\cs2.exe" -EA 0 | % { 'exe ' + $_.Length } } }
Get-Process steam*, cs2 -EA 0 | % { $_.Id, $_.ProcessName, $_.SessionId -join ' ' }
query user 2>&1
