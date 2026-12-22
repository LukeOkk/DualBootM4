# Heartbeat for the audio test: every 30 s, one line with flush to disk and the same list to the Deck.
# Read-only: reads T8132Status from the registry, touches nothing in NTAS0081.
param([int]$Minutos = 60)
$f = 'C:\Users\<usuario>\dbm-windows\resultados\latido-audio.txt'
$k = 'HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI\NTAS0081\0\Device Parameters'
$fin = (Get-Date).AddMinutes($Minutos)
while ((Get-Date) -lt $fin) {
    $s = (Get-ItemProperty $k -ErrorAction SilentlyContinue).T8132Status
    if ($s -and $s.Length -ge 0x1f4) {
        $a = 'fr={0} und={1} cout={2} starts={3} run=0x{4:x}' -f [BitConverter]::ToUInt32($s,0xf8), [BitConverter]::ToUInt32($s,0x108),
            [BitConverter]::ToUInt32($s,0x1a8), [BitConverter]::ToUInt32($s,0x1e8), [BitConverter]::ToUInt32($s,0x1f0)
    } else { $a = 'sin T8132Status' }
    $l = '{0} vivo {1}' -f (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'), $a
    Add-Content -Path $f -Value $l -Encoding ascii
    Write-VolumeCache C
    try { Invoke-WebRequest -UseBasicParsing -Method Put -Body ([Text.Encoding]::ASCII.GetBytes((Get-Content $f -Tail 120) -join "`n")) -Uri 'http://<IP-DEL-PORTATIL>:8770/entrada/latido-windows.txt' -TimeoutSec 8 | Out-Null } catch {}
    Start-Sleep 30
}
