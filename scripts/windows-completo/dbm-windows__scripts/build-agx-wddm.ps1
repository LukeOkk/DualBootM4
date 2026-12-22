# Compila AppleAgxWddm.sys (miniport WDDM, displib) en Windows ARM64, siguiendo drivers/AppleAgxWddm/build-macos.sh.
# Las cflags, la lista de fuentes y las comprobaciones Python (heredocs <<'PY') se leen de build-macos.sh:
# no hay una lista paralela que se desincronice.
# Uso: build-agx-wddm.ps1 [-Glass <arbol>] [-Inx AppleAgxWddmJ773gProbe.inx] [-DriverVer 'mm/dd/yyyy,a.b.c.d']
param(
    [string]$Glass = 'C:\Users\<usuario>\dbm-windows\glass-src\Glass',
    [string]$Inx = 'AppleAgxWddmJ773gProbe.inx',
    [string]$DriverVer,
    [string]$Out = ("C:\Users\<usuario>\dbm-windows\build\AppleAgxWddm-" + (Get-Date -Format 'yyyyMMdd-HHmmss')),
    [string]$Thumbprint = '<huella-certificado>',
    [string]$Clang = 'C:\Users\<usuario>\dbm-windows\toolchain\llvm-mingw-20261117-ucrt-aarch64\bin\clang-23.exe'
)
$ErrorActionPreference = 'Stop'
$deps = 'C:\Users\<usuario>\dbm-windows\toolchain\deps'
$wdk = "$deps\wdk-arm64-26100.6584\package\c"
$sdk = "$deps\windows-sdk-cpp-26100.6584\package\c"
$sdkbin = "$sdk\bin\10.0.26100.0\arm64"
$llvm = 'C:\Program Files\LLVM\bin'
$cc = $Clang; $ld = "$llvm\lld-link.exe"; $readobj = "$llvm\llvm-readobj.exe"; $objdump = "$llvm\llvm-objdump.exe"
$py = 'C:\Program Files\Python313-arm64\python.exe'
$wdkInc = "$wdk\Include\10.0.26100.0"; $sdkInc = "$sdk\Include\10.0.26100.0"
$wdkLib = "$wdk\Lib\10.0.26100.0\km\ARM64"
$driver = "$Glass\drivers\AppleAgxWddm"
foreach ($t in $cc, $ld, $readobj, $objdump, $py, "$wdkInc\km\wdm.h") { if (-not (Test-Path $t)) { throw "falta $t" } }

$sh = [IO.File]::ReadAllText("$driver\build-macos.sh") -replace "`r", ''
function Get-ShArray([string]$name) {
    $m = [regex]::Match($sh, "(?ms)^$name=\((.*?)\)\s*$")
    if (-not $m.Success) { throw "build-macos.sh: no encuentro $name=(...)" }
    $toks = @()
    foreach ($line in ($m.Groups[1].Value -split "`n")) {
        $l = ($line -replace '(^|\s)#.*$', '').Trim()
        foreach ($t in [regex]::Matches($l, '"[^"]*"|\S+')) { $toks += $t.Value.Trim('"') }
    }
    $toks
}
function Expand-Sh([string]$s) {
    $s.Replace('$out', $Out).Replace('$wdk_include', $wdkInc).Replace('$sdk_include', $sdkInc).
      Replace('$driver_dir', $driver).Replace('$project_dir', $Glass).Replace('/', '\')
}
# Solo los tokens con variables de shell son rutas; las opciones de clang-cl (/O2, /I, --target) quedan igual.
function Expand-Flag([string]$s) { if ($s.Contains('$')) { Expand-Sh $s } else { $s } }
$cflags = @(Get-ShArray 'cflags' | ForEach-Object { Expand-Flag $_ })
$sources = @(Get-ShArray 'sources' | ForEach-Object { Expand-Sh $_ })
if ($sources.Count -lt 60) { throw "solo $($sources.Count) fuentes en build-macos.sh" }
$cflags = @('--driver-mode=cl') + $cflags + '/nologo'

Remove-Item -Recurse -Force $Out -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$Out\shim" | Out-Null
# Mismo shim de una linea que build-macos.sh:73 (token-paste MSVC en wdm.h).
[IO.File]::WriteAllText("$Out\shim\wdm.h", ([IO.File]::ReadAllText("$wdkInc\km\wdm.h") -replace '&##_variable', '&_variable'))

$embedded = 'AppleDisplay.c', 'AppleDisplayAsync.c', 'AppleDisplayInterfaces.c'
$objs = @()
foreach ($src in $sources) {
    if (-not (Test-Path $src)) { throw "no existe $src" }
    $obj = "$Out\" + [IO.Path]::GetFileNameWithoutExtension($src) + '.obj'
    $extra = @()
    if ($src -like "*\drivers\AppleDisplay\*" -and $embedded -contains (Split-Path $src -Leaf)) {
        $extra = '/DAPPLE_DISPLAY_EMBEDDED_LIBRARY=1', '/clang:-Wno-unused-function'
    }
    $o = & $cc @cflags @extra "/Fo$obj" -- $src 2>&1
    if ($LASTEXITCODE -ne 0) { $o | Select-Object -First 40 | ForEach-Object { "$_" }; throw "CC fallo: $src" }
    $objs += $obj
}
"CC: $($objs.Count) objetos"

# Comprobaciones Python de build-macos.sh, en su orden: cada heredoc <<'PY' con sus argumentos.
$pyd = "$Out\gates"; New-Item -ItemType Directory -Force $pyd | Out-Null
$i = 0
$heredocs = [regex]::Matches($sh, "(?ms)^python3 - (.*?) <<'PY'\n(.*?)\nPY$")
foreach ($h in $heredocs) {
    $i++
    $args0 = [regex]::Matches($h.Groups[1].Value, '"[^"]*"|\S+') | ForEach-Object { $_.Value.Trim('"') }
    $argv = foreach ($a in $args0) {
        switch -regex ($a) {
            '^\$LLVM_OBJDUMP$' { $objdump; break }
            '^\$LLVM_READOBJ$' { $readobj; break }
            default { ($a.Replace('$out', $Out)) -replace '/', '\' }
        }
    }
    $f = "$pyd\gate$i.py"; [IO.File]::WriteAllText($f, $h.Groups[2].Value)
    if ($h.Groups[2].Value -match 'AppleAgxWddm\.sys' -or ($argv -join ' ') -match 'AppleAgxWddm\.sys') { continue } # posterior al enlace
    $o = & $py -I $f @argv 2>&1; if ($LASTEXITCODE -ne 0) { $o | ForEach-Object { "$_" }; throw "gate$i fallo" }
    $o | ForEach-Object { "  $_" }
}

$o = & $ld /driver /machine:arm64 /subsystem:native,10.0 /guard:cf /nodefaultlib /tsaware:no /entry:DriverEntry `
    "/libpath:$wdkLib" "/out:$Out\AppleAgxWddm.sys" "/map:$Out\AppleAgxWddm.map" @objs `
    displib.lib ntoskrnl.lib hal.lib libcntpr.lib bufferoverflowfastfailk.lib 2>&1
if ($LASTEXITCODE -ne 0) { $o | Select-Object -First 40 | ForEach-Object { "$_" }; throw 'enlace fallido' }
"LD: AppleAgxWddm.sys"

$o = & $py -I "$driver\tests\check-linked-kernel-stack.py" --sys "$Out\AppleAgxWddm.sys" --map "$Out\AppleAgxWddm.map" `
    --readobj $readobj --objdump $objdump --frame-limit 0x1000 --chain-limit 0x2000 `
    --bounded-self-recursion skip_value=17 --bounded-self-recursion h17g_skip_value=9 --bounded-self-recursion crashlog_walk_container=4 2>&1
if ($LASTEXITCODE -ne 0) { $o | ForEach-Object { "$_" }; throw 'pila del .sys enlazado' }
$o | ForEach-Object { "  $_" }
if (((& $readobj --file-headers "$Out\AppleAgxWddm.sys") -join "`n") -notmatch 'IMAGE_FILE_MACHINE_ARM64') { throw 'no es ARM64' }
$data = [IO.File]::ReadAllBytes("$Out\AppleAgxWddm.sys")
$hay = [Text.Encoding]::Unicode.GetString($data)
foreach ($n in '\Device\DxgKrnl', '\Registry\Machine\System\CurrentControlSet\Services\DXGKrnl') {
    if (-not $hay.Contains($n) -and -not [Text.Encoding]::Unicode.GetString($data, 1, $data.Length - 1).Contains($n)) { throw "displib.lib no enlazo (falta $n)" }
}

$inf = [IO.File]::ReadAllText("$driver\$Inx").Replace('$ARCH$', 'arm64')
if ($DriverVer) { $inf = [regex]::Replace($inf, '(?m)^DriverVer\s*=.*$', "DriverVer   = $DriverVer") }
if ($inf -match '\$[A-Za-z][A-Za-z0-9_]*\$') { throw "$Inx tiene variables sin resolver" }
[IO.File]::WriteAllText("$Out\AppleAgxWddm.inf", $inf)

@"
[CatalogHeader]
Name=AppleAgxWddm.cat
ResultDir=.\
PublicVersion=0x00000001
CatalogVersion=2
HashAlgorithms=SHA256
EncodingType=0x00010001
CATATTR1=0x10010001:OSAttr:2:10.0_ARM64

[CatalogFiles]
<HASH>AppleAgxWddm.inf=AppleAgxWddm.inf
<HASH>AppleAgxWddm.sys=AppleAgxWddm.sys
"@ | Set-Content -Encoding ascii "$Out\AppleAgxWddm.cdf"
& "$sdkbin\signtool.exe" sign /q /sm /s My /sha1 $Thumbprint /fd sha256 "$Out\AppleAgxWddm.sys"; if ($LASTEXITCODE) { throw 'firma .sys' }
Push-Location $Out; try { & "$sdkbin\makecat.exe" AppleAgxWddm.cdf | Out-Null; if ($LASTEXITCODE) { throw 'makecat' } } finally { Pop-Location }
& "$sdkbin\signtool.exe" sign /q /sm /s My /sha1 $Thumbprint /fd sha256 "$Out\AppleAgxWddm.cat"; if ($LASTEXITCODE) { throw 'firma .cat' }
foreach ($f in 'AppleAgxWddm.sys', 'AppleAgxWddm.inf') { & "$sdkbin\signtool.exe" verify /q /pa /c "$Out\AppleAgxWddm.cat" "$Out\$f"; if ($LASTEXITCODE) { throw "$f no verifica contra el .cat" } }
Get-FileHash "$Out\AppleAgxWddm.sys", "$Out\AppleAgxWddm.inf", "$Out\AppleAgxWddm.cat" |
    ForEach-Object { '{0}  {1}' -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } | Set-Content -Encoding ascii "$Out\SHA256SUMS"
Get-Content "$Out\SHA256SUMS"
"OK: $Out"
