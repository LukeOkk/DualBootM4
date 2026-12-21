@echo off
set HK_SYSMEM=6442450944
cd /d "C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\bin\win64"
start "" cs2.exe -steam -vulkan -windowed -w 1280 -h 720 -novid -condebug
