#!/bin/bash
# Etapa 6 del repo (21-dic-2026, tarde): reserva local de GPU (Mu, lanzador, KMD), arreglos de CS2 en Vulkan
# (cola USC, espera cruzada cómputo→geometría), diagnósticos del KMD y scripts nuevos. Incremental sobre la etapa 5.
# No hace commit ni push: los hace quien llama, después de sanear (sanear-github.py) y auditar (auditar-github.py).
set -euo pipefail
R=~/dualbootm4-github; T=~/dualbootm4-tareas; U=$T/t06/usb4; E=$T/encargo; G=$E/gpu-resultados
H=~/dualbootm4-build/work/DualBootM4/hdmi-stage
TMP=/run/media/deck/<disco>/DualBootM4/gh-tmp; rm -rf "$TMP"; mkdir -p "$TMP"
mkdir -p $R/{gpu/kmd,gpu/umd,gpu/firmware,scripts/windows,scripts/t06,scripts/usb4,docs,fuentes,binarios}
# ---- GPU: kernel, usuario, firmware/lanzador ----
cp $G/kmd-g16r-0225-a-0231-reserva-local.diff $G/kmd-g16r-0231-a-0237-diagnostico-y-drenaje.diff $R/gpu/kmd/
cp $G/hk-memoria-commit-20261221.diff $G/mesa-usc-cola-y-codigo-20261221.diff $G/mesa-vigia-de-esperas-20261221.diff $R/gpu/umd/
cp $G/mu-j773g-reserva-gpu.diff $G/aura-lanzador-reserva-gpu.diff $R/gpu/firmware/
rm -f $R/fuentes/AppleAgxWddm-g16r-0.2.2.5.tar.xz
cp $G/AppleAgxWddm-g16r-0.2.2.17-fuentes.tar.xz $R/fuentes/
# ---- Mesa: parche completo del árbol de Windows contra 080cb044b (es el de referencia) ----
cp $G/mesa-aurora-080cb044b-completo-20261221.diff $R/gpu/umd/
mkdir -p $R/gpu/umd/archivos-nuevos && cp -r $G/mesa-archivos-nuevos/. $R/gpu/umd/archivos-nuevos/
# ---- todos los scripts y programas de prueba tal como están en Windows (solo código) ----
rm -rf $R/scripts/windows-completo && mkdir -p $R/scripts/windows-completo && cp -r $G/scripts-windows-completo/. $R/scripts/windows-completo/
# ---- scripts ----
find $G/scripts-0206 $G/hdmi-windows -maxdepth 1 -type f -size -300k \( -name '*.ps1' -o -name '*.cmd' -o -name '*.c' -o -name '*.cpp' -o -name '*.py' -o -name '*.sh' -o -name '*.frag' -o -name '*.vert' -o -name '*.comp' -o -name '*.h' -o -name '*.rc' \) -not -name '*.spv.h' -not -name '*.frag.h' -not -name '*.vert.h' -exec cp {} $R/scripts/windows/ \;
cp $T/t06/*.sh $T/t06/auditar-github.py $T/t06/sanear-github.py $R/scripts/t06/ 2>/dev/null || true
cp $U/*.py $U/*.sh $U/perfil-*.json $R/scripts/usb4/ 2>/dev/null || true
cp $U/windows-siempre.env.used-125 $R/scripts/usb4/windows-siempre.env.hdmi.ejemplo
cp $U/windows-siempre.env.used-125.con-pool $R/scripts/usb4/windows-siempre.env.hdmi-con-reserva-gpu.ejemplo
cp $U/windows-siempre.env.used-125.sin-pool $R/scripts/usb4/windows-siempre.env.hdmi-sin-reserva-gpu.ejemplo
# ---- documentos ----
cp $E/REGISTRO.md $R/docs/REGISTRO-encargo.md
# ---- fuentes de la etapa HDMI (Mu con la reserva de GPU, lanzador): solo texto ----
( cd $H && find proxy-adopt Glass mu aura -type f \( -name '*.py' -o -name '*.c' -o -name '*.h' -o -name '*.S' -o -name '*.inx' -o -name '*.inf' -o -name '*.dsc' -o -name '*.fdf' -o -name '*.dec' -o -name '*.asl' -o -name '*.sh' -o -name '*.ld' -o -name 'Makefile' -o -name '*.md' -o -name '*.rs' -o -name '*.toml' \) -size -2M -not -path '*/build/*' -not -path '*/Build/*' -not -path '*/__pycache__/*' -not -path '*/.git/*' -not -path '*/target/*' > $TMP/hdmi-lista.txt
  ls *.sh *.py *.env perfil.json 2>/dev/null >> $TMP/hdmi-lista.txt || true
  tar -cJf $R/fuentes/hdmi-stage-fuentes-20261221.tar.xz -T $TMP/hdmi-lista.txt )
# ---- binarios pequeños propios: Mu del perfil HDMI con la reserva de GPU ----
xz -T0 -9 -c $H/mu-adopt.fd > $R/binarios/MACMINI2024_EFI-hdmi-adopt.fd.xz
S=$R/binarios/SHA256SUMS.sin-comprimir
grep -v ' mu-adopt\.fd$\| adopt\.bin$' $S > $TMP/sumas.txt || true
( cd $H && sha256sum adopt.bin mu-adopt.fd ) >> $TMP/sumas.txt
cp $TMP/sumas.txt $S
rm -rf "$TMP"; echo "etapa 6 lista en $R"
