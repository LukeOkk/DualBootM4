# DualBootM4: Windows 11 ARM64 en un Mac mini M4

Copia de seguridad del avance del proyecto: Windows 11 Pro ARM64 corriendo nativo en un Mac mini M4 (Mac16,10,
placa J773g, SoC T8132), arrancado con la pila aurora-silicon:

- **aura**: fork de m1n1, con proxy e hipervisor.
- **Mu**: el UEFI.
- **Glass**: drivers y HAL de Windows.

Un portátil Linux conectado por USB hace de anfitrión: carga aura y Mu en el Mac y vigila la sesión.

Sin datos privados: los identificadores de discos, la IP local y el número de serie del Mac están sustituidos por
marcadores (`<UUID-ESP-CORSAIR>`, `<UUID-J773GESP>`, `<UUID-WINDOWS-DATOS>`, `<IP-DEL-PORTATIL>`, `<SERIE-MAC>`).
Para usar los perfiles y guiones hay que volver a poner los valores reales del equipo.

## Estado (15-dic-2026)

| Objetivo | Estado |
|---|---|
| Windows 11 desde un SSD Corsair externo por Thunderbolt/USB4 (M1–M7) | ✅ Arranca hasta el escritorio |
| HDMI | ✅ Hasta 3840x2160@60 y 2560x1440@120 (sin aceleración: BasicDisplay) |
| Teclado y ratón USB | ✅ Drivers de Microsoft cargados |
| Bugcheck 0x7B (el disco no daba interrupciones) | ✅ Corregido: el DART de PCIe-C deja pasar las corrientes 253/255 de los MSI |
| Bugcheck 0x109 (PatchGuard) | 🧪 Corregido en `aura-m7-kpp.bin`, en prueba de larga duración |
| Tabla DART compartida de Mu (como en los otros Macs) | 🧪 Mu m7d: funciona, pero falta reprobarla con el arreglo de PatchGuard |
| Red, audio, GPU internos | ❌ Pendiente: el PCIe interno no se publica aún, y faltan drivers |
| Arranque sin el portátil | ❌ Pendiente: Stage 2 compilado pero no instalado |

## Estructura

| Ruta | Contenido |
|---|---|
| `aura/aura-j773g.patch` | Todos los cambios a aura contra `aurora-silicon/aura` @ `0eee4ebf6`, incluidos los archivos nuevos `src/j773g_usb4.c` y `src/j773g_usb4.h`. Se aplica con `patch -p1`. |
| `aura/000N-*.patch` | Los mismos cambios por pasos: HDMI, MSI del túnel USB4 y PatchGuard. |
| `mu/mu-j773g.patch` | Cambios a Mu contra `aurora-silicon/mu` @ `ef3748b5`: driver `J773gUsb4NvmeDxe`, reserva exacta de las tablas DART y, desde m7d, la tabla identidad compartida. |
| `scripts/usb4/` | Guiones del portátil: encendido del túnel, MSI, diagnóstico y lanzador `usb4_m6.sh`. También los perfiles `perfil-m7*.json`, el vigilante `windows-siempre.sh` y la carpeta compartida `servidor-windows.py`. |
| `scripts/hdmi/` | Guiones de la puesta en marcha del HDMI. |
| `servicios/` | Servicios systemd de usuario: vigilante que relanza Windows y carpeta compartida por LAN. |
| `docs/HALLAZGOS.md` | Bitácora técnica detallada, con causas y mediciones. |
| `docs/CONTEXTO-WINDOWS.md` | Instrucciones para un Claude Code que trabaje dentro de Windows. |
| `binarios/` | Portadores de aura y firmware Mu ya compilados (los `.fd` comprimidos con xz). El sha256 de cada archivo sin comprimir está en `SHA256SUMS.sin-comprimir`. |

## Versiones y cómo volver atrás

Cada estado probado tiene una etiqueta:

| Etiqueta | aura | Mu | Notas |
|---|---|---|---|
| `m7-estable-2026-12-15` | `aura-m7-c.bin` | m7b (`perfil-m7c.json`) | Escritorio OK; PatchGuard puede reiniciar a los 4–60 min |
| `kpp-prueba-2026-12-15` | `aura-m7-kpp.bin` | m7b (`perfil-m7c.json`) | Arreglo de PatchGuard. Mu m7d disponible, pero aún no usar |

Para volver a una versión: `git checkout <etiqueta>`, y después lanzar con el portador y el perfil de esa versión:

```sh
MSI=0 TUNEL=c HDMI=1 HDMI_MODO=2560x1440@120 CARRIER=binarios/aura-m7-c.bin \
  scripts/usb4/usb4_m6.sh scripts/usb4/perfil-m7c.json 20000
```

Para el `.fd` de Mu: `xz -dk binarios/MACMINI2024_EFI-m7b.fd.xz`, y en el perfil apuntar `mu.path` a ese archivo
y `mu.sha256` a su suma.
