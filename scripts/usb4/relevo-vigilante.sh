#!/bin/bash
# Relevo de windows-siempre.sh sin cortar la sesión en marcha (16-dic):
# 1) PARAR-WINDOWS: el vigilante viejo sale en el tope de su bucle, cuando acabe la sesión actual;
# 2) cuando el servicio queda inactivo: se instala windows-siempre.sh.nuevo, se quita PARAR-WINDOWS,
#    se recupera el env de prueba si el viejo lo apartó por el tope (rc=124) y se arranca el servicio.
U=/home/deck/dualbootm4-tareas/t06/usb4; DIR=/home/deck/dualbootm4-logs/directo; LOG=$DIR/windows-siempre.log
log() { echo "$(date -u +%FT%TZ) relevo: $*" | tee -a "$LOG"; }
[ -s "$U/windows-siempre.sh.nuevo" ] && bash -n "$U/windows-siempre.sh.nuevo" || { log "falta o no compila windows-siempre.sh.nuevo: no hago nada"; exit 2; }
touch "$U/PARAR-WINDOWS"; log "PARAR-WINDOWS puesto: el vigilante viejo saldrá al acabar la sesión actual"
t0=$(date +%s)
while systemctl --user is-active -q dualbootm4-windows-siempre; do
  sleep 10
  [ $(( $(date +%s)-t0 )) -gt 172800 ] && { rm -f "$U/PARAR-WINDOWS"; log "48 h sin acabar la sesión: quito PARAR-WINDOWS y abandono el relevo"; exit 3; }
done
mv "$U/windows-siempre.sh.nuevo" "$U/windows-siempre.sh"; chmod +x "$U/windows-siempre.sh"
rm -f "$U/PARAR-WINDOWS"
R=$(ls -d $DIR/*-usb4-m6 | sort | tail -1)
if grep -a -q 'lanzador terminó rc=124' "$R/m6.log" 2>/dev/null && [ ! -f "$U/windows-siempre.env" ]; then
  F=$(ls -t "$U"/windows-siempre.env.fallo-* 2>/dev/null | head -1)
  # mv conserva el mtime del env original: comparar el sello del nombre (.fallo-<UTC>) con el inicio de la sesión
  S=$(basename "$R"); S=${S%%-usb4-m6}
  if [ -n "$F" ] && [[ "${F##*fallo-}" > "$S" ]]; then
    cp "$F" "$U/windows-siempre.env"; log "env de prueba recuperado de $(basename "$F"): la sesión $(basename "$R") acabó por el tope, no por fallo"
  fi
fi
systemctl --user start dualbootm4-windows-siempre && log "vigilante nuevo arrancado (tope sin apartar el perfil, último por nombre)" || log "ERROR: no arrancó el servicio"
