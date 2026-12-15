#!/bin/bash
# Una vez: cuando el vigilante viejo termine por un apagado de Windows (SYSTEM_OFF), arranca el nuevo,
# que espera la vuelta del Mac al proxy (p. ej. después de macOS) y relanza Windows.
while systemctl --user is-active -q dualbootm4-windows-siempre; do sleep 30; done
R=$(ls -dt /home/deck/dualbootm4-logs/directo/*-usb4-m6 | head -1)
if grep -a -q 'requested SYSTEM_OFF' "$R/boot_windows.stdout.log" 2>/dev/null && [ ! -e /home/deck/dualbootm4-tareas/t06/usb4/PARAR-WINDOWS ]; then
  systemctl --user start dualbootm4-windows-siempre
fi
