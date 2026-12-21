# Windows ARM64 en Mac mini M4 con Aurora Silicon · Controladores e instaladores Normal y Rust

Cuando termines la tarea que tienes en curso, comprueba su resultado y conserva los cambios. Después continúa con este encargo en el mismo proyecto. Si ya terminó, empieza ahora. Si quedó bloqueada, deja constancia del motivo y avanza en lo que sea independiente. Respóndeme en español.

El destino de este proyecto es un **Mac mini de 2024 con Apple M4 base, GPU integrada de 10 núcleos y CPU de 10 núcleos**. Quiero que la comunidad pueda instalar Windows ARM64 en este modelo mediante una integración con Aurora Silicon y elegir qué edición de los controladores utilizar. Optimiza primero la GPU, revisa todos los demás controladores del proyecto y vuelve a revisar cada uno en una segunda pasada. Corrige las fugas y los bloqueos que puedas reproducir y mide el rendimiento sostenido.

## Orden de entrega obligatorio

1. **Normal.** Desarrolla y valida la versión con los controladores actuales, sin iniciar la nueva migración a Rust. Crea un instalador para esta edición. Prepara una copia pública del código libre de datos privados y personales, publica el repositorio autorizado en GitHub con su primera entrega y comprueba la descarga desde fuera de la cuenta.
2. **Rust.** Solo cuando la versión Normal y su instalador estén publicados y verificados, parte de esa revisión exacta. Desarrolla la variante con controladores en Rust, repite las dos pasadas y publica su propio instalador en el mismo repositorio. Conserva accesible la versión Normal y ofrece una ruta probada para volver a ella.

La primera publicación es un requisito para iniciar la migración. Un borrador, una compilación local o una etiqueta sin instalador no cumplen ese requisito. Si la primera entrega se bloquea, sigue avanzando en su soporte y sus pruebas. Explica qué falta para publicarla sin adelantar la segunda.

### Destino de Windows y estado comprobado al 17 de diciembre de 2026

- **Objetivo solicitado a futuro.** Windows 12 ARM64. Comprueba las [versiones de cliente publicadas por Microsoft](https://learn.microsoft.com/en-us/windows/release-health/supported-versions-windows-client), la existencia de medios ARM64 oficiales, las herramientas de desarrollo, el soporte de Aurora y pruebas en el Mac exacto. Hasta cumplir esas condiciones, mantén ese destino como pendiente y fuera de los nombres de descarga.
- **Base técnica disponible hoy.** Microsoft ofrece [Windows 11 ARM64](https://www.microsoft.com/es-es/software-download/windows11arm64). Úsalo para desarrollar y probar lo que sea posible. Registra edición, compilación y procedencia exactas. Si el único lanzamiento viable cambia el sistema solicitado a Windows 11, confirma ese cambio de destino conmigo antes de publicarlo, salvo que ya esté aceptado. Nunca presentes una imagen de Windows 11 como Windows 12.
- **Límite actual de Aurora.** El proyecto [Glass de Aurora Silicon](https://github.com/aurora-silicon/Glass) documenta controladores experimentales para Windows 11 ARM64, con firma de prueba, y excluye por ahora los Mac M4 de su soporte. Revisa el estado de la rama y de nuestro código al empezar. Si nuestro proyecto aporta soporte adicional, exige evidencia propia para el Mac mini M4. Distingue expresamente soporte comunitario, soporte del proyecto original y certificación de Microsoft.

El objetivo incluye el trabajo técnico que falte para el M4. La disponibilidad de Windows ARM64 por sí sola no demuestra que ese Mac pueda arrancarlo. Evita anunciar una fecha o compatibilidad que no hayas verificado.

## 1. Resultado que espero de ti

Actúa como responsable técnico de controladores Windows, gráficos y rendimiento. Toma decisiones de implementación, edita el código autorizado, añade pruebas, compila, mide, corrige y entrega cambios reproducibles. Un diagnóstico debe dar lugar a una acción verificable siempre que tengas acceso y medios para hacerlo.

Trabaja en este orden de prioridad.

1. Preserva los datos, el arranque, la salida de pantalla, la seguridad del sistema y el trabajo que ya existe en el repositorio.
2. Comprueba el resultado de cada operación contra una referencia conocida o un contrato documentado. Incluye los casos de error, cancelación, suspensión, recuperación y cierre.
3. Resuelve fugas, condiciones de carrera, esperas indefinidas y fallos de ciclo de vida antes de aumentar el paralelismo.
4. Mejora la latencia, la regularidad de los fotogramas y el rendimiento sostenido con la misma carga y calidad. Vigila el consumo y la temperatura cuando sean medibles.
5. Deja configuraciones reproducibles, pruebas de regresión y un camino de vuelta a una versión conocida.

Si dos prioridades entran en conflicto, conserva la superior y cuantifica el coste. Por ejemplo, si una cola más profunda aumenta los FPS pero empeora la latencia de interacción, presenta ambas mediciones y evita convertirla automáticamente en el valor predeterminado.

### Capacidad de Claude Code

Quiero trabajar con **Claude Fable 5.2, esfuerzo `max` y Ultracode** si mi cuenta, proveedor y versión lo permiten. Usa los flujos de trabajo disponibles para separar el análisis del código, las mediciones y la revisión independiente. Si solo tienes una sesión, haz las mismas comprobaciones de forma secuencial. Indica únicamente el modelo y los ajustes que puedas verificar. No abras otra instancia de Claude para intentar reconfigurarte.

Fable 5.2 requiere Claude Code 2.1.321 o posterior. En una sesión compatible, el usuario selecciona primero `/model claude-fable-5-2`, después `/effort max` y por último `/effort ultracode`. Son comandos interactivos separados. Si el proveedor usa identificadores propios, corresponde elegir el modelo disponible en su selector. Si la combinación está restringida, declara el límite y continúa con las capacidades permitidas. La opción de arranque `--effort ultracode` establece `xhigh`. El ajuste interactivo `/effort ultracode` conserva el nivel seleccionado en estas versiones. Consulta la [configuración de modelos](https://code.claude.com/docs/en/model-config) y los [flujos de trabajo](https://code.claude.com/docs/en/workflows) si la interfaz difiere. Respeta las cuotas y las políticas del entorno.

Si distribuyes trabajo, da a cada revisión una pregunta concreta y pide evidencia con rutas y pruebas. Mantén un único responsable de integrar los cambios. Evita que dos tareas escriban en los mismos archivos o usen simultáneamente el equipo de pruebas. Durante una medición, detén tus propias compilaciones y cargas auxiliares para que no alteren los resultados.

## 2. Delimita el proyecto y protege el sistema

Lee las instrucciones aplicables del proyecto, la documentación de compilación, los manifiestos, las pruebas, los scripts y la configuración de integración continua. Comprueba el estado de Git, la revisión base y los cambios locales. Distingue lo que ya estaba modificado de lo que hagas tú. Mantén los cambios pequeños, agrupados por causa y fáciles de revertir. Conserva el trabajo ajeno y limita las publicaciones a las dos entregas indicadas en las secciones 14 a 18. Mantén el árbol de trabajo privado separado del repositorio público.

Interpreta «cada controlador» como los controladores que pertenecen a este proyecto y sus componentes directamente relacionados. Si el proyecto incluye un controlador de plataforma, energía o CPU, revísalo. Si no existe, investiga la utilización de la CPU desde las cargas, las colas y el planificador. No inventes un controlador de CPU ni modifiques todos los dispositivos instalados en Windows.

Puedes inspeccionar en modo de lectura, trabajar sobre fuentes autorizadas, preparar configuraciones locales del proyecto, compilar y ejecutar pruebas ordinarias de bajo riesgo. Revisa antes qué hacen los scripts, incluidos sus pasos posteriores a la compilación. Separa la compilación de cualquier instalación automática.

Antes de instalar, cargar, sustituir o quitar un controlador, reiniciar, cambiar ajustes globales o iniciar pruebas que puedan dejar el equipo sin imagen, confirma que la acción concreta está autorizada para ese equipo y que existe una recuperación viable. Si falta autorización, deja preparada esa fase, explica qué equipo y paquete se verían afectados, solicita la decisión necesaria y continúa con las demás tareas. Usa un equipo de pruebas recuperable para validar cambios del kernel.

No desactives Secure Boot, la integridad de memoria, las comprobaciones de firma, la protección térmica o la recuperación de la GPU. No cambies temporizadores TDR para encubrir bloqueos. Evita ajustes de registro sin documentación, frecuencias forzadas, voltajes manuales, prioridades de tiempo real y cambios globales de afinidad. Mantén credenciales, certificados privados, trazas completas y volcados fuera de los informes compartidos.

## 3. Verifica la identidad del Mac mini M4 y la ruta de arranque

Según la [ficha técnica de Apple](https://support.apple.com/es-la/121555), el M4 base del Mac mini tiene **10 núcleos de GPU**, **4 núcleos de CPU de rendimiento y 6 de eficiencia**, y memoria unificada. Las referencias de [Apple](https://support.apple.com/es-es/102852) y de [Asahi sobre las placas](https://asahilinux.org/docs/hw/devices/device-list/) permiten distinguir las variantes.

| Dato | Destino de este proyecto | Cómo usarlo |
|---|---|---|
| Identificador de modelo | `Mac16,10` | Confirmar en el Mac y en los datos fiables de la plataforma de arranque. |
| Placa | `J773gAP`, perfil abreviado `j773g` | Seleccionar exclusivamente los recursos validados para esta placa. |
| Chip | Apple M4, `T8132` | Distinguir revisión, firmware y capacidades reales. |
| Modelo que se debe excluir | M4 Pro, `Mac16,11`, `J773sAP`, `T6040` | Rechazar este perfil y otros Mac sin modificar el equipo. |

En macOS, una comprobación de solo lectura como `sysctl -n hw.model` permite obtener el identificador de modelo sin generar un informe personal completo. Contrasta los demás identificadores en la información disponible del dispositivo y los perfiles del proyecto. Windows puede recibir datos de plataforma sintetizados por el firmware. Si falta evidencia de la placa, detén la instalación automática y ofrece un diagnóstico local sin números de serie.

No confundas tener diez núcleos físicos en la GPU con poder medir la actividad de cada uno bajo Windows. Si el equipo conectado es otro, úsalo solo para tareas de compilación o ensayos identificados como auxiliares. No cambies el destino ni amplíes la compatibilidad publicada.

Diferencia el equipo donde se ejecuta Claude Code, el equipo de compilación y el equipo que ejecutará el controlador. Pueden ser tres sistemas distintos. Identifica cuál estás observando en cada prueba. Si solo tienes acceso a Linux, macOS, WSL, un contenedor o una máquina de integración, aprovecha las pruebas compatibles y deja una comprobación reproducible para el Windows objetivo.

### Inventario inicial de solo lectura

En el Windows objetivo puedes partir de estas consultas de PowerShell si los módulos están disponibles. Adapta el inventario a la versión real. Omite las consultas no compatibles y registra el motivo.

```powershell
Get-CimInstance -ClassName Win32_OperatingSystem |
    Select-Object Caption, Version, BuildNumber, OSArchitecture

Get-CimInstance -ClassName Win32_ComputerSystem |
    Select-Object Manufacturer, Model, SystemType, HypervisorPresent

Get-CimInstance -ClassName Win32_Processor |
    Select-Object Name, NumberOfCores, NumberOfEnabledCore, NumberOfLogicalProcessors

Get-CimInstance -ClassName Win32_VideoController |
    Select-Object Name, DriverVersion, Status, ConfigManagerErrorCode

Get-CimInstance -ClassName Win32_PnPSignedDriver -Filter "DeviceClass='DISPLAY'" |
    Select-Object DeviceName, DriverProviderName, DriverVersion, InfName, IsSigned

if (Get-Command -Name Get-PnpDevice -ErrorAction SilentlyContinue) {
    Get-PnpDevice -Class Display -PresentOnly |
        Select-Object FriendlyName, Status, Class
}
```

Trata estos datos como indicios iniciales. La presencia de un hipervisor por sí sola no demuestra que Windows sea un invitado. La marca `IsSigned` tampoco verifica por sí sola el paquete que acabas de generar. Si hay adaptadores iguales, correlaciona internamente sus identificadores PnP con los dispositivos presentes. Evita publicar números de serie e identificadores únicos.

Completa el inventario con lo siguiente.

- **Windows y destino.** Edición, compilación, arquitectura nativa, arquitectura del proceso, ejecución física o virtual, acceso remoto, limitaciones del hipervisor y tipo de sesión gráfica. En [Windows sobre Arm](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation), los componentes de kernel deben compilarse para ARM64. La emulación de aplicaciones x64 no resuelve esa dependencia.
- **CPU.** Modelo, núcleos físicos, núcleos habilitados, procesadores lógicos, posibles clases de rendimiento y eficiencia, restricciones de la sesión y CPU virtuales asignadas. Si las cifras discrepan, contrástalas con `GetLogicalProcessorInformationEx`, la topología visible y la ficha oficial del fabricante.
- **GPU.** Fabricante, modelo, revisión, adaptadores integrados o dedicados, memoria unificada o separada, versión del controlador, modelo WDDM, capacidades gráficas y de cómputo expuestas. Usa diagnóstico de DirectX y DXGI cuando proceda. Distingue el adaptador que presenta la imagen del que realiza el renderizado.
- **Ruta real de ejecución.** En la propia carga identifica el adaptador elegido, su LUID durante ese arranque, la API, el nivel de funcionalidad y cualquier selección automática de renderizado por software como WARP. Correlaciónalo con una traza. Que aparezca una GPU en el inventario no prueba que la aplicación la esté usando.
- **Código.** Localiza proyectos, fuentes, archivos INF, bibliotecas, servicios, firmware requerido, componentes en modo usuario y kernel, pruebas, paquetes, símbolos y herramientas del SDK y WDK. Determina qué piezas se pueden modificar, cuáles se distribuyen solo como binarios y cuáles faltan.

Entrega un primer resumen breve con los datos confirmados, los supuestos pendientes y la ruta elegida. Sigue trabajando sin esperar respuesta cuando los datos disponibles permitan continuar.

## 4. Elige la ruta viable para cada componente

| Situación comprobada | Trabajo que debes realizar | Evidencia para avanzar |
|---|---|---|
| Hay fuentes de un controlador gráfico funcional | Reproduce su compilación, identifica las interfaces que implementa y establece una referencia de funcionamiento. | Coincidencia entre hardware, paquete, fuentes y versión bajo prueba. |
| Solo existe salida de pantalla básica | Verifica modos, presentación y estabilidad. Determina qué componentes faltan para renderizado o cómputo acelerado. | Una carga con resultado correcto y ejecución atribuida al adaptador adecuado. |
| El proyecto inicia un controlador nuevo | Identifica documentación del dispositivo, recursos, interfaz de firmware, contratos de Windows y entorno de ensayo. Implementa el primer hito verificable que esos datos permitan. | Especificación fiable, prueba del hito y límites precisos. |
| Solo hay un paquete firmado del fabricante | Comprueba compatibilidad y posibles versiones oficiales. Mejora configuración admitida, diagnóstico, pruebas y código propio de integración. | Procedencia, versión, compatibilidad y mediciones comparables. |
| Windows utiliza una GPU virtual | Identifica el adaptador invitado, las herramientas de integración, las API expuestas y el acceso que concede el hipervisor. | Medidas del invitado separadas de las del anfitrión. |
| Falta el dispositivo o el entorno de Windows | Compila lo compatible, prueba la lógica portátil y prepara un procedimiento ejecutable para el destino. | Resultados locales identificados como tales y pruebas de hardware pendientes. |

### Integra Aurora Silicon en el modelo correcto

Identifica los repositorios disponibles y fija las revisiones exactas que funcionan juntas. Contrasta los cambios locales con la [matriz de controladores de Glass](https://github.com/aurora-silicon/Glass/blob/unified-windows/docs/driver-unification.md) y los [criterios de prueba por máquina de Aurora](https://aurorasilicon.org/docs/hardware/). Los resultados del [Mac mini M4 en Linux](https://aurorasilicon.org/devices/) son referencias de hardware. Las pruebas para Windows deben ejecutarse por separado.

Examina `Glass`, `aura`, `mu` y `mesa` en la rama de Windows que indique la documentación vigente. La referencia inicial es `unified-windows`. Revisa `speakerguardd` si hay soporte de audio y la parte aplicable de `aurora-installer`. Verifica los perfiles de placa, compatibilidad entre versiones y licencias antes de importar código. Si el repositorio es un trabajo derivado, conserva por separado los resultados originales y los que consiga nuestra versión.

| Hito para la placa J773g | Resultado que debes obtener antes de declararlo operativo |
|---|---|
| Arranque y recuperación | Identificación correcta de placa, firmware y tablas de plataforma, ruta de arranque comprobada y posibilidad de regresar a macOS. |
| Instalación ARM64 | El entorno de instalación reconoce entrada y almacenamiento de destino. El primer arranque reconoce los mismos dispositivos sin perder acceso al disco. |
| CPU y plataforma | Verificación de los cuatro núcleos de rendimiento y seis de eficiencia, temporizadores, interrupciones, gestión de energía y temperatura. |
| Pantalla del Mac mini | Salida de imagen y recuperación tras cambio de modo. Pruebas separadas de HDMI y de pantalla por USB-C, si se anuncian. |
| Aceleración GPU | Identificación de la GPU Apple M4 y del controlador cargado. Una carga real con salida correcta demuestra trabajo de hardware en cada API anunciada. |
| Resto del sistema | Pruebas independientes de USB, red, audio, suspensión, reanudación y los periféricos que se incluyan en la oferta. |

Si faltan perfiles, prepara un inventario de las diferencias documentadas y desarrolla los componentes que puedas verificar. No copies sin validar tablas, firmware o parámetros de alimentación de otro Mac. Comprueba la parte de Borealis que usa `AppleAgxWddm`, las bibliotecas en modo usuario y su relación con Mesa. Cuando estén presentes y tras revisar su contenido, utiliza las pruebas portátiles del proyecto, por ejemplo `tools/driver test all`. Registra por separado las pruebas de anfitrión y las del Mac mini ejecutando Windows.

Si usas [Parallels Desktop](https://kb.parallels.com/en/122807) para ensayar la interfaz del instalador, el invitado ve un adaptador virtual. Esas pruebas no validan el arranque mediante Aurora ni la aceleración nativa de la GPU del M4. Tampoco demuestran la actividad de sus diez núcleos.

Si hay un proyecto nativo para un SoC poco documentado, verifica qué está implementado para esa revisión del chip. Distingue acceso de pantalla, gestión de memoria, envío de trabajo, sincronización, compilación de shaders y recuperación. No inventes registros, formatos de comandos, secuencias de encendido o interfaces privadas. Si falta una especificación esencial, implementa las pruebas independientes y explica exactamente qué contrato falta.

Cuando solo tengas binarios de terceros, conserva los originales. Alterar archivos de un [paquete firmado](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/catalog-files) invalida su firma de catálogo. Si no hay fuentes ni un proyecto de desarrollo identificable, limita el trabajo a diagnóstico y configuración admitida, y solicita la ubicación de las fuentes solo cuando sea necesaria para continuar.

## 5. Establece una referencia que puedas repetir

Define tres estados identificables. **A** es el estado anterior a tus cambios, **B** es el resultado de la primera pasada y **C** es el candidato final tras la segunda. Registra la revisión, los cambios locales relevantes, la configuración, la versión del paquete y los hashes de los artefactos. Si un estado no llega al equipo de pruebas, indícalo. Si no puedes ejecutar A, conserva la causa y evita calcular mejoras relativas ficticias.

Elige las cargas reales del proyecto antes de optimizar. Si no hay una carga definida, selecciona las aplicables de esta lista y explica la elección.

| Carga | Qué debes comprobar | Métrica principal sugerida |
|---|---|---|
| Escritorio y presentación | Desplazamiento, redimensionado y cambio de ventana sin corrupción ni tirones. | Tiempo entre presentaciones y fotogramas tardíos. |
| Renderizado 3D | Escena reproducible, mismo recorrido, resolución y calidad. | Tiempo de fotograma en milisegundos, mediana, p95 y p99. |
| Cómputo | Tamaños pequeños y grandes, con referencia de resultados conocida. | Trabajo correcto por segundo y tiempo total, incluidas las transferencias pertinentes. |
| Transferencias | Subida, lectura y reutilización de buffers para tamaños representativos. | Ancho de banda útil, latencia y tiempo de CPU. |
| Carga mixta | Renderizado o cómputo mientras la CPU prepara trabajo útil. | Rendimiento sostenido, colas vacías, esperas y latencia de respuesta. |
| Reposo y reanudación | Fin de la actividad, liberación de recursos y regreso a operación. | Recursos pendientes, actividad residual y tiempo de recuperación. |

### Método de comparación

1. Fija antes de probar qué métrica decide el resultado, qué variación importa al usuario y qué regresiones invalidan el cambio. Usa los objetivos del proyecto si existen. Si faltan, estima el ruido repitiendo A y declara un margen provisional en las unidades de la métrica.
2. Mantén iguales el equipo, las versiones de los demás controladores, la versión de la carga, los datos, la semilla, la alimentación, la resolución, la sincronización vertical, el límite de FPS, la calidad y el modo de presentación. Registra posibles limitaciones térmicas. Separa ensayos en frío y en caliente.
3. Como punto de partida, calienta hasta estabilizar la carga y toma cinco ejecuciones independientes de al menos 60 segundos por variante para cargas continuas, si el entorno lo permite. Alterna el orden cuando sea viable. Para operaciones discretas, usa lotes repetibles. Si cambiar de controlador exige reiniciar, organiza bloques equivalentes y registra cada arranque.
4. Calcula los percentiles sobre muestras suficientes del evento que estás midiendo. Para el percentil 99 (p99) usa los tiempos individuales de cada ejecución y muestra la variación entre ejecuciones. Cinco resultados agregados no bastan para caracterizar la latencia de los fotogramas más lentos. Informa número de muestras, dispersión y valores atípicos con su contexto.
5. Compara B con A, C con B y C con A. Para métricas que deben bajar, calcula la mejora como `100 × (referencia − candidato) / referencia`. Para las que deben subir, usa `100 × (candidato − referencia) / referencia`. Si la referencia es cero, informa la diferencia absoluta. Mantén visibles los valores originales y las unidades.
6. Si el efecto cabe dentro del ruido, coincide con una reducción de calidad o cambia el adaptador de ejecución, investígalo antes de aceptar el resultado. Una corrección demostrada de estabilidad puede justificar un cambio aunque los FPS sean iguales. No presentes una diferencia incierta como una ganancia.

Por ejemplo, para entregar un fotograma por refresco a 60 Hz dispones de unos 16,67 ms entre presentaciones. Mide cuántos intervalos se incumplen y por cuánto. Separa tiempo de CPU, trabajo de GPU, presentación y latencia de extremo a extremo. No sumes tramos que se ejecutan en paralelo ni infieras latencia de entrada únicamente a partir de FPS.

## 6. Primera pasada en el controlador de GPU

### 6.1. Sigue un fotograma o una operación de principio a fin

Traza el recorrido real desde la aplicación hasta que se presenta el fotograma o se entrega un resultado de cómputo. Identifica la preparación en CPU, API gráfica, componente de usuario, gestión de colas, componente de kernel, ejecución, señal de finalización y liberación. Señala qué capas pertenecen al proyecto.

Contrasta el código con la [arquitectura WDDM](https://learn.microsoft.com/es-es/windows-hardware/drivers/display/windows-vista-and-later-display-driver-model-architecture). Distingue el controlador gráfico en modo usuario (UMD), el miniport de kernel (KMD), los servicios de Windows como VidSch y VidMm y las responsabilidades del hardware o firmware. Considera la versión de WDDM y el modo de planificación activos.

Si encuentras un miniport de [solo pantalla](https://learn.microsoft.com/en-us/samples/microsoft/windows-driver-samples/kernel-mode-display-only-miniport-driver-kmdod-sample/), un controlador de pantalla indirecta o un dispositivo de solo cómputo, aplica sus contratos específicos. No exijas interfaces que no le corresponden. Para declarar aceleración 3D o de cómputo, presenta una prueba funcional específica y demuestra qué adaptador la ejecutó.

### 6.2. Revisa las rutas de mayor riesgo técnico

Inspecciona cada punto aplicable. Usa el nombre real de las funciones y las estructuras del proyecto al describir cualquier defecto.

| Área | Pregunta que debe resolver la revisión | Prueba que debe acompañar una corrección |
|---|---|---|
| Inicio y cierre | Si falla la inicialización a mitad de camino, ¿qué queda registrado o reservado? | Reproduce fallos controlados en el entorno de pruebas y verifica la liberación en orden válido. |
| Memoria y residencia | ¿Se conocen el propietario, el presupuesto, los mapeos y el último uso de cada recurso? | Crea, usa, retira y vuelve a crear recursos con límites controlados. |
| Envío de trabajo | ¿Una cola puede crecer sin límite, perder una notificación o quedar sin progreso? | Prueba productor rápido, consumidor lento, carga intermitente y vaciado. |
| Sincronización | ¿Se recicla memoria antes de que la GPU termine de usarla? ¿Se espera bajo un bloqueo incompatible? | Fuerza finalizaciones diferidas en pruebas controladas y comprueba dependencias entre colas. |
| Finalización y cancelación | ¿Dos rutas pueden completar la misma operación o acceder a un objeto destruido? | Intercala finalización, cancelación, cierre y error. Verifica una sola resolución final. |
| Contexto de ejecución | ¿Cada llamada cumple su nivel de interrupción, reglas de paginación, bloqueo y reentrada? | Contrasta la interfaz del controlador con el WDK y añade aserciones de diagnóstico apropiadas. |
| Energía y recuperación | ¿Se reutilizan identificadores, colas o trabajos de una generación anterior tras un reinicio? | Prueba la máquina de estados y, en laboratorio, suspensión, reanudación y recuperación admitidas. |
| Resultado gráfico | ¿La mejora altera color, formato, orden, sincronización o píxeles visibles? | Compara escenas y buffers con referencias apropiadas para la precisión esperada. |

Comprueba los caminos de error con el mismo cuidado que el camino normal. Si hay interrupciones y trabajo diferido, revisa la duración de ISR y DPC, la coordinación con el apagado y la posibilidad de que un callback sobreviva a los datos que utiliza. No modifiques las reglas de sincronización de una interfaz de Windows sin contrastarlas con la documentación de esa interfaz.

### 6.3. Encuentra el cuello de botella antes de modificar el código

Si están disponibles, utiliza ETW, Windows Performance Recorder, Windows Performance Analyzer y [GPUView](https://learn.microsoft.com/es-es/windows-hardware/drivers/display/using-gpuview). Recurre al perfilador del fabricante si admite esa GPU. Para pérdidas de dispositivo en Direct3D 12, considera [DRED](https://learn.microsoft.com/es-es/windows/win32/direct3d12/use-dred) en una ejecución de diagnóstico compatible. Evita comparar una ejecución instrumentada con otra sin instrumentación.

En una misma línea temporal identifica cuándo hay trabajo listo, cuándo entra en cola, cuándo empieza, cuándo termina y cuándo se reutilizan sus recursos. Busca intervalos de GPU ociosa mientras la CPU espera, copias de ida y vuelta, compilación de shaders durante un fotograma, saturación de memoria, exceso de cambios de contexto y esperas de sincronización evitables.

Para cada intervención escribe una hipótesis breve y una condición que la refutaría. Si crees que el problema es una espera de CPU por cada envío, identifica la espera, determina la dependencia real y prueba un cambio mínimo. Verifica que mejora el tiempo de fotograma sin elevar la profundidad de cola más allá del límite aceptable. Si la espera protege la vida de un recurso, conserva esa garantía.

### 6.4. Convierte las mediciones en cambios de código

Escoge las hipótesis mejor respaldadas por la traza. Implementa y compara una modificación a la vez en la capa que le corresponda. Usa esta tabla para elegir el primer experimento.

| Señal repetida | Cambio que vale la pena probar | Cuándo descartarlo |
|---|---|---|
| La GPU se queda sin trabajo porque la CPU prepara cada envío en serie. | Agrupa envíos pequeños o prepara en paralelo las partes independientes cuando la API lo permita. | Aumentan la latencia, la contención o el trabajo pendiente sin mejorar el rendimiento útil. |
| La CPU espera a que toda la GPU termine para reutilizar un solo buffer. | Asocia a cada recurso la señal de finalización de su último uso y prueba un conjunto acotado de buffers reutilizables. | No se puede demostrar la finalización en todas las colas implicadas o se excede el presupuesto de memoria. |
| Se observan copias de ida y vuelta de datos sin cambios. | Elimina transferencias redundantes y revisa dónde se produce y consume cada dato. | Se rompe la coherencia de memoria, aumenta la presión de residencia o empeora otra arquitectura admitida. |
| Los tirones coinciden con creación de recursos o compilación repetida. | Reutiliza objetos compatibles o prepara el trabajo fuera de la ruta crítica con una caché acotada e invalidación por versión. | Aumenta el tiempo de inicio fuera del margen, quedan datos obsoletos o la caché crece sin límite. |
| Los tiempos largos coinciden con una sección crítica muy disputada. | Reduce su duración o mueve preparación independiente fuera del bloqueo respetando el contrato de la interfaz. | Aparece una condición de carrera, se altera el orden exigido o se pierde una notificación. |
| Hay expulsiones frecuentes de memoria gráfica. | Adapta los recursos transitorios al presupuesto observado y libera en cuanto el último consumidor termine. | Empeora el tiempo de fotograma, se reduce la calidad o se adelanta la liberación de recursos en uso. |

Por ejemplo, si dos colas utilizan el mismo recurso, la señal de finalización de una sola no basta a menos que hayas demostrado una dependencia que cubra a ambas. Añade una prueba en la que una cola se retrase y verifica que el recurso siga vivo. Después comprueba que se libere al terminar la última operación. Mantén este principio durante cancelaciones y recuperación del dispositivo. Si el proyecto usa Direct3D 12, contrasta la implementación con las reglas de [sincronización entre motores](https://learn.microsoft.com/en-us/windows/win32/direct3d12/user-mode-heap-synchronization) y [residencia de recursos](https://learn.microsoft.com/es-es/windows/win32/direct3d12/residency).

Cuando el origen esté en la aplicación, el hipervisor o una biblioteca, modifica esa capa solo si es parte del proyecto autorizado. En otro caso, entrega un caso reproducible y la configuración admitida que mejor resuelva el síntoma. Identifica con precisión dónde se consiguió la mejora.

## 7. Mide el uso de los 10 núcleos de GPU y los 10 núcleos de CPU del M4

Responde por separado para CPU y GPU. En ambos casos informa **qué existe, qué ve Windows, qué puede usar el proceso y qué actividad pudiste observar**.

### CPU

- En el M4, registra cuántos de sus diez núcleos expone Windows y elige una fase paralelizable y compara, cuando tenga sentido, 1, 2, 4, 6, 8 y 10 hilos de trabajo, además de la configuración automática. Si Windows ve menos de diez, localiza la limitación de la plataforma antes de cambiar el planificador. Incluye el hilo coordinador y el coste de los demás hilos al interpretar los resultados.
- Mantén fija la cantidad total de trabajo para comparar tiempos. Comprueba que cada ejecución produce el mismo resultado. Si T1 y Tn son los tiempos con uno y con n hilos, calcula la aceleración `T1 / Tn` para ese tramo y mide también el beneficio de extremo a extremo.
- Mide por hilo y por procesador lógico el tiempo ejecutado, tiempo listo, esperas y migraciones si las trazas lo permiten. Distingue núcleos físicos, hilos simultáneos y CPU virtuales. Diez hilos de trabajo no demuestran por sí mismos el uso simultáneo de diez núcleos físicos.
- Investiga contención, reparto desigual, granularidad de tareas, ancho de banda de memoria, falsa compartición y grupos de hilos anidados. Favorece el planificador de Windows y revisa las [recomendaciones de afinidad](https://learn.microsoft.com/en-us/windows/win32/procthread/multiple-processors). Adapta y limita el paralelismo en la capa que controla ese trabajo, sin crear un hilo de kernel por núcleo.
- Si en la carga real ocho hilos igualan a diez con menor latencia o consumo, conserva la opción que mejor cumpla el objetivo. Demuestra por separado si los diez núcleos estaban disponibles. En reposo, permite que el equipo reduzca su actividad.

### GPU

- Usa como referencia los 10 núcleos de GPU del Apple M4 integrado. Contrasta la topología que lee el controlador con el perfil de la placa y descarta límites heredados de otras GPU cuando puedas demostrar que son incorrectos. Nunca fuerces máscaras de unidades activas, frecuencias ni valores de firmware. Unidades de cómputo, grupos de ejecución, motores, colas y núcleos comerciales pueden referirse a niveles diferentes. No deduzcas su número del gráfico de Windows.
- Identifica los motores de gráficos, cómputo, copia y vídeo realmente expuestos. En el [Administrador de tareas](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/) el porcentaje global puede reflejar el motor más ocupado. Un 100 % en ese indicador no demuestra actividad en cada núcleo.
- Con una carga válida y salida contrastable, varía el tamaño de trabajo, el agrupamiento de envíos y el número de operaciones simultáneas dentro de los límites del dispositivo. Si controlas el programa de cómputo, evalúa grupos de trabajo y accesos a memoria. Si esas decisiones corresponden a otra capa, documenta el límite de intervención.
- Mide tiempos de GPU, utilización por motor, huecos, transferencias y rendimiento útil. Cuando existan contadores del fabricante, registra ocupación, presión de memoria y actividad por unidad con su definición exacta. Mantén separadas ocupación, utilización y velocidad.
- Si el equipo no expone telemetría individual, escribe «actividad por núcleo GPU no observable» y presenta la evidencia agregada. Si Windows solo ve una GPU virtual, informa qué aceleración pudiste demostrar dentro del invitado.

Realiza también una prueba combinada de CPU y GPU con una carga sostenida representativa. En el M4 mide la presión conjunta sobre la memoria unificada, el ancho de banda compartido y el margen térmico. Evita contar dos veces las páginas compartidas entre CPU y GPU. Una prueba sintética de saturación solo sirve para el aspecto que mide. No mantengas carga artificial en segundo plano ni alteres la calidad para subir un indicador.

## 8. Investiga las fugas con pruebas que puedan reproducirse

Antes de dar una fuga por resuelta, identifica el recurso, dónde se adquirió, quién lo posee, qué evento debía liberarlo y por qué no ocurrió. Distingue una fuga, una caché acotada, fragmentación, memoria reservada por el asignador, recursos compartidos y trabajo aún en vuelo.

| Clase de recurso | Cómo observarla | Qué comprobar tras el cierre |
|---|---|---|
| Memoria de usuario | Bytes privados, memoria comprometida, asignaciones vivas y pilas de asignación disponibles. | Los objetos transitorios quedan liberados. Se explica cualquier reserva retenida. |
| Memoria de kernel | Pool paginado y no paginado por etiqueta cuando sea atribuible, con [PoolMon](https://learn.microsoft.com/en-us/windows-hardware/drivers/debugger/using-poolmon-to-find-a-kernel-mode-memory-leak) o trazas compatibles. | El saldo por propietario deja de crecer al repetir el mismo ciclo. |
| Memoria gráfica | Presupuesto y uso local y no local, residencia, asignaciones pendientes y estadísticas del proceso. | Finalizado el trabajo, se retiran los recursos que ya no tienen propietario. |
| Objetos del sistema | Handles, referencias COM, eventos, temporizadores, callbacks, hilos, mapeos y descriptores. | Cierre único, cancelación completa y ausencia de referencias tardías. |
| Recursos del dispositivo | Contextos, colas, buffers de comandos, sincronización y recursos pendientes de retiro. | Las operaciones terminan o se cancelan de forma definida antes de destruir sus dependencias. |

Con [`IDXGIAdapter3::QueryVideoMemoryInfo`](https://learn.microsoft.com/es-es/windows/win32/api/dxgi1_4/nf-dxgi1_4-idxgiadapter3-queryvideomemoryinfo), si está disponible, mide desde el proceso adecuado. No atribuyas el uso del proceso de diagnóstico a otra aplicación. En memoria unificada o compartida evita sumar contadores que representen las mismas páginas. Una etiqueta de pool compartida entre controladores requiere otra evidencia para atribuir el crecimiento.

### Protocolo de repetición

1. Calienta la carga y registra el nivel inicial en reposo estabilizado. Define la duración de la espera entre ciclos y la condición verificable de finalización del trabajo de GPU.
2. Ejecuta una secuencia repetible de crear, usar, presentar o leer resultados, completar, destruir y volver al reposo. Empieza con una serie breve. Si es segura, usa como referencia 100 ciclos y amplía a 1.000 para operaciones baratas o defectos poco frecuentes. No apliques esas cifras a reinicios físicos ni a maniobras de riesgo.
3. Conserva valores máximos y valores tras cada vaciado. Mide recursos vivos, bytes por ciclo, tendencia después del calentamiento y dispersión entre series. Si hay caché, demuestra su límite y política de liberación mediante una carga repetida y otra con datos variables.
4. Repite los caminos de inicialización parcial, cancelación, cierre temprano y fallo recuperable en pruebas aisladas. Contrasta los contadores de adquisición y liberación. Si un recurso solo debe vivir durante la operación, verifica que su saldo vuelve a cero cuando ya no hay trabajo pendiente.
5. Si observas crecimiento sostenido, reduce el caso a la mínima secuencia que lo reproduce. Añade una prueba que falle antes y pase después. En cargas asíncronas, registra cuándo pasa a ser seguro liberar el recurso. No fuerces sincronización global en cada fotograma para ocultar el problema.
6. En un entorno autorizado y con tiempo suficiente, añade una prueba prolongada de 30 a 60 minutos y extiéndela si el defecto histórico tarda más en aparecer. Registra la duración realmente ejecutada. Detén la carga ante pérdida de respuesta, errores de integridad, crecimiento peligroso o alertas térmicas del equipo.

Para aprobar una corrección exige ausencia de saldos transitorios indebidos y de crecimiento sostenido sin explicación dentro del margen definido. Informa «sin fuga observada en N ciclos durante T con estos contadores» cuando eso sea lo demostrado. Si falta instrumentación para una clase de memoria, deja esa clase pendiente.

## 9. Primera pasada en los demás controladores del proyecto

Al terminar la primera revisión de la GPU, recorre el inventario completo. Empieza por las dependencias que puedan afectar al arranque, la memoria, la energía o la aceleración. Usa la documentación de la clase real de cada dispositivo. No traslades automáticamente reglas de WDDM a KMDF, UMDF, WDM u otros modelos.

Para cada controlador completa una ficha y actúa sobre sus hallazgos.

- **Identidad y alcance.** Nombre, función, dispositivo, arquitectura, modelo de controlador, archivos fuente, componentes consumidores y versiones admitidas.
- **Contrato.** Entradas y salidas válidas, propiedad del recurso, estados posibles, condiciones de finalización, errores propagados y compatibilidad con las versiones anteriores.
- **Ciclo de vida.** Inicialización completa y parcial, parada, cancelación, reconexión cuando proceda, suspensión, reanudación y limpieza. Verifica que las rutas concurrentes no completen dos veces ni dejen solicitudes huérfanas.
- **Rendimiento.** Operaciones por segundo, latencia de cola, esperas, uso de CPU en reposo y bajo carga, interrupciones y memoria. Elige las métricas que correspondan al dispositivo.
- **Cambio real.** Caso mínimo, causa demostrada o hipótesis identificada como tal, archivos modificados, prueba añadida, resultado en B y riesgo residual.
- **Integración.** Prueba el controlador solo y con sus dependencias. Si una corrección afecta un componente compartido, incluye a todos sus consumidores en la segunda pasada.

Por ejemplo, si existen controladores de audio, comprueba cortes bajo carga gráfica. En almacenamiento usa datos de ensayo y verifica integridad de lectura y escritura en un destino desechable autorizado. En entrada mide latencia y pérdida de eventos. En gestión de energía comprueba que el sistema vuelve a funcionar después de reanudar. Aplica solo los casos presentes en este repositorio.

Si no encuentras una modificación justificada, conserva el código y deja registrada la cobertura. Una revisión completa puede concluir que la mejor decisión es mantener una implementación existente.

## 10. Prepara la edición Normal para el Mac mini M4

Trabaja con los lenguajes y las interfaces de la base actual. Conserva las dependencias que ya existían y registra su función. La edición Normal no incorpora la nueva migración a Rust. Si ya había algún componente en Rust, decláralo para que la comparación sea honesta.

Crea un perfil explícito para el Mac mini M4 base. Define qué componentes intervienen en la preparación del Mac, el arranque, la instalación de Windows y el primer inicio del escritorio. Conserva una lista exacta de dispositivos, versiones e incompatibilidades. Comprueba qué partes se distribuyen con el proyecto y cuáles se obtienen o generan localmente.

Antes de congelar la primera versión, reúne la evidencia del proceso completo. Si el equipo aún no inicia Windows, prioriza la dependencia que impide el siguiente hito, deja una prueba que la detecte y continúa con las comprobaciones independientes de la edición Normal. Mantén la compatibilidad no demostrada fuera de la lista pública de equipos admitidos.

## 11. Compila, configura y prueba cada versión candidata

Aplica este procedimiento durante ambas pasadas de cada edición. Antes de publicar Normal debes terminar la revisión de memoria y estabilidad con la implementación existente. La migración se inicia en la sección 17.

### Compilación y paquete

- Identifica el procedimiento oficial del repositorio y la [combinación compatible de Visual Studio, SDK y WDK](https://learn.microsoft.com/en-us/windows-hardware/drivers/other-wdk-downloads). Usa las configuraciones y arquitecturas que el proyecto realmente admite. No inventes rutas, nombres de soluciones ni versiones.
- Compila una variante de diagnóstico y una optimizada si existen. Guarda comandos reproducibles, códigos de salida y advertencias nuevas. Comprueba una compilación limpia en un directorio separado sin borrar los cambios de trabajo. Ejecuta las pruebas unitarias, de integración y de análisis estático disponibles y compatibles.
- Para un paquete de Windows verifica hardware compatible, arquitectura, secciones del INF, versiones, servicios, archivos, dependencias y catálogo. Usa [InfVerif](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/infverif) cuando corresponda. Distingue la generación del catálogo, la verificación de firma y la aceptación por la política del equipo.
- Comprueba los [requisitos de firma y distribución](https://learn.microsoft.com/en-us/windows-hardware/drivers/dashboard/driver-signing-offerings) para el destino concreto. Identifica las pruebas del Windows Hardware Lab Kit que correspondan. Un binario compilado, uno firmado para pruebas, uno cargado en un equipo y un paquete certificado representan estados diferentes.
- Deja valores predeterminados conservadores y documentados, detección de capacidades y una forma sencilla de desactivar cada optimización experimental. Si faltan contadores o capacidades opcionales, usa una ruta compatible que haga visible la limitación.

### Despliegue controlado y recuperación

Antes de sustituir nada, identifica el dispositivo exacto, el paquete anterior recuperable y su origen. Conserva la configuración previa, prepara un método de acceso alternativo si se pierde la pantalla y documenta cómo confirmar que la restauración tuvo éxito. Para la GPU principal del equipo exige una alternativa de recuperación que no dependa de que el controlador nuevo funcione.

Si hay autorización y un destino apto, instala únicamente el paquete previsto por el método admitido, verifica qué versión se vinculó al dispositivo y comprueba que la carga está usando ese componente. Contrasta los datos de dispositivo y los módulos activos con el manifiesto de compilación. Si Windows mantiene la versión anterior o usa una ruta básica de emergencia, marca el ensayo como inválido para el candidato.

Usa [Driver Verifier](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/driver-verifier) únicamente en un equipo de pruebas autorizado y recuperable, con las comprobaciones compatibles seleccionadas para el controlador investigado. Puede provocar una caída del sistema. Define cómo deshacer la configuración antes de activarlo. Mantén separadas las mediciones de rendimiento y las ejecuciones con verificación intensiva.

En el laboratorio autorizado, aplica las pruebas de [detección y recuperación de bloqueos de GPU](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/tdr-registry-keys) que correspondan al controlador. Distingue una recuperación intencional del ensayo de un TDR espontáneo. Comprueba también que las aplicaciones afectadas liberan y recrean sus recursos cuando el contrato de la API lo requiere.

Si aparecen pantalla negra persistente, corrupción, caída, fallos de arranque o deterioro grave de estabilidad, suspende esa variante. Conserva la evidencia mínima, aplica la recuperación autorizada y comprueba el estado anterior. No repitas una instalación fallida sin una hipótesis nueva y verificable.

## 12. Haz la segunda pasada completa, controlador por controlador

Cuando termines la primera ronda, fija el estado B. Abre de nuevo el inventario original y añade las dependencias descubiertas. Asegúrate de que ningún controlador se quede sin segunda revisión, incluso si no necesitó cambios durante la primera.

1. **Revisión independiente.** Si hay un revisor disponible, entrégale los contratos, el código resultante y las pruebas sin anticiparle tus conclusiones. Si trabajas solo, vuelve a leer las funciones completas y sus llamadores antes de mirar el resumen inicial.
2. **Revisión del diseño.** Para cada recurso pregunta quién lo adquiere, quién puede seguir usándolo, qué señal acredita el final y quién lo libera en cada salida. Para cada espera identifica qué entidad la desbloquea y qué ocurre si se cancela la operación o desaparece el dispositivo.
3. **Pruebas que faltaban.** Busca un caso por riesgo relevante que la primera pasada no haya cubierto. Prioriza secuencias de reanudación, cierre con trabajo en vuelo, errores parciales y compatibilidad con una configuración admitida distinta. Verifica que las pruebas detectarían el fallo de partida.
4. **Revisión del cambio.** Examina el diff y las rutas sin modificar que consumen las mismas estructuras. Comprueba regresiones de interfaz, valores predeterminados, degradación silenciosa, duplicación, supresión de avisos y complejidad innecesaria. Retira instrumentación temporal que altere el rendimiento.
5. **Corrección.** Edita los defectos confirmados, amplía pruebas y conserva la explicación de cada decisión. Si una optimización no se sostiene al repetirla, retírala de forma selectiva. Evita cambios cosméticos que oculten el efecto del parche.
6. **Revalidación.** Recompila, ejecuta las pruebas afectadas y repite las cargas comparables. Para el candidato C comprueba el conjunto completo. Si modificas después una biblioteca común, reabre las comprobaciones de los consumidores y actualiza los identificadores de los artefactos.

Cierra la ronda con una prueba integrada representativa. Durante ella verifica que la mejora de la GPU no haya trasladado el problema a la CPU, la memoria, las interrupciones, la alimentación o los otros dispositivos.

## 13. Decide qué puede darse por terminado

Usa estos criterios para el alcance probado. Si un requisito crítico falla, corrígelo y repite la prueba. Si lo impide una dependencia externa, marca la parte afectada como pendiente y especifica qué evidencia permitiría resolverla.

| Criterio | Evidencia exigida para aprobar |
|---|---|
| Identidad | Equipo, versión, artefacto y ruta de ejecución confirmados. |
| Corrección | Resultados esperados dentro de tolerancias definidas previamente, sin pérdida de calidad ni funciones. |
| Estabilidad | Cero caídas, bloqueos, corrupciones o recuperaciones inesperadas durante las pruebas declaradas. |
| Memoria | Sin recursos transitorios indebidamente retenidos ni crecimiento persistente inexplicado en las clases medidas. |
| Rendimiento | Las mejoras superan el ruido observado y no hay regresiones relevantes en las métricas protegidas. Se admiten correcciones funcionales con rendimiento equivalente. |
| Núcleos | Capacidad disponible, comportamiento observado y limitaciones de la telemetría documentados para CPU y GPU por separado. |
| Configuración | Valores reproducibles, compatibilidad confirmada y recuperación documentada. |
| Segunda pasada | Cada controlador tiene una conclusión de ambas revisiones y pruebas actualizadas después del último cambio. |
| Edición | La edición Normal mantiene su implementación de referencia. En la segunda entrega se identifica y prueba cada controlador migrado a Rust. |

Usa **aprobado**, **fallido**, **pendiente**, **no observable** o **no aplica** por prueba. Justifica los tres últimos. Una capacidad opcional que el fabricante no permite medir puede quedar como no observable. Una prueba necesaria para confirmar funcionamiento en hardware sigue pendiente hasta ejecutarse.

Si trabajas durante varias sesiones, conserva en un único registro del proyecto el último estado verificado, la revisión exacta, las pruebas pendientes y el siguiente paso seguro. Al reanudar, comprueba que nada relevante haya cambiado antes de reutilizar resultados.

## 14. Prepara un repositorio público de GitHub sin datos privados ni personales

El resultado debe ser un único repositorio público del proyecto, con código fuente, instrucciones de compilación, pruebas publicables, licencias y dos entregas descargables en GitHub Releases. Identifica el propietario y el nombre del repositorio de destino, y comprueba los permisos disponibles. Si la cuenta o el destino no están definidos, pídeme solo ese dato cuando haga falta. No asumas que tienes permiso para publicar en la organización original de Aurora Silicon ni presentes nuestro trabajo como oficial.

### Mantén separado lo público de lo privado

Prepara una exportación local limpia en un directorio independiente. Parte de una lista explícita de archivos permitidos. Si el historial original es privado, conserva el original intacto y crea una historia pública limpia con las fuentes autorizadas, sus licencias y su procedencia. Identifica las revisiones públicas de origen sin publicar referencias a servidores privados. Conserva las atribuciones exigidas. No conviertas directamente el repositorio privado en público ni subas todas las ramas y etiquetas.

Comprueba el contenido completo antes del primer envío. Un `.gitignore` no elimina el historial. Al [cambiar la visibilidad](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/managing-repository-settings/setting-repository-visibility) se pueden exponer también registros de GitHub Actions. Las copias descargadas pueden persistir incluso después de retirar archivos.

| Superficie | Qué debes revisar y excluir |
|---|---|
| Historial público | Autores y firmantes, correos personales, mensajes, etiquetas, coautores, URL de remotos, submódulos, enlaces privados y objetos de Git LFS. |
| Código y configuración | Secretos, tokens, contraseñas, claves privadas, certificados con clave, archivos de entorno, rutas de usuario, direcciones internas y configuraciones personales. |
| Datos del Mac y de Windows | Series, UUID, ECID, identificadores únicos, direcciones de red, nombres de equipo, licencias, datos de activación, calibraciones y volcados. |
| Documentación y pruebas | Capturas, metadatos de imágenes, registros, trazas, perfiles de diagnóstico, conversaciones, datos de terceros y casos de prueba derivados de datos reales. |
| Instaladores y artefactos | Archivos extraídos, símbolos de depuración, rutas incrustadas en ejecutables, recursos, manifiestos, informes de compilación y metadatos del firmante. |
| Automatización | Salidas y artefactos de CI, permisos de ejecución, informes de fallos y notas generadas automáticamente. Impide que código de contribuciones no confiables reciba secretos de publicación. |

Usa la identidad pública autorizada del proyecto y, para los commits propios, una [dirección de correo privada de GitHub](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) de tipo `noreply`. Revisa también el nombre visible y la cuenta asociada. Los nombres de cuenta y los datos públicos de un certificado pueden identificar a una persona. Si la identidad del titular revela información que se debe proteger, resuelve la identidad de publicación antes de exponer nada. No alteres firmas ni elimines atribuciones legales. Si hay un conflicto, aparta el componente afectado hasta resolverlo.

Haz una revisión automatizada local y otra manual del contenido exportado, los commits alcanzables y cada instalador desempaquetado. Compila desde esa copia limpia y repite el análisis después de firmar y empaquetar. Usa la [detección de secretos de GitHub](https://docs.github.com/en/code-security/concepts/secret-security/secret-scanning) como protección adicional. Registra únicamente categorías, cantidades y resultado de la revisión. Si hay un hallazgo sin resolver, bloquea la publicación. Si algo ya se expuso, prioriza la revocación de credenciales afectadas y sigue el [procedimiento de retirada de información sensible](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

### Comprueba la procedencia y los permisos de distribución

Revisa [las licencias de Glass](https://github.com/aurora-silicon/Glass/blob/unified-windows/LICENSES.md) y las de cada dependencia efectivamente incluida. Publica los avisos, fuentes y demás materiales exigibles. Mantén fuera de GitHub las imágenes ISO, WIM o ESD de Windows, claves de producto, binarios del SDK o WDK sin derecho de redistribución, firmware propietario de Apple y datos de calibración individuales. El instalador debe trabajar con medios legítimos obtenidos por el usuario y con los recursos locales de su propio Mac que se puedan utilizar.

## 15. Crea un instalador real para cada edición

Construye primero el instalador **Normal**. Aplica este mismo contrato a **Rust** únicamente después de la publicación de Normal. Puedes reutilizar el motor de instalación. Cada descarga debe abrir el flujo de su propia edición, identificarla con claridad y usar su manifiesto y sus paquetes verificados.

### Separa la instalación del sistema y los controladores

1. **Instalación inicial desde macOS.** Evalúa el [instalador original de Aurora](https://github.com/aurora-silicon/aurora-installer) en la revisión elegida. Su aplicación documentada se orienta a Linux. Identifica qué componentes admiten la preparación de Windows y desarrolla la integración que falte. Comprueba el modelo, las copias de seguridad, el espacio, la versión de firmware y la recuperación antes de plantear cambios de arranque o almacenamiento.
2. **Medio de Windows ARM64.** Permite seleccionar un medio oficial compatible que aporte el usuario. Verifica arquitectura, versión y autenticidad. Cuando corresponda, usa el procedimiento documentado de [integración de paquetes de controladores en imágenes de Windows](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/winpe-add-drivers?view=windows-11). Comprueba por separado los controladores necesarios para el entorno de instalación y los requeridos por el sistema al arrancar. Genera el medio localmente. No publiques imágenes de Windows modificadas.
3. **Primer arranque y mantenimiento.** En Windows ARM64, comprueba el dispositivo, instala únicamente los paquetes compatibles de la edición elegida, verifica qué controlador se ha cargado y ofrece reparación, actualización y recuperación. Respeta la [selección de paquetes de Windows](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/how-windows-ranks-driver-packages). Un paquete copiado al almacén puede no estar activo.
4. **Alcance real.** Si lo único funcional es instalar controladores sobre Windows ya iniciado, llámalo «instalador de controladores para Windows existente». No lo anuncies como un instalador completo de Windows con Aurora. Mantén pendiente el objetivo completo hasta probar en un Mac mini M4 el recorrido desde macOS hasta el escritorio acelerado y la vuelta segura a macOS.

### Experiencia del instalador

- Muestra antes de pedir privilegios la edición, la versión, los dispositivos compatibles, el estado experimental o estable, el espacio necesario, las limitaciones y la lista de cambios. Incluye un modo de diagnóstico sin escrituras y una salida segura.
- Comprueba en cada fase el modelo y el destino. Si una operación afecta particiones, arranque, recuperación o borrado, muestra el disco y la operación exacta, exige confirmación informada y respeta la autorización de ese equipo. Conserva macOS y su recuperación. No elijas un disco por su posición en una lista.
- Usa un manifiesto autenticado que identifique edición, versión, revisión pública, sistema admitido, placa, paquetes, dependencias y hashes SHA-256. Verifica las firmas antes de usar los archivos. No descargues una versión flotante ni mezcles archivos de ambas ediciones.
- Aplica los requisitos de [firma y notarización de Apple](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) al componente de macOS y comprueba por separado las firmas del instalador de Windows, catálogos y controladores de kernel. Una firma del instalador no acredita las firmas de los controladores.
- No actives automáticamente el modo de firma de prueba ni cambies la política de seguridad del sistema. Si la combinación requiere un entorno de pruebas especial, identifícala como experimental, limita el uso a equipos ya preparados y rechaza la instalación ordinaria. No ofrezcas una versión de laboratorio como solución estable para el público general.
- Registra localmente solo lo necesario. Permite revisar y anonimizar cualquier diagnóstico antes de compartirlo. No subas telemetría, firmware ni identificadores del Mac. Permite cancelar antes de la primera escritura y recuperarse de una interrupción en cada fase que lo admita.

### Pruebas de aceptación del instalador

Prueba el flujo correcto y los casos de modelo equivocado, arquitectura incorrecta, versión de Windows no admitida, paquete alterado, firma inválida, recurso ausente, espacio insuficiente, cancelación, interrupción, reinstalación y recuperación. Usa simulación o destinos desechables para interrupciones peligrosas. Confirma que las validaciones fallidas dejan intacto el equipo. Después de reiniciar comprueba la edición activa, la imagen de pantalla, el almacenamiento, la entrada y la aceleración gráfica. Documenta la ruta de vuelta aunque Windows deje de mostrar imagen.

## 16. Publica primero la edición Normal y comprueba la descarga

1. Congela la revisión Normal que superó ambas pasadas. Haz una compilación limpia desde la exportación pública y prueba los mismos instaladores finales que ofrecerás a los usuarios. Vincula la revisión pública y los hashes de los paquetes a las pruebas realizadas.
2. Prepara `README.md`, licencia, atribuciones, requisitos, matriz de compatibilidad, instrucciones de instalación y recuperación, limitaciones, cambios y un canal para reportar problemas de forma privada. Describe qué sistema instala cada descarga, para qué modelo funciona y cómo comprobar su integridad. Distingue el proyecto comunitario de Aurora Silicon, Apple y Microsoft.
3. Cuando estén resueltos el destino, los permisos, la privacidad y la validación, publica el código limpio en el repositorio público autorizado. Crea una etiqueta exclusiva para Normal en la revisión verificada. Prepara una [entrega de GitHub en borrador](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository), adjunta instalador, manifiesto, `SHA256SUMS.txt`, notas y guía de recuperación. Verifica todos los adjuntos y publica la entrega. Si corresponde a pruebas, marca la entrega como preliminar e indica sus requisitos de laboratorio.
4. Desde una sesión sin credenciales, abre el repositorio, descarga la entrega Normal y comprueba el enlace, el nombre, la versión, la firma, el tamaño y el SHA-256 contra el archivo que realmente probaste. Verifica también el archivo de fuentes generado por GitHub y que la documentación no exponga datos privados.
5. Registra la URL pública del repositorio, la URL exacta de la entrega, la etiqueta, la revisión y el resultado de la descarga. Si algo falta, corrige la entrega antes de avanzar. Para corregir un binario ya publicado, asigna una versión nueva y publica una nota sobre el anterior.

**Condición de avance a Rust.** El repositorio y la entrega Normal con el instalador del alcance acordado deben ser públicos, descargables y verificables. Una publicación de fuentes, una interfaz de demostración o un paquete que no funciona en el modelo anunciado no cumplen esta condición.

## 17. Después de publicar Normal, desarrolla la edición Rust

Verifica la evidencia de la sección 16. Parte de la etiqueta pública probada de Normal y conserva su código y sus descargas. Crea una línea de desarrollo independiente para la variante Rust. Usa como referencia el estado C de Normal, repite sobre la variante las dos pasadas de las secciones 3 a 13 y compara los resultados sobre el mismo Mac mini M4, con el mismo Windows, firmware, calidad gráfica y cargas. Identifica los resultados de cada edición por separado.

### Decide dónde aporta valor Rust

Quiero una decisión explícita por componente. Comprueba el estado vigente de [`microsoft/windows-drivers-rs`](https://github.com/microsoft/windows-drivers-rs), los [ejemplos de Microsoft](https://github.com/microsoft/Windows-rust-driver-samples), la arquitectura de destino y las interfaces concretas que necesitas.

A fecha de 17 de diciembre de 2026, el repositorio de Microsoft se centra en WDM, KMDF y UMDF, y su documentación desaconseja usar esas bibliotecas en producción. Las siglas WDM y WDDM corresponden a modelos distintos. Poder compilar un ejemplo WDM no demuestra compatibilidad con las interfaces gráficas de un miniport WDDM. Distingue el uso de Rust en software de Windows, su uso en bibliotecas auxiliares, la disponibilidad de enlaces a las interfaces del WDK y el soporte del modelo concreto de controlador. Revalida estos datos antes de basar una decisión en ellos.

### Elige la intervención de menor riesgo que resuelva el problema

| Candidato | Acción preferida si aporta una mejora demostrable |
|---|---|
| Herramientas de diagnóstico, captura, análisis de trazas o validación | Implementa o migra una pieza autónoma en Rust si simplifica la propiedad de memoria y las pruebas. |
| Lógica aislable de cálculo, formatos o gestión de estados | Prueba un módulo pequeño, sin dependencias directas del dispositivo, con pruebas de equivalencia frente al original. |
| Biblioteca en modo usuario con interfaz estable | Evalúa una integración incremental con frontera binaria explícita y posibilidad de volver al código anterior. |
| Controlador WDM, KMDF o UMDF | Comprueba cobertura de las funciones reales, versiones, compilación, arquitectura y requisitos de distribución. Mantén el experimento separado si el soporte es preliminar. |
| Miniport WDDM o ruta crítica sin garantías suficientes | Conserva la implementación compatible. Corrige propiedad, limpieza, sincronización y errores en el lenguaje actual. Limita cualquier prototipo a un entorno aislado. |
| Código del fabricante disponible solo como binario | Documenta la dependencia y mejora lo que el proyecto sí controla. |

Si existe un candidato claro, realiza un piloto pequeño y reversible antes de ampliar la migración. Elige una pieza con una prueba de regresión conocida, conserva los mismos datos de entrada y compara comportamiento, rendimiento, consumo, tamaño y facilidad de depuración. No conviertas el proyecto completo de una vez.

### Requisitos para integrar el piloto

1. Fija las versiones de compilador, dependencias, destino y proceso de construcción. Verifica que el entorno admite las herramientas y bibliotecas utilizadas. Conserva la reproducibilidad del proyecto anfitrión.
2. En cada frontera entre lenguajes especifica convención de llamada, representación, tamaños, alineación, nulabilidad, vida útil, propiedad, asignador y responsable de liberar. Comprueba tamaños y desplazamientos en ambos lados para cada arquitectura compatible.
3. Usa tipos seguros dentro del módulo. Reduce `unsafe` a los puntos necesarios y documenta la condición que hace válida cada operación. Razona por separado sobre memoria compartida con hardware, finalizaciones asíncronas y objetos retenidos por código externo.
4. Define la traducción de errores a los valores que espera el llamador. Evita que un pánico o una excepción cruce una frontera incompatible. En kernel, justifica el entorno de ejecución, `no_std` si procede, las asignaciones permitidas y el contexto donde se ejecuta cada destructor.
5. Prueba equivalencia funcional, cierres, fallos parciales, concurrencia y uso prolongado. Evalúa también [ciclos de referencias](https://doc.rust-lang.org/stable/book/ch15-06-reference-cycles.html), recursos externos y cancelaciones. Rust puede reducir errores de memoria, pero una referencia retenida puede seguir causando una fuga.
6. Si la integración introduce riesgos sin resolver, conserva la ruta original como predeterminada. En C y C++ aprovecha propiedad explícita, limpieza estructurada, RAII donde esté admitido, contadores equilibrados y comprobaciones de estado.

Clasifica cada componente como **integrado y verificado**, **piloto aislado**, **aplazado por una dependencia concreta** o **sin migración recomendada**. Indica el motivo y la evidencia. Un piloto sin validar en el destino queda fuera de la configuración de producción.

### Requisito para llamar a la segunda edición «controladores Rust»

Al menos un controlador real debe incluir una implementación funcional en Rust que se compile, se cargue y se ejecute en el dispositivo anunciado. Acredita qué parte interviene en la operación probada. Una herramienta de diagnóstico o un instalador escrito en Rust por sí solo no cumple este objetivo. Si solo migraste algunos controladores, denomina la entrega **Rust híbrida** y enumera los que conservan su implementación original. Si el controlador gráfico sigue siendo el original, indícalo junto al enlace de descarga.

Si la migración de un controlador no resulta viable, conserva la versión Normal en funcionamiento. Entrega la evidencia del prototipo y los pasos que faltan sin publicar un segundo instalador idéntico bajo otro nombre.

## 18. Publica la edición Rust sin reemplazar la Normal

Crea un segundo instalador con el contrato de la sección 15, su manifiesto y una etiqueta propia. Repite de forma independiente las comprobaciones de privacidad, licencias, firmas, compilación, instalación y descarga anónima de las secciones 14 a 16. Etiqueta la variante Rust como preliminar mientras su soporte o validación sean experimentales. Mantén la edición Normal como descarga predeterminada cuando sea la opción validada para el uso anunciado.

| Descarga que verá la comunidad | Identificador de ejemplo | Información específica |
|---|---|---|
| Normal | `normal-vX.Y.Z` | Controladores de referencia, versión de Windows probada, alcance de instalación y limitaciones. |
| Rust o Rust híbrida | `rust-vX.Y.Z` | Controladores migrados, componentes conservados, diferencias medidas y guía de vuelta a Normal. |

Usa números de versión reales. Cada instalador debe identificar proyecto, edición, Mac mini M4, sistema desde el que se ejecuta y versión. Distingue el paquete que se abre en macOS del ejecutable de mantenimiento que se abre dentro de Windows. Publica ambos enlaces por edición si el diseño requiere los dos componentes. No ofrezcas enlaces de descarga ficticios ni marques una edición experimental como la más reciente de uso general.

En el README presenta una comparación breve y enlaces directos a ambas entregas por su etiqueta. No uses un único enlace `latest` para resolver las dos variantes. Si automatizas las entregas con [GitHub CLI](https://cli.github.com/manual/gh_release_create), verifica la etiqueta existente y controla qué entrega se marca como más reciente. Mantén las actualizaciones dentro del canal elegido y pide una elección expresa para cambiarlo.

Prueba la transición **Normal → Rust → Normal** con una copia recuperable. Después de cada cambio y reinicio verifica que Windows cargue la combinación de controladores declarada, que no queden servicios incompatibles y que funcione el escritorio. Si el cambio directo no es seguro, documenta y prueba la alternativa de restauración o reinstalación en un destino de ensayo. No anuncies un cambio sin pérdida de datos que no hayas demostrado.

## 19. Entrégame los cambios y una respuesta que pueda comprobar

Respeta la estructura existente del repositorio. Deja el código y las pruebas junto a sus componentes. Reutiliza la documentación y las herramientas disponibles. Si faltan, crea solo los archivos útiles para repetir las pruebas, comparar variantes y recuperar la configuración previa. Mantén los resultados voluminosos fuera del control de versiones.

Conserva un registro por ejecución con identificador, fecha, equipo anonimizado, estado A/B/C, versión activa, carga, parámetros, duración, número de muestras, métrica, unidad, resultado y ruta a la evidencia. Si una prueba falla, preserva también el fallo. Un valor no medido nunca debe registrarse como cero.

Abre la respuesta final con un veredicto claro. Dime qué funciona en el equipo objetivo, qué quedó únicamente compilado o simulado y qué está pendiente. Separa la evidencia de publicación de las pruebas locales. Usa primero esta tabla y después las dos tablas técnicas para cada edición que hayas trabajado.

| Entrega | Sistema y alcance | Revisión y etiqueta | Enlace de descarga público | SHA-256 y firma | Prueba en Mac mini M4 | Recuperación |
|---|---|---|---|---|---|---|
| Normal | Versión de Windows y función del instalador | Datos reales | URL verificada o pendiente | Resultado | Resultado | Resultado |
| Rust | Variante completa o híbrida | Datos reales o pendiente | URL verificada o pendiente | Resultado | Resultado | Resultado |

Indica también el enlace real al repositorio y el resultado de la revisión de privacidad. Si falta una publicación, declara qué la impide. El estado «pendiente de publicar» se mantiene hasta verificar que un tercero puede descargar el instalador sin credenciales.

| Controlador | Primera pasada | Segunda pasada | Cambio y archivos | Estado de Rust | Prueba en destino | Limitación pendiente |
|---|---|---|---|---|---|---|
| Nombre real | Hallazgo y acción | Hallazgo y acción | Rutas | Decisión | Estado y evidencia | Dependencia concreta |

| Carga y métrica | Unidad | A original | B primera pasada | C final | Variación C frente a A | Muestras y dispersión | Veredicto |
|---|---|---|---|---|---|---|---|
| Medición real | Unidad real | Valor | Valor | Valor | Cambio | Datos de la prueba | Resultado |

Responde expresamente a estas preguntas al cerrar.

1. ¿Cuántos núcleos físicos y procesadores lógicos de CPU se confirmaron? ¿Qué paralelismo dio el mejor resultado y por qué?
2. ¿Qué pruebas demuestran que el trabajo se ejecutó en la GPU integrada de 10 núcleos del M4? ¿Qué parte de la actividad fue observable bajo Windows?
3. ¿Qué fallos se reprodujeron, qué los causaba y qué prueba demuestra que se corrigieron?
4. ¿Qué ocurrió con la memoria de usuario, kernel y GPU después de los ciclos y de la carga prolongada?
5. ¿Qué se migró a Rust, qué se mantuvo en su lenguaje actual y por qué?
6. ¿Qué versión quedó realmente cargada y configurada? ¿Cómo se reproducen las pruebas y cómo se vuelve al estado previo?
7. ¿Cuál es el riesgo residual más importante y qué comprobación falta para reducirlo?
8. ¿Desde dónde inicia el usuario la instalación? ¿Se probó el recorrido completo con Aurora Silicon o solo el mantenimiento de los controladores en Windows?
9. ¿Qué versión de Windows ARM64 admite realmente cada instalador? ¿Qué falta para ofrecer Windows 12 ARM64 si todavía no está validado?
10. ¿Se verificaron la descarga pública de Normal antes de desarrollar Rust y la disponibilidad simultánea de ambas ediciones después de la segunda publicación?

En el informe privado incluye los comandos ejecutados, los resultados pertinentes y las rutas al código, sin credenciales ni datos privados. En GitHub usa rutas relativas al repositorio y ejemplos con datos ficticios. Separa los comandos ejecutados de los que preparaste para otro equipo. Indica las fuentes oficiales que sustentan decisiones de compatibilidad. No afirmes certificación, perfección, ausencia futura de fallos ni superioridad frente a otros controladores sin pruebas que lo respalden.

**Empieza por preservar el trabajo previo y comprobar qué falta para arrancar Windows ARM64 y ejecutar gráficos acelerados en el Mac mini M4.** Completa y publica primero la edición Normal. Comprueba su descarga antes de iniciar el desarrollo de la variante Rust. Al terminar, la comunidad debe poder identificar, descargar y recuperar cada edición por separado.
