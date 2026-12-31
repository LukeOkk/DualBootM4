# Qué programas pueden usar la gráfica con Direct3D 11 y 12. Los demás dibujan con el procesador. Como administrador:
#   sin nada                 dice la lista
#   -Programa juego.exe      lo añade. También vale un trozo de la carpeta entre barras, como \Juegos\
#   -Programa juego.exe -Quita   lo retira.   El cambio vale para la próxima vez que se abra el programa
param([string]$Programa, [switch]$Quita)
$ErrorActionPreference = 'Stop'; $k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\' + (Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver).Data
if ($Programa -match '[;:"=]' -or ($Programa -and $Programa -notmatch '^(\\.+\\|[^\\/]+\.exe)$')) { throw 'escribe el nombre del programa (juego.exe) o un trozo de su carpeta entre barras (\Juegos\)' }
foreach ($n in 'AgxwFirstDrawExes', 'AgxwD3D12Exes') {
    $l = @("$((Get-Item $k).GetValue($n))" -split ';' | Where-Object { $_ })
    if ($Programa) {
        $l = @($l | Where-Object { ($_ -split ':')[0] -ne $Programa }); if (-not $Quita) { $l += $Programa }
        if (-not $l) { throw 'la lista no puede quedar vacía: sin ella entran todos los programas' }
        Set-ItemProperty $k -Name $n -Type String -Value ($l -join ';')
    }
    "$(if ($n -eq 'AgxwD3D12Exes') { 'Direct3D 12' } else { 'Direct3D 11' }): $(@($l | ForEach-Object { ($_ -split ':')[0] }) -join '  ')"
}
