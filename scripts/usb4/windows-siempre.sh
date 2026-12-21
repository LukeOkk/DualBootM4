#!/bin/bash
# Mantiene Windows (Corsair por USB4) arrancado en el Mac desde el portátil.
# - Reinicio de Windows (SYSTEM_RESET) o bugcheck: vuelve a lanzarlo.
# - Apagado de Windows (SYSTEM_OFF): espera a que el Mac salga del proxy (apagado / macOS) y vuelva a él
#   (reinicio del Mac), y entonces relanza Windows. Así se puede ir a macOS y volver sin tocar nada.
# - Perfil de prueba: windows-siempre.env (PERFIL=..., export DBM_PCIE_DART=..., CARRIER=..., MODO=...).
#   Si con él Windows no llega a arrancar o cae con bugcheck, se aparta (.fallo-*) y se vuelve al perfil base.
# Para: crear PARAR-WINDOWS o `systemctl --user stop dualbootm4-windows-siempre`.
set -u
U=/home/deck/dualbootm4-tareas/t06/usb4; DIR=/home/deck/dualbootm4-logs/directo; LOG=$DIR/windows-siempre.log
ENVF=$U/windows-siempre.env
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
gadget() { lsusb 2>/dev/null | grep -q '1209:316d'; }
# Por nombre (sello UTC), no por mtime: comprimir logs viejos cambiaba el mtime de las carpetas (16-dic).
ultimo() { ls -d $DIR/*-usb4-m6 2>/dev/null | sort | tail -1; }
# Tope de cada sesión (usb4_m6.sh: timeout -s INT al lanzador; rc=124 al vencer). Llegar al tope no es un fallo.
# 16-dic: subido de 20000 a 43200 s. Cada corte del tope es un apagado brusco y en NTFS se pierde lo escrito en los
# ~10 min anteriores (archivos con su tamaño pero en ceros, visto por el Claude de Windows a las 22:17Z).
TOPE=${DBM_TOPE_S:-43200}
# Las sesiones acabadas se comprimen al empezar cada vuelta (logs ~19 MB/h, gzip ~12x); la carpeta más nueva
# también, porque aquí no hay ninguna sesión en marcha. ultimo() va por nombre, así que el mtime da igual.
comprimir() { find $DIR -mindepth 2 -maxdepth 3 \( -name '*.log' -size +5M -o -name chainload-image.bin -size +1M \) \
  -exec nice gzip -6 {} \; 2>/dev/null; }
esperar_vuelta() {
  log "Windows apagado: espero a que el Mac deje el proxy (apagado o macOS) y vuelva a él"
  until ! gadget; do [ -e "$U/PARAR-WINDOWS" ] && exit 0; sleep 10; done
  log "Mac fuera del proxy"
  until gadget; do [ -e "$U/PARAR-WINDOWS" ] && exit 0; sleep 20; done
  log "proxy de vuelta"; sleep 15
}
# Relevo del vigilante (16-dic): si arranco con una sesión aún en marcha, espero a que acabe; nunca dos lanzadores.
while pgrep -f "$U/usb4_m6.sh" > /dev/null; do sleep 20; done
R=$(ultimo); [ -n "$R" ] && grep -a -q 'requested SYSTEM_OFF' "$R/boot_windows.stdout.log" 2>/dev/null && esperar_vuelta
fallos=0; n=0
while :; do
  [ -e "$U/PARAR-WINDOWS" ] && { log "PARAR-WINDOWS presente: fin"; exit 0; }
  comprimir
  [ -f /home/deck/dualbootm4-runner/PAUSED ] || { log "el runner no está en pausa: fin (no peleo con él)"; exit 1; }
  PERFIL=$U/perfil-m7c.json; CARRIER=$U/aura-m7-kpp.bin; MODO=2560x1440@120; unset DBM_PCIE_DART DBM_RADIO_POLICY PC_OVERRIDE TOOLS_OVERRIDE DBM_RELINK DBM_RADIO_CFG_DIRECT DBM_RADIO_SAMPLE DBM_GPU_PROBE DBM_GPU_POWER DBM_GPU_POWER_KEEP DBM_GPU_EPOCH; PRUEBA=""
  # Base probada (m7e con Ethernet desde el 15-dic); la prueba, si existe, va encima y al fallar se aparta.
  [ -f "$U/windows-siempre.base.env" ] && . "$U/windows-siempre.base.env"
  if [ -f "$ENVF" ]; then . "$ENVF"; PRUEBA=1; fi
  t0=$(date +%s); until gadget || [ $(( $(date +%s)-t0 )) -gt 300 ]; do sleep 5; done
  # Sin gadget tras 5 min = el Mac no está en el proxy (macOS, apagado, cable): esperar, sin contarlo como fallo.
  if ! gadget; then
    log "sin gadget: el Mac no está en el proxy (macOS, apagado o cable); espero a que vuelva, sin contar fallo"
    until gadget; do [ -e "$U/PARAR-WINDOWS" ] && { log "PARAR-WINDOWS presente: fin"; exit 0; }; sleep 20; done
    log "proxy de vuelta"; sleep 15; continue
  fi
  n=$((n+1)); log "arranque $n: $(basename "$PERFIL"), $(basename "$CARRIER"), HDMI $MODO${DBM_PCIE_DART:+, DART PCIe $DBM_PCIE_DART}${PRUEBA:+ (perfil de prueba)}"
  t_arr=$(date +%s)
  HDMI_MODO="$MODO" MSI=0 TUNEL=c HDMI=1 CARRIER="$CARRIER" "$U/usb4_m6.sh" "$PERFIL" "$TOPE" > "$DIR/usb4-m7-ultimo.txt" 2>&1 < /dev/null
  R=$(ultimo); B="$R/boot_windows.stdout.log"
  why=$(grep -a -h -o -E 'guest bugcheck 0x[0-9a-f]+ \([^)]*\)|requested SYSTEM_(RESET|OFF)|PARO: .*' "$B" "$R/m6.log" 2>/dev/null | tail -1)
  # 16-dic: los arranques 15 y 16 acabaron a los 20037 s por este tope (SIGINT del timeout -> el HV aborta al
  # invitado con «forwarded an exception»), y eso apartaba el perfil de prueba como si hubiera fallado.
  tope=0; grep -a -q 'lanzador terminó rc=124' "$R/m6.log" 2>/dev/null && tope=1
  [ $tope = 1 ] && [ -z "$why" ] && why="tope de sesión ($TOPE s)"
  log "fin del arranque $n ($(basename "$R")): ${why:-sin motivo en el log}"
  ebs=0; grep -a -q 'ExitBootServices observed' "$B" 2>/dev/null && ebs=1
  # Un fallo de USB/cable (el Mac no vuelve al proxy, el lanzador ni llegó a correr) no es culpa del perfil de prueba.
  culpa_usb=0; { echo "$why" | grep -q 'PARO: el reinicio no volvió' || [ ! -s "$B" ]; } && culpa_usb=1
  # Windows abortado por el HV (evento reenviado a Python) o una sesión de prueba de menos de 10 min sin apagado pedido.
  corta=0; [ $(( $(date +%s)-t_arr )) -lt 600 ] && ! grep -a -q -E 'requested SYSTEM_(OFF|RESET)' "$B" 2>/dev/null && corta=1
  grep -a -q 'Windows guest forwarded an exception to Python' "$B" 2>/dev/null && corta=1
  if [ -n "$PRUEBA" ] && [ $culpa_usb = 0 ] && [ $tope = 0 ] && { [ $ebs = 0 ] || [ $corta = 1 ] || grep -a -q 'guest bugcheck' "$B" 2>/dev/null; }; then
    mv "$ENVF" "$ENVF.fallo-$(date -u +%Y%m%dT%H%M%SZ)"; log "el perfil de prueba falló: apartado; vuelvo al perfil base"
  fi
  if grep -a -q 'requested SYSTEM_OFF' "$B" 2>/dev/null; then fallos=0; esperar_vuelta; continue; fi
  if [ $ebs = 1 ]; then fallos=0; else fallos=$((fallos+1)); fi
  [ $fallos -ge 3 ] && { log "3 fallos seguidos antes de Windows: fin (revisar cable/Mac)"; exit 2; }
  sleep 10
done
