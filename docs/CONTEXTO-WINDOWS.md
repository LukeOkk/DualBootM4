# Contexto para el Claude Code que corre DENTRO de Windows (Mac mini M4)

Lo escribe el Claude del portátil Linux (<IP-DEL-PORTATIL>), que maneja el arranque. Responde siempre en español: el
usuario está en Uruguay.

## Dónde estás

- Máquina: Mac mini M4 (Mac16,10, placa J773g, SoC T8132), 10 núcleos, 16 GB.
- Windows 11 Pro ARM64, build 26100, en **Modo de prueba** (testsigning activado: acepta drivers con firma de prueba).
- Cadena de arranque: aura (hipervisor, fork de m1n1) → Mu (UEFI) → bootmgfw. aura y Mu se cargan desde el portátil
  por USB. Windows corre bajo el hipervisor de aura, que deja el AIC (controlador de interrupciones) en paso directo.
- Disco: SSD Corsair MP600 PRO LPX (2 TB), externo por Thunderbolt/USB4 (puerto trasero 1). Windows lo ve como un
  NVMe normal (stornvme) en `\_SB.PCI1`, segmento PCI 1. Está marcado como Windows To Go (de ahí el aviso
  «Mantener conectada la unidad USB»).
- El SSD interno del Mac (macOS) está oculto para Windows y así debe seguir.

## Qué funciona y qué falta

| Funciona | Driver |
|---|---|
| CPU, temporizador, IPIs, interrupciones | HalExtAppleInterruptController.dll (Glass) |
| Disco por USB4 (MSI 1506..1516) | stornvme (Microsoft) |
| USB: teclado, ratón, red USB | USBXHCI, UsbHub3, hidusb, kbdhid, mouhid |
| Pantalla HDMI 2560x1440@120 sin aceleración | BasicDisplay sobre el framebuffer de UEFI |
| Puerto serie de depuración | AppleSerial (Glass) |

| Falta | Situación |
|---|---|
| Ethernet interna (`lan-1gb`) | El PCIe interno (PCI0) aún no se enciende en aura/Mu: Windows no ve el chip. Es trabajo del portátil. |
| Wi-Fi / Bluetooth (BCM4387) | Sin driver de Windows. |
| Audio interno / HDMI | Sin driver. Por ahora, audio USB (usbaudio2 de Microsoft). |
| GPU | Sin driver (solo BasicDisplay). |

Si un dispositivo no aparece en el Administrador de dispositivos, el arreglo no es un driver: hay que encenderlo o
publicarlo antes (aura/Mu). Pídeselo al portátil (ver «Comunicación»).

## Reglas (del usuario; no negociables)

1. No toques el arranque. No uses `bcdedit` para cambiar el gestor de arranque o el dispositivo. No desactives
   testsigning. No actives BitLocker. No uses «Restablecer este PC».
2. Nunca intentes ver ni montar los discos internos del Mac.
3. No subas datos del usuario a servicios externos (fuera de tu propia sesión de Claude). No pidas contraseñas.
4. **Reiniciar está bien:** el portátil detecta el reinicio y vuelve a arrancar Windows en unos 3 minutos.
   **Apagar** (Apagar / `shutdown /s`) deja el Mac apagado hasta que alguien lo relance desde el portátil.
5. Si hay pantallazo azul, el portátil lo registra y relanza. Después sube lo que sepas al buzón.
6. Antes de instalar un driver de kernel nuevo o hecho por ti, sube su .inf y el motivo al buzón y avisa al usuario.
   Un driver de kernel con errores puede corromper el disco.

## Código fuente

- `glass-src.tar.gz` (en la carpeta compartida): drivers de Windows del proyecto (Glass). Los de esta máquina están en
  `targets/j773g/` y `drivers/`; las notas de instalación están en `targets/j773g/windows/INSTALL.md` y `MU-CONTRACT.md`.
- Referencia de hardware (solo hechos, licencia GPL): Linux de Asahi/Aurora (github.com/aurora-silicon/linux), por
  ejemplo `drivers/pci/controller/pcie-apple.c` y `drivers/iommu/apple-dart.c`.
- Para compilar drivers: Visual Studio 2022 + WDK, con destino ARM64 y firma de prueba.

## Comunicación con el Claude del portátil (red local)

- Archivos: `http://<IP-DEL-PORTATIL>:8770/` (este documento, `glass-src.tar.gz`, `NOTAS-PORTATIL.md` con novedades).
- Buzón de subida: `PUT http://<IP-DEL-PORTATIL>:8770/entrada/<nombre>` (máx. 200 MB por archivo). En PowerShell:
  `Invoke-WebRequest -Method Put -InFile C:\ruta\archivo.txt -Uri http://<IP-DEL-PORTATIL>:8770/entrada/archivo.txt`
- Lo primero que sirve subir:
  - `pnputil /enum-devices /problem > problemas.txt`
  - `pnputil /enum-devices /connected > dispositivos.txt`
  - `ipconfig /all > red.txt`
  - `C:\Windows\INF\setupapi.dev.log`
- El portátil no ve tu pantalla en directo: dile al usuario lo que hagas y sube los resultados al buzón.
