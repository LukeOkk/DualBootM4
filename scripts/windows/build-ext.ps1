# Compila AppleDisplayExt.sys (KMDF) y AppleDisplayExtIdd.dll (UMDF 2.33 / IddCx 1.8) en Windows ARM64,
# como drivers/AppleDisplayExt/build-macos.sh y drivers/AppleDisplayExtIdd/build-macos.sh.
# Las includes, flags y fuentes de Ext se leen de su build-macos.sh. Firma y cataloga los dos paquetes,
# y compila dispext_ctl.exe con llvm-mingw.
param(
    [string]$Glass = 'C:\Users\<usuario>\dbm-windows\glass-src\Glass',
    [string]$ExtVer,
    [string]$IddVer,
    [string]$Out = ("C:\Users\<usuario>\dbm-windows\build\AppleDisplayExt-" + (Get-Date -Format 'yyyyMMdd-HHmmss')),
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
$iddInc = "$wdkInc\um\iddcx\1.8"; $iddLib = "$wdk\Lib\10.0.26100.0\um\ARM64\iddcx\1.8"
$ext = "$Glass\drivers\AppleDisplayExt"; $idd = "$Glass\drivers\AppleDisplayExtIdd"
foreach ($t in $Clang, $ld, $readobj, "$sdkLibUm\kernel32.Lib", "$iddLib\iddcxstub.lib", "$umdfLib\WdfDriverStubUm.lib") { if (-not (Test-Path $t)) { throw "falta $t" } }

Remove-Item -Recurse -Force $Out -ErrorAction SilentlyContinue
$oe = "$Out\AppleDisplayExt"; $oi = "$Out\AppleDisplayExtIdd"; $shim = "$Out\shim"
New-Item -ItemType Directory -Force $oe, $oi, $shim | Out-Null
[IO.File]::WriteAllText("$shim\wdm.h", ([IO.File]::ReadAllText("$wdkInc\km\wdm.h") -replace '&##_variable', '&_variable'))

# --- Ext: arrays includes/flags/sources de build-macos.sh
$sh = [IO.File]::ReadAllText("$ext\build-macos.sh") -replace "`r", ''
function Get-ShArray([string]$name) {
    $m = [regex]::Match($sh, "(?ms)^$name=\((.*?)\n\)")
    if (-not $m.Success) { throw "build-macos.sh: no encuentro $name=(...)" }
    $toks = @()
    foreach ($line in ($m.Groups[1].Value -split "`n")) {
        $l = ($line -replace '(^|\s)#.*$', '').Trim()
        foreach ($t in [regex]::Matches($l, '"[^"]*"|\S+')) { $toks += $t.Value.Trim('"') }
    }
    $toks
}
function Expand-Sh([string]$s) {
    if (-not $s.Contains('$')) { return $s }
    $s.Replace('$shim', $shim).Replace('$wdf_include', $wdfInc).Replace('$wdk_include', $wdkInc).Replace('$sdk_include', $sdkInc).
      Replace('$driver', $ext).Replace('$project_dir', $Glass).Replace('/', '\')
}
$includes = @(Get-ShArray 'includes' | ForEach-Object { Expand-Sh $_ })
$flags = @('--driver-mode=cl') + @(Get-ShArray 'flags' | ForEach-Object { Expand-Sh $_ })
$sources = @(Get-ShArray 'sources' | ForEach-Object { Expand-Sh $_ })
if ($sources.Count -lt 15) { throw "solo $($sources.Count) fuentes en Ext" }
$objs = @()
foreach ($src in $sources) {
    if ((Split-Path $src -Leaf) -eq 'AppleDisplayExt.c') {
        $raw=[IO.File]::ReadAllText($src)
        $old='if (Ctx->UseSetSurface) {'
        if (!$raw.Contains($old)) { throw 'Surface path missing' }
        $src="$Out\AppleDisplayExt.c"
        [IO.File]::WriteAllText($src,$raw.Replace($old,'if (Ctx->Board == DISPEXT_BOARD_J773G || Ctx->UseSetSurface) {'))
        $includes += @('/I',$ext)
    }
    if (-not (Test-Path $src)) { throw "no existe $src" }
    $obj = "$oe\" + [IO.Path]::GetFileNameWithoutExtension($src) + '.obj'
    $o = & $Clang @flags @includes "/Fo$obj" -- $src 2>&1
    if ($LASTEXITCODE -ne 0) { $o | ForEach-Object { "$_" } | Where-Object { $_ -match 'error' } | Select-Object -First 30; throw "CC fallo: $src" }
    $o | Where-Object { "$_" -match 'warning' } | Select-Object -First 5 | ForEach-Object { "  aviso: $_" }
    $objs += $obj
}
"Ext CC: $($objs.Count) objetos"
$o = & $ld /driver /machine:arm64 /subsystem:native,10.0 /osversion:10.0 /stack:0x40000 /guard:cf /nodefaultlib /tsaware:no `
    /merge:memcmp_=.text /merge:memcpy_=.text /merge:memmove_=.text /merge:memset_=.text `
    /section:.text,ERP /section:.rdata,RP /section:.data,RWP /section:.pdata,RP /entry:FxDriverEntry `
    /debug:full /timestamp:0 "/out:$oe\AppleDisplayExt.sys" "/pdb:$oe\AppleDisplayExt.pdb" @objs `
    "$wdfLib\wdfdriverentry.lib" "$wdfLib\wdfldr.lib" "$wdkLib\ntoskrnl.lib" "$wdkLib\hal.lib" "$wdkLib\libcntpr.lib" "$wdkLib\bufferoverflowfastfailk.lib" 2>&1
if ($LASTEXITCODE -ne 0) { $o | Select-Object -First 30 | ForEach-Object { "$_" }; throw 'enlace Ext' }
$h = (& $readobj --file-headers "$oe\AppleDisplayExt.sys") -join "`n"
if ($h -notmatch 'IMAGE_FILE_MACHINE_ARM64') { throw 'Ext no es ARM64' }
if ($h -match 'IMAGE_DLL_CHARACTERISTICS_TERMINAL_SERVER_AWARE') { throw 'Ext terminal-server aware (h2: no carga)' }
if ($h -notmatch 'IMAGE_DLL_CHARACTERISTICS_GUARD_CF') { throw 'Ext sin /guard:cf' }
"Ext LD: AppleDisplayExt.sys"

if ($SkipIdd) { 'Idd: omitido (-SkipIdd)' } else {
# --- Idd (build-macos.sh de AppleDisplayExtIdd, linea a linea). Sin MSVC aqui: excpt.h/vcruntime.h salen de km\crt del WDK,
#     con -idirafter (prioridad minima: um/shared/ucrt del SDK van antes).
$o = & $Clang --driver-mode=cl --target=aarch64-pc-windows-msvc /nologo /c /O2 /Z7 /W3 /GS- /Zl `
    /D_ARM64_ /DARM64 /D_WIN64 /DUMDF_VERSION_MAJOR=2 /DUMDF_VERSION_MINOR=33 /DIDDCX_VERSION_MAJOR=1 /DIDDCX_VERSION_MINOR=8 `
    /I $umdfInc /I $iddInc /I "$wdkInc\um" /I "$wdkInc\shared" /I "$sdkInc\um" /I "$sdkInc\shared" /I "$sdkInc\ucrt" `
    /I $idd /I $ext /clang:-idirafter /clang:"$wdkInc\km\crt" "/Fo$oi\AppleDisplayExtIdd.obj" -- "$idd\AppleDisplayExtIdd.c" 2>&1
if ($LASTEXITCODE -ne 0) { $o | Select-Object -First 30 | ForEach-Object { "$_" }; throw 'CC Idd' }
$o | Where-Object { "$_" -match 'warning' } | Select-Object -First 5 | ForEach-Object { "  aviso: $_" }
$o = & $ld /nologo /machine:ARM64 /dll /subsystem:windows,10.00 /entry:DllMain /debug "/out:$oi\AppleDisplayExtIdd.dll" "$oi\AppleDisplayExtIdd.obj" `
    "$umdfLib\WdfDriverStubUm.lib" "$iddLib\iddcxstub.lib" "$sdkLibUm\kernel32.Lib" "$sdkLibUm\d3d11.lib" "$sdkLibUm\dxgi.lib" 2>&1
if ($LASTEXITCODE -ne 0) { $o | Select-Object -First 30 | ForEach-Object { "$_" }; throw 'enlace Idd' }
"Idd LD: AppleDisplayExtIdd.dll"

}
# --- dispext_ctl.exe (utilidad; IOCTL v3 0x808/0x809)
# Como build-macos.sh: entrada propia (mainCRTStartup), sin CRT, sin builtins; newdev y las 3 funciones de ntdll por .def
$ctlLib = "$oe\ctl-lib"; New-Item -ItemType Directory -Force $ctlLib | Out-Null
Set-Content -Encoding ascii "$ctlLib\newdev.def" "LIBRARY newdev.dll`nEXPORTS`nUpdateDriverForPlugAndPlayDevicesW"
Set-Content -Encoding ascii "$ctlLib\ntdllcrt.def" "LIBRARY ntdll.dll`nEXPORTS`nstrcmp`natoi`nwcslen"
$dlltool = Join-Path (Split-Path $mingwcc) "llvm-dlltool.exe"
& $dlltool -m arm64 -d "$ctlLib\newdev.def" -l "$ctlLib\libnewdev.a"; & $dlltool -m arm64 -d "$ctlLib\ntdllcrt.def" -l "$ctlLib\libntdllcrt.a"
$o = & $mingwcc -std=c11 -O2 -Wall -Wno-unknown-pragmas -fno-builtin -nostartfiles -nostdlib "-Wl,-e,mainCRTStartup" -I $ext -L $ctlLib -o "$oe\dispext_ctl.exe" "$ext\dispext_ctl.c" -lkernel32 -luser32 -lsetupapi -lnewdev -lntdllcrt 2>&1
if ($LASTEXITCODE -ne 0) { $o | Select-Object -First 20 | ForEach-Object { "$_" }; "dispext_ctl: NO compilo (sigo sin el)" } else { "dispext_ctl.exe OK" }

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
Publish-Pkg $oe 'AppleDisplayExt' "$ext\AppleDisplayExt.inx" 'AppleDisplayExt.sys' $ExtVer
if (-not $SkipIdd) { Publish-Pkg $oi 'AppleDisplayExtIdd' "$idd\AppleDisplayExtIdd.inx" 'AppleDisplayExtIdd.dll' $IddVer }
"OK: $Out"
