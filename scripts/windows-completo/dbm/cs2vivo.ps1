# Muestra cada 20 s si CS2 sigue vivo: procesos, líneas del log de consola, estado de interfaz y errores de aplicación.
param([int]$Muestras = 6)
$c = 'C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\console.log'
$t0 = Get-Date
for ($i = 0; $i -lt $Muestras; $i++) {
  Start-Sleep 20
  $p = @(Get-Process cs2 -EA 0)
  $e = @(Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime=$t0} -MaxEvents 20 -EA 0 | ? { $_.ProviderName -match 'Application Error' -and $_.Message -match 'cs2' })
  $ui = (Get-Content $c -EA 0 | sls 'UI_STATE' | select -Last 1 | % { ($_.Line -split '-> ')[-1] })
  '{0} procesos={1} priv={2}MB consola={3} ui={4} errores={5}' -f (Get-Date -Format HH:mm:ss), $p.Count, [int](($p | measure PrivateMemorySize64 -Sum).Sum/1MB), (Get-Content $c -EA 0).Count, $ui, $e.Count
}
