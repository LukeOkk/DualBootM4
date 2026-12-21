#!/bin/bash
# gpu-desplegar-sonda.sh ARBOL VERSION   (p. ej. .../Glass-sonda 0.1.904)
# Sube common/drivers/include/tools del árbol a Windows, compila la sonda con build-agx-wddm.ps1
# (INX de sonda J773g por defecto), la añade al almacén con pnputil y, si GPU0 está presente, la instala.
# No arma nada ni reinicia: eso lo hace gpu-ciclo.sh + gpu-sesion-g16.ps1.
set -u
A="$1"; V="$2"; C=$(echo "$V" | tr -d .)          # 0.1.904 -> 01904
S=/tmp/claude-1000/s/364554157834/scratchpad; T=$S/sonda$C.tgz
grep -q "DriverVer *= *12/18/2026,$V.0" "$A/drivers/AppleAgxWddm/AppleAgxWddmJ773gProbe.inx" || { echo "el INX de $A no es $V.0"; exit 2; }
(cd "$A" && tar -czf $T common drivers include tools) || exit 2
echo "subo $(stat -c %s $T) B"
timeout 300 scp -q $T dbm-windows:dbm-windows/deck/sonda$C.tgz || { echo "scp falló"; exit 3; }
rm -f $T
f() { tr -d '\r' | iconv -f cp850 -t utf-8 | grep -v -E '^(#< CLIXML|<Objs|<S S=)' | cut -c1-220; }
timeout 1800 ssh dbm-windows "\$d=\"\$env:USERPROFILE\\dbm-windows\\deck\\sonda-$C\\arbol\"; \$o=\"\$env:USERPROFILE\\dbm-windows\\build-sonda-$C\"; Remove-Item -Recurse -Force \$d -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Force \$d | Out-Null; tar -xzf \"\$env:USERPROFILE\\dbm-windows\\deck\\sonda$C.tgz\" -C \$d; powershell -NoProfile -ExecutionPolicy Bypass -File \"\$env:USERPROFILE\\dbm-windows\\scripts\\build-agx-wddm.ps1\" -Glass \$d -DriverVer '12/18/2026,$V.0' -Out \$o *>&1 | Select-Object -Last 10; 'rc=' + \$LASTEXITCODE; if (Test-Path \"\$o\\AppleAgxWddm.sys\") { Get-ChildItem \$o -File | ForEach-Object { \$_.Name + ' ' + \$_.Length + ' ' + (Get-FileHash \$_.FullName).Hash.Substring(0,16) } } else { 'SIN .sys'; exit 4 }" 2>&1 | f
[ ${PIPESTATUS[0]} -eq 0 ] || { echo "compilación falló"; exit 4; }
timeout 300 ssh dbm-windows "\$o=\"\$env:USERPROFILE\\dbm-windows\\build-sonda-$C\"; pnputil /add-driver \"\$o\\AppleAgxWddm.inf\" /install 2>&1 | Select-Object -Last 4; 'rc=' + \$LASTEXITCODE; \$g=@(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { \$_.InstanceId -like 'ACPI\\AURA8132*' }); 'GPU0 presente: ' + \$g.Count; foreach (\$x in \$g) { (Get-PnpDeviceProperty -InstanceId \$x.InstanceId -KeyName DEVPKEY_Device_DriverVersion).Data + ' ' + (Get-PnpDeviceProperty -InstanceId \$x.InstanceId -KeyName DEVPKEY_Device_DriverInfPath).Data }" 2>&1 | f
