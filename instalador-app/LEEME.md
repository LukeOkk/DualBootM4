# DualBootM4.app: instalador de Windows para el Mac mini M4 (beta)

App de macOS que instala Windows 11 ARM64 en un SSD externo para arrancarlo de forma nativa en un Mac mini M4. Eliges la
ISO y el disco, y la app hace el resto: prepara Windows, borra el SSD, instala, pone los drivers y añade el arranque.

> **Beta para quien sabe recuperar su Mac.** Desde la beta 5, Windows arranca **sin portátil** en un Mac mini M4 de 16 GB.
> Ese arranque se ha confirmado una sola vez, en una sesión de alrededor de un minuto. La instalación completa desde cero se
> verificó sobre imágenes de disco con la beta 4; falta reproducirla en un SSD físico. No hay más desarrollo previsto.
> Lee «Qué está probado» y guarda una copia de tus archivos antes de instalar.

## Qué necesitas

- Mac mini M4 (Mac16,10). Con cualquier otro modelo, la app se niega.
- Un SSD NVMe en una caja **Thunderbolt o USB4**. **Se borra entero.** Los discos USB normales no valen.
- **16 GB de memoria y el SSD en el receptáculo Thunderbolt 1** para arrancar sin portátil. El número se ve en Información
  del Sistema, Thunderbolt/USB4. Así hay escritorio a 1080p, disco, teclado y ratón, pero **no hay red interna, Wi-Fi,
  Bluetooth, sonido, HDMI nativo ni 3D**.
- **Un portátil con Linux conectado por USB en cada arranque** si quieres todo eso, o si tu Mac tiene otra cantidad de
  memoria. Se prepara aparte: lee [El portátil](#el-portátil) antes de borrar un SSD.
- La ISO de Windows 11 ARM64, **build 26300.9457**, que consigues tú. Probada en español de México, edición Pro.
- 45 GB libres en el disco interno mientras instala. Después quedan ocupados 17 GB para el arranque.
- Homebrew con `qemu`, `wimlib` y `mtools`, y Python (`xcode-select --install`). La app te dice qué falta.

## Uso

1. Descomprime el zip y mueve `DualBootM4.app` a Aplicaciones.
2. Ábrela. No está firmada con un certificado de Apple, así que macOS la bloquea la primera vez: ve a Ajustes del Sistema,
   Privacidad y seguridad, y pulsa «Abrir igualmente».
3. Dale **Acceso total al disco**: la app te lleva a Ajustes del Sistema, actívala en la lista y vuelve a abrirla. Sin ese
   permiso macOS no deja leer ni escribir los discos, ni siquiera con tu contraseña. Al terminar puedes quitárselo.
4. Elige la ISO, selecciona el SSD y escribe tu usuario de Windows. Si el SSD ya contiene Windows y quieres
   conservarlo, evita la opción **Instalar**. Esa opción borra el SSD entero.
5. Pulsa **Probar sin instalar**. Prepara archivos temporales en macOS, comprueba el acceso a los discos e inicia la
   máquina virtual sin modificar las particiones.
6. Pulsa **Instalar…**, confirma el borrado y escribe la contraseña de tu Mac. La app la usa para los discos y, al final,
   para cambiar el disco de arranque; solo la tiene en memoria mientras trabaja.
7. Son unos 15 minutos más la descarga de 3 GB. No desconectes el SSD.
8. Queda un paso que Apple solo permite con el Mac apagado. La app te lo enseña al terminar:
   apaga (no reinicies), mantén pulsado el botón de encendido, elige **AuraJ773G**, escribe `ENROLAR` y pon tu usuario y tu
   contraseña del Mac.
9. Apaga y enciende normal. Con 16 GB, Windows arranca solo. Si vas a usar el portátil, copia en él el perfil que te da la
   app, ejecuta la orden `con-portatil` y conéctalo antes de encender.

¿Ya tienes Windows instalado con una beta anterior? No lo reinstales. Con el SSD conectado, en Terminal (que necesita Acceso
total al disco):

```sh
M=/Applications/DualBootM4.app/Contents/Resources/motor/motor.py
sudo /usr/bin/python3 -I "$M" sin-portatil     # Aura arranca Windows sola
sudo /usr/bin/python3 -I "$M" con-portatil     # vuelve a esperar al portátil
```

Si un paso falla, **Reintentar** sigue desde ahí sin repetir lo que ya está hecho.

Si aparece `Operation not permitted` con `/dev/rdisk…`, cierra la app. En Ajustes del Sistema → Privacidad y seguridad →
Acceso total al disco, activa la copia actual de DualBootM4. Si ya figura activada, desactívala y vuelve a activarla.
Abre la app y pulsa **Probar sin instalar**. El número de disco puede cambiar al reconectar el SSD.
Si ya autorizaste este arranque de AuraJ773G y Windows funcionaba, ese error por sí solo no requiere repetir `ENROLAR`.

Para volver a macOS: mantén pulsado el botón de encendido y elige **Macintosh HD**.

## Los drivers

La app deja firmados y listos los nueve drivers y el servicio HDMI-CEC; Windows activa cada uno cuando el arranque publica su
dispositivo.

| Driver | Versión | En un Mac mini M4 real |
|---|---|---|
| Red por cable | 0.1.1.0 | En uso |
| Memoria del Wi-Fi y el Bluetooth (DART) | 0.8.2.0 | En uso |
| Wi-Fi | 0.151.2.0 | **Sin estrenar**; la anterior, 0.151.0.0, en uso |
| Bluetooth | 0.35.2.0 | En uso, experimental |
| Auriculares, micrófono y altavoz interno | 0.2.14.102 | **Sin estrenar**; la anterior, 0.2.14.101, en uso |
| Controlador HDMI | 0.1.57.0 | En uso |
| Pantalla indirecta | 0.1.53.0 | En uso |
| Gráfica, con Direct3D 11 y 12 | 0.2.2.41 | En uso, experimental |
| Sonido por HDMI | 0.1.3.2 | En uso, con un UEFI que todavía no está publicado |

- **La pantalla HDMI nativa y la gráfica no se encienden al instalar.** La primera vez Windows pregunta antes de probar la
  pantalla y, si nadie contesta, vuelve sola a la imagen del arranque en menos de tres minutos. La gráfica se enciende desde
  el reinicio siguiente, cuando lleva cinco minutos con corriente.
- **Ctrl+Alt+F9** vuelve a la imagen del arranque si te quedas sin ver nada.
- **El altavoz interno queda activado**, con el límite de volumen del driver. Solo se ha probado en un Mac.
- La gráfica la usan los programas de una lista (los juegos de Steam, Chrome y algunos más), que se puede ampliar.

Cómo se usa cada cosa, el refresco dinámico, los fallos conocidos y cómo quitarlo están en
[`motor/drivers/DBM/LEEME.md`](motor/drivers/DBM/LEEME.md); en Windows, en `C:\ProgramData\DualBootM4\instalar\LEEME.md`.

## Qué cambia en tu Mac

- **SSD externo:** se borra y queda con Windows.
- **Disco interno:** tu volumen de macOS se encoge 17 GB y aparecen dos volúmenes, `AuraJ773G` y `J773GESP`. macOS y tus
  archivos no se tocan.
- **Disco de arranque:** pasa a ser `AuraJ773G`. Al encender, el Mac inicia Windows. Con una memoria distinta
  de 16 GB, o tras `con-portatil`, espera al portátil.
- **Seguridad:** al enrolar, solo el volumen `AuraJ773G` baja a seguridad permisiva. macOS sigue con la suya.

## El portátil

Solo hace falta para la red interna, el Wi-Fi, el Bluetooth, el sonido, el HDMI nativo y la gráfica, o con otra cantidad de
memoria. En ese modo, lo que enciende el túnel al SSD y lanza Windows son los guiones de
`scripts/usb4/` del repositorio. Incluyen rutas locales que hay que adaptar al anfitrión Linux. Hace falta:

1. El firmware: `xz -dk binarios/MACMINI2024_EFI-m7b.fd.xz`. En el perfil que te da la app, pon su ruta completa en
   `mu.path`. Los identificadores de tus discos y la suma del firmware ya van puestos.
2. El cargador que se envía por USB: `binarios/aura-m7-kpp.bin` (`CARRIER`).
3. El `proxyclient` de aura con `aura/0004-proxyclient-ethernet-m7e.patch` aplicado (`PC_OVERRIDE`) y
   `DBM_PCIE_DART=identity-u4`. Hay un ejemplo en `scripts/usb4/windows-siempre.base.env.ejemplo`.
4. `scripts/usb4/usb4_m6.sh PERFIL.json` arranca una vez; `scripts/usb4/windows-siempre.sh` lo repite solo.

Ese es el perfil básico: escritorio con la imagen del arranque y red por cable. Lo demás pide otro perfil del portátil:

- **Wi-Fi y Bluetooth:** el UEFI `m7w` y lo que dice `windows-siempre.env.ejemplo`.
- **Gráfica:** beta 4 incluye la GPU G16G experimental con Direct3D 11 y 12, confirmada en uso en un Mac mini M4.
  No requiere el perfil UEFI de HDMI nativo. El servicio del anfitrión informa a Windows del estado de alimentación
  antes de activarla, así que la gráfica no funciona en el arranque sin portátil.
- **Pantalla HDMI nativa:** el UEFI `hdmi-adopt`, el cargador `aura-hdmi-adopt.bin` y lo que indica
  `windows-siempre.env.hdmi-con-reserva-gpu.ejemplo`. Este perfil es para la salida de pantalla, no para habilitar la GPU.
- **Sonido por HDMI:** un UEFI que anuncie el dispositivo `NTAS0013`. Ninguno de los publicados lo hace todavía.

> El arranque nativo con beta 4 está confirmado. La salida HDMI nativa y el sonido HDMI tienen requisitos UEFI propios.
> La GPU no depende del perfil HDMI nativo. Hay un perfil sin portátil que enciende la GPU desde Aura, en `sin-portatil/` del
> repositorio, pero nunca ha arrancado en un Mac y la app no lo instala.

## Quitarlo

En Terminal:

```sh
sudo /usr/bin/python3 -I /Applications/DualBootM4.app/Contents/Resources/motor/motor.py deshacer
```

Terminal también necesita Acceso total al disco. Vuelve a poner macOS como disco de arranque y borra solo esos dos
volúmenes. El SSD externo no lo toca.
**Esta orden todavía no se ha probado en un Mac real.**

## Qué está probado

| Parte | Estado |
|---|---|
| Instalación completa sobre discos de imagen: Windows, los nueve drivers, tareas, arranque y perfil | Probada con la beta 4; Windows arranca y se apaga bien en una máquina virtual |
| Los guiones que reparten los discos, instalan Windows y crean el arranque | Usados el 24-dic-2026 en un Mac y un SSD reales, lanzados a mano; la app lleva una versión adaptada para valer con cualquier SSD |
| Los drivers en un Mac mini M4 | En uso el 31-dic-2026 en un Windows puesto a mano, con la parte del portátil más nueva; falta validar por separado el Wi-Fi 0.151.2.0 y el sonido 0.2.14.102 |
| La primera vez de la pantalla nativa y las tareas, en un Windows recién instalado | Las tareas se crean bien en la máquina virtual; en un Mac real, **sin probar** |
| «Probar sin instalar» en un Mac mini M4 con un SSD real | Probada el 24-dic-2026 con la beta 3 |
| Instalación completa desde cero con la app en un SSD físico | Pendiente de reproducir. Empieza por «Probar sin instalar» |
| Arranque con portátil | Confirmado en un Mac mini M4 con la beta 4 |
| Arranque sin portátil | Confirmado una vez el 31-dic-2026, alrededor de un minuto, con el mismo cargador puesto a mano. Más de una hora: **sin probar** |
| Apagar Windows apaga el Mac, sin portátil | **Sin probar.** Si falla, el Mac se reinicia |
| `sin-portatil` y `con-portatil` | Probadas en una partición de imagen; en un Mac real, **sin probar** |
| Otro Mac, otro SSD u otra ISO | **Sin probar** |

## Límites que conviene saber

- El certificado de prueba de la extensión HAL del M4 caduca el **6 de enero de 2027 a las 22:25 UTC**.
  Con el reloj de la máquina virtual en el 8 de enero se completó la instalación y Windows llegó al escritorio.
  QEMU no cargó esa extensión. El arranque nativo en el M4 después del vencimiento sigue sin comprobarse.
- La aceleración 3D es experimental: Direct3D 11 y 12, sin Vulkan, OpenGL ni Direct3D 9, y sin programas de 32 bits. Final
  Fantasy XVI dibuja objetos en negro y DaVinci Resolve no abre.
- El monitor tiene que estar en 4K al arrancar para la pantalla nativa, y la gráfica solo se ha probado en 4K a 120 y 144 Hz.
- Ese Windows queda en modo de firma de prueba y con **Windows Update bloqueado**, porque una actualización puede dejarlo
  sin arrancar. Eso también lo deja sin parches de seguridad: tenlo en cuenta si lo conectas a Internet.
- La cuenta de Windows se crea **sin contraseña**. Ponle una desde Windows.
- El registro de la instalación lleva el número de serie de tu SSD. Quítalo antes de compartirlo.

## Qué descarga y de dónde

De Apple, los archivos del volumen de arranque (3 GB). De Microsoft, tres certificados de prueba. De este repositorio, el
driver de GPU (37 MB), salvo si la app ya incluye el ZIP. De python.org, Python para Windows (11 MB), que usa el refresco dinámico. Cada descarga se comprueba
con su suma. El firmware de Wi-Fi y Bluetooth sale de tu propio Mac y no se envía a ningún sitio. El paquete no lleva
archivos de Windows ni de Apple.

## Compilarla y licencias

El código está en `instalador-app/` del repositorio. Con Xcode, `bash construir.sh` compila la app y `swift test` prueba el
recorrido con un motor simulado. Para incluir el ZIP de la GPU al compilar, indica su ruta en `DBM_GPU_ZIP`.
`python3 -IB Tests/prueba_discos.py` comprueba la detección y los permisos con discos simulados, y
`python3 -IB Tests/prueba_sin_portatil.py`, el arranque sin portátil en una partición de imagen.
Las licencias están en `licencias/LEEME.md` y el origen exacto
de los binarios del cargador, en `fuentes/ORIGEN.md`. Proyecto independiente, sin relación con Apple ni con Microsoft.
