@echo off
rem SPDX-License-Identifier: MIT
rem First logon of the Windows that j773g-install.cmd put on the whole external
rem disk (FirstLogonCommands of the generated unattend). Registers the startup task
rem that leaves evidence of every later boot (j773g-boot-evidence.cmd). Collects the evidence
rem into %SystemDrive%\NTASI-firstlogon and copies it to the ESP of the same
rem disk (the system partition, mountvol /S), only when that ESP carries
rem \NTASI\J773G-WINDOWS-ESP.TAG, the tag the installer left there. It never
rem looks for, mounts or writes any other volume (the internal SSD has no
rem driver in this Windows and the SAN policy keeps internal disks offline).
rem Under host QEMU only (SMBIOS manufacturer QEMU), and only when the installer
rem left j773g-firstlogon.end saying shutdown, it then powers off so the host run
rem (install-from-mac.sh) can end; on the Mac it never shuts down.
rem
rem Ways this could fail, written before the script, and the answer:
rem   - the system partition is not the external disk's ESP (bcdboot wrote
rem     elsewhere): no tag, nothing copied, the evidence stays in
rem     %SystemDrive%\NTASI-firstlogon;
rem   - every candidate letter is taken: nothing copied, recorded;
rem   - a tool hangs: each external step runs through aurora-j773g-disks.exe run
rem     with a deadline;
rem   - the shutdown fires on the Mac: it needs both QEMU's SMBIOS manufacturer
rem     and the installer's end file, which is deleted before acting;
rem   - fast startup turns that shutdown into a hibernation the Mac would try to
rem     resume: shutdown /s is a full shutdown and the installer set
rem     HiberbootEnabled=0.
setlocal EnableExtensions EnableDelayedExpansion
set "S=%~dp0"
set "TOOL=%S%aurora-j773g-disks.exe"
set "OUT=%SystemDrive%\NTASI-firstlogon"
if not exist "%OUT%" mkdir "%OUT%"
set "SUM=%OUT%\summary.txt"
"%TOOL%" clock >"%OUT%\clock.txt" 2>&1
"%TOOL%" modules >"%OUT%\modules.txt" 2>&1
"%TOOL%" list none >"%OUT%\disks.txt" 2>&1
set "RUN_CMD=pnputil.exe /enum-devices /connected /drivers /services"
call :run 180 pnp
set "RUN_CMD=pnputil.exe /enum-devices /problem"
call :run 120 pnp-problem
set "RUN_CMD=driverquery.exe /v /fo list"
call :run 180 driverquery
set "RUN_CMD=systeminfo.exe"
call :run 180 systeminfo
set "RUN_CMD=bcdedit.exe /enum all /v"
call :run 60 bcd
set "RUN_CMD=tzutil.exe /g"
call :run 60 tz
set "RUN_CMD=manage-bde.exe -status %SystemDrive%"
call :run 60 bitlocker
set "RUN_CMD=powercfg.exe /a"
call :run 60 power
set "RUN_CMD=whoami.exe /all"
call :run 30 whoami
(
    reg.exe query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v EditionID
    reg.exe query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v ProductName
    reg.exe query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v CurrentBuild
    reg.exe query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v UBR
    reg.exe query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v DisplayVersion
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\partmgr\Parameters
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control\BitLocker
    reg.exe query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power" /v HiberbootEnabled
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemStartOptions
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v BootDriverFlags
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemBootDevice
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v FirmwareBootDevice
    for %%D in (USBXHCI UCX01000 USBHUB3 USBSTOR UASPStor usbccgp) do reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\%%D /v Start
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\AppleNvmeJ773g
    reg.exe query HKLM\HARDWARE\DESCRIPTION\System\BIOS
    mountvol.exe %SystemDrive% /L
) >"%OUT%\registry.txt" 2>&1
reg.exe query HKLM\SYSTEM\CurrentControlSet\Control\OSExtensionDatabase /s >"%OUT%\osedb.txt" 2>&1

call :regval "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" EditionID EDITION_ID
call :regval "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" CurrentBuild BUILD
call :regval "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" UBR UBR
call :regval "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" DisplayVersion DISPLAY_VERSION
call :regval HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation TimeZoneKeyName TZ
call :regval HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation RealTimeIsUniversal RTC_UTC
call :regval HKLM\SYSTEM\CurrentControlSet\Services\partmgr\Parameters SanPolicy SAN
call :regval HKLM\SYSTEM\CurrentControlSet\Control\BitLocker PreventDeviceEncryption PDE
call :regval "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power" HiberbootEnabled HIBERBOOT
call :regval HKLM\HARDWARE\DESCRIPTION\System\BIOS SystemManufacturer MFR
for %%V in (UBR RTC_UTC SAN PDE HIBERBOOT) do if defined %%V set /a %%V=!%%V!
set "NVME_SERVICE=absent"
reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\AppleNvmeJ773g >nul 2>&1 && set "NVME_SERVICE=present"
rem How this boot really started (bcdedit prints localized values; the kernel's
rem start options are not localized).
set "TESTSIGNING=0"
reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemStartOptions 2>nul | find.exe /i "TESTSIGNING" >nul 2>&1 && set "TESTSIGNING=1"
set "HAL=0"
"%TOOL%" module-loaded HalExtAppleInterruptController.dll >nul 2>&1 && set "HAL=1"
set "NVME=0"
"%TOOL%" module-loaded AppleNvme.sys >nul 2>&1 && set "NVME=1"
set "USB_XHCI=0"
"%TOOL%" module-loaded USBXHCI.SYS >nul 2>&1 && set "USB_XHCI=1"
set "USB_DISKS=0"
for /f %%C in ('find.exe /c " bus=7 " ^< "%OUT%\disks.txt"') do set "USB_DISKS=%%C"
rem Disks on any other bus that this Windows keeps online (the SAN policy should
rem leave none: internal disks are offline and read-only). Only DISK lines of
rem the census carry " offline=".
set "ONLINE_ALL=0"
set "ONLINE_USB=0"
for /f %%C in ('find.exe /c " offline=0 " ^< "%OUT%\disks.txt"') do set "ONLINE_ALL=%%C"
for /f %%C in ('find.exe " offline=0 " ^< "%OUT%\disks.txt" ^| find.exe /c " bus=7 "') do set "ONLINE_USB=%%C"
set /a OTHER_ONLINE=ONLINE_ALL-ONLINE_USB
rem Evidence of every later boot (the first one on the Mac included), with nobody
rem logged in: a task at startup, as SYSTEM, that writes boot-NNN on this disk's ESP.
set "BOOT_TASK=missing"
if exist "%S%j773g-boot-evidence.cmd" (
    set "BOOT_TASK=failed"
    schtasks.exe /create /tn J773gBootEvidence /sc onstart /ru SYSTEM /rl HIGHEST /tr "cmd.exe /c %WINDIR%\Setup\Scripts\j773g-boot-evidence.cmd" /f >"%OUT%\boot-task.txt" 2>&1 && set "BOOT_TASK=registered"
    schtasks.exe /query /tn J773gBootEvidence /v /fo list >>"%OUT%\boot-task.txt" 2>&1
)
(
    echo AURORA_J773G_FIRSTLOGON_VERDICT=1
    echo windows_reached_desktop=1
    echo cpus=%NUMBER_OF_PROCESSORS%
    echo user=%USERNAME%
    echo computer=%COMPUTERNAME%
    echo edition_id=!EDITION_ID!
    echo build=!BUILD!.!UBR!
    echo display_version=!DISPLAY_VERSION!
    echo time_zone=!TZ!
    echo rtc_utc=!RTC_UTC!
    echo san_policy=!SAN!
    echo prevent_device_encryption=!PDE!
    echo hiberboot=!HIBERBOOT!
    echo testsigning=!TESTSIGNING!
    echo halext_loaded=!HAL!
    echo applenvme_loaded=!NVME!
    echo applenvme_service=!NVME_SERVICE!
    echo usb_xhci_loaded=!USB_XHCI!
    echo usb_disks=!USB_DISKS!
    echo other_bus_disks_online=!OTHER_ONLINE!
    echo system_manufacturer=!MFR!
    echo boot_task=!BOOT_TASK!
    echo evidence=\NTASI\j773g\evidence\firstlogon
) >"%SUM%"

rem The system partition: the ESP bcdboot wrote on the external disk.
set "ESP="
for %%L in (S T U V R Q P O N M L K J I H G) do (
    if not defined ESP (
        vol %%L: >nul 2>&1
        if errorlevel 1 (
            mountvol.exe %%L: /S >nul 2>&1
            if not errorlevel 1 set "ESP=%%L:"
        )
    )
)
set "COPIED=0"
if defined ESP (
    if exist "!ESP!\NTASI\J773G-WINDOWS-ESP.TAG" (
        xcopy.exe "%OUT%\*" "!ESP!\NTASI\j773g\evidence\firstlogon\" /E /I /Y /Q >nul 2>&1
        copy /y "%SUM%" "!ESP!\NTASI\last-firstlogon.txt" >nul 2>&1
        if exist "!ESP!\NTASI\j773g\evidence\firstlogon\summary.txt" set "COPIED=1"
    )
    mountvol.exe !ESP!\ /D >nul 2>&1
)
>"%OUT%\esp-copy.txt" echo esp=!ESP! copied=!COPIED!

rem End action, host QEMU only.
set "END="
if exist "%S%j773g-firstlogon.end" (
    for /f "usebackq delims=" %%A in ("%S%j773g-firstlogon.end") do set "END=%%A"
    del /f /q "%S%j773g-firstlogon.end" >nul 2>&1
)
>>"%OUT%\esp-copy.txt" echo end=!END! manufacturer=!MFR!
if /i "!END!"=="shutdown" if /i "!MFR!"=="QEMU" (
    shutdown.exe /s /f /t 20 /c "J773g first logon done (host QEMU)" >>"%OUT%\esp-copy.txt" 2>&1
)
if "!COPIED!"=="1" (exit /b 0) else (exit /b 1)

:run
rem %1 seconds, %2 name, command line in RUN_CMD
"%TOOL%" run %~1 "%OUT%\%~2.txt" !RUN_CMD! >"%OUT%\%~2.run" 2>&1
exit /b 0

:regval
rem %1 key, %2 value name, %3 variable: the data after the type (empty if absent)
set "%~3="
for /f "tokens=2,*" %%A in ('reg.exe query "%~1" /v %~2 2^>nul ^| find.exe /i "%~2"') do set "%~3=%%B"
exit /b 0
