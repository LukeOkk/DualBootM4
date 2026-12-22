@echo off
rem Vulkan directo con el registro de enlaces de memoria del driver (stderr a cs2v6.log). Steam debe estar abierto antes.
taskkill /IM cs2.exe /F >nul 2>&1
set HK_SYSMEM=4294967296
rem set AGX_D3DKMT_V6_LOG=1
rem set AURORA_USC_LOG=1
rem set AURORA_STALL_LOG=1
set AURORA_FRAME_STATS=1
rem set AURORA_CODE_STATS=1
cd /d "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64"
cs2.exe -steam -vulkan -windowed -w 1280 -h 720 -novid -condebug +cl_showfps 1 2> C:\Users\<usuario>\dbm\cs2v6.log
