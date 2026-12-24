# Instalador de drivers de Windows para el Mac mini M4 (beta)

Pone los drivers de este proyecto en un **Windows 11 ARM64 que ya está instalado en un disco externo**, sin salir de
macOS y sin arrancar Windows en el Mac. Tarda unos 2 minutos.

> **Beta.** Probado en un Mac mini M4: los 8 drivers quedan firmados y en el almacén de Windows, y ese Windows vuelve a
> arrancar y se apaga bien **en una máquina virtual**. Todavía **no** se ha arrancado en el Mac real después de usar este
> instalador. Los 7 drivers que trae se recompilaron el 24-dic-2026 desde el código de este repositorio: ese código sí se
> había probado en el Mac, pero estos archivos exactos aún no. El de GPU es el mismo que ya estaba publicado.

## Qué hace falta

- Mac mini M4 (Mac16,10, placa J773g). Con otro modelo, el instalador se para.
- Un SSD NVMe externo por Thunderbolt/USB4 con el Windows 11 ARM64 de este proyecto ya instalado
  (`targets/j773g/windows/` del árbol Glass; parches en `glass/ramas/`). **Este paquete no instala Windows.**
- La ISO de Windows 11 ARM64, descargada de Microsoft.
- Homebrew con `brew install qemu wimlib mtools`, y Python (`xcode-select --install`).
- Para arrancar Windows en el Mac sigue haciendo falta el portátil Linux por USB (ver el `README.md` del repositorio).

## Uso

1. Descomprime el paquete y abre Terminal en su carpeta.
2. Opcional, para probar sin escribir nada en el disco: `bash instalar.command --ensayo`
3. `bash instalar.command`

Encuentra el disco por su número de serie, te enseña cuál es y espera a que escribas `SI`. macOS te pide la contraseña
porque hay que abrir el disco entero. No borra ni formatea nada.

Si ya estás dentro de Windows, puedes usar solo la carpeta `DBM`, en PowerShell como administrador:

```powershell
powershell -ExecutionPolicy Bypass -File instalar-drivers.ps1 -Paso ethernet
```

## Drivers

| Driver | Versión | Estado de ese código en el Mac real |
|---|---|---|
| Ethernet (BCM57762) | 0.1.1.0 | Funciona a 1 Gb/s |
| DART (para Wi-Fi y Bluetooth) | 0.8.2.0 | Funciona |
| Wi-Fi (BCM4388) | 0.151.0.0 | Funciona |
| Bluetooth | 0.35.2.0 | Experimental |
| Audio | 0.2.14.1 | Experimental. Se activa el conector de auriculares; el altavoz interno queda bloqueado |
| HDMI | 0.1.26.5 | Funciona con el perfil HDMI y la pantalla indirecta |
| Pantalla indirecta (IDD) | 0.1.27.4 | Queda en el almacén. Para activarla: `-Paso pantalla-idd`, con `devcon.exe` del WDK junto al guion |
| GPU (Vulkan y D3D11) | 0.2.2.17 | Experimental. D3D12 no funciona |

Cada driver se activa solo cuando el arranque publica su dispositivo; eso depende del perfil de `scripts/usb4/`.

## Qué cambia en tu Windows

- Crea un certificado de prueba en esa instalación y confía en él. La clave no se puede exportar y no sale de ahí.
- Copia el paquete a `C:\ProgramData\DualBootM4` y el firmware de radio a `C:\NTASI`.
- **Bloquea Windows Update**: una actualización puede cambiar el kernel y dejar ese Windows sin arrancar en el Mac. Eso
  también deja a Windows sin parches de seguridad; tenlo en cuenta si lo conectas a Internet.
- Crea la tarea «DualBootM4 Audio», que activa el conector de auriculares en cada arranque.

El firmware y la calibración de Wi-Fi y Bluetooth se sacan de **tu propio macOS** y se guardan en `DBM/firmware`.
Son de Apple y de tu equipo: no los compartas. El paquete publicado no los lleva.

## Límite conocido

La extensión HAL del Windows de este proyecto usa un certificado de prueba de Microsoft que **caduca el 6 de enero de
2027**. Este instalador no la toca, pero instalar ese Windows desde cero después de esa fecha puede fallar.

## Deshacerlo

En Windows, como administrador: `pnputil /enum-drivers` muestra los paquetes firmados por «DualBootM4 local test» y
`pnputil /delete-driver oemNN.inf /uninstall` quita cada uno. Windows vuelve a usar la versión anterior si la tenía.
Para permitir otra vez Windows Update, borra `HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate`. La tarea se
borra con `schtasks /delete /tn "DualBootM4 Audio"`.

## Fuentes

Los drivers son MIT (ver `LICENCIA.txt`) y se compilan de `glass/ramas/` y `glass/0004-*.patch`. El driver de GPU no va
en este paquete: se descarga de la publicación `v0.2.2.17-gpu` y se comprueba su SHA-256.
