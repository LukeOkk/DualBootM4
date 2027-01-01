# DualBootM4: Windows 11 ARM64 en un Mac mini M4

> **Estado (31-dic-2026).** Windows 11 arranca en un Mac mini M4 de 16 GB **sin portátil**: Aura abre el túnel al SSD y lo
> lanza sola. Confirmado una vez, en una sesión de alrededor de un minuto. Así hay escritorio a 1080p, disco, teclado y ratón.
> Red interna, Wi-Fi, Bluetooth, sonido, HDMI nativo y la GPU con Direct3D 11 y 12 funcionan solo con un portátil Linux
> conectado por USB.
>
> **Instalador:** [`DualBootM4.app`, beta 5](https://github.com/LukeOkk/DualBootM4/releases/tag/v0.2.0-beta.5-instalador-app), con todos los drivers.
>
> **El proyecto queda como está:** no hay más desarrollo ni pruebas previstas. Lo que no llegó a comprobarse está marcado.

Avance del proyecto: Windows 11 Pro ARM64 corriendo nativo en un Mac mini M4 (Mac16,10), arrancado con la pila aurora-silicon:

- **aura**: fork de m1n1, con proxy e hipervisor.
- **Mu**: el UEFI.
- **Glass**: drivers y HAL de Windows.

Hay dos formas de arrancar: Aura sola, desde la partición EFI interna ([`sin-portatil/`](sin-portatil/LEEME.md)), o con un
portátil Linux conectado por USB que carga aura y Mu en el Mac y enciende el resto del hardware.

Los identificadores locales de discos, IP y número de serie se sustituyeron por marcadores (`<UUID-ESP>`, `<UUID-J773GESP>`,
`<UUID-WINDOWS-DATOS>`, `<IP-DEL-PORTATIL>`, `<SERIE-MAC>`).
Para usar los perfiles y guiones hay que volver a poner los valores reales del equipo.

## Instalador de Windows (app, beta 5, 31-dic-2026)

`instalador-app/` es una app de macOS como la del instalador oficial de Aurora Linux, pero para Windows: eliges la ISO y un
SSD externo, y ella prepara Windows, borra el SSD, instala, pone los nueve drivers y añade el arranque a este Mac. Descarga en
la [publicación v0.2.0-beta.5](https://github.com/LukeOkk/DualBootM4/releases/tag/v0.2.0-beta.5-instalador-app); guía, requisitos y límites en
[`instalador-app/LEEME.md`](instalador-app/LEEME.md).

**Con 16 GB de memoria, la app deja el Mac listo para arrancar Windows sin portátil.** Si ya tienes Windows, las órdenes
`sin-portatil` y `con-portatil` del motor cambian de un arranque al otro sin reinstalar. La instalación completa desde cero se
verificó en imágenes de disco con la beta 4; falta reproducirla en otro SSD físico. «Probar sin instalar» comprueba el acceso a
los discos sin modificar sus particiones.

## Instalador de solo los drivers (beta 4, 31-dic-2026)

`instalador-windows/` pone los drivers en un Windows de este proyecto ya instalado en el disco externo y que todavía no los
tiene, desde macOS y en unos minutos: `bash instalar.command`. Guía, requisitos y límites en
[`instalador-windows/LEEME.md`](instalador-windows/LEEME.md). Está probado en máquina virtual; falta comprobar el arranque en
el Mac real después de usarlo. No instala Windows.

Qué hace cada driver, la primera vez, los fallos conocidos y cómo quitarlos:
[`instalador-windows/DBM/LEEME.md`](instalador-windows/DBM/LEEME.md).

## Estado (31-dic-2026)

| Objetivo | Estado |
|---|---|
| Windows 11 desde un SSD NVMe externo por Thunderbolt/USB4 (M1–M7) | ✅ Arranca hasta el escritorio |
| HDMI | ✅ Nativo: 4K a 120 y 144 Hz, 1080p hasta 288 Hz, refresco dinámico (DRR) y sonido por HDMI, con los drivers y la parte del portátil del 31-dic. Con lo publicado en `hdmi/` y `binarios/`: hasta 3840x2160@60 y 2560x1440@120, sin sonido HDMI. HDR sin confirmar a ojo |
| Teclado y ratón USB | ✅ Drivers de Microsoft cargados |
| Bugcheck 0x7B (el disco no daba interrupciones) | ✅ Corregido: el DART de PCIe-C deja pasar las corrientes 253/255 de los MSI |
| Bugcheck 0x109 (PatchGuard) | ✅ Corregido en `aura-m7-kpp.bin` (más de 1 h sin bugcheck) |
| Tabla DART compartida de Mu (como en los otros Macs) | 🧪 Mu m7d: funciona, pero falta reprobarla con el arreglo de PatchGuard |
| Ethernet interna (BCM57762, 1 Gb/s) | ✅ Funciona con `perfil-m7e.json`: DHCP, 1000 Mb/s full dúplex, MSI. Driver Glass con el parche `glass/0004-*` (el chip es ASIC 0x57766) |
| Wi-Fi (BCM4388 C2 «sakhalin») | ✅ Funciona con `perfil-m7w2.json` (firmware arrancado, adaptador creado, escaneo). Puerto 0 + NWH2 en la política `guest-top` (aura 0005), DRT0 en Mu m7w (0007), Glass 0006. El firmware de Apple sale del IPSW y nunca entra en este repo |
| GPU interna (G16G) | 🧪 Direct3D 11 y 12 acelerados para programas ARM64 y x64 de una lista ([driver 0.2.2.41](../../releases/tag/v0.2.2.41-gpu)). Sin Vulkan, OpenGL ni programas de 32 bits. Final Fantasy XVI dibuja objetos en negro y DaVinci Resolve no abre |
| Bluetooth y audio internos | 🧪 En uso: Bluetooth, auriculares, micrófono y altavoz interno (este, probado en un solo Mac). Fuentes de versiones anteriores en `glass/ramas/` |
| Arranque sin el portátil | 🧪 Arrancó una vez el 31-dic, alrededor de un minuto. Solo disco, pantalla básica, teclado y ratón. Falta una sesión larga. Hay otro perfil con GPU, HDMI nativo y sonido que nunca ha arrancado: [`sin-portatil/`](sin-portatil/LEEME.md) |

## Estructura

| Ruta | Contenido |
|---|---|
| `instalador-app/` | App de macOS que instala Windows en un SSD externo (SwiftUI + motor en Python), con sus pruebas y licencias. |
| `sin-portatil/` | Arranque con Aura sola: parches, herramientas, estado y lo que falta. |
| `instalador-windows/` | Instalador de solo los drivers, para un Windows que ya está en el SSD. |
| `aura/aura-j773g.patch` | Todos los cambios a aura contra `aurora-silicon/aura` @ `0eee4ebf6`, incluidos los archivos nuevos `src/j773g_usb4.c` y `src/j773g_usb4.h`. Se aplica con `patch -p1`. |
| `aura/000N-*.patch` | Los mismos cambios por pasos: HDMI, MSI del túnel USB4 y PatchGuard. `0004-proxyclient-ethernet-m7e.patch`: proxyclient del runner → el de la Ethernet (ganchos de stage 2 atendidos en modo Windows, DART `identity-u4`, registro de la identidad del endpoint). |
| `aura/0005-proxyclient-radio-guest-top.patch` | Wi-Fi: reserva NWH2 recortada del final de la RAM del invitado (en este Mac todo lo que hay por encima son carveouts de iBoot) y funciones de los endpoints del puerto 0 desde `AAPL,unit-string`. |
| `mu/0007-mu-j773g-wifi-drt0.patch` | Mu: PEI lee el recibo de radio de aura, autentica el NWH2 y lo reserva; el SSDT publica `DRT0` (NTAS0011) y `RP00.WIFI`/`BTH0`. |
| `glass/0006-glass-wifi-j773g-sin-calibracion.patch` | Glass: en J773g la calibración BF del BT es opcional para el Wi-Fi y la firma del C2 es obligatoria; `resolve --no-calibration`. |
| `glass/0004-glass-bcm57762-asic-57766.patch` | Driver Glass `AuroraBcm5776xNet` contra Glass `fec0f5e8`: acepta el ASIC 0x57766 del BCM57762 real (como tg3 de Linux), `JMB_2K_MMRR` en RDMA y MAC de ACPI (la de Apple) antes que la del chip. |
| `mu/mu-j773g.patch` | Cambios a Mu contra `aurora-silicon/mu` @ `ef3748b5`: driver `J773gUsb4NvmeDxe`, reserva exacta de las tablas DART y, desde m7d, la tabla identidad compartida. |
| `scripts/usb4/` | Guiones del portátil: encendido del túnel, MSI, diagnóstico y lanzador `usb4_m6.sh`. También los perfiles `perfil-m7*.json`, el vigilante `windows-siempre.sh` y la carpeta compartida `servidor-windows.py`. |
| `scripts/usb4/estado/` | Servicio del anfitrión que informa del estado de alimentación antes de que Windows active la GPU. |
| `scripts/hdmi/` | Guiones de la puesta en marcha del HDMI. |
| `servicios/` | Servicios systemd de usuario: vigilante que relanza Windows y carpeta compartida por LAN. |
| `docs/HALLAZGOS.md` | Bitácora técnica detallada, con causas y mediciones. |
| `docs/CONTEXTO-WINDOWS.md` | Instrucciones para un Claude Code que trabaje dentro de Windows. |
| `binarios/` | Portadores de aura y firmware Mu ya compilados (los `.fd` comprimidos con xz). El sha256 de cada archivo sin comprimir está en `SHA256SUMS.sin-comprimir`. |

Los perfiles JSON de `scripts/usb4/` usan `<HOME>` como marcador de las rutas locales. Sustitúyelo por la carpeta de inicio
del anfitrión Linux antes de ejecutar el perfil. Los archivos `.env.ejemplo` sí se leen desde una shell y expanden `$HOME`.

## Versiones y cómo volver atrás

Cada estado probado tiene una etiqueta:

| Etiqueta | aura | Mu | Notas |
|---|---|---|---|
| `m7-estable-2026-12-15` | `aura-m7-c.bin` | m7b (`perfil-m7c.json`) | Escritorio OK; PatchGuard puede reiniciar a los 4–60 min |
| `kpp-prueba-2026-12-15` | `aura-m7-kpp.bin` | m7b (`perfil-m7c.json`) | Arreglo de PatchGuard. Mu m7d disponible, pero aún no usar |
| `wifi-2026-12-15` | `aura-m7-kpp.bin` | m7w (`perfil-m7w2.json`) | Ethernet + Wi-Fi. Además `DBM_RADIO_POLICY=guest-top` (ver `scripts/usb4/windows-siempre.env.ejemplo`) |
| `ethernet-2026-12-15` | `aura-m7-kpp.bin` | m7b (`perfil-m7e.json`) | Ethernet interna. Lanzar con `DBM_PCIE_DART=identity-u4` y `PC_OVERRIDE` apuntando a un proxyclient con `0004-proxyclient-ethernet-m7e.patch` (ver `scripts/usb4/windows-siempre.env.ejemplo`) |

Para volver a una versión: `git checkout <etiqueta>`, y después lanzar con el portador y el perfil de esa versión:

```sh
MSI=0 TUNEL=c HDMI=1 HDMI_MODO=2560x1440@120 CARRIER=binarios/aura-m7-c.bin \
  scripts/usb4/usb4_m6.sh scripts/usb4/perfil-m7c.json 20000
```

Para el `.fd` de Mu: `xz -dk binarios/MACMINI2024_EFI-m7b.fd.xz`, y en el perfil apuntar `mu.path` a ese archivo
y `mu.sha256` a su suma.

## Etapa 5 — 21-dic-2026: GPU G16G, HDMI nativo y trabajo de drivers

- `gpu/`: driver de GPU 0.2.2.5 (parches de kernel y de usuario) — ver `gpu/README.md`.
- `hdmi/`: HDMI nativo permanente, lanzador y pantalla indirecta — ver `hdmi/README.md`.
- `glass/ramas/`: cada rama de trabajo de Glass (audio, Bluetooth, Wi-Fi, DART, AIC, pantalla, sonda y render de GPU) como diff contra upstream `67e1a590`, más sus archivos nuevos.
- `aura/aura-b-display-*`: cambios de aura para la adopción del DCP.
- `fuentes/`: fuente completa del driver de GPU y de la etapa HDMI.
- `scripts/windows/`, `scripts/t06/`, `scripts/usb4/`, `servicios/`: todo lo que se ejecuta en Windows y en el portátil.
- `docs/REGISTRO-encargo.md`: registro técnico resumido, sin órdenes de trabajo locales.

Todo está saneado: sin usuario de Windows, huella de certificado, UUID de discos, direcciones IP/MAC ni número de serie. No hay firmware ni calibración de Apple, ni imágenes de Windows.

## Etapa 6 — 21-dic-2026 (noche): reserva local de GPU y CS2 en Vulkan sin congelarse

- `gpu/kmd/`, `gpu/umd/`, `gpu/firmware/`: reserva local de GPU (firmware + kernel), arreglo de la ventana de shaders y arreglo del atasco de CS2 (la espera cruzada cómputo→geometría que el firmware no despertaba) — ver `gpu/README.md`.
- `fuentes/AppleAgxWddm-g16r-0.2.2.17-fuentes.tar.xz`: fuente del driver de kernel (sustituye a la 0.2.2.5).
- `binarios/MACMINI2024_EFI-hdmi-adopt.fd.xz`: Mu del perfil HDMI con la reserva de GPU; `scripts/usb4/windows-siempre.env.hdmi-*-reserva-gpu.ejemplo`: perfil con y sin reserva.
- `scripts/t06/auditar-github.py` y `sanear-github.py`: lo que se pasa antes de cada subida.
- `gpu/umd/mesa-aurora-080cb044b-completo-20261221.diff`: parche completo y de referencia del driver de usuario (24 archivos contra Mesa/Aurora `080cb044b`).
- `scripts/windows-completo/`: todos los scripts y programas de prueba del lado de Windows, tal como se usaron.
- `scripts/windows/instalar-gpu.ps1`: instalador del paquete de GPU (firma local con certificado de prueba propio).

## Qué quedó sin hacer

1. **Publicar la parte del portátil del 31-dic** (cargador, UEFI con el dispositivo del sonido HDMI y lanzador) y las fuentes
   del driver de GPU 0.2.2.41. Las de los binarios compilados en Windows están en `fuentes/fuentes-windows-31dic.tar.xz`.
2. **Arranque sin portátil**: una sesión de más de una hora, el perfil completo en un Mac y la red, el Wi-Fi y el Bluetooth en Aura.
3. **Reproducir una instalación desde cero con la app en un SSD físico** y validar por separado Wi-Fi 0.151.2.0 y audio 0.2.14.102.
4. **GPU**: Vulkan, los objetos en negro de Final Fantasy XVI, DaVinci Resolve y los programas de 32 bits.
5. **Arranque nativo después del 6 de enero de 2027**, cuando vence el certificado de prueba de la extensión HAL.
   La máquina virtual alcanzó el escritorio con fecha del 8 de enero sin cargar esa extensión.
6. **Suspensión**: volver del reposo no está resuelto.
