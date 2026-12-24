@echo off
rem SPDX-License-Identifier: MIT
rem J773g WinPE step "nic": AuroraBcm5776xNet on the internal BCM57762 Ethernet
rem (PCI\VEN_14E4&DEV_1682 behind apcie port 2; present only when aura's PCIe
rem hand-off and Mu's PCI0 publication are both on).
rem
rem Contract with j773g-winpe.cmd (:step): PKG, RAM, TOOL, ESP and STEP_ARG come
rem from the caller; this step writes only %RAM%\nic; it always exits 0; its
rem verdict is the verdict= line of %RAM%\nic\result.txt. The driver's own
rem evidence script (drivers\AuroraBcm5776xNet\winpe\net-evidence.cmd, shipped as
rem steps\net-evidence.cmd) does the load, DHCP, the gateway and 100 pings and
rem writes net.txt / net-result.txt here; tools/decode_telemetry.py --registry
rem net.txt turns its B57* telemetry into JSON.
rem
rem Ways it could fail, written before the script, and the answer:
rem   - no 14e4:1682 function (no PCIe root published): verdict absent, nothing
rem     loaded;
rem   - no package in this image, or no net-evidence.cmd: verdict no_package;
rem   - drvload, DHCP or the pings hang: the whole step is one process tree under
rem     the caller's deadline (aurora-j773g-disks run stops all of it);
rem   - no cable or no DHCP server: verdict no_ping (net-evidence exit 31), the
rem     PnP state and B57* telemetry are kept.
setlocal EnableExtensions EnableDelayedExpansion
set "OUT=%RAM%\nic"
if not exist "%OUT%" mkdir "%OUT%"
set "RES=%OUT%\result.txt"
type nul >"%RES%"
set "NIC=%PKG%\aurora-bcm5776x-net"

"%TOOL%" devices "PCI\VEN_14E4&DEV_1682" >"%OUT%\devices-0.txt" 2>&1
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
if not exist "%NIC%\AuroraBcm5776xNet.inf" (
    >>"%RES%" echo verdict=no_package
    exit /b 0
)
if not exist "%~dp0net-evidence.cmd" (
    >>"%RES%" echo verdict=no_package
    >>"%RES%" echo net_evidence=missing
    exit /b 0
)
call "%~dp0net-evidence.cmd" "%NIC%" "%OUT%"
set "NET_RC=!ERRORLEVEL!"
>>"%RES%" echo net_evidence_rc=!NET_RC!
"%TOOL%" devices "PCI\VEN_14E4&DEV_1682" >"%OUT%\devices-1.txt" 2>&1
call :census "%OUT%\devices-1.txt"
>>"%RES%" echo pnp_state=!C_STATE!
if exist "%OUT%\net-result.txt" for /f "usebackq tokens=1,* delims==" %%A in ("%OUT%\net-result.txt") do (
    if /i "%%A"=="ping_replies" >>"%RES%" echo ping_replies=%%B
    if /i "%%A"=="gateway" if not "%%B"=="" >>"%RES%" echo gateway_seen=1
)
set "VERDICT=!C_STATE!"
if "!NET_RC!"=="0" set "VERDICT=net_ok"
if "!NET_RC!"=="31" set "VERDICT=no_ping"
if "!NET_RC!"=="30" set "VERDICT=drvload_failed"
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
