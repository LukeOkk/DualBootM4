@echo off
rem SPDX-License-Identifier: MIT
rem
rem WinPE evidence step for AuroraBcm5776xNet (J773g internal Ethernet).
rem   net-evidence.cmd <package-dir> <evidence-dir> [http-url]
rem package-dir: AuroraBcm5776xNet.inf/.sys/.cat (signed with the J773g test CA)
rem evidence-dir: e.g. X:\evidence\run-NNN ; writes net.txt and net-result.txt
rem http-url: optional, a ~100 MiB file on the Deck (throughput measurement)
rem Locale-independent: the default gateway comes from "route print", not
rem from ipconfig's translated labels. Nothing here writes to a disk other
rem than the evidence directory.
setlocal EnableExtensions EnableDelayedExpansion

set "PKG=%~1"
set "OUT=%~2"
set "URL=%~3"
if "%PKG%"=="" exit /b 20
if "%OUT%"=="" exit /b 20
if not exist "%OUT%" mkdir "%OUT%"
set "LOG=%OUT%\net.txt"
set "RES=%OUT%\net-result.txt"

echo == AuroraBcm5776xNet WinPE evidence %DATE% %TIME% >"%LOG%"
echo == drvload >>"%LOG%"
drvload "%PKG%\AuroraBcm5776xNet.inf" >>"%LOG%" 2>&1
set "DRVLOAD=!ERRORLEVEL!"
echo == wpeutil InitializeNetwork >>"%LOG%"
wpeutil InitializeNetwork >>"%LOG%" 2>&1
rem DHCP and autonegotiation need a few seconds.
ping -n 8 127.0.0.1 >nul

echo == pnputil net class >>"%LOG%"
pnputil /enum-devices /connected /class Net /drivers >>"%LOG%" 2>&1
echo == pnputil PCI bus >>"%LOG%"
pnputil /enum-devices /bus PCI /connected >>"%LOG%" 2>&1
echo == pnputil resources of 14e4:1682 >>"%LOG%"
pnputil /enum-devices /deviceid "PCI\VEN_14E4&DEV_1682" /resources >>"%LOG%" 2>&1
echo == driver telemetry (Device Parameters\B57*) >>"%LOG%"
reg query "HKLM\SYSTEM\CurrentControlSet\Enum\PCI" /s /f B57 /v >>"%LOG%" 2>&1
echo == ipconfig /all >>"%LOG%"
ipconfig /all >>"%LOG%" 2>&1
echo == netsh interfaces >>"%LOG%"
netsh interface ipv4 show interfaces >>"%LOG%" 2>&1
netsh interface ipv4 show addresses >>"%LOG%" 2>&1
echo == route print >>"%LOG%"
route print -4 >>"%LOG%" 2>&1

set "GW="
for /f "tokens=3" %%g in ('route print -4 0.0.0.0 ^| findstr /r /c:"^ *0\.0\.0\.0 *0\.0\.0\.0"') do (
    if not defined GW set "GW=%%g"
)
set "PINGOK=0"
if defined GW (
    echo == ping %GW% x100 >>"%LOG%"
    ping -n 100 -w 1000 %GW% >"%OUT%\ping.txt" 2>&1
    type "%OUT%\ping.txt" >>"%LOG%"
    for /f %%c in ('findstr /r /c:"TTL=" "%OUT%\ping.txt" ^| find /c /v ""') do set "PINGOK=%%c"
) else (
    echo == no default gateway >>"%LOG%"
)

set "HTTP=skipped"
if not "%URL%"=="" (
    where curl.exe >nul 2>&1
    if errorlevel 1 (
        set "HTTP=no-curl"
    ) else (
        echo == HTTP GET %URL% >>"%LOG%"
        for /f "tokens=1-3" %%a in ('curl.exe -s -o NUL -w "%%{size_download} %%{time_total} %%{speed_download}" "%URL%"') do (
            set "HTTP=bytes=%%a seconds=%%b bytes_per_s=%%c"
        )
        echo !HTTP! >>"%LOG%"
    )
)

echo == registry after traffic >>"%LOG%"
reg query "HKLM\SYSTEM\CurrentControlSet\Enum\PCI" /s /f B57 /v >>"%LOG%" 2>&1

>"%RES%" (
    echo drvload=%DRVLOAD%
    echo gateway=%GW%
    echo ping_replies=%PINGOK%/100
    echo http=%HTTP%
)
type "%RES%" >>"%LOG%"
if not "%DRVLOAD%"=="0" exit /b 30
if "%PINGOK%"=="0" exit /b 31
exit /b 0
