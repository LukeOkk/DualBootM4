@echo off
rem DBM-ENVOLTORIO temporal: prepara los drivers una vez, restaura j773g-boot-evidence.cmd y reinicia una vez.
if exist "%~dp0j773g-boot-evidence.orig.cmd" (
    call "%~dp0dbm-preparar.cmd"
    move /y "%~dp0j773g-boot-evidence.orig.cmd" "%~dp0j773g-boot-evidence.cmd" >nul 2>&1
    del /f /q "%~dp0dbm-preparar.cmd" >nul 2>&1
    if not exist "%~dp0j773g-boot-evidence.orig.cmd" shutdown.exe /r /f /t 5 /c "DualBootM4: drivers preparados"
    exit /b 0
)
