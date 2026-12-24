# DualBootM4: instala los drivers finales en el Windows 11 ARM64 del Mac mini M4 (J773g).
# Como administrador:  powershell -ExecutionPolicy Bypass -File instalar-drivers.ps1 [-Paso ethernet,dart,wifi,bluetooth,audio,hdmi,pantalla-idd,gpu]
#   Sin -Paso: ethernet, dart, wifi, bluetooth y audio. Un driver cuyo dispositivo no está presente se SALTA.
#   -Preparar: firma TODOS y los deja en el almacén de drivers sin exigir el dispositivo; Windows los
#   instala solo cuando el dispositivo aparezca. No crea la pantalla indirecta (IDD): eso es -Paso pantalla-idd.
param([string[]]$Paso = @('ethernet','dart','wifi','bluetooth','audio'), [switch]$Preparar)
$ErrorActionPreference = 'Stop'
$Paso = @($Paso | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
if ($Preparar) { $Paso = 'ethernet','dart','wifi','bluetooth','audio','hdmi','pantalla-idd','gpu' }
$src = Split-Path -Parent $MyInvocation.MyCommand.Path; $raiz = 'C:\ProgramData\DualBootM4'; $loc = "$raiz\instalar"
$yo = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $yo.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Hace falta PowerShell como administrador.' }
if (-not ((bcdedit /enum '{current}' | Out-String) -match 'testsigning\s+(Yes|S)')) { throw 'Windows no está en modo de prueba (testsigning).' }
if ($src -ne $loc) { New-Item -ItemType Directory -Force $loc | Out-Null; Copy-Item "$src\*" $loc -Recurse -Force }
Start-Transcript -Path "$raiz\instalar.log" -Append | Out-Null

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
          audio='ACPI\NTAS0081*'; hdmi='ACPI\AURA8182*'; 'pantalla-idd'='ACPI\AURA8182*'; gpu='ACPI\AURA8132*' }
function Firmar([string]$f) {
    $r = Set-AuthenticodeSignature -FilePath $f -Certificate $cert -HashAlgorithm SHA256
    if ($r.Status -ne 'Valid') { throw "firma de $(Split-Path $f -Leaf): $($r.Status) $($r.StatusMessage)" }
}
function EnAlmacen([string]$inf) {
    $n = [IO.Path]::GetFileName($inf); $h = (Get-FileHash $inf).Hash
    @(Get-ChildItem "$env:SystemRoot\System32\DriverStore\FileRepository" -Directory -Filter "$($n.ToLower())_arm64_*" |
        Where-Object { (Test-Path (Join-Path $_.FullName $n)) -and (Get-FileHash (Join-Path $_.FullName $n)).Hash -eq $h }).Count -gt 0
}
function VersionInf([string]$inf) { [regex]::Match([IO.File]::ReadAllText($inf), '(?im)^\s*DriverVer\s*=\s*[^,\r\n]+,\s*([\d.]+)').Groups[1].Value }

$mal = @(); $saltados = @(); $bien = @()
$presentes = @(Get-PnpDevice -PresentOnly | ForEach-Object InstanceId)
foreach ($p in $Paso) {
    try {
        $d = Get-ChildItem "$loc\drivers" -Directory | Where-Object { $_.Name -match ('^\d-' + [regex]::Escape($p) + '$') } | Select-Object -First 1
        if (-not $d) { throw 'no existe ese paso' }
        if (-not $Preparar -and -not ($presentes -like $ids[$p])) { "-- ${p}: dispositivo no presente en este arranque, lo salto"; $saltados += $p; continue }
        "== $p"
        if ($p -in 'wifi','bluetooth') {
            $fw = "$loc\firmware\$p\ntasi-wireless-firmware-install.cmd"
            if (Test-Path $fw) { & cmd.exe /c $fw; if ($LASTEXITCODE) { throw "firmware rc=$LASTEXITCODE" } }
            else { "AVISO: falta el firmware de Apple de ${p}; el driver queda puesto pero no arrancará sin él" }
        }
        $inf = (Get-ChildItem $d.FullName -Filter *.inf | Select-Object -First 1).FullName; $cat = [IO.Path]::ChangeExtension($inf, '.cat')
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
        if ($Preparar) { pnputil.exe /add-driver $inf }
        elseif ($p -eq 'pantalla-idd' -and -not (Test-Path "$loc\devcon.exe")) { throw 'falta devcon.exe (viene en el WDK de Microsoft); cópialo junto a este guion' }
        elseif ($p -eq 'pantalla-idd' -and -not (Get-PnpDevice -InstanceId 'ROOT\DISPLAY\*' -ErrorAction SilentlyContinue)) { & "$loc\devcon.exe" install $inf 'ROOT\AppleDisplayExtIdd' }
        else { pnputil.exe /add-driver $inf /install }
        $rc = $LASTEXITCODE
        if ($rc -notin 0,1,259,3010) { throw "instalación rc=$rc" }
        if (-not (EnAlmacen $inf)) { throw "rc=$rc y no quedó en el almacén de drivers" }
        $ver = VersionInf $inf
        if (-not $Preparar -and $p -ne 'pantalla-idd') {
            $dev = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like $ids[$p] } | Select-Object -First 1
            $dv = (Get-PnpDeviceProperty -InstanceId $dev.InstanceId -KeyName DEVPKEY_Device_DriverVersion).Data
            "   ${p}: driver $dv (esperado $ver), estado $($dev.Status) $($dev.Problem)"
            if ($dv -ne $ver) { throw "el dispositivo sigue con $dv, no con $ver" }
        }
        $bien += "$p $ver"
        if ($p -eq 'audio') {
            # El jack se activa en cada arranque con las salvaguardas del propio guion (nunca en bucle).
            schtasks.exe /create /tn 'DualBootM4 Audio' /sc onstart /delay 0000:45 /ru SYSTEM /rl HIGHEST /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File $loc\dbm\audio-arranque.ps1" /f
            if ($LASTEXITCODE) { throw "tarea de audio rc=$LASTEXITCODE" }
        }
    } catch { "ERROR en ${p}: $($_.Exception.Message)"; $mal += $p }
}
"bien: $($bien -join '; ')"
if ($saltados) { "Saltados (sin dispositivo): $($saltados -join ', ')" }
$fin = if ($mal) { "CON ERRORES: $($mal -join ', ')  Registro: $raiz\instalar.log" } else { 'TODO BIEN. Reinicia Windows.' }
$fin
Stop-Transcript | Out-Null
if ($mal) { exit 1 } else { exit 0 }
