# DualBootM4.app: instalador de Windows para el Mac mini M4 (beta)

App de macOS que instala Windows 11 ARM64 en un SSD externo para arrancarlo de forma nativa en un Mac mini M4. Eliges la
ISO y el disco, y la app hace el resto: prepara Windows, borra el SSD, instala, pone los drivers y añade el arranque.

> **Beta para quien sabe recuperar su Mac.** El recorrido entero está probado sobre discos de imagen; en un disco real solo
> se ha usado «Probar sin instalar», y **ningún Mac ha arrancado todavía un Windows instalado con esta app**. Lee «Qué
> está probado» antes de usarla y ten copia de tus archivos.

## Qué necesitas

- Mac mini M4 (Mac16,10). Con cualquier otro modelo, la app se niega.
- Un SSD NVMe en una caja **Thunderbolt o USB4**. **Se borra entero.** Los discos USB normales no valen.
- **Un portátil con Linux conectado por USB en cada arranque.** Windows todavía no arranca sin él, y **esa parte no está
  empaquetada**: hay que prepararla a mano. Lee [El portátil](#el-portátil) antes de borrar un SSD.
- La ISO de Windows 11 ARM64, **build 26300.9457**, que consigues tú. Probada en español de México, edición Pro.
- 45 GB libres en el disco interno mientras instala. Después quedan ocupados 17 GB para el arranque.
- Homebrew con `qemu`, `wimlib` y `mtools`, y Python (`xcode-select --install`). La app te dice qué falta.

## Uso

1. Descomprime el zip y mueve `DualBootM4.app` a Aplicaciones.
2. Ábrela. No está firmada con un certificado de Apple, así que macOS la bloquea la primera vez: ve a Ajustes del Sistema,
   Privacidad y seguridad, y pulsa «Abrir igualmente».
3. Dale **Acceso total al disco**: la app te lleva a Ajustes del Sistema, actívala en la lista y vuelve a abrirla. Sin ese
   permiso macOS no deja leer ni escribir los discos, ni siquiera con tu contraseña. Al terminar puedes quitárselo.
4. Elige la ISO, el disco y tu usuario de Windows.
5. Pulsa **Probar sin instalar**. Prepara Windows y repasa tus discos con permiso de administrador, sin escribir en ninguno.
   Si algo no encaja en tu Mac, sale aquí y no a mitad de camino.
6. Pulsa **Instalar…**, confirma el borrado y escribe la contraseña de tu Mac. La app la usa para los discos y, al final,
   para cambiar el disco de arranque; solo la tiene en memoria mientras trabaja.
7. Son unos 15 minutos más la descarga de 3 GB. No desconectes el SSD.
8. Queda un paso que Apple solo permite con el Mac apagado. La app te lo enseña al terminar:
   apaga (no reinicies), mantén pulsado el botón de encendido, elige **AuraJ773G**, escribe `ENROLAR` y pon tu usuario y tu
   contraseña del Mac.
9. Copia al portátil el perfil que te da la app. Con el portátil conectado, enciende el Mac: él arranca Windows.

Si un paso falla, **Reintentar** sigue desde ahí sin repetir lo que ya está hecho.

El permiso de disco vale solo para la versión a la que se lo diste. Si instalas otra, actívala de nuevo; si ya sale activada,
apágala y enciéndela.

Para volver a macOS: mantén pulsado el botón de encendido y elige **Macintosh HD**.

## Qué cambia en tu Mac

- **SSD externo:** se borra y queda con Windows.
- **Disco interno:** tu volumen de macOS se encoge 17 GB y aparecen dos volúmenes, `AuraJ773G` y `J773GESP`. macOS y tus
  archivos no se tocan.
- **Disco de arranque:** pasa a ser `AuraJ773G`. Si enciendes el Mac sin el portátil, se queda esperándolo.
- **Seguridad:** al enrolar, solo el volumen `AuraJ773G` baja a seguridad permisiva. macOS sigue con la suya.

## El portátil

La app deja Windows en el SSD y el arranque en el Mac. Lo que enciende el túnel al SSD y lanza Windows son los guiones de
`scripts/usb4/` del repositorio, que **llevan rutas del equipo de pruebas (`/home/deck/…`) y hay que adaptar**. Hace falta:

1. El firmware: `xz -dk binarios/MACMINI2024_EFI-m7b.fd.xz`. En el perfil que te da la app, pon su ruta completa en
   `mu.path`. Los identificadores de tus discos y la suma del firmware ya van puestos.
2. El cargador que se envía por USB: `binarios/aura-m7-kpp.bin` (`CARRIER`).
3. El `proxyclient` de aura con `aura/0004-proxyclient-ethernet-m7e.patch` aplicado (`PC_OVERRIDE`) y
   `DBM_PCIE_DART=identity-u4`. Hay un ejemplo en `scripts/usb4/windows-siempre.base.env.ejemplo`.
4. `scripts/usb4/usb4_m6.sh PERFIL.json` arranca una vez; `scripts/usb4/windows-siempre.sh` lo repite solo.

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
| Instalación completa sobre discos de imagen: Windows, 8 drivers, arranque y perfil | Probada; Windows arranca y se apaga bien en una máquina virtual |
| Los guiones que reparten los discos, instalan Windows y crean el arranque | Usados el 24-dic-2026 en un Mac y un SSD reales, lanzados a mano; la app lleva una versión adaptada para valer con cualquier SSD |
| Los drivers y el arranque de aura en un Mac mini M4 | Probados con compilaciones anteriores de este mismo código |
| «Probar sin instalar» en un Mac mini M4 con un SSD real | Probada el 24-dic-2026 con la beta 3 |
| Instalar en un SSD real con la app | **Sin probar**: empieza por «Probar sin instalar» |
| Arrancar en un Mac real con los archivos exactos de esta app | **Sin probar** |
| Otro Mac, otro SSD u otra ISO | **Sin probar** |

## Límites que conviene saber

- **La fecha cuenta:** una pieza que Windows necesita para arrancar en el M4 (la extensión HAL) está firmada con un
  certificado de prueba que caduca el **6 de enero de 2027**. Instalar después de ese día puede fallar.
- Sin aceleración 3D para Direct3D 11 y 12.
- Ese Windows queda en modo de firma de prueba y con **Windows Update bloqueado**, porque una actualización puede dejarlo
  sin arrancar. Eso también lo deja sin parches de seguridad: tenlo en cuenta si lo conectas a Internet.
- La cuenta de Windows se crea **sin contraseña**. Ponle una desde Windows.
- El registro de la instalación lleva el número de serie de tu SSD. Quítalo antes de compartirlo.

## Qué descarga y de dónde

De Apple, los archivos del volumen de arranque (3 GB). De Microsoft, tres certificados de prueba. De este repositorio, el
driver de GPU. El firmware de Wi-Fi y Bluetooth sale de tu propio Mac y no se envía a ningún sitio. El paquete no lleva
archivos de Windows ni de Apple.

## Compilarla y licencias

El código está en `instalador-app/` del repositorio. `bash construir.sh` la compila y `swift test` prueba el recorrido con
un motor simulado que no toca discos; las dos cosas piden Xcode. Las licencias están en `licencias/LEEME.md` y el origen exacto
de los binarios del cargador, en `fuentes/ORIGEN.md`. Proyecto independiente, sin relación con Apple ni con Microsoft.
