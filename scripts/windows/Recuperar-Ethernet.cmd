@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Recuperar-Ethernet.ps1" > "%~dp0ethernet.txt" 2>&1
type "%~dp0ethernet.txt"
pause
