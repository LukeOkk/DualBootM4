@echo off
rem Arranque automatico de Claude Code (dualbootm4) al iniciar sesion. Lo lanza la tarea DbmClaudeCodeAlIniciar.
rem Quitarlo: schtasks /delete /tn DbmClaudeCodeAlIniciar /f
chcp 65001 >nul
title Claude Code - dualbootm4
cd /d C:\Users\<usuario>
echo %date% %time% inicio>> C:\Users\<usuario>\dbm-windows\resultados\claude-al-iniciar.log
"C:\Users\<usuario>\.local\bin\claude.exe" --dangerously-skip-permissions --resume a72986df-6b11-42c4-9ef9-ee40aff031de "Windows se reinicio y Claude Code arranco solo (tarea DbmClaudeCodeAlIniciar). Lee lo ultimo del Deck y continua."