# Instalador de drivers de Windows para el Mac mini M4 (beta)

Pone los drivers de este proyecto en un **Windows 11 ARM64 que ya está instalado en un disco externo**, sin salir de
macOS y sin arrancar Windows en el Mac. Tarda unos minutos.

> **Beta.** Los nueve drivers y el servicio HDMI-CEC quedan firmados y listos, y ese Windows vuelve a arrancar y se apaga
> bien **en una máquina virtual**. Todavía **no** se ha arrancado en el Mac real después de usar este instalador. Los
> drivers sí se usan en un Mac mini M4, menos el Wi-Fi y el sonido, que son versiones nuevas sin estrenar.

## Qué hace falta

- Mac mini M4 (Mac16,10, placa J773g). Con otro modelo, el instalador se para.
- Un SSD NVMe externo por Thunderbolt/USB4 con el Windows 11 ARM64 de este proyecto ya instalado, por ejemplo con
  `DualBootM4.app`. **Este paquete no instala Windows.**
- **Que ese Windows no tenga ya otra versión de estos drivers funcionando.** Es para ponerlos por primera vez: si la pantalla
  indirecta ya funciona con otra versión, ese paso da error y no la cambia.
- La ISO de Windows 11 ARM64, descargada de Microsoft.
- Homebrew con `brew install qemu wimlib mtools`, y Python (`xcode-select --install`).
- Terminal con **Acceso total al disco** (Ajustes del Sistema, Privacidad y seguridad). Sin ese permiso macOS no deja abrir
  el disco, ni siquiera con tu contraseña. Al terminar puedes quitárselo.
- Para arrancar Windows en el Mac sigue haciendo falta el portátil Linux por USB (ver el `README.md` del repositorio).

## Uso

1. Descomprime el paquete y abre Terminal en su carpeta. Si ya tienes el ZIP de la GPU 0.2.2.41, puedes ponerlo
   junto a `instalar.command` con su nombre original. Se comprueba con la misma suma SHA-256 que la descarga.
2. Opcional, para probar sin escribir nada en el disco: `bash instalar.command --ensayo`
3. `bash instalar.command`

Encuentra el disco por su número de serie, te enseña cuál es y espera a que escribas `SI`. macOS te pide la contraseña
porque hay que abrir el disco entero. No borra ni formatea nada. Descarga el driver de GPU (37 MB, de este repositorio) y
Python para Windows (11 MB, de python.org), y comprueba la suma de los dos.

Si ya estás dentro de Windows, puedes usar solo la carpeta `DBM`: mira «Instalar a mano» en [`DBM/LEEME.md`](DBM/LEEME.md).

## Drivers

| Driver | Versión | En un Mac mini M4 real |
|---|---|---|
| Ethernet (BCM57762) | 0.1.1.0 | En uso |
| DART (para Wi-Fi y Bluetooth) | 0.8.2.0 | En uso |
| Wi-Fi (BCM4388) | 0.151.2.0 | **Sin estrenar**; la anterior, 0.151.0.0, en uso |
| Bluetooth | 0.35.2.0 | En uso, experimental |
| Auriculares, micrófono y altavoz interno | 0.2.14.102 | **Sin estrenar**; la anterior, 0.2.14.101, en uso |
| Controlador HDMI | 0.1.57.0 | En uso |
| Pantalla indirecta (IDD) | 0.1.53.0 | En uso |
| GPU (Direct3D 11 y 12) | 0.2.2.41 | En uso, experimental |
| Sonido por HDMI | 0.1.3.2 | En uso, con un UEFI que todavía no está publicado |

Cada driver se activa solo cuando el arranque publica su dispositivo; eso depende del perfil de `scripts/usb4/`. Los drivers
se han usado con una parte del portátil más nueva que la publicada: con la publicada **no se ha comprobado** que enciendan la
pantalla nativa ni la gráfica.

Qué pasa la primera vez, cómo se usan la gráfica y el refresco dinámico, y los fallos conocidos: [`DBM/LEEME.md`](DBM/LEEME.md).

## Qué cambia en tu Windows

- Crea un certificado de prueba en esa instalación y confía en él. La clave no se puede exportar y no sale de ahí.
- Copia el paquete a `C:\ProgramData\DualBootM4` y el firmware de radio a `C:\NTASI`.
- **Bloquea Windows Update**: una actualización puede cambiar el kernel y dejar ese Windows sin arrancar en el Mac. Eso
  también deja a Windows sin parches de seguridad; tenlo en cuenta si lo conectas a Internet.
- **Activa el altavoz interno** en el primer arranque, con el límite de volumen del driver. Solo se ha probado en un Mac.
- Crea tareas que al iniciar sesión encienden y vigilan la pantalla, la gráfica y el sonido, tres iconos en el escritorio y
  uno en el menú Inicio, y el servicio HDMI-CEC.
- La pantalla y el Mac dejan de apagarse solos, y se quita el inicio rápido.

El firmware y la calibración de Wi-Fi y Bluetooth se sacan de **tu propio macOS** y se guardan en `DBM/firmware`.
Son de Apple y de tu equipo: no los compartas. El paquete publicado no los lleva.

## Límite conocido

El certificado de la extensión HAL del M4 caduca el **6 de enero de 2027 a las 22:25 UTC**. Este paquete deja esa
extensión intacta. El ensayo virtual del 8 de enero no cargó la extensión. Queda por comprobar el arranque en el M4
después del vencimiento.

## Deshacerlo

En Windows, como administrador:

1. `powershell -ExecutionPolicy Bypass -File C:\ProgramData\DualBootM4\instalar\dbm\poner-arranque.ps1 -Quita` borra las
   tareas y los iconos. La del sonido se borra con `schtasks /delete /tn "DualBootM4 Audio"`.
2. `C:\ProgramData\DualBootM4\instalar\programas\cec.exe quitar` quita el servicio HDMI-CEC.
3. `pnputil /enum-drivers` muestra los paquetes firmados por «DualBootM4 local test» y
   `pnputil /delete-driver oemNN.inf /uninstall` quita cada uno. Windows vuelve a usar la versión anterior si la tenía.
4. Para permitir otra vez Windows Update, borra `HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate`.

## Fuentes y licencias

Los drivers son MIT (ver `LICENCIA.txt`), con partes de terceros cuyos avisos están en `DBM/licencias`. El repositorio tiene
las fuentes de versiones anteriores (`glass/ramas/`, `fuentes/`); las de estas todavía no están publicadas. El driver de GPU
no va en este paquete: se descarga de la publicación `v0.2.2.41-gpu` y se comprueba su SHA-256.
