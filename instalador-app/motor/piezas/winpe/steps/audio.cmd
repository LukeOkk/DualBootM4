@echo off
rem SPDX-License-Identifier: MIT
rem J773g WinPE step "audio": AppleAopAudio on the T8132 AOP (ACPI\NTAS0081, Mu's
rem J773GAUD SSDT, published only when aura set /chosen aura,windows-audio-j773g-v1).
rem
rem Contract with j773g-winpe.cmd (:step): PKG, RAM, TOOL, ESP and STEP_ARG come
rem from the caller; this step writes only %RAM%\audio; it always exits 0; its
rem verdict is the verdict= line of %RAM%\audio\result.txt.
rem
rem   STEP_ARG empty or 3  T8132BootPolicy stays absent = 3, PROBE_ONLY: the driver
rem                        maps and checks the hand-off page and holds the SN012776
rem                        amplifier in shutdown (SDZ low); nothing starts the AOP.
rem   STEP_ARG 2           after the first start, T8132BootPolicy = 2 (PREPARE: DAPF,
rem                        dart-aop and boot arguments programmed and read back, still
rem                        no CPU_RUN) and the device is restarted once.
rem
rem Ways it could fail, written before the script, and the answer:
rem   - no NTAS0081 (Mu withheld the table): verdict absent, nothing loaded;
rem   - no package in this image: verdict no_package;
rem   - any other argument: verdict bad_arg, nothing loaded;
rem   - drvload or the restart hangs: each runs under aurora-j773g-disks run;
rem   - the driver refuses the hand-off (problem code): the verdict says which,
rem     T8132Status (Device Parameters) is exported for the decoder.
setlocal EnableExtensions EnableDelayedExpansion
set "OUT=%RAM%\audio"
if not exist "%OUT%" mkdir "%OUT%"
set "RES=%OUT%\result.txt"
type nul >"%RES%"
set "AOP=%PKG%\apple-aop-audio"

"%TOOL%" devices "ACPI\NTAS0081" >"%OUT%\devices-0.txt" 2>&1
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
if not exist "%AOP%\AppleAopAudio.inf" (
    >>"%RES%" echo verdict=no_package
    exit /b 0
)
set "POLICY=3"
if defined STEP_ARG (
    set "POLICY=bad"
    for %%P in (2 3) do if "!STEP_ARG!"=="%%P" set "POLICY=%%P"
)
if "!POLICY!"=="bad" (
    >>"%RES%" echo verdict=bad_arg
    exit /b 0
)
>>"%RES%" echo policy=!POLICY!

"%TOOL%" run 180 "%OUT%\drvload.txt" drvload.exe "%AOP%\AppleAopAudio.inf" >"%OUT%\drvload.run" 2>&1
>>"%RES%" echo drvload_rc=!ERRORLEVEL!
"%TOOL%" sleep 3000
"%TOOL%" devices "ACPI\NTAS0081" >"%OUT%\devices-1.txt" 2>&1
call :census "%OUT%\devices-1.txt"
set "VERDICT=!C_STATE!"
reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\!C_INST!" /s >"%OUT%\enum-1.txt" 2>&1

if "!STEP_ARG!"=="2" (
    reg.exe add "HKLM\SYSTEM\CurrentControlSet\Enum\!C_INST!\Device Parameters" /v T8132BootPolicy /t REG_DWORD /d 2 /f >"%OUT%\policy.txt" 2>&1
    if errorlevel 1 (
        >>"%RES%" echo policy_write=failed
    ) else (
        >>"%RES%" echo policy_write=2
        "%TOOL%" run 180 "%OUT%\restart.txt" pnputil.exe /restart-device "!C_INST!" >"%OUT%\restart.run" 2>&1
        >>"%RES%" echo restart_rc=!ERRORLEVEL!
        "%TOOL%" sleep 3000
        "%TOOL%" devices "ACPI\NTAS0081" >"%OUT%\devices-2.txt" 2>&1
        call :census "%OUT%\devices-2.txt"
        set "VERDICT=prepare_!C_STATE!"
        reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\!C_INST!" /s >"%OUT%\enum-2.txt" 2>&1
    )
)
>>"%RES%" echo verdict=!VERDICT!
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
