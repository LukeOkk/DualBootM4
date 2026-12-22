# Compila, firma y cataloga AuroraBcm5776xNet.sys en Windows ARM64.
# Igual que tools/internal/driver/build-aurora-bcm5776x-net-macos.sh de Glass:
# clang-cl/lld-link contra el WDK 26100.6584 fijado (paquetes NuGet), con los mismos flags.
# Firma: certificado de prueba local (LocalMachine\My), signtool + MakeCat del SDK 26100.6584.
param(
    [string]$Glass = 'C:\Users\<usuario>\dbm-windows\glass-src\Glass',
    [string]$Out = ('C:\Users\<usuario>\dbm-windows\build\aurora-bcm5776x-net-' + (Get-Date -Format 'yyyyMMdd-HHmmss')),
    [string]$DriverVer = '12/15/2026,0.1.1.0',
    [string]$Thumbprint = '<huella-certificado>'
)
$ErrorActionPreference = 'Stop'
$deps = 'C:\Users\<usuario>\dbm-windows\toolchain\deps'
$wdk = "$deps\wdk-arm64-26100.6584\package\c"
$sdk = "$deps\windows-sdk-cpp-26100.6584\package\c"
$sdkbin = "$sdk\bin\10.0.26100.0\arm64"
$llvm = 'C:\Program Files\LLVM\bin'
$cc = "$llvm\clang-cl.exe"; $ld = "$llvm\lld-link.exe"; $readobj = "$llvm\llvm-readobj.exe"
$driver = "$Glass\drivers\AuroraBcm5776xNet"
$wdkInc = "$wdk\Include\10.0.26100.0"; $sdkInc = "$sdk\Include\10.0.26100.0"
$wdkLib = "$wdk\Lib\10.0.26100.0\km\ARM64"
$wdfInc = "$wdk\Include\wdf\kmdf\1.33"; $wdfLib = "$wdk\Lib\wdf\kmdf\ARM64\1.33"
$netVer = '2.5'
$netInc = "$wdkInc\km\netcx\kmdf\adapter\$netVer"; $netShared = "$sdkInc\shared\netcx\shared\1.0"
$netLib = "$wdkLib\netcx\kmdf\adapter\$netVer"

foreach ($r in $cc, $ld, $readobj, "$netInc\netadaptercx.h", "$netLib\netadaptercxstub.lib",
    "$wdfLib\wdfdriverentry.lib", "$wdkInc\shared\acpiioct.h", "$driver\AuroraBcm5776xNet.inx",
    "$sdkbin\signtool.exe", "$sdkbin\makecat.exe") {
    if (-not (Test-Path $r)) { throw "falta: $r" }
}
New-Item -ItemType Directory -Force $Out | Out-Null
$shim = "$Out\wdk-clang-include"; New-Item -ItemType Directory -Force $shim | Out-Null
$wdm = [IO.File]::ReadAllText("$wdkInc\km\wdm.h").Replace('&##_variable', '&_variable')
[IO.File]::WriteAllText("$shim\wdm.h", $wdm)

$includes = @('/I', $shim, '/I', $wdfInc, '/I', $netInc, '/I', $netShared,
    '/I', "$wdkInc\km\crt", '/I', "$wdkInc\km", '/I', "$wdkInc\shared",
    '/I', "$sdkInc\shared", '/I', "$sdkInc\ucrt", '/I', $driver)
$flags = @('--target=aarch64-pc-windows-msvc', '/nologo', '/c', '/O2', '/Z7', '/W4', '/WX', '/kernel', '/GS-',
    '/guard:cf', '/Zl', '/clang:-mgeneral-regs-only', '/clang:-Wno-unknown-pragmas',
    '/clang:-Wno-ignored-attributes', '/clang:-Wno-nonportable-include-path',
    '/clang:-Wno-ignored-pragma-intrinsic', '/clang:-Wno-pragma-pack',
    '/clang:-Wno-microsoft-enum-forward-reference', '/clang:-Wno-visibility',
    '/clang:-Wno-deprecated-declarations', '/clang:-Wno-microsoft-anon-tag',
    '/clang:-Wno-unused-but-set-variable', '/clang:-Wno-switch',
    '/clang:-Wno-extra-tokens',
    '/D_ARM64_', '/DARM64', '/D_WIN64', '/D_KERNEL_MODE', '/DPOOL_NX_OPTIN=1',
    '/DKMDF_VERSION_MAJOR=1', '/DKMDF_VERSION_MINOR=33',
    "/DNET_VERSION_MAJOR=$($netVer.Split('.')[0])", "/DNET_VERSION_MINOR=$($netVer.Split('.')[1])",
    '/DNTDDI_VERSION=0x0A000010', '/D_WIN32_WINNT=0x0A00')
$sources = 'Driver.c', 'Device.c', 'Adapter.c', 'Tx.c', 'Rx.c', 'Interrupt.c', 'Phy.c', 'hw\Bcm57765Core.c'
$objects = @()
foreach ($s in $sources) {
    $src = Join-Path $driver $s
    $obj = Join-Path $Out ([IO.Path]::GetFileNameWithoutExtension($s) + '.obj')
    & $cc @flags @includes "/Fo$obj" $src
    if ($LASTEXITCODE -ne 0) { throw "compilacion fallida: $s" }
    $objects += $obj
}
& $ld /driver /machine:arm64 /subsystem:native,10.0 /osversion:10.0 `
    /stack:0x40000 /guard:cf /nodefaultlib /tsaware:no /integritycheck `
    /merge:memcmp_=.text /merge:memcpy_=.text /merge:memmove_=.text `
    /merge:memset_=.text /section:.text,ERP /section:.rdata,RP `
    /section:.data,RWP /section:.pdata,RP /entry:FxDriverEntry `
    /debug:full /timestamp:0 "/map:$Out\AuroraBcm5776xNet.map" `
    "/out:$Out\AuroraBcm5776xNet.sys" "/pdb:$Out\AuroraBcm5776xNet.pdb" @objects `
    "$netLib\netadaptercxstub.lib" `
    "$wdfLib\wdfdriverentry.lib" "$wdfLib\wdfldr.lib" `
    "$wdkLib\ntoskrnl.lib" "$wdkLib\hal.lib" "$wdkLib\libcntpr.lib" `
    "$wdkLib\bufferoverflowfastfailk.lib"
if ($LASTEXITCODE -ne 0) { throw 'enlace fallido' }

$inf = [IO.File]::ReadAllText("$driver\AuroraBcm5776xNet.inx").Replace('$ARCH$', 'arm64')
$inf = [regex]::Replace($inf, '(?m)^DriverVer\s*=.*$', "DriverVer   = $DriverVer")
[IO.File]::WriteAllText("$Out\AuroraBcm5776xNet.inf", $inf)
Copy-Item "$driver\AuroraBcm5776xNet.cdf" "$Out\AuroraBcm5776xNet.cdf"

$headers = (& $readobj --file-headers --coff-imports "$Out\AuroraBcm5776xNet.sys") -join "`n"
if ($headers -notmatch 'IMAGE_FILE_MACHINE_ARM64' -or $headers -notmatch 'Name: WDFLDR.SYS' -or $headers -notmatch 'Name: ntoskrnl.exe') {
    throw 'maquina incorrecta o faltan importaciones KMDF/kernel'
}
if (-not (Select-String -Quiet -Path "$Out\AuroraBcm5776xNet.map" -Pattern 'gAuroraBcm5776xTelemetry')) {
    throw 'falta el simbolo de telemetria en el map'
}

& "$sdkbin\signtool.exe" sign /sm /s My /sha1 $Thumbprint /fd sha256 "$Out\AuroraBcm5776xNet.sys"
if ($LASTEXITCODE -ne 0) { throw 'firma del .sys fallida' }
Push-Location $Out
try {
    & "$sdkbin\makecat.exe" -v AuroraBcm5776xNet.cdf
    if ($LASTEXITCODE -ne 0) { throw 'makecat fallido' }
} finally { Pop-Location }
& "$sdkbin\signtool.exe" sign /sm /s My /sha1 $Thumbprint /fd sha256 "$Out\AuroraBcm5776xNet.cat"
if ($LASTEXITCODE -ne 0) { throw 'firma del .cat fallida' }
& "$sdkbin\signtool.exe" verify /pa /c "$Out\AuroraBcm5776xNet.cat" "$Out\AuroraBcm5776xNet.inf"
if ($LASTEXITCODE -ne 0) { throw 'el .inf no verifica contra el .cat' }
& "$sdkbin\signtool.exe" verify /pa /c "$Out\AuroraBcm5776xNet.cat" "$Out\AuroraBcm5776xNet.sys"
if ($LASTEXITCODE -ne 0) { throw 'el .sys no verifica contra el .cat' }
& "$sdkbin\signtool.exe" verify /pa "$Out\AuroraBcm5776xNet.sys"
if ($LASTEXITCODE -ne 0) { throw 'la firma embebida del .sys no verifica' }

Get-FileHash "$Out\AuroraBcm5776xNet.sys", "$Out\AuroraBcm5776xNet.inf", "$Out\AuroraBcm5776xNet.cat" |
    ForEach-Object { '{0}  {1}' -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } |
    Set-Content -Encoding ascii "$Out\SHA256SUMS"
Get-Content "$Out\SHA256SUMS"
"OK: $Out"
