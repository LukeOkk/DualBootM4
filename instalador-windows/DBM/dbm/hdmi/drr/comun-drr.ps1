# Piezas comunes de las pruebas de DRR:   . "$PSScriptRoot\comun-drr.ps1"
$ErrorActionPreference = 'Stop'; . "$PSScriptRoot\..\comun.ps1"
$script:H = Split-Path $PSScriptRoot; $script:Idd = $(if ($cual = (Get-ItemProperty 'HKLM:\SOFTWARE\DualBootM4\Idd' -ErrorAction SilentlyContinue).Instancia) { $cual } else { 'ROOT\DISPLAY\0000' }); $script:Ext = 'ACPI\AURA8182\0'; $script:Svc = 'HKLM:\SYSTEM\CurrentControlSet\Services\AppleDisplayExt'
$script:Almacen = 'C:\Windows\System32\DriverStore\FileRepository'; $script:Rc = 0; $script:Ms = 0
$script:Ctl = if ($env:DRR_CTL) { $env:DRR_CTL } else { "$H\dispext_ctl.exe" }      # DRR_CTL: el de mentira, solo para ensayar
$script:EnPruebas = 'C:\ProgramData\DualBootM4\pantalla-en-pruebas'; $script:GpuEnMarcha = 'C:\ProgramData\DualBootM4\instalar\dbm\gpu\inicio-en-marcha.txt'
function Read-Compartido([string]$f) { $g = New-Object IO.FileStream($f, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite); try { (New-Object IO.StreamReader($g)).ReadToEnd() } finally { $g.Close() } }
# Corre un programa con tiempo maximo: si el driver no contesta, el guion no se queda colgado con el
function Invoke-ConTiempo([string]$prog, [string]$orden, [int]$seg) {
    $f = [IO.Path]::GetTempFileName(); $c = [Diagnostics.Stopwatch]::StartNew()
    $x = Start-Process $prog $orden -PassThru -WindowStyle Hidden -RedirectStandardOutput $f -RedirectStandardError "$f.e"; $null = $x.Handle
    $bien = $x.WaitForExit($seg * 1000); $script:Ms = [int]$c.ElapsedMilliseconds; $t = Read-Compartido $f
    if ($bien) { $script:Rc = $x.ExitCode; $t += Read-Compartido "$f.e"; Remove-Item $f, "$f.e" -ErrorAction SilentlyContinue } else { $script:Rc = 'SIN RESPUESTA'; $t += "`r`n[SIN RESPUESTA en $seg s]" }
    $t.Trim()
}
function Invoke-Ctl([string]$orden, [int]$seg = 8) { Invoke-ConTiempo $Ctl $orden $seg }
function Get-VerDeCarpeta([string]$sys) { $i = Join-Path (Split-Path $sys) 'appledisplayext.inf'; if ((Test-Path $i) -and (Get-Content $i -Raw) -match 'DriverVer\s*=\s*[\d/]+\s*,\s*([\d.]+)') { $Matches[1] } else { '0.0.0.0' } }
# La que cargara el proximo arranque (a donde apunta el servicio)
function Get-VerProxima { Get-VerDeCarpeta (((Get-Item $Svc).GetValue('ImagePath', '', 'DoNotExpandEnvironmentNames')) -replace '^\\SystemRoot', $env:SystemRoot) }
# La que esta en memoria ahora mismo
if (-not ('ModulosVivos' -as [type])) { Add-Type @'
using System; using System.Runtime.InteropServices; using System.Text;
public static class ModulosVivos { [DllImport("ntdll")] static extern int NtQuerySystemInformation(int c, IntPtr b, int n, out int r);
 public static string Ruta(string nombre) { int n = 1 << 20, r; for (int i = 0; i < 6; i++) { IntPtr b = Marshal.AllocHGlobal(n); try { int s = NtQuerySystemInformation(11, b, n, out r); if (s == unchecked((int)0xC0000004)) { n *= 2; continue; } if (s != 0) return null;
   int k = Marshal.ReadInt32(b); for (int j = 0; j < k; j++) { byte[] t = new byte[256]; Marshal.Copy(new IntPtr(b.ToInt64() + 8 + 296L * j + 40), t, 0, 256); int z = Array.IndexOf(t, (byte)0); string p = Encoding.ASCII.GetString(t, 0, z < 0 ? 256 : z); if (p.EndsWith("\\" + nombre, StringComparison.OrdinalIgnoreCase)) return p; } return null; } finally { Marshal.FreeHGlobal(b); } } return null; } }
'@ }
function Get-VerViva { $p = [ModulosVivos]::Ruta('AppleDisplayExt.sys'); if ($p) { Get-VerDeCarpeta ($p -replace '^\\SystemRoot', $env:SystemRoot -replace '^\\\?\?\\', '') } else { '0.0.0.0' } }
# Lo que dice el propio monitor: si recibe imagen y a cuantos hercios. State=4 NO prueba que haya imagen; esto si
function Get-Monitor {      # DRR_SIN_IMAGEN: solo para ensayar que pasa cuando el monitor no contesta
    if ($env:DRR_SIN_IMAGEN) { return [pscustomobject]@{ Senal = $false; Hz = 0; Bien = $false; Texto = 'ensayo: como si no hubiera imagen' } }
    $s = Invoke-Ctl 'signal'; $z = if ($Rc -eq 'SIN RESPUESTA') { '' } else { Invoke-Ctl 'ddc get ae' }; $hz = 0.0; if ($z -match 'ae:\s*(\d+)') { $hz = [int]$Matches[1] / 100.0 }
    $si = $s -match 'lanes yes yes yes' -and $s -notmatch '\bNO\b'
    [pscustomobject]@{ Senal = $si; Hz = $hz; Bien = ($si -and $hz -ge 20 -and $hz -le 250); Texto = "$s | el monitor dice $hz Hz" }
}
