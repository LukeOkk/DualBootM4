# Arranque de Windows sin portátil

Aura abre el túnel USB4 al SSD, prepara el UEFI y arranca Windows desde la partición EFI interna del Mac. No hace falta
ningún equipo Linux. Lo instala [`DualBootM4.app`, beta 5](../instalador-app/LEEME.md).

## Qué está probado

| Parte | Estado |
|---|---|
| Arranque hasta el escritorio en un Mac mini M4 de 16 GB | **Confirmado una vez**, el 31-dic-2026. La sesión duró alrededor de un minuto |
| Sesión de más de una hora | **Sin probar** |
| Instalación de este arranque con la app | Probada en una partición de imagen, no en un Mac real |
| Apagar Windows apaga el Mac (`system_off=poweroff`) | **Sin probar.** El arranque confirmado usaba `restart`. Si el apagado falla, Aura reinicia el Mac |
| Perfil completo, con GPU, HDMI nativo, sonido interno y USB del puerto 1 | **Nunca ha arrancado en un Mac.** Solo pasa pruebas simuladas |

El proyecto queda aquí: no hay más desarrollo ni pruebas previstas.

## Qué funciona y qué no

Con el perfil que instala la app hay escritorio a 1080p con la imagen del arranque, disco, teclado y ratón USB. **No hay red
interna, Wi-Fi, Bluetooth, sonido, HDMI nativo ni aceleración 3D.** Sus drivers quedan instalados, pero ese hardware lo
enciende y lo anuncia el portátil. Para usarlo hay que volver al arranque con portátil.

Requisitos: Mac mini M4 (Mac16,10) con 16 GB de memoria y el SSD en el receptáculo Thunderbolt 1. Se ve en Información del
Sistema, Thunderbolt/USB4. En otro puerto no arranca.

## Cambiar entre los dos arranques

Con un Windows de este proyecto ya instalado y el SSD conectado:

```sh
M=/Applications/DualBootM4.app/Contents/Resources/motor/motor.py
sudo /usr/bin/python3 -I "$M" sin-portatil     # Aura arranca Windows sola
sudo /usr/bin/python3 -I "$M" con-portatil     # vuelve a esperar al portátil
```

Solo cambian archivos de `J773GESP`. El cargador anterior queda en `aurora/j773g/stage2-portatil.bin`. Si Windows no llega a
arrancar, Aura deja el motivo en `EFI/Aurora/logs/attempt-0001-pre.log` de esa misma partición.

## Archivos

- `aura-sin-portatil.patch`: los cambios de Aura del perfil que instala la app, contra `aurora-silicon/aura` @ `0eee4ebf6`
  (`fuentes/aura-0eee4ebf6.tar.gz`). Se aplica con `git apply`. El binario es `binarios/aura-j773g-sin-portatil.bin.xz`.
- `aura-completo-sin-probar.patch`: lo mismo más el encendido de la GPU (`src/j773g_gpu.c`), el USB 2 del puerto 1 junto al
  túnel y las opciones `gpu=`, `pcie=` y `wireless=`. Las dos últimas se leen, pero **no hacen nada**: la parte de Ethernet,
  Wi-Fi y Bluetooth no llegó a escribirse. El binario es `binarios/aura-j773g-completo-sin-probar.bin.xz`.
- `windows/gpu-sin-portatil.ps1`: para el perfil completo. Deja que la GPU se encienda sin consultar al portátil. Sin probar.
- `herramientas/`: lo que se usó para generar, comprobar y armar una prueba de un solo arranque. Da por hecha la estructura de
  carpetas del desarrollo, así que hay que adaptarla.

Compilación, con clang y lld de Homebrew y Rust con el destino `aarch64-unknown-none-softfloat`:

```sh
V="USE_CLANG=1 WINDOWS=1 WINDOWS_BOARD=j773g ESP_STAGE2=1 CHAINLOADING=1 RELEASE=1"
make $V build-cfg && make -j8 $V build/aura.bin
```

En los binarios publicados, el nombre de la carpeta personal de las rutas de depuración está sustituido por otro de la misma
longitud. El resto es idéntico a lo compilado; en el caso del perfil básico, a lo que arrancó en el Mac.

## Qué faltaría

1. Comprobar una sesión larga y el apagado.
2. Arrancar el perfil completo en un Mac.
3. Pasar a Aura el encendido de Ethernet, Wi-Fi y Bluetooth, que hoy hace el `proxyclient` del portátil.
4. El sonido por HDMI: necesita un UEFI que anuncie `NTAS0013`, y no está publicado.
