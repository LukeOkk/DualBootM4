# Rescate: vuelve la imagen del arranque. No reinicia. Lo lanza la tarea DualBootM4-Volver (Ctrl+Alt+F9), como SYSTEM: vale en cualquier cuenta, también en una sin permisos de administrador.
# Con el DRR puesto la pantalla es de la gráfica y la nativa ya está apagada: esa pulsación hace lo mismo que Ctrl+Alt+P (y si nadie lo atiende, lo hace este guion), y la siguiente, ya con la pantalla normal, la apaga.
# Vale también para los arranques siguientes. sin-probar.txt: nada enciende la pantalla nativa sin preguntar antes (primera-vez.ps1, gpu-inicio.ps1). Sin Fabric ni Iomfb,
# el driver vuelve desde el próximo arranque a la salida sencilla, la de la primera prueba.
$idd = $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' }); $h = $PSScriptRoot
function Anota([string]$t) { Add-Content "$h\volver.log" "$(Get-Date -Format s) $t" -Encoding UTF8 }
$clase = "HKLM:\SYSTEM\CurrentControlSet\Control\Class\$((Get-PnpDeviceProperty -InstanceId 'ACPI\AURA8132\0' -KeyName DEVPKEY_Device_Driver -ErrorAction SilentlyContinue).Data)"
function DeLaGpu { (Get-ItemProperty $clase -ErrorAction SilentlyContinue).AgxwG16Display -eq 2 }
if ("$((Get-PnpDevice -InstanceId $idd).Status)" -ne 'OK' -and (DeLaGpu)) {
    Anota 'la pantalla es de la gráfica: pido la normal'; Start-ScheduledTask -TaskName 'DualBootM4 DRR fuera' -ErrorAction SilentlyContinue
    $fin = (Get-Date).AddSeconds(40); while ((DeLaGpu) -and (Get-Date) -lt $fin) { Start-Sleep 1 }
    if (DeLaGpu) {      # no hay sesión de administrador, o esa tarea no contesta
        Anota 'nadie la ha devuelto en 40 s: la devuelvo yo'; Set-ItemProperty $clase -Name AgxwG16Display -Type DWord -Value 1; Start-Sleep 5; Enable-PnpDevice -InstanceId $idd -Confirm:$false
        Set-Content "$(Split-Path $h)\gpu\drr\no.txt" 'Ctrl+Alt+F9: nadie atendía la pantalla de la gráfica'
    }
    Write-VolumeCache C; exit 0
}
Disable-PnpDevice -InstanceId $idd -Confirm:$false
# Si había una prueba en marcha, su pregunta ya no vale: se contestaría viendo la otra imagen. Si no se pudo apagar, la marca se queda, y con ella la red de primera-vez.ps1, que lo sigue intentando
if ("$((Get-PnpDevice -InstanceId $idd).Status)" -ne 'OK') { Remove-Item "$h\en-prueba.txt" -Force -ErrorAction SilentlyContinue }
if ((Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Enum\$idd").ConfigFlags -band 1) {
    Set-Content "$h\sin-probar.txt" 'Alguien volvió a la imagen del arranque con Ctrl+Alt+F9.' -Encoding UTF8
    Remove-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\AppleDisplayExt\Parameters' -Name Fabric, Iomfb -ErrorAction SilentlyContinue
    Anota 'apagada a mano, también para los próximos arranques'
} else { Anota 'no se pudo apagar para los próximos arranques' }
Write-VolumeCache C
