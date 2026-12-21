

# RESULTADO 1

## Respuesta
No es el mismo InitData tal cual, pero la disposición sí coincide. Compilé y ejecuté los dos generadores en host: el local (replay.c + agxw_g16_boot.c) con los valores del ADT del censo de hoy, y el upstream (agxw_g15_boot.c de origin/unified-windows, chip 0x8132) dentro de un arnés propio con un modelo de firmware mínimo.

Los 31 objetos tienen el mismo tamaño, la misma VA y la misma clase de página en ambos motores. Tal cual los emitiría cada uno difieren 4 objetos (468 bytes). Con la misma colocación quedan 3 (430 bytes): la tabla DVFS de MAIN, los techos y las ganancias KI/KP de POWER_PERFORMANCE, y 6 palabras de GLOBALS. Si al codificador local le doy la tabla fija upstream, 29 de 31 son idénticos y solo quedan esas 6 palabras y KI/KP.

Origen: upstream no lee el ADT. Lleva una tabla fija de 10 filas (tope 1470 MHz/975 mV) que no es la de este Mac (11 filas, tope 1578 MHz/1040 mV). A 338 MHz pide 615 mV frente a los 635 mV del ADT; en las demás filas pide entre 10 y 55 mV más. KI/KP son las constantes del J516c. Eso toca tensiones y frecuencias. Lo de GLOBALS (techo de p-state inicial 900 frente a 100, tiempos de vigilancia) y la política de reposo solo afecta a rendimiento y energía.

La secuencia de arranque no es la misma. Desde HOST_READY hasta el timbre de recepción coinciden en orden y formato (NOP 0x19, InitData, 0x35, 0x0a), salvo el argumento de reposo. Antes divergen. Upstream:
- enciende por SGX+0xe80250 en vez del PS del ADT (0x380700250) y no toca TVM;
- escribe SGX+0xd14000;
- pone a cero las zonas UAT en lugar de exigirlas limpias;
- no publica root[2] antes de RUN ni usa el cerrojo PPL del M4;
- no comprueba la imagen del firmware;
- ordena RTKit de otra forma.

Ninguno de los dos motores está probado en hardware más allá de la etapa 6 del local.

Ruta recomendada: fusionar upstream como base de código, pero mantener agxw_g16_boot como único arranque de T8132, con la sonda por etapas. Encima se monta el motor de trabajos upstream (agxw_g15_job, ABI G16G) mediante una capa que rellene el estado que ese motor espera. La fusión es barata en AppleAgxWddm: solo 6 ficheros cambian en ambos lados, y el lado local son 72 líneas añadidas y 29 quitadas. No usar el arranque T8132 de upstream ni su enlace FULL de ACPI\AURA8132 en este Mac.

No ejecuté el oráculo Rust (no hay rustc), el arnés e2e de upstream (necesita el árbol de Mesa) ni el motor de trabajos (solo comprobé que compila). No toqué ningún repositorio ni el Mac. Para repetirlo: /tmp/claude-1000/s/364554157834/scratchpad/wf3/initdata-cmp/rerun.sh

- [critico/confirmado] **El encendido T8132 de upstream usa otro registro y no gestiona TVM** — Upstream lee y escribe siempre el estado de energía en SGX+0xe80250 (PA 0x300e80250, dentro de la ventana SGX) y no tiene código de TVM. El ADT de este Mac sitúa ps_gfx en 0x380700250 y exige TVM en 0x380760800, y GFX llega apagado al traspaso. En mi arnés, si ese registro lee 0xffffffff upstream lo da por encendido y sigue escribiendo en SGX. No sé si 0x300e80250 responde como registro PS en T8132.
  - Evidencia: upstream agxw_g15_boot.c:436 (.pmgr_gfx = 0xe80250u), :871-899 (pmgr_set sobre AGXW_G17_WINDOW_SGX), :2127. Traza del arnés: R32 SGX 0xe80250, W32 SGX 0xe80250 = 0xff. Mu upstream AuraGenericGpuDevice.c (origin/unified-windows): un ASC único publica 2 ventanas MMIO (sgx recortado a 32 MiB y gfx-asc), sin PMGR. Local: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.h:46-47 y agxw_g16_boot.c:1853-1890. /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/gpu-power.json (adt.ps_gfx 0x380700250). Censo de hoy: gpu_powered false, ps_actual 0, tvm_on false.
  - Recomendación: No ejecutar el arranque T8132 de upstream en este Mac. Conservar la etapa POWER local (lectura de PS y TVM, escritura solo con AgxwG16Flags bit 0). En la fusión, el apagado (agxw_g15_boot_gpu_off) debe usar las ventanas PMGR/TVM locales.
- [critico/confirmado] **La tabla DVFS de upstream no es la de este Mac** — Upstream codifica 10 filas fijas con tope 1470 MHz/975 mV; el motor local codifica las 11 filas del ADT con tope 1578 MHz/1040 mV. Upstream pide 615 mV a 338 MHz (ADT: 635 mV, 20 mV menos), entre 10 y 55 mV más en las filas 2 a 9, y 815 mV de SRAM en las filas 0 a 5 (ADT: 780). Las frecuencias difieren en las filas 4, 6, 7 y 8. Son 384 bytes de MAIN más contador, techo y 24 techos de POWER_PERFORMANCE. Las filas 0 a 8 de frecuencia y las 6 primeras tensiones de upstream son iguales a las de su tabla T8122 (M3).
  - Evidencia: Comparación ejecutada con la misma colocación: MAIN +0x10dc 10 frente a 11, +0x10e0 9 frente a 10, +0x10e4.. frecuencias, +0x1124.. tensión de núcleo x16, +0x1524.. SRAM x16, +0x1924.. auxiliar; POWER_PERFORMANCE +0x2c/+0x30 y 24 techos 900 frente a 1000. Upstream agxw_g15_boot.c:425-465 (T8132) frente a :337-378 (T8122). Local: /tmp/claude-1000/s/364554157834/scratchpad/wf3/initdata-cmp/out/local-census/input.txt (16 estados del ADT, forma de 11 filas), generado desde /home/deck/dualbootm4-logs/directo/20261217T220654Z-usb4-m6/boot/gpu-census.json.
  - Recomendación: El InitData de este Mac debe salir siempre del ADT (lector local más _DSD de Mu). Que el firmware aplique esas tensiones es inferido, no medido. Si se reutiliza agxw_g15_chip_spec para el motor de trabajos, sustituir en cada arranque filas, dvfs_count y top_state por los del ADT.
- [importante/confirmado] **La secuencia previa a InitData es distinta en los dos motores** — Trazas de host. Local: comprueba RUN=0, activa AXI2AF, valida identidad y pstate; publica root[2]=L2|3 antes de RUN; handoff con cur_slot 0xffff, +0x638=1 y cerrojo PPL de dos partes; arranca el endpoint 1 antes de responder al EPMAP y los 2/4/8 después; espera el ACK de energía del IOP antes del búfer de log. Upstream: escribe SGX+0xd14000=0x70001, valida identidad, activa AXI2AF, comprueba RUN; deja root[2]=0 y solo la magia AP; arranca el endpoint 1 tras el último EPMAP y no arranca 2/4/8; envía el búfer de log 1 ms después del eco sin esperar el ACK. Desde HOST_READY coinciden (mismo mensaje InitData 0x00810c2000000000, timbres 0x83..11, 0x84..11 y 0x83..10, códigos 0x19, 0x35 y 0x0a).
  - Evidencia: /tmp/claude-1000/s/364554157834/scratchpad/wf3/initdata-cmp/out/local-sim/trace.txt y out/up/trace.txt (líneas PRE-RUN, TX y RX). Local agxw_g16_boot.c:1892-1924, :1991-2045, :1282-1340, :2075-2114. Upstream agxw_g15_boot.c:2135, :2177-2183, :2339, :2381, :1273-1302, :2402-2426.
  - Recomendación: Cuál acepta el firmware real es desconocido. El local sigue el arranque público de Linux g16; upstream reutiliza su ruta T6031. Mantener la secuencia local como única para T8132 y no mezclar mitades de ambas.
- [importante/confirmado] **Upstream pone a cero las zonas UAT y no identifica el firmware** — Upstream hace memset a cero de handoff, TTBAT, árbol (0x40000) y L2 compartida sin mirar su contenido, y solo comprueba el tamaño de TEXT y DATA. El motor local rechaza cualquier zona sucia (ERR_BUSY en UAT_ADMIT) y cualquier TEXT cuyo SHA-256 normalizado no sea el de 26B123 b000.
  - Evidencia: Upstream agxw_g15_boot.c:2192-2206 y :2099; sin coincidencias de sha256/digest en el fichero. Mi ejecución con palabras sucias en TTBAT, árbol y handoff: rc 0 y las tres a cero al final. Simulación local sin modificar, repetida aquí con ASan/UBSan: 111/111, incluidos ttbat-dirty, handoff-dirty, l2-dirty, tree-dirty (-12, etapa 5) y text-flip (-5, etapa 2).
  - Recomendación: Conservar la admisión fría y la puerta de identidad locales. Upstream sí distingue el firmware 27.3 (26C60/26C62), que el local rechaza: incorporarlo solo cuando haya una imagen así cargada en este Mac.
- [importante/confirmado] **Upstream no tiene sonda por etapas ni modo solo render para T8132** — En upstream los perfiles de ASC único (T8132 incluido, id 12) solo arrancan en modo FULL con recursos unificados: 16 ventanas, de ellas 7 de disp0/dcp/dart. Su INF enlaza ACPI\AURA8132 en FULL con UMD. El id de perfil 5 es J514S en upstream y J773G en local. El arranque upstream es una sola función sin corte intermedio.
  - Evidencia: git show origin/unified-windows:drivers/AppleAgxWddm/km/AppleAgxWddmProfile.c (allowProbe solo para agx3_dual o g18; allowUnifiedFull exige AGXW_START_MODE_FULL). AppleAgxWddm.inx:3479 y :3740-3748 de upstream. core/agxw_profile.h upstream (AGXW_PROFILE_J514S = 5, AGXW_PROFILE_T8132 = 12) frente al local :30. Local km/AppleAgxWddmG16Probe.c:22-25 y :402-452 (AgxwBootArm, AgxwG16StopAfter, AgxwG16Flags, AgxwG16TimebaseHz; siempre STATUS_DEVICE_NOT_READY).
  - Recomendación: Al fusionar: dar al perfil local un id libre o reutilizar el 12 con la puerta 'G16B'; quitar del paquete de este Mac la sección FULL de AURA8132; mantener el contrato de 9 recursos de Mu. Que PnP prefiera el INF FULL si ambos paquetes conviven es inferido: evitar que convivan.
- [importante/confirmado] **KI y KP del limitador: constantes del J516c frente al CLPC de este Mac** — POWER_PERFORMANCE +0xa9c (KI por periodo) vale 0x3e3bd7b3 (0,18344) en upstream y 0x3c86378d (0,016384) en local. +0xaac (KP) vale 0x3ecf2e49 (0,40465) frente a 0x3f031200 (0,51199). Upstream escribe las mismas constantes en su rama T6031. El resto del limitador coincide: 2 periodos, 16 ms, 384000 ticks, 29 muestras, 8333 us.
  - Evidencia: Comparación ejecutada (variante con tabla upstream): únicas 2 palabras distintas de POWER_PERFORMANCE. Upstream agxw_g15_boot.c:1691/1693 (rama heredada) y :1889/1891 (rama T8122/T8132). Censo: cpu-lowpeak-limiter-ki 134217, kp 33554, tc 16, avg 248 (nodo /arm-io/pmgr/clpc).
  - Recomendación: Usar los valores del ADT. El efecto sobre el lazo de potencia es inferido (ganancia integral unas 11 veces mayor en upstream); no afecta a tensiones.
- [menor/confirmado] **GLOBALS: 6 palabras de política distintas** — Selectores de p-state +0x8c/+0x90/+0x9c: 900 en upstream (arranca con el techo máximo) frente a 100 en local (estado 1, 338 MHz). +0x9a4: 1500 frente a 250. +0x9cc: 4000 frente a 750. +0x9d0: 4400 frente a 800. Según los comentarios de upstream son intervalos y umbrales de vigilancia de progreso, ampliados a propósito. El motor local no tiene función de esfuerzo en ejecución, así que hoy la GPU quedaría limitada al estado 1.
  - Evidencia: Comparación ejecutada: GLOBALS, 12 bytes. Upstream agxw_g15_boot.c:1765-1781 y comentarios :1553-1575. Local agxw_g16_boot.c:466-469 y :672-688 (finish_globals fija 100).
  - Recomendación: Solo rendimiento y robustez. Al montar el motor de trabajos, portar agxw_g15_boot_set_effort con el techo del ADT y decidir los umbrales como opción del KMD. El comentario upstream dice que 4000/4400 coinciden con Linux y el puerto local lleva 750/800: no puedo dirimirlo sin el árbol de Linux.
- [menor/confirmado] **Política de reposo: upstream mantiene la GPU encendida** — El registro 0x0a de upstream lleva la palabra 1 a 0 y no escribe GLOBALS+0x30. El local envía 1 y escribe GLOBALS+0x30=1, salvo con el flag HOLD_POWER. La política upstream equivale al HOLD_POWER local.
  - Evidencia: Trazas: DEVCTL record 2 opcode 0xa word1 0x1 (local) frente a word1 0 (upstream); salida del arnés upstream 'globals+0x30 0'. Local agxw_g16_boot.c:2181-2191.
  - Recomendación: Solo energía. Para las primeras sesiones con trabajos conviene HOLD_POWER (AgxwG16Flags bit 1): con reposo permitido el firmware puede apagar los núcleos y cualquier acceso posterior a SGX es ilegal (caso powered-down de la simulación local).
- [menor/confirmado] **Diferencias de mapeo: anillos de canal y scratch** — Los 12 anillos de canal se mapean con clase 0x...443 (FwCached) en local y 0x...44b (Fw) en upstream. El puntero RUNTIME+0x18 apunta en local a un alias MMIO de SGX+0xd60000 y en upstream a 0x8000 bytes de RAM que el host replica en SGX+0xd60000. El orden de colocación de cargadores, scratch y búfer de log difiere, con el mismo final 0xfffffc20003a4000. Los 18 cargadores coinciden en ranura, PA, longitud, etiqueta y modo.
  - Evidencia: /tmp/claude-1000/s/364554157834/scratchpad/wf3/initdata-cmp/out/local-sim/placement.txt frente a out/up/placement.txt (12 diferencias de 43, todas en la clase del anillo). Local agxw_g16_boot.c:1952 y :1105; upstream :2282 y :2289, :1488.
  - Recomendación: Cuál espera el firmware es desconocido hasta el primer envío de trabajo. La capa de adopción debe respetar la clase local al sincronizar cachés y dejar que la réplica en SGX+0xd60000 sea la escritura efectiva.
- [informativo/confirmado] **Los dos puertos C coinciden en la disposición 26B123** — Con entradas equivalentes, 29 de 31 objetos son idénticos byte a byte y las 8 palabras restantes son constantes de política. ROOT, RUNTIME, FIRMWARE_DATA, la tabla de cargadores y las posiciones de los 24 techos coinciden. El codificador local aceptó sin rechazo la colocación upstream.
  - Evidencia: Tres comparaciones ejecutadas: tal cual 27/31 (468 bytes); misma colocación con ADT 28/31 (430 bytes); misma colocación con tabla upstream 29/31 (20 bytes). Upstream entre la salida del codificador y el envío solo cambia DEVCTRL_STATE+0x20=1 y DEVCTRL_RING[0]=0x19.
  - Recomendación: Usar esta comparación como prueba de regresión de host tras la fusión. La igualdad del motor local con el codificador Rust público (31 objetos) es la registrada en integration/agx-wddm-g16g/README.md; no la repetí (sin rustc).
- [informativo/confirmado] **Lo que upstream añade y cómo depende del arranque** — Upstream trae el motor de trabajos con ABI G16G (tablas de selectores TA/FS/cómputo, QueueInfo de 0x80, pb_manager desplazado 4 bytes, registros HAL200), transporte en ejecución (canales, anillos de eventos, contextos TTBAT), recuperación en el mismo arranque con registros de diagnóstico, apagado de GPU, esfuerzo, soporte de firmware 27.3 y el KMD unificado con parámetros para Mesa (generación 16, HAL 200). El motor de trabajos compila en este portátil y llega al arranque por 17 funciones agxw_g15_boot_* y por struct agxw_g15_boot_state.
  - Evidencia: upstream agxw_g15_job.c (5752 líneas; :205-212, :312-337, :1317, :1398-1416, :2597-2649) y agxw_g15_job.h; compilación en host de agxw_g15_job.c y agxw_agx3_job.c con salida 0; llvm-nm -u. Diferencia local frente a upstream en g15_boot, g15_job, profile y km: 27 ficheros, +7740/-2152.
  - Recomendación: No lo ejecuté: su validación upstream es solo de host y con un modelo de firmware permisivo. Tras la fusión, probarlo en host sobre el estado adoptado del motor local antes de cualquier sesión en el Mac. La publicación de contextos de upstream usa el cerrojo de handoff G15C: sustituirlo por el cerrojo PPL local para T8132.
- [informativo/confirmado] **Superficie de la fusión** — Desde el ancestro común ac6a334a, 27 ficheros cambian en ambos lados; 6 son de AppleAgxWddm (build-macos.sh, core/agxw_profile.c y .h, km/AppleAgxWddm.c y .h, km/AppleAgxWddmProfile.c), donde el lado local suma 72 líneas añadidas y 29 quitadas. El motor local, su cabecera generada, la sonda KM, el INF de sonda y agxw_startmode no tienen contraparte upstream. Los otros 21 ficheros son de controladores que hoy funcionan (NVMe, Wi-Fi, Bluetooth, audio AOP, AIC, DisplayExt).
  - Evidencia: git diff --name-only ac6a334a fec0f5e8 y ac6a334a origin/unified-windows, intersección en /tmp/claude-1000/s/364554157834/scratchpad/wf3/initdata-cmp/out/both.txt; git diff --stat sobre los 6 ficheros.
  - Recomendación: Hacer la fusión en una rama o árbol de trabajo aparte y limitada a drivers/AppleAgxWddm e integration, para no arriesgar lo que ya funciona. Los plazos de la tabla de rutas son estimaciones mías, no mediciones.

## Tabla
### Comparación byte a byte por objeto (ejecutada en host)

| Comparación | Objetos idénticos | Bytes distintos | Dónde |
|---|---|---|---|
| Tal cual (cada motor con su colocación y sus entradas) | 27/31 | 468 | RUNTIME +0x18 (puntero scratch); GLOBALS 6 palabras; MAIN 420; POWER_PERFORMANCE 34 |
| Misma colocación, local con el ADT de este Mac | 28/31 | 430 | GLOBALS 6 palabras; MAIN 384 (filas DVFS, contador, techo); POWER_PERFORMANCE 34 (techos, KI, KP) |
| Misma colocación, local con la tabla fija upstream | 29/31 | 20 | GLOBALS 6 palabras; POWER_PERFORMANCE KI y KP |

### Tabla DVFS codificada en MAIN (MHz principal/auxiliar; mV núcleo/SRAM)

| Fila | Local (ADT de este Mac) | Upstream (fija) | Diferencia de núcleo |
|---|---|---|---|
| 0 | 0/0; 125/780 | 0/0; 125/815 | 0 mV (SRAM +35) |
| 1 | 338/338; 635/780 | 338/338; 615/815 | -20 mV |
| 2 | 618/618; 640/780 | 618/618; 675/815 | +35 mV |
| 3 | 796/796; 675/780 | 796/796; 725/815 | +50 mV |
| 4 | 928/928; 720/780 | 924/832; 765/815 | +45 mV |
| 5 | 1056/952; 775/780 | 1056/952; 795/815 | +20 mV |
| 6 | 1170/1053; 820/820 | 1182/1064; 855/855 | +35 mV |
| 7 | 1278/1152; 860/860 | 1312/1182; 915/915 | +55 mV |
| 8 | 1338/1204; 890/890 | 1398/1260; 945/945 | +55 mV |
| 9 | 1470/1326; 965/965 | 1470/1320; 975/975 | +10 mV |
| 10 | 1578/1578; 1040/1040 | no existe | — |

### Secuencia de arranque (trazas de host)

| Paso | Local agxw_g16 | Upstream agxw_g15 (0x8132) | Afecta a |
|---|---|---|---|
| Imagen de firmware | SHA-256 de TEXT igual a 26B123 b000 o rechaza | Solo tamaños; detecta 27.3 | Seguridad |
| Energía | Lee PS 0x380700250 y TVM 0x380760800; escribe solo con flag | Lee y escribe siempre SGX+0xe80250; sin TVM | Seguridad |
| Antes de identidad | RUN=0, AXI2AF, identidad, pstate | Escribe SGX+0xd14000, identidad, AXI2AF, RUN=0 | Seguridad |
| Zonas UAT | Exige todo a cero | Las pone a cero | Seguridad |
| Época antes de RUN | root[2] publicado; cur_slot 0xffff; +0x638=1; cerrojo PPL M4 | root[2]=0; solo magia AP | Arranque |
| RTKit | Endpoint 1 antes de responder al EPMAP; arranca 2/4/8; espera ACK del IOP | Endpoint 1 después; no arranca 2/4/8; no espera ACK | Arranque |
| Bloque host | Lee y pone a 0 (13) | Pone a 0 (13) | — |
| NOP 0x19, InitData, timbres, 0x35 | Igual | Igual | — |
| Reposo 0x0a | Palabra 1 = 1; GLOBALS+0x30 = 1 | Palabra 1 = 0; GLOBALS+0x30 = 0 | Energía |
| Esperas | Sondea RUN y pstate | Sin sondeo | Diagnóstico |

### Rutas para el KMD

| Ruta | Coste (estimación) | Riesgo |
|---|---|---|
| Fusionar y usar el arranque T8132 de upstream, reponiendo la sonda | Alto: reescribir la mitad T8132 de un fichero compartido de 3478 líneas (energía, admisión, PPL, RTKit, entradas del ADT, cortes por etapa) y rehacer la simulación de fallos | Alto en el primer arranque: registro de energía sin verificar, tensiones ajenas al ADT, sin puerta de firmware; conflicto con cada actualización upstream |
| Portar el motor de trabajos al árbol local sin fusionar | Alto: g15_job y g15_boot difieren en unas 2900 líneas y dependen de cambios KM (27 ficheros, +7740/-2152) | Bajo para el arranque; bifurcación permanente y calendario largo |
| Recomendada: fusionar como base, arranque local, motor de trabajos upstream sobre una capa de adopción | Medio: 6 ficheros en conflicto con 72+/29- líneas locales; capa nueva para las 17 funciones de arranque que usa el motor de trabajos; pruebas de host | Bajo: las etapas 1 a 6 ya ejercitadas no cambian; lo nuevo se prueba antes en host |
- HW: Qué secuencia previa a RUN acepta el firmware 26B123 de este Mac (root[2] publicado y cerrojo PPL del motor local, o la variante de upstream). Solo se ve en las etapas 7 y 8 del motor local. Riesgo: ASC vivo con acceso DMA y zonas UAT escritas sin vuelta atrás en caliente. Recuperación: reinicio. Sigue suspendido hasta tener al usuario delante y su autorización.
- HW: Si 0x300e80250 responde como registro de energía en T8132. Sería una lectura única desde el proxy con GFX encendido. Riesgo: SError o cuelgue duro con reinicio por WDT. Recomiendo no probarlo: deja de importar si se descarta el arranque upstream.
- HW: Qué tensión y frecuencia aplica el firmware por estado y si alcanza la fila 10 del ADT (1578 MHz/1040 mV). Requiere haber llegado a READY; después es solo lectura (pstate en SGX+0xe01000). Riesgo bajo.
- HW: Clase de página de los anillos de canal y alias de scratch frente a RAM. Solo se manifiesta al primer envío de trabajo. Riesgo: GPU perdida hasta reiniciar.
- HW: Política de reposo: con reposo permitido el firmware puede apagar los núcleos y un acceso posterior a SGX provocaría un fallo. Usar AgxwG16Flags bit 1 (HOLD_POWER) en las primeras sesiones con trabajos. Recuperación: reinicio.
- HW: Base de tiempo de las palabras de potencia (24 MHz del ADT frente a 1 GHz de CNTFRQ). A/B con AgxwG16TimebaseHz, ya previsto en el árbol. Riesgo bajo; solo cambia el muestreo de potencia.
- HW: El cuelgue posterior a IDENTITY sigue sin atribuir. Los dos motores hacen las mismas dos escrituras AXI2AF (upstream además escribe SGX+0xd14000 y el registro de energía), así que cambiar de motor no reduce esa exposición. Los experimentos A y D4 siguen siendo previos a cualquier etapa posterior.


# RESULTADO 2

## Respuesta
El contrato que conviene fijar para J773g es un dispositivo de solo GPU con identificador propio, separado del `AURA8132` que upstream ya usa para el adaptador unificado GPU+pantalla. Propuesta, versión 2.0:

- **Dispositivo**: `\_SB.GPU0` con `_HID` nuevo (propongo `AURA8133`, libre en los cuatro árboles revisados; hay que reservarlo con upstream), sin `_CID`, sin ventanas de pantalla y sin IRQ.
- **Recursos**: las 9 memorias de hoy en el mismo orden, que ya coincide con las 9 primeras de upstream. Dos ajustes para pasar el validador upstream: SGX recortada a 32 MiB (hoy 64 MiB, solapa la ventana del ASC) y las 7 reservas marcadas Cacheable.
- **_DSD**: lo actual más `aura,gpu-contract` = 0x00020000 y `aura,gfx-power-owner`. El KMD rechaza el arranque, antes de consumir el armado y de tocar registros, si falta la versión o no es la 2.
- **Perfil**: 12, el de upstream para T8132. El 5 local significa J514S en upstream; la geometría de ambos es idéntica.
- **DVFS**: manda el ADT de este Mac. Ejecuté en host la selección del motor local con los valores del censo: 16 filas dan 11 estados, tope 1578 MHz/1040 mV. La tabla fija upstream tiene 10, tope 1470 MHz/975 mV, y difiere en 9 de 10 tensiones. Para T8132 el KMD no debe tener tabla de reserva.
- **Energía GFX**: dueño declarado en el _DSD. Para llegar a READY en laboratorio, el hipervisor, única vía probada en hardware. Para el adaptador de solo render en arranque autónomo, el KMD, aún sin probar. Upstream escribe en SGX+0xe80250 y no conoce la puerta TVM; aquí lo medido es 0x380700250 y 0x380760800.

Reconciliación sin romper lo que funciona: el contrato actual (v1, `AURA8132` + sonda 0.1.900.0) queda congelado como solo laboratorio; v2 entra con marcador `…-v2` y pruebas de host. Al fusionar upstream, `AURA8132` conserva su significado upstream y el publicador genérico debe negarse en la placa 0x2a. Con v2, ninguna mezcla de Mu y paquete llega a enlazar.

Para el instalador: nunca el INF upstream 0.1.959.0 en este Mac. Gana por fecha a la sonda sobre el mismo HID, registra un ICD Vulkan global y cambia `RealTimeIsUniversal`. Comprobar el almacén por identificadores, borrar armados viejos y abrir la puerta de Mu solo al final.

Queda sin resolver quién es el dispositivo POST cuando aparece un adaptador de solo render: en J773g no hay dueño ACPI de la pantalla y la única mitigación probada es el valor global `DisableAutoAcpiPostDeivce=1`.

No he escrito en los repos ni tocado el Mac. El estado upstream es el de la última descarga (15-dic).

- [informativo/confirmado] **Contrato local actual (v1): ACPI\AURA8132, 9 memorias, _DSD rico, sin IRQ** — Mu publica \_SB.GPU0 con _HID AURA8132, _UID 0, _CCA 1, _STA 0xF solo con el PCD abierto y /chosen/aura,windows-gpu-j773g-v1 = 1, tras 18 comprobaciones sobre el ADT. _CRS: SGX 0x300000000/64 MiB, GFX-ASC 0x302600000/0x88000 y siete reservas de tamaño exacto (0x4000, 0x4000, 0x40000, 0x4000, 0x64000, 0xd0000, 0x8000), todas NonCacheable. _DSD: chip, placa, fw-layout 0x26B123, direcciones PS/TVM partidas en hi/lo, las filas DVFS crudas del ADT, muestreo, CLPC, volcado y base de tiempos. La sonda exige exactamente 9 memorias y ningún otro tipo, SGX de al menos 64 MiB, esos tamaños, DATA_RO contigua a DATA y cada propiedad del _DSD; con perfil distinto de 5 devuelve NOT_SUPPORTED. Siempre termina en STATUS_DEVICE_NOT_READY y nunca publica adaptador. Las páginas de PMGR y TVM las mapea por su cuenta, fuera de _CRS.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/mu/Silicon/Apple/AppleSiliconPkg/Drivers/AcpiPlatformDxe/AuraJ773gGpuDevice.h:19-38; AuraJ773gGpuDevice.c:136-302,336-376,438-447; AcpiPlatform.c:187-216 (emisor NonCacheable); /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c:145-200,212-299,389,429-432,452; AppleAgxWddmJ773gProbe.inx:30-33,50,66-72; /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/HALLAZGOS.md:1104-1134 (sesiones 1 y 2: resources=9, admission=0)
  - Recomendación: Congelarlo como contrato v1 de laboratorio: no cambiar su forma ni incluirlo en un instalador. Los cambios van a una v2 con identificador y marcador propios.
- [informativo/confirmado] **Contrato upstream: dispositivo unificado de 16 ventanas, modo FULL, perfil 12** — El publicador genérico upstream crea \_SB.GPU0 con _HID AURAAGX0 y _CID por SoC (AURA8132 para chip 0x8132) cuando existe /chosen/aura,windows-unified-display-v1 = 1 y están sgx, gfx-asc, disp0, dcp, dart-disp0 y dart-dcp. Emite 16 QWordMemory: SGX recortada a 32 MiB y disjunta del ASC, GFX-ASC, siete reservas Cacheable y siete ventanas de pantalla (disp0 reg 0/1, dart-disp0, dart-dcp, disp0 reg 2/3/4), más 0-2 interrupciones tomadas de interrupts[0] de gfx-asc y dcp, y cuatro propiedades _DSD (aura,chip-id, aura,board-id, aura,single-asc, aura,oas-bits). El KMD asocia ACPI\AURA8132 al perfil 12, solo admite modo FULL, exige 16 o 17 memorias con esos atributos y además dos armados de registro. El INF 0.1.959.0 liga ACPI\AURA8132 con AgxwStartMode 2, perfil 12, UMD, ICD Vulkan y RealTimeIsUniversal. El README upstream sigue diciendo que los Mac M4 no están soportados y no hay placa de pantalla T8132 en AppleDisplay ni AppleDcp.
  - Evidencia: git -C /home/deck/dualbootm4-build/work/DualBootM4/mu show origin/unified-windows:Silicon/Apple/AppleSiliconPkg/Drivers/AcpiPlatformDxe/AuraGenericGpuDevice.c (líneas 85,109-128,197-229,248-261,264-295,314-335,392-446) y AcpiPlatform.c (1688-1695); git -C /home/deck/dualbootm4-build/work/DualBootM4/Glass show origin/unified-windows:drivers/AppleAgxWddm/km/AppleAgxWddmUnified.c (181,305-335,384-388,430-474), core/agxw_unified_resources.c (77-78,523-604), km/AppleAgxWddmProfile.c (47-70), AppleAgxWddm.inx (38-39,3429,3479,3627-3634,3740-3751,4064-4073), README.md (88); git grep de t8132/j773 en drivers/AppleDisplay y drivers/AppleDcp upstream: sin resultados
  - Recomendación: Tratar AURA8132 como identificador reservado al significado upstream (GPU+pantalla, FULL) y no publicarlo en J773g mientras la mitad de pantalla no corresponda a este equipo.
- [critico/confirmado] **La tabla DVFS fija de upstream no es la de este Mac** — El ADT de este Mac trae 16 filas (perf-state-count 16, gpu-num-perf-states 15). El motor local, ejecutado en host con esos valores, elige la forma de 11 filas: 0/338/618/796/928/1056/1170/1278/1338/1470/1578 MHz a 125/635/640/675/720/775/820/860/890/965/1040 mV, SRAM 780 mV en las seis primeras. Upstream lleva para T8132 una tabla fija de 10 filas (tope 1470 MHz/975 mV, SRAM 815 mV) sin procedencia anotada: difiere en 9 de 10 tensiones de núcleo y en todas las de SRAM, la fila 1 queda 20 mV por debajo del ADT, cambian las frecuencias de las filas 4 y 6-8 y falta el estado de 1578 MHz. Mu ya pasa las filas crudas del ADT por _DSD; upstream no lee DVFS del _DSD.
  - Evidencia: /home/deck/dualbootm4-logs/directo/20261217T220654Z-usb4-m6/boot/gpu-census.json (adt.nodes./arm-io/sgx: perf-states, perf-states-sram, perf-state-count); ejecución en host de agxw_g16_perf_select de /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c (965-1024) con esos valores: st=0, shape=11-row, sample_us=8333, timebase_khz=24000; coincide con la traza de la sesión 1 en HALLAZGOS.md:1115; upstream core/agxw_g15_boot.c (425-466 tabla, 1813 base de tiempos fija 24000, 1823-1832 escritura en InitData)
  - Recomendación: Manda el ADT: 16 filas crudas por _DSD y selección en el KMD. Si se adopta el motor upstream, sustituir freq_a/freq_b/core_mv/sram_mv, dvfs_count y top_state por las filas admitidas del _DSD, y negarse a arrancar si faltan o no tienen forma reconocida. Sin tabla de reserva para T8132. Qué hace el firmware con cada tensión sigue sin medir.
- [critico/confirmado] **Dueño de la energía GFX sin fijar, y upstream usa otra dirección** — En este Mac GFX llega apagado a cada traspaso (PS real 0, TVM 0). Lo único probado en hardware es el encendido desde el proxy: TVM bit 0 en 0x380760800 y después PS objetivo 0xF en 0x380700250, 0,2 ms cada paso, identidad 0x0a021100/0x0011010a. La sonda solo lee esas palabras salvo AgxwG16Flags bit 0, que nunca se ha ejecutado en hardware; el arranque autónomo de aura no escribe el marcador ni enciende nada. El motor upstream enciende desde el KMD escribiendo a través de la ventana SGX en +0xe80250 (0x300e80250), sin paso TVM, como primer acceso al hardware. Esa dirección no es la medida aquí y no sé si existe en T8132. En Mu y en la sonda las dos direcciones son constantes tomadas del dtsi de Linux; solo la herramienta de laboratorio las contrasta con el ADT.
  - Evidencia: /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/gpu-power.json (adt, writes, steps, powered_probe.identity); gpu-census.json (power: ps_actual 0, tvm_on false); /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1853-1890 y core/agxw_g16_boot.h:49-50,271-273; km/AppleAgxWddmG16Probe.c:252-259,429-432; integration/agx-wddm-g16g/README.md:140-146; /home/deck/dualbootm4-build/work/DualBootM4/aura/docs/j773g-windows.md:739-742; upstream core/agxw_g15_boot.c (436, 871-898, 2119-2129); /home/deck/dualbootm4-tareas/t06/usb4/dbm-tools-v2/dbm_launch.py:630-644
  - Recomendación: Declarar el dueño en el _DSD (aura,gfx-power-owner: 0 nadie, 1 hipervisor, 2 KMD) y que el KMD falle en POWER si el estado contradice lo declarado. Laboratorio hasta READY: 1. Producto: 2, tras probar en hardware el encendido propio y una secuencia de apagado. Mu debe derivar PS de /arm-io/pmgr (dispositivo GFX), comprobar gfx-tvm = 1 y que TVM cae en un reg del pmgr, y retener GPU0 si no cuadra. No leer ni escribir 0x300e80250 desde Windows.
- [importante/confirmado] **Mismo HID AURA8132 con dos contratos incompatibles** — Local y upstream ligan ACPI\AURA8132 a formas distintas (9 memorias y sonda frente a 16 memorias y FULL). Hoy cada lado rechaza al otro antes de tocar registros: upstream por menos de 16 memorias y la sonda local por más de 9, por una interrupción o por propiedades _DSD ausentes. La protección es el recuento de recursos, no una versión. Además, el publicador genérico upstream usaría _CID AURA8132, que el INF de la sonda local también casaría.
  - Evidencia: Glass km/AppleAgxWddmG16Probe.c:166-191,246-251; upstream core/agxw_unified_resources.c (77-78), km/AppleAgxWddmUnified.c (181,334,474), km/AppleAgxWddm.c (1951-1956: el preflight falla antes de cualquier arranque); upstream mu AuraGenericGpuDevice.c (410-412)
  - Recomendación: Dar al dispositivo de solo GPU de J773g un _HID propio y sin _CID. Propuesta: AURA8133, que no aparece en Glass ni en mu, locales o upstream; AURA8130 ya es el bus N1. Reservarlo con upstream antes de usarlo fuera del laboratorio.
- [importante/confirmado] **El id de perfil 5 nombra máquinas distintas** — Local: 5 = J773G. Upstream: 5 = J514S (T6030) y T8132 = 12. El INF local escribe 5 en el registro y el upstream 12. La geometría del 5 local y la del 12 upstream son iguales campo a campo (UAT 42/42, usuario 0x4000..2^42-0x8000, rangos de J516C). La búsqueda local es un índice de tabla (0..5), así que hoy el valor 12 se rechaza.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_profile.h:22-30; core/agxw_profile.c:80-97; km/AppleAgxWddmProfile.c:67-70; AppleAgxWddmJ773gProbe.inx:68; upstream core/agxw_profile.h (24,39), core/agxw_profile.c (165-175), AppleAgxWddm.inx (3749)
  - Recomendación: Renumerar el perfil local a 12 antes de fusionar, dejando 5-11 sin asignar en local. El KMD debe deducir el perfil de HID + _DSD (chip, placa) y usar el valor de registro solo como contraste: si no coincide, no arranca.
- [importante/inferido] **El modo FULL upstream tomaría el motor de pantalla equivocado y la única pantalla** — El ADT de este Mac sí tiene disp0, dcp, dart-disp0 y dart-dcp (y no tiene gfx1-asc), así que el publicador genérico upstream los admitiría. Pero el HDMI de este equipo sale por dcpext0/dispext0 (0x286e00000 y 0x284000000), que hoy son de aura y que también quieren DCX0 y el audio HDMI. Además, en J773g no hay dueño ACPI de la pantalla: al aparecer GPU0 de clase Display la pantalla quedó en negro (h1) y solo se conserva con el valor global DisableAutoAcpiPostDeivce=1 (sesiones 1 y 2). El INF principal, local y upstream, borra ese valor en su sección NTAS0024/Root, y el paquete de solo render de J813 documenta que un adaptador de solo render no puede ser el dispositivo POST.
  - Evidencia: Lectura del volcado /home/deck/dualbootm4-tareas/t06/j773g-adt.bin (nodos y reg de /arm-io/disp0, dcp, dart-disp0, dart-dcp, dispext0, dcpext0; gfx1-asc ausente); mu AuraJ773gDisplayDevice.c:42-49; Glass targets/j773g/windows/MU-CONTRACT.md:450; AppleAgxWddmJ773gProbe.inx:20-23; AppleAgxWddmG17Render.inx:30-31,99-106; AppleAgxWddm.inx:3563-3577; HALLAZGOS.md:1057,1104-1134
  - Recomendación: En J773g el contrato no lleva ventanas de pantalla: solo render. Mantener clase Display y el valor global en laboratorio (lo que funcionó). El instalador solo abre la puerta de Mu después de comprobar ese valor. Qué hace dxgkrnl con un adaptador de solo render de clase System en este equipo hay que probarlo en hardware.
- [importante/inferido] **Mezclar el paquete upstream con la sonda sobre el mismo HID** — Los dos paquetes se llaman AppleAgxWddm.inf, usan el servicio AppleAgxWddm y el binario AppleAgxWddm.sys, casan ACPI\AURA8132 con FeatureScore D6 y son de clase Display. Con ambos en el almacén, PnP elegiría el upstream (15-dic-2026, 0.1.959.0) frente a la sonda (13-dic-2026, 0.1.900.0). Sobre el GPU0 local fallaría cerrado por recuento, pero dejaría registrado un ICD Vulkan global, cambiaría RealTimeIsUniversal y reescribiría AgxwStartMode y el perfil en la misma clave de controlador. El INF de la sonda no tiene DelReg: un AgxwBootArm o AgxwG16Flags sin consumir sobrevive al cambio de paquete.
  - Evidencia: Glass AppleAgxWddmJ773gProbe.inx:30-34,50,53,57-58,66-72 (sin DelReg); upstream AppleAgxWddm.inx (38-39,3429,3479,3740-3751,3917-3922,4064-4073); Glass targets/j773g/windows/profile.json (staging/optional/agx-wddm-j773g-probe, staging/never_install); HALLAZGOS.md:992
  - Recomendación: HID propio para J773g; nombre de INF y catálogo propios (y, mientras los árboles sigan bifurcados, servicio y .sys propios). El instalador inventaría el almacén por identificadores (AURA8132, el nuevo HID, AURAAGX0), se niega si hay más de un paquete candidato, añade DelReg de los armados y solo entonces abre la puerta de Mu.
- [importante/inferido] **Tras fusionar, dos publicadores podrían definir \_SB.GPU0** — El publicador genérico upstream se ejecuta al instalar las tablas y acepta chip 0x8132; el de J773g se ejecuta en ReadyToBoot. Con los dos marcadores puestos en el mismo arranque, ambos intentarían crear \_SB.GPU0 y reclamar las mismas reservas.
  - Evidencia: upstream mu AcpiPlatform.c (1688-1695) y AuraGenericGpuDevice.c (85,197-215,403-410); /home/deck/dualbootm4-build/work/DualBootM4/mu/Silicon/Apple/AppleSiliconPkg/Drivers/AcpiPlatformDxe/AuraJ773gRuntimeAcpi.c:513-517
  - Recomendación: Hacerlos excluyentes en la fusión: el genérico se niega en placa 0x2a (o cuando el PCD de J773g está abierto), como upstream hace con las dos tablas de J804.
- [menor/confirmado] **Recursos locales que el validador upstream rechazaría: SGX solapada y reservas NonCacheable** — La ventana SGX local (64 MiB) contiene la del GFX-ASC, y las siete reservas se emiten NonCacheable. El validador upstream exige ventanas disjuntas, reservas con el atributo Cacheable (0x20) y MMIO con atributos 0. El motor local no accede desde la CPU más allá de SGX+0x1000108, así que recortar SGX a 32 MiB no le quita nada; pero la sonda exige hoy al menos 64 MiB y mapea tamaños constantes.
  - Evidencia: mu AuraJ773gGpuDevice.c:41-44,277-280,438-447; mu AcpiPlatform.c:197-215; upstream core/agxw_unified_resources.c (549-576); upstream mu AuraGenericGpuDevice.c (248-261); Glass core/agxw_g16_boot.c:32-35,1898-1903; core/agxw_agx3_generated_g16g_26b123.h:129,158; km/AppleAgxWddmG16Probe.c:148-149,184-186,425-428
  - Recomendación: En v2: SGX = min(reg, base ASC - base SGX, 32 MiB) y reservas Cacheable. El KMD mapea las longitudes del _CRS y exige solo el tramo que usa. El valor de Flags que Windows entrega para cada memoria hay que leerlo una vez en hardware.
- [menor/inferido] **IRQ: upstream tomaría una línea sin fila de alias; en J773g exige cambiar tres componentes a la vez** — El gfx-asc de este Mac declara las líneas 994, 993, 996, 995. El publicador genérico upstream emitiría interrupts[0] = 994 (y 654 de dcp) como número directo. En J773g cada línea que usa Windows necesita una fila en la tabla de alias de aura, la misma fila ALI2 en el CSRT de Mu y estar en la tabla que valida la extensión HAL de Glass, que es crítica para arrancar. Por el patrón que el propio upstream documenta en J813 (líneas consecutivas, la más alta es recv-not-empty), la línea útil sería 996, la que nombra la cabecera local; no está medido.
  - Evidencia: Lectura de /home/deck/dualbootm4-tareas/t06/j773g-adt.bin (gfx-asc interrupts) y gpu-census.json; upstream mu AuraGenericGpuDevice.c (109-128,392-401,427-431); upstream AppleAgxWddm.inx (3408-3415); /home/deck/dualbootm4-build/work/DualBootM4/aura/src/hv/windows/hv_aic_alias.c:200-228; mu Platform/MacMini2024Pkg/GLASS-CONTRACT.md:55-71; mu AuraJ773gGpuDevice.h:23
  - Recomendación: v2.0 sigue por sondeo, sin Interrupt en _CRS. La IRQ entra como v2.1 con fila identidad en aura, Mu y AicHal en el mismo cambio, después de identificar la línea en hardware.
- [menor/confirmado] **No hay versión de contrato legible por máquina y los nombres _DSD difieren** — El _DSD local no lleva versión de contrato: solo el sufijo -v1 del marcador de /chosen y aura,gpu-fw-layout, que versiona el firmware. «MU-CONTRACT 2.6» es un número de sección del documento. Local usa aura,gpu-chip y aura,gpu-board; upstream usa aura,chip-id y aura,board-id para el mismo dato. El UUID del _DSD es el mismo.
  - Evidencia: mu AuraJ773gGpuDevice.c:347-376,383-385; upstream mu AuraGenericGpuDevice.c (33-36,437-446); Glass targets/j773g/windows/MU-CONTRACT.md:328,350-352
  - Recomendación: Añadir aura,gpu-contract (mayor<<16 | menor) y que el KMD exija mayor exacto y menor mínimo. Emitir también los cuatro nombres upstream como alias con el mismo valor para acercar los dos lectores.
- [menor/confirmado] **Documentos del contrato desfasados respecto al código** — La sección 4.1 de MU-CONTRACT.md y el campo reason del dispositivo gpu en profile.json dicen que no existe perfil G16G ni publicación de GPU, cuando el árbol ya tiene el perfil 5, la sonda y el publicador. La regla never_install de AppleAgxWddm se justifica con «no T8132 profile», que deja de ser cierto con el INF upstream.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/targets/j773g/windows/MU-CONTRACT.md:454-465; targets/j773g/windows/profile.json (devices[15].reason, staging/never_install/AppleAgxWddm)
  - Recomendación: Actualizarlos junto con la v2 y cambiar el motivo de never_install a «liga AURA8132 en modo FULL con pantalla disp0/dcp: no instalar en J773g».
- [informativo/confirmado] **Lo que ya coincide entre local y upstream** — Coinciden el orden de las 9 primeras memorias, _UID/_CCA/_STA, el UUID del _DSD, la forma single-ASC, la identidad esperada (0x0a021100 / 0x0011010a, igual a la medida), las escrituras AXI2AF en +0x1000104/+0x1000108, los tamaños mínimos de TEXT y DATA, la geometría de VA y la base de tiempos de 24 MHz. Por eso el cuelgue sin atribuir tras la etapa 6 afectaría igual al motor upstream.
  - Evidencia: mu AuraJ773gGpuDevice.h:19-22 frente a upstream AuraGenericGpuDevice.c (264-295,414-418); upstream core/agxw_g15_boot.c (431-440,1813) frente a gpu-power.json (powered_probe.identity) y gpu-census.json (timebase-frequency); upstream FAILURE-MODES-multi-gpu.md (81-90)
  - Recomendación: Mantener ese orden y esas reglas en v2: así una futura forma unificada sería una extensión de las mismas 9 entradas.

## Tabla
### 1. Conflictos campo a campo

| Campo | Local (mu ef3748b, Glass fec0f5e8) | Upstream (mu 2071b2e, Glass 67e1a590) | Consecuencia |
|---|---|---|---|
| _HID / _CID | `AURA8132`, sin _CID | Genérico `AURAAGX0` con _CID `AURA8132`; el INF también liga `ACPI\AURA8132` | Un identificador, dos significados |
| Tabla | SSDT `NTASI`/`J773GGPU` rev 1, en ReadyToBoot | SSDT `AURORA`/`AURAGPU0` rev 1, al instalar tablas | Tras fusionar, dos `\_SB.GPU0` posibles |
| Puerta | PCD + `/chosen/aura,windows-gpu-j773g-v1` + 18 comprobaciones | `/chosen/aura,windows-unified-display-v1` + chip en lista | Marcadores distintos |
| Memorias | 9 | 16 (9 GPU + 7 pantalla), 17 con reserva local | Cada lado rechaza al otro por recuento |
| Orden 0-8 | SGX, GFX-ASC, handoff, gpu-region, shared-region, shared-l2, TEXT, DATA, DATA_RO | El mismo | Coincide |
| Ventana SGX | 64 MiB, contiene la del ASC | Recortada a 32 MiB, disjunta | Upstream exige disjuntas; la sonda exige 64 MiB |
| Atributo de reservas | NonCacheable | Cacheable, exigido | Upstream las rechazaría |
| Ventanas 9-15 | No hay | disp0 reg 0/1, dart-disp0, dart-dcp, disp0 reg 2/3/4 | Aquí el HDMI va por dcpext0/dispext0 |
| IRQ | Ninguna, sondeo | 0-2: interrupts[0] de gfx-asc (994 aquí) y de dcp (654) | En J773g cada línea necesita alias en aura, fila ALI2 y tabla AicHal |
| _DSD | Identidad (3), PS/TVM (4), DVFS (3 + 16×4), muestreo, CLPC, volcado, base de tiempos (8) | `aura,chip-id`, `aura,board-id`, `aura,single-asc`, `aura,oas-bits` | Nombres distintos; la sonda exige los suyos |
| Versión | Solo «-v1» del marcador | No hay | Sin detección de desfase |
| Id de perfil | 5 = J773G | 5 = J514S; T8132 = 12 | Geometría idéntica entre el 5 local y el 12 upstream |
| Modo e INF | 'G16B', sonda por etapas, clase Display, 0.1.900.0 (13-dic) | FULL (2), clase Display, UMD, ICD Vulkan, RealTimeIsUniversal, 0.1.959.0 (15-dic) | El upstream gana el enlace por fecha |
| DVFS | Del ADT por _DSD: 11 estados, tope 1578 MHz / 1040 mV | Tabla fija: 10 estados, tope 1470 MHz / 975 mV | Ver tabla 2 |
| Energía GFX | PS 0x380700250 y TVM 0x380760800; la sonda solo lee salvo flag; hoy enciende el proxy | El KMD escribe en SGX+0xe80250, sin TVM | Direcciones distintas; dueño sin fijar |
| Pantalla | No la toca; BasicDisplay sobre el GOP | El adaptador unificado es dueño de la pantalla | Riesgo de perder la única imagen |

### 2. DVFS: ADT de este Mac frente a la tabla fija upstream

ADT: censo del 17-dic 22:10Z pasado por la selección del motor local (16 filas crudas → forma «11-row»). MHz principal/auxiliar; mV núcleo/SRAM.

| Estado | ADT MHz | ADT mV | Upstream MHz | Upstream mV | Diferencia de upstream |
|---|---|---|---|---|---|
| 0 | 0 / 0 | 125 / 780 | 0 / 0 | 125 / 815 | SRAM +35 |
| 1 | 338 / 338 | 635 / 780 | 338 / 338 | 615 / 815 | núcleo −20 |
| 2 | 618 / 618 | 640 / 780 | 618 / 618 | 675 / 815 | núcleo +35 |
| 3 | 796 / 796 | 675 / 780 | 796 / 796 | 725 / 815 | núcleo +50 |
| 4 | 928 / 928 | 720 / 780 | 924 / 832 | 765 / 815 | otra frecuencia, +45 |
| 5 | 1056 / 952 | 775 / 780 | 1056 / 952 | 795 / 815 | núcleo +20 |
| 6 | 1170 / 1053 | 820 / 820 | 1182 / 1064 | 855 / 855 | +12 MHz, +35 mV |
| 7 | 1278 / 1152 | 860 / 860 | 1312 / 1182 | 915 / 915 | +34 MHz, +55 mV |
| 8 | 1338 / 1204 | 890 / 890 | 1398 / 1260 | 945 / 945 | +60 MHz, +55 mV |
| 9 | 1470 / 1326 | 965 / 965 | 1470 / 1320 | 975 / 975 | +10 mV |
| 10 | 1578 / 1578 | 1040 / 1040 | no existe | no existe | falta el estado máximo |

### 3. Contrato objetivo J773g, versión 2.0 (propuesta)

| Elemento | Valor | Regla |
|---|---|---|
| Marcador aura→Mu | `/chosen/aura,windows-gpu-j773g-v2` = 1 | v1 y v2 nunca a la vez; sin marcador no hay GPU0. Para arranque autónomo, una clave de winboot `gpu-device` (off o v2), como `display-device` |
| Dispositivo | `\_SB.GPU0`, `_HID` nuevo (propuesta `AURA8133`), sin `_CID`, `_UID 0`, `_CCA 1`, `_STA 0xF`; SSDT `J773GGPU` rev 2 | Nunca `AURA8132` ni `AURAAGX0` como _HID o _CID |
| _CRS 0 | SGX: base de sgx reg[0]; longitud min(reg, base ASC − base SGX, 32 MiB) = 0x2000000; NonCacheable | Del ADT; el KMD mapea esta longitud |
| _CRS 1 | GFX-ASC reg[0]: 0x302600000 / 0x88000; NonCacheable | Del ADT |
| _CRS 2-8 | handoff 0x4000, gpu-region 0x4000, shared-region 0x40000, shared-l2 0x4000, TEXT 0x64000, DATA 0xd0000, DATA_RO 0x8000; Cacheable | Reglas actuales de Mu sin cambios |
| Pantalla, PMGR, IRQ | Nada en _CRS | IRQ en v2.1, con alias en aura, fila ALI2 y AicHal a la vez |
| _DSD nuevo | `aura,gpu-contract` = 0x00020000 | Mayor exacto, menor mínimo; ausente = rechazo |
| _DSD nuevo | `aura,gfx-power-owner` = 0 nadie, 1 hipervisor, 2 KMD | El KMD falla en POWER si el estado lo contradice |
| _DSD existente | `aura,gpu-chip` 0x8132, `aura,gpu-board` 0x2a, `aura,gpu-fw-layout` 0x26B123, `aura,pmgr-ps-gfx-hi/lo`, `aura,tvm-gfx-hi/lo` | PS verificada contra `/arm-io/pmgr` (dispositivo GFX), `gfx-tvm` = 1, TVM dentro de un reg del pmgr |
| _DSD existente | `apple,perf-state-count` 16, `-table-count` 1, `apple,gpu-num-perf-states` 15, `apple,perf-hz/mv/sram-hz/sram-mv-00..15` | Filas crudas del ADT; la selección la hace el KMD |
| _DSD existente | `apple,gpu-pwr-sample-period-aic-clks` 200000, `apple,gpu-power-sample-period` 8, CLPC 248 / 16 / 134217 / 33554, `apple,coredump-copy-buffer` 0x8000, `apple,timebase-frequency` 24000000 | Leídos del ADT en cada arranque (valores de hoy) |
| _DSD alias | `aura,chip-id`, `aura,board-id`, `aura,single-asc` = 1, `aura,oas-bits` = 42 | Opcional, para converger con el lector upstream |
| Perfil | 12 | Deducido de HID + _DSD; el registro solo contrasta |
| Modos | 'G16B' (sonda) hoy; 'G16R' (solo render) después, mismo HID, INF propio | Clase Display y valor POST global mientras no se pruebe otra cosa |
| Rechazo en el KMD | HID, versión, 9 memorias y 0 interrupciones, tamaños y atributos, chip/placa/firmware, forma DVFS, perfil | Todo antes de consumir el armado y de cualquier acceso; el registro de resultado guarda la versión vista |

### 4. Archivos a cambiar (no he escrito ninguno)

| Árbol | Archivo | Cambio |
|---|---|---|
| mu | Silicon/Apple/AppleSiliconPkg/Drivers/AcpiPlatformDxe/AuraJ773gGpuDevice.h | HID y marcador v2, constante de versión, motivos de retención nuevos, emisor con atributo de memoria |
| mu | …/AcpiPlatformDxe/AuraJ773gGpuDevice.c | Recorte de SGX, reservas Cacheable, verificación de PS/TVM con el ADT, propiedades nuevas, tabla rev 2 |
| mu | …/AcpiPlatformDxe/AuraJ773gRuntimeAcpi.c | Elección v1/v2 en la llamada (línea 517); fila ALI2 en v2.1 |
| mu | Tests/test_j773g_gpu_device.py | Casos v2 y rechazos |
| mu | Silicon/Apple/AppleSiliconPkg/Include/Drivers/J773gBootConfigCore.h, J773gChosenConfig.h, Tests/test_j773g_winboot.c y .py | Clave `gpu-device` (si se adopta) |
| mu | Platform/MacMini2024Pkg/GLASS-CONTRACT.md | Fila GPU0 (línea 313) |
| mu, al fusionar | …/AcpiPlatformDxe/AuraGenericGpuDevice.c, AcpiPlatform.c | El genérico se niega en placa 0x2a |
| Glass | drivers/AppleAgxWddm/core/agxw_profile.h, agxw_profile.c | Perfil 5 → 12, huecos sin asignar |
| Glass | drivers/AppleAgxWddm/km/AppleAgxWddmProfile.c | Regla del perfil (línea 69) y contraste con HID |
| Glass | drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c | Versión, tamaños desde _CRS, dueño de energía, registro de resultado |
| Glass | drivers/AppleAgxWddm/core/agxw_g16_boot.h, agxw_g16_boot.c | Tramo mínimo de SGX, dueño de energía |
| Glass | drivers/AppleAgxWddm/core/agxw_startmode.h, agxw_startmode.c, km/AppleAgxWddm.c, km/AppleAgxWddm.h | Reserva de 'G16R' y despacho |
| Glass | drivers/AppleAgxWddm/AppleAgxWddmJ773gProbe.inx | HID nuevo, perfil 12, DriverVer, DelReg de armados; después un INF de solo render aparte |
| Glass | integration/agx-wddm-g16g/README.md, FAILURE-MODEL.md, run.py, decode-g16-trace.py | Contrato y pruebas de admisión |
| Glass | targets/j773g/windows/MU-CONTRACT.md, profile.json, tests/check_profile.py, tools/j773g_winpe_steps.py, tools/package-drivers.sh, winpe/runtime/steps/gpu.cmd, winpe/runtime/j773g-winpe.cmd, INSTALL.md, README.md | HID, versión, textos desfasados, regla never_install |
| Glass, al fusionar | drivers/AppleAgxWddm/core/agxw_g15_boot.c, km/AppleAgxWddmUnified.c, AppleAgxWddm.inx | DVFS y energía desde el contrato si se usa ese motor; el HID de J773g fuera de la tabla unificada y del INF FULL |
| Glass, v2.1 | drivers/AppleAic/aic3_t8132.c y .h, drivers/AicHal/HalExtAppleInterruptController.c | Fila de la IRQ de GPU |
| aura (dependencia) | proxyclient/aura/j773g_probe_gpu.py, windows.py, hv/__init__.py; src/hv/windows/hv_aic_alias.c en v2.1 | Marcador v2, dueño de energía, alias |

### 5. Mezclas de Mu y paquete

| Mu publica | Paquete en el almacén | Resultado |
|---|---|---|
| v1 `AURA8132` | Sonda 0.1.900.0 | Lo de hoy: enlaza, admite, problema 43 |
| v1 `AURA8132` | Upstream 0.1.959.0 | Enlaza y falla cerrado por recuento; deja ICD Vulkan y RealTimeIsUniversal; riesgo de pantalla en negro |
| v1 `AURA8132` | Ambos | PnP elige upstream por fecha: caso anterior |
| Genérico upstream (`AURAAGX0`, _CID `AURA8132`) | Sonda 0.1.900.0 | Enlaza por _CID y la sonda rechaza en admisión |
| v2 (HID nuevo) | Sonda 0.1.900.0 o upstream | No enlaza |
| v1 o genérico | Paquete v2 | No enlaza |
| v2 | Paquete v2 | Enlaza; versión y forma comprobadas antes de cualquier acceso |
- HW: Regresión de la sonda con el contrato v2 (sin armar, luego etapas 3 y 6): confirmar que Windows traduce 9 memorias con SGX de 32 MiB, qué valor de Flags entrega para las reservas Cacheable (se espera 0x20) y que la traza coincide con las sesiones 1 y 2. Riesgo: pantalla en negro si falta DisableAutoAcpiPostDeivce (visto en h1) y, en la etapa 6, el cuelgue sin atribuir de ~20 s después (reinicio por WDT, posible pérdida de escrituras NTFS recientes). Recuperación: reiniciar con la puerta de GPU cerrada (perfil sin gpu); el vigilante vuelve al entorno base. Exige al usuario delante y su autorización; la etapa 6 sigue suspendida.
- HW: KMD como dueño de la energía GFX: la sonda nunca ha subido TVM/PS por sí misma en hardware (AgxwG16Flags bit 0) y no existe secuencia de apagado validada. Riesgo: espera agotada (ERR_POWER) o dominio encendido sin dueño hasta reiniciar; efecto desconocido al bajar PS/TVM con el ASC en estado dudoso. Recuperación: reinicio completo. Antes, repetir desde el proxy la lectura de PS/TVM para comparar.
- HW: Dirección de energía del motor upstream (SGX+0xe80250 = 0x300e80250): no se sabe si existe en T8132. No leerla ni escribirla desde Windows. Solo si se decide adoptar ese motor: una lectura desde el proxy con GFX ya encendido. Riesgo: SError o cuelgue del SoC. Recuperación: reinicio.
- HW: Dispositivo POST con un adaptador de solo render: comportamiento de dxgkrnl en J773g con clase System frente a Display, con y sin el valor global DisableAutoAcpiPostDeivce. Riesgo: pérdida de la única pantalla hasta reiniciar (el acceso remoto sigue vivo) o fallo de arranque del adaptador por ser POST y solo render. Recuperación: reiniciar con la puerta cerrada; no dejar la puerta abierta por defecto. Necesita al usuario mirando la pantalla.
- HW: Línea de interrupción del buzón del gfx-asc (994, la que tomaría upstream, frente a 996, la que nombra la cabecera local): solo se identifica observando las líneas AIC desde el hipervisor cuando el firmware envía su primer mensaje, es decir, después de RUN. Riesgo: el de RUN (ASC vivo con acceso DMA, sin vuelta atrás en caliente). Recuperación: reinicio. Depende del hito READY y de la autorización del usuario.
- HW: Arranque autónomo (sin proxy) con GPU0: hoy aura no escribe el marcador en esa ruta, así que la puerta por winboot y el dueño de energía solo pueden validarse instalando una Stage 2 autónoma. Riesgo: el de tocar la ESP interna y el arranque. Recuperación: volver al arranque por proxy o a macOS. Requiere autorización expresa del usuario.


# RESULTADO: CUELGUE DEL 16-DIC (sesión 2) (workflow wf_6616dc28-34f, leído 18-dic 00:50Z; sin verificador todavía)

El «cuelgue duro» de la sesión 2 no está demostrado como cuelgue del SoC y, con la evidencia actual, no es atribuible a las escrituras AXI2AF. No he tocado el Mac ni Windows.

El registro completo llega más lejos que el extracto que analizó gpu-05 (que acababa en HV 224,17 s). Hay grupos de estado completos hasta 231,17 s (22:49:22,1Z), sin excepciones ni tormenta de IRQ. En ese mismo segundo el kernel del portátil registra la desconexión USB del portador y su reenumeración inmediata. El lanzador reabre el puerto en 0,8 s y solo recibe 23 bytes: la cola, con suma válida, de una trama del proxy que lleva un puntero. Después hay silencio, seis «unanswered» y reinicio por WDT a las 22:52:01Z, exactamente 178 s tras el último cebado.

Esa firma se repite en otros cuatro finales con GFX apagado y cero escrituras de GPU: 16-dic 11:05Z y 17-dic 05:01Z, 15:53Z y 16:34Z. Las cinco colas comparten la misma cabecera oculta (comprobado con el checksum) y les faltan justo bytes de control de terminal (0x15, 0x13, 0x11). Lectura inferida: tras un rebote del enlace USB el hipervisor entra en el proxy, el portátil pierde la cabecera de la trama, nadie atiende el intercambio y el WDT reinicia el Mac.

Tasa base sin GPU (39,1 h desde que existe el relink):
- **Finales de este tipo:** 4, es decir 0,10/h (IC95 0,03–0,26).
- **Rebotes USB:** 19, es decir 0,48/h; 5 de 19 acabaron en WDT.
- **Azar en 25 s:** 0,07 % (0,33 % para cualquier rebote).
- **Azar en 30 min:** 5,0 % (IC95 1,4–12 %).
- **Azar en los 21,8 min de GFX encendido acumulados:** 3,6 %.

La coincidencia temporal es poco probable pero no concluyente con un solo caso. En esas 39 h no hay ningún cuelgue sin rebote USB.

No sabemos el valor previo de 0x301000104/0x108 (la sonda no lo guarda), qué trama exacta envió el hipervisor, ni si el estado de la GPU puede provocar el rebote.

Orden que propongo:
1. Sin GPU: instrumentar el relink del lanzador (volcado hexadecimal y sondeo NOP tras cada rebote) y cambiar el cable. Eso elimina la tasa base.
2. B0 en laboratorio, sin Windows: encender GFX como en la sesión 0b y leer con guarda los dos registros AXI2AF. Si el bit 0 ya estaba a uno, la hipótesis AXI cae sin más riesgo.
3. Después A (30 min), D4, D6 y solo entonces C. Nada de las etapas 7 y 8 antes.

La variante diagnóstica aplica limpia y compila. Hace las mismas lecturas de identidad con cero escrituras. En el simulador el original da 111/111 y la variante termina con estado 0 en los cortes 1, 2, 3, 4 y 6.

## Hallazgos
- [confirmado] **La sesión 2 terminó tras una reenumeración USB; el SoC no estaba colgado a los 224 s** — El hipervisor siguió imprimiendo grupos completos hasta HV 231,173 s (22:49:22,1Z). En ese segundo el portador se desconectó del USB y se reenumeró en menos de 1 s, lo que exige que aura siguiera atendiendo el USB. El lanzador reabrió el puerto en 0,8 s, recibió una cola de 23 bytes y nada más. El WDT reinició el Mac a las 22:52:01Z, 178 s después del último cebado (22:49:03,1Z). La bitácora dice lo contrario («Sin reenganche USB antes del cuelgue: es un cuelgue duro del SoC»).
  - Evidencia: /home/deck/dualbootm4-logs/directo/20261216T224524Z-usb4-m6/boot_windows.stdout.log:2466-2479 (último grupo 231.173043, «[relink] link to the carrier lost», «port reopened after 0.8 s (#1, exchange depth 0)», fragmento binario) y :2480-2518; boot/console.log:2273 y cola binaria; vigil.jsonl (fed n=6 22:49:03Z, unanswered x6); journalctl -k --utc del portátil: «usb 1-5: USB disconnect, device number 52» y «Product: aura uartproxy 1.0.0b19» a las 22:49:22Z, desconexión a las 22:52:01Z y vuelta del residente a las 22:52:09Z; /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/HALLAZGOS.md:1141-1143
  - Recomendación: Corregir la bitácora y el REGISTRO: el suceso es «rebote USB + silencio del proxy + WDT», no un cuelgue duro del SoC. Reordenar las hipótesis de gpu-05: su n.º 2 (HV, consola, transporte) pasa a ser la primera.
- [confirmado] **La misma firma aparece en cuatro finales sin GPU** — Cinco sesiones acaban igual: rebote USB, reapertura en 0,8–0,9 s, «outside any exchange», fragmento binario, 6–7 «unanswered» y WDT. Cuatro de ellas tenían GFX apagado en el traspaso (PS 0x0F002300, TVM 0), cero escrituras de GPU y ningún encendido. Las cinco colas son de la misma trama: el estado del checksum antes de la cola es 0xfad4476d en las dos completas, y con ese estado se predicen las sumas de las otras tres. A cada una le falta exactamente un byte de control (0x15, 0x13, 0x11).
  - Evidencia: Sesiones 20261216T101158Z (rebote 11:05:33Z), 20261216T224524Z (22:49:22Z, la de GPU), 20261217T015135Z (05:01:54Z), 20261217T094918Z (15:53:33Z) y 20261217T155731Z (16:34:00Z) bajo /home/deck/dualbootm4-logs/directo/<sesión>-usb4-m6/boot_windows.stdout.log(.gz) y boot/gpu-census.json; journalctl -k del portátil (19 reenumeraciones portador→portador); cálculo con /tmp/claude-1000/s/364554157834/scratchpad/wf3/cuelgue-s2/start_t.py, start_u.py y bf5.c: sumas previstas 15 14 1d 9e (vistas 14 1d 9e), 0f 85 13 60 (vistas 0f 85 60) y 9c 11 ae 6d (vistas 9c ae 6d)
  - Recomendación: Tratar los cinco como una sola clase de fallo. Los de 17-dic 15:53Z y 16:34Z no constan como cuelgues en la bitácora: añadirlos.
- [inferido] **Mecanismo probable: desincronización del proxy tras el rebote, no fallo de hardware** — Tras reenumerar, el hipervisor entra en uartproxy_run (envía una trama de arranque de intercambio y retiene todas las vCPU con su propio watchdog suspendido). El portátil pierde la cabecera de esa trama, así que nunca inicia el intercambio. El START solo se repite si la lectura falla por caída del enlace, no si se pierde en el portátil. Los «!» posteriores se descartan como basura y el WDT del Mac, que solo ceba el portátil, vence a los 178 s. Los bytes ausentes (0x15, 0x13, 0x11) indican que el tty del portátil procesó la trama en modo cocinado, justo tras la reapertura. El 16-dic 09:03Z ya se vio un START HV/USER_INTERRUPT íntegro justo después de un rebote.
  - Evidencia: /home/deck/dualbootm4-tareas/t06/relink/aura/src/uartproxy.c:246-300 (relink y su límite), :302-333 (envío único del START), :366-381 (bucle de sincronía que descarta bytes); src/hv/windows/hv.c:3672-3680 (cualquier byte entrante provoca «User interrupt»); src/hv/windows/hv_exc.c:1016,1058-1059 (rendezvous, hv_wdt_suspend, uartproxy_run); /home/deck/dualbootm4-tareas/t06/usb4/proxyclient-m7e/aura/proxy.py:270-320,401-410; /home/deck/dualbootm4-kit/.venv/lib/python3.14/site-packages/serial/serialposix.py:322-344 (open, modo raw y vaciado); /home/deck/dualbootm4-logs/directo/20261216T090106Z-usb4-m6/boot_windows.stdout.log* líneas 1252-1266
  - Recomendación: En el lanzador: tras un relink fuera de intercambio, volcar en hexadecimal lo recibido y, si no llega salida del HV en unos segundos, enviar REQ_NOP. Si responde, el HV está aparcado y se puede atender como pausa en vez de esperar al WDT. A medio plazo, que el portador repita el START al recibir un NOP.
- [confirmado] **Tasa base de finales anómalos sin GPU** — De 93 arranques (53,4 h) hasta el 18-dic 00:16Z, 53 terminaron por petición, 33 «sin motivo», 2 por bugcheck y 5 no llegaron a arrancar. En la era con relink (39,7 h, 39,1 h sin las tres sesiones de GPU) hubo 4 finales por WDT tras rebote sin GPU: 0,102/h (IC95 0,028–0,262), uno cada 9,8 h. Rebotes USB: 19 (0,478/h, IC95 0,288–0,747); 5 de 19 fatales (26 %, IC95 9–51 %). Probabilidad de azar: 0,071 % en 25 s (IC 0,019–0,18 %) y 5,0 % en 30 min (IC 1,4–12,3 %). Contando todo final por enlace o cuelgue del registro entero (14 en 52,8 h): 0,265/h, 0,18 % en 25 s y 12,4 % en 30 min. Cuelgues sin rebote USB en la era relink: 0 (cota superior 0,094/h).
  - Evidencia: /home/deck/dualbootm4-logs/directo/windows-siempre.log (93 líneas «fin del arranque»); m6.log y vigil.jsonl de cada sesión; anotaciones del propio registro para SIGINT manuales y para las caídas de 04:09Z/05:31Z (línea 117); cálculo con /tmp/claude-1000/s/364554157834/scratchpad/wf3/cuelgue-s2/sesiones.py, kusb.py y tasas.py (Poisson exacto)
  - Recomendación: Usar 0,10/h como tasa base del suceso fatal y 0,48/h como tasa de rebotes. La clasificación de los «sin motivo» es manual a partir de la cola de cada log; revisarla si se añaden sesiones.
- [inferido] **El final de la sesión 2 no es atribuible a las escrituras AXI con un solo caso** — El rebote llegó 59 s después de encender GFX y unos 25–35 s después de la sonda. Bajo la tasa base, un final fatal en 35 s tiene probabilidad 0,10 %, cualquier rebote en 35 s 0,46 %, y un final fatal en los 21,8 min acumulados con GFX encendido (sesiones 1, 2 y A) 3,6 %. Es poco probable pero no descartable. En contra de la hipótesis AXI: la firma es la de los cuatro casos sin GPU, el SoC respondió al USB después de las escrituras y no se conoce un mecanismo por el que dos bits de habilitación tiren el enlace USB. Las sesiones 1 y A (522 s y 726 s con GFX encendido, sin escrituras AXI) no tuvieron rebote.
  - Evidencia: Salida de tasas.py; /home/deck/dualbootm4-tareas/t06/gpu-sesion2-armar.txt (armado 22:48:46Z, espera de 10 s); vigil.jsonl de las sesiones 20261216T223331Z, 20261216T224524Z y 20261216T231729Z; lista de rebotes del kernel (ninguno en las sesiones 1 y A)
  - Recomendación: No dar por culpable ni por inocente a AXI2AF. Decidir con B0 (valor previo de los bits) y con la firma: un final sin reenumeración USB sería una clase nueva y sí atribuible.
- [confirmado] **El valor previo de GFXCAXI2AF nunca se registró** — La etapa IDENTITY lee ASC+0x44, hace lectura y escritura OR 1 en SGX+0x1000104 y SGX+0x1000108 (PA 0x301000104 y 0x301000108), barrera, y luego lee versión, counts, máscara, pstate y otra vez ASC+0x44. Escribe antes de validar la identidad y no restaura. La traza no guarda las palabras leídas, así que no se sabe si el bit 0 ya estaba a uno; en ese caso las escrituras de la sesión 2 no habrían cambiado nada.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1892-1924; core/agxw_agx3_generated_g16g_26b123.h:158-159; /home/deck/dualbootm4-tareas/t06/gpu-sesion2-armar.txt (la traza no tiene campos AXI)
  - Recomendación: Leer ambos registros desde el proxy con guarda de excepción (B0) antes de cualquier otra prueba con escrituras.
- [confirmado] **La variante diagnóstica lee la identidad igual y solo cambia dos cosas** — El diff aplica limpio sobre el fichero local, que es idéntico a la copia de Codex. Cambio 1: stage_admit rechaza Flags distintos de 0, StopAfter 0 y StopAfter mayor que 6 con ERR_ARGUMENT y detalle 2, el mismo detalle que el error de base de tiempos. Cambio 2: cada RMW pasa a ser una lectura descartada; orden, barrera y validaciones quedan igual (10 lecturas y 0 escrituras MMIO en los cortes 4–6, frente a 10 y 2). Compilado aquí con -Wall -Wextra -Werror: el original da 111/111 en el simulador; la variante devuelve estado 0 en los cortes 1, 2, 3, 4 y 6 y rechaza los otros 106 casos en ADMIT. El simulador marca el corte 4 solo porque espera dos escrituras. En hardware, el proxy ya leyó esa identidad cuatro veces sin escribir AXI; desde Windows sin escrituras no se ha hecho nunca.
  - Evidencia: /home/deck/dualbootm4-tareas/codex/gpu-05/pruebas/diagnostico.diff; sha256 78a7b4b6… igual en Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c y en codex/gpu-05/glass/…; compilación y ejecución de Glass/integration/agx-wddm-g16g/sim.c contra ambas copias en el scratchpad (ya borradas); boot/gpu-power.json de la sesión 20261216T224524Z (powered_probe.writes = 0, writes = TVM y PS) y /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/gpu-power.json
  - Recomendación: Antes de usarla: guardar en la traza las dos palabras AXI leídas, dar al rechazo un detalle propio y distinguir el binario por huella, porque versión e INF son iguales.
- [confirmado] **El análisis de gpu-05 partió de un extracto incompleto** — sesion2-final-hv.txt acaba en la línea g0 de 224,172385 s y por eso gpu-05 concluyó que el HV calló a mitad de un grupo. El registro completo tiene 7 s más de grupos íntegros y las líneas de relink. En esos 7 s Windows estaba más activo (73.000–131.000 salidas por segundo frente a unas 55.000), con refl y hold a 0 y como mucho 24 IRQ por segundo.
  - Evidencia: /home/deck/dualbootm4-tareas/codex/gpu-05/sesion2-final-hv.txt:1321 frente a /home/deck/dualbootm4-logs/directo/20261216T224524Z-usb4-m6/boot_windows.stdout.log:2396-2479; /home/deck/dualbootm4-tareas/codex/gpu-05/INFORME-gpu-05.md:62-68
  - Recomendación: Si se vuelve a encargar un análisis, pasar el log completo y la salida del kernel del portátil para la misma ventana.
- [desconocido] **No he identificado la cabecera de la trama** — La cola tiene forma de START (tres ceros, puntero por CPU del estilo 0x100…b8c0, ocho ceros y suma), pero el estado del checksum no cuadra con la cabecera estándar FF 55 AA 04, estado 0 y ningún par razón/código pequeño (ni HV/USER_INTERRUPT ni SError), ni con una respuesta de proxy o un evento. O el binario del portador difiere de la fuente local o es otra trama.
  - Evidencia: Búsquedas con start_inv.py, start_s.py, start_p.py, start_e.py y bf.c, bf4.c en /tmp/claude-1000/s/364554157834/scratchpad/wf3/cuelgue-s2/ contra /home/deck/dualbootm4-tareas/t06/relink/aura/src/uartproxy.c:36-50 y uartproxy.h:37-42
  - Recomendación: Lo resuelve el volcado hexadecimal del lanzador en el siguiente rebote, sin tocar el Mac.
- [desconocido] **Origen del rebote USB sin verificar** — Los 19 rebotes son desconexión limpia y reenumeración inmediata, sin errores -71. Ocho ocurrieron el 16-dic con el usuario fuera de casa. La memoria del proyecto lo atribuye al cable USB-C con falso contacto; no lo he comprobado y no puedo descartar un origen en el Mac o en el puerto del portátil. Tampoco se sabe si el estado de la GPU puede influir.
  - Evidencia: journalctl -k --utc del portátil desde el 16-dic 08:00Z (139 desconexiones en el puerto del proxy, 19 portador→portador, un solo -71 a las 08:03:01Z, antes del relink)
  - Recomendación: Cambiar el cable y medir la tasa de rebotes 24 h; si no baja de 0,48/h, buscar la causa en otro sitio.
- [confirmado] **Hay un __pycache__ reciente dentro del repositorio Glass** — Existe /home/deck/dualbootm4-build/work/DualBootM4/Glass/integration/agx-wddm-g16g/__pycache__ con fecha 17-dic 19:28 (hora local). No lo he creado en esta ejecución: he ejecutado Python con -I y he compilado solo copias en el scratchpad. No sé quién lo generó.
  - Evidencia: ls -la de ese directorio durante esta ejecución
  - Recomendación: Que el orquestador decida si hay que retirarlo; choca con la regla de solo lectura sobre el repo.

## Pendiente en hardware
- Autorización: la bitácora solo recoge permiso del usuario para la sesión 1 y la GPU quedó «al final» el 17-dic. Todo lo que sigue necesita su visto bueno expreso.
- Cambiar el cable USB-C del proxy (persona presente, con Windows apagado). Riesgo: ninguno para el equipo; en caliente cortaría la sesión. Recuperación: el vigilante relanza.
- R0: desplegar en el lanzador del portátil el volcado hexadecimal y el sondeo NOP tras cada relink. No toca el Mac ni Windows, pero hay que reiniciar el vigilante una vez con reinicio limpio de Windows. Riesgo: un error del lanzador nuevo corta la sesión, igual que hoy un rebote fatal. Recuperación: copia del lanzador anterior y pruebas con los fakes antes de activarlo.
- B0-lab: con Windows parado, encender GFX desde el proxy como en la sesión 0b, leer con guarda 0x301000104 y 0x301000108, restaurar PS y TVM como entonces y reiniciar. Riesgo: una lectura sin respuesta puede dar SError en el proxy y acabar en WDT; no hay riesgo NTFS porque Windows no corre. Recuperación: reinicio y censo/época limpios en el arranque siguiente.
- B2-lab (solo si el bit 0 estaba a 0): con Windows parado, escribir OR 1 en ambos registros y mantener 30 min cebando el WDT y sondeando el proxy. Riesgo: cuelgue del Mac sin vuelta atrás en caliente; no hay inversa validada, así que se termina siempre por reinicio. Sin riesgo NTFS. Recuperación: reinicio completo y admisión fría limpia antes de seguir.
- A completo (StopAfter 3, KEEP, 30 min con Windows). Riesgo: 5 % de rebote fatal de base en 30 min mientras R0 no lo haga recuperable; un WDT puede dejar a ceros lo escrito en NTFS en los ~10 min previos (visto el 16-dic). Mitigación: Windows inactivo, copias fuera del equipo, volcado de caché antes. Recuperación: arranque automático, revisar ficheros y env de audio sin GPU.
- D4 y D6 (variante sin escrituras, 30 min cada una, arranques distintos). Riesgo: como A, más compilar, firmar e instalar un binario diagnóstico con la misma versión que la sonda; verificar su huella y retirarlo después. Recuperación: reinstalar la 0.1.900.0 del almacén.
- C (SYS original, StopAfter 4), solo si B2-lab pasó. Riesgo: el de la sesión 2, es decir WDT y pérdida NTFS reciente, sin inversa. Recuperación: reinicio; no pasar a las etapas 5–8 en el mismo arranque.
- Comprobar en Windows si hay ficheros a ceros escritos poco antes de los cinco WDT (16-dic 11:07Z y 22:52Z; 17-dic 05:04Z, ~15:56Z y ~16:37Z).

### Cronología de las sesiones de GPU (16-dic, horas Z)

| Sesión | Cuándo | GFX encendido por | Lecturas | Escrituras | Cómo acabó |
|---|---|---|---|---|---|
| 0 (censo) | 10:15, arranque 14 | Nadie (apagado) | Proxy: PS 0x380700250, TVM 0x380760800, TEXT gfx-asc en DRAM | Ninguna | La sesión cayó 50 min después por rebote USB + WDT (11:05:33) |
| 0b | 11:12:06, arranque 15 | Proxy, menos de 1 s dentro de una pausa | Proxy: versión, counts, máscara, pstate, ASC+0x44 | Proxy: TVM=1, PS=0x0F00200F; restaura PS=0x0F0020F0 y TVM=0 | Siguió 5,5 h y superó 5 rebotes USB hasta el tope de sesión |
| 0c (época) | En cada arranque desde 22:36 | — | DRAM: handoff, TTBAT, L2, raíz | Ninguna | Admisión fría limpia en todas |
| 1 | 22:36:30–22:45:12 (522 s) | Proxy (KEEP) | Proxy: identidad. KMD hacia 22:37:00, StopAfter 3: PS, TVM, hash de TEXT | Proxy: TVM y PS. KMD: 0 | Reinicio pedido; sin rebote |
| 2 | Encendido 22:48:23; sonda 22:48:47–57, StopAfter 6 | Proxy (KEEP) | Proxy: identidad. KMD: ASC+0x44 dos veces, AXI +0x104 y +0x108, versión, counts, máscara, pstate, DRAM de admisión | Proxy: TVM y PS. KMD: OR 1 en 0x301000104 y 0x301000108 (valor previo sin registrar); GRAPH solo en RAM privada | Último cebado 22:49:03; HV imprime hasta 22:49:22,1; rebote USB 22:49:22; WDT 22:52:01 |
| A | 23:20:28–23:32:34 (726 s) | Proxy (KEEP) | Como la 1 (sonda 23:20:55) | Como la 1 | Cortado a los 12 min por reinicio pedido; sin rebote |

### Finales de los 93 arranques (53,4 h, hasta 18-dic 00:16Z)

| Clase | n | Horas de sesión |
|---|---:|---:|
| Pedido: SYSTEM_RESET | 52 | 21,87 |
| Pedido: apagado | 1 | 0,27 |
| Sin motivo: WDT tras rebote USB (una es la sesión 2) | 5 | 11,11 |
| Sin motivo: enlace USB caído, portador sin relink | 7 | 3,54 |
| Sin motivo: excepción reenviada o perfil de prueba que no arranca | 7 | 0,34 |
| Sin motivo: SIGINT manual anotado | 5 | 1,62 |
| Sin motivo: fallo del lanzador o del perfil en el portátil (2 con WDT sin cebar) | 4 | 1,68 |
| Sin motivo: tope de sesión (rc=124) | 2 | 11,13 |
| Sin motivo: aborto externo del invitado (driver de audio) | 2 | 0,69 |
| Sin motivo: interrupción suelta tras rebote (ya corregido) | 1 | 0,03 |
| Bugcheck 0x109 del invitado | 2 | 1,04 |
| PARO antes de Windows | 5 | 0,09 |

### Tasas y probabilidad de coincidencia por azar

| Suceso | n / horas | Tasa por hora (IC95) | En 25 s | En 30 min |
|---|---|---|---:|---:|
| WDT tras rebote, sin GPU, era relink | 4 / 39,14 | 0,102 (0,028–0,262) | 0,071 % | 5,0 % (1,4–12,3) |
| WDT tras rebote, con la sesión 2 | 5 / 39,71 | 0,126 (0,041–0,294) | 0,087 % | 6,1 % |
| Cualquier rebote USB (kernel) | 19 / 39,71 | 0,478 (0,288–0,747) | 0,33 % | 21,3 % |
| Todo final por enlace o cuelgue sin GPU, registro entero | 14 / 52,84 | 0,265 (0,145–0,445) | 0,18 % | 12,4 % (7,0–19,9) |
| Cuelgue sin rebote USB, era relink | 0 / 39,14 | 0 (≤0,094) | ≤0,065 % | ≤4,6 % |

### Plan de experimentos (nada ejecutado)

| Orden | Experimento | Hipótesis | La refutaría | Duración | Riesgo | Recuperación | Repeticiones |
|---|---|---|---|---|---|---|---|
| 1 | R0: cable nuevo + lanzador con volcado hex y sondeo NOP tras relink, sin GPU | Tras un rebote «fatal» el HV sigue vivo, aparcado en el proxy | No responde al NOP: HV o SoC parado de verdad | Pasivo, 24 h (≈11 rebotes, ≈2,4 fatales; 91 % de ver al menos uno) | Ninguno añadido | Lanzador anterior | 3 rebotes de tipo fatal explicados |
| 1b | Rebotes simulados (desconexión/conexión USB desde el portátil) ×20, Windows en reposo | El rebote simulado reproduce el final fatal | 0 de 20 (esperado ≥1 con 99,8 % si p=0,26) | 1 h | WDT con pérdida NTFS reciente si R0 no recupera | Arranque automático | 20 |
| 2 | B0-lab: sin Windows, GFX desde el proxy, leer 0x301000104/0x108 con guarda | El bit 0 estaba a 0 antes de la sonda | Bit 0 ya a 1 en ambos: las escrituras no cambiaron nada y AXI queda descartado | 5–10 min | SError en el proxy y WDT; sin riesgo NTFS | Reinicio | 1 (2 si difieren) |
| 3 | B2-lab: sin Windows, OR 1 en ambos, 30 min con sondeo | Las escrituras por sí solas cuelgan el SoC o tiran el USB | 30 min vivo y sin rebote | 35 min | Cuelgue sin inversa; sin riesgo NTFS | Reinicio completo | 1 para un efecto determinista; 5 limpias excluyen p≥0,5 |
| 4 | A: StopAfter 3 + KEEP 30 min con Windows | GFX encendido sin dueño no añade finales | Final sin reenumeración USB, o 2 o más rebotes en 30 min (azar 2,4 %) | 40 min | 5 % de rebote fatal de base; pérdida NTFS reciente | Arranque automático, env sin GPU | 1 (ya hay 522 s y 726 s limpios) |
| 5 | D4 y luego D6: variante sin escrituras, 30 min cada una | Lecturas, admisión y GRAPH desde Windows son inocuos | Final con firma nueva | 2 × 40 min | Como A, más binario diagnóstico | Reinstalar la sonda 0.1.900.0 | 1 cada una |
| 6 | C: SYS original, StopAfter 4, 120 s y luego 30 min | Las escrituras AXI desde Windows provocan el final | Ver abajo | 40 min | El de la sesión 2: WDT y NTFS, sin inversa | Reinicio; no seguir a 5–8 | Ver abajo |

Repeticiones para separar el efecto de la tasa base en C o B2:
- **Confirmar:** basta una repetición que caiga en menos de 2 min (azar 0,34 % para un final fatal, 1,6 % para cualquier rebote).
- **Excluir al 95 %** un efecto de probabilidad p por ensayo: p≥0,9 con 2 ensayos limpios, p≥0,5 con 5, p≥0,26 con 10, p≥0,1 con 29.
- **Sin discriminar por firma**, distinguir una tasa doble en ventanas de 30 min pediría más de 100 h. Por eso R0 va primero.


# RESULTADO: REVISIÓN DEL CÓDIGO DE LA SONDA G16 (workflow wf_6616dc28-34f, leído 18-dic 00:50Z; sin verificador todavía)

Sí: la sonda G16 tiene defectos reales de ciclo de vida, límites de espera y evidencia. Ninguno explica por sí solo el cuelgue posterior a la sesión 2. La sonda y su arnés solo existen en el árbol local (no están en origin/unified-windows).

Los que más pesan:
1. El bucle de recepción del buzón no tiene plazo: con el ASC en marcha (etapas 9 o posteriores, nunca ejecutadas aquí) StartDevice puede no volver.
2. IDENTITY escribe GFXCAXI2AF antes de validar la identidad y antes de la admisión fría, y la traza no guarda el valor previo.
3. La evidencia se escribe solo al final y se pisa: un cuelgue dentro de StartDevice deja «armado ausente, Outcome sin armar y la traza válida de otra sesión».
4. AgxwG16StopAfter = 0 significa arranque completo (RUN), los Flags no se filtran y un valor inválido gasta el armado y el marcador sin tocar hardware.
5. Un corte en BOOTSTRAP no se puede deshacer aunque el ASC no haya arrancado.
6. Toda salida armada deja sin dueño 40 KiB de pool, 9 mapeos (65 MiB de direcciones) y, desde GRAPH, 2,7 MiB contiguos; ocurre como mucho una vez por arranque.

Lo que está bien: sin armar no se toca nada; el armado se borra y se vuelca antes del primer acceso MMIO; IRQL comprobado; el resto de esperas tiene plazo; dos StartDevice solapados no pueden ejecutar ambos.

Pruebas existentes, ejecutadas aquí sin tocar el repositorio:
- simulación 111/111 con ASan y UBSan;
- identidad de firmware PASS;
- decodificador igual al C (77 campos, 648 B);
- lado C del oráculo: base codificada y 47/47 mutaciones rechazadas (sin rustc ni red no hay comparación con Rust);
- agxw-startmode 86 comprobaciones; kernel-safety 145 fuentes.

No cubren las rutas anteriores: no hay ninguna prueba de host del lado KMD ni casos de corte en 7 o más, recarga, buzón atascado o valores de registro.

Para confirmarlo compilé el .c del KMD sin modificar contra un entorno WDK simulado (demuestra el flujo del código, no el comportamiento de Windows) y añadí casos al simulador. Todo está en /tmp/claude-1000/s/364554157834/scratchpad/wf3/g16-ciclo-vida/ (src/km_harness.c, src/kmshim/kmshim.h, src/extra.c, out/km_harness.log, out/extra.log, out/sim.log); es un directorio temporal de 92 KiB.

Efecto lateral que debo declarar: una de mis pruebas (división por cero) acabó en SIGFPE y SteamOS guardó un volcado de 432 KiB en /var/lib/systemd/coredump/ (físicamente en /home, por /home/.steamos/offload) y un minidump de 26 KiB en /var/lib/steamos-log-submitter/pending/minidump/. No son míos de permisos (root y steamos-log-submitter) y no puedo borrarlos; steamos-log-submitter.service está deshabilitado. En esa carpeta hay otros cuatro minidumps de hoy que no son de esta tarea.

## Hallazgos
- [confirmado] **El bucle de recepción del buzón no tiene plazo: StartDevice puede no volver (etapas 9 o posteriores)** — pump() procesa mensajes mientras quede alguno y rellena la cola tras cada uno; no consulta el reloj ni cuenta iteraciones. Si I2A_CONTROL no llega a marcar EMPTY (registro atascado o que lee 0), o el firmware envía sin pausa mensajes que el motor tolera, agxw_g16_boot_run no vuelve. Escenario: armado con StopAfter de 9 o más y ASC en marcha; el hilo PnP queda dentro de StartDevice con el armado ya consumido y sin Outcome ni Trace, y los plazos de 10 s, 5 s y 2 s de las etapas nunca se evalúan. Que el hardware llegue a ese estado no está medido.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1282-1392 (while en 1285, rx_fill en 1389) y 1230-1241. /home/deck/dualbootm4-build/work/DualBootM4/Glass/integration/agx-wddm-g16g/FAILURE-MODEL.md:125 afirma que toda espera está acotada. Ejecutado: /tmp/claude-1000/s/364554157834/scratchpad/wf3/g16-ciclo-vida/out/extra.log, casos «I2A_CONTROL nunca EMPTY» y «charla RING_SERVICE continua»: «NO VUELVE: 60 s simulados dentro de pump(); etapa 9» (plazo de esa etapa: 10 s). sim.c solo tiene un caso de buzón (fifo-full, de envío). El motor G15 del que se adaptó tiene el mismo patrón (core/agxw_g15_boot.c:940-946).
  - Recomendación: Tope de mensajes por llamada (por ejemplo 64) y comprobación del plazo dentro del bucle, devolviendo ERR_TIMEOUT. Prueba: añadir a sim.c los dos fallos de src/extra.c (estado I2A que nunca marca EMPTY; firmware que reencola un mensaje tolerado en cada lectura) y exigir ERR_TIMEOUT en RTKIT dentro del plazo.
- [confirmado] **IDENTITY escribe GFXCAXI2AF antes de validar nada y antes de la admisión fría; no guarda el valor previo** — Con StopAfter de 4 o más, las dos escrituras (OR 1 en SGX+0x1000104 y SGX+0x1000108) se hacen antes de comprobar identidad, máscara de núcleos y pstate, y una etapa antes de admit_cold. Escenario: carga sobre un equipo cuya época UAT quedó escrita (corte en BOOTSTRAP sin que la DRAM se limpie); la sonda escribe AXI2AF y después rechaza con BUSY. Además la traza no tiene ningún campo para los dos valores leídos: una carga con los bits ya a 1 produce una traza idéntica a la primera, así que desde Windows no se puede saber si la sesión 2 cambió algo.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1899-1903 frente a 1913-1919; orden de etapas en 2228-2231. Ejecutado con el motor (out/extra.log): recarga tras corte en 7 da «status -12 stage 5 detail 0x100» con «escrituras SGX +2»; dos cargas con corte en 4 dan «trazas IDENTICAS». Ejecutado con el .c del KMD sin modificar (out/km_harness.log): «escritura MMIO 0x301000104 <- 0x1», «0x301000108 <- 0x1» y después result=-12 en etapa 5. En este Mac el proxy leyó la identidad completa sin tocar AXI2AF: /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/gpu-power.json (powered_probe.writes = 0, identity.version 0xa021100). El decodificador no tiene ningún campo AXI (77 campos).
  - Recomendación: Guardar los dos valores leídos en reserved0 y reserved1 de la traza (los 648 B no cambian); también en /home/deck/dualbootm4-tareas/codex/gpu-05/pruebas/diagnostico.diff, que hoy los descarta. Mover las habilitaciones a después de identidad y admit_cold, justo antes de publicar la época, tras cotejarlo con g16/boot.rs (no está en este portátil: que el firmware lo admita es inferido). Prueba: en sim.c, segunda carga sobre época sucia con cero escrituras SGX, y los casos id-version, core-zero y pstate-high con cero escrituras SGX.
- [confirmado] **La evidencia de una sesión armada se escribe solo al final y se pisa o se confunde** — (a) Outcome y Trace se guardan una sola vez, después de agxw_g16_boot_run: si el equipo se cuelga dentro de StartDevice no queda nada de esa sesión. (b) Cada inicio sin armar reescribe Outcome (armed=0) y deja la traza anterior. (c) Un armado rechazado por el marcador de una vez por arranque, o por fallo al borrar el valor, produce un Outcome idéntico byte a byte al de un inicio sin armar; en el primer caso el armado se consume en silencio. (d) Un fallo de mapeo sustituye la traza anterior por 648 ceros. Escenario: se repite la sesión 2 y el equipo se cuelga en la primera escritura AXI; al arrancar de nuevo el registro muestra armado ausente, Outcome sin armar y la traza de éxito en etapa 6 de la sesión anterior. No se puede distinguir «se colgó dentro de la etapa 4» de «terminó y se colgó después», que es justo lo que hay que acotar.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c:327-343 (Trace solo si armed), 400-410 (admission se fija antes del armado y del marcador), 446-450 (persistencia tras el recorrido). Ejecutado (out/km_harness.log): rearmado en el mismo arranque da 0xC00002D2 y «Outcome IDENTICO byte a byte»; ZwDeleteValueKey falla da 0xC0000022 con el armado PRESENTE y Outcome idéntico; cuelgue simulado en 0x301000104 deja «AgxwBootArm ausente; Outcome{armed=0 ...}; Trace{... stage=6 ... status=0}»; fallo del sexto mapeo deja Trace{magic=0}. En hardware ya se vio (b): /home/deck/dualbootm4-tareas/t06/gpu-sesion2-armar.txt:5-7 muestra, antes de armar la sesión 2, Outcome armed=0 junto a la traza de la sesión 1. Codex gpu-05 lo anotó (INFORME-gpu-05.md, sección 1, punto 2). El modo FULL del mismo driver ya sigue la disciplina contraria (core/agxw_startmode.h: «A committed record is never overwritten»).
  - Recomendación: Al consumir el armado: borrar la traza antigua y escribir con volcado un registro «en curso» con número de sesión y stop_after. Antes de cada etapa con acceso a hardware, escribir con volcado la etapa que empieza. Guardar el resultado armado en un valor que un inicio sin armar no toque. Registrar en Outcome el estado final (marcador, borrado fallido). Prueba: convertir src/km_harness.c en suite de host del driver; comprueba el registro tras cada salida, incluida la que no vuelve.
- [confirmado] **AgxwG16StopAfter = 0 arranca el firmware; Flags sin filtrar; un valor inválido gasta el intento** — El valor se copia tal cual. 0 significa «hasta READY», igual que 15: un 0 escrito por error publica la época y pone RUN. AgxwG16Flags también se copia sin máscara: cualquier valor con el bit 0 permite a la sonda escribir TVM y PS. Un valor de 16 o más lo rechaza el motor en ADMIT sin tocar hardware, pero para entonces el KMD ya consumió el armado, reclamó el marcador y mapeó 66,8 MiB: corregirlo exige otro arranque.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c:403 (marcador), 414-418 (valores sin validar), 435 (mapeo antes del motor); core/agxw_g16_boot.c:1171-1179 y 1791-1793. Ejecutado con el .c sin modificar (out/km_harness.log): StopAfter=0 escribe 0x301000104, 0x301000108 y «0x302600044 <- 0x10» y deja retained=1 (el simulacro no tiene firmware: acaba en plazo vencido en la etapa 8 con RUN a 1); Flags=0xffffffff con GFX apagado escribe «0x380760800 <- 0x1» y «0x380700250 <- 0xf»; StopAfter=16 da result=-1 en etapa 1 con 0 accesos MMIO, y el rearmado corregido en el mismo arranque da 0xC00002D2. Un StopAfter de tipo REG_SZ se ignora y se usa 3 (correcto). Con el motor, 15 y 0 hacen el mismo recorrido (out/extra.log).
  - Recomendación: En el KMD: rechazar 0 (READY se pide con 15), rechazar bits de Flags desconocidos y exigir un segundo valor explícito para cualquier corte de 7 o más. Ejecutar la validación pura (stage_admit) antes de consumir el armado, reclamar el marcador y mapear. Prueba: casos de km_harness.c para 0, 15, 16, 0xffffffff, REG_SZ y Flags con bits desconocidos, comprobando accesos MMIO, armado y marcador.
- [confirmado] **Un corte o fallo en BOOTSTRAP no se deshace aunque el ASC nunca haya arrancado** — stage_bootstrap escribe el handoff (magic AP, cur_slot, unk2, turno), L2[0], root[2] y TTBAT[0] y marca retained; no existe camino inverso. Tras un corte en 7, la siguiente carga con StopAfter de 5 o más devuelve BUSY (detalle 0x100) mientras nada limpie esa DRAM, y TTBAT[0] y L2[0] siguen apuntando a páginas de RAM de la instancia anterior de Windows. Con StopAfter 3, el valor por defecto, la siguiente carga no detecta ni la época escrita ni un ASC en marcha. Tras un fallo en RUN, RUN queda a 1; eso sí se detecta en la etapa 4 y sin escrituras.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1991-2045 (retained en 2016) y 2047-2073. Ejecutado (out/extra.log): tras corte en 7 quedan TTBAT[0], L2[0], root[2], magic_ap, cur_slot=0xffff y unk2=1; segunda carga completa da -12 en etapa 5; segunda carga con corte 3 da éxito sin detectar nada; tras corte en 8, la segunda carga da -12 en etapa 4 con 0 escrituras. Lo mismo con el .c del KMD (out/km_harness.log). Codex gpu-04 ya señaló que no se sabe qué limpia esa DRAM (/home/deck/dualbootm4-runner/local/20261215-r3-windows-04/HALLAZGOS.md:1151-1157).
  - Recomendación: Deshacer la época parada en toda salida anterior a RUN (TTBAT[0], root[2], L2 y los campos del handoff, en orden inverso y bajo el lock PPL) y marcar retained solo desde RUN. Que sea inocuo en hardware con el ASC parado es inferido y hay que comprobarlo. Prueba: en sim.c, tras un corte en BOOTSTRAP los cuatro carveouts deben ser iguales a la instantánea previa y una segunda carga debe llegar a READY.
- [confirmado] **Las pruebas de host pasan, pero no cubren las rutas de error del lado KMD ni las recargas** — No hay ninguna prueba de host de km/AppleAgxWddmG16Probe.c (admisión de recursos, armado, marcador, persistencia, mapeo, asignación) y ningún fichero de drivers/AppleAgxWddm/tests menciona G16; AgxwStartModeTests.c no prueba el valor 'G16B' ni su política. sim.c cubre cortes solo hasta GRAPH y no tiene casos de recarga, buzón atascado, StopAfter inválido, fallo de subida de energía ni apagado temprano. FAILURE-MODEL.md:155 cita una prueba («sim counts frees after RUN») que no existe: el motor no tiene callback de liberación. En Linux, run.py fallaría en los rechazos del oráculo: replay.c:153 no libera el ADT y LeakSanitizer cambia el código de salida de 3 a 1.
  - Evidencia: Ejecutado en /tmp/claude-1000/s/364554157834/scratchpad/wf3/g16-ciclo-vida/out: sim «RESULT PASS 111/111» con ASan y UBSan (sim.log); fwid «RESULT PASS 0»; decodificador con 77 campos, 648 B y sin desajustes; replay lado C con base ENCODED y 47/47 mutaciones rechazadas usando ASAN_OPTIONS=detect_leaks=0 (sin esa opción 33 de las 47 salen con código 1); agxw-startmode «OK (86 checks)»; check-kernel-safety «OK (145 sources clean)». La comparación con el codificador Rust no se pudo ejecutar (sin rustc ni red). grep de G16 y j773 en /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/tests: 0 resultados.
  - Recomendación: Incorporar al árbol una suite de host del KMD (el .c compila sin cambios contra un sustituto de unas 150 líneas: src/kmshim/kmshim.h y src/km_harness.c) y los casos de src/extra.c como fallos nuevos de sim.c. Liberar el ADT en replay.c. Los arneses que provocan fallos deben marcarse como no volcables (prctl PR_SET_DUMPABLE 0) para no dejar volcados en este portátil.
- [confirmado] **Toda salida armada deja memoria y mapeos sin dueño, también cuando nada es visible para el firmware** — El contexto p (40 464 B de pool no paginado, etiqueta 'B61G') no se guarda en el adaptador: nada puede liberarlo ni usarlo después (no hay ningún llamador de agxw_g16_boot_poll). Los 9 mapeos (66 804 KiB de espacio de direcciones) no se desmapean nunca. Desde GRAPH se piden 60 bloques contiguos (2 704 KiB, de ellos 960 KiB de holgura de alineación) cuyo puntero base se pierde al alinear, así que son irrecuperables incluso con retained = 0. Si falla un mapeo, la función devuelve STATUS_DEVICE_NOT_READY con los mapeos parciales vivos. Ocurre como mucho una vez por arranque. RemoveDevice y Unload no saben nada de esto; con Driver Verifier (seguimiento de pool) la descarga con pool vivo sería bugcheck 0xC4 (esto último es inferido, no ejecutado).
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c:117-141 (base ajustada en 135), 345-368, 391, 435-441 y 451-452; el fichero no contiene MmUnmapIoSpace ni MmFreeContiguousMemory; km/AppleAgxWddm.c:3405-3407 (Unload vacío). Ejecutado (out/km_harness.log): StopAfter 3 da «pool 'G16B' sin liberar: +1 (40464 B); MmMapIoSpaceEx: +9 (66804 KiB), desmapeos: 0»; StopAfter 6 da «contigua: +60 llamadas (2704 KiB pedidos)» con retained=0; el fallo del sexto mapeo deja 5 mapeos (66 116 KiB) y devuelve 0xC00000A3. La traza real de la sesión 2 da 109 páginas (/home/deck/dualbootm4-tareas/t06/gpu-sesion2-armar.txt:23).
  - Recomendación: Guardar p en el adaptador. En RemoveDevice, si retained == 0: desmapear, liberar las páginas contiguas (conservando el puntero original de cada asignación) y liberar p; si retained == 1, conservar solo lo visible para el firmware. Prueba: en km_harness.c, contadores de pool, mapeos y memoria contigua a cero tras cada salida con retained = 0.
- [confirmado] **Si la subida de energía falla a medias, TVM y PS quedan escritos y la traza no lo refleja** — Con ALLOW_POWER_WRITES (Flags bit 0), si PS no alcanza el estado F en 1 ms, stage_power sale con error dejando TVM = 1 y el objetivo F escrito, sin restaurar. tvm_after y pmgr_ps_after solo se rellenan en el camino de éxito, así que la traza muestra 0 en ambos.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1853-1890 (campos after en 1887-1888). Ejecutado (out/extra.log): «status -3 ... hardware tras el fallo: TVM=0x1 (antes 0) PS=0x10000a0f ... traza: tvm_before=0 tvm_after=0 ... ps_after=0». sim.c solo cubre el camino de éxito (power-writes).
  - Recomendación: Rellenar los campos after en toda salida de la etapa y decidir de forma explícita si se restaura. El proxy tiene una secuencia de bajada que funcionó en este Mac con el ASC parado (/home/deck/dualbootm4-runner/local/20261215-r3-windows-04/gpu-power.json, writes[2] y writes[3]). Prueba: fallo nuevo en sim.c en el que PS no cambia.
- [inferido] **El motor accede a SGX sin comprobar el byte «powered» en dos sitios, contra su propio modelo de fallos** — check() solo lee SGX con el lock PPL tomado y el byte powered a 1, pero set_generation (órdenes IMPORT_GLOBALS e IDLE_POWER_OFF) y stage_host_block escriben y leen SGX sin esa comprobación. Si el firmware apagara los núcleos antes de esas órdenes, el acceso sería un SError. Si el firmware real puede apagar en ese punto es desconocido, y no hay copia local de la fuente Linux (g16/channel.rs) para cotejar.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1665-1673 y 2116-2129 frente a 1494-1507; /home/deck/dualbootm4-build/work/DualBootM4/Glass/integration/agx-wddm-g16g/FAILURE-MODEL.md:76-77. Ejecutado (out/extra.log, caso «powered=0 tras READY de InitData»): el motor devuelve 0 en etapa 15 y el modelo de firmware anota 4 accesos, el primero «SGX write at 0xd60000 while the firmware has the GPU powered down (SError)».
  - Recomendación: Cotejar con la fuente Linux fijada en public-sources.json y, si allí va protegido, envolver ambos accesos en la misma comprobación. Prueba: fallo de apagado temprano en sim.c (antes de la orden de política de reposo).
- [confirmado] **División por ticks_per_us antes de validarlo** — agxw_g16_boot_run llama a enter(), que divide por config.ticks_per_us, antes de que stage_admit rechace el valor 0. El KMD lo calcula como CNTFRQ dividido por 1 000 000: un CNTFRQ inferior a 1 MHz daría 0. En este Mac CNTFRQ es 1 GHz, así que hoy no es alcanzable.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/core/agxw_g16_boot.c:1123-1128, 1181-1186, 1791 y 2244-2248; km/AppleAgxWddmG16Probe.c:433-434. Ejecutado en host con ticks_per_us = 0: el proceso muere con SIGFPE (código 136) dentro de agxw_g16_boot_run. Esta es la prueba que dejó el volcado declarado en la respuesta.
  - Recomendación: Validar ticks_per_us al principio de agxw_g16_boot_run, antes de la primera lectura del contador. Prueba unitaria con ticks_per_us = 0 esperando ERR_ARGUMENT.
- [inferido] **La garantía de un solo uso depende de que el volcado del registro sea duradero** — El armado se borra y se vuelca antes del primer acceso MMIO, pero que el borrado llegue a disco depende del estado del registro en ese momento. En las sesiones 1 y 2 se armó con Windows en marcha, y WinPE no conserva el registro; el flujo «armar y reiniciar» (StartDevice durante el arranque) no se ha usado ni probado. Si el borrado falla, el armado queda presente y cada inicio posterior vuelve a intentarlo.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c:301-325. Orden ejecutado: «borrado del armado=1, flush=2, primer acceso MMIO=3» (out/km_harness.log). Armado en caliente con restart-device: /home/deck/dualbootm4-runner/local/20261215-r3-windows-04/HALLAZGOS.md:1113 y /home/deck/dualbootm4-tareas/t06/gpu-sesion2-armar.txt:9-17. WinPE arma y reinicia el dispositivo en la misma sesión: /home/deck/dualbootm4-build/work/DualBootM4/Glass/targets/j773g/windows/winpe/runtime/steps/gpu.cmd.
  - Recomendación: Guardar el armado en una clave volátil, como el marcador: no puede sobrevivir a un reinicio pase lo que pase con el volcado. Mientras tanto, armar siempre en caliente.
- [confirmado] **Lo que está bien** — Sin armar no se toca ningún registro de hardware ni queda nada reservado; solo se reescribe Outcome y se vuelca la clave. IRQL PASSIVE se comprueba a la entrada; las esperas activas son de menos de 50 µs por llamada y todas las esperas salvo pump() tienen plazo y tope de iteraciones (peor caso acumulado hasta IDLE_POLICY: unos 31 s). ExSetTimerResolution queda equilibrado. Dos StartDevice solapados no pueden ejecutar ambos: el segundo borrado del armado falla y el marcador se reclama de forma atómica; la sonda no tiene estado global mutable. No se ha visto reintento automático de PnP (problema 43 hasta restart-device). GPU0 no tiene IRQ ni métodos _PS0 o _PS3, así que retirar el dispositivo no cambia la energía por ACPI. El lock PPL es un Dekker con barrera tras cada escritura. Los anillos de recepción caben en sus objetos. Latente y sin efecto aquí: AgxwG16AdmitResources indexa List[f] como si los descriptores fueran de tamaño fijo, válido solo con un descriptor (el caso de ACPI).
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/Glass/drivers/AppleAgxWddm/km/AppleAgxWddmG16Probe.c:82-93, 166-180, 381, 402-410 y 445-447; core/agxw_g16_boot.c:83-90, 1129-1137, 1190-1226 y 1396-1429; core/agxw_agx3_generated_g16g_26b123.h:42-44 y 179-197. /home/deck/dualbootm4-build/work/DualBootM4/mu/Silicon/Apple/AppleSiliconPkg/Drivers/AcpiPlatformDxe/AuraJ773gGpuDevice.c:404-418 (solo _HID, _UID, _CCA y _STA). Ejecutado: inicio sin armar con 0 accesos MMIO, 0 mapeos y pool liberado (out/km_harness.log).
  - Recomendación: Ninguna.

## Pendiente en hardware
- Todo lo siguiente exige al usuario delante y su autorización expresa; nada de ello se ha tocado en esta revisión.
- Valor de GFXCAXI2AF +0x104 y +0x108 antes de cualquier escritura (lectura desde el hipervisor en la pausa, o variante diagnóstica que los guarde en la traza). Riesgo: cuelgue duro como el de la sesión 2, de causa sin atribuir, con reinicio por WDT y posible pérdida de escrituras NTFS recientes. Recuperación: vigilante y perfil base sin GPU0, con copia previa.
- Si TTBAT, L2, handoff, tablas y ASC RUN sobreviven a un reinicio de Windows, a un WDT y a un apagado. Solo observable después de una etapa 7 u 8, hoy suspendidas. Riesgo: sonda bloqueada en BUSY y, tras RUN, firmware con acceso DMA a páginas que el siguiente arranque reutiliza. Recuperación: apagado completo; la limpieza desde el proxy no está validada.
- Si deshacer la época parada (BOOTSTRAP sin RUN) es inocuo. Mismo riesgo y misma recuperación que el punto anterior.
- Valor del byte powered del handoff en las etapas 10, 13 y 14, y comportamiento de I2A_CONTROL con el ASC colgado. Solo con el firmware en marcha (etapa 8 o posterior). Riesgo: SError o un StartDevice que no vuelve. Recuperación: reinicio forzado por WDT.
- Fuga en la descarga bajo Driver Verifier con StopAfter = 1 (sin MMIO). Riesgo: bugcheck 0xC4 y, si Verifier queda activo, bucle de arranque. Recuperación: verifier /reset desde WinPE o arrancar con el perfil sin GPU0. Opcional.
- En qué momento del arranque corre el StartDevice sin armar y si el registro ya es duradero entonces (flujo armar y reiniciar). Sin riesgo de hardware con StopAfter = 1; es preferible no usar ese flujo.

Qué deja cada salida de AgxwG16StartDevice. Medido en host con el .c del KMD sin modificar y un núcleo simulado (/tmp/claude-1000/s/364554157834/scratchpad/wf3/g16-ciclo-vida/out/km_harness.log).

| Salida | NTSTATUS | Pool 'B61G' vivo | Mapeos vivos | Memoria contigua | Escrituras MMIO | Registro al volver |
|---|---|---|---|---|---|---|
| Sin armar (cada arranque) | 0xC00000A3 | 0 | 0 | 0 | 0 | Outcome armed=0 reescrito y volcado; la traza anterior sigue |
| Armado, StopAfter 3 | 0xC00000A3 | 40 464 B | 9 (66 804 KiB) | 0 | 0 | Armado borrado; Outcome armed=1 stage=3; traza nueva |
| Armado, StopAfter 6 | 0xC00000A3 | 40 464 B | 9 | 60 llamadas, 2 704 KiB | 2 (AXI2AF) | Outcome stage=6; retained=0 |
| Armado, StopAfter 7 | 0xC00000A3 | 40 464 B | 9 | 60 llamadas | 2, más handoff, L2[0], root[2] y TTBAT[0] en DRAM | retained=1 |
| Armado, StopAfter 0 (simulacro sin firmware) | 0xC00000A3 | 40 464 B | 9 | 60 llamadas | 3 (AXI2AF y RUN) | result=-9 en etapa 8; RUN queda a 1 |
| Armado, falla el sexto mapeo | 0xC00000A3 | 40 464 B | 5 (66 116 KiB) | 0 | 0 | Outcome armed=1 admission=0xC000009A; traza sustituida por ceros |
| Armado, StopAfter 16 | 0xC00000A3 | 40 464 B | 9 | 0 | 0 | result=-1 en etapa 1; armado y marcador gastados |
| Rearmado en el mismo arranque | 0xC00002D2 | 0 | 0 | 0 | 0 | Armado borrado; Outcome idéntico a «sin armar»; traza anterior |
| Armado, falla el borrado del armado | 0xC0000022 | 0 | 0 | 0 | 0 | Armado sigue presente; Outcome idéntico a «sin armar» |
| Cuelgue dentro de la etapa 4 | no vuelve | 40 464 B | 9 | 0 | 0 | Armado borrado; Outcome del inicio sin armar; traza de la sesión anterior |


# VERIFICACIÓN ADVERSARIAL (18-dic-2026, wf_6616dc28-34f)
Cada análisis lo revisó un verificador independiente. Aquí van la respuesta revisada, el recuento de veredictos y las omisiones que encontró. JSON completos en `encargo/gpu-resultados/`.

## InitData y secuencia de arranque, upstream frente a local

Veredictos: confirmado 13, refutado 1, incierto 1
- **refutado**: Ruta recomendada: fusión barata y riesgo bajo porque las etapas 1 a 6 no cambian. La dirección es razonable: el arranque local como único para T8132. Lo que no se sostiene es la premisa de riesgo bajo, porque la sonda correría dentro de otro binario:
- El KM upstream pasa de WDDM 2.1 (0x6003) a 2.4 (0x9006; AppleAgxWddm.h:64-79).
- En 299dd622, StartDevice evalúa el preflight FULL y la sonda G17 antes de la sonda G16 (AppleAgxWddm.c:1951-1970).
- AGXW_ADAPTER cambia de forma.

Por eso las sesiones 1 y 2 (0.1.900.0, WDDM 2.1) no validan la sonda fusionada. Además, la capa es mayor que 17 funciones, y el paquete fusionado conserva el INF FULL de AURA8132 que el propio informe pide quitar.

Lo que sí es cierto: hay pocos conflictos textuales; la fusión real 36a1fdf9 solo los tuvo en audio.
- **incierto**: Pendiente en hardware: cuelgue tras IDENTITY sin atribuir; experimentos A y D4 previos. Está desactualizado según HALLAZGOS.md:1353-1367 (18-dic):
- El final de la sesión 2 se reatribuyó a un rebote USB seguido de WDT (misma firma en 4 finales sin GPU). La atribución está pendiente de verificador.
- El experimento A se ejecutó de 00:34 a 01:09Z: 30 min 34 s con GFX encendido y la sonda en etapa 3, sin cuelgue. Es una sola muestra y se lanzó sin el sí explícito del usuario.

No puedo decidir aquí si la atribución es correcta. D4 sigue pendiente.

### Respuesta revisada

Respuesta corta: no. El motor upstream (agxw_g15, rama origin/unified-windows) no genera el mismo InitData tal cual ni la misma secuencia de arranque que el local (agxw_g16). La disposición de los 31 objetos sí coincide. Conviene mantener agxw_g16 como único arranque de T8132 y no ejecutar en este Mac ni el arranque T8132 de upstream ni su INF FULL para ACPI\AURA8132.

Todo lo hice en solo lectura. No toqué el Mac, Windows ni ningún repositorio. El árbol analizado es la punta 67e1a590, que contiene 6ed3dabf; lo que cambió entre ambos solo afecta a 27.3 y al INF, no a 26B123.

**Comparación de InitData (comparador propio, volcados rehechos)**

| Variante | Objetos iguales | Bytes distintos |
|---|---|---|
| Tal cual | 27/31 | 468 |
| Misma colocación, local con el ADT del censo | 28/31 | 430 |
| Misma colocación, local con la tabla fija upstream | 29/31 | 20 (6 palabras de GLOBALS y KI/KP) |
| Igual que la anterior, sin finish_globals | 29/31 | 16 |

La última variante muestra que los selectores a 100 salen de finish_globals y no del codificador. VA, tamaños, ROOT, cargadores y techos coinciden.

**Diferencias de contenido**

- **DVFS:** upstream usa una tabla fija de 10 filas (tope 1470 MHz / 975 mV). El ADT de este Mac tiene 11 filas (tope 1578 / 1040). Upstream pide entre −20 y +55 mV de núcleo y 815 mV de SRAM frente a 780. Corrección al informe: la frecuencia auxiliar también difiere en la fila 9 (1326 frente a 1320, MAIN+0x1948), no solo en las filas 4, 6, 7 y 8.
- **KI/KP:** son los de J516c/T6031. KI es unas 11,2 veces el local y KP 0,79 veces.
- **GLOBALS:**
  - Selectores: 900 frente a 100.
  - 0x9a4: 1500 frente a 250.
  - 0x9cc / 0x9d0: 4000/4400 frente a 750/800. El comentario upstream los atribuye a Linux y el registro local del 13-dic al Rust del pin; no se puede dirimir aquí.
  - Que la GPU «quede limitada al estado 1» es inferido, no está demostrado.
- **Reposo:** upstream envía la palabra 1 de 0x0a a 0 y deja GLOBALS+0x30 en 0. Eso no equivale exactamente a HOLD_POWER: con HOLD_POWER el local deja 0x9bc/0x9c0 en 2/40 (upstream 40/2) y los selectores en 100.

**Secuencia de arranque**

Confirmé todas las divergencias anteriores a HOST_READY. Upstream:
- enciende por SGX+0xe80250, acepta 0xffffffff como «encendido» y no toca TVM;
- escribe SGX+0xd14000;
- pone a cero las zonas UAT sin comprobarlas;
- deja root[2] a 0 y no usa el cerrojo PPL del M4;
- no comprueba el SHA-256 del firmware;
- arranca solo el endpoint 1 y envía el búfer de log sin esperar el ACK;
- reenvía el búfer de crash sin validarlo.

Desde HOST_READY coinciden mensaje, timbres y los códigos 0x19, 0x35 y 0x0a, salvo la palabra de reposo.

**Correcciones a la ruta recomendada**

1. «Fusión barata y riesgo bajo porque las etapas 1 a 6 no cambian» no se sostiene. Es cierto que hay pocos conflictos textuales: 5 ficheros en mi fusión de prueba, y la fusión real 36a1fdf9 solo los tuvo en audio. Pero:
   - el lado upstream suma +880/-188 en los 6 ficheros compartidos y +33,6k líneas en AppleAgxWddm;
   - el KM pasa de WDDM 2.1 a 2.4;
   - StartDevice cambia de orden (el preflight FULL y la sonda G17 van antes de la sonda G16);
   - la estructura AGXW_ADAPTER cambia de forma.

   La sonda correría dentro de otro binario, así que las sesiones 1 y 2 (versión 0.1.900.0) no la validan.
2. La capa de adopción es mayor que «17 funciones». También hacen falta:
   - agxw_g15_chip_lookup, que lleva la DVFS y el pmgr_gfx fijos;
   - agxw_g17_boot_*, el mapeador UAT del kernel y ntasi_agx_uat_pte_encode;
   - neutralizar gpu_off, read_stopped, read_live y la captura de fallos de recover, que leen o escriben SGX y 0xe80250 sin la puerta powered + PPL del motor local;
   - resolver handoff+0x638: el motor local lo pone a 1, y upstream lo interpreta como «suspendido» y entonces deja de escribir el espejo en SGX+0xd60000.
3. agxw_startmode sí existe en upstream.
4. La fusión ya está hecha en /home/deck/dualbootm4-tareas/encargo/normal/Glass (rama normal/j773g-upstream, commit 299dd622). Ese árbol todavía contiene lo que el informe pide quitar: AppleAgxWddm.inx 0.1.959.0, que enlaza ACPI\AURA8132 en FULL como «Apple M4 G16G», junto a la sonda 0.1.900.0. Inferido:
   - PnP preferiría el INF FULL y la sonda no llegaría a correr;
   - con el Mu local de 9 ventanas fallaría cerrado en el recorrido de recursos;
   - publicarlo anunciaría un soporte que no está demostrado.
5. La lista de pendientes del informe está desactualizada:
   - el final de la sesión 2 se atribuye ahora a un rebote USB, pendiente de verificador;
   - el experimento A ya se hizo el 18-dic (una sola muestra, sin cuelgue) y se lanzó sin el sí explícito del usuario.

**Ruta revisada**

- Arranque local como único para T8132, en el árbol aparte que ya existe.
- Antes de instalar nada en el Mac:
  - quitar o neutralizar la sección AURA8132 de AppleAgxWddm.inx en el paquete de este Mac, o asegurar que la sonda gane el orden de PnP;
  - probar en host la sonda dentro del KM fusionado;
  - repetir las etapas 1 a 6 en el Mac, y solo con un sí explícito del usuario a una pregunta cerrada.
- Al portar el motor de trabajos:
  - la tabla de chip debe salir del ADT;
  - gpu_off, read_* y recover deben ir por las ventanas PMGR/TVM locales con la puerta powered + PPL;
  - hay que resolver 0x638 y usar el cerrojo PPL.

Nada de esto está probado en hardware más allá de la etapa 6. Los plazos de la tabla de rutas son estimaciones.

Mis temporales están en /tmp/claude-1000/s/364554157834/scratchpad/wf3/verif-adv-g16/. Borré lo voluminoso; quedan unos 6 MB de volcados.

### Omisiones

- Ya existe una fusión con upstream en /home/deck/dualbootm4-tareas/encargo/normal/Glass (36a1fdf9, rama normal/j773g-upstream @299dd622). Sigue llevando AppleAgxWddm.inx 0.1.959.0 con ACPI\AURA8132 apuntando a AppleAgxWddm_T8132_Device: AgxwStartMode 2 vía Unified_Common, UMD y la descripción 'Apple M4 G16G'. Convive con AppleAgxWddmJ773gProbe.inx 0.1.900.0, con el mismo HWID y FeatureScore D6. Inferido: PnP elegiría el INF FULL y la sonda no correría. Publicar ese paquete anunciaría soporte de G16G no demostrado. La regla de 299dd622 AppleAgxWddmProfile.c:60 (T8132 solo con 'G16B') y el recorrido de recursos (16 o 17 entradas) probablemente hacen que falle cerrado con el Mu local de 9 ventanas (inferido).
- Las rutas de ejecución upstream tocan SGX sin la puerta del motor local. gpu_off (:3169-3228) escribe PS_OFF en SGX+0xe80250. read_stopped y read_live (:3415-3422 y :3448-3460) leen ese registro y los bancos de fallos. capture_gmmu_fault_banks, que llama recover (:2788), escribe los selectores SGX 0xa000/0xa010 por núcleo y SGX_FAULT_BANK ×8. El KM los invoca en los fallos (AppleAgxWddmUnifiedGpu.c:2664, 2806-2807 y 3030). Solo los protege b->powered_off, no el byte powered del handoff ni el PPL que usa check() local (agxw_g16_boot.c:1486-1509).
- La semántica de handoff+0x638 es opuesta. Upstream la define como HANDOFF_SUSPENDED (1 = suspendido, :66) y solo escribe el espejo SGX+0xd60000 del devctl si vale 0 (:1962-1966). El motor local la pone a 1 antes de RUN (agxw_g16_boot.c:2010) y usa 0x648 como byte powered. Reutilizar el envío upstream sobre el arranque local podría dejar sin actualizar el registro que el firmware lee (inferido).
- El motor de trabajos depende de más símbolos que las 17 agxw_g15_boot_*: agxw_g15_chip_lookup (especificación T8132 con DVFS fija y pmgr_gfx 0xe80250), agxw_g17_boot_{invalidate, invalidate_asid, read_context, sleep}, agxw_kernel_uat_* y ntasi_agx_uat_pte_encode (llvm-nm -u del objeto compilado). Solo se comprobó que compila; no se enlazó ni se ejecutó.
- Upstream sube el KM de WDDM 2.1 (0x6003) a 2.4 (0x9006, AppleAgxWddm.h:64-79). El propio fichero recuerda que la subida a 2.2 falló al cargar (0xC0000219). La sonda correría en otro binario y con otro orden de StartDevice (299dd622 AppleAgxWddm.c:1951-1970). Las evidencias de las sesiones 1 y 2 no se trasladan, y aquí no se puede compilar ni probar ese KM.
- El commit analizado es origin/unified-windows 67e1a590, no exactamente 6ed3dabf. Entre ambos cambian agxw_g15_boot.c (+42 líneas, 27.3) y AppleAgxWddm.inx (46 líneas). Las referencias de línea del informe corresponden a 67e1a590.
- Upstream escribe SGX+0xd14000 = 0x70001 antes de validar la identidad. No hay respaldo local (ADT, gpu-power.json ni motor local) de qué es ese registro en T8132: desconocido. La ventana SGX del Mu local lo hace alcanzable.
- Upstream reenvía la petición de búfer de crash del firmware sin validarla; el motor local exige que caiga dentro de DATA (pump :1282-1392).
- HOLD_POWER local no reproduce la política upstream: 0x9bc/0x9c0 quedan en 2/40 frente a 40/2, y los selectores en 100 frente a 900.
- En el texto del hallazgo DVFS falta que la frecuencia auxiliar de la fila 9 también difiere (1326 frente a 1320, MAIN+0x1948).
- Según HALLAZGOS.md:1353-1367, el final de la sesión 2 se reatribuyó a un rebote USB (pendiente de verificador). El experimento A se ejecutó el 18-dic sin el sí explícito del usuario. Cualquier prueba siguiente en el Mac necesita un sí explícito a una pregunta cerrada.
- Nadie ha ejecutado en hardware el arranque upstream ni las etapas 7 a 15 del local. El arnés upstream usa un modelo de firmware mínimo, así que las coincidencias desde HOST_READY son de host.

## Contratos Mu–Glass

Veredictos: confirmado 13, incierto 1
- **incierto**: Lo que ya coincide entre local y upstream. Las coincidencias que enumera son ciertas: orden 0-8, _UID/_CCA/_STA, GUID, identidad, AXI2AF en +0x1000104/+0x1000108, base de tiempos 24000 y geometría de VA. Pero la conclusión («el cuelgue tras la etapa 6 afectaría igual al motor upstream») no se sostiene. Upstream escribe además en SGX+0xe80250 y SGX+0xd14000. Y la bitácora del 18-dic atribuye aquel final a un rebote USB, una desincronización del proxy y el WDT (pendiente de verificador), no a la GPU.

### Respuesta revisada

**El núcleo de la propuesta v2 se sostiene. Lo comprobé en el código y volví a ejecutar la selección DVFS en el host. Pero el informe se quedó en el estado del 18-dic hacia las 00:30Z, y le faltan piezas que importan para llegar a READY y para el instalador.**

## Lo que confirmo

- **Contrato local v1.**
  - Mu publica `\_SB.GPU0` con _HID `AURA8132`, 9 QWordMemory NonCacheable y ninguna IRQ.
  - La ventana SGX es de 64 MiB (0x300000000) y contiene la del ASC (0x302600000/0x88000). Las 7 reservas tienen tamaño exacto.
  - El _DSD lleva 82 enteros.
  - La sonda admite exactamente 9 memorias y nunca publica adaptador.
  - Matices: la sonda no exige `aura,gpu-board` ni `apple,gpu-num-perf-states`. Si la admisión falla devuelve otros códigos, no siempre DEVICE_NOT_READY.
- **Contrato upstream.**
  - Mu publica `AURAAGX0` con _CID `AURA8132` y 16 ventanas: SGX limitada a 32 MiB, reservas Cacheable y 7 de disp0/dcp.
  - Emite de 0 a 2 IRQ (aquí serían 994 y 654) y 4 propiedades _DSD.
  - El KMD liga `AURA8132` al perfil 12 y solo en modo FULL. En T8132, que tiene un solo ASC, exige exactamente 16 memorias.
  - El INF 0.1.959.0 escribe FULL y perfil 12, y registra el UMD, el ICD Vulkan en HKLM y `RealTimeIsUniversal`.
- **DVFS: manda el ADT, sin tabla de reserva.**
  - Con el censo del 17-dic 22:10Z, el motor local da la forma «11-row»: de 0 a 1578 MHz y de 125 a 1040 mV.
  - La tabla fija de upstream tiene 10 estados y tope 1470 MHz / 975 mV.
  - Difiere en 9 de las 10 tensiones de núcleo y en las 10 de SRAM. La fila 1 va 20 mV por debajo del ADT.
  - Cambian las frecuencias de las filas 4, 6, 7 y 8, y la auxiliar de la 9 (1320 frente a 1326 MHz).
- **Energía GFX.**
  - Lo único probado en hardware es el encendido desde el proxy: TVM bit 0 en 0x380760800 y después PS 0xF en 0x380700250. Se probó también el apagado sin firmware (sesión 0b).
  - Upstream escribe en SGX+0xe80250 sin paso TVM, y además pone 0x70001 en SGX+0xd14000.
  - 0x300e80250 no cae en ningún registro de `/arm-io/pmgr` del ADT, y el bloque SGX llega sin energía al traspaso. **No hay que leer ni escribir esa dirección desde Windows.**
- **Identificador y pantalla.**
  - El mismo HID tiene dos formas incompatibles.
  - El perfil 5 es J773G en local y J514S en upstream, con la misma geometría que el 12 de upstream.
  - El modo FULL de upstream tomaría disp0/dcp, pero el HDMI de este Mac sale por dispext0/dcpext0. Además, disp0 reg[4] y dispext0 reg[4] son la misma ventana, 0x382800000/0xbc000.
- **Paquetes.** La sonda y el paquete upstream comparten nombre de INF, servicio, .sys, clase Display y FeatureScore. El INF de la sonda no tiene DelReg.

## Contrato objetivo: mantengo la v2, con seis correcciones

La v2 es: HID propio sin _CID (`AURA8133`, libre en Glass, mu y aura, locales y upstream), las 9 memorias en el mismo orden, `aura,gpu-contract` y `aura,gfx-power-owner` en el _DSD, perfil 12, filas DVFS crudas del ADT e IRQ aplazada a una v2.1.

1. **Trabajar sobre el árbol ya fusionado.** Es `encargo/normal/Glass`, rama `normal/j773g-upstream` @ 299dd622, con 44/44 pruebas de host. Ahí el perfil ya es 12 y T8132 solo arranca en modo sonda (G16B). Pero ese árbol todavía tiene los dos INF que ligan `ACPI\AURA8132`, y el motivo de `never_install` sigue diciendo «no T8132 profile».
2. **El recorte de SGX y las reservas Cacheable no sirven para «pasar el validador upstream».** Ese validador rechaza 9 memorias por recuento antes de mirar nada más. Son para seguir la convención de upstream, y obligan a cambiar tres cosas y a probarlo en hardware:
   - la sonda, que hoy exige 64 MiB o más;
   - el mapeo constante que hace la sonda;
   - el motor, en `agxw_g16_boot.c:1794`.
3. **El contrato debe cubrir los mapas MMIO que el firmware recibe fuera de SGX.**
   - Son 7 direcciones: 0x381014000, 0x2201c4000, 0x3803c0000, 0x3803d0000, 0x50165c000, 0x380280000 y 0x38c840000.
   - Salen de una tabla generada, no del ADT, y no tienen dueño en _CRS.
   - Hay que resolverlo antes de RUN y READY.
4. **La dirección TVM no se puede sacar del ADT.** Solo se puede comprobar que cae dentro de un registro de pmgr y que `gfx-tvm` vale 1. El contrato tiene que decirlo.
5. **Añadir dos riesgos a la tabla de mezclas.**
   - Dispositivo genérico `AURAAGX0` con el INF upstream: el KMD lee el ADT mapeando desde Windows una dirección física deducida de ID_AA64MMFR0, sin verificar en este Mac.
   - El mu upstream ya trae MacMini2024Pkg con `NTASI_GPU_RESOURCE_PROFILE = 0`. Si aura pone `aura,windows-unified-display-v1` (el aura local sabe escribirlo), publicaría AURAAGX0 en este Mac. Por eso el publicador genérico tiene que negarse en la placa 0x2a.
6. **Hay un precedente en upstream.** J804 publica `AURA8151` (unificado) o `AURA8152` (solo render, modo 'G17R'), con tablas excluyentes. Conviene seguir ese patrón al pedir el HID nuevo.

## Instalador

- **El instalador local ya incluye la sonda v1 por defecto.** `OPTIONAL_DRIVERS=auto` incluye gpu, así que la mete desarmada en el Windows instalado. Hay que sacar gpu de `auto` hasta que exista la v2.
- Nunca instalar `AppleAgxWddm.inx` de upstream en J773g.
- Inventariar el almacén por identificador (`AURA8132`, el HID nuevo, `AURAAGX0`) y negarse si hay más de un paquete candidato.
- Añadir DelReg de `AgxwBootArm`, `AgxwG16Flags` y `AgxwG16StopAfter`.
- Abrir la puerta de Mu solo al final, después de comprobar `DisableAutoAcpiPostDeivce`.

## Estado en hardware que el informe no recoge

- La bitácora del 18-dic corrige el «cuelgue» posterior a la sesión 2: fue un rebote USB, la desincronización del proxy y el WDT. La misma firma aparece en 4 finales sin GPU; falta que lo revise un verificador.
- El experimento A terminó: 30 min 34 s con GFX encendido y la sonda en la etapa 3, sin cuelgue. Después el GFX siguió encendido 2 h 43 min, hasta un corte de luz.
- Ese experimento se lanzó sin un sí explícito del usuario. Cualquiera de las pruebas pendientes necesita una pregunta cerrada y su sí.

## Sin resolver

- Quién es el dispositivo POST cuando aparece un adaptador de solo render.
- La línea de interrupción de la GPU: 994 (la que tomaría upstream) o 996 (la de la cabecera local). Además, el nodo sgx declara 990 y 992, números que aura usa como SPI virtuales.
- Qué hace el firmware con cada tensión de la tabla DVFS.

### Omisiones

- Está desfasado respecto al 18-dic: ya existe la fusión con upstream en /home/deck/dualbootm4-tareas/encargo/normal/Glass (rama normal/j773g-upstream, 36a1fdf9→299dd622, 44/44 suites de host). En ella el perfil ya es 12: el INF de la sonda escribe 12, la sonda exige AGXW_PROFILE_T8132 y T8132 solo arranca en G16B. Pero el árbol sigue teniendo dos INF sobre ACPI\AURA8132: la sonda 0.1.900.0 y la sección FULL de AppleAgxWddm.inx. Existe además la rama gpu/sonda-endurecida (0ad43439). La lista de archivos debe referirse a ese árbol, no a fec0f5e8.
- La bitácora del 18-dic (HALLAZGOS.md:1353-1370) corrige el «cuelgue» de la sesión 2: fue un rebote USB más desincronización del proxy y WDT, con la misma firma en 4 finales sin GPU (pendiente de verificador). El experimento A terminó: 30 min 34 s con GFX encendido y la sonda en etapa 3, sin cuelgue, y luego el GFX siguió encendido 2 h 43 min hasta un corte de luz. Ese experimento se lanzó sin un sí explícito del usuario. Los riesgos del pendiente 1 y la conclusión del último hallazgo parten de la atribución antigua.
- Instalador: profile.json e INSTALL.md:412-414 fijan OPTIONAL_DRIVERS=auto = nic,gpu,wifi,display. Es decir, el instalador local ya mete la sonda v1 (desarmada) en el Windows instalado, en contra de la recomendación de dejarla fuera del instalador. Hay que sacar gpu de auto hasta que exista la v2.
- El contrato no cubre los mapas MMIO que el motor entrega al firmware por UAT fuera de SGX/ASC: 0x381014000, 0x2201c4000, 0x3803c0000, 0x3803d0000, 0x50165c000, 0x380280000 y 0x38c840000 (agxw_agx3_generated_g16g_26b123.h:50-91). Son constantes de la tabla generada, no del ADT, y no tienen dueño en _CRS; gpu-04 ya hablaba de «8 intervalos fuera de SGX de dueño desconocido». Hay que resolverlo antes de RUN/READY.
- Upstream escribe 0x70001 en SGX+0xd14000 (SGX_START_POKE) antes de leer la identidad (agxw_g15_boot.c:2135), una escritura que no existe en el motor local. Su primer acceso es MMIO en la ventana SGX con el dominio GFX apagado en el traspaso; justo eso es lo que el censo evita («SGX not read»).
- En el ADT, disp0 reg[4] y dispext0 reg[4] son la misma ventana, 0x382800000/0xbc000. El modo FULL upstream reclamaría como ventana 15 un tramo que también usa la ruta HDMI.
- Falta en la tabla de mezclas el caso «genérico AURAAGX0 + INF upstream»: ese INF liga ACPI\AURAAGX0, y el KMD (AgxwResolveProfileFromLiveAdt) mapea desde Windows una PA deducida de ID_AA64MMFR0 para leer el ADT. Es una lectura de una dirección física sin verificar en este Mac.
- Precedente upstream que conviene seguir: J804 publica AURA8151 (unificado) o AURA8152 (solo render, modo 'G17R') con tablas excluyentes (AuraJ804GpuDevice.c:118). Es directamente aplicable a la elección del HID de solo GPU y del modo de solo render.
- Regla «manda el ADT»: la dirección TVM no se puede sacar del ADT, solo comprobar que cae dentro de un reg de pmgr y que gfx-tvm = 1. El contrato debe decirlo. El ADT trae además gpu-perf-base-pstate = 3, que no viaja en el _DSD, y no se sabe si el arranque lo necesita.
- El upstream mu ya contiene MacMini2024Pkg y otras placas T8132 (MacBook Air, MacBook Pro e iMac M4). La tabla DVFS fija de T8132 podría venir de otra placa T8132; no cambia la regla, pero explica la diferencia.

## Final de la sesión 2 («cuelgue»)

Veredictos: confirmado 11, refutado 1
- **refutado**: No he identificado la cabecera de la trama. Sí se identifica: es un START estándar (REQ_BOOT 0x04AA55FF, status 0, reason 3 = START_HV, code 3 = HV_USER_INTERRUPT) con la suma normal. El analista tomó por real el 0x00 visible en el byte 3 del puntero, que en realidad es un VEOF 0x04 transformado. Con esa sustitución, las sumas de 22:49Z (punt. 0x10004e2b8c0) y 16:34Z (0x100042fb8c0) cuadran sin parámetros libres. La de 05:01Z da 15 14 1d 9e con 0x10004ecb8c0, y las de 11:05Z y 15:53Z cuadran con un solo candidato cada una (scratchpad/wf3/verif-s2/hvui.py y subst.py). Ni el binario difiere ni es otra trama.

### Respuesta revisada

No fue un cuelgue del SoC ni del hipervisor (HV). Después de un rebote USB, el portátil destruyó la trama que el HV le mandó, el intercambio se quedó sin atender y el watchdog del Mac (WDT) reinició el equipo. Lo he reproducido byte a byte en el portátil. Lo que sigue sin explicarse es la causa del rebote, y que caiga justo tras las escrituras AXI es poco probable por azar (0,4 %): AXI no queda descartado. No he tocado el Mac ni Windows.

**Lo confirmado de la sesión 2 (16-dic)**
- **Encendido y sonda:** GFX encendido desde el proxy a las 22:48:23Z (KEEP). Sonda en etapa 6 entre 22:48:46 y 22:48:57Z; escribe OR 1 en 0x301000104 y 0x301000108.
- **El HV siguió vivo:** el último cebado del WDT fue a las 22:49:03Z y el HV imprimió grupos de estado completos hasta 231,17 s (22:49:22Z), sin excepciones ni ráfaga de interrupciones.
- **Rebote:** a las 22:49:22Z el kernel del portátil registra la desconexión del portador y su reenumeración en el mismo segundo. El lanzador reabre el puerto en 0,8 s y recibe 23 bytes.
- **Qué eran esos 23 bytes:** la cola de un START HV/USER_INTERRUPT normal (reason 3, code 3) con su suma válida. Es decir, el HV atendió el USB y entró en el proxy después del rebote.
- **Por qué se perdió la trama:** el puerto recién reabierto aún procesaba los datos en modo cocinado (ICANON, ISIG, IXON).
  - El byte 0x03 del code actúa como Ctrl-C y vacía todo lo recibido antes, cabecera incluida.
  - El 0x04 dentro del puntero se convierte en 0x00.
  - En otras sesiones, 0x11 y 0x13 se pierden y 0x15 borra la línea.
- **Por qué sobrevivió lo que llegó:** el lanzador cambia a modo raw sin vaciar la entrada (proxy.py:16-21 anula ese vaciado).
- **Reproducción:** las cinco colas registradas salen idénticas al reproducir esto en un pty del portátil (scratchpad/wf3/verif-s2/ptytest.py).
- **Final:** el lanzador nunca vio el START. El HV se quedó esperando con todas las vCPU retenidas, nadie podía cebar el WDT y este reinició el Mac a las 22:52:01Z, 178 s después del último cebado.
- **Firma repetida sin GPU:** lo mismo pasó el 16-dic a las 11:05Z y el 17-dic a las 05:01Z, 15:53Z y 16:34Z, siempre con GFX apagado y cero escrituras de GPU.
- **No es un caso raro:** en 11 de los 19 rebotes el HV entró en el proxy en el segundo siguiente a la reapertura. Si el START llega cuando el puerto ya está en raw, se recupera como pausa (6 casos). Si llega antes, el final es fatal (5 casos).

**Tasa base sin GPU (era relink, 39,1 h)**
- **WDT tras rebote:** 4 casos, 0,10/h (IC95 0,03–0,26).
- **Rebotes:** 19 en 39,7 h, 0,48/h (IC95 0,29–0,75); el 26 % acaban en WDT.
- **Por azar, final fatal:** 0,07 % en 25 s; 5,0 % en 30 min (1,4–12 %).
- **Por azar, cualquier rebote:** 0,33 % en 25 s; 0,42–0,46 % en los 32–35 s que siguieron a las escrituras AXI.
- **Cuelgues sin rebote:** ninguno (cota de 0,094/h).

**Atribución**
La parte «rebote → WDT» se explica entera por el portátil, sin GPU. La pregunta abierta es solo si las escrituras AXI provocaron el rebote: una sola coincidencia con p≈0,4 % no basta para culparlas ni para descartarlas.

Hay un dato nuevo a favor del GFX encendido sin escrituras: el 18-dic estuvo 2 h 43 min encendido en etapa 3 (experimento A, lanzado sin permiso explícito) con 0 rebotes, cuando se esperaban 1,3. En total, 3,1 h con GFX encendido y 1 rebote, frente a 1,5 esperados.

**Lo que no sabemos**
- El valor previo de los bits de 0x301000104/0x108: nadie lo ha guardado.
- El origen del rebote: el cable, el Mac o el puerto del portátil.
- Qué dispara la interrupción del HV justo después de reabrir. Dos candidatos: el eco del modo cocinado devuelve al Mac lo que este acaba de enviar (en el pty se ven 29–112 bytes de eco), o algo del USB del lado de aura al reconectar.

**Experimento mínimo, seguro y discriminante (todo con un «sí» del usuario a una pregunta cerrada)**
1. **R0, solo en el portátil.** Tras un relink fuera de intercambio, si no llega ninguna trama válida en 1–2 s, enviar REQ_NOP. Si responde, el HV está aparcado: atenderlo como una pausa y devolver EXC_RET_HANDLED. Además, volcar en hexadecimal lo recibido.
   - El NOP debe ir por el nop() normal, porque renegocia las características de la suma.
   - Se puede validar sin el Mac con un pty que inyecte las cinco tramas reconstruidas.
   - Esto convierte los rebotes fatales en recuperables y quita el riesgo de WDT y de pérdida de escrituras NTFS a todas las pruebas siguientes. Desplegarlo exige reiniciar el vigilante y Windows.
2. **B0-lab, con Windows parado.** Encender el GFX como en la sesión 0b, leer con guarda 0x301000104 y 0x301000108, restaurar PS y TVM y reiniciar. Si el bit 0 ya estaba a 1, las escrituras de la sesión 2 no cambiaron nada y AXI queda descartado.
3. **Si el bit estaba a 0:** D4/D6 (variante sin escrituras: compila, y en el simulador el original da 111/111 y la variante para con estado 0 en los cortes 1–4 y 6). Después, B2-lab o C, usando el rebote como observable; con R0 activo, un rebote ya no deja el Mac en WDT.
   - Una repetición que rebote en menos de 2 min ya apunta a AXI (por azar solo pasa el 1,6 % de las veces).
   - Para excluir un efecto con probabilidad p por ensayo hacen falta 5 ensayos limpios (p≥0,5), 10 (p≥0,26) o 29 (p≥0,1).
4. **Etapas 7 y 8:** nada antes de lo anterior.

### Omisiones

- La trama está identificada y reproducida. Las cinco colas son START HV/USER_INTERRUPT (reason 3, code 3) procesados en modo cocinado: Ctrl-C (0x03, el code o el byte 3 del puntero) vacía lo anterior, 0x04 se convierte en 0x00, IXON quita 0x11 y 0x13, y 0x15 borra la línea. Pasando las tramas reconstruidas por un pty del portátil con el termios por defecto y cambiando a raw con TCSANOW se obtienen las cinco colas idénticas: /tmp/claude-1000/s/364554157834/scratchpad/wf3/verif-s2/ptytest.py y hvui.py.
- La causa raíz está en el portátil. proxy.py:16-21 anula _reset_input_buffer, así que los bytes procesados en modo cocinado entre la apertura y el cambio a raw sobreviven alterados. El informe citaba el vaciado de pyserial como si ocurriera.
- La interrupción del HV tras un rebote es sistemática: aparece en 11 de 19 rebotes. Seis llegaron íntegras (cinco recuperadas como pausa gracias al arreglo del 16-dic 09:06Z y la de las 09:03Z, fatal antes del arreglo); en las cinco fatales el START llegó antes del modo raw. Por tanto, el 26 % de rebotes fatales es una carrera del portátil que se puede eliminar sin tocar el Mac. El disparador no está determinado: o el eco del modo cocinado devuelve al Mac lo que este envió, o es un efecto del USB de aura al reconectar.
- El experimento A ya se ejecutó el 18-dic a las 00:34Z, sin el «sí» explícito que exige la regla de GPU (HALLAZGOS.md:1358-1367). Fueron 30 min 34 s en etapa 3, y en total el GFX estuvo 2 h 43 min encendido (00:38:17Z–03:21:57Z, hasta un corte de luz) con 0 rebotes en el kernel. El plan debe darlo por hecho, con una sola muestra.
- Hubo otro rebote hoy a las 05:18:12Z (arranque 25). Se recuperó: la interrupción llegó 1,8 s después del reenganche y se trató como pausa.
- La coincidencia del rebote con las escrituras AXI tiene p≈0,42 % en los 32 s siguientes. La hipótesis «AXI provoca un rebote USB» sigue viva y debe medirse por el rebote, no por el WDT. Con R0 activo, un rebote en B2 o C ya no implicaría WDT ni pérdida de escrituras NTFS: es la razón principal para hacer R0 antes que cualquier prueba con escrituras.
- El REQ_NOP de R0 renegocia las características del proxy (disable_data_csums). Debe enviarse con el nop() normal de proxy.py para que el portátil y el Mac sigan de acuerdo en el modo de suma.
- Ya hubo un rebote simulado (USBDEVFS_DISCONNECT/CONNECT de 1,5 s, el 16-dic a las 08:43:39Z) y la sesión sobrevivió. La prueba 1b es factible, pero mientras no exista R0 cada rebote simulado tiene un 26 % de acabar en WDT; hacerla solo después de R0.
- Los punteros de los START tienen el byte 3 igual a 0x03 o 0x04, también en el de las 09:03Z (0x100038978c0). Cualquier START que llegue con el puerto aún en modo cocinado se destruye, porque el code 0x03 basta por sí solo.
- El __pycache__ de integration/agx-wddm-g16g lo generó el workflow initdata-g16 (mkadt.py a las 19:28:57.324 hora local, .pyc a las 19:28:57.392). Está ignorado por git. Para no escribir en repos hay que usar python -B; -I no basta.
- Permisos: según la memoria del proyecto, las pruebas de GPU exigen un «sí» a una pregunta cerrada. Lo necesitan B0-lab, B2-lab, D4/D6 y C, y también desplegar R0, porque obliga a reiniciar el vigilante y Windows.

## Revisión de la sonda G16

Veredictos: confirmado 10, incierto 2
- **incierto**: El motor accede a SGX sin comprobar el byte «powered» en dos sitios, contra su propio modelo de fallos. El hecho de código se confirma: set_generation (1665-1673) y stage_host_block (2116-2129) acceden a SGX sin lock PPL ni byte powered, y eso contradice FAILURE-MODEL.md:76-77. En mi caso G (powered = 0 tras el READY de InitData) el modelo de sim.c anota «SGX write at 0xd60000 while the firmware has the GPU powered down» y el motor termina con 0. Es plausible porque finish_globals habilita el reposo antes de la orden IDLE_POWER_OFF. Pero no se sabe si el bloque en SGX + 0xd60000 cae en el dominio que apaga el firmware, y no hay fuente Linux local para cotejarlo.
- **incierto**: La garantía de un solo uso depende de que el volcado del registro sea duradero. Se confirma el orden borrado, flush, comprobación y primer acceso MMIO (301-325, 402), y que los armados reales se hicieron en caliente (HALLAZGOS:1113, gpu-sesion2-armar.txt:9-17). Si ZwFlushKey es duradero en un StartDevice temprano del arranque no se puede decidir con lo disponible. Si el borrado falla, cada inicio vuelve a intentar consumirlo pero no toca hardware (devuelve ACCESS_DENIED).

### Respuesta revisada

Sí: la sonda G16 tiene defectos reales de ciclo de vida, de límites de espera y de evidencia. La sonda y su arnés solo existen en el árbol local (commits 32a4ba29 y 6384e3a0); origin/unified-windows trae otro motor, agxw_g16x_boot.

**Cómo lo comprobé.** Leí el código y escribí casos propios sobre sim.c sin modificar, en /tmp/claude-1000/s/364554157834/scratchpad/wf3/verif-g16cv/verif.c. Los binarios ya están borrados y no se generó ningún volcado.

**Defectos confirmados, de más a menos grave:**

1. **pump() no tiene plazo.** Con I2A_CONTROL sin EMPTY tras el READY de InitData, el motor hizo 5 millones de lecturas sin consultar el contador ni una vez y se quedó en la etapa 12. Afecta a la etapa 9 y a todas las que usan poll_once (12 a 15); ninguna se ha ejecutado en el Mac. FAILURE-MODEL.md:125 dice lo contrario.

2. **IDENTITY escribe GFXCAXI2AF antes de validar.** Las dos escrituras van antes de la identidad y de admit_cold:
   - con una identidad errónea se rechaza después de 2 escrituras SGX;
   - tras un corte en 7, la siguiente carga escribe AXI2AF otra vez y luego da BUSY;
   - la traza no guarda el valor previo; reserved0 (desplazamiento 92) y reserved1 (156) sirven sin cambiar los 648 B.

   Ese orden está declarado como intencionado (FAILURE-MODEL.md, punto 10) y la prueba stop-identity exige exactamente 2 escrituras, así que moverlo exige cambiar esa prueba. Que la identidad se lea sin AXI2AF es inferido: lo apoyan la lectura del proxy con 0 escrituras (gpu-power.json) y el precedente G15C. El valor de AXI2AF nunca se ha medido.

3. **La evidencia solo se escribe al final y se pisa.**
   - Si el equipo se cuelga dentro de StartDevice, no queda nada de esa sesión.
   - Cada inicio sin armar reescribe el Outcome y deja la traza anterior; ya se vio en gpu-sesion2-armar.txt:5-7.
   - Un armado rechazado por el marcador, o por un borrado que falla, deja un Outcome idéntico al de un inicio sin armar.
   - Un fallo de mapeo sustituye la traza por 648 ceros.

4. **Un corte en BOOTSTRAP no se puede deshacer.** Quedan escritos TTBAT[0], L2[0], root[2] y el handoff. Mientras esa DRAM no se limpie, toda carga con corte en 5 o más da BUSY (detalle 0x100), y con corte en 3 no se detecta nada. Si la DRAM sobrevive a un reinicio es desconocido. Deshacerlo debe restaurar la instantánea previa, no poner a cero.

5. **StopAfter y Flags se validan tarde.** El armado y el marcador se consumen y todo se mapea antes de validar StopAfter; Flags no se filtra. «0 = READY» no es un descuido: es un contrato documentado en el INX, en el KMD, en FAILURE-MODEL.md (punto 27) y en gpu.cmd, que arma «gpu:0». Hoy basta ese token para arrancar el firmware, y rechazar el 0 obliga a cambiar gpu.cmd.

6. **Fugas en cada salida armada:**
   - 40 464 B de pool;
   - 9 mapeos, 66 804 KiB (unos 65,2 MiB);
   - desde GRAPH, 60 asignaciones contiguas (2 704 KiB) con el puntero base perdido.

   Ocurre una vez por arranque, salvo que falle la creación del marcador: falla en abierto y la sonda sigue.

7. **Fallo de energía a medias.** Con Flags bit 0, si PS no llega a F, TVM y PS quedan escritos sin restaurar y los campos after quedan a 0. Corrección al informe: status y detail sí llevan el PS final.

8. **División por ticks_per_us antes de validarlo.** En el host da SIGFPE. En el Mac (clang-cl, aarch64) lo probable es ERR_ARGUMENT, porque una división entera entre 0 da 0 sin trampa. No es alcanzable con CNTFRQ de 1 GHz.

**Sin decidir:**
- **Acceso a SGX sin comprobar el byte powered** en set_generation y stage_host_block. Contradice FAILURE-MODEL.md:76-77 y el simulador lo marca, pero el efecto en el hardware es desconocido.
- **Durabilidad del borrado del armado** si StartDevice corre durante el arranque. Todos los armados reales se hicieron en caliente.

**Lo que está bien:**
- sin armar no se toca ningún registro;
- el armado se borra y se vuelca antes del primer acceso;
- el IRQL se comprueba;
- dos StartDevice no pueden ejecutar ambos;
- GPU0 no tiene IRQ ni _PS0/_PS3;
- los anillos de recepción caben en sus objetos.

Dos matices: ppl_acquire gira sin dormir hasta 100 ms y tx_send hasta 1,5 s (aceptable en PASSIVE). Y «31 s» no es una cota estricta, porque el tope de iteraciones permite unas 100 veces el plazo si el contador se congela.

**Pruebas existentes, reproducidas aquí:**
- simulación 111/111 con ASan y UBSan;
- agxw-startmode, 86 comprobaciones;
- kernel-safety, 145 fuentes.

En el oráculo, con LeakSanitizer fallan el caso base codificado y 33 de los 47 rechazos, por las fugas de replay.c:153 y :197. Sin rustc no hay comparación con Rust. No hay pruebas de host del KMD ni casos de corte en 7 o más, recarga, buzón atascado o valores de registro.

**Contexto:** el «cuelgue» tras la sesión 2 se reatribuyó el 18-dic a un rebote USB seguido de WDT (pendiente de verificador), y el experimento A pasó 30 min. Ningún defecto de código lo explica, y no debe presentarse como un cuelgue duro del SoC.

**Pendiente en el Mac:** nada se ha tocado. Cualquier lectura o etapa en el Mac exige que el usuario esté delante y diga sí a una pregunta cerrada.

### Omisiones

- winpe/steps/gpu.cmd:19-21 y 94 arma «gpu:0» (StopAfter 0 = READY, es decir, RUN y firmware con DMA) con un solo token de J773GSTEPS. Es el camino de más riesgo y no se menciona. Rechazar el 0 en el KMD obliga a cambiar gpu.cmd, el INX y FAILURE-MODEL, punto 27.
- El «cuelgue» tras la sesión 2 se reatribuyó el 18-dic (HALLAZGOS, entrada de las 00:30Z, y encargo/gpu-primera-pasada.md, sección CUELGUE, pendiente de verificador) a rebote USB, silencio del proxy y WDT, no a un cuelgue del SoC. El experimento A (30 min en etapa 3 con GFX encendido) pasó. El informe lo sigue presentando como «cuelgue duro de causa sin atribuir».
- El marcador de una vez por arranque falla en abierto: AgxwClaimUptimeMarkerNamed (AppleAgxWddmProbe.c:373-388) devuelve FALSE si ZwCreateKey falla y la sonda sigue. gpu-05 ya lo había anotado.
- FAILURE-MODEL.md, punto 10, y la comprobación stop-identity de sim.c (exactamente 2 escrituras SGX) fijan el orden AXI2AF antes de la identidad. Mover las escrituras exige cambiar esa prueba. Que se pueda leer la identidad sin AXI2AF es inferido y nunca se ha medido el valor de AXI2AF.
- replay.c también pierde las 31 imágenes (línea 197). Con LeakSanitizer falla ya el caso base codificado (código 1), así que liberar solo el ADT no basta.
- Esperas activas: ppl_acquire gira sin dormir hasta 100 ms por llamada y se invoca en cada check(), y tx_send encadena KeStallExecutionProcessor(2) hasta 1,5 s. El tope de iteraciones de expired() es plazo/paso×100+1000, unas 100 veces el plazo si el contador no avanza.
- En el Mac, ticks_per_us = 0 no provocaría trampa: clang-cl para aarch64 y UDIV entre 0 da 0 (inferido). El SIGFPE solo ocurre en el host.
- Erratas: 66 804 KiB son 65,2 MiB, no 66,8 MiB. La carpeta de minidumps tiene otros 26 ficheros de tareas anteriores, no cuatro; mis pruebas no añadieron ninguno.

## USB4 nativo

Veredictos: confirmado 16

### Respuesta revisada

**Parcialmente.** El enlace del trasero 1 sí es USB4 real: router Apple 05AC:200E ↔ caja ASM2464, en CL0, Gen 3 y un solo carril. Pero solo es un túnel PCIe estático que aura monta antes de arrancar, guiado desde el portátil. Windows no tiene host router USB4 ni gestor de conexiones: ve una raíz PCIe (PCI1) con el NVMe, y no hay conexión en caliente ni túneles USB3/DP. «Añadirlo» no es instalar un INF. Hace falta trabajo nuevo en aura, Mu y Glass, y el puerto del disco de arranque tiene que quedar fuera.

**Estado real hoy (confirmado)**
- **Arranque.** El portátil, por el cable del proxy en el trasero 2, ejecuta usb4_m6.sh. Este lanza una a una las 10 etapas del servicio C de aura (portador 0016, j773g_usb4.c) sobre port-usb-c-1 (acio0/atc-phy0/apciec0/hpm0). Tardan unos 3,8 s (en el arranque 24, 3,76 s sumadas).
- **Cadena resultante.** 106b:1017 → 1b21:2463 ×2 → NVMe 1987:5018. aura deja un registro U4NV de 48 B y el lanzador lo mete en /chosen. Mu publica \_SB.PCI1 (PNP0A08, segmento 1, sin _OSC, _PRT ni métodos de energía) y Windows arranca con pci.sys y stornvme.
- **Uso del router.** Solo se usa su adaptador PCIe; el de USB3 y los dos DP IN quedan libres. Medida de M2: LANE_ADP_CS_1 = 0x4814001c, es decir CL0, Gen 3, anchura 1 (20 Gb/s). El servicio C no tiene código de agregación de carriles.
- **Controladores HPM.**
  - hpm0: la etapa 2 lo lee por SPMI (WAKEUP, selectores y lecturas, sin 4CC). Después ya nadie lo toca.
  - hpm1: es el puerto del proxy y no se toca.
  - hpm3: recibe un único USBw al arrancar.
- **Con Windows en marcha.**
  - El M3 del ACIO sigue solo y nadie atiende el NHI ni el router; la orden de proxy contesta U4_OWNED.
  - Sigue vivo el hipervisor de aura, enlazado con el portátil, que alimenta un watchdog de 178 s cada 40 s.
  - Sin el portátil hoy no hay túnel: el Stage 2 autónomo (usb4=rear1) está preparado pero no instalado.
- **DART y DMA.** dart-apciec0 tiene el SID 1 en identidad sobre toda la DRAM, y los streams 253/255 en bypass para las MSI. Windows no gestiona ese DART: el NTAS0011 instalado es el de la radio. Solo caja y SSD de confianza.
- **Sin recuperación en caliente.** No hay conexión en caliente, suspensión ni retirada: desenchufar la caja con Windows encendido es perder el disco del sistema.
- **Estabilidad.** Hay sesiones de hasta 368 min, y ningún fin de sesión se atribuye al disco o al túnel (los dos 0x109 del 15-dic fueron de PatchGuard). Aun así hay unos 32 fines «sin motivo» y un cuelgue del SoC sin causa (17-dic, 05:01Z).

**Qué ve Windows**
- Volcado PnP del 15-dic (77 dispositivos): ningún USB4, Thunderbolt ni host router. El árbol es PCI1 → 106b:1017 → 2 × 1b21:2463 → 1987:5018 (stornvme) → disco.
- Inventario y manifiesto del 17-dic: 7 paquetes del proyecto, ninguno de ellos AppleUsb4, AppleTypeC ni AppleUsb4Net, y ningún dispositivo con problema.
- Desde el 15-dic han aparecido PCI0 (Wi-Fi, BT, Ethernet) y XHC0/XHC2/XHC3, así que hace falta un volcado PnP de hoy: es de solo lectura, pero necesita tu permiso.
- Mu no publica TYPC ni USB4 en J773g: su tabla solo tiene J813, J815, J516c y J514s.

**Qué hay en Glass**
- **Qué es.** AppleTypeC (ACE3 por SPMI, ATCPHY, PIPEHANDLER) más AppleUsb4 (PMGR, reset de CIO, RTKit del M3, DART, NHI, gestor de conexiones propio, túnel USB3, saltos PCIe, XDomain/TBIP) más AppleUsb4Net. Es un gestor de plataforma, no la pila inbox de Microsoft.
- **Árbol local.** Solo tiene perfiles para T8142 y T603x; con 0x8132 no carga. Además, AppleTypeC.c no compila: hay un literal partido en las líneas 1084-1085.
- **Upstream (67e1a590).**
  - Glass trae un `case 0x8132` nominal. AppleUsb4 elige el perfil T8142 o el T6031, pero ninguno coincide con el reset de CIO medido aquí (0x380780000+0x8, REQ en el bit 0, BUSY en el 16). AppleTypeC usa un mapa de HPM que no es el de J773g.
  - Mu upstream no tiene placa 0x8132 y su síntesis desde el ADT se saltaría este Mac (IRQ ≥ 1020; atc-phy con 4 reg y el core en reg[2]).
  - El README upstream excluye los M4.
- **Lo que no existe en ningún árbol.** No hay túneles DP ni exposición a pci.sys de túneles gestionados por AppleUsb4: la única exposición es la PCI1 estática local. AppleUsbDwc3 es un esqueleto; el USB lo lleva usbxhci inbox.

**Riesgo principal**
Si AppleTypeC o AppleUsb4 llegan a ver el puerto 0:
- AppleTypeC, al iniciarse, despierta el HPM, puede mandar SSPS y fuerza un ciclo de potencia del ATCPHY.
- AppleUsb4 arranca el ACIO desde cero: PMGR, reset de CIO, M3, dart-acio, anillo 0, rutas y dart-apciec.

Cualquiera de esos pasos corta el túnel del que cuelga C:, y ningún árbol tiene forma de adoptar un túnel vivo. Lo he deducido leyendo el código; no se ha ejecutado.

Los dos controladores ya traen una defensa, GuestPortMask: los puertos fuera de la máscara no se tocan y sus IOCTL START/STOP se rechazan. Debe excluir el puerto 0 (disco) y también el 1 (proxy).

Pero la máscara no basta, porque varios recursos son comunes a todos los puertos: el registro de reset de CIO, la página 0x38079c000 (dentro del PMGR, la usan unos 20 DART), la página SPMI 0x388908000 y el banco MSI 1506 (apciec0/1/3 y PCI0). Tocar el trasero 4 puede afectar al disco, y un SError tumba el SoC, con posible pérdida de escrituras NTFS recientes.

**Requisitos de Microsoft**
En el árbol solo consta una frase: la pila USB4 inbox espera un NHI enumerado por PCI y conforme a la especificación. Todo lo demás hay que verificarlo en la documentación oficial de Microsoft:
- cómo se enlaza el controlador de host router;
- _OSC para USB4/PCIe nativo y propiedades _DSD de los puertos;
- D3/RTD3;
- protección DMA del kernel en ARM64;
- si admite un gestor de conexiones o un NHI de terceros;
- la ruta UCM/UCSI para Type-C.

**Plan por hitos**
0. **Host, sin autorización.** Ficha de hardware T8132/J773g sacada del servicio C y del ADT, con pruebas de contrato que fallen ante los supuestos de upstream (IRQ, reg de atc-phy, reset de CIO, mapa de HPM).
1. **Host: vallas.**
   - GuestPortMask sin los puertos 0 y 1.
   - Glass rechaza los puertos del firmware y no fuerza el ciclo del PHY al iniciarse.
   - Las páginas compartidas se median, no se desmapean.
   - La valla de etapa 2 del puerto 0 se aplica después de que Mu lea dart-apciec0.
   - Simulación MMIO que exija cero escrituras en esas ventanas.
2. **Mac, contigo delante.** Prueba física de typec-02 en el trasero 4: desenchufar y enchufar el teclado. Aviso: su perfil quita drd0, así que mientras dure desaparecen XHC0 y el códec de audio USB.
3. **AppleTypeC en modo observación** en el trasero 4. Ese modo hay que programarlo primero; hoy no existe.
4. **USB 3 y orientación** en el trasero 4 (medir los valores de PIPE 0x08 y 0x11).
5. **AppleUsb4 en el trasero 4** con un segundo dispositivo USB4. Riesgo medio, y no queda acotado al puerto 4 (recursos compartidos, SError).
6. **Túnel USB3** a través de un dock.
7. **Raíz PCI con conexión en caliente** para apciec3, repartiendo MSIMAP para no pisar las MSI del NVMe (1506..1516).
8. **DP:** después de la GPU/DCP.
9. **Documental, con red:** la ruta de la pila inbox de Microsoft (NHI PCI emulado).

El puerto de arranque sigue estático y en manos de aura.

**Requieren tu autorización**
- Instalar o cargar cualquier controlador en Windows.
- Cambiar el portador, el Mu o windows-siempre.env.
- Parar tu sesión o mover periféricos (typec-02, segundo dispositivo USB4).
- Cualquier prueba sobre el trasero 1, incluida la agregación a 40 Gb/s.
- Escrituras nuevas al HPM.
- Ejecutar el volcado PnP en tu Windows.
- Instalar el Stage 2 autónomo, porque cambia el modo de arranque del Mac.

### Omisiones

- Dependencia del portátil: las 10 etapas las dispara el portátil una a una por orden de proxy (usb4_m6.sh:55-71) y el lanzador mete el U4NV. Durante Windows el portátil alimenta un watchdog de 178 s cada 40 s (vigil.jsonl del arranque 24: 250 alimentaciones). El Stage 2 standalone usb4=rear1 está «preparado, NO instalado» (HALLAZGOS.md:425-426). Hoy, sin portátil no hay ni túnel ni Windows desde el Corsair.
- hpm0 sí se lee en cada arranque, antes del invitado: WAKEUP y selectores por SPMI más lecturas de MODE, STATUS, DATA_STATUS y USB4_STATUS, sin 4CC (j773g_usb4.c:336-365). La frase «hpm0 no se lee ni se escribe» solo es cierta después de entrar el invitado.
- Recursos compartidos entre puertos. (1) Un único registro de reset de CIO en 0x380780008, dentro de la página PMGR 0x380700000+0xcc000; solo se han medido los bits del puerto 0. (2) La página 0x38079c000 es reg[1] de dart-acio0/1/3, dart-apciec0/1/3 y de unos 20 DART más (USB, DCP, radio…). (3) La página SPMI 0x388908000 la comparten hpm0, hpm1 y hpm3. (4) apciec0/1/3 tienen todos msi-vector-offset 1506 y 512 vectores, y PCI0 y PCI1 ya comparten el banco 1506+96 de AicHal (el NVMe usa 1506..1516). Consecuencias: el «riesgo acotado al puerto 4» no está demostrado; la valla de etapa 2 no puede desmapear esas páginas sin mediarlas; y el hito 7 tiene que repartir MSIMAP y vectores para no pisar las MSI del disco (el 0x7B de M7 vino justo de MSI perdidas).
- GuestPortMask ya existe en AppleTypeC y AppleUsb4: los puertos fuera de la máscara se ignoran y sus IOCTL se rechazan. La valla 1 consiste en rellenar esa máscara, y debe excluir el puerto 0 (disco) y también el 1 (hpm1/atc-phy1, cable del proxy). Un ciclo de potencia del PHY del puerto 1 cortaría el enlace del HV con el portátil.
- Mu lee dart-apciec0 antes de ExitBootServices (TTBR del SID 1; en la variante m7d también escribe TTBR y FLUSH_ALL: J773gUsb4NvmeDxe.c:176-183,425), y escribe AON_GEN y el DWC3 de usb-drd0, el puerto del túnel. La valla de etapa 2 sobre el puerto 0 tiene que aplicarse después de EBS o dejar pasar esos accesos; si no, el resultado es 0x7B.
- Mapa de HPM de upstream para 0x8132: el perfil T6031 pone puerto 2 = USID 0x08 en el bus 1 y el puerto 3 ausente. En J773g, hpm3 (USID 0x8) está en el índice 3 y en nub-spmi-a0, igual que hpm0 y hpm1. Es un supuesto más que no cuadra.
- Antecedente mal atribuido en los pendientes: el 0x109 «con tablas DART cambiadas en caliente» lo descartó la propia bitácora; fue PatchGuard, por el parche tardío del vector EL0, y también salió con m7c (HALLAZGOS.md:477-482). Cambiar tablas DART en caliente sigue sin validarse (HALLAZGOS.md:470-473), pero no hay ningún 0x109 que lo demuestre.
- La lista de requisitos no menciona la ruta inbox de Windows para Type-C (USB Connector Manager / UCSI, UcmCx) como posible alternativa a AppleTypeC para conexión en caliente y orientación. No consta en ningún árbol: verificar en documentación oficial de Microsoft.
- La prueba de typec-02 usa un perfil (typec usb2:drd3) que quita drd0. Mientras dure, desaparecen XHC0 y el USB Audio CODEC del concentrador de la caja (HALLAZGOS.md:1268). Hay que rebasarlo sobre usb2:drd0,drd3 o avisar al usuario.
- Hito 3 («AppleTypeC en modo observación»): ese modo no existe en ningún árbol. D0Entry siempre manda WAKEUP y posiblemente SSPS y fuerza la reconfiguración. Antes de pedir autorización para instalar hace falta código nuevo con pruebas de host.
- Redacción de la respuesta: «Ningún árbol expone a pci.sys los dispositivos PCIe tunelados» contradice la PCI1 estática local, que sí expone el NVMe. Debe decir «los túneles gestionados por AppleUsb4».
- El README de AppleUsb4 («Not implemented: … XDomain, DP/PCIe tunnel management») y los documentos de Glass para J773g están desfasados respecto al código y al estado real. No sirven como fuente de capacidades para la documentación pública.

## Jack: micrófono y nivel de salida

Veredictos: confirmado 13, incierto 2, refutado 1
- **incierto**: La cadena digital de salida no pierde nivel ni calidad. Comprobado:
- Formato y conversión: copia de 32 bits, 24 bits con <<8, 16 bits con <<16, y s32_to_low24 con extensión de signo.
- 8 B por trama, 480×4 periodos; solo formatos PCM enteros.
- 0xED: el enum de Linux pone DACA en los bits 3:0 y DACB en 7:4, con valores {0,7,13,14}, así que CH1→DACA y CH2→DACB.

Pero el titular choca con el propio hallazgo del limitador. Con el valor instalado (19), la cadena digital sí pierde calidad (THD de hasta el 6,7 % en graves fuertes), y con refuerzo el byte descartado ya no es cero (truncado despreciable). «Es igual que coS de macOS» es inferido. El driver no envía apmcaconfig 701, y en el altavoz ya apareció una divergencia sin explicar (6 palabras por trama frente a 1). Solo es cierto sin matices con T8132DacHalfDb ≤ 0. La evidencia funcional («se escucha normal», estéreo correcto, velocidad correcta) descarta errores gruesos de alineación.
- **incierto**: El DAC a 0 dB ya es el máximo que usa macOS. Decodifiqué el control 306: 'vlme' en 'outp', inicio −114,0 dB, 0,5 dB por paso, 228 pasos y valor 228, o sea 0 dB. El control 368 'inpt' va de −6 a 0 dB en pasos de 0,125 y está a 0. Eso confirma el rango y que estaba al máximo. Que ese control corresponda al registro DAC_VOL=0x000, sin otra ganancia ni modo de escala completa, es inferido: no hay traza I2C de macOS. Hay propiedades privadas sin interpretar, como outputArrayCal.
- **refutado**: La queja de volumen se hizo de oído, con tonos de prueba. El enunciado recoge que con T8132DacHalfDb=0 y Windows al 99 % el usuario dijo que sonaba muy bajo, pero «así deberían sonar … porque así se escuchaban antes». Eso es una comparación con macOS, subjetiva, y apunta a paridad. El informe la omite y afirma que no hay comparación. Además, la cita de las 23:30Z con «tonos de prueba y ventilador» era sobre el altavoz (REGISTRO:81, HALLAZGOS:1337); lo de los auriculares iba de pasada, así que atribuirla a tonos de prueba no está demostrado.

### Respuesta revisada

MICRÓFONO DEL JACK
«Micrófono (Apple AOP Audio)» es la entrada cin del CS42L84, es decir, el polo de micrófono de un auricular de 4 contactos. El Mac mini no tiene micrófono interno.

La parte digital transporta datos: ADC → ASP TX CH1 → MCA ciS → ADMAC RX ch5 → low24_to_s32 → ACX mono a 48 kHz. Capturó diafonía con SNR de 79–90 dB.

Pero el driver T8132 nunca polariza ni detecta el micrófono:
- no escribe MISC_DET_CTL 0x1474 (HSBIAS), ni 0x1812, 0x1811 ni 0x1813;
- no lee 0x1288 ni 0x147D;
- su init (el J804 compartido) omite el reposo HS que hacen Linux y el init J414s (0x1812=F3, 0x1811[F0]=20, 0x1813|=1).

Sin 2,7 V un electret no da señal. Eso cuadra con el fondo de −95 dBFS y con hs_det_status2=0xd0 («abierto») leído por el proxy con los auriculares puestos. macOS sí detectó en este Mac micrófono y botón. La ganancia analógica actual es de +6 dB según la escala de Linux (PGA de −12 a 0 dB, preamp 0/10/20 dB).

Cambios propuestos (ninguno aplicado):
- **M1:** reposo HS en el init de T8132 (F3, SET=2, pinza, HSBIAS 0 V).
- **M2:** detección como Linux (fase 1, 50 ms, fase 2, 50 ms, leer 0x147D, PDN=1, y 2,7 V solo si el estado es 2; revertir en cualquier otro caso y al parar).
  - Depende de M1 y nunca debe ir sin él.
  - Mejor hacerla antes de ADMAC/PWRD, para no dejar el DMA corriendo bajo CtrlLock.
  - No conmutar HS3/HS4 con cout sonando.
- **M3:** ganancia del micrófono por registro.

El botón no lo implementa ni Linux; es trabajo aparte. Hasta validar M1 y M2:
- dejar T8132EnableCin=0 por defecto;
- corregir T8132-AUDIO.md:8, que da cin por funcional.

SALIDA
Con T8132DacHalfDb ≤ 0, la cadena digital no pierde nivel:
- copia exacta, conversión a 24 bits bajos con signo, 8 B por trama;
- 0xED lleva CH1 a DACA y CH2 a DACB, sin mezcla;
- el DAC a 0 dB es el máximo seguro, porque el chip admite +12 dB pero recortaría.

Con 19 sí pierde calidad. El limitador (ataque instantáneo, ventana de 1 ms, liberación de unos 43 ms, tope −0,35 dBFS) da, comprobado con el código real:
- THD del 3 % a 100 Hz y del 6,7 % a 50 Hz a 0 dBFS;
- escalones de ganancia por muestra de hasta −9,8 dB en transitorios abruptos.

El refuerzo no sube el pico, pero sí la sonoridad media:
- +9,5 dB por debajo de −9,85 dBFS;
- compresión entre −9,85 y 0 dBFS (+5,65 dB a −6 dBFS);
- unos +4,2 dB en ruido rosa con pico de −1 dBFS.

Ganancia de macOS:
- Lo comprobado es que su control de volumen (−114 a 0 dB) estaba al máximo.
- Que equivalga a DAC_VOL=0 es inferido.
- El usuario dijo que en Windows sonaba como antes en macOS, así que no hay ningún indicio de un modo analógico que falte. Lo que pide supera a macOS.

Opciones, solo tras medir:
- O1: leer 0x3000, 0x3001 y 0x3020. Es inocuo en sí, pero exige compilar e instalar el driver o abrir una sesión de proxy.
- O2: máscara 0x03 en HP_VOL_CTL.
- O3: limitador de 5 ms con rampa. Menos distorsión, pero menos sonoridad (+2,7 dB).
- O4: FRZ_CTL alrededor de las escrituras de volumen.

Nada de modos de alta tensión ni ganancia positiva del DAC. El valor por defecto público de T8132DacHalfDb debe quedarse ≤ 0.

EN EL MAC, con un sí del usuario y sin el altavoz en uso:
- medir los Vrms a −20 y 0 dBFS (0 y 19) frente a macOS al máximo, con carga o con los auriculares fuera de la cabeza;
- leer los registros del códec;
- probar M1 y M2 con el auricular del usuario;
- trazar las escrituras I2C1 a 0x4b de macOS bajo el hipervisor.

### Omisiones

- El usuario dijo que los auriculares sonaban como en macOS («así se escuchaban antes»). Con eso no hay motivo para suponer un modo analógico que falte. Lo que pide (unas 3 veces más) supera a macOS. O2/O6 podrían dejar el jack por encima de macOS, lo cual es un riesgo para el oído. Primero hay que medir, y por defecto no hay que tocar ningún modo de salida.
- Decir «riesgo para el oído: ninguno porque el pico no sube» se queda corto. La exposición depende de la potencia media, no del pico. El refuerzo 19 sube la sonoridad hasta +9,5 dB en material bajo y unos +4 dB en música comprimida al máximo de Windows, y el pico máximo sigue siendo el mismo.
- El peor escalón de ganancia por muestra es −9,84 dB (todo el refuerzo), no −2,1 dB. Lo comprobé con un impulso sobre un tono de 200 Hz a −20 dBFS usando el código real.
- O3 baja todavía más la sonoridad útil del refuerzo con ruido rosa (de +4,2 a +2,7 dB). Va en contra de lo que pide el usuario y hay que presentarlo como un intercambio entre calidad y volumen.
- La dependencia M1 → M2 debe ser explícita y comprobarse en las pruebas de host. La fase 1 pone HSBIAS a 2,7 V antes de tocar el conmutador. Sin el reposo F3, el conmutador queda en su valor de reset, que se desconoce, y la polarización podría acabar en el retorno de los auriculares. M2 no debe publicarse nunca sin M1.
- M2, tal como está propuesto, mete al menos 100 ms de espera bajo CtrlLock después de PWRD, con el ADMAC RX ya armado. Es más limpio hacer la detección (solo I2C del códec) antes de ADMAC_CONFIG/PWRD. Si el altavoz suena con cin (está permitido), hay que probarlo: ya hubo un LEASE con lazos de jack y micrófono mientras sonaba el altavoz.
- No se trata la detección del botón del auricular, aunque la pregunta la pide y macOS dio button=Yes. Linux tampoco la implementa: detect_hs e irq_thread solo informan HEADPHONE/HEADSET, sin BTN. Hace falta trabajo aparte (ring sense o IRQ gpio 98) y en Windows no existe ninguna vía HID.
- La documentación anuncia soporte no demostrado: T8132-AUDIO.md:8 dice «The installed 0013e jack endpoints cout/cin work on Windows». Además, T8132EnableCin vale 1 por defecto y publica un micrófono que no puede captar voz. Para el repo público: corregir el documento y poner EnableCin=0 por defecto hasta que M1+M2 se validen.
- Fijar en el INX un valor positivo (refuerzo) por defecto para el repo público sería publicar algo sin verificar eléctricamente. El valor por defecto público debe quedarse ≤ 0 hasta la medida comparada.
- «O1 sin riesgo» es demasiado optimista. La lectura I2C es inocua, pero llegar a ella exige una compilación e instalación nueva del driver (que ya ha tenido abortos en BAN2TX/BAN2RX) o una sesión de proxy. Necesita el sí del usuario y que el altavoz no esté en uso.
- El runner del proxy (C5, t8132_jack_mic.py) tampoco polariza el micrófono. Ninguna prueba anterior del micrófono pudo captar voz y ninguna sirve como validación acústica. La lectura de hs_det_status2=0xd0 (HALLAZGOS:696) lo confirma.
