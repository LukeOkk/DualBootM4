# Enciende la GPU tambien cuando el Mac arranca solo, sin el portatil. Ejecutar como administrador.
#   Sin opciones: aplica el cambio y deja copia.   -Quita: vuelve a los guiones de antes.
# Sin portatil, Aura enciende la grafica antes de Windows y solo entonces aparece ACPI\AURA8132:
# la corriente cuenta desde el arranque. Con el portatil respondiendo todo sigue como antes.
param([switch]$Quita, [string]$Raiz = 'C:\ProgramData\DualBootM4\instalar\dbm', [string]$Aviso = 'C:\ProgramData\DualBootM4\sin-portatil.txt')
$ErrorActionPreference = 'Stop'
$cambios = @(
    @{ f = "$Raiz\hdmi\comun.ps1"
       a = "function Assert-Enlace {"
       b = "function Sin-Portatil {`n    if (-not (Test-Path 'C:\ProgramData\DualBootM4\sin-portatil.txt')) { return `$false }`n    try { `$null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 `"`$Portatil/enlace.txt`"; `$false } catch { `$true }`n}`nfunction Assert-Enlace {`n    if (Sin-Portatil) { Write-Paso 'enlace: arranque sin portatil'; return }" },
    @{ f = "$Raiz\gpu\rearmar.ps1"
       a = "`$w = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 `"`$Portatil/gpu/encendida.txt`""
       b = "`$w = if (Sin-Portatil) { @{ Content = 'encendida {0:HH:mm:ss} aura {1}' -f `$ini, [int][Math]::Floor(((Get-Date) - `$ini).TotalSeconds - 1) } } else { Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 `"`$Portatil/gpu/encendida.txt`" }" }
)
$lat = [Text.Encoding]::GetEncoding(28591)      # byte a byte: no toca el resto del fichero
foreach ($c in $cambios) {
    $copia = "$($c.f).antes-sin-portatil"
    if ($Quita) { if (Test-Path $copia) { Copy-Item $copia $c.f -Force; Remove-Item $copia; "vuelto: $($c.f)" }; continue }
    $t = [IO.File]::ReadAllText($c.f, $lat)
    if ($t.Contains('Sin-Portatil')) { "ya estaba: $($c.f)"; continue }
    if (($t.Split([string[]]@($c.a), 'None').Count - 1) -ne 1) { throw "no reconozco $($c.f): no lo toco" }
    $n = $t.Replace($c.a, $c.b); $e = $null
    [void][Management.Automation.Language.Parser]::ParseInput($n, [ref]$null, [ref]$e)
    if ($e) { throw "el cambio no seria valido en $($c.f): $($e[0].Message)" }
    Copy-Item $c.f $copia; [IO.File]::WriteAllText($c.f, $n, $lat); "cambiado: $($c.f)"
}
if ($Quita) { Remove-Item $Aviso -ErrorAction SilentlyContinue; 'Quitado.'; exit 0 }
Set-Content $Aviso 'Aura enciende la grafica: no hace falta el portatil' -Encoding ascii
'Listo. Unos 5 minutos despues de cada arranque la GPU se enciende sola (la pantalla parpadea).'
