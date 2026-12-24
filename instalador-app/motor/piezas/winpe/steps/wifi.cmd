@echo off
rem SPDX-License-Identifier: MIT
rem J773g WinPE step "wifi": BCM4388 C2 "sakhalin" Wi-Fi (PCI\VEN_14E4&DEV_4434,
rem AppleBcmWifi) and Bluetooth (PCI\VEN_14E4&DEV_5F72, AppleBcmBluetooth) behind
rem apcie port 0, with AppleDart for the wireless DART when Mu publishes it
rem (ACPI\NTAS0011). Present only when aura's PCIe and radio hand-offs ran.
rem
rem Contract with j773g-winpe.cmd (:step): PKG, RAM, TOOL, ESP and STEP_ARG come
rem from the caller; this step writes only %RAM%\wifi (the firmware bundle, when
rem the image carries one, copies its blobs to X:\NTASI\wireless, in RAM); it
rem always exits 0; its verdict is the verdict= line of %RAM%\wifi\result.txt.
rem
rem   STEP_ARG empty  DART (if published), then Wi-Fi, then Bluetooth
rem   STEP_ARG bt     DART and Bluetooth only (the BT-first session)
rem   STEP_ARG wifi   DART and Wi-Fi only
rem
rem Firmware and calibration are never in this repository: the per-machine bundle
rem made by tools/make-apple-bcm-wireless-device-manifest.py
rem (ntasi-wireless-firmware-install.cmd + blobs) is used when build-winpe.sh put
rem it in the image (X:\NTASI\j773g\wireless) or the project ESP carries it
rem (\NTASI\j773g\wireless); without it the drivers start without firmware and
rem fail, which is still a verdict.
rem
rem Ways it could fail, written before the script, and the answer:
rem   - neither radio function present (no PCIe root): verdict absent;
rem   - a package missing: that function is reported no_package, the others go on;
rem   - drvload, the bundle or a restart hangs: each runs under aurora-j773g-disks
rem     run, and the whole step under the caller's deadline;
rem   - any other argument: verdict bad_arg, nothing loaded.
setlocal EnableExtensions EnableDelayedExpansion
set "OUT=%RAM%\wifi"
if not exist "%OUT%" mkdir "%OUT%"
set "RES=%OUT%\result.txt"
type nul >"%RES%"
set "WANT_WIFI=1"
set "WANT_BT=1"
set "WIFI_INST="
set "BT_INST="
set "DART_INST="
if defined STEP_ARG (
    set "WANT_WIFI=bad"
    if /i "!STEP_ARG!"=="bt" (
        set "WANT_WIFI=0"
        set "WANT_BT=1"
    )
    if /i "!STEP_ARG!"=="wifi" (
        set "WANT_WIFI=1"
        set "WANT_BT=0"
    )
)
if "!WANT_WIFI!"=="bad" (
    >>"%RES%" echo verdict=bad_arg
    exit /b 0
)

"%TOOL%" devices "PCI\VEN_14E4&DEV_4434" "PCI\VEN_14E4&DEV_5F72" "ACPI\NTAS0011" >"%OUT%\devices-0.txt" 2>&1
set "RC=!ERRORLEVEL!"
if "!RC!"=="10" (
    >>"%RES%" echo verdict=absent
    exit /b 0
)
if not "!RC!"=="0" (
    >>"%RES%" echo verdict=census_failed
    >>"%RES%" echo census_rc=!RC!
    exit /b 0
)
call :state "PCI\VEN_14E4&DEV_4434" 0 WIFI
call :state "PCI\VEN_14E4&DEV_5F72" 0 BT
call :state "ACPI\NTAS0011" 0 DART
>>"%RES%" echo wifi_present=!WIFI_STATE!
>>"%RES%" echo bt_present=!BT_STATE!
>>"%RES%" echo dart_present=!DART_STATE!

set "BUNDLE="
if exist "%PKG%\..\wireless\ntasi-wireless-firmware-install.cmd" set "BUNDLE=%PKG%\..\wireless"
if not defined BUNDLE if defined ESP if exist "%ESP%NTASI\j773g\wireless\ntasi-wireless-firmware-install.cmd" set "BUNDLE=%ESP%NTASI\j773g\wireless"
if defined BUNDLE (
    >>"%RES%" echo firmware=bundle
    "%TOOL%" run 300 "%OUT%\bundle-0.txt" cmd.exe /d /c "!BUNDLE!\ntasi-wireless-firmware-install.cmd" >"%OUT%\bundle-0.run" 2>&1
    >>"%RES%" echo bundle_rc=!ERRORLEVEL!
) else (
    >>"%RES%" echo firmware=absent
)

if not "!DART_STATE!"=="absent" call :load dart apple-dart AppleDart
if "!WANT_WIFI!"=="1" if not "!WIFI_STATE!"=="absent" call :load wifi apple-bcm-wifi AppleBcmWifi
if "!WANT_BT!"=="1" if not "!BT_STATE!"=="absent" call :load bt apple-bcm-bluetooth AppleBcmBluetooth
rem The bundle sets Bluetooth's FirmwarePackagePath on the DRIVER key, which only
rem exists once the driver is installed: once more, then one restart of BT.
if defined BUNDLE if "!WANT_BT!"=="1" if not "!BT_STATE!"=="absent" (
    "%TOOL%" run 300 "%OUT%\bundle-1.txt" cmd.exe /d /c "!BUNDLE!\ntasi-wireless-firmware-install.cmd" >"%OUT%\bundle-1.run" 2>&1
    if defined BT_INST "%TOOL%" run 180 "%OUT%\restart-bt.txt" pnputil.exe /restart-device "!BT_INST!" >"%OUT%\restart-bt.run" 2>&1
)
"%TOOL%" sleep 3000
"%TOOL%" devices "PCI\VEN_14E4&DEV_4434" "PCI\VEN_14E4&DEV_5F72" "ACPI\NTAS0011" >"%OUT%\devices-9.txt" 2>&1
call :state "PCI\VEN_14E4&DEV_4434" 9 WIFI
call :state "PCI\VEN_14E4&DEV_5F72" 9 BT
call :state "ACPI\NTAS0011" 9 DART
>>"%RES%" echo wifi_state=!WIFI_STATE!
>>"%RES%" echo bt_state=!BT_STATE!
>>"%RES%" echo dart_state=!DART_STATE!
if defined WIFI_INST reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\!WIFI_INST!" /s >"%OUT%\enum-wifi.txt" 2>&1
if defined BT_INST reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\!BT_INST!" /s >"%OUT%\enum-bt.txt" 2>&1
set "VERDICT=absent"
if not "!BT_STATE!"=="absent" set "VERDICT=bt_!BT_STATE!"
if "!WANT_WIFI!"=="1" if not "!WIFI_STATE!"=="absent" set "VERDICT=!WIFI_STATE!"
>>"%RES%" echo verdict=!VERDICT!
exit /b 0

:load
rem %1 short name, %2 package directory, %3 INF/driver base name
if not exist "%PKG%\%~2\%~3.inf" (
    >>"%RES%" echo %~1_load=no_package
    exit /b 0
)
"%TOOL%" run 180 "%OUT%\drvload-%~1.txt" drvload.exe "%PKG%\%~2\%~3.inf" >"%OUT%\drvload-%~1.run" 2>&1
>>"%RES%" echo %~1_drvload_rc=!ERRORLEVEL!
exit /b 0

:state
rem %1 instance-ID prefix, %2 census number (0 before, 9 after), %3 variable stem:
rem <stem>_STATE (absent, started, problem_N, not_started) and <stem>_INST.
set "%~3_STATE=absent"
set "S_PRE=%~1"
for /f "usebackq tokens=1,3,5,9,11 delims== " %%A in ("%OUT%\devices-%~2.txt") do (
    if "%%A"=="DEVICE" (
        set "S_ID=%%B"
        if /i "!S_ID:%~1=!" neq "!S_ID!" (
            set "%~3_INST=%%B"
            if "%%C"=="0" (set "%~3_STATE=absent") else if "%%E"=="1" (set "%~3_STATE=started") else if not "%%D"=="0" (set "%~3_STATE=problem_%%D") else (set "%~3_STATE=not_started")
        )
    )
)
exit /b 0
