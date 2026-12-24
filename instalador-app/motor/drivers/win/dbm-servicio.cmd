@echo off
rem DualBootM4: WinPE desechable (solo en QEMU). Copia el paquete al Windows del Corsair y pone el envoltorio.
setlocal EnableExtensions EnableDelayedExpansion
wpeinit
wpeutil WaitForRemovableStorage >nul 2>&1
set "MED="
set "WIN="
for /l %%T in (1,1,40) do (
    if not defined WIN (
        for %%D in (C D E F G H I J K L M N O P Q R S T U V W Y Z) do (
            if exist "%%D:\DBM-SERVICIO.TAG" set "MED=%%D:"
            if exist "%%D:\Windows\Setup\Scripts\j773g-boot-evidence.cmd" if exist "%%D:\Windows\System32\ntoskrnl.exe" set "WIN=%%D:"
        )
        if not defined WIN ping.exe -n 3 127.0.0.1 >nul 2>&1
    )
)
if not defined MED goto fin
set "R=%MED%\resultado.txt"
>"%R%" echo inicio=1 med=%MED% win=%WIN%
if not defined WIN (
    >>"%R%" echo error=sin_windows
    (echo list disk& echo list volume)>X:\dp.txt
    diskpart /s X:\dp.txt >"%MED%\diskpart.txt" 2>&1
    goto fin
)
set "S=%WIN%\Windows\Setup\Scripts"
set "P=%WIN%\ProgramData\DualBootM4\instalar"
xcopy.exe "%MED%\DBM" "%P%\" /E /I /Y /H /Q >"%MED%\copia.txt" 2>&1
>>"%R%" echo copia=!ERRORLEVEL!
find.exe /c "DBM-ENVOLTORIO" "%S%\j773g-boot-evidence.cmd" >nul 2>&1
if errorlevel 1 (
    copy /y "%S%\j773g-boot-evidence.cmd" "%S%\j773g-boot-evidence.orig.cmd" >nul
    >>"%R%" echo original=!ERRORLEVEL!
)
if not exist "%S%\j773g-boot-evidence.orig.cmd" (
    >>"%R%" echo error=sin_original
    goto fin
)
copy /y "%MED%\dbm-preparar.cmd" "%S%\dbm-preparar.cmd" >nul
>>"%R%" echo preparar=!ERRORLEVEL!
>"%S%\j773g-boot-evidence.end" echo shutdown
copy /y "%MED%\envoltorio.cmd" "%S%\j773g-boot-evidence.cmd" >nul
>>"%R%" echo envoltorio=!ERRORLEVEL!
>>"%R%" echo hecho=1
:fin
wpeutil shutdown
