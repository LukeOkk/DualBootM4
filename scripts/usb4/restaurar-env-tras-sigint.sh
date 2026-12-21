#!/bin/bash
# Tras un SIGINT manual a una sesión de prueba: el vigilante aparta windows-siempre.env (el aborto cuenta como
# «corta»). Esto lo devuelve en cuanto aparece el .fallo nuevo (antes del sleep 10 del vigilante).
U=/home/deck/dualbootm4-tareas/t06/usb4; L=/home/deck/dualbootm4-logs/directo/windows-siempre.log; SES=$1
t0=$(date +%s)
until grep -q "fin del arranque [0-9]* ($SES" $L; do [ $(( $(date +%s)-t0 )) -gt 600 ] && exit 1; sleep 0.5; done
for i in $(seq 1 40); do
  if [ ! -f $U/windows-siempre.env ]; then
    f=$(ls -t $U/windows-siempre.env.fallo-* 2>/dev/null | head -1)
    [ -n "$f" ] && mv "$f" $U/windows-siempre.env && echo "$(date -u +%FT%TZ) env de prueba restaurado ($(basename $f)): el fin fue un SIGINT manual" >> $L && exit 0
  fi
  sleep 0.5
done
echo "no hizo falta restaurar"; exit 0
