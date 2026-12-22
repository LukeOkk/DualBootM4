# Latido para el experimento A de GPU (Deck #59): cada minuto una linea con flush a disco y la misma linea al Deck.
# Si Windows se cuelga, la ultima linea dice hasta cuando estuvo vivo.
param([int]$Minutos = 45)
$f = 'C:\Users\<usuario>\dbm-windows\resultados\latido-gpu.txt'
$k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000'
for ($i = 0; $i -lt $Minutos; $i++) {
    $o = (Get-ItemProperty $k -ErrorAction SilentlyContinue).AgxwG16BootOutcome
    $armed = if ($o) { [BitConverter]::ToUInt32($o, 4) } else { -1 }
    $stage = if ($o) { [BitConverter]::ToUInt32($o, 16) } else { -1 }
    $l = '{0} vivo boot={1} armed={2} stage={3}' -f (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'),
        (Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToUniversalTime().ToString('HH:mm:ssZ'), $armed, $stage
    Add-Content -Path $f -Value $l -Encoding ascii
    Write-VolumeCache C
    try { Invoke-WebRequest -UseBasicParsing -Method Put -Body ([Text.Encoding]::ASCII.GetBytes((Get-Content $f -Tail 60) -join "`n")) -Uri 'http://<IP-DEL-PORTATIL>:8770/entrada/latido-windows.txt' -TimeoutSec 8 | Out-Null } catch {}
    Start-Sleep 60
}
