#!/bin/bash
# Etapa 5 del repo privado (21-dic-2026): GPU G16G (KMD/UMD), HDMI nativo (IDD, lanzador, servicio), scripts de
# Windows y del portátil, registro del encargo, encargos de Codex y fuentes de los drivers. Sin datos privados.
# No hace commit ni push: los hace quien llama, después de revisar.
set -euo pipefail
R=~/dualbootm4-github; T=~/dualbootm4-tareas; U=$T/t06/usb4; E=$T/encargo; G=$E/gpu-resultados
H=~/dualbootm4-build/work/DualBootM4/hdmi-stage; K=${KMDCLEAN:?ruta de kmdclean/drivers/AppleAgxWddm}
TMP=/run/media/deck/<disco>/DualBootM4/gh-tmp; rm -rf "$TMP"; mkdir -p "$TMP"
mkdir -p $R/{gpu/kmd,gpu/umd,hdmi,scripts/windows,scripts/t06,scripts/usb4/dbm-tools-v3,docs,codex,servicios,fuentes,glass/ramas,binarios}

# ---- GPU ----
cp $G/kmd-g16r-0212-a-0225.diff $R/gpu/kmd/
cp $G/mesa-umd-limpio-0220.diff $G/mesa-umd-limpio-0220-INFORME.md $R/gpu/umd/
tar -C "$(dirname "$K")" --exclude='graphify-out' --exclude='*.obj' --exclude='*.sys' --exclude='*.pdb' -cJf $R/fuentes/AppleAgxWddm-g16r-0.2.2.5.tar.xz "$(basename "$K")"
# ---- HDMI ----
rm -f $R/hdmi/idd-hw-render-b-display.diff $R/hdmi/AppleDisplayExtIdd-hw-render.c
cp $G/idd-hdr-hw-render-0127-4.diff $G/AppleDisplayExtIdd-0127-4.c $G/dcpext-color-j773g-0126-5.diff $G/AppleDisplayExt-0126-5.c $R/hdmi/
diff -u $H/proxy-adopt/aura/hv/__init__.py.antes-1080p $H/proxy-adopt/aura/hv/__init__.py > $R/hdmi/lanzador-hdmi-1080p.diff || true
cp $T/t06/hdmi-arranque.sh $T/t06/hdmi-auto.sh $R/hdmi/
# ---- scripts ----
find $G/scripts-0206 $G/hdmi-windows -maxdepth 1 -type f -size -300k \( -name '*.ps1' -o -name '*.cmd' -o -name '*.c' -o -name '*.cpp' -o -name '*.py' -o -name '*.sh' -o -name '*.frag' -o -name '*.vert' -o -name '*.comp' -o -name '*.h' \) -not -name '*.spv.h' -not -name '*.frag.h' -not -name '*.vert.h' -exec cp {} $R/scripts/windows/ \;
cp $T/t06/*.sh $R/scripts/t06/ 2>/dev/null || true
cp $U/*.py $U/*.sh $U/perfil-*.json $R/scripts/usb4/ 2>/dev/null || true
cp $U/dbm-tools-v3/*.py $R/scripts/usb4/dbm-tools-v3/
cp $U/windows-siempre.env.used-125 $R/scripts/usb4/windows-siempre.env.hdmi.ejemplo
for f in gpu-d6-20261218 audio-r0-20261218; do [ -f $U/windows-siempre.env.$f ] && cp $U/windows-siempre.env.$f $R/scripts/usb4/windows-siempre.env.$f.ejemplo; done
cp ~/.config/systemd/user/dualbootm4-*.service $R/servicios/
# ---- documentos ----
cp $E/REGISTRO.md $R/docs/REGISTRO-encargo.md
cp $T/ENCARGO-optimizar-drivers.md $R/docs/ 2>/dev/null || true
for f in gpu-primera-pasada.md instalador-analisis.md instalador-diseno.md plan-paquetes-B.md usb4-analisis.md; do [ -f $E/$f ] && cp $E/$f $R/docs/; done
cp $T/codex/encargo-*.txt $T/codex/resultado-*.txt $R/codex/ 2>/dev/null || true
# ---- ramas de trabajo de Glass y aura: diff contra upstream + archivos sin seguimiento ----
for d in $E/normal/Glass $E/normal/Glass-b-* $E/normal/Glass-render $E/normal/Glass-sonda; do
  n=$(basename $d); base=$(git -C $d merge-base HEAD upstream/unified-windows 2>/dev/null || true); [ -n "$base" ] || continue
  git -C $d diff "$base" -- . ':(exclude)*.bin' ':(exclude)*.sys' ':(exclude)*.dll' ':(exclude)*.cat' | xz -T0 -6 > $R/glass/ramas/$n-desde-${base:0:8}.patch.xz
  git -C $d ls-files --others --exclude-standard | grep -v -E '\.(bin|sys|dll|exe|pdb|obj|cat|cab|etl|dmp|trx|sig|clm_blob|txcap_blob)$|__pycache__' > $TMP/sin-seguimiento.txt || true
  [ -s $TMP/sin-seguimiento.txt ] && tar -C $d -cJf $R/glass/ramas/$n-archivos-nuevos.tar.xz -T $TMP/sin-seguimiento.txt
done
d=$E/normal/aura-b-display
{ git -C $d diff HEAD; } | xz -T0 -6 > $R/aura/aura-b-display-desde-0eee4ebf.patch.xz
git -C $d ls-files --others --exclude-standard | grep -v -E '\.(bin|o|elf|d|macho)$|__pycache__|^build/' > $TMP/sin-seguimiento.txt || true
[ -s $TMP/sin-seguimiento.txt ] && tar -C $d -cJf $R/aura/aura-b-display-archivos-nuevos.tar.xz -T $TMP/sin-seguimiento.txt
# ---- fuentes de la etapa HDMI (adopción del DCP): solo texto ----
( cd $H && find proxy-adopt Glass mu aura -type f \( -name '*.py' -o -name '*.c' -o -name '*.h' -o -name '*.S' -o -name '*.inx' -o -name '*.inf' -o -name '*.dsc' -o -name '*.fdf' -o -name '*.dec' -o -name '*.asl' -o -name '*.sh' -o -name '*.ld' -o -name 'Makefile' -o -name '*.md' -o -name '*.rs' -o -name '*.toml' \) -size -2M -not -path '*/build/*' -not -path '*/Build/*' -not -path '*/__pycache__/*' -not -path '*/.git/*' -not -path '*/target/*' > $TMP/hdmi-lista.txt
  ls *.sh *.py *.env perfil.json 2>/dev/null >> $TMP/hdmi-lista.txt || true
  tar -cJf $R/fuentes/hdmi-stage-fuentes-20261221.tar.xz -T $TMP/hdmi-lista.txt )
# ---- binarios pequeños propios ----
cp $H/adopt.bin $R/binarios/aura-hdmi-adopt.bin
xz -T0 -9 -c $H/mu-adopt.fd > $R/binarios/MACMINI2024_EFI-hdmi-adopt.fd.xz
( cd $H && sha256sum adopt.bin mu-adopt.fd ) >> $R/binarios/SHA256SUMS.sin-comprimir
rm -rf "$TMP"; echo "etapa 5 lista en $R"
