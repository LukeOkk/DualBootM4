@echo off
rem D3D11 directo: las opciones de lanzamiento de Steam llevan -vulkan. Steam debe estar abierto antes.
tasklist /FI "IMAGENAME eq steam.exe" | find /I "steam.exe" >nul
if errorlevel 1 (
  start "" "C:\Program Files (x86)\Steam\steam.exe" -silent
  ping -n 60 127.0.0.1 >nul
)
taskkill /IM cs2.exe /F >nul 2>&1
set AURORA_D3D11_PERFSTATS=1
set AURORA_D3DKMT_SYNC_EXPLICIT_ALL=1
cd /d "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64"
start "" cs2.exe -steam -dx11 -windowed -w 1280 -h 960 -novid -condebug +cl_showfps 1
