# Solo lectura: manifiesto de los controladores de terceros activos (estado A del encargo).
$ErrorActionPreference = "SilentlyContinue"
$drv = Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.InfName -like "oem*.inf" }
$svc = Get-CimInstance Win32_SystemDriver
$out = foreach ($g in ($drv | Group-Object InfName)) {
  $d = $g.Group[0]
  $store = Get-ChildItem "$env:windir\System32\DriverStore\FileRepository" -Directory | Where-Object { Test-Path (Join-Path $_.FullName ($d.InfName)) } | Select-Object -First 1
  $orig = (Get-WindowsDriver -Online -Driver $d.InfName | Select-Object -First 1)
  $dir = if ($orig) { Split-Path $orig.OriginalFileName } else { $null }
  $files = @()
  if ($dir -and (Test-Path $dir)) { $files = Get-ChildItem $dir -File | Where-Object { $_.Extension -in ".sys",".inf",".cat",".dll" } | ForEach-Object { [pscustomobject]@{ archivo = $_.Name; bytes = $_.Length; sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() } } }
  [pscustomobject]@{
    inf_publicado = $d.InfName
    inf_original = if ($orig) { Split-Path $orig.OriginalFileName -Leaf } else { $null }
    proveedor = $d.DriverProviderName
    clase = $d.DeviceClass
    version = $d.DriverVersion
    fecha = if ($d.DriverDate) { $d.DriverDate.ToString("yyyy-MM-dd") } else { $null }
    firmante = $d.Signer
    dispositivos = @($g.Group | ForEach-Object { [pscustomobject]@{ nombre = $_.DeviceName; hardware_id = $_.HardwareID; estado = (Get-PnpDevice -InstanceId $_.DeviceID).Status } })
    archivos = $files
  }
}
$os = Get-CimInstance Win32_OperatingSystem
$cv = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion"
[pscustomobject]@{
  generado_utc = (Get-Date).ToUniversalTime().ToString("s") + "Z"
  windows = "$($os.Caption) $($cv.DisplayVersion) $($os.Version).$($cv.UBR) $($os.OSArchitecture)"
  placa = "J773gAP (Mac16,10, T8132)"
  paquetes_activos = $out
  paquetes_en_almacen = @(Get-WindowsDriver -Online | Where-Object { $_.Driver -like "oem*.inf" } | ForEach-Object { [pscustomobject]@{ inf_publicado = $_.Driver; inf_original = (Split-Path $_.OriginalFileName -Leaf); version = $_.Version; fecha = $_.Date.ToString("yyyy-MM-dd"); proveedor = $_.ProviderName; clase = $_.ClassName } })
} | ConvertTo-Json -Depth 6
