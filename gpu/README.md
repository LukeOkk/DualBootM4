# GPU Apple M4 (G16G) en Windows — estado al 21-dic-2026

Paquete instalado: `AppleAgxWddm` 0.2.2.5 (modo solo-render «G16R») + drivers de usuario de Mesa/Aurora (D3D11 y Vulkan, x64 y ARM64).

| Archivo | Qué es |
|---|---|
| `kmd/kmd-g16r-0212-a-0225.diff` | Arreglos del driver de kernel sobre el árbol G16R del 19-dic: tabla de Globals del M4 (tiempos de progreso 3D/TA y `fault_control`), recuperación en caliente del firmware (fases 1→2→3→0), registro del gestor de PB, `DescribeAllocation` en adaptador solo-render, parámetros del bugcheck, y el cambio de upstream ab58489d (contextos de IddCx). |
| `../fuentes/AppleAgxWddm-g16r-0.2.2.5.tar.xz` | Fuente completa del driver de kernel con esos arreglos. |
| `umd/mesa-umd-limpio-0220.diff` | Arreglos del driver de usuario sobre Mesa/Aurora 080cb044b (22 archivos): superficies cross-adapter, redirección al adaptador real cuando hay pantalla indirecta, ventana USC de D3D11, memoria privada sin mapa de CPU en Vulkan, límites de memoria, caché de shaders en disco para Windows, WSI por GDI. `umd/…INFORME.md` lo detalla archivo por archivo. |
| `../scripts/windows/` | Programas de prueba (D3D11/Vulkan) y scripts de compilación, instalación y diagnóstico usados en Windows. |

Resultado: D3D11 y Vulkan pasan las pruebas en x64 y ARM64. Counter-Strike 2 arranca en D3D11 (estable con `AURORA_D3DKMT_SYNC_EXPLICIT_ALL=1`) pero su ventana no se ve y va a ~5 fps; en Vulkan llega al menú con defectos. Ver `../docs/REGISTRO-encargo.md` para el detalle día a día.

Pendiente: composición del escritorio por GPU (ver `../hdmi/`), seguimiento de rangos sucios de BO con sincronización explícita, reserva de memoria física del KMD bajo presión, D3D12.
