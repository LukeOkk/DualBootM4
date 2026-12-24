@echo off
rem SPDX-License-Identifier: MIT
rem Evidence of each boot of the Windows j773g-install.cmd put on the whole external
rem disk: a scheduled task at startup, as SYSTEM (j773g-firstlogon.cmd registers it),
rem so a boot on the Mac leaves a trace even when nobody can log in (no keyboard on a
rem front port yet). What this boot saw goes to the ESP of the same disk (the system
rem partition, mountvol /S), only when that ESP carries \NTASI\J773G-WINDOWS-ESP.TAG:
rem \NTASI\j773g\evidence\boot-NNN\ and \NTASI\last-boot.txt. Under host QEMU only
rem (SMBIOS manufacturer QEMU), and only when the installer left
rem j773g-boot-evidence.end saying shutdown (install-from-mac.sh's verification boot),
rem it then powers off once; on the Mac it never shuts down.
rem
rem Ways this could fail, written before the script, and the answer:
rem   - the task runs before the system partition can be mounted: mountvol /S is
rem     retried for 60 s, then the evidence stays in %SystemRoot%\Temp\j773g-boot;
rem   - the ESP fills up over many boots: at most 30 runs (boot-001..boot-030), then
rem     the task deletes itself;
rem   - the system partition is not the external disk's ESP: no tag, nothing copied;
rem   - a tool hangs: each external step runs through aurora-j773g-disks.exe run;
rem   - the shutdown fires on the Mac: it needs both QEMU's SMBIOS manufacturer and
rem     the installer's end file, which is deleted before acting;
rem   - nobody can read the ESP during a proxy session: the summary also goes to
rem     COM1 when AppleSerial gave one, each write under aurora-j773g-disks run's
rem     deadline (a stuck port never holds the startup task);
rem   - an optional driver the installer staged (OPTIONAL_DRIVERS) meets its
rem     device for the first time: the PnP state of every optional device (absent,
rem     started, problem N) is in optional-devices.txt and the summary.
setlocal EnableExtensions EnableDelayedExpansion
set "S=%~dp0"
set "TOOL=%S%aurora-j773g-disks.exe"
set "OUT=%SystemRoot%\Temp\j773g-boot"
if exist "%OUT%" rmdir /s /q "%OUT%" >nul 2>&1
mkdir "%OUT%" >nul 2>&1
"%TOOL%" clock >"%OUT%\clock.txt" 2>&1
"%TOOL%" modules >"%OUT%\modules.txt" 2>&1
"%TOOL%" list none >"%OUT%\disks.txt" 2>&1
set "RUN_CMD=pnputil.exe /enum-devices /connected /drivers /services"
call :run 180 pnp
set "RUN_CMD=pnputil.exe /enum-devices /problem"
call :run 120 pnp-problem
(
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemStartOptions
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemBootDevice
    reg.exe query HKLM\HARDWARE\DESCRIPTION\System\BIOS
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\partmgr\Parameters
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\AppleNvmeJ773g
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control\OSExtensionDatabase /s
) >"%OUT%\registry.txt" 2>&1
set "MFR="
for /f "tokens=2,*" %%A in ('reg.exe query HKLM\HARDWARE\DESCRIPTION\System\BIOS /v SystemManufacturer 2^>nul ^| find.exe /i "SystemManufacturer"') do set "MFR=%%B"
set "TESTSIGNING=0"
reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemStartOptions 2>nul | find.exe /i "TESTSIGNING" >nul 2>&1 && set "TESTSIGNING=1"
set "NVME_SERVICE=absent"
reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\AppleNvmeJ773g >nul 2>&1 && set "NVME_SERVICE=present"
set "HAL=0"
"%TOOL%" module-loaded HalExtAppleInterruptController.dll >nul 2>&1 && set "HAL=1"
set "USB_XHCI=0"
"%TOOL%" module-loaded USBXHCI.SYS >nul 2>&1 && set "USB_XHCI=1"
set "SERIAL=0"
"%TOOL%" module-loaded AppleSerial.sys >nul 2>&1 && set "SERIAL=1"
set "USB_DISKS=0"
for /f %%C in ('find.exe /c " bus=7 " ^< "%OUT%\disks.txt"') do set "USB_DISKS=%%C"
set "ONLINE_ALL=0"
set "ONLINE_USB=0"
for /f %%C in ('find.exe /c " offline=0 " ^< "%OUT%\disks.txt"') do set "ONLINE_ALL=%%C"
for /f %%C in ('find.exe " offline=0 " ^< "%OUT%\disks.txt" ^| find.exe /c " bus=7 "') do set "ONLINE_USB=%%C"
set /a OTHER_ONLINE=ONLINE_ALL-ONLINE_USB
set "PROBLEMS=0"
for /f %%C in ('find.exe /c /i "Problem" ^< "%OUT%\pnp-problem.txt"') do set "PROBLEMS=%%C"
rem The optional devices: Mu publishes each only on purpose (GPU0 AURA8132, AOPA
rem NTAS0081, the wireless DART NTAS0011, DCX0 AURA8182, the PCIe functions).
rem Under a deadline, like every external step here (the PnP manager can be held).
"%TOOL%" run 60 "%OUT%\optional-devices.txt" "%TOOL%" devices ACPI\AURA8132 ACPI\NTAS0081 ACPI\NTAS0011 ACPI\AURA8182 "PCI\VEN_14E4&DEV_1682" "PCI\VEN_14E4&DEV_4434" "PCI\VEN_14E4&DEV_5F72" >"%OUT%\optional-devices.run" 2>&1
set "OPT_FOUND=0"
set "OPT_STARTED=0"
set "OPT_PROBLEM=0"
for /f "usebackq tokens=1,* delims==" %%A in ("%OUT%\optional-devices.txt") do (
    if "%%A"=="DEVICES_FOUND" set "OPT_FOUND=%%B"
    if "%%A"=="DEVICES_STARTED" set "OPT_STARTED=%%B"
    if "%%A"=="DEVICES_PROBLEM" set "OPT_PROBLEM=%%B"
)

rem The system partition: the ESP bcdboot wrote on the external disk.
set "ESP="
for /l %%T in (1,1,12) do (
    if not defined ESP (
        for %%L in (S T U V R Q P O N M L K J I H G) do (
            if not defined ESP (
                vol %%L: >nul 2>&1
                if errorlevel 1 (
                    mountvol.exe %%L: /S >nul 2>&1
                    if not errorlevel 1 set "ESP=%%L:"
                )
            )
        )
        if not defined ESP "%TOOL%" sleep 5000
    )
)
set "RUN="
if defined ESP if exist "!ESP!\NTASI\J773G-WINDOWS-ESP.TAG" (
    set "EVROOT=!ESP!\NTASI\j773g\evidence"
    for /l %%N in (1,1,30) do (
        if not defined RUN (
            set "NUM=00%%N"
            set "NUM=!NUM:~-3!"
            if not exist "!EVROOT!\boot-!NUM!\" set "RUN=boot-!NUM!"
        )
    )
)
(
    echo AURORA_J773G_BOOT_VERDICT=1
    echo boot=!RUN!
    echo cpus=%NUMBER_OF_PROCESSORS%
    echo system_manufacturer=!MFR!
    echo testsigning=!TESTSIGNING!
    echo halext_loaded=!HAL!
    echo applenvme_service=!NVME_SERVICE!
    echo appleserial_loaded=!SERIAL!
    echo usb_xhci_loaded=!USB_XHCI!
    echo usb_disks=!USB_DISKS!
    echo other_bus_disks_online=!OTHER_ONLINE!
    echo pnp_problem_lines=!PROBLEMS!
    echo optional_devices_found=!OPT_FOUND!
    echo optional_devices_started=!OPT_STARTED!
    echo optional_devices_problem=!OPT_PROBLEM!
    echo esp=!ESP!
) >"%OUT%\summary.txt"
set "COPIED=0"
if defined RUN (
    xcopy.exe "%OUT%\*" "!EVROOT!\!RUN!\" /E /I /Y /Q >nul 2>&1
    copy /y "%OUT%\summary.txt" "!ESP!\NTASI\last-boot.txt" >nul 2>&1
    if exist "!EVROOT!\!RUN!\summary.txt" set "COPIED=1"
)
if defined ESP mountvol.exe !ESP!\ /D >nul 2>&1
rem The same summary on the serial port (aura forwards it to the host's second
rem CDC port), after the ESP copy, only if AppleSerial gave the port.
set "SERIAL_PORT=0"
if "!SERIAL!"=="1" (
    set "RUN_CMD=cmd.exe /c mode COM1"
    call :run 20 serial-query
    if "!RUN_RC!"=="0" set "SERIAL_PORT=1"
)
if "!SERIAL_PORT!"=="1" (
    set "RUN_CMD=cmd.exe /c type %OUT%\summary.txt > COM1"
    call :run 30 serial-summary
)
rem After the last allowed run the task removes itself.
if "!RUN!"=="boot-030" schtasks.exe /delete /tn J773gBootEvidence /f >nul 2>&1
if defined ESP if not defined RUN schtasks.exe /delete /tn J773gBootEvidence /f >nul 2>&1

rem End action, host QEMU only (install-from-mac.sh's verification boot).
set "END="
if exist "%S%j773g-boot-evidence.end" (
    for /f "usebackq delims=" %%A in ("%S%j773g-boot-evidence.end") do set "END=%%A"
    del /f /q "%S%j773g-boot-evidence.end" >nul 2>&1
)
>"%OUT%\end.txt" echo end=!END! manufacturer=!MFR! copied=!COPIED!
if /i "!END!"=="shutdown" if /i "!MFR!"=="QEMU" (
    shutdown.exe /s /f /t 30 /c "J773g boot evidence done (host QEMU)" >>"%OUT%\end.txt" 2>&1
)
if "!COPIED!"=="1" (exit /b 0) else (exit /b 1)

:run
rem %1 seconds, %2 name, command line in RUN_CMD; RUN_RC = its exit code
"%TOOL%" run %~1 "%OUT%\%~2.txt" !RUN_CMD! >"%OUT%\%~2.run" 2>&1
set "RUN_RC=!ERRORLEVEL!"
exit /b 0
