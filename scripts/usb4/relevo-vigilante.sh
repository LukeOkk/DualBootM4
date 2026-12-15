#!/bin/bash
# Una vez: el vigilante viejo sale (PARAR-WINDOWS) al terminar la sesión actual; arranco el nuevo, que lee windows-siempre.env.
U=/home/deck/dualbootm4-tareas/t06/usb4
touch $U/PARAR-WINDOWS
while systemctl --user is-active -q dualbootm4-windows-siempre; do sleep 5; done
rm -f $U/PARAR-WINDOWS
systemctl --user start dualbootm4-windows-siempre
echo "$(date -u +%FT%TZ) relevo: vigilante nuevo arrancado" >> /home/deck/dualbootm4-logs/directo/windows-siempre.log
