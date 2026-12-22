$id = "ACPI\NTAS0081\0"
pnputil.exe /add-driver "C:\Users\<usuario>\dbm-windows\build\AppleAopAudio-20261217-165459\AppleAopAudio.inf" /install 2>&1 | Select-Object -Last 3
"rc=$LASTEXITCODE ahora: " + (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_DriverVersion).Data
