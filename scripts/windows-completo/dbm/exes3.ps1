$drv = (Get-PnpDeviceProperty -InstanceId "ACPI\AURA8132\0" -KeyName DEVPKEY_Device_Driver).Data
$k = "HKLM:\SYSTEM\CurrentControlSet\Control\Class\" + $drv
Set-ItemProperty $k -Name AgxwFirstDrawExes -Type String -Value "dx11-espera-x64.exe;dwm.exe;WUDFHost.exe;cs2.exe;dx11-clear.exe;dx11-tri.exe;dx11-clear-x64.exe;dx11-tri-x64.exe;vk-tex-x64.exe;vk-tex.exe;vk-fill.exe;vk-swz.exe;vk-swz-x64.exe;vk-blend.exe;vk-blend-x64.exe;vk-pipemem.exe;vk-pipemem-x64.exe;vk-allocmem.exe;vk-allocmem-x64.exe;vk-atlas.exe;vk-atlas-x64.exe;dx11-swap.exe;dx11-swap-x64.exe;dx11-bench.exe;dx11-bench-x64.exe;dx11-hdmi-x64.exe"
(Get-ItemProperty $k).AgxwFirstDrawExes
