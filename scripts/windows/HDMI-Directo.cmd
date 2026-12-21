@echo off
"%~dp0HDMI-ARM64.exe" --1080p > "%~dp0prueba-directa.txt" 2>&1
echo Resultado %errorlevel% >> "%~dp0prueba-directa.txt"
type "%~dp0prueba-directa.txt"
if /i not "%~1"=="auto" pause
