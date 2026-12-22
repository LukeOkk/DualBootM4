$id = "ACPI\NTAS0081\0"
"antes: " + (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverVersion).Data
pnputil.exe /enum-drivers | Select-String -Context 0,6 "oem1[89].inf" | ForEach-Object { $_.Line; $_.Context.PostContext } | Select-String "oem|Versi"
pnputil.exe /delete-driver oem19.inf /uninstall 2>&1 | Select-Object -Last 3
"rc=$LASTEXITCODE"
"despues: " + (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverVersion).Data
