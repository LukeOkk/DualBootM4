# Compila, firma y cataloga un driver de Glass en Windows ARM64, con los mismos flags que su
# tools/internal/driver/build-*-macos.sh (clang-cl/lld-link, WDK 26100.6584 en NuGet).
# Uso: build-glass-driver.ps1 -Name AppleDart|AppleBcmWifi|AppleBcmBluetooth|AuroraBcm5776xNet [-DriverVer 'mm/dd/yyyy,a.b.c.d']
param(
    [Parameter(Mandatory)][ValidateSet('AppleDart', 'AppleBcmWifi', 'AppleBcmBluetooth', 'AuroraBcm5776xNet', 'AppleAopAudio')][string]$Name,
    [string]$DriverVer,
    [string]$Glass = 'C:\Users\<usuario>\dbm-windows\glass-src\Glass',
    [string]$OutRoot = 'C:\Users\<usuario>\dbm-windows\build',
    [string]$Thumbprint = '<huella-certificado>',
[hashtable]$InfReplace = @{}
)
$ErrorActionPreference = 'Stop'
$deps = 'C:\Users\<usuario>\dbm-windows\toolchain\deps'
$wdk = "$deps\wdk-arm64-26100.6584\package\c"
$sdk = "$deps\windows-sdk-cpp-26100.6584\package\c"
$sdkbin = "$sdk\bin\10.0.26100.0\arm64"
$llvm = 'C:\Program Files\LLVM\bin'
$cc = "$llvm\clang-cl.exe"; $ld = "$llvm\lld-link.exe"; $readobj = "$llvm\llvm-readobj.exe"
$wdkInc = "$wdk\Include\10.0.26100.0"; $sdkInc = "$sdk\Include\10.0.26100.0"
$wdkLib = "$wdk\Lib\10.0.26100.0\km\ARM64"
$wdfInc = "$wdk\Include\wdf\kmdf\1.33"; $wdfLib = "$wdk\Lib\wdf\kmdf\ARM64\1.33"
$drivers = "$Glass\drivers"
$driver = "$drivers\$Name"
$netInc = "$wdkInc\km\netcx\kmdf\adapter\2.5"; $netShared = "$sdkInc\shared\netcx\shared\1.0"
$netLib = "$wdkLib\netcx\kmdf\adapter\2.5"
$wifiInc = "$wdkInc\km\wificx\1.2"; $wifiLib = "$wdkLib\wificx\1.2"

$warnOff = '/clang:-Wno-unknown-pragmas', '/clang:-Wno-ignored-attributes', '/clang:-Wno-nonportable-include-path',
    '/clang:-Wno-ignored-pragma-intrinsic', '/clang:-Wno-pragma-pack', '/clang:-Wno-microsoft-enum-forward-reference',
    '/clang:-Wno-visibility', '/clang:-Wno-deprecated-declarations', '/clang:-Wno-microsoft-anon-tag',
    '/clang:-Wno-unused-but-set-variable', '/clang:-Wno-switch'
$base = @('--target=aarch64-pc-windows-msvc', '/nologo', '/c')
$kmdf = '/D_ARM64_', '/DARM64', '/D_WIN64', '/D_KERNEL_MODE', '/DKMDF_VERSION_MAJOR=1', '/DKMDF_VERSION_MINOR=33'
$incCommon = @('/I', "$wdkInc\km\crt", '/I', "$wdkInc\km", '/I', "$wdkInc\shared", '/I', "$sdkInc\shared", '/I', "$sdkInc\ucrt", '/I', $driver)
$libsTail = "$wdfLib\wdfdriverentry.lib", "$wdfLib\wdfldr.lib", "$wdkLib\ntoskrnl.lib", "$wdkLib\hal.lib", "$wdkLib\libcntpr.lib"

switch ($Name) {
    'AppleDart' {
        $flags = $base + '/W4', '/WX', '/kernel', '/GS-', '/guard:cf', '/Zl' + $warnOff + $kmdf +
            '/DAPPLE_DART_ENABLE_DIAGNOSTICS=1', '/DDBG=1', '/DNTDDI_VERSION=0x0A000010', '/D_WIN32_WINNT=0x0A00'
        $extraInc = @('/I', $wdfInc)
        $sources = 'AppleDart.c', 'AppleDartAcpiDiscoveryCore.c', 'AppleDartCore.c', 'AppleDartRuntimeCore.c',
            'AppleDartT8110DomainCore.c', 'AppleDartWirelessCore.c', 'AppleDartWirelessHandoffCore.c',
            'AppleDartClientTableCore.c', 'AppleDartClientServer.c', '..\AppleBcmCommon\AppleDartClientAbi.c'
        $libs = $libsTail + "$wdkLib\bufferoverflowfastfailk.lib"
        $linkExtra = @(); $imports = @('WDFLDR.SYS')
    }
    'AppleBcmWifi' {
        $flags = $base + '/W4', '/WX', '/kernel', '/GS-', '/guard:cf', '/Zl' + $warnOff + '/clang:-Wno-extra-tokens' + $kmdf +
            '/DDBG=1', '/DNET_VERSION_MAJOR=2', '/DNET_VERSION_MINOR=5', '/DWIFI_VERSION_MAJOR=1', '/DWIFI_VERSION_MINOR=2',
            '/DNTDDI_VERSION=0x0A000010', '/D_WIN32_WINNT=0x0A00'
        $extraInc = @('/I', $wdfInc, '/I', $netInc, '/I', $netShared, '/I', $wifiInc)
        $sources = 'AppleBcmWifi.c', 'AppleBcmWifiCore.c', 'AppleBcmWifiSignedBoot.c', 'AppleBcmWifiHardware.c',
            'AppleBcmWifiScanCore.c', 'AppleBcmWifiWdi.c', 'AppleBcmWifiWdiAlloc.cpp', '..\AppleWifiCommon\WifiCountry.c',
            '..\AppleBcmCommon\AppleDartClientAbi.c', '..\AppleBcmCommon\AppleBcmMsiDiag.c',
            '..\AppleBcmCommon\AppleBcmInterruptDiag.c', '..\AppleBcmCommon\AppleBcmDartClient.c'
        $libs = @("$wifiLib\wificxstub.lib", "$netLib\netadaptercxstub.lib", "$wdkLib\wlan\2.0\WificxTLVGenParse.lib") +
            $libsTail + "$wdkLib\ksecdd.lib", "$wdkLib\bufferoverflowfastfailk.lib"
        $linkExtra = @(); $imports = @('WDFLDR.SYS')
    }
    'AppleBcmBluetooth' {
        $flags = $base + '/W4', '/WX', '/kernel', '/GS-', '/guard:cf', '/Zl' + $warnOff + $kmdf +
            '/DNTDDI_VERSION=0x0A00000C', '/D_WIN32_WINNT=0x0A00', '/DDBG=1'
        $extraInc = @('/I', $wdfInc)
        $sources = 'AppleBcmBluetooth.c', 'AppleBcmBluetoothCore.c', 'AppleBcmBluetoothOtp.c', 'AppleBcmBluetoothManifest.c',
            'AppleBcmBluetoothTelemetry.c', '..\AppleBcmCommon\AppleBcmRing.c', '..\AppleBcmCommon\AppleDartClientAbi.c',
            '..\AppleBcmCommon\AppleBcmMsiDiag.c', '..\AppleBcmCommon\AppleBcmInterruptDiag.c', '..\AppleBcmCommon\AppleBcmDartClient.c'
        $libs = $libsTail + "$wdkLib\bufferoverflowfastfailk.lib"
        $linkExtra = @(); $imports = @('WDFLDR.SYS')
    }
    'AppleAopAudio' {
        $acxInc = "$wdkInc\km\acx\km\1.1"; $acxLib = "$wdkLib\acx\km\1.1"
        $flags = $base + '/W4', '/WX', '/kernel', '/GS-', '/guard:cf', '/Zl' + $warnOff +
            '/clang:-Wno-extra-tokens', '/clang:-Wno-static-in-inline', '/clang:-Wno-unused-function' + $kmdf +
            '/DACX_VERSION_MAJOR=1', '/DACX_VERSION_MINOR=1', '/DNTDDI_VERSION=0x0A000010', '/D_WIN32_WINNT=0x0A00',
            '/DNTASI_SPKSAFE_OUTPUT_AUTHORISED=1', '/DNTASI_T8132_SPKR_PHASE=2'
        $extraInc = @('/I', $wdfInc, '/I', $acxInc)
        # Fuentes: las mismas que build-macos.sh del propio driver (asi no se quedan atras).
        $sources = @([regex]::Matches([IO.File]::ReadAllText("$driver\build-macos.sh"), '"\$driver/([^"]+\.c)"') | ForEach-Object { $_.Groups[1].Value -replace '/', '\' })
        if ($sources.Count -lt 15) { throw "AppleAopAudio: solo $($sources.Count) fuentes en build-macos.sh" }
        $libs = @("$acxLib\acxstub.lib") + $libsTail + "$wdkLib\ksguid.lib", "$wdkLib\bufferoverflowfastfailk.lib"
        $linkExtra = @(); $imports = @('WDFLDR.SYS')
    }
    'AuroraBcm5776xNet' {
        $flags = $base + '/O2', '/Z7', '/W4', '/WX', '/kernel', '/GS-', '/guard:cf', '/Zl', '/clang:-mgeneral-regs-only' + $warnOff +
            '/clang:-Wno-extra-tokens' + $kmdf + '/DPOOL_NX_OPTIN=1', '/DNET_VERSION_MAJOR=2', '/DNET_VERSION_MINOR=5',
            '/DNTDDI_VERSION=0x0A000010', '/D_WIN32_WINNT=0x0A00'
        $extraInc = @('/I', $wdfInc, '/I', $netInc, '/I', $netShared)
        $sources = 'Driver.c', 'Device.c', 'Adapter.c', 'Tx.c', 'Rx.c', 'Interrupt.c', 'Phy.c', 'hw\Bcm57765Core.c'
        $libs = @("$netLib\netadaptercxstub.lib") + $libsTail + "$wdkLib\bufferoverflowfastfailk.lib"
        $linkExtra = @('/integritycheck'); $imports = @('WDFLDR.SYS', 'ntoskrnl.exe')
    }
}

$Out = Join-Path $OutRoot ("$Name-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force $Out | Out-Null
$shim = "$Out\wdk-clang-include"; New-Item -ItemType Directory -Force $shim | Out-Null
[IO.File]::WriteAllText("$shim\wdm.h", [IO.File]::ReadAllText("$wdkInc\km\wdm.h").Replace('&##_variable', '&_variable'))
$includes = @('/I', $shim) + $extraInc + $incCommon

$objects = @()
foreach ($s in $sources) {
    $src = [IO.Path]::GetFullPath((Join-Path $driver $s))
    $obj = Join-Path $Out ([IO.Path]::GetFileNameWithoutExtension($s) + '.obj')
    & $cc @flags @includes "/Fo$obj" $src
    if ($LASTEXITCODE -ne 0) { throw "compilacion fallida: $s" }
    $objects += $obj
}
$map = if ($Name -eq 'AuroraBcm5776xNet') { @("/map:$Out\$Name.map") } else { @() }
& $ld /driver /machine:arm64 /subsystem:native,10.0 /osversion:10.0 /stack:0x40000 /guard:cf /nodefaultlib /tsaware:no `
    @linkExtra /merge:memcmp_=.text /merge:memcpy_=.text /merge:memmove_=.text /merge:memset_=.text `
    /section:.text,ERP /section:.rdata,RP /section:.data,RWP /section:.pdata,RP /entry:FxDriverEntry `
    /debug:full /timestamp:0 @map "/out:$Out\$Name.sys" "/pdb:$Out\$Name.pdb" @objects @libs
if ($LASTEXITCODE -ne 0) { throw 'enlace fallido' }

$inf = [IO.File]::ReadAllText("$driver\$Name.inx").Replace('$ARCH$', 'arm64')
if ($DriverVer) { $inf = $inf.Replace('$DRIVERVER$', $DriverVer) }
if ($DriverVer) { $inf = [regex]::Replace($inf, '(?m)^DriverVer\s*=.*$', "DriverVer = $DriverVer") }
foreach ($k in $InfReplace.Keys) { if (-not $inf.Contains($k)) { throw "InfReplace: no aparece '$k' en el INF" }; $inf = $inf.Replace($k, $InfReplace[$k]) }
if ($inf -match '\$[A-Za-z][A-Za-z0-9_]*\$') { throw "$Name.inf tiene variables sin resolver" }
[IO.File]::WriteAllText("$Out\$Name.inf", $inf)

$headers = (& $readobj --file-headers --coff-imports "$Out\$Name.sys") -join "`n"
if ($headers -notmatch 'IMAGE_FILE_MACHINE_ARM64') { throw 'no es ARM64' }
foreach ($i in $imports) { if ($headers -notmatch [regex]::Escape("Name: $i")) { throw "falta la importacion $i" } }
if ($headers -match 'IMAGE_DLL_CHARACTERISTICS_TERMINAL_SERVER_AWARE') { throw 'terminal-server aware' }
if ($Name -eq 'AuroraBcm5776xNet' -and -not (Select-String -Quiet -Path "$Out\$Name.map" -Pattern 'gAuroraBcm5776xTelemetry')) {
    throw 'falta el simbolo de telemetria'
}

@"
[CatalogHeader]
Name=$Name.cat
ResultDir=.\
PublicVersion=0x00000001
CatalogVersion=2
HashAlgorithms=SHA256
EncodingType=0x00010001
CATATTR1=0x10010001:OSAttr:2:10.0_ARM64

[CatalogFiles]
<HASH>$Name.inf=$Name.inf
<HASH>$Name.sys=$Name.sys
"@ | Set-Content -Encoding ascii "$Out\$Name.cdf"

& "$sdkbin\signtool.exe" sign /q /sm /s My /sha1 $Thumbprint /fd sha256 "$Out\$Name.sys"; if ($LASTEXITCODE) { throw 'firma .sys' }
Push-Location $Out; try { & "$sdkbin\makecat.exe" "$Name.cdf" | Out-Null; if ($LASTEXITCODE) { throw 'makecat' } } finally { Pop-Location }
& "$sdkbin\signtool.exe" sign /q /sm /s My /sha1 $Thumbprint /fd sha256 "$Out\$Name.cat"; if ($LASTEXITCODE) { throw 'firma .cat' }
foreach ($f in "$Name.inf", "$Name.sys") {
    & "$sdkbin\signtool.exe" verify /q /pa /c "$Out\$Name.cat" "$Out\$f"; if ($LASTEXITCODE) { throw "$f no verifica contra el .cat" }
}
& "$sdkbin\signtool.exe" verify /q /pa "$Out\$Name.sys"; if ($LASTEXITCODE) { throw 'firma embebida' }

Get-FileHash "$Out\$Name.sys", "$Out\$Name.inf", "$Out\$Name.cat" |
    ForEach-Object { '{0}  {1}' -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } | Set-Content -Encoding ascii "$Out\SHA256SUMS"
Get-Content "$Out\SHA256SUMS"
"OK $Name -> $Out"
