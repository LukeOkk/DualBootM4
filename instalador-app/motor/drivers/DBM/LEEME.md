# Drivers de Windows 11 ARM64 para el Mac mini M4 (J773g)

Paquete del 31 de diciembre de 2026. Lo ponen solos la app `DualBootM4.app` y `instalar.command`; aquí está lo que hace y cómo usarlo a mano.

| Carpeta | Qué es | Versión | En un Mac mini M4 real |
|---|---|---|---|
| `drivers\1-ethernet` | Red por cable | 0.1.1.0 | En uso |
| `drivers\2-dart` | Memoria del Wi-Fi y el Bluetooth | 0.8.2.0 | En uso |
| `drivers\3-wifi` | Wi-Fi | 0.151.2.0 | **Sin estrenar**; la anterior, 0.151.0.0, en uso |
| `drivers\4-bluetooth` | Bluetooth | 0.35.2.0 | En uso, experimental |
| `drivers\5-audio` | Auriculares, micrófono y altavoz interno | 0.2.14.102 | **Sin estrenar**; la anterior, 0.2.14.101, en uso |
| `drivers\6-hdmi` | Controlador HDMI | 0.1.57.0 | En uso |
| `drivers\7-pantalla-idd` | La pantalla de Windows por ese controlador | 0.1.53.0 | En uso |
| `drivers\8-gpu` | Gráfica G16G con Direct3D 11 y Direct3D 12 | 0.2.2.41 | En uso, experimental |
| `drivers\9-sonido-hdmi` | Sonido por HDMI | 0.1.3.2 | En uso |
| `dbm` | Lo que enciende y vigila los drivers en cada inicio de sesión | | En uso, salvo lo que se dice abajo |
| `programas` | `dispext_ctl.exe` (HDMI) y `cec.exe` (HDMI-CEC) | | En uso |
| `licencias` | Licencias y avisos de terceros | | |

- **Wi-Fi 0.151.2.0:** le dice a Windows si la radio quedó encendida o apagada, para que el botón no se quede gris, y conserva la misma dirección de red entre arranques. Pasa las pruebas del driver fuera del Mac.
- **Sonido 0.2.14.102:** hace lo mismo que la 0.2.14.101 con 17 funciones escritas de nuevo, comparadas en 97,7 millones de casos. La protección del altavoz no cambia.
- **Nada de esto se ha instalado todavía en un Windows recién hecho en un Mac real.** Es nuevo el instalador, la primera vez de la pantalla (`dbm\hdmi\primera-vez.ps1`) y la creación de las tareas (`dbm\poner-arranque.ps1`).

## Qué hace falta

- El Mac mini M4 arrancado con el cargador de DualBootM4 y **el portátil Linux conectado por USB en cada encendido**: Windows no arranca solo.
- Windows 11 ARM64 en modo de prueba (`testsigning`), con una cuenta de administrador. Con una cuenta normal hay imagen, pero no arrancan el sonido HDMI, la gráfica ni el refresco dinámico (DRR); Ctrl+Alt+F9 sí funciona.
- El firmware de Apple del Wi-Fi y el Bluetooth. No va aquí ni se puede publicar: el instalador de macOS lo saca de tu propio Mac y lo deja en `firmware\wifi` y `firmware\bluetooth`.
- **Para la pantalla HDMI nativa:** que el portátil arranque el Mac con el perfil que se la entrega a Windows (`hdmi-adopt`). Con el perfil básico se ve la imagen del arranque y Windows no pregunta nada.
- **Gráfica G16G 0.2.2.41:** Direct3D 11 y 12 en uso experimental, confirmado en un Mac mini M4. No requiere el perfil UEFI de HDMI nativo. El script de activación sí consulta `scripts/usb4/estado/estado.py` para comprobar la alimentación de la GPU; el anfitrión Linux también es necesario para el túnel USB4/Thunderbolt del SSD. La salida HDMI nativa tiene un requisito UEFI aparte.
- **Para el sonido por HDMI:** un UEFI que anuncie el dispositivo `NTAS0013`. Los publicados en `binarios/` todavía no lo hacen, y con ellos ese driver se queda esperando.

El arranque nativo con beta 4 está confirmado. La GPU funciona con la configuración UEFI usada en ese arranque, sin el perfil HDMI nativo. El anfitrión Linux sigue siendo parte del arranque del SSD externo y comunica el estado de energía que consulta el script de GPU.

## Instalar a mano

Desde macOS no hace falta nada de esto. Dentro de Windows:

1. Descomprime en `drivers\8-gpu` el zip de la publicación `v0.2.2.41-gpu`.
2. Descomprime en `dbm\python` el paquete oficial `python-3.13.17-embed-arm64.zip` de python.org. Lo usa el DRR.
3. Como administrador y desde esta carpeta: `powershell -ExecutionPolicy Bypass -File instalar-drivers.ps1`. Con `-Preparar` lo deja todo firmado y en el almacén aunque los dispositivos no estén, por ejemplo en una máquina virtual.

Copia esta carpeta a `C:\ProgramData\DualBootM4\instalar`, donde solo escriben los administradores, crea un certificado de prueba propio de ese PC, firma los drivers, los instala y pone las tareas y los iconos. También bloquea Windows Update, porque una actualización cambiaría el núcleo de Windows que espera el driver de interrupciones; eso lo deja sin parches de seguridad.

Es para un Windows que no tiene estos drivers. Si ya funciona otra versión del de la pantalla o la gráfica, ese paso da error y no toca nada.

El portátil se busca en la red como `dualbootm4.local`. Si no se encuentra por ese nombre, su dirección va en `C:\ProgramData\DualBootM4\portatil.txt`, en una sola línea.

## La primera vez

1. Windows arranca con la imagen del arranque. Al iniciar sesión, si la pantalla nativa está disponible, pregunta si probar la pantalla HDMI nativa, la enciende y pregunta si se ve bien. **Si nadie contesta, vuelve sola en menos de tres minutos.** Se puede repetir con el icono PROBAR PANTALLA HDMI.
2. Si se ve bien, se reinicia. Desde ese arranque todo va solo:
   - la pantalla y el sonido por HDMI, al iniciar sesión;
   - la gráfica, cuando lleva 5 minutos con corriente. La imagen se va algo más de un minuto;
   - el refresco dinámico de Windows (DRR). La primera vez con cada monitor pregunta antes de probarlo, y después si se ve bien.

**Si después de ese reinicio no se ve nada**: puede pasar con otro monitor, porque desde ahí el driver usa la salida completa (10 bits y refresco variable) y la de la prueba era más sencilla. Espera un minuto, escribe la contraseña a ciegas, espera otro medio minuto y pulsa **Ctrl+Alt+F9**. Vuelve la imagen del arranque, y los arranques siguientes preguntan antes de encender nada. Al aprobar la pantalla otra vez se puede elegir la salida sencilla, sin DRR.

La gráfica no insiste sola: si un encendido se cortó, o tras dos fallos seguidos, pregunta antes de volver a intentarlo. `dbm-guardian` vigila la pantalla: si con alguien delante pasa 40 segundos sin imagen intenta recuperarla y, si no puede, reinicia el Mac una sola vez. Los registros están en `dbm\hdmi\primera-vez.log`, `dbm\gpu\gpu-inicio.log` y `dbm\gpu\drr\drr.log`.

## Para usarlo

- **PONER DRR** y **PANTALLA NORMAL** (Ctrl+Alt+P), en el escritorio. El DRR va a 60/120 Hz en 4K y a 60/240 Hz en 1080p. 4K a 144 Hz y 1080p a 288 Hz van fijos, con la pantalla normal.
- **Ctrl+Alt+F9** vuelve a la imagen del arranque, también en los arranques siguientes, hasta que la pantalla se apruebe otra vez con PROBAR PANTALLA HDMI. Con el DRR puesto hay que pulsarlo dos veces: la primera vuelve a la pantalla normal y tarda unos 15 segundos (hasta un minuto si algo no contesta).
- La gráfica solo la usan los programas de una lista: los juegos de Steam, Chrome y algunos más. Para añadir otro, como administrador: `powershell -ExecutionPolicy Bypass -File C:\ProgramData\DualBootM4\instalar\dbm\permitir.ps1 -Programa juego.exe`.
- El **altavoz interno** queda activado, con el límite de volumen y la vigilancia de temperatura del driver. **Solo se ha probado en un Mac.** Para callarlo, como administrador: `powershell -ExecutionPolicy Bypass -File C:\ProgramData\DualBootM4\instalar\dbm\altavoz.ps1 -Quita`. Los auriculares funcionan sin tocar nada.
- Mientras exista el archivo `C:\ProgramData\DualBootM4\instalar\dbm\gpu\no-gpu.txt`, ningún arranque enciende la gráfica.
- Si en todos los arranques sale que el DRR «no entra con este modo del monitor» y el monitor está en 4K a 120 Hz, el driver HDMI dejó la salida completa después de un corte. Se vuelve a poner aprobando otra vez la pantalla: Ctrl+Alt+F9, reiniciar, probarla y contestar que sí se veía bien.

## Fallos y límites conocidos

- Final Fantasy XVI: objetos en negro con Direct3D 12. DaVinci Resolve no abre.
- Con algunos juegos abiertos (`dbm\gpu\drr\juegos.txt`) el DRR se quita y vuelve al cerrarlos.
- El HDR se puede activar en Windows, pero nadie ha confirmado que los colores salgan bien.
- El monitor tiene que estar en 4K al arrancar: en 1080p puede no haber imagen.
- No hay Vulkan, OpenGL, OpenCL ni Direct3D 9, y los programas de 32 bits no usan la gráfica. Muchos juegos antiguos necesitan algo de eso.
- La pantalla y el Mac no se apagan solos: volver de la suspensión no está resuelto.
- El controlador de interrupciones (`AicHal`), el del disco y el puerto serie van en la imagen de Windows que prepara la app, no aquí.

## Quitar lo que se pone en cada inicio

Como administrador: `powershell -ExecutionPolicy Bypass -File C:\ProgramData\DualBootM4\instalar\dbm\poner-arranque.ps1 -Quita` borra las tareas y los iconos.
