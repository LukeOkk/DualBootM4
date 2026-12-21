@echo off
cd /d C:\Users\<usuario>\dbm
echo --- blend x64 > x64tests.txt
vk-blend-x64.exe >> x64tests.txt 2>&1
echo --- swz x64 >> x64tests.txt
vk-swz-x64.exe >> x64tests.txt 2>&1
echo FIN >> x64tests.txt
