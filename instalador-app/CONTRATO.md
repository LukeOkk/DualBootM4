# DualBootM4.app: contrato entre la interfaz (SwiftUI) y el motor (Python)

La interfaz no toca discos. Todo lo hace `Contents/Resources/motor/motor.py`, que se ejecuta con `/usr/bin/python3 -I`.
Textos de la interfaz en español, con tildes. Sin signos de exclamación, sin emojis.

## Órdenes

1. `motor.py estado [--simular]` (sin privilegios, < 10 s). Un objeto JSON en stdout:

```json
{"version":1,
 "mac":{"modelo":"Mac16,10","nombre":"Mac mini","chip":"Apple M4","compatible":true,"motivo":null},
 "macos":"27.2",
 "herramientas":{"brew":true,"faltan":["wimlib"]},
 "usuario":{"nombre":"ana","admin":true},
 "espacio":{"libre_gb":54,"necesario_gb":45},
 "arranque":{"instalado":false,"predeterminado":false},"aviso":null,
 "discos":[{"serie":"S1","modelo":"SSD NVMe","bytes":2000398934016,"conexion":"Thunderbolt",
            "apto":true,"motivo":null,"contenido":"Vacío"}]}
```

`motivo` es una frase lista para mostrar cuando `compatible` o `apto` es false. `faltan` son fórmulas de Homebrew.
`aviso` es una frase para mostrar que no impide seguir, o null.

2. `motor.py iso --archivo RUTA [--simular]` (sin privilegios, unos segundos):

```json
{"apta":true,"build":"26300.9457","idioma":"es-MX","edicion":"Windows 11 Pro","motivo":null}
```

3. `motor.py instalar --plan RUTA [--ensayo] [--simular]`: necesita root salvo con `--simular`. La interfaz escribe antes el plan
   (JSON) dentro de la carpeta de trabajo `~/Library/Application Support/DualBootM4/trabajo-AAAAMMDD-HHMMSS/plan.json` (0700/0600):

```json
{"trabajo":"/Users/ana/Library/Application Support/DualBootM4/trabajo-20261224-180000",
 "iso":"/Users/ana/Library/Application Support/DualBootM4/trabajo-20261224-180000/windows.iso","serie":"S1","usuario_windows":"ana",
 "usuario_mac":"ana","uid":501,"gid":20,"app":4321}
```

   La carpeta puede llamarse también `trabajo-AAAAMMDD-HHMMSS-xxxxxxxx`. `iso` es un clon de la ISO elegida
   (`FileManager.copyItem` a `<trabajo>/windows.iso`: en APFS no ocupa nada): así el motor, que corre como root, no
   necesita permiso para leer Descargas, Documentos o un disco extraíble. `app` es el proceso de la interfaz: si ya no
   existe cuando toca pedir la contraseña, el motor termina en vez de quedarse esperando.

   Con `--ensayo` («Probar sin instalar») solo hay dos fases, `preparar` y `ensayo`: prepara Windows en la carpeta de
   trabajo, comprueba que macOS deja leer los dos discos y que la máquina virtual arranca, y corre los planes de disco, que
   solo leen. No emite `punto_sin_retorno` ni pide la contraseña, y termina con `{"t":"fin","ok":true,"ensayo":true}`.

   Se lanza con `sudo -S -k -p "" -- …`: la interfaz pide la contraseña, la comprueba con `/usr/bin/true` y se la pasa por
   la entrada estándar. **Con `osascript … with administrator privileges` no funciona**: a la orden la lanza un servicio del
   sistema (`authtrampoline`), macOS ya no la relaciona con la app y le niega `/dev/rdiskN` aunque la app tenga Acceso
   total al disco. Con `sudo` sigue siendo hija de la app. La interfaz mira ese permiso antes de dejar empezar.
   Los eventos salen en `<trabajo>/eventos.jsonl` (la interfaz lo sigue leyendo mientras crece; con `--simular` también) y
   lo que escriba sudo, en `<trabajo>/salida.txt`. Con `--simular` se lanza directamente, sin sudo.

## Eventos (una línea JSON cada uno, UTF-8)

- `{"t":"fase","id":"preparar","estado":"activa"}`; `estado`: `activa`, `hecha`, `omitida`, `error`.
- `{"t":"progreso","id":"windows","fraccion":0.42,"texto":"Copiando Windows"}`; `fraccion` puede ser null (indeterminado).
- `{"t":"punto_sin_retorno"}`: desde aquí el disco externo ya cambió; Cancelar deja de estar disponible.
- `{"t":"registro","linea":"…"}`: va al registro que se ve en Detalles.
- `{"t":"pide","que":"clave"}`: la interfaz escribe la contraseña y un salto de línea en el FIFO `<trabajo>/clave.fifo`. La
  primera vez usa la que ya sirvió para empezar. Si no vale, el motor vuelve a pedirla con `"error":"…"` y entonces la
  interfaz muestra la hoja. Si la persona cancela, escribe solo el salto de línea.
- `{"t":"fin","ok":true,"perfil":"RUTA","registro":"CARPETA"}`; `perfil` es el archivo para el portátil Linux.
- `{"t":"fin","ok":false,"titulo":"…","detalle":"…","cambios":"ninguno|externo|interno","reintentar":true,"registro":"CARPETA"}`.
  Con `reintentar` true, repetir la misma orden con el mismo plan sigue desde la fase que falló.
- `registro` es siempre la carpeta de trabajo: dentro están `registro.txt` y `estado/`. El registro lleva el número de
  serie del disco: avisarlo antes de que alguien lo comparta.

Los eventos se escriben antes de que el motor termine: al acabar el proceso hay que leer el archivo una vez más.

Cancelar: la interfaz crea el archivo vacío `<trabajo>/cancelar`. El motor lo respeta aunque se creara antes de que él
arrancara y no lo borra: lo quita la interfaz al reintentar.

## Fases, en orden (id, título en pantalla)

preparar «Preparar Windows» · descargar «Descargar el arranque» · disco «Preparar el disco» · windows «Instalar Windows» ·
drivers «Instalar los drivers» · arranque «Añadir el arranque a este Mac» · terminar «Elegir el disco de arranque»

## Quitarlo

`sudo /usr/bin/python3 -I motor.py deshacer` (en Terminal, no desde la app): pone macOS como disco de arranque y borra del
disco interno solo los dos volúmenes que creó la app (`AuraJ773G` y `J773GESP`). Pide escribir QUITAR.
