@echo off
rem DualBootM4: una sola vez, como SYSTEM: firma los drivers finales y los deja en el almacen.
set "R=%SystemDrive%\ProgramData\DualBootM4"
"%~dp0aurora-j773g-disks.exe" run 900 "%R%\preparar.txt" powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%R%\instalar\instalar-drivers.ps1" -Preparar >"%R%\preparar.run" 2>&1
>"%R%\preparar.rc" echo rc=%ERRORLEVEL%
pnputil.exe /enum-drivers >"%R%\drivers.txt" 2>&1
for %%D in (D E F G H I J K L M N O P Q R S T U V W X Y Z) do if exist "%%D:\DBM-SERVICIO.TAG" (
    mkdir "%%D:\resultado" >nul 2>&1
    copy /y "%R%\preparar.*" "%%D:\resultado\" >nul 2>&1
    copy /y "%R%\drivers.txt" "%%D:\resultado\" >nul 2>&1
    copy /y "%R%\instalar.log" "%%D:\resultado\" >nul 2>&1
)
exit /b 0
