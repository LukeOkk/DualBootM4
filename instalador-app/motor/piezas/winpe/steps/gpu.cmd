@echo off
rem SPDX-License-Identifier: MIT
rem J773g WinPE step "gpu": the G16G firmware start probe (AppleAgxWddm with the
rem J773g probe INF, AgxwStartMode 'G16B'; Glass integration/agx-wddm-g16g) on
rem ACPI\AURA8132, which Mu publishes only with PcdAppleJ773gGpu and aura's
rem /chosen aura,windows-gpu-j773g-v1.
rem
rem Contract with j773g-winpe.cmd (:step): PKG, RAM, TOOL, ESP and STEP_ARG come
rem from the caller; this step writes only %RAM%\gpu and the probe's own driver
rem key; it always exits 0; its verdict is the verdict= line of
rem %RAM%\gpu\result.txt.
rem
rem   1. ACPI\AURA8132 absent (Mu withheld GPU0) or no package: say so, stop.
rem   2. drvload the probe package: AppleAgxWddm binds with AgxwStartMode 'G16B';
rem      the first start is unarmed, records _CRS/_DSD admission in
rem      AgxwG16BootOutcome, touches no register and fails. The screen may go
rem      black after it (h1, 2026-12-14: black until the power-off, after the
rem      UNARMED start): do not count on the iBoot framebuffer; gpu runs last.
rem   3. Only when STEP_ARG is exactly 0, 3, 4 or 6, optionally followed by p
rem      (J773GSTEPS gpu:N or gpu:Np): the driver key gets AgxwG16StopAfter = N
rem      (3 up to POWER, 4 up to IDENTITY, 6 up to GRAPH, 0 up to READY), then
rem      AgxwG16Flags = 1 with p (ALLOW_POWER_WRITES: the probe may raise the
rem      GFX TVM/PS itself; h1 read GFX off, and without it POWER stops with
rem      ERR_POWER), 0 without, then the one-shot AgxwBootArm = 'G16B',
rem      then pnputil /restart-device; the armed start writes AgxwG16BootTrace and
rem      fails too. Plain "gpu" (no argument) never arms. Decode:
rem      integration/agx-wddm-g16g/decode-g16-trace.py (unarmed.reg, armed.reg).
rem
rem Ways it could fail, written before the script, and the answer:
rem   - an argument other than 0/3/4/6 with an optional p (or with spaces):
rem     nothing is armed (bad_stop_after); the INF's StopAfter 3 stands and
rem     AgxwG16Flags stays absent (= 0);
rem   - the StopAfter write fails: nothing is armed (stop_after_write_failed), so
rem     an arm can never meet a stale stage;
rem   - the Flags write fails: nothing is armed (flags_write_failed); without p
rem     the step writes 0 rather than leaving the value alone, so an earlier
rem     gpu:Np in the same boot cannot carry power writes over;
rem   - the arm write fails: arm_write_failed, no restart;
rem   - drvload or the restart hangs: each runs under aurora-j773g-disks run.
setlocal EnableExtensions EnableDelayedExpansion
set "G16=%PKG%\agx-wddm-j773g-probe"
set "OUT=%RAM%\gpu"
if not exist "%OUT%" mkdir "%OUT%"
set "RES=%OUT%\result.txt"
type nul >"%RES%"

"%TOOL%" devices "ACPI\AURA8132" >"%OUT%\devices-0.txt" 2>&1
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
set "INST=!C_INST!"
>>"%RES%" echo instance=!INST!
if not exist "%G16%\AppleAgxWddm.inf" (
    >>"%RES%" echo verdict=no_package
    exit /b 0
)
"%TOOL%" run 180 "%OUT%\drvload.txt" drvload.exe "%G16%\AppleAgxWddm.inf" >"%OUT%\drvload.run" 2>&1
>>"%RES%" echo gpu_drvload_rc=!ERRORLEVEL!
"%TOOL%" sleep 3000
"%TOOL%" devices "ACPI\AURA8132" >"%OUT%\devices-1.txt" 2>&1
call :census "%OUT%\devices-1.txt"
set "VERDICT=unarmed_!C_STATE!"
set "DRV="
rem Percent expansion here (the FOR /F command runs in a child cmd); an ACPI
rem instance ID carries no cmd metacharacter.
for /f "tokens=3" %%A in ('reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\%INST%" /v Driver 2^>nul ^| find.exe /i "Driver"') do set "DRV=%%A"
if not defined DRV (
    >>"%RES%" echo gpu_driver_key=absent
    >>"%RES%" echo verdict=!VERDICT!
    exit /b 0
)
set "KEY=HKLM\SYSTEM\CurrentControlSet\Control\Class\!DRV!"
>>"%RES%" echo gpu_driver_key=!KEY!
reg.exe export "!KEY!" "%OUT%\unarmed.reg" /y >"%OUT%\export-0.txt" 2>&1
reg.exe query "HKLM\SYSTEM\CurrentControlSet\Enum\!INST!" /s >"%OUT%\enum-1.txt" 2>&1
if not defined STEP_ARG (
    >>"%RES%" echo gpu_armed=0
    >>"%RES%" echo verdict=!VERDICT!
    exit /b 0
)
rem Only the qualified stages arm (an empty or padded value, or any other number,
rem does not): the driver key keeps the INF default 3 unless this exact value was
rem written.
set "OKSTOP="
set "FLAGS=0"
for %%S in (0 3 4 6) do (
    if "!STEP_ARG!"=="%%S" set "OKSTOP=%%S"
    if /i "!STEP_ARG!"=="%%Sp" (
        set "OKSTOP=%%S"
        set "FLAGS=1"
    )
)
if not defined OKSTOP (
    >>"%RES%" echo gpu_armed=0
    >>"%RES%" echo bad_stop_after=1
    >>"%RES%" echo verdict=bad_arg
    exit /b 0
)
reg.exe add "!KEY!" /v AgxwG16StopAfter /t REG_DWORD /d !OKSTOP! /f >"%OUT%\stop-after.txt" 2>&1
if errorlevel 1 (
    >>"%RES%" echo gpu_armed=0
    >>"%RES%" echo stop_after_write_failed=1
    >>"%RES%" echo verdict=stop_after_write_failed
    exit /b 0
)
reg.exe add "!KEY!" /v AgxwG16Flags /t REG_DWORD /d !FLAGS! /f >"%OUT%\flags.txt" 2>&1
if errorlevel 1 (
    >>"%RES%" echo gpu_armed=0
    >>"%RES%" echo flags_write_failed=1
    >>"%RES%" echo verdict=flags_write_failed
    exit /b 0
)
>>"%RES%" echo g16_flags=!FLAGS!
reg.exe add "!KEY!" /v AgxwBootArm /t REG_DWORD /d 0x47313642 /f >"%OUT%\arm.txt" 2>&1
if errorlevel 1 (
    >>"%RES%" echo gpu_armed=0
    >>"%RES%" echo arm_write_failed=1
    >>"%RES%" echo verdict=arm_write_failed
    exit /b 0
)
>>"%RES%" echo gpu_armed=1
>>"%RES%" echo stop_after=!OKSTOP!
"%TOOL%" run 240 "%OUT%\restart.txt" pnputil.exe /restart-device "!INST!" >"%OUT%\restart.run" 2>&1
>>"%RES%" echo gpu_restart_rc=!ERRORLEVEL!
"%TOOL%" sleep 3000
reg.exe export "!KEY!" "%OUT%\armed.reg" /y >"%OUT%\export-1.txt" 2>&1
"%TOOL%" devices "ACPI\AURA8132" >"%OUT%\devices-2.txt" 2>&1
call :census "%OUT%\devices-2.txt"
>>"%RES%" echo verdict=armed_!C_STATE!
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
