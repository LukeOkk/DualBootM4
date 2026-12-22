# DualBootM4: instala el driver de GPU (AppleAgxWddm, modo solo-render G16R) de este paquete en un
# Mac mini M4 (J773g) con Windows 11 ARM64. Ejecutar en PowerShell como administrador, desde la carpeta
# del paquete:   powershell -ExecutionPolicy Bypass -File instalar-gpu.ps1
# El paquete viene SIN firmar. Este script crea un certificado de prueba local (queda en ESTA máquina),
# firma el .sys, genera y firma el catálogo e instala con pnputil. Windows debe estar ya en modo de
# prueba (bcdedit /set testsigning on + reinicio): el script lo comprueba pero no lo cambia.
param([switch]$SoloFirmar)
$ErrorActionPreference = 'Stop'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Hace falta PowerShell como administrador.' }
if (-not ((bcdedit /enum '{current}') -match 'testsigning\s+Yes')) { Write-Warning 'Windows no está en modo de prueba (testsigning): el driver de kernel no cargará hasta activarlo y reiniciar.' }
$cn = 'CN=DualBootM4 local test (TEST ONLY)'
$cert = Get-ChildItem Cert:\LocalMachine\My | ? { $_.Subject -eq $cn -and $_.HasPrivateKey } | select -First 1
if (-not $cert) {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $cn -CertStoreLocation Cert:\LocalMachine\My -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddYears(5)
    foreach ($st in 'Root', 'TrustedPublisher') {
        $s = New-Object Security.Cryptography.X509Certificates.X509Store($st, 'LocalMachine'); $s.Open('ReadWrite')
        $s.Add((New-Object Security.Cryptography.X509Certificates.X509Certificate2 -ArgumentList @(, $cert.RawData))); $s.Close()
    }
    'certificado de prueba local creado'
}
$sys = Join-Path $dir 'AppleAgxWddm.sys'; $cat = Join-Path $dir 'AppleAgxWddm.cat'
if ((Set-AuthenticodeSignature -FilePath $sys -Certificate $cert -HashAlgorithm SHA256).Status -ne 'Valid') { throw 'No se pudo firmar el .sys' }
Remove-Item $cat -Force -EA SilentlyContinue
$tmp = Join-Path $env:TEMP ('dbm-cat-' + [guid]::NewGuid().ToString('N')); New-Item -ItemType Directory $tmp | Out-Null
Get-ChildItem $dir -File | ? { $_.Name -notmatch '^(instalar-gpu\.ps1|LEEME\.md|SHA256SUMS\.txt)$' } | % { Copy-Item $_.FullName $tmp }
New-FileCatalog -Path $tmp -CatalogFilePath $cat -CatalogVersion 2.0 | Out-Null
Remove-Item $tmp -Recurse -Force
if ((Set-AuthenticodeSignature -FilePath $cat -Certificate $cert -HashAlgorithm SHA256).Status -ne 'Valid') { throw 'No se pudo firmar el catálogo' }
'firmado: ' + (Get-AuthenticodeSignature $sys).Status + ' / ' + (Get-AuthenticodeSignature $cat).Status
if ($SoloFirmar) { return }
pnputil /add-driver (Join-Path $dir 'AppleAgxWddm.inf') /install
'Listo. Reinicia Windows: el arranque de render del G16G solo se intenta una vez por arranque.'
