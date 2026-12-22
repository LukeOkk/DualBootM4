@echo off
rem Vulkan directo con el monton de memoria de video fijado en 4 GiB. Steam debe estar abierto antes.
tasklist /FI "IMAGENAME eq steam.exe" | find /I "steam.exe" >nul
if errorlevel 1 (
  start "" "C:\Program Files (x86)\Steam\steam.exe" -silent
  ping -n 60 127.0.0.1 >nul
)
taskkill /IM cs2.exe /F >nul 2>&1
set HK_SYSMEM=4294967296
cd /d "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64"
start "" cs2.exe -steam -vulkan -windowed -w 1280 -h 720 -novid -condebug +cl_showfps 1
