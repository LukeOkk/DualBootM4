# Compila AppleDisplayExt.sys (KMDF) y AppleDisplayExtIdd.dll (UMDF 2.33 / IddCx 1.8) en Windows ARM64,
# como drivers/AppleDisplayExt/build-macos.sh y drivers/AppleDisplayExtIdd/build-macos.sh.
# Las includes, flags y fuentes de Ext se leen de su build-macos.sh. Firma y cataloga los dos paquetes,
# y compila dispext_ctl.exe con llvm-mingw.
param(
    [string]$Glass = 'C:\Users\<usuario>\dbm-windows\glass-src\Glass',
    [string]$ExtVer,
    [string]$IddVer = "12/20/2026,0.1.26.2",
    [string]$Out = ("C:\Users\<usuario>\dbm-windows\build\IDDonM4-" + (Get-Date -Format 'yyyyMMdd-HHmmss')),
    [string]$Thumbprint = '<huella-certificado>',
    [switch]$SkipIdd,
    [string]$Clang = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin\clang-23.exe'
)
$ErrorActionPreference = 'Continue'
$deps = 'C:\Users\<usuario>\dbm-windows\toolchain\deps'
$wdk = "$deps\wdk-arm64-26100.6584\package\c"
$sdk = "$deps\windows-sdk-cpp-26100.6584\package\c"
$sdkLibUm = "$deps\windows-sdk-cpp-arm64-26100.6584\c\um\arm64"
$sdkbin = "$sdk\bin\10.0.26100.0\arm64"
$ld = 'C:\Program Files\LLVM\bin\lld-link.exe'; $readobj = 'C:\Program Files\LLVM\bin\llvm-readobj.exe'
$mingwcc = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin\aarch64-w64-mingw32-clang.exe'
$wdkInc = "$wdk\Include\10.0.26100.0"; $sdkInc = "$sdk\Include\10.0.26100.0"
$wdkLib = "$wdk\Lib\10.0.26100.0\km\ARM64"
$wdfInc = "$wdk\Include\wdf\kmdf\1.33"; $wdfLib = "$wdk\Lib\wdf\kmdf\ARM64\1.33"
$umdfInc = "$wdk\Include\wdf\umdf\2.33"; $umdfLib = "$wdk\Lib\wdf\umdf\ARM64\2.33"
$iddInc = "$wdkInc\um\iddcx\1.10"; $iddLib = "$wdk\Lib\10.0.26100.0\um\ARM64\iddcx\1.10"
$ext = "$Glass\drivers\AppleDisplayExt"; $idd = "$Glass\drivers\AppleDisplayExtIdd"
foreach ($t in $Clang, $ld, $readobj, "$sdkLibUm\kernel32.Lib", "$iddLib\iddcxstub.lib", "$umdfLib\WdfDriverStubUm.lib") { if (-not (Test-Path $t)) { throw "falta $t" } }
$oe = "$Out\AppleDisplayExt"; $oi = "$Out\AppleDisplayExtIdd"; $shim = "$Out\shim"
New-Item -ItemType Directory -Force $oe, $oi, $shim | Out-Null
if ($SkipIdd) { 'Idd: omitido (-SkipIdd)' } else {
# --- Idd (build-macos.sh de AppleDisplayExtIdd, linea a linea). Sin MSVC aqui: excpt.h/vcruntime.h salen de km\crt del WDK,
#     con -idirafter (prioridad minima: um/shared/ucrt del SDK van antes).
$o = & $Clang --driver-mode=cl --target=aarch64-pc-windows-msvc /nologo /c /O2 /Z7 /W3 /clang:-Wno-invalid-token-paste /clang:-Wno-nonportable-include-path /GS- /Zl `
    /D_ARM64_ /DARM64 /D_WIN64 /DUMDF_VERSION_MAJOR=2 /DUMDF_VERSION_MINOR=33 /DIDDCX_VERSION_MAJOR=1 /DIDDCX_VERSION_MINOR=10 `
    /I "$PSScriptRoot\crt14\Contents\VC\Tools\MSVC\14.44.35207\include" /I $umdfInc /I "$PSScriptRoot\iddcx110" /I $iddInc /I "$wdkInc\um" /I "$wdkInc\shared" /I "$sdkInc\um" /I "$sdkInc\shared" /I "$sdkInc\ucrt" `
    /I $idd /I $ext /clang:-idirafter /clang:"$wdkInc\km\crt" "/Fo$oi\AppleDisplayExtIdd.obj" -- "$idd\AppleDisplayExtIdd.c" 2>&1
if ($LASTEXITCODE -ne 0) { $o | Where-Object { "$_" -match "error:" } | Select-Object -First 30 | ForEach-Object { "$_" }; throw 'CC Idd' }
$o | Where-Object { "$_" -match 'warning' } | Select-Object -First 5 | ForEach-Object { "  aviso: $_" }
$o = & $ld /nologo /machine:ARM64 /dll /subsystem:windows,6.0 /nodefaultlib "$sdkLibUm\uuid.lib" "/libpath:$sdkLibUm" /merge:_guard_check_icall_=.rdata /merge:_guard_dispatch_icall_=.rdata /section:.data,RW /entry:DllMain /debug "/out:$oi\AppleDisplayExtIdd.dll" "$oi\AppleDisplayExtIdd.obj" `
    "$umdfLib\WdfDriverStubUm.lib" "$iddLib\iddcxstub.lib" "$sdkLibUm\kernel32.Lib" "$sdkLibUm\d3d11.lib" "$sdkLibUm\dxgi.lib" "$sdkLibUm\ntdll.lib" 2>&1
if ($LASTEXITCODE -ne 0) { $o | Where-Object { "$_" -match "error:" } | Select-Object -First 30 | ForEach-Object { "$_" }; throw 'enlace Idd' }
"Idd LD: AppleDisplayExtIdd.dll"

}
function Publish-Pkg([string]$dir, [string]$name, [string]$inx, [string]$bin, [string]$ver) {
    $inf = [IO.File]::ReadAllText($inx).Replace('$ARCH$', 'arm64')
    if ($ver) { $inf = [regex]::Replace($inf, '(?m)^DriverVer\s*=.*$', "DriverVer   = $ver") }
    if ($inf -match '\$[A-Za-z][A-Za-z0-9_]*\$') { throw "$name.inf tiene variables sin resolver" }
    [IO.File]::WriteAllText("$dir\$name.inf", $inf)
    @"
[CatalogHeader]
Name=$name.cat
ResultDir=.\
PublicVersion=0x00000001
CatalogVersion=2
HashAlgorithms=SHA256
EncodingType=0x00010001
CATATTR1=0x10010001:OSAttr:2:10.0_ARM64

[CatalogFiles]
<HASH>$name.inf=$name.inf
<HASH>$bin=$bin
"@ | Set-Content -Encoding ascii "$dir\$name.cdf"
    & "$sdkbin\signtool.exe" sign /q /sm /s My /sha1 $Thumbprint /fd sha256 "$dir\$bin"; if ($LASTEXITCODE) { throw "firma $bin" }
    Push-Location $dir; try { & "$sdkbin\makecat.exe" "$name.cdf" | Out-Null; if ($LASTEXITCODE) { throw 'makecat' } } finally { Pop-Location }
    & "$sdkbin\signtool.exe" sign /q /sm /s My /sha1 $Thumbprint /fd sha256 "$dir\$name.cat"; if ($LASTEXITCODE) { throw "firma $name.cat" }
    foreach ($f in $bin, "$name.inf") { & "$sdkbin\signtool.exe" verify /q /pa /c "$dir\$name.cat" "$dir\$f" | Out-Null; if ($LASTEXITCODE) { throw "$f no verifica" } }
    Get-FileHash "$dir\$bin", "$dir\$name.inf", "$dir\$name.cat" | ForEach-Object { '{0}  {1}' -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } |
        Set-Content -Encoding ascii "$dir\SHA256SUMS"
    Get-Content "$dir\SHA256SUMS"
}
if (-not $SkipIdd) { Publish-Pkg $oi 'AppleDisplayExtIdd' "$idd\AppleDisplayExtIdd.inx" 'AppleDisplayExtIdd.dll' $IddVer }
"OK: $Out"
