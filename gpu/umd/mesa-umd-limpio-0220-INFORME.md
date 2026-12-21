# Limpieza de Mesa para Windows

Sobre la base local `59146e5` (upstream `080cb044b`), quedan **21 archivos modificados y 1 alta**, con **842 inserciones y 334 eliminaciones**. Otros 15 archivos volvieron exactamente a la base. Las rutas de la tabla son relativas a `mesa/`.

`limpio.diff` es la salida de `git -C mesa diff`. Marqué la prueba con `git add --intent-to-add` para incluirla como alta sin preparar su contenido para un commit. Solo le quité una línea vacía al final para que pase `git diff --check`.

## Revisión por archivo

| Archivo | Arreglo conservado o estado final | Diagnóstico retirado |
|---|---|---|
| `meson.build` | Permite la caché sin compresión en Windows y pide SPIRV-Tools estático en ese destino. | — |
| `src/aurora/compiler/agx3_lower_texture_publications.c` | Comprueba que haya una muestra de textura de seis fuentes antes de leer `lod_mode` y `src[1]`. | — |
| `src/aurora/lib/agx_bo.c` | Igual a la base. | Contadores, marcas de expulsión, registro de fallos de asignación y cabeceras auxiliares. |
| `src/aurora/lib/agx_bridge_vma.c` | Amplía la ventana USC de D3D11 con el intervalo [1088 MiB, 2 GiB) y deja la mitad superior a Vulkan en la configuración indicada. | — |
| `src/aurora/lib/agx_device.c` | Ajusta el comienzo y tamaño de la ventana USC local de Vulkan al mismo reparto. | Volcado de direcciones en `layout.txt` y marca de expulsión. |
| `src/aurora/lib/agx_device_d3dkmt.c` | Conserva la selección de AppleAgxWddm para IddCx, la dirección del ioctl de cola y la sincronización explícita opcional en ambos envíos v6. | Hilo sonda, histogramas, contadores de eventos, registros de memoria, etiquetas de `errno`, `psapi.h` y duplicado de `stdarg.h`. |
| `src/aurora/lib/agx_linker.c` | Igual a la base. La validación de las particiones de color ya devolvía `false`. | El único añadido era un `fprintf` a `stderr` antes de ese retorno. |
| `src/aurora/lib/meson.build` | Da un valor predeterminado al directorio del contrato WDDM y permite habilitar D3DKMT sin especificarlo. | — |
| `src/aurora/libagx/meson.build` | Genera `libagx.raw.spv` y pasa ese intermedio por `order_spirv.py` para producir `libagx.spv`. | — |
| `src/aurora/vulkan/hk_cmd_buffer.c` | Igual a la base. | Recorrido y registro de barreras de atlas. |
| `src/aurora/vulkan/hk_cmd_clear.c` | Igual a la base. | Registro del borrado de imágenes de atlas. |
| `src/aurora/vulkan/hk_cmd_draw.c` | Igual a la base. | Inspección de imágenes de color al iniciar el renderizado. |
| `src/aurora/vulkan/hk_cmd_meta.c` | Igual a la base. | Trazas de blits y copias de imágenes y búferes. |
| `src/aurora/vulkan/hk_device.c` | Igual a la base. | Envoltorio y métricas de asignación de código de shaders. |
| `src/aurora/vulkan/hk_device_memory.c` | Reserva en Windows el mayor entre 256 MiB y el 2 % de RAM. Limita por RAM y commit disponible con 768 MiB de margen adicional. Aplica `AGX_BO_NO_CPU_MAP` a memoria privada apta. | — |
| `src/aurora/vulkan/hk_device_memory.h` | Declara `hk_os_available_memory()`. | — |
| `src/aurora/vulkan/hk_event.c` | Igual a la base. | Contadores y cambio del sondeo mediante archivo bandera. |
| `src/aurora/vulkan/hk_image.c` | Igual a la base. | Registro de la asociación de memoria al atlas. |
| `src/aurora/vulkan/hk_image_view.c` | Igual a la base. | Detección y puntero global del atlas, registro de vistas, tabla de combinaciones y cabeceras auxiliares. |
| `src/aurora/vulkan/hk_instance.c` | Incorpora las secciones de código PE a la clave de compilación tras comprobar sus límites. | Redirección de `stderr` y las dos consultas al archivo que congelaba la clave. |
| `src/aurora/vulkan/hk_physical_device.c` | Limita el heap y la asignación a un cuarto de la RAM en la ruta de Windows y usa la misma disponibilidad para el presupuesto. | — |
| `src/aurora/vulkan/hk_queue.c` | Reserva hasta una señal por comando cuando v6 divide los envíos por páginas escritas. | `HK_MEM_PROBE`, contadores de señales, muestras de memoria, volcados del atlas y cabeceras añadidas para ellos. |
| `src/aurora/vulkan/hk_shader.c` | Igual a la base. | Cronometraje, serialización adicional de NIR y contadores de tamaños y compilaciones. |
| `src/aurora/vulkan/hk_wsi.c` | Usa GDI por defecto. Permite solicitar DXGI con `HK_WSI_DXGI=1` fuera de G18. | — |
| `src/aurora/vulkan/meson.build` | Añade a Honeykrisp en Windows el directorio de cabeceras del contrato WDDM de la biblioteca Aurora. | — |
| `src/compiler/clc/mesa_clc.c` | Abre la salida SPIR-V en modo binario para evitar la conversión de saltos de línea en Windows. | — |
| `src/gallium/drivers/aurora/agx_batch.c` | Igual a la base. | Marca de expulsión tras rechazo del envío. |
| `src/gallium/frontends/aurora_d3d11/aurora_adapter.c` | `AgxwFirstDrawExes` restringe `AgxwFirstDrawAll` por nombre de ejecutable, separado por punto y coma y sin distinguir mayúsculas. Deniega la vía general si no abre la clave. Mantiene las reglas previas para DWM y las pruebas. | — |
| `src/gallium/frontends/aurora_d3d11/aurora_resource.c` | Detecta superficies entre adaptadores, alinea el pitch a 128 bytes y las filas a múltiplos de cuatro. Amplía el error de `AllocateCb` con bind, misc y uso. | — |
| `src/util/disk_cache.c` | Conserva la caché Win32, claves por arquitectura, trabajos pendientes, cancelación, validación, límite de tamaño y marcadores separados. | Contadores por etapa, trazas de creación, lectura y escritura, y duplicado de `stdio.h`. |
| `src/util/disk_cache_os.c` | Implementa rutas Unicode, bloqueo de índice, publicación de entradas, recuento y expulsión por antigüedad en Windows. | — |
| `src/util/disk_cache_os.h` | Declara las operaciones Win32 de directorio, bloqueo y actualización del índice. | — |
| `src/util/meson.build` | Permite construir la prueba Win32 independiente y registrarla con las pruebas activadas. Excluye allí la prueba POSIX. | — |
| `src/util/tests/cache_win32.c` | Alta de la prueba de desactivación, rutas Unicode, persistencia, claves, corrupción, reemplazo, expulsión y borrado. | — |
| `src/vulkan/runtime/vk_log.c` | Igual a la base. | Copia de errores Vulkan a `vkerr.txt`. |
| `src/vulkan/runtime/vk_shader_module.c` | Igual a la base. | Detección y volcado de módulos SPIR-V de fragmento y cabecera auxiliar. |
| `src/vulkan/wsi/wsi_common_win32.cpp` | Igual a la base. La vía GDI ya existía y la opción predeterminada se selecciona en `hk_wsi.c`. | Contadores de creación y destrucción de cadenas de presentación y muestreo de fotogramas GDI. |

## Criterios de separación

- En `agx_device_d3dkmt.c`, `_IOC_DIR(DRM_IOCTL_ASAHI_QUEUE_CREATE)` reproduce la dirección que usan los emisores en `agx_device.c`, líneas 2764–2766 y 2824–2830. Cambia la construcción de la solicitud heredada y no genera trazas.
- `d3dkmt_force_explicit_sync()` tiene prototipo en la línea 48 y se usa en `d3dkmt_flush_ctx` y `d3dkmt_submit`. Guarda el resultado con accesos atómicos y exige el valor exacto `AURORA_D3DKMT_SYNC_EXPLICIT_ALL=1`. Es una solución temporal para escrituras de D3D11 que el seguimiento de rangos sucios de BO `EXPLICIT_CPU_SYNC` puede perder. Sigue vigente el mecanismo automático de respaldo.
- Mantuve íntegro el bloque de recuperación de IddCx, incluido el aviso de redirección cuando adopta el adaptador real tras validar `GET_PARAMS`.
- En `disk_cache.c` conservé las estadísticas opcionales de aciertos y fallos de `MESA_SHADER_CACHE_SHOW_STATS` (líneas 68–69, 341, 368–369 y 547–552). Están desactivadas por defecto y replican la opción de Mesa ya presente en la rama POSIX (líneas 875, 1053 y 1377). Eliminé los contadores temporales que se ejecutaban sin activar esa opción.

## DUDAS

Ambos cambios afectan a la compilación y quedaron conservados. Las líneas corresponden al árbol limpio.

- `src/aurora/lib/meson.build`, líneas 143–144. El valor predeterminado `../../../../deck/sonda-01905/arbol/drivers/AppleAgxWddm/core` parece local. No se puede confirmar si corresponde al entorno de destino. Se puede sustituir mediante `ntagx_wddm_contract_core`.
- `src/aurora/libagx/meson.build`, líneas 20 y 49–53. El paso de reordenación depende de `../../../../toolchain/mesa/order_spirv.py`, ausente del material entregado. No se pudo verificar qué reordenación realiza ni si debe aplicarse en todos los destinos.

## Comprobaciones

Sin red ni compilación. La prueba Win32 no se ejecutó.

- `git -C mesa diff --check` y `git -C mesa apply --check --reverse ../limpio.diff` pasaron sin errores.
- Apliqué el parche sobre `HEAD` en un índice temporal aislado con `git apply --cached`. Su diff coincidió byte a byte con `limpio.diff` y no hubo diferencias frente al árbol limpio.
- Comparé con `HEAD` los 15 archivos restaurados. Revisé el equilibrio de llaves, corchetes, paréntesis y condicionales del preprocesador en los 17 archivos C y cabeceras del parche. Revisé las variables de los bloques mixtos y comprobé el prototipo y los dos usos del interruptor. Son comprobaciones estáticas.
- Ninguna línea añadida coincide con el patrón solicitado. Las 13 coincidencias del árbol ya existían en la base. Ocho son comentarios con «users» o «userspace». Las otras cinco son la declaración y los usos del campo `users` en `hk_shader.c` (3408, 3426, 3458, 3464 y 3469), ajeno al diagnóstico.

### Búsqueda solicitada

```console
$ grep -rn -i "dbm\|hkmem\|vkerr\|evict\.txt\|layout\.txt\|cache-key-estable\|eventos-sin-sondeo\|Users" mesa/src mesa/meson.build
mesa/src/util/disk_cache_os.c:1337:   /* If running as a users other than the real user disable cache */
mesa/src/aurora/lib/agx_device_d3dkmt.c:6653:    * vm->kernel_start/kernel_end are INPUTS on DRM -- userspace picks where
mesa/src/aurora/lib/agx_bo.c:1083:      /* Three unrelated failures reach here -- GEM_CREATE, the userspace VA
mesa/src/aurora/lib/agx_device.c:1322:    * userspace setup above. Release the partially initialized entry and its
mesa/src/aurora/vulkan/hk_shader.c:3408:                  unsigned users;
mesa/src/aurora/vulkan/hk_shader.c:3426:                     wins[w_idx].users = 0;
mesa/src/aurora/vulkan/hk_shader.c:3458:                              if (wins[w_idx].users == 0 && j == i)
mesa/src/aurora/vulkan/hk_shader.c:3464:                           wins[w_idx].users++;
mesa/src/aurora/vulkan/hk_shader.c:3469:                     if (wins[w_idx].users >= 2 && wins[w_idx].has_merged) {
mesa/src/aurora/vulkan/hk_shader.c:7396:   /* Rewrite aligned-stride index users inside the cloned fast loop only.
mesa/src/aurora/vulkan/hk_physical_device.c:1520:       * VM_BIND without a per-submit BO list, and userspace indexes BOs in a
mesa/src/aurora/vulkan/hk_image_view.c:449:       * can instead point to a secondary page table controlled in userspace.
mesa/meson.build:2594:  # meson doesn't order users of a cmake dependency after the targets that
```

### Estadísticas del parche

```console
$ git -C mesa diff --stat
 meson.build                                        |   5 +-
 .../compiler/agx3_lower_texture_publications.c     |  11 +-
 src/aurora/lib/agx_bridge_vma.c                    |  17 +
 src/aurora/lib/agx_device.c                        |   6 +
 src/aurora/lib/agx_device_d3dkmt.c                 |  84 +++-
 src/aurora/lib/meson.build                         |   2 +-
 src/aurora/libagx/meson.build                      |   8 +-
 src/aurora/vulkan/hk_device_memory.c               |  53 ++-
 src/aurora/vulkan/hk_device_memory.h               |   1 +
 src/aurora/vulkan/hk_instance.c                    |  16 +
 src/aurora/vulkan/hk_physical_device.c             |  17 +-
 src/aurora/vulkan/hk_queue.c                       |   6 +
 src/aurora/vulkan/hk_wsi.c                         |   7 +-
 src/aurora/vulkan/meson.build                      |   2 +-
 src/compiler/clc/mesa_clc.c                        |   2 +-
 .../frontends/aurora_d3d11/aurora_adapter.c        |  29 ++
 .../frontends/aurora_d3d11/aurora_resource.c       |  23 +-
 src/util/disk_cache.c                              | 494 ++++++++-------------
 src/util/disk_cache_os.c                           | 257 ++++++++++-
 src/util/disk_cache_os.h                           |  18 +-
 src/util/meson.build                               |  14 +-
 src/util/tests/cache_win32.c                       | 104 +++++
 22 files changed, 842 insertions(+), 334 deletions(-)
```
