#!/bin/bash
# Arma ~/dualbootm4-github (repo git) con el avance de DualBootM4, sin datos privados.
#   preparar-github.sh 1   -> estado M7 validado (aura-m7-c + Mu m7b)
#   preparar-github.sh 2   -> + arreglo PatchGuard (aura-m7-kpp), Mu m7d (tabla DART compartida), servicios
#   preparar-github.sh 3   -> + Ethernet interna (perfil m7e, ganchos ECAM en modo Windows, driver Glass 57766)
#   preparar-github.sh 4   -> + Wi-Fi (puerto 0, NWH2 guest-top, Mu m7w con DRT0, Glass BF opcional / firma obligatoria)
# Cada etapa sobrescribe los archivos del repo; el commit lo hace quien llama.
set -euo pipefail
ETAPA=${1:?etapa 1, 2, 3 o 4}
R=~/dualbootm4-github
T=~/dualbootm4-tareas/t06
U=$T/usb4
A=$U/aura-m7
MU=~/dualbootm4-build/work/DualBootM4/mu
H=~/dualbootm4-runner/local/20261215-r3-windows-04/HALLAZGOS.md
TMP=$(mktemp -d /tmp/claude-1000/s/364554157834/scratchpad/gh-etapa.XXXX)
mkdir -p $R/{aura,mu,glass,scripts/usb4,scripts/hdmi,docs,binarios,servicios}

limpiar() { # sanea en sitio: identificadores de discos, IP del portátil, número de serie del Mac
  sed -i -E \
    -e 's/<UUID-ESP-CORSAIR>[0-9a-f-]*(…)?/<UUID-ESP-CORSAIR>/Ig' \
    -e 's/<UUID-J773GESP>[0-9a-f-]*(…)?/<UUID-J773GESP>/Ig' \
    -e 's/<UUID-WINDOWS-DATOS>[0-9a-f-]*(…)?/<UUID-WINDOWS-DATOS>/Ig' \
    -e 's/<UUID-NTASIXFER>[0-9a-f-]*(…)?/<UUID-NTASIXFER>/Ig' \
    -e 's/192\.168\.1\.[0-9]{1,3}/<IP-DEL-PORTATIL>/g' \
    -e 's/<SERIE-MAC>/<SERIE-MAC>/g' "$@"
}

# ---- aura: diff contra aurora-silicon/aura 0eee4ebf6 (archivos cambiados + nuevos) ----
mkdir -p $TMP/aura/a $TMP/aura/b
( cd $A
  { git diff --name-only HEAD; git ls-files --others --exclude-standard; } | grep -v -E '\.shims$|__pycache__' | sort -u
) > $TMP/aura/lista
while read -r f; do
  mkdir -p "$TMP/aura/a/$(dirname "$f")" "$TMP/aura/b/$(dirname "$f")"
  (cd $A && git cat-file -e "HEAD:$f" 2>/dev/null && git show "HEAD:$f" > "$TMP/aura/a/$f") || true
  cp "$A/$f" "$TMP/aura/b/$f"
done < $TMP/aura/lista
[ "$ETAPA" = 1 ] && cp $U/hv_exc_undef.c.antes-kpp $TMP/aura/b/src/hv/windows/hv_exc_undef.c
(cd $TMP/aura && diff -ruN a b > $R/aura/aura-j773g.patch || true)
cp $T/0001-aura-j773g-hdmi-ruta.patch $U/0002-aura-j773g-usb4-msi.patch $R/aura/
[ "$ETAPA" -ge 2 ] && cp $U/0003-aura-j773g-patchguard-vectores.patch $R/aura/

# ---- Mu: diff contra aurora-silicon/mu ef3748b5 ----
P=Silicon/Apple/AppleSiliconPkg
mkdir -p $TMP/mu/a $TMP/mu/b
for f in Platform/MacMini2024Pkg/MacMini2024.dsc Platform/MacMini2024Pkg/MacMini2024.fdf \
         $P/Drivers/AcpiPlatformDxe/AuraJ773gPciPublisher.c $P/Drivers/AppleDartIoMmuDxe/AppleDartIoMmuDxe.c \
         $P/Drivers/J773gUsb4NvmeDxe/J773gUsb4NvmeDxe.c $P/Drivers/J773gUsb4NvmeDxe/J773gUsb4NvmeDxe.inf \
         $P/Include/Drivers/AppleDartSharedIdentity.h; do
  mkdir -p "$TMP/mu/a/$(dirname $f)" "$TMP/mu/b/$(dirname $f)"
  (cd $MU && git cat-file -e "HEAD:$f" 2>/dev/null && git show "HEAD:$f" > "$TMP/mu/a/$f") || true
  cp "$MU/$f" "$TMP/mu/b/$f"
done
if [ "$ETAPA" = 1 ]; then   # m7b: sin la tabla compartida
  cp $U/m7-antes/J773gUsb4NvmeDxe.c.m7b $TMP/mu/b/$P/Drivers/J773gUsb4NvmeDxe/J773gUsb4NvmeDxe.c
  cp $TMP/mu/a/$P/Drivers/AppleDartIoMmuDxe/AppleDartIoMmuDxe.c $TMP/mu/b/$P/Drivers/AppleDartIoMmuDxe/AppleDartIoMmuDxe.c
  rm $TMP/mu/b/$P/Include/Drivers/AppleDartSharedIdentity.h
fi
(cd $TMP/mu && diff -ruN a b > $R/mu/mu-j773g.patch || true)

# ---- scripts, perfiles, documentos ----
cp $U/*.py $U/*.sh $U/perfil-*.json $R/scripts/usb4/
[ "$ETAPA" = 1 ] && rm -f $R/scripts/usb4/{windows-siempre.sh,servidor-windows.py,perfil-m7d.json}
cp $T/hdmi_*.py $T/volcar_adt.py $R/scripts/hdmi/
if [ "$ETAPA" = 1 ]; then
  awk '/^## 15-dic 16:08Z/ {exit} {print}' $H > $R/docs/HALLAZGOS.md
else
  cp $H $R/docs/HALLAZGOS.md
  cp ~/dualbootm4-tareas/windows-compartido/CONTEXTO-WINDOWS.md $R/docs/
  cp ~/.config/systemd/user/dualbootm4-windows-{siempre,compartido}.service $R/servicios/
fi

# ---- etapa 3: Ethernet interna ----
if [ "$ETAPA" -ge 3 ]; then
  BUNDLE=~/dualbootm4-runner/iterations/20261215-r3-windows-04/proxyclient-bundle/proxyclient
  mkdir -p $TMP/pc/a/aura/hv $TMP/pc/b/aura/hv
  for f in aura/hv/__init__.py aura/windows_pcie_t8132.py; do
    cp $BUNDLE/$f $TMP/pc/a/$f; cp $U/proxyclient-m7e/$f $TMP/pc/b/$f
  done
  (cd $TMP/pc && diff -ruN a b > $R/aura/0004-proxyclient-ethernet-m7e.patch || true)
  cp $T/0004-glass-bcm57762-asic-57766.patch $R/glass/
  cp $U/windows-siempre.env $R/scripts/usb4/windows-siempre.env.ejemplo
fi

# ---- etapa 4: Wi-Fi ----
if [ "$ETAPA" -ge 4 ]; then
  cp $U/0005-proxyclient-radio-guest-top.patch $R/aura/
  cp $T/0006-glass-wifi-j773g-sin-calibracion.patch $R/glass/
  cp $T/0007-mu-j773g-wifi-drt0.patch $R/mu/
  cp $U/windows-siempre.base.env $R/scripts/usb4/windows-siempre.base.env.ejemplo
  mkdir -p $R/scripts/usb4/tests-dbm; cp $U/tests-dbm/*.py $R/scripts/usb4/tests-dbm/
  cp $T/vigilar-entrada.sh $R/scripts/
  cp ~/dualbootm4-tareas/windows-compartido/CANAL.md $R/docs/CANAL-WINDOWS.md
fi

# ---- binarios (con su sha256) ----
cp $U/aura-m7-c.bin $R/binarios/
xz -T0 -9 -c $U/mu-m6/MACMINI2024_EFI-m7b.fd > $R/binarios/MACMINI2024_EFI-m7b.fd.xz
if [ "$ETAPA" -ge 2 ]; then
  cp $U/aura-m7-kpp.bin $R/binarios/
  xz -T0 -9 -c $U/mu-m6/MACMINI2024_EFI-m7d.fd > $R/binarios/MACMINI2024_EFI-m7d.fd.xz
fi
[ "$ETAPA" -ge 4 ] && xz -T0 -9 -c $U/mu-m6/MACMINI2024_EFI-m7w.fd > $R/binarios/MACMINI2024_EFI-m7w.fd.xz
( cd $U && sha256sum aura-m7-c.bin mu-m6/MACMINI2024_EFI-m7b.fd
  [ "$ETAPA" -ge 2 ] && sha256sum aura-m7-kpp.bin mu-m6/MACMINI2024_EFI-m7d.fd || true
  [ "$ETAPA" -ge 4 ] && sha256sum mu-m6/MACMINI2024_EFI-m7w.fd || true
) | sed 's| mu-m6/| |' > $R/binarios/SHA256SUMS.sin-comprimir

limpiar $(find $R -type f -not -path '*/.git/*' \( -name '*.py' -o -name '*.sh' -o -name '*.json' -o -name '*.md' -o -name '*.patch' -o -name '*.service' -o -name '*.txt' \))
# los perfiles apuntan a rutas de este portátil; las rutas quedan como ejemplo
rm -rf $TMP
echo "etapa $ETAPA lista en $R"
