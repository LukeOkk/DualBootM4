# GPU Apple M4 (G16G) en Windows — estado al 21-dic-2026 (noche)

Paquete instalado y validado: `AppleAgxWddm` 0.2.2.17 (modo solo-render «G16R»). Instalable: publicación `v0.2.2.17-gpu`
del repositorio (zip sin firmar + `instalar-gpu.ps1`). Drivers de usuario de Mesa/Aurora (D3D11 y Vulkan): x64 con todos los parches de abajo;
ARM64 todavía sin recompilar con los del 21-dic.

| Archivo | Qué es |
|---|---|
| `kmd/kmd-g16r-0212-a-0225.diff` | Driver de kernel sobre el árbol G16R del 19-dic: tabla de Globals del M4, recuperación en caliente del firmware, registro del gestor de PB, `DescribeAllocation` en adaptador solo-render, parámetros del bugcheck. |
| `kmd/kmd-g16r-0225-a-0231-reserva-local.diff` | Reserva local de GPU: un bloque de RAM contigua reservado por el firmware se usa como segmento local de VidMm con páginas nativas de 16 KiB (sin copias sombra). Incluye la recuperación con el pestillo de falta levantado y el rechazo seguro de traslados no autenticados. |
| `kmd/kmd-g16r-0231-a-0237-diagnostico-y-drenaje.diff` | Diagnóstico en el registro (eventos del firmware, foto del búfer de parámetros, de las colas y de las barreras en cada falta) y el arreglo del atasco de CS2: un render no se encadena detrás de cómputos en vuelo (`AgxwCrossDrain`, bit 1). |
| `firmware/mu-j773g-reserva-gpu.diff`, `firmware/aura-lanzador-reserva-gpu.diff` | Lado del firmware de la reserva: el lanzador pasa `/chosen/aura,windows-gpu-pool-j773g`, Mu la reserva y la publica como décimo recurso de memoria del dispositivo ACPI de la GPU. |
| `umd/mesa-aurora-080cb044b-completo-20261221.diff` | **Parche completo y de referencia** del driver de usuario: todo el árbol de Windows contra Mesa/Aurora `080cb044b` (24 archivos; el archivo nuevo va en `umd/archivos-nuevos/`). Los demás parches de `umd/` son pasos parciales, por historia. Incluye el diagnóstico `AURORA_FRAME_STATS=1`. |
| `umd/mesa-umd-limpio-0220.diff` | Driver de usuario sobre Mesa/Aurora 080cb044b (22 archivos): superficies cross-adapter, pantalla indirecta, ventana USC de D3D11, límites de memoria, caché de shaders, WSI. |
| `umd/hk-memoria-commit-20261221.diff` | Vulkan: la memoria disponible en Windows sale del compromiso libre. |
| `umd/mesa-usc-cola-y-codigo-20261221.diff` | Vulkan: cada BO de la ventana de shaders lleva su guarda de 64 KiB mapeada (el firmware lee hasta 384 B más allá del final y en G16G una lectura sin mapear lo detiene); trozos de código de 4 MiB; registros `AURORA_USC_LOG` y `AURORA_CODE_STATS`. |
| `umd/mesa-vigia-de-esperas-20261221.diff` | Diagnóstico opcional (`AURORA_STALL_LOG=1`), apagado por defecto y sin validar: ver el registro. |
| `../fuentes/AppleAgxWddm-g16r-0.2.2.17-fuentes.tar.xz` | Fuente completa del driver de kernel. |
| `../scripts/windows/` | Programas de prueba (D3D11/Vulkan, presión de memoria, censo), compilación, instalación y diagnóstico (`fwdiag.ps1` + `fwdiag.py`). |

## Qué funciona

- D3D11 y Vulkan pasan las pruebas propias en x64 (y pasaban en ARM64 antes de los últimos cambios del UMD).
- Con la reserva local de 4064 MiB (Windows ve 11,2 GB) desaparecen la corrupción y la lentitud bajo presión de memoria para todo lo que cabe en la reserva.
- Counter-Strike 2 en Vulkan llega al menú principal y la escena 3D se anima de forma continua, sin faltas del firmware ni pantallazos (tandas de 3–4 minutos). Va a unos 7 fps a 1280×720: la GPU está al ~6 % y el límite es un hilo de CPU del juego (emulado x64) con ~300 renders por fotograma.

## Pendiente

- Rendimiento de CS2 (CPU por render, número de renders por fotograma); partida real, no solo el menú.
- CS2 en D3D11 con la reserva; D3D12.
- Memoria que desborda la reserva bajo presión (conjunto de escritura de las copias sombra), traslados entre reserva y memoria del sistema sin validar, tamaño del montón de Vulkan a partir de RAM + reserva.
- Que el driver de usuario marque el dispositivo como perdido cuando el kernel aborta un trabajo por tiempo.

Detalle día a día en `../docs/REGISTRO-encargo.md`.
