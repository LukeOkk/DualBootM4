$ErrorActionPreference = "Continue"
"## SO"; Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture | Format-List
"## UBR"; (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion") | Select-Object DisplayVersion, CurrentBuild, UBR, EditionID, InstallationType | Format-List
"## Sistema"; Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model, SystemType, HypervisorPresent, NumberOfProcessors, NumberOfLogicalProcessors, @{n='RAM_GB';e={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | Format-List
"## CPU"; Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfEnabledCore, NumberOfLogicalProcessors, MaxClockSpeed | Format-List
"## Video"; Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, Status, ConfigManagerErrorCode, CurrentHorizontalResolution, CurrentVerticalResolution, CurrentRefreshRate, AdapterCompatibility | Format-List
"## Display PnP"; Get-PnpDevice -Class Display -PresentOnly -ErrorAction SilentlyContinue | Select-Object FriendlyName, Status, Class, InstanceId | Format-Table -AutoSize | Out-String -Width 200
"## Firma/arranque"; bcdedit /enum "{current}" 2>&1 | Select-String "testsigning|nointegritychecks|hypervisorlaunchtype|path|description|debug"
"## SecureBoot"; try { Confirm-SecureBootUEFI } catch { "Confirm-SecureBootUEFI: " + $_.Exception.Message }
"## Drivers de terceros (pnputil)"; pnputil /enum-drivers | Out-String -Width 200
"## Dispositivos con problema"; Get-PnpDevice -PresentOnly | Where-Object { $_.Status -ne "OK" } | Select-Object Class, FriendlyName, Status, Problem, InstanceId | Format-Table -AutoSize | Out-String -Width 220
"## Dispositivos ACPI/ROOT del proyecto"; Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.InfName -like "oem*.inf" } | Sort-Object DeviceClass, DeviceName | Select-Object DeviceClass, DeviceName, DriverVersion, InfName, DriverProviderName, IsSigned, Signer, HardwareID | Format-Table -AutoSize | Out-String -Width 260
