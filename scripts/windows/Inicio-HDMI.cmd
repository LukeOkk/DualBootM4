@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -Command "if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {exit 1}"
if errorlevel 1 (
 echo Ejecuta este archivo como administrador.
 pause
 exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ".\Recuperar-Ethernet.ps1" > ethernet.txt 2>&1
type ethernet.txt
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File ".\comprobar121.ps1" > estado121.txt 2>&1
type estado121.txt
".\HDMI-ARM64.exe" > salida.txt 2>&1
if errorlevel 1 goto inactivo
type salida.txt
".\Selector-HDMI.exe"
goto fin
:inactivo
type salida.txt
echo HDMI sin flujo confirmado. Se conserva la salida de arranque.
:fin
pause
