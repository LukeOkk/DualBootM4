# HDMI nativo del Mac mini M4 en Windows — estado al 21-dic-2026

- La salida HDMI la lleva el DCP adoptado desde iBoot (`AppleDisplayExt`, «dcpext0») más una pantalla indirecta IddCx (`AppleDisplayExtIdd`). Windows ofrece 39 modos, hasta 3840×2160@60, 2560×1440@120 y 1920×1080@120 (enlace DP HBR3 ×4 sin DSC).
- `hdmi-arranque.sh` cambia al perfil HDMI y deja GPU + pantalla listas; `hdmi-auto.sh` (servicio `dualbootm4-hdmi-auto`) lo repite solo tras cada arranque de Windows.
- `lanzador-hdmi-1080p.diff`: el lanzador acepta, además de la disposición de memoria del arranque a 2560×1440, la medida con el monitor en modo 1080p.
- `idd-hdr-hw-render-0127-4.diff` / `AppleDisplayExtIdd-0127-4.c`: pantalla indirecta 0.1.27.4 (IddCx 1.10) con **HDR** (archivo `C:\ProgramData\DualBootM4\idd-hdr`: EDID sintético con metadatos HDR, imagen FP16 de Windows convertida a BT.2020/PQ de 10 bits), composición por GPU opcional (`idd-hw-render`) y traza opcional (`idd.log`).
- `dcpext-color-j773g-0126-5.diff` / `AppleDisplayExt-0126-5.c`: controlador HDMI 0.1.26.5, que permite cambiar el modo de color del enlace en el M4 (elige HDR si cabe para la resolución activa) sin poder quedar en error si el DCP rechaza una descripción de capa.
- HDR: funciona de punta a punta (Windows lo activa, el enlace pasa a un modo HDR, llegan cuadros); a 1440p/120 Hz el enlace usa YCbCr 4:2:2 de 12 bits. Los colores no están verificados a ojo; si salen mal, probar `hdr-layer-cs-1` o `hdr-layer-cs-2` en la misma carpeta. Cuesta ~4 núcleos porque el escritorio se compone por CPU.
- Composición por GPU: con `AgxwFirstDrawUmd` el escritorio se compone con la GPU Apple y se ve bien, pero al desactivarlo con un juego abierto Windows dio bugcheck 0x1A (PTE corrupto): **no usar como predeterminado todavía**.
- VRR/DRR: imposible con pantalla indirecta (IddCx exige `vSyncFreqDivider` fijo y no tiene VRR). CEC: el árbol de dispositivos no expone ninguna función CEC.
- Fuentes de la etapa (lanzador, aura, Mu, drivers): `../fuentes/hdmi-stage-fuentes-20261221.tar.xz`.
