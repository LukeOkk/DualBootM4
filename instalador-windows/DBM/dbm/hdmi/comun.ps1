# Registro escrito al disco en cada linea (un corte no lo borra) y control del enlace con la portatil.
$script:RegistroPaso = Join-Path $PSScriptRoot ("paso-{0:yyyyMMdd-HHmmss}.log" -f (Get-Date))
function Write-Paso([string]$t) {
    $l = '{0:HH:mm:ss.fff} {1}' -f (Get-Date), $t; Write-Host $l
    $b = [Text.Encoding]::UTF8.GetBytes($l + "`r`n")
    $f = New-Object IO.FileStream($script:RegistroPaso, [IO.FileMode]::Append, [IO.FileAccess]::Write, [IO.FileShare]::Read, 4096, [IO.FileOptions]::WriteThrough)
    try { $f.Write($b, 0, $b.Length); $f.Flush($true) } finally { $f.Close() }
}
# El portatil que arranca el Mac y sabe si la grafica tiene corriente: la direccion de portatil.txt o, si no existe, su nombre en la red
$script:Portatil = "http://$(if (Test-Path 'C:\ProgramData\DualBootM4\portatil.txt') { "$(Get-Content 'C:\ProgramData\DualBootM4\portatil.txt' -TotalCount 1)".Trim() } else { 'dualbootm4.local' }):8770"
# Espera un latido reciente (n < 10); si el enlace esta caido o el dato es viejo, no sigue.
function Assert-Enlace {
    $fin = (Get-Date).AddSeconds(50); $antes = ''
    do {
        try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "$Portatil/enlace.txt" }
        catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { Write-Paso 'enlace: el portatil contesta, pero no dice nada del enlace: sigo'; return }; throw }
        $t = $r.Content.Trim()
        if ($t -notmatch '^vivo (\d\d:\d\d:\d\d) (\d+)$') { throw "enlace: $t. No instalo nada." }
        $n = [int]$Matches[2]; $edad = [Math]::Abs(((Get-Date) - [datetime]::ParseExact($Matches[1], 'HH:mm:ss', $null)).TotalSeconds)
        # los relojes de los dos equipos pueden no coincidir: tambien vale que la hora del latido avance de una pregunta a otra
        if ($n -lt 10 -and ($edad -lt 15 -or ($antes -and $antes -ne $Matches[1]))) { Write-Paso "enlace: $t"; return }; $antes = $Matches[1]
        Start-Sleep 1
    } while ((Get-Date) -lt $fin)
    throw "enlace sin latido reciente: $t. No instalo nada."
}
