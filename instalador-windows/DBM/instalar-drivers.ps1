# DualBootM4: instala los drivers finales en el Windows 11 ARM64 del Mac mini M4 (J773g).
# Como administrador:  powershell -ExecutionPolicy Bypass -File instalar-drivers.ps1 [-Paso ethernet,wifi,...]
#   Sin -Paso van todos: ethernet, dart, wifi, bluetooth, audio, hdmi, pantalla-idd, gpu, sonido-hdmi y cec.
#   Un driver cuyo dispositivo no está presente se SALTA.
#   -Preparar: firma TODOS y los deja en el almacén de drivers sin exigir el dispositivo; Windows los
#   instala solo cuando el dispositivo aparezca.
# Es para un Windows que no tiene estos drivers. Cambiar por otra versión el de la pantalla o el de la gráfica con el
# Mac en marcha lo dejaría sin imagen: en ese caso el paso da error y no toca nada.
param([string[]]$Paso, [switch]$Preparar)
$ErrorActionPreference = 'Stop'
$Paso = @($Paso | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($Preparar -or -not $Paso) { $Paso = 'ethernet','dart','wifi','bluetooth','audio','hdmi','pantalla-idd','gpu','sonido-hdmi','cec' }
$src = Split-Path -Parent $MyInvocation.MyCommand.Path; $raiz = 'C:\ProgramData\DualBootM4'; $loc = "$raiz\instalar"
$yo = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $yo.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Hace falta PowerShell como administrador.' }
if ((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control').SystemStartOptions -notmatch 'TESTSIGNING') { throw 'Windows no está en modo de prueba (testsigning).' }
if ($src -ne $loc) {
    Stop-ScheduledTask -TaskName 'dbm-memoria-juegos' -ErrorAction SilentlyContinue # en marcha no deja cambiar su programa
    New-Item -ItemType Directory -Force $loc | Out-Null; Get-ChildItem -LiteralPath $src -Force | Copy-Item -Destination $loc -Recurse -Force
}
# Con los «._archivo» que macOS deja en un disco exFAT se elegiría un INF falso, y los archivos de una ISO o un CD llegan de solo lectura y no se podrían firmar
Get-ChildItem $loc -Recurse -Force -File -Filter '._*' | Remove-Item -Force; attrib.exe -R "$loc\*" /S
Start-Transcript -Path "$raiz\instalar.log" -Append | Out-Null
# De esta carpeta salen programas que corren con todos los permisos: solo los administradores escriben en ella.
icacls.exe $raiz /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' /q
if ($LASTEXITCODE) { throw "permisos de $raiz rc=$LASTEXITCODE" }

# Windows Update bloqueado: una actualización cambiaría el kernel que AicHal lleva fijado.
$wu = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate'
foreach ($k in $wu, "$wu\AU") { if (-not (Test-Path $k)) { New-Item -Path $k -Force | Out-Null } }
Set-ItemProperty $wu DoNotConnectToWindowsUpdateInternetLocations 1 -Type DWord
Set-ItemProperty $wu WUServer 'http://127.0.0.1:9'; Set-ItemProperty $wu WUStatusServer 'http://127.0.0.1:9'
Set-ItemProperty "$wu\AU" NoAutoUpdate 1 -Type DWord; Set-ItemProperty "$wu\AU" UseWUServer 1 -Type DWord
Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\DriverSearching' SearchOrderConfig 0 -Type DWord

# Certificado de prueba de ESTA máquina (clave no exportable), de confianza solo aquí.
$cn = 'CN=DualBootM4 local test (TEST ONLY)'
$cert = Get-ChildItem Cert:\LocalMachine\My | Where-Object { $_.Subject -eq $cn -and $_.HasPrivateKey } | Select-Object -First 1
if (-not $cert) {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $cn -CertStoreLocation Cert:\LocalMachine\My -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddYears(5)
    foreach ($st in 'Root','TrustedPublisher') {
        $s = New-Object Security.Cryptography.X509Certificates.X509Store($st,'LocalMachine'); $s.Open('ReadWrite')
        $s.Add((New-Object Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList @(,$cert.RawData))); $s.Close()
    }
}
"certificado: $($cert.Thumbprint) hasta $($cert.NotAfter.ToString('yyyy-MM-dd'))"

$ids = @{ ethernet='PCI\VEN_14E4&DEV_1682*'; dart='ACPI\NTAS0011*'; wifi='PCI\VEN_14E4&DEV_4434*'; bluetooth='PCI\VEN_14E4&DEV_5F72*'
          audio='ACPI\NTAS0081*'; hdmi='ACPI\AURA8182*'; 'pantalla-idd'='ACPI\AURA8182*'; gpu='ACPI\AURA8132*'
          'sonido-hdmi'='ACPI\NTAS0013*'; cec='ACPI\AURA8182*' }
function Firmar([string]$f) {
    $r = Set-AuthenticodeSignature -FilePath $f -Certificate $cert -HashAlgorithm SHA256
    if ($r.Status -ne 'Valid') { throw "firma de $(Split-Path $f -Leaf): $($r.Status) $($r.StatusMessage)" }
}
function EnAlmacen([string]$inf) {
    $n = [IO.Path]::GetFileName($inf); $h = (Get-FileHash $inf).Hash
    @(Get-ChildItem "$env:SystemRoot\System32\DriverStore\FileRepository" -Directory -Filter "$($n.ToLower())_arm64_*" |
        Where-Object { (Test-Path (Join-Path $_.FullName $n)) -and (Get-FileHash (Join-Path $_.FullName $n)).Hash -eq $h }).Count -gt 0
}
function Programa([string]$exe, [string]$que) {
    & "$loc\programas\$exe" $que | ForEach-Object { "   $_" }
    if ($LASTEXITCODE) { throw "$exe $que rc=$LASTEXITCODE" }
}
function VersionInf([string]$inf) { [regex]::Match([IO.File]::ReadAllText($inf), '(?im)^\s*DriverVer\s*=\s*[^,\r\n]+,\s*([\d.]+)').Groups[1].Value }
function Indirecta { Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains 'ROOT\AppleDisplayExtIdd' } | Select-Object -First 1 }
# La versión que ya está funcionando para un paso, o nada
function EnMarcha([string]$p) {
    $x = if ($p -eq 'pantalla-idd') { Indirecta } else { Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like $ids[$p] } | Select-Object -First 1 }
    if ($x -and "$($x.Status)" -eq 'OK') { (Get-PnpDeviceProperty -InstanceId $x.InstanceId -KeyName DEVPKEY_Device_DriverVersion).Data }
}

$mal = @(); $saltados = @(); $bien = @()
$presentes = @(Get-PnpDevice -PresentOnly | ForEach-Object InstanceId)
foreach ($p in $Paso) {
    try {
        $d = Get-ChildItem "$loc\drivers" -Directory | Where-Object { $_.Name -match ('^\d-' + [regex]::Escape($p) + '$') } | Select-Object -First 1
        if (-not $d -and $p -ne 'cec') { throw 'no existe ese paso' }
        if (-not $Preparar -and -not ($presentes -like $ids[$p])) { "-- ${p}: dispositivo no presente en este arranque, lo salto"; $saltados += $p; continue }
        "== $p"
        if ($p -eq 'cec') { Programa 'cec.exe' 'instalar'; $bien += 'cec'; continue } # un servicio, sin driver
        if ($p -in 'wifi','bluetooth') {
            $fw = "$loc\firmware\$p\ntasi-wireless-firmware-install.cmd"
            if (Test-Path $fw) { & cmd.exe /c $fw; if ($LASTEXITCODE) { throw "firmware rc=$LASTEXITCODE" } }
            else { "AVISO: falta el firmware de Apple de ${p}; el driver queda puesto pero no arrancará sin él" }
        }
        $inf = (Get-ChildItem $d.FullName -Filter *.inf | Select-Object -First 1).FullName; $cat = [IO.Path]::ChangeExtension($inf, '.cat'); $ver = VersionInf $inf
        if ($p -eq 'pantalla-idd' -or (-not $Preparar -and $p -in 'hdmi','gpu')) {
            $ya = EnMarcha $p; if ($ya -and $ya -ne $ver) { throw "ya funciona la versión ${ya}: cambiarla por la $ver con el Mac en marcha lo dejaría sin imagen" }
        }
        if ($p -eq 'gpu') {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$($d.FullName)\instalar-gpu.ps1" -SoloFirmar
            if ($LASTEXITCODE) { throw "firma de la GPU rc=$LASTEXITCODE" }
        } else {
            Remove-Item $cat -Force -ErrorAction SilentlyContinue
            Get-ChildItem "$($d.FullName)\*" -Include *.sys,*.dll | ForEach-Object { Firmar $_.FullName }
            $tmp = Join-Path $env:TEMP ('dbm-' + [guid]::NewGuid().ToString('N')); New-Item -ItemType Directory $tmp | Out-Null
            Get-ChildItem $d.FullName -File | Copy-Item -Destination $tmp
            New-FileCatalog -Path $tmp -CatalogFilePath $cat -CatalogVersion 2.0 | Out-Null; Remove-Item $tmp -Recurse -Force
            Firmar $cat
        }
        if ($p -eq 'pantalla-idd') {
            $ajustes = 'HKLM:\SOFTWARE\DualBootM4\Idd'; if (-not (Test-Path $ajustes)) { New-Item -Path $ajustes -Force | Out-Null }
            Set-ItemProperty $ajustes Ddc 1 -Type DWord; Set-ItemProperty $ajustes Hdr 1 -Type DWord
            $sin = "$loc\dbm\hdmi\sin-probar.txt"; $x = Indirecta
            # con otra pantalla virtual instalada, la nuestra no es la 0000: los guiones de dbm leen aquí cuál es
            if ($x -and -not (Test-Path $sin)) { Set-ItemProperty $ajustes Instancia $x.InstanceId -Type String; pnputil.exe /add-driver $inf /install; $rc = $LASTEXITCODE }
            else {
                # Nace apagada: la enciende dbm\hdmi\primera-vez.ps1 al iniciar sesión, pregunta si se ve y, si nadie contesta, vuelve sola a la
                # imagen del arranque. Sin eso habría dos pantallas, y la contraseña podría salir en la que no se ve.
                # Esperar=1 solo mientras se crea: el monitor nativo no aparece hasta que ya está apagada.
                Set-Content $sin 'Nadie ha dicho todavía que la pantalla HDMI nativa se ve bien. Lo borra primera-vez.ps1.' -Encoding UTF8
                Set-ItemProperty $ajustes Esperar 1 -Type DWord
                if ($x) { pnputil.exe /add-driver $inf /install } else { & "$loc\programas\dispext_ctl.exe" install-root 'ROOT\AppleDisplayExtIdd' $inf }; $rc = $LASTEXITCODE
                $x = Indirecta; $marcas = 0
                if ($x) {
                    Set-ItemProperty $ajustes Instancia $x.InstanceId -Type String
                    try { Disable-PnpDevice -InstanceId $x.InstanceId -Confirm:$false } catch { "   apagarla: $($_.Exception.Message)" }
                    $marcas = [int](Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Enum\$($x.InstanceId)").ConfigFlags
                }
                if ($rc -notin 0,259,3010 -or -not $x) { throw "no se pudo crear la pantalla indirecta rc=$rc" }
                if (-not ($marcas -band 1)) { throw 'la pantalla indirecta no quedó apagada para el próximo arranque' }
                Set-ItemProperty $ajustes Esperar 0 -Type DWord
            }
        }
        elseif ($Preparar) { pnputil.exe /add-driver $inf; $rc = $LASTEXITCODE }
        else { pnputil.exe /add-driver $inf /install; $rc = $LASTEXITCODE }
        if ($rc -notin 0,259,3010) { throw "instalación rc=$rc" }
        if (-not (EnAlmacen $inf)) { throw "rc=$rc y no quedó en el almacén de drivers" }
        if (-not $Preparar -and $p -ne 'pantalla-idd') {
            $dev = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like $ids[$p] } | Select-Object -First 1
            $dv = (Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName DEVPKEY_Device_DriverVersion).Data
            "   ${p}: driver $dv (esperado $ver), estado $($dev.Status) $($dev.Problem)"
            if ($dv -ne $ver) { throw "el dispositivo sigue con $dv, no con $ver" }
        }
        if ($p -eq 'audio') {
            # El jack se activa en cada arranque con las salvaguardas del propio guion (nunca en bucle).
            schtasks.exe /create /tn 'DualBootM4 Audio' /sc onstart /delay 0000:45 /ru SYSTEM /rl HIGHEST /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File $loc\dbm\audio-arranque.ps1" /f
            if ($LASTEXITCODE) { throw "tarea de audio rc=$LASTEXITCODE" }
        }
        if ($p -eq 'gpu') {
            # Sin esto Windows rechaza la gráfica al encenderla (suceso 549, código 43). Se lee al arrancar. El nombre lleva la errata de Microsoft.
            Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' DisableAutoAcpiPostDeivce 1 -Type DWord
            # dbm\gpu\rearmar.ps1 mira la fecha de este archivo: hasta el arranque siguiente no enciende la gráfica
            $pf = "$loc\dbm\gpu\post-fijo.txt"; if (-not (Test-Path $pf)) { Set-Content $pf 'Para volver: borrar DisableAutoAcpiPostDeivce de HKLM\SYSTEM\CurrentControlSet\Control\GraphicsDrivers.' -Encoding ASCII }
        }
        $bien += "$p $ver"
    } catch { "ERROR en ${p}: $($_.Exception.Message)"; $mal += $p }
}
if ($bien -match '^(hdmi|pantalla-idd|gpu|sonido-hdmi) ') {
    '== arranque (tareas, iconos y energía)'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$loc\dbm\poner-arranque.ps1"
    if ($LASTEXITCODE) { "ERROR en arranque: rc=$LASTEXITCODE"; $mal += 'arranque' } else { $bien += 'arranque' }
}
"bien: $($bien -join '; ')"
if ($saltados) { "Saltados (sin dispositivo): $($saltados -join ', ')" }
$fin = if ($mal) { "CON ERRORES: $($mal -join ', ')  Registro: $raiz\instalar.log" } elseif (-not $bien) { 'NO SE HA INSTALADO NADA: no está presente ningún dispositivo de esa lista.' } else { 'TODO BIEN. Reinicia Windows.' }
$fin
Stop-Transcript | Out-Null
if ($mal -or -not $bien) { exit 1 } else { exit 0 }
