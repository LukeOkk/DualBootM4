# HDMI nativo del Mac mini M4 en Windows — estado al 21-dic-2026

- La salida HDMI la lleva el DCP adoptado desde iBoot (`AppleDisplayExt`, «dcpext0») más una pantalla indirecta IddCx (`AppleDisplayExtIdd`). Windows ofrece 39 modos, hasta 3840×2160@60, 2560×1440@120 y 1920×1080@120 (enlace DP HBR3 ×4 sin DSC).
- `hdmi-arranque.sh` cambia al perfil HDMI y deja GPU + pantalla listas; `hdmi-auto.sh` (servicio `dualbootm4-hdmi-auto`) lo repite solo tras cada arranque de Windows.
- `lanzador-hdmi-1080p.diff`: el lanzador acepta, además de la disposición de memoria del arranque a 2560×1440, la medida con el monitor en modo 1080p.
- `idd-hw-render-b-display.diff` / `AppleDisplayExtIdd-hw-render.c`: pantalla indirecta con composición por GPU opcional (archivo `C:\ProgramData\DualBootM4\idd-hw-render`) y traza opcional (`idd.log`). Con `AgxwFirstDrawUmd` activo el escritorio se compone con la GPU Apple y se ve bien, pero al desactivarlo con un juego abierto Windows dio bugcheck 0x1A (PTE corrupto): **no usar como predeterminado todavía**.
- HDR, VRR y CEC: sin hacer. El DCP ofrece modos BT.2020/PQ de 10 bits; la pantalla indirecta es IddCx 1.8 BGRA8.
- Fuentes de la etapa (lanzador, aura, Mu, drivers): `../fuentes/hdmi-stage-fuentes-20261221.tar.xz`.
