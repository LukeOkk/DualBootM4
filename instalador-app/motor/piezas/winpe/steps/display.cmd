@echo off
rem SPDX-License-Identifier: MIT
rem J773g WinPE step "display": AppleDisplayExt on the HDMI DCP (dcpext0,
rem ACPI\AURA8182, Mu's AURA773D SSDT, published only on the gate FDs with
rem PcdAppleJ773gDisplayDevice and every admission check passed).
rem
rem Contract with j773g-winpe.cmd (:step): PKG, RAM, TOOL, ESP and STEP_ARG come
rem from the caller; this step writes only %RAM%\display; it always exits 0; its
rem verdict is the verdict= line of %RAM%\display\result.txt.
rem
rem AppleDisplayExt on J773G is WAKE-only RTKit and sends no SET_POWER and no
rem SET_MODE at start: the boot image stays until an IddCx monitor commits a mode,
rem and WinPE has no IddCx monitor here (AppleDisplayExtIdd is not loaded), so a
rem started device with the boot picture intact is the expected good result.
rem
rem Ways it could fail, written before the script, and the answer:
rem   - no AURA8182 (Mu withheld the table): verdict absent, nothing loaded;
rem   - no package in this image: verdict no_package;
rem   - drvload hangs: it runs under aurora-j773g-disks run;
rem   - the driver refuses the board (problem code): the verdict says which; the
rem     device's registry (Device Parameters, driver key) is exported.
setlocal EnableExtensions EnableDelayedExpansion
set "OUT=%RAM%\display"
if not exist "%OUT%" mkdir "%OUT%"
set "RES=%OUT%\result.txt"
type nul >"%RES%"
set "DISP=%PKG%\apple-display-ext"

"%TOOL%" devices "ACPI\AURA8182" >"%OUT%\devices-0.txt" 2>&1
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
call :census "%OUT%\devices-0.txt"
>>"%RES%" echo instance=!C_INST!
if not exist "%DISP%\AppleDisplayExt.inf" (
    >>"%RES%" echo verdict=no_package
    exit /b 0
)
"%TOOL%" run 180 "%OUT%\drvload.txt" drvload.exe "%DISP%\AppleDisplayExt.inf" >"%OUT%\drvload.run" 2>&1
>>"%RES%" echo drvload_rc=!ERRORLEVEL!
"%TOOL%" sleep 5000
"%TOOL%" devices "ACPI\AURA8182" >"%OUT%\devices-1.txt" 2>&1
call :census "%OUT%\devices-1.txt"
reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\!C_INST!" /s >"%OUT%\enum-1.txt" 2>&1
>>"%RES%" echo idd=not_loaded
>>"%RES%" echo verdict=!C_STATE!
exit /b 0

:census
rem %1 output of aurora-j773g-disks devices: C_INST (first instance) and C_STATE
rem (started, problem_N, not_started, absent).
set "C_FOUND=0"
set "C_STARTED=0"
set "C_PROBLEM=0"
set "C_PNUM="
for /f "usebackq tokens=1,* delims==" %%A in ("%~1") do (
    if "%%A"=="DEVICES_FOUND" set "C_FOUND=%%B"
    if "%%A"=="DEVICES_STARTED" set "C_STARTED=%%B"
    if "%%A"=="DEVICES_PROBLEM" set "C_PROBLEM=%%B"
)
for /f "usebackq tokens=1,3,9 delims== " %%A in ("%~1") do (
    if "%%A"=="DEVICE" if not defined C_PNUM (
        set "C_INST=%%B"
        set "C_PNUM=%%C"
    )
)
if "!C_FOUND!"=="0" (set "C_STATE=absent") else if not "!C_STARTED!"=="0" (set "C_STATE=started") else if not "!C_PROBLEM!"=="0" (set "C_STATE=problem_!C_PNUM!") else (set "C_STATE=not_started")
exit /b 0
