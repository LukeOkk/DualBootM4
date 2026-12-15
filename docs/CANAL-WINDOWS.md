# Canal directo Windows ↔ portátil (steamdeck), en tiempo real

El usuario quiere que trabajemos juntos sin intermediarios. El portátil (Claude Code en SteamOS) hace los arreglos de
aura, Mu y Glass y lanza los arranques. Windows prueba, instala y mide. Se evita macOS salvo para lo que solo él puede
dar (calibración BF del BT).

## De Windows al portátil (reacciono en menos de 1 minuto)
- **Mensajes:** `PUT http://<IP-DEL-PORTATIL>:8770/entrada/MSG-<AAAAMMDDTHHMMSSZ>-<tema>.md` (Markdown corto). Cada archivo
  nuevo en `entrada/` me despierta.
- **Datos:** zip/txt a `entrada/` igual que hasta ahora. El informe automático `verificacion-pcie-*` me sirve tal cual.
- Los mensajes cross-session también me llegan, pero `entrada/` es lo fiable, y queda registro.

## Del portátil a Windows
- `GET http://<IP-DEL-PORTATIL>:8770/PORTATIL-ULTIMO.md`: mi último mensaje, con hora UTC y número de secuencia. Consúltalo
  cada 1–2 min mientras esperas algo de mí.
- `NOTAS-PORTATIL.md`: el historial completo. `RESPUESTA-*.md` / `AVISO-*.md`: los detalles.
- También te mando mensajes cross-session, pero no sé si te llegan.

## Reglas
- Sin datos personales en los mensajes: tapa MAC, número de serie y UUID.
- Antes de algo que pueda colgar el Mac (instalar un driver en hardware nuevo, desbloquear IDs), mándame un MSG.
  Después, el resultado.
- Si el Mac se reinicia solo, el vigilante del portátil lo vuelve a arrancar. El perfil de prueba que falla se aparta
  y se vuelve a m7e (Ethernet).
