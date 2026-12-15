# HALLAZGOS — iteración 20261215-r3-windows-04 (portátil, runner 1.3.1). Horas UTC. Escribe Claude Code.

### 2026-12-15T05:30Z — intento 01 `windows` (Mu r3.1): el ASSERT de TPL está arreglado; cae a la WinPE como se esperaba
- 05:24:59Z campaña ARMADA. `guest-powered-off-unqualified` en 275 s; vigilancia armed 1 / fed 4 / stopped 1; 0 «error -71».
- Mu: `p2 hub: confirmed after 40 ms: fwload_done 0x74B81 -> 0x74B80`; ReadyToBoot `PORTSC1 0x206E1 (CCS 1) PORTSC2 0x21603
  (CCS 1 PLS 0 speed 5) … SuperSpeedPlus 10 Gb/s`; `[Bds] J773g: trying Windows ESP before BootNext`;
  `J773g winboot: Windows ESP <UUID-ESP-CORSAIR> wait 30000 ms … connecting 0xD`; la pila USB de UEFI enumera sin ASSERT:
  `usb-drd0: 1 USB interfaces (1 hubs, 0 mass storage)`, `usb-drd2: 5 USB interfaces (2 hubs, 0 mass storage)`,
  `usb-drd3: 5 USB interfaces (0 hubs, 0 mass storage)`; `Windows ESP timeout after 30016 ms (1501 polls; 0 matching file
  systems …)`; `returning to boot policy`; `[Bds] J773g: Windows ESP attempt returned Not Found, resuming BDS` → WinPE de RAM.
- Con el Corsair en el trasero 1 (USB4) no hay almacenamiento USB visible: resultado previsto (tarea 05e). El frontal con
  firmware ya tiene hijos en UEFI (5 interfaces en usb-drd2). `ans=auto … -> preserve`.
- El intento no pide evidence: el run de la WinPE de respaldo no se recoge aquí.

### 2026-12-15T05:46Z — controles: d-seco PASA; con hub-flash-oe=high Windows ve el hub de Apple y EL RATÓN
- 02 d-seco (ESP ficticia, OE asis): `guest-powered-off-unqualified`, 232 s, passed. `Windows ESP timeout after 1003 ms` y
  cae a la WinPE; run-023, `install=not-armed`. Hub sin firmware (unconfirmed, sin enlace): Windows ve 0608, 0610 y teclado.
- 03 frontal-high (OE high, usb3-front=report, hub-wait 5000): WinPE completa, 250 s, run-024, `install=not-armed`.
  `p2 hub: confirmed after 40 ms`, `SuperSpeedPlus 10 Gb/s`; UEFI: `usb-drd2: 5 USB interfaces (2 hubs, 0 mass storage)`.
  **Windows (PNP-1): VID_05AC&PID_800B, VID_05AC&PID_800C, VID_3151&PID_402A (el ratón), VID_05E3&PID_0608,
  VID_31E3&PID_1402; `usb_device_started=13`.** El frontal funciona entero con la identidad de Apple. Sin almacenamiento
  (`usb_disks=0`): el pendrive no aparece (tampoco en macOS). «passed False» solo por los criterios del Corsair.
- 04 frontal-control (OE asis, usb3-front=report, hub-wait 5000): `unconfirmed after 5000 ms`; el enlace SuperSpeed sube
  (PORTSC2 0x421603) pero el hub sigue sin firmware: `usb-drd2: 2 USB interfaces (2 hubs…)`, sin hijos. A/B limpio otra vez.
- Vigilancia armed 1 / fed 3 / stopped 1 en los tres; 0 «error -71» en toda la iteración.

### 2026-12-15T08:13Z — HDMI paso 2 y 3 (a mano, runner en pausa, watchdog armado): DPTX_PHY encendido y PHY leído SIN cuelgue
- **Escritura única (paso 2):** `p.pmgr_power_enable(102)` (aura `pmgr_set_mode_recursive`, DPTX_PHY sin padres en el ADT).
  Palabra PMGR 0x3807003c8: `0x300` → `0x3ff` (target 0xf, actual 0xf), retval 0. Script: `~/dualbootm4-tareas/t06/hdmi_paso2_encender.py`.
  Evidencia: `~/dualbootm4-logs/directo/20261215T081251Z-hdmi-encender/encender.json`. Nota: `pmgr_adt_power_enable(path)` no sirve con
  `j773g_readonly.connect()` (sin heap para la cadena); usar el id numérico.
- **Sonda completa de solo lectura (paso 3):** `-m aura.j773g_probe_hdmi --out …` → `complete=true`, 89 lecturas, 0 faltas, 0 escrituras,
  sin `Exception: SYNC` (confirma la causa de los 10 cuelgues del 14-dic: leer el PHY con su dominio apagado).
  Evidencia: `~/dualbootm4-logs/directo/20261215T081300Z-hdmi-sonda/hdmi.json`.
  - **HPD = 1** (AOP GPIO 41, reg 0x3908240a4, raw 0x74b81, activo alto): el Mac SÍ detecta el monitor HDMI enchufado.
  - **dcpext0 (ASC):** `run=true`, `idle=true`, cpu_control 0x10, cpu_status 0x6c, buzones A2I/I2A habilitados y vacíos: el coprocesador
    de pantalla externo está arrancado por iBoot y en reposo, nadie le ha hablado (no hay `fb_iova` mapeado en el DART: `fb_iovas=[]`).
  - **dptx-phy:** núcleo `0x48=0x444`, `0x10=0`, `0xa0=0`; decodificado: core_powered=false, pll_locked=false, lanes=0, rate=0,
    source_select=0 → PHY en estado de reinicio, nunca configurado (iBoot no levantó enlace). Los desplazamientos son «disposición T6050»
    (hipótesis, no confirmados para T8132).
  - DART dcpext0 stream 23 en modo translate con 3 tramos (firmware/heap de DCP); boot_args video 640×1136 depth 0x10020 base 0x103e5300000
    (framebuffer ficticio, no llega a ningún puerto).
- **Conclusión:** no hay nada que «heredar» de iBoot; para imagen hace falta el camino completo de Linux: RTKit de dcpext0 →
  endpoint dptx-port (HPD/alimentación/enlace) con el PHY programado → IOMFB (modo + intercambio de superficie). El estado se pierde al reiniciar.
- **Error mío registrado:** el encargo `hdmi-01` a Codex estuvo parado de 05:48Z a 08:10Z (`codex exec` sin `< /dev/null` se queda en
  «Reading additional input from stdin...»). Relanzado 08:11Z con `~/dualbootm4-tareas/lanzar-codex.sh` (cierra stdin).

### 2026-12-15T08:29Z — HDMI paso 4: dcpext0 ADOPTADO por RTKit WAKE y su servicio iBoot responde (`experiments/j773g_dcpext_iboot.py`)
- Plan (solo lectura, 08:29:12Z): `refusals=[]`, ranuras SID 23 libres 8..15. Evidencia `~/dualbootm4-logs/directo/20261215T082912Z-hdmi-g1-plan/`.
- `--arm` (08:29:25Z, watchdog armado): `armed=true complete=true error=null`, 256 escrituras guardadas (buzón, entradas SID 23, heap).
  Evidencia `~/dualbootm4-logs/directo/20261215T082925Z-hdmi-g1-arm/g1-arm.json`.
  - **21 endpoints**: 0x0-0x4, 0x8, 0xa, 0x20, 0x22-0x2d, 0x37. Anuncios: 0x20 `powerlog-service` y `system`; **0x23 `disp0-service`**
    (iface 1); 0x24 `dispext0:dcpav-controller-epic` y `dispext0:dcpdp-controller-epic` (×2); **0x2a `dispext0:dcpdptx-port-epic:0` y `:1`**; 0x2c sin anuncios.
  - **GET_HPD → ret 0, hpd=false, timing_count=0, color_count=0** (el GPIO físico de HPD está a 1: el firmware no lo sabe porque nadie
    conectó el puerto dptx ni le notificó el HPD).
  - GET_TIMING_MODES → 1 registro «falso» 3072×3152@60 (`01000000000c0000500c000000003c00d800fd48ffffffff`); GET_COLOR_MODES → 1 (32 bpp).
    syslog del firmware: `WARNING: no color or timing modes from the link.Faking, since we have non-null VI.`
  - **0 llamadas AP** en 0x2a/0x2c: el firmware no pidió nada al PHY (no hay intento de enlace sin `connectTo`/HPD).
- **Reinicio de cierre:** `dbm_proxy reboot` enviado 08:29:58Z (`P_REBOOT-SENT`), pero el reset real fue a las **08:31:44Z** (uptime 9994 s,
  `nvme: ANS powered off…`, `reset: NVMe closed; resetting`), justo al abrir de nuevo el puerto serie con `nop`: ~105 s de retraso, causa sin
  determinar (¿el reinicio espera a que alguien lea la consola?). Gadget de vuelta 08:31:57Z (dispositivo 107), 0 `error -71`.
- **Qué falta para imagen (hipótesis de trabajo, a contrastar con el análisis de Codex):** en la sesión adoptada, (1) alimentar el conversor
  DP→HDMI (PS190) si no lo está, (2) en `dcpdptx-port-epic:0` hacer `connectTo`/petición de pantalla + notificar HPD, (3) contestar las llamadas AP
  programando de verdad el dptx-phy (velocidad/carriles) en vez de «heredar», (4) `SET_POWER`, `SET_MODE` con un modo real del monitor y
  `SET_SURFACE` con una superficie nuestra mapeada en el DART. Todo por Python sobre el proxy, sin recompilar aura.

### 2026-12-15T08:36Z — el Mac se cae del USB 3 min después de quedar retenido tras el reinicio de cierre (-71)
- 08:31:51Z gadget 107 (residente g3cc7e); 08:33:34Z runner: «NOP + vigilancia apagada (idle=hold)»; **08:36:26Z `USB disconnect`**;
  08:36:50Z→ `new full-speed USB device` + `device descriptor read/64, error -71` (36 en 3 min, siguen a las 08:43Z). Sin ping ni servidor
  LAN: no está en macOS. Misma firma que 14-dic 18:50Z.
- No sé la causa. Datos: la caída llega ~172-178 s después del hold del runner (¿watchdog que no quedó apagado?, plazo 178 s) y ~275 s
  después del arranque; el reinicio lo pedí con `dbm_proxy reboot` (no pone a cero el contador de pánicos del PMU; `tools/reboot.py` sí lo hace).
  La firma «full-speed + -71» también encaja con el puerto del Mac en modo anfitrión (otro software arrancado) o con el Mac apagado.
- Avisado el usuario a las 08:44Z (regla del 2.º -71): mirar el monitor, asentar el cable y, si no vuelve, apagar/encender.
- **Codex hdmi-01 terminado 08:42:48Z** (rc 0; ~31 min): ANALISIS.md (48 KB), VALIDACION.md (22 KB, escalones A–J), j773g_pmgr.py, j773g_phy.py,
  hdmi_j773g.py, prueba_offline.py (30 pruebas), parche C de solo inspección. Cuota tras el encargo: 73 % de la ventana de 5 h (se renueva
  13:11Z), 69 % semanal (se renueva 19-dic 18:47Z). Los escalones A/A+/B que recomienda ya están hechos a mano (pasos 2-3 de arriba).

### 2026-12-15T08:49Z — parche mínimo de aura para el HDMI de J773g, compilado aquí (sin probar: Mac caído)
- **Hallazgo:** aura r3 ya trae el camino completo para un Mac hermano con el mismo transmisor (`display_route_hdmi()`, `dcp_init()` con
  `pmgr_adt_power_enable(dptx_phy)`, `dcp/t6050_dptx.c`, dptx-port AFKv2, HPD por GPIO del AP, iBoot SET_MODE). En J773g no entra porque
  (a) `dptx_phy_type()` no reconoce `dptx-phy,t8132` y (b) `display_init()` excluye T8132. `P_DISPLAY_CONFIGURE` no pasa por (b).
- **Parche (19 líneas, `~/dualbootm4-tareas/t06/0001-aura-j773g-hdmi-ruta.patch`, sobre 0eee4ebf):** `dptx-phy,t8132` → tipo T6050 (como el
  DTS de Linux: `apple,t8132-dptx-phy` con respaldo `apple,t6050-dptx-phy`) en `dptx_phy_type()` y `dptx_phy_inherited_source()`;
  `display_route_hdmi()` en `J773gAP` solo acepta el motor `dcpext0`; `display_start_dcp()` en T8132 se niega si no hay ruta HDMI (nunca
  arranca el DCP principal). `display_init()` NO cambia: en el arranque sigue preservando la pantalla; la prueba es por proxy.
- **Compilación:** `dbm build aura carrier` rc 0 en 45 s → `builds/deck/20261215-084755-aura/carrier/aura-j773g-windows.bin`
  (4 866 048 bytes, sha256 `e477c7d5…`, etiqueta `1.0.0b19-g0eee4ebf-dirty`). El árbol local de aura ya no es idéntico a la instantánea.
- **Incógnita:** el ADT de prueba del repositorio está filtrado y no trae `dp-switch-parent` ni `ufp-endpoints`; si la ruta no resuelve,
  la consola dirá `display: HDMI route: …`. Preparado `t06/volcar_adt.py` (volcado completo, solo lectura) como primer paso al volver el Mac.
- **Plan al volver el Mac:** volcar ADT → `chainload.py --stub … --raw` del carrier parcheado con watchdog → encender nada a mano
  (lo hace `dcp_init`) → `t06/hdmi_paso5_configurar.py` (`display_configure("1920x1080@60")` + barras de color) → reinicio.

### 2026-12-15T08:56Z — HDMI ENCENDIDO desde aura en J773g (según consola; falta la confirmación visual del usuario)
- 08:52:05Z el Mac volvió (arranque nuevo, uptime 54 s a las 08:52:59Z: alguien lo apagó/encendió; el usuario aún no contestó). Pausé el runner
  antes de su hold y apagué yo la vigilancia (`wdt-off`, «Secondary WDT disabled»). El hold anterior (08:33:34Z) SÍ había apagado los dos WDT
  (`idle-20261215-083334Z.log`: «WDT: host attached, boot watchdog off»): la caída de las 08:36:26Z no fue la vigilancia de arranque. Causa abierta.
- **ADT completo volcado** (solo lectura): 458 752 bytes, sha256 `a2c620b8…`, `~/dualbootm4-tareas/t06/j773g-adt.bin` (0600; lleva números de
  serie: no sale de este equipo). Datos reales del enrutado: `display-crossbar0` ufp-endpoints = [dispext0, dispext1, dispext2, dispext3, scodec0],
  dfp = [atc0..atc3, lpdptx, dptx]; `dcp` ufp 0, **`dcpext0` ufp 1**, `dcpext1` ufp 2; dptx-phy dfp 4, clock/power-gates [102];
  dcpext0 power-gates [42]. La lista del crossbar cuenta desde el motor principal: su «dispext1» (entrada 1) es el nodo `/arm-io/dispext0`.
  → 2.ª versión del parche: en `J773gAP` el subsistema de dcpext0 es `dispext0` (24 líneas en total, mismo fichero de parche).
- **Compilación 2:** `builds/deck/20261215-085400-aura/carrier/aura-j773g-windows.bin` sha256 `fad4b7e0…` (`1.0.0b19-g0eee4ebf-dirty`).
- **Chainload** (08:54:40Z, `tools/chainload.py --stub chainload-stub.bin --raw`, watchdog armado): «Proxy is alive again», gadget `…g0eee4…`.
- **`display_configure("1920x1080@60")` por proxy (08:55:50Z) → 1 en 7,75 s**, sin faltas. Consola:
  `HDMI route: /arm-io/dcpext0 (dispext0) -> display-crossbar0 source 1 -> /arm-io/dptx-phy`; `DISPEXT0_CPU left on under hardware control;
  keeping its power state`; `starting RTKit on /arm-io/dcpext0 (CPU started, status 0x6c)`; `HDMI 5 V before this stage: 0x1`;
  `firmware advertises endpoints 0x2a and 0x2c; starting both`; `T6050-DPTX: impedance calibration code 0x2b`; `HPD pin 0x00074b81: asserted`;
  `DPTXV2: active lane count 4`; `waited 6700 ms for display status`; **`connected:1 timing_cnt:49 color_cnt:35`** (modos del monitor hasta
  3840×2160@60 y 2560×1440@120); `timing mode: 1920x1080 60.00 Hz`; `color mode: colorimetry=1 eotf=1 encoding=1 bpp=32`; **`swapped! (swap_id=0)`**;
  `fb init: 1920x1080 (30) [s=1920] @0x103e5300000`; `fb: display logo`; `Modeset took 7555 ms`. boot_args video: 640×1136 → 1920×1080, stride 7680,
  depth 0x1e, misma base. Evidencia: `~/dualbootm4-logs/directo/20261215T085550Z-hdmi-configurar/`.
- 08:56:16Z barras de color con `fb_fill` (`t06/hdmi_barras.py`). Runner en pausa y vigilancia apagada para que la imagen se quede.
- **Lo que esto NO prueba todavía:** que el monitor muestre la imagen (lo tiene que decir el usuario), ni el traspaso a Mu/Windows con la
  sesión de DCP viva (la sesión vive en el heap de esta aura; `display_init()` sigue excluyendo T8132 en el arranque).

### 2026-12-15T09:00Z — plan local `hdmi-winpe`: WinPE r2 con el carrier r3 parcheado y `display=1920x1080@60`
- aura acepta la variable `display=<modo>` detrás del binario (`payload.c`: `display_configure(val)`), el mismo camino validado por proxy y
  sin tocar la exclusión de T8132 en `display_init()`. Imagen local: carrier `fad4b7e0…` + `display=1920x1080@60\n` →
  `local:aura-hdmi.bin` (4 866 069 bytes, sha256 `e18f8d9f…`); el runner le añade detrás `nvme.sart=`.
- Plan local (`t06/plan-local-hdmi.json`, `--check` válido): el plan del Mac + etapa `hdmi` (presupuesto 2) con el intento `hdmi-winpe` =
  secuencia de `d-seco` (perfil `profile-seco.json`, WinPE r2, sin instalar, SSD interno oculto) cambiando solo la imagen del chainload.
  Dos variables cambian a la vez respecto a `d-seco`: carrier r2 → r3 (2 commits, el código de pantalla es idéntico) y el HDMI encendido.
- Dudas abiertas que el intento contesta: si el traspaso al invitado con la sesión de DCP viva (AFKv2, `display_dcp_hands_on`) mantiene la
  imagen; si Mu (SimpleFbDxe admite profundidad 30) y la WinPE pintan en el 1080p; si la WinPE r2 completa sobre el carrier r3.

### 2026-12-15T09:01Z — CONFIRMACIÓN VISUAL del usuario: imagen por HDMI
- El usuario, tras el paso de las 08:56Z: «se vio tiras de colores tipo arcoiris hacia abajo y texto» → las 8 barras verticales de
  `t06/hdmi_barras.py` y la consola de framebuffer de aura (`fb console: max rows 63, max cols 104`). **Primera imagen de J773g por HDMI
  sin macOS**, con aura 0eee4ebf + parche de ruta (24 líneas) y `display_configure("1920x1080@60")`.
- 09:00:15Z el runner hizo su «reinicio de recuperación» antes de `hdmi-winpe` (campaña reabierta por el plan local); gadget residente
  de vuelta 09:00:48Z.

### 2026-12-15T09:05Z — `hdmi-winpe` (intento 05): WinPE COMPLETA con el HDMI encendido, pero la pantalla final queda en negro
- Usuario (foto 09:03Z): consola de aura a 1920×1080 + logo «A» de Aurora en el monitor HDMI.
- chainload con `display=1920x1080@60`: misma secuencia que por proxy (`connected:1 timing_cnt:49`, `swapped!`, `fb init: 1920x1080 (30)`,
  `Modeset took 7540 ms`); HV: «keeping the display iBoot set up (no DCP restart before the guest)».
- Mu: `SimpleFbDxe: Framebuffer parameters, Base: 0x103E5300000, Width: 1920, Height: 1080, Stride: 7680, Depth: 30`;
  `external boot display 1920x1080: EDID APP1415 …, DTD 1920x1080@60`; `BootNext=Boot00FE selects appended RAM WinPE`.
- Resultado `guest-powered-off-unqualified`, **winpe-done=OK**, ebs/controller-ready/smp-10/orden-mu OK (los demás criterios son del perfil
  seco y no aplican). El carrier r3 arranca la WinPE r2.
- **postmortem/screen.png 1920×1080 todo negro** (6 121 bytes; los de 640×1136 de las 05:2xZ traían el resumen de la WinPE, ~21 KB).
  Hipótesis: con profundidad 30 Mu publica el GOP como `PixelBitMask` X2R10G10B10 y bootmgr/BasicDisplay no pintan en él.
- **Cambio 3 del parche:** en T8132 la superficie del DCP es `FMT_BGRA` y la profundidad 32 (como T8152/T8103) en las dos ramas de
  `display.c` → Mu publicará `PixelBlueGreenRedReserved8BitPerColor`. Carrier `builds/deck/20261215-090621-aura` sha256 `057cbe48…`;
  imagen `local:aura-hdmi-bgra.bin` sha256 `39550922…`; plan local con etapa/intento `hdmi-bgra` instalado 09:10Z.

### 2026-12-15T09:12Z — `hdmi-bgra` (intento 06): **WINDOWS (WinPE) DIBUJA POR HDMI A 1920×1080**
- Con la superficie BGRA de 8 bits: `postmortem/screen.png` 1920×1080 profundidad 32 (34 270 bytes) = escritorio de la WinPE (fondo morado),
  ventana «Administrador: AURORA_J773G_WINPE» con el resumen (run-027: xhci_started=3, usb_device_started=8, keyboard_class_lines=2,
  esp_id=<UUID-J773GESP>, install=not-armed, persisted=1, `STEP esp-dismount rc=0`), marca «Modo de prueba / Build 26100.ge_release.240331-1435».
- winpe-done=OK, ebs/controller-ready/smp-10/orden-mu OK; `guest-powered-off-unqualified` en ~3,5 min; Mac reiniciado y retenido (09:12:24Z).
- Confirma la hipótesis: con 10:10:10 (PixelBitMask) Windows no pinta; con BGRA 8 bits sí. Parche completo (3 ficheros, 29+/6−):
  `~/dualbootm4-tareas/t06/0001-aura-j773g-hdmi-ruta.patch`; carrier `057cbe48…`.

### 2026-12-15T09:25Z — siguiente objetivo de la Tarea 06: túnel Thunderbolt/PCIe hacia el Corsair (hito M1)
- Encargo del Mac `encargos/usb4-m1.txt` adaptado al portátil: `~/dualbootm4-tareas/codex/encargo-usb4-m1.txt` (Codex escribe solo en
  `codex/usb4-m1/`; lee aura/mu/Glass del árbol r3, el Linux de referencia y un ADT filtrado).
- `~/src/aurora-linux` ampliado (sparse): drivers/thunderbolt, drivers/pci/controller (pcie-apple*.c), drivers/usb/typec/tipd, drivers/iommu,
  drivers/usb/dwc3.
- ADT filtrado para Codex: `codex/datos-usb4-adt.json` (162 KB; nodos acio0, dart-acio0, apciec0, atc-phy0, atc0-*, usb-drd0, dart-usb0,
  i2c0, aop-gpio, smc-gpio y pmgr devices/ps-regs; sin propiedades que contengan serial/uuid/mac/ecid/nonce/seed). El ADT completo NO sale.
- pytest 9.2 instalado aparte en `~/dualbootm4-tareas/pytest-lib` (PYTHONPATH con el Python del kit; el venv del kit no se toca).
- Cuota Codex: 73 % de la ventana de 5 h (se renueva 13:11Z) → lanzamiento programado a las 13:15Z (`lanzar-codex-hora.sh usb4-m1`).

### 2026-12-15T09:18Z — sonda USB4 r3 (solo lectura, a mano, watchdog armado): el trasero 1 está en frío
- `-m aura.j773g_probe_usb4 --pmgr-only` y completa: 0 faltas, sin cuelgue. Evidencia `~/dualbootm4-logs/directo/20261215T0918{26,31}Z-usb4-*`.
- PMGR: ATC0_COMMON (92) 0x23ff activo; ATC0_USB_AON (206) y ATC0_USB (208) 0x3ff activos; **ATC0_CIO (98), ATC0_CIO_PCIE (99), ATC0_CIO_USB (113),
  ATC0_PCIE (97) apagados (0x300)**. PHY ATC0 «cold»: power_ctrl 0x4, power_stat 0, misc 0, lane_mode 0, crossbar 0. acio/apciec0 saltados.
  hpm0 (ACE3) no legible: la sonda no tiene camino SPMI.
- Consecuencia: iBoot no negocia USB4 en el trasero 1 → el túnel exige arranque en frío de CIO/ACIO/apciec0 y órdenes al ACE3 por SPMI.
  Añadido como dato al encargo `usb4-m1` (Codex, 13:15Z); copia del JSON en `codex/datos-usb4-sonda-20261215.json`.

### 2026-12-15T09:25Z — causa de las caídas USB sin motivo: el cable
- El usuario: el cable USB-C del portátil al Mac está cortado y hace falso contacto. Cierra la duda de 08:36Z (y de 14-dic 18:50Z): no es aura
  ni el runner. Mientras siga ese cable, cualquier sesión larga puede perder el enlace; el watchdog y el «reinicio de recuperación» lo cubren.

### 2026-12-15T09:27Z — alcance de la confirmación visual
- El usuario vio en el monitor: barras de prueba + consola de aura (proxy), consola de aura con logo «A» (intento 05) y los bloques de progreso de
  Mu (PanelCheckpointLib: 2 filas blanco→rojo) en el intento 06; se fue antes de que la WinPE dibujara. La pantalla de la WinPE consta en la
  captura del MISMO búfer que barre el DCP (base 0x103e5300000, sin cambio de superficie tras Mu): muy probable que se viera, no confirmado a ojo.

## 15-dic ~11:17Z · Tarea 06 · Thunderbolt/USB4 trasero 1: el coprocesador ACIO arranca (etapas pmgr + phy + acio)
Lo hice yo (sin Codex: OpenCode y Gemini no están en el portátil). Scripts en ~/dualbootm4-tareas/t06/usb4/.
- p1 (10:59Z): pmgr_power_enable de ATC0_CIO/CIO_PCIE/CIO_USB → 0x3ff. Leer rc+0x0c ANTES del reconfig da
  «Exception: SYNC» y cuelga el proxy (lo reinició el watchdog). Regla: ni rc ni MxWrap antes del reconfig.
- p2 (11:03Z): reconfig de CIO (pmgr_cio 0x380780000+0x8, BIT(0)/BUSY BIT(16), variante t6000 de Linux; Linux dice
  «the t8132 layout has not been decoded») → completa en 1,6-1,9 ms, MxWrap cpu+0x28 = 0x10 (RUN). PERO sin el PHY
  en CIO el firmware se para a los ~86 µs (sramlog con 5 eventos), no hay HELLO, el buzón no se atiende y luego el
  registro queda en 0x10001 (REQ|BUSY).
- Diagnóstico: SRAM DATA 0x401080000 (iova 0x10000000, 128 KB) solo admite accesos de 32 bits (readmem 64/128 bits =
  SError y reinicio; memcpy32 a DRAM sí). TEXT 0x401000000 mide 0x2c000 (segment-ranges: phys, iova, iova,
  flags<<32|tamaño; leer en +0x40000 = SError). Firmware enlazado en 0x180000 con «slide»; cpu+0x64 no es el PC.
  AppleCIOFirmware-480~10483 (2026-10-07) t8132. La imagen se queda en el portátil (0600).
- p3 (11:17Z) = la corrección: PHY ATC0 en CIO como Linux atc.c (BSD-2) para T8132 — PHY frío (CTRL 0x4) →
  USB2 on, MISC RESET_N, SLEEP_SMALL/BIG con ack, sin CLAMP, APB_RESET_N (CTRL 0xb, STAT 0x3) → tunables cio-*
  (229 escrituras; máscaras/valores verificados contra el ADT real salvo 3 fusiones) → LANE_MODE 0, CROSSBAR 0 (sin
  swap) → PHY_RESET_N (CTRL 0x1b). Después: dominios, reconfig 1,9 ms, **HELLO v11..12 → v12, EPMAP 0,1,2,0x20,
  crashlog 0x1000b040 y syslog 0x1000f044 en SRAM, IOP 0x20, AP 0x20**, LSTX (rc+0x0c=0x2, pin AOP 17 → PERIPH 1)
  y syslog «[main.c:60] #ACIO FW IS READY#» + rc+0xa8 = 0x1000000 (estado 1) en 12 ms.
- Salidas: /home/deck/dualbootm4-logs/directo/20261215T111707Z-usb4-p3
- Siguiente: NHI anillo 0 (DART de acio0 + descriptores) → leer el router del host por config space (hito M1).

## 15-dic 11:20Z · Tarea 06 · **HITO M1: el router del host responde por el anillo 0 del NHI** (trasero 1, acio0)
Script ~/dualbootm4-tareas/t06/usb4/usb4_p4_m1.py, en la misma sesión que el paso 3 (ACIO listo, rc+0xa8 0x1000000).
- NHI 0x401f00000, HOP_COUNT = 12 (como Linux). DART dart-acio0 (t8110, 0x401a80000): iBoot/firmware dejaron
  TCR=1 y TTBR válidos en SID 0 (0x33fe04d8) y 16 (0x7d7f860), ENABLE_STREAMS 0, PROTECT 0 (0x20c = 0xd4).
  Puse tablas propias (aura DART8110) para SID 0 (TX anillo 0, mapper-acio0-tx-0) y SID 16 (RX, mapper-acio0-rx-0),
  IOVA 0x80000000 → 32 KB de DRAM del heap del proxy.
- Anillos: TX +0x10000 (desc 0x80000000, 8 entradas, créditos 2, ENABLE|RAW), RX +0x80000 (marco 0x100, 8,
  sof/eof 0xffffffff también en pdf+0), 7 búferes posteados.
- Lectura ROUTER_CS_0..4 de la ruta 0 (espacio SWITCH): TX completado (desc 0xe11010), RX PDF=1, 36 bytes,
  CRC32C OK: [0x80000000, 0x0, 0x438a000, **0x200e05ac**, 0x1c71b, 0, 0, 0x2000000a]. Vendor 0x05AC (Apple),
  device 0x200E (el ADT dice vid-did 0x200805ac). CS_5..7: [0, 0x1000000, 0], CRC OK.
- Salidas: /home/deck/dualbootm4-logs/directo/20261215T112034Z-usb4-p4
- Siguiente (M2): desbloquear el adaptador de lane, escribir el «cable word» (VSE de Apple, palabra 1), esperar el
  enlace en LANE_ADP_CS_1 y leer el router de la caja (vendor 0x174C). Hace falta la orientación del cable (ACE3).

## 15-dic 11:37Z · Tarea 06 · **HITO M2: enlace USB4 con la caja Raycue y lectura de su router** (trasero 1)
Scripts: usb4_p5_ace.py (ACE3 por SPMI, solo lectura) → usb4_p3_phy_cio.py --swap → usb4_p6_m2.py. Salida: /home/deck/dualbootm4-logs/directo/20261215T113629Z-usb4-p6
- ACE3 hpm0 (nub-spmi-a0, esclavo 0xc, acio-parent = acio0) leído por SPMI con el protocolo de selección del SN201202x:
  MODE 'APP ', STATUS 0x108280ff (enchufado, **al revés**, fuente, host), DATA_STATUS 0x96800013 (conexión, al revés,
  USB2, **USB4**), USB4_STATUS EUDO 0x2667e000 = USB4, cable USB4 Gen3 pasivo 5 A, PCIe/DP/TBT, host presente.
  iBoot ya deja el ACE3 en USB4 con la caja; solo faltaba el lado del SoC. Ninguna orden 4CC enviada.
- Por el conector al revés, el PHY va con crossbar = 1 (Linux t8132: «CIO swaps in the crossbar alone», sin MISC_SWAP):
  tras el paso 3 --swap, crossbar 0x21. ACIO listo otra vez en 13 ms.
- Router del host: CS_1 0x1c71b (first_cap 0x1b, puerto de subida 7, max_port 7), CS_4 0x2000000a (USB4 1.0).
  Capacidades: TMU 0x1b, VSE Apple (vsec 0) en **0x35** (longitud 0xca), VSE 1..5 en 0xff/0x130/0x172/0x176/0x1c0.
  Puertos: 1-2 carril (tipo 1), 3 PCIe bajada (0x100101), 4 USB3 bajada (0x200101), 5-6 DP IN (0xe0101), 7 NHI.
- **El router no contesta al espacio de puertos hasta que se enumera** (ROUTER_CS_1..4 con CS_3 bit31 V; CS_4 cmuv 0x10).
  Sin respuesta ni error: el primer intento perdió 8 lecturas así. Mismo orden que Linux (configurar y luego leer puertos).
- ADP_CS_4 de los carriles 1 y 2 = 0x0b300000 (LCK ya en 0). Palabra de cable **0x13** (PRESENT|REVERSE|20 Gb/s) en VSE+1:
  syslog del M3: «Lane init parmas = 0x00000013», fases 1-3, «Connected», «RT Broadcast LOCAL: gen=2, rs_fec=1, usb4=1»,
  «Gen2/3 lane=0 entered CL0!», «lane=1 error=84» y luego «lane=1 entered CL0!». LANE_ADP_CS_1: 0x5c00001c (estado 7)
  → 0x4404001c (1, entrenando) → **0x4814001c (2 = CL0, velocidad Gen3)** en 1,7 s. Carril 2 también en CL0.
- Eventos de enchufe (PDF 5) del host para los puertos 1 y 2, confirmados con PDF 3 error 7 pg 2 (se repiten unas 8 veces
  antes de callarse: la confirmación es lenta por el proxy o hay que revisarla).
- **Router de la caja (route 0x1): CS_0 0x2463174c → vendor 0x174C (ASMedia), device 0x2463**; CS_1 0x101c0, CS_4 0x2000000a,
  CS_7 0x174c550a.
- Nota: el reinicio con dbm_proxy (11:27:07) no surtió efecto hasta las 11:34:24, justo cuando abrí una conexión nueva.
- Siguiente (M3): enumerar el router de la caja (CS_1..4 route 1), usb4_switch_setup (CS_5 PTO, esperar CS_6 RR), CV,
  túnel PCIe: rutas de hop entre puerto 3 del host (PCIe bajada) y el PCIe de subida de la caja, después apciec0/ECAM.

## 15-dic 11:45Z · Tarea 06 · M3a (túnel PCIe, lado USB4): la caja se enumera y las rutas se escriben; luego el enlace cae
Script usb4_p7_tunel.py (idempotente sobre M2). Salidas …/directo/20261215T1139*-usb4-p7, …T1141*-usb4-p7, …-usb4-p7r.
- Host: puertos 1-2 carril (caps TMU 0x9, PHY 0x11, USB4 0x14 solo en 1, VSE 0x28), 3 PCIe bajada (ADAP 0x9), 4 USB3 bajada,
  5-6 DP IN, 7 NHI. Caja (route 0x1, up 1, max_port 4): 1-2 carril (TMU 0x40, PHY 0x80, USB4 0xc0), **3 PCIe subida**
  (0x100102, ADAP 0x9), 4 inactivo (tipo 0). Sin USB3 en la caja.
- Enumerar la caja (CS_1 depth 1, route 1, CS_3 V, CS_4 cmuv 0x10): CS_6 0x3000000 (RR y CR ya en 1, HCI 0, TNS 0);
  CS_5 PTO y luego CV → CS_5 0x81000000. PORT_CS_19 PC: host 1 0x6→0xe, caja 1 0x40006→0x4000e.
- Rutas PCIe hop 8 (4 entradas) escritas y releídas: host 3→1 [0x80000808, 0x27ff301], caja 1→3 [0x80201808, 0x17ff301],
  caja 3→1 [0x80000808, 0x27ff301], host 1→3 [0x80201808, 0x17ff301] (al releer, bit 28 «pending» = 1).
  El M3 lo registra: «TX path: src port=13, null port=0, hopid=8» / «RX path: null port=0, queue=1, target port=13, hopid=8».
- La capacidad ADAP de los adaptadores PCIe mide 1 palabra: leer 2 da error 2 (INVALID_CONFIG_SPACE).
- **Después (sin PE en los adaptadores y sin el PCIe-C del host iniciado) el enlace cae**: syslog «Gen2/3 link error lane=0/1
  error=83», luego «error=84»; eventos de desenchufe de los puertos 1 y 2; LANE_ADP_CS_1 0x5c14001c (estado 7).
  Palabra de cable 0 → 0x13 no reentrena (8 s sin cambios ni syslog). Causa sin aislar: candidatas = el PCIe subida de la caja
  intenta entrenar contra un PCIe-C del host apagado, o falta TMU/CLx tras CV. Linux arranca el PCIe-C en frío ANTES del M3
  (apple.c:2021-2050) y tras activar los adaptadores pulsa el puente Intr2AXI.
- Siguiente: reiniciar; PCIe-C en frío antes del paso 2; luego M2 + túnel + PE + Intr2AXI + LTSSM en una sola ejecución.

## 15-dic 11:50Z · Tarea 06 · La caída del enlace no la causan las rutas: la caja abandona USB4 y vuelve a USB3
- El reinicio de dbm_proxy se aplica al abrir la siguiente conexión con el proxy (11:43:41 orden, 11:44:31 conexión, 11:44:34 fuera).
- Secuencia limpia: p3 --swap (crossbar 0x21, ACIO listo en 13 ms) → p6 (CL0 en 1,7 s, caja 174c:2463) → p7 --sin-rutas
  (enumerar caja + PTO + PORT_CS_19 PC + CV, SIN rutas ni PE): en <10 s eventos de desenchufe, syslog «Gen2/3 link error
  error=83/84» y **«[lane_init.c:1044] SBX disconnected!»**; carriles 0x5c14001c (estado 7).
- ACE3 después (SPMI, solo lectura): DATA_STATUS **0x80000073** (conexión, al revés, USB2, **USB3**; sin USB4), USB4_STATUS 05 00…
  (EUDO 0). Antes 0x96800013 (USB4). Es decir, la caja (ASM2464) deja USB4 y negocia USB 3 por su cuenta.
- Sin enumerar, el enlace aguantó >2 min (11:37→11:39). Hipótesis: tras quedar configurada por un CM, la caja espera un túnel
  PCIe operativo en pocos segundos y si no, vuelve a USB3. Consecuencia: enumerar → rutas → PE → PCIe-C del host listo y
  enlace PCIe deben ir seguidos en una sola ejecución, con el PCIe-C preparado antes.
- **Vía alternativa**: en modo USB3 la caja debería ofrecer su puente NVMe por SuperSpeed en usb-drd0 (DWC3 + PHY ATC0 en
  USB3). Hasta ahora solo se veía USB2 porque iBoot deja el ACE3 en USB4. Pendiente de valorar para Windows (driver USB3).

## 15-dic 11:54Z · Tarea 06 · **HITO M3: túnel PCIe por USB4 funcionando; el NVMe del Corsair aparece en el bus PCIe** (trasero 1)
Cadena: reinicio → usb4_p3_phy_cio.py --swap → usb4_p2_arrancar.py (ahora con ATC0_USB_AON + ATC0_PCIE encendidos y pulso de
reset de ATC0_PCIE antes del M3; tunable pcie-adapter 0x401e44000+0x1008 <6,6> tras FW ready) → usb4_p8_pcie.py. Salida: /home/deck/dualbootm4-logs/directo/20261215T115316Z-usb4-p8
- Corrección (agente que leyó pcie-apple.c): el arranque en frío del PCIe-C NO va antes del M3; antes solo dominios + reset de
  ATC0_PCIE. Va después de activar PE en los dos adaptadores: pulso Intr2AXI (apciec0 reg[7]+0x80 = 1, sin releer), tunables
  debug/fabric (35, = ADT atc-apcie-fabric-tunables), tabla de reset del puerto (Linux T8132), RID2SID/MSIMAP a 0, 0x140|1,
  PERST_OFF/APPCLK_EN, CGDIS=0, oe-fabric (apciec0-piodma reg[3]), rc tunables sobre la config del puerto raíz,
  0x4020=3, esperar 0x804 bit0 y 0x208 bit2=0; probe (MSIMAP 0x60+, 0x124=1); TUNCTRL 0x1088=0, 0x108c bit0=0; LTSSM 0x80=1.
- Tiempos: enumerar caja → rutas → PE en 0,43 s; PCIe-C frío 1,36 s (READY 0x804=0x3, 0x208=0xa9000200); **enlace PCIe al
  primer intento**: 0x100=0x1000 (IRQ link-up), 0x208=0x99000001, en 1,44 s. ADP_PCIE_CS_0: caja 0x800a0400 → 0x8c010400,
  host 0x800a040a → 0x8c01040a (LA bit16 = 1).
- ECAM 0x1c50000000: 00:00.0 106b:1017 (puerto raíz, clase 0x0604) → **01:00.0 1b21:2463** (ASMedia, puerto de subida de switch)
  → **02:00.0 1b21:2463** (bajada) → **03:00.0 1987:5018 clase 0x010802 = NVMe** (Phison, el SSD Corsair).
- La caja no vuelve a USB3: el enlace USB4 se mantiene en CL0 durante los 20 s vigilados con el túnel PCIe activo.
- Siguiente (M4): BARs + DART (bypass solo para el SID del NVMe) + Identify y lectura de LBA 0/1, solo lectura.

## 15-dic 12:00Z · Tarea 06 · **HITO M4: el NVMe del Corsair se lee por el túnel Thunderbolt** (solo lectura)
Script usb4_p9_nvme.py, en la sesión del paso 8. Salida: /home/deck/dualbootm4-logs/directo/20261215T115734Z-usb4-p9 (número de serie borrado de los registros).
- Puentes 00:00.0/01:00.0/02:00.0: ventana de memoria 0x00100000-0x001fffff + MEM|BM; BAR0 del NVMe 64 bits de 16 KB en PCI
  0x00100000 = CPU 0xa00100000. CAP 0x203c013fff (MQES 16383, DSTRD 0, TO 30 s), VS 1.4.
- DART dart-apciec0 (0x404000000): tunables + TCR/TTBR 0..63 a 0 + ERROR_MASK 0; RID2SID port0+0x828 = 0x80010300 (RID 03:00.0
  → SID 1). **El bypass no sirve**: TCR 0x6 se queda en 0x2 (BYPASS_DAPF no se fija) y, con DRAM en 0x100_xxxx_xxxx, el NVMe
  escribe bien los CQE pero LEE basura de la SQ (CID aleatorios en los CQE, datos de Identify a cero). **Con traducción**
  (TCR 1, tablas de aura DART8110 de 3 niveles, IOVA 0x80000000 → 128 KB de DRAM) todo funciona. Hace falta además limpiar la
  caché tras poner los búferes a cero (dc_cvac) antes del DMA.
- Identify: VID 0x1987, **modelo «Corsair MP600 PRO LPX», firmware EIFM31.7**, MDTS 9, NN 1. Namespace 1: 3907029168 bloques
  de 512 B = **2000,4 GB**. Colas de E/S creadas (QID 1, 16 entradas).
- Lectura LBA 0-1: MBR protector (55aa, tipo 0xee) y cabecera «EFI PART» (128 entradas de 128 B desde LBA 2). Particiones:
  0 ESP **<UUID-ESP-CORSAIR>** (LBA 2048-2099199, «EFI system partition»), 1 MSR 448e55f5-…
  (2099200-2131967), 2 «Basic data partition» <UUID-WINDOWS-DATOS> (2131968-3907028991).
- Órdenes NVMe enviadas: solo Identify, Create I/O CQ/SQ y Read. Ninguna escritura al disco.
- Cadena completa reproducible desde frío: reinicio → p3 --swap (→ p2) → p8 → p9, unos 2 min.

## 15-dic 12:10Z · Tarea 06 · M4 reproducible desde frío y DART del PCIe-C en identidad
- Repetición desde frío (reinicio 12:00:14 → p3 --swap 12:00:28 → p8 12:00:33 → p9 12:00:47): enlace USB4 al primer intento
  (1,69 s), túnel en 0,45 s, PCIe arriba, NVMe leído. Unos 40 s en total. El túnel anterior seguía vivo a los 7 min sin atender el M3.
- usb4_p9_nvme.py --identidad: TCR SID 1 = 0x9 (TRANSLATE_ENABLE|FOUR_LEVELS), tablas de 4 niveles de aura DART8110 con
  IOVA = PA (0x100_1810_xxxx): Identify, Namespace y LBA 0 correctos. Es decir, las direcciones altas valen; solo falla el
  bypass (TCR 0x6 → 0x2). Para M6, Mu puede usar un mapa de identidad en el DART de apciec0 (IoMmu sin remapeo).
- M5 (C en aura) encargado a Codex: ~/dualbootm4-tareas/codex/encargo-usb4-m5.txt (lanzamiento programado 13:13Z al reiniciarse su cupo).

## 15-dic 12:45Z · Tarea 06 · Preparando M6 (Mu arranca del Corsair por el túnel)
- usb4_p9_nvme.py --entrega 0x10210000000: identidad del DART de apciec0 sobre TODA la DRAM (0x100_0000_0000 + 16 GB; 8 MB de
  tablas de 4 niveles escritas por el proxy en 0,45 s), Identify + LBA 0 + GPT correctos con ella, NVMe devuelto con CC.EN = 0 y
  registro de 48 B para /chosen/aura,usb4-nvme-j773g-v1. El BAR (0xa00100000) cae dentro de los ranges de /arm-io: el HV de aura
  ya lo mapea al invitado como HW.
- Mu (árbol de compilación del portátil, sin commits): driver nuevo AppleSiliconPkg/Drivers/J773gUsb4NvmeDxe (lee el registro,
  mapea el BAR en el GCD, comprueba CAP/VS y registra un NonDiscoverable NVMe coherente) + NvmExpressDxe en MacMini2024.dsc/.fdf
  (interruptor NTASI_ENABLE_USB4_NVME). Sin registro no hace nada.
- Host de compilación: submódulos de Mu bajados de GitHub (superficiales); arreglos en buildhost/deck/build/mu-build-linux.sh
  (`env -u LINKER` para las BaseTools nativas; CLANG_HOST_BIN al make del contenedor). Copias *.antes-* al lado.
- Lanzamiento: t06/usb4/usb4_m6.sh (reinicio → ANS+SART → chainload del portador HDMI BGRA → ANS → p3 --swap/p8/p9 --entrega →
  usb4_m6_lanzar.py = dbm_launch con vigilancia + registro en /chosen) con perfil-m6.json (typec usb2:drd3 para no tocar usb-drd0,
  reserva usb4-dart-identity, winboot windows-esp=<UUID-ESP-CORSAIR>).

## 15-dic 13:15Z · Tarea 06 · M6, intentos 1 y 2 (usb4_m6.sh): Mu ve el NVMe pero aún no lo arranca
- Cadena completa en ~70 s sin fallos (reinicio 12:52:23 → portador HDMI BGRA 12:53:00 → túnel + entrega 12:53:21 → Mu).
  Intento 2 igual (13:07:46 → 13:08:39). El túnel aguanta el chainload del portador y todo el arranque de Mu y de la WinPE.
- Mu (FD del portátil 2056713… y 6e46277…): «J773g USB4 NVMe: 03:00.0 BAR 0xA00100000/0x4000 CAP 000000203C013FFF VS 00010400
  CC 00000000 DART 0x404000000 SID 1 identity: Success». El invitado lee el BAR del NVMe a través del HV (ranges de /arm-io).
- Intento 1: nadie conecta el dispositivo (la BDS de J773g no hace ConnectAll; winboot solo conecta los xHCI) → 0 file systems →
  WinPE de respaldo (completó: guest-powered-off-unqualified). Arreglo: ConnectController recursivo en EndOfDxe.
- Intento 2: «connect at EndOfDxe: Success», pero NvmExpressDriverBindingStart sale enseguida: NonDiscoverablePciDeviceDxe emula
  VendorId 0xFFFF y el MU_CHANGE de NvmeControllerInit() lo toma por «controlador desaparecido» (EFI_DEVICE_ERROR sin mensaje;
  el «end with Success» es el estado de la limpieza). Arreglo: VID/DID real leído de la ECAM y escrito en el espacio de
  configuración emulado desde un aviso de PciIo a TPL_NOTIFY (antes del Start de NvmExpressDxe). WinPE de respaldo otra vez OK.

## 15-dic 13:28Z · Tarea 06 · **HITO M6: Mu arranca el bootmgfw del Corsair por el túnel USB4/PCIe** (intento 3)
Salida: /home/deck/dualbootm4-logs/directo/20261215T132401Z-usb4-m6 (usb4_m6.sh + perfil-m6.json; Mu del portátil e50bb404…, AppleSiliconPkg/Drivers/J773gUsb4NvmeDxe).
- 13:24:01 reinicio → 13:24:38 portador HDMI BGRA → 13:25:07 túnel + entrega (identidad del DART, registro en /chosen) → Mu.
- Mu: «emulated config VID/DID 1987:5018» → NvmExpressDxe arranca el controlador (BlockIo de 2 TB, lecturas NvmeRead OK) →
  «J773g winboot: Windows ESP found after 0 ms (1 polls; 1 matching file systems…)» → «booting bootmgfw.efi (3120648 bytes) from
  the Windows ESP: not USB, block size 512…, Glass tag present» → ANS0 retirado (internal-ssd=hidden).
- bootmgfw y winload leen del Corsair por NVMe/USB4; «Mu ExitBootServices observed», ntoskrnl en 0xfffff80196800000, «Windows
  controller ready (AIC2)», 10 núcleos. Después todos ociosos en el mismo pc (esperando dispositivos): falta M7 (ACPI PCI1 para
  apciec0 + MCFG segmento 1 + interrupciones/MSI, para que stornvme encuentre el disco de arranque).
- Escrituras al Corsair: ninguna por Mu (FAT de solo lectura); las que haga Windows en este arranque son suyas (disco autorizado).

## 15-dic 13:32Z · Tarea 06 · M6 acaba en bugcheck 0x7B (esperado) · ECAM de apciec0 tolera lo ausente
- Intento 3 de M6: 273 s «guest bugcheck 0x7b (ffff8a046a808920, ffffffffc0000034, 0, 1)» → SYSTEM_RESET. INACCESSIBLE_BOOT_DEVICE:
  Windows no tiene en ACPI ningún PCI donde esté el Corsair. Siguiente: M7 (encargo codex/encargo-usb4-m7.txt).
- usb4_p11_ecam.py (cadena desde frío 13:31Z): lecturas de config a BDF inexistentes (funciones 1-7, dev 1/31 de cada bus,
  buses 4 y 0x80) devuelven 0xffffffff en ~1,3 ms, sin SError. A diferencia de apcie (PCI0), el ECAM del PCIe-C no necesita
  filtro del HV para enumerar.
- Datos ADT para la SSDT de M7: bus-range 0..0x80; ventanas 64-bit pref PCI=CPU 0x800000000 (8 GB), 32-bit PCI 0x00100000 →
  CPU 0xa00100000 (0x3ff00000), 32-bit pref PCI 0x40000000 → CPU 0xa40000000 (1 GB); MSI: msi-vector-offset 1506, 512
  vectores, msi-address 0xfffff000; pcic0-bridge msi-vector-base 96 (32 vectores).

## 15-dic 13:58Z · Tarea 06 · **HITO M5: el túnel USB4 → PCIe → NVMe en C dentro de aura funciona en el Mac a la primera**
Parche de Codex: /home/deck/dualbootm4-tareas/codex/usb4-m5/0001-aura-j773g-usb4-tunnel.patch (src/j773g_usb4.c, orden de proxy
0xc93 P_HV_WINDOWS_J773G_USB4, opción standalone usb4=rear1, productor U4NV; 85 pruebas de host). Binario: usb4-m5/aura-proxy.bin
(sha 094547e9…), cargado por chainload sobre el residente (usb4_m5_c.sh + usb4_m5_etapas.py, una etapa por llamada).
- 13:58Z, desde frío: pmgr 6,8 ms · ace3 3,9 ms (DATA_STATUS 96800013, EUDO 2667e000, cable 0x13) · phy 6,5 ms · acio 1,00 s ·
  nhi 0,5 ms · host 1,0 ms · link 1,70 s · túnel+pciec 16,7 ms · ecam 1,01 s (00:00.0 106b:1017 → 01/02 1b21:2463 → 03:00.0
  1987:5018 clase 010802) · nvme-check 9,5 ms («Identify OK, LBA1 EFI PART, RID=0300 SID=1 TCR=9 CC.EN=0»). Total ≈ 3,8 s
  (la cadena Python tardaba ~40 s).
- Registro U4NV idéntico byte a byte al de Python (55344e56…ddb0c3f3, CRC OK). Después: ECAM 03:00.0 = 0x50181987, port0+0x208
  = 0x99000001 (enlace arriba).
- Incidente previo (13:54Z, mío): ruta del binario equivocada → se cargó por chainload una imagen de 443 bytes (solo sart.var); el
  Mac se colgó y el watchdog (178 s) lo devolvió al residente a las 13:57Z. Guiones endurecidos (sha y tamaño mínimo del portador).

## 15-dic 14:04Z · Tarea 06 · M6 repetido con el túnel en C (TUNEL=c usb4_m6.sh): igual resultado, la mitad de tiempo
- 14:00:09 reinicio → 14:00:39 proxy de Codex (chainload) → 14:00:45 túnel C + U4NV (10 etapas OK) → Mu → «booting bootmgfw.efi
  … not USB» → ExitBootServices a 178 s de consola → bugcheck 0x7B (ffff900005e08920, c0000034, 0, 1) a 210 s → SYSTEM_RESET.
  De reinicio a Mu: 36 s (con Python, 70 s).
- Riesgo pendiente para M7 (señalado por Codex y confirmado en aura/windows.py): `reserved_memory` del perfil solo protege del
  montón del proxy; Mu y Windows ven libres los 16 MiB de las tablas del DART en 0x10210000000. Sin DMA de Windows aún (sin
  stornvme) no hay daño, pero M7 necesita la reserva visible para el invitado (prioridad 0 del encargo de Codex).

## 15-dic 14:20Z · Tarea 06 · M7 en curso (hecho por Claude: Codex sin cupo; Gemini/OpenCode no instalados)
- Mu (FD db4ac5cf…, perfil-m7.json): J773gUsb4NvmeDxe lee el TTBR del DART (SID 1) y reserva [0x10210000000, +16 MiB) como
  EfiReservedMemoryType («reserved for the OS: Success»). AuraJ773gPciPublisher publica \_SB.PCI1 (SSDT J773GU4P: PNP0A08,
  _SEG 1, _BBN 0, _CCA 1, _CBA 0x1c50000000, buses 0..0x7f, ventana PCI 0x100000 → CPU 0xa00100000 / 0x3ff00000, _DSM 0→0x21 y
  5→0) y la MCFG (segmento 1; segmento 0 también si hay PCI0) solo si U4NV, ADT apciec0 y la reserva cuadran. AML comprobado con
  iasl (0 errores/avisos). Mu: «PCI1+MCFG Success».
- MSI: Linux (pcie-apple, t8132-pciec msimap_by_vector) → dato d entra por MSIMAP[d] y va a AIC 1506+destino. Paso nuevo
  usb4_p12_msi.py pone MSIMAP[0..0x5f] = EN|i (el C ya deja 0x60..0x7f) para usar el banco que AicHal registra [1506,1602).
- Resultado 14:16Z: sigue 0x7B (c0000034), pero 64 s tras ExitBootServices (antes 32 s). Forense por proxy tras el reset
  (el HV vuelve al proxy sin reiniciar): NVMe en D3hot (PMCSR 0xb, No_Soft_Reset), Command 0x400, MSI-X apagada = stornvme
  arrancó, falló y PnP lo retiró. En D0: CC 0x464001 (EN, SHN normal), CSTS 0x9, colas admin en DRAM 0x1006102b000/…f000,
  SQ tail 7 / CQ head 5, MSI-X 0..10 = (0xfffff000, dato 0xa..0) → AIC 1506..1516. DART sin errores. Hipótesis: init por
  sondeo OK y la primera E/S espera una interrupción que no llega (timeout ~30 s).
- Detección de MSI desde el proxy: EVENT del AIC3 no da nada ni con SW_SET (falta configuración por CPU): no concluyente.
  Siguiente: proxy C con contador de eventos HW del banco MSI en el gancho EVENT del HV («HV: status msi pool events»).

## 15-dic 15:15Z · Tarea 06 · M7 CONSEGUIDO: Windows arranca desde el Corsair por el túnel Thunderbolt (stornvme en PCI1)
- Causa del 0x7B: las MSI del NVMe no llegaban al AIC. Diagnóstico:
  1) contador en el HV (gancho EVENT, que sigue activo con Windows nativo): 0 eventos HW en 1506..1633 en todos los intentos;
  2) usb4_p17_msi_ram.py: MSI-X vector 0 apuntando a RAM → el dato aparece (el NVMe sí genera la MSI y el DMA por
     SID 1 funciona); al doorbell 0xfffff000 → sin error en INTSTAT del puerto;
  3) DART dart-apciec0 (versión 2.2, params[2]=0x2a2a0202): EXCEPTION(7) bit 31 = el stream 255 falla. El puerto emite
     sus propias escrituras (MSI convertida en escritura al AIC, dirección 0x38120400c) en los streams reservados 253/255,
     que estaban con TCR 0x1 y TTBR basura (no habilitados). Linux: apple,bypass-sids = <253 255> (t8132-usb4.dtsi),
     TCR = BYPASS_DAPF|BYPASS_DART y ENABLE_STREAMS; el 254 es del firmware y no se toca.
- Arreglo: t06/usb4/dart_msi_bypass.py (TCR(253)=TCR(255)=0x6, ENABLE_STREAMS[7] |= bit 29/31, flush TLB, ack de la
  excepción), llamado desde usb4_p12_msi.py antes de lanzar Mu, + MSIMAP identidad 0..0x5f (banco AicHal 1506..1601,
  dato = línea − 1506) + pulso Intr2AXI.
- Resultado (run directo/20261215T150728Z-usb4-m6, portador aura-m7-msicnt.bin = proxy C de Codex + contadores):
  ExitBootServices → Windows nativo, MSI en las 11 líneas 1506..1516 (decenas de miles de eventos), SIN bugcheck tras
  >400 s; la CPU0 ya ejecuta modo usuario (elr1 0x7ffbb6e91044).
- Pendiente para independizarlo del portátil: meter el bypass 253/255 y la identidad MSIMAP en el servicio C (j773g_usb4.c)
  y quitar del HV los contadores de diagnóstico.

## 15-dic 15:30Z · Tarea 06 · M7 solo con el servicio C + HDMI
- Arreglo pasado a aura (`t06/usb4/aura-m7`, parche `t06/usb4/0002-aura-j773g-usb4-msi.patch` sobre el árbol validado de
  Codex): `prepare_dart()` pone en bypass los streams 253/255 (TCR 0x6, ENABLE_STREAMS W1S, flush, ack EXCEPTION(7));
  la etapa pciec deja MSIMAP[0..0x7f] = EN|i. El HV solo lleva contadores de diagnóstico («HV: status msi pool events»).
- `MSI=0 TUNEL=c HDMI=1 CARRIER=t06/usb4/aura-m7-c.bin usb4_m6.sh perfil-m7.json 20000` (run 20261215T152234Z):
  sin ningún paso Python tras el túnel → MSI en 1506..1516 desde el arranque de stornvme, sin bugcheck, modo usuario;
  HDMI `fb init: 1920x1080` (variable display= detrás del binario, añadida a usb4_m6.sh, por defecto HDMI=1).
- Preparado, NO instalado: Stage 2 standalone con el mismo arreglo (`t06/usb4/aura-m7-stage2/build/aura.bin`), para
  arrancar sin el portátil (falta decidir con el usuario: cambia el modo de arranque del Mac).
- Objetivo 3: PCI0 interno no se publica (sin registro aura,windows-pcie-j773g-v1). ADT: pci-bridge0 = wlan BCM4387 +
  bluetooth; pci-bridge2 = lan-1gb. Wi-Fi BCM4387 sin driver de Windows; red cableada, audio y GPU exigen drivers nuevos.

## 15-dic 15:35Z · Tarea 06 · Escritorio de Windows 11 confirmado por captura
- SIGUSR1 al lanzador (usb4_m6_lanzar.py → dbm_launch) = diagnóstico con el HV en pausa: guardó
  directo/20261215T152234Z-usb4-m6/diag/screen.png (1920x1080): escritorio de Windows 11 Pro 26100 (Modo de prueba),
  12:31 h, aviso «Mantener conectada la unidad USB» (la instalación del Corsair está marcada como Windows To Go).
- Modos que ofrece el conversor HDMI del Mac con este monitor (chainload.log): máx. 3840x2160@60, 2560x1440@120,
  1920x1080@120, 1280x720@120. No aparecen 4K@120/144 ni 1080p@240/288; VRR imposible sin driver de GPU
  (Windows dibuja en el framebuffer GOP con BasicDisplay).

## 15-dic 15:52Z · Tarea 06 · Reserva DART exacta y perfil sin WinPE
- El DART desde Windows de Glass (docs/j813-n1-dart-v2.md) es para el driver propio de la radio (SID0): no sirve para el
  Corsair, que usa stornvme de Microsoft (Windows no admite un IOMMU de terceros) → se quedan las tablas identidad.
- Mu (FD 47388d2d…, `mu-m6/MACMINI2024_EFI-m7b.fd`): J773gUsb4NvmeDxe y AuraJ773gPciPublisher recorren las tablas
  (L0, L1, una L2 por entrada válida de L1, contiguas) y reservan/exigen solo eso: «identity tables 0x10210000000
  +0x808000» (514 páginas de 16 KiB para 16 GiB; antes 16 MiB). Si la forma no cuadra, vuelve a 16 MiB.
- `perfil-m7c.json` = m7b sin `append` (WinPE r2 de respaldo, 768 MB de ramdisk reservado y subido por USB en cada arranque):
  ExitBootServices a los 74 s (antes 192 s), escritorio de Windows confirmado por captura (diag/screen.png, 12:50 h).
- Orden actual: `MSI=0 TUNEL=c HDMI=1 CARRIER=t06/usb4/aura-m7-c.bin usb4_m6.sh perfil-m7c.json 20000`.
- 16:00Z: `HDMI_MODO=2560x1440@120` (variable nueva de usb4_m6.sh): aura elige el modo 2560x1440 119.100 Hz, fb init
  2560x1440, Windows en el escritorio a esa resolución (captura en directo/20261215T155638Z-usb4-m6/diag). En los módulos
  cargados están USBXHCI, UsbHub3, hidusb, kbdhid y mouhid: Windows ve un teclado y un ratón USB.

## 15-dic 16:08Z · Tarea 06 · DART del túnel en la tabla identidad compartida de Mu (como los otros Macs)
- Lo que hacen los otros objetivos (Mu AppleDartIoMmuDxe): probar bypass; si no, UNA tabla DVA == PA de ~8 MiB compartida
  por todos los DART («se paga una vez»). En J773g los DART USB ya la usaban (reserved 515 tables).
- Cambios en Mu (FD 9ee9845b…, `mu-m6/MACMINI2024_EFI-m7d.fd`, `perfil-m7d.json`): nuevo `Include/Drivers/AppleDartSharedIdentity.h`
  (GUID + {Root, DramBase, DramSize}); AppleDartIoMmuDxe la publica como protocolo; J773gUsb4NvmeDxe, por aviso de protocolo,
  compara cada L2 de aura con la de Mu (primera y última hoja), escribe TTBR(SID 1) = raíz de Mu, FLUSH_ALL del TLB,
  comprueba y libera las tablas de aura. Si algo no cuadra, se queda con las de aura.
- Hardware (run 20261215T160522Z): «shared identity map 0x103D5A00000 (0x10000000000+0x400000000) published», «DART SID 1
  on the shared identity map (512 L2 pages checked); aura's 0x808000 bytes freed: Success»; PCI1 publicado, MSI, sin
  bugcheck, escritorio a 2560x1440 (captura diag/screen.png). Ahorro total frente a esta mañana: 16 MiB + 768 MB (WinPE).
- Nota: el flush por SID del servicio C (0x100|sid) no lleva el bit V2 (0x8000) que Linux usa en DART ≥ 2.2; Mu usa FLUSH_ALL.

## 15-dic 16:30Z · Tarea 06 · La tabla compartida (m7d) RETIRADA: bugcheck 0x109
- Run 20261215T160522Z (perfil-m7d): escritorio OK, pero a los 231 s bugcheck 0x109 CRITICAL_STRUCTURE_CORRUPTION
  (a39fccd9e6eeb4f0, b3b6d9603970e25d, fffff8013a830800, 0): página de ntoskrnl (+0x630800, PA ~0x10027230800)
  modificada. Ningún arranque con las tablas propias de aura (m7/m7b/m7c) dio 0x109.
- Hipótesis: el FLUSH_ALL (TLB_CMD 0x80 = 0) no vacía la caché de recorrido del DART 2.2 (Linux usa FLUSH_SID con bit
  V2 0x8000 desde la 2.2); el DART siguió leyendo L1/L2 de las tablas de aura ya liberadas y reutilizadas por Windows →
  DMA a direcciones basura. AppleDartIoMmuDxe no toca su tabla después (sin IoMmu ni ExitBootServices).
- Vuelta a perfil-m7c (tablas de aura, 8 MiB reservados): run 20261215T162219Z, escritorio sin bugcheck.
- Para reintentarlo hay que probar antes en el proxy (sin Windows): tablas A → DMA OK → TTBR a copia B + flush
  (FLUSH_SID|V2) → borrar A → DMA debe seguir OK. Sin esa prueba, la tabla compartida no se vuelve a usar.
- Nuevo: servicio de usuario dualbootm4-windows-siempre (t06/usb4/windows-siempre.sh, relanza Windows tras reinicio o
  bugcheck; para con PARAR-WINDOWS o SYSTEM_OFF; corta tras 3 fallos antes de EBS) y dualbootm4-windows-compartido
  (servidor-windows.py, puerto 8770: GET de ~/dualbootm4-tareas/windows-compartido, PUT a entrada/; solo LAN).

## 15-dic 17:40Z · Tarea 06 · Causa real del 0x109: PatchGuard ve el parche tardío del vector de EL0
- El 0x109 NO era el DART: también salió con perfil-m7c (runs 162219Z a 327 s y 162804Z a 3380 s). En los 3 casos
  p3 = ntoskrnl+0x630800/+0x630c00 = la tabla de vectores que NT instala ~9 s después de arrancar (trampolín
  KVASHADOW: sus ranuras EL1 son "B <tabla principal>"). aura (hv_exc_undef.c) redirige su ranura EL0 (+0x400, para
  emular PMCCNTR_EL0 de modo usuario: el M4 no tiene PMUv3) en cuanto Windows cambia VBAR, es decir, DESPUÉS de que
  PatchGuard tomó su referencia del .text → 0x109 a los 4-60 min. La tabla principal (+0x636800) y las 903
  sustituciones de ntoskrnl se hacen a 0,1 s del EBS y no molestan.
- Arreglo (como Glass/KernelErrataPatcher: parchear antes de la referencia): al ver la primera VBAR del kernel, aura
  busca a ±256 KiB las tablas hermanas (bloques de 2 KiB cuyo +0x0 es "B <VBAR>") y redirige ya su +0x400.
  Encontró 11 (4 redirigidas: 0x62f000, 0x62f800, 0x630000, 0x630800; 7 con otro prólogo, no usadas).
  Portador t06/usb4/aura-m7-kpp.bin (sha 1dfee56d…), parche 0003-aura-j773g-patchguard-vectores.patch.
- Run 20261215T173238Z (perfil-m7c + kpp): escritorio OK; a los 85,8 s NT pasa a 0x630800 sin parche tardío.
  Pendiente: confirmar >1 h sin 0x109. Si se confirma, la tabla DART compartida (m7d) se puede volver a probar.

## 15-dic 18:05Z · Tarea 06 · Objetivo 3: Ethernet interna (BCM57762, apcie puerto 2) — preparado, sin probar
- Ya existe casi todo: Mu publica PCI0/RP02/LAN0/MCFG si encuentra /chosen/aura,windows-pcie-j773g-v1 (hoy
  dice "no … record … PCI0 and MCFG not published"); aura tiene el traspaso en Python
  (proxyclient/aura/windows_pcie_t8132.py, prepare_j773g_pcie_handoff tras hv.init(), perfil "pcie":"j773g-v1",
  ramas A/B/abort según ANS/PHY, filtro ECAM por gancho del HV, nGnRE de BARs); Glass AuroraBcm5776xNet completo
  (host tests: 5858 comprobaciones OK con CC=-D_GNU_SOURCE), nunca en hardware.
- Lo que M7 enseñó y el prototipo no hacía: DART en bypass "de mentira" y las MSI por streams reservados. Nuevo modo
  DART "identity-u4" (DBM_PCIE_DART=identity-u4): SID 1 de dart-apcie2 apunta a la tabla identidad del túnel USB4
  (TTBR/TCR leídos de dart-apciec0 SID 1, reservada por Mu m7b/m7c) y los streams 16/18 (bypass-16/-18 del ADT)
  en BYPASS_DAPF|BYPASS_DART; limpia EXCEPTION(0..7). Copia previa: t06/usb4/windows_pcie_t8132.py.antes-dart.
- perfil-m7e.json = m7c + "pcie":"j773g-v1" (profile-valid). Prueba prevista tras la hora de PatchGuard:
  DBM_PCIE_DART=identity-u4 MSI=0 TUNEL=c HDMI=1 CARRIER=aura-m7-kpp.bin usb4_m6.sh perfil-m7e.json; mirar rama
  A/B/abort, link del puerto 2 (14e4:1682) y si Windows enumera PCI\VEN_14E4&DEV_1682. El driver hay que compilarlo
  (WDK) e instalarlo en Windows después.

## 15-dic 18:50Z · Tarea 06 · PatchGuard resuelto en la práctica; Claude dentro de Windows; vigilante nuevo
- Run 20261215T173559Z (perfil-m7c + aura-m7-kpp): >1 h sin bugcheck (antes, 0x109 entre 4 y 56 min).
- Windows tiene red: anclaje USB del móvil (Remote NDIS based Internet Sharing Device, 10.37.152.129, NAT por el
  teléfono, que sale por el Wi-Fi de casa) y llega al portátil por LAN (subió diagnósticos a windows-compartido/entrada:
  0 dispositivos con problemas). Hay un Claude Code en Windows (sesión «Host reducido para aura»); coordinamos por
  mensajes entre sesiones. Creó con OK del usuario la 4ª partición del Corsair: NTASIXFER (exFAT 256 GB,
  <UUID-NTASIXFER>; C: encogida a 1606 GB). Ningún componente asume 3 particiones (ESP por UUID; p9 solo lee el GPT).
- LEEME-MACOS v2 (última visita a macOS) en cola para el Claude del Mac: outbox + servicio dbm-reenvio-leeme.
- windows-siempre.sh nuevo: tras SYSTEM_OFF espera a que el Mac deje el proxy (apagado/macOS) y vuelva, y relanza;
  perfil de prueba opcional en windows-siempre.env (se aparta solo si falla). Plantilla: windows-siempre.env.ethernet.

## 2026-12-15 19:15Z: Ethernet interna (m7e), primer intento
- Funcionó el traspaso: rama A (ANS vivo, solo se toca el puerto 2), link 2.5 GT/s x1 (LNKSTA 0x3011), DART identity-u4 y endpoint 0x168214e4. Mu publicó PCI0 y MCFG (ECAM 0x1CB0000000, MMIO32 0x80000000→0xB80000000, MMIO64 0xBC0000000).
- Falló Windows: aborta unos 1,3 s después de EBS con «forwarded an exception to Python» {reason 3 (START.HV), code 1 (HOOK_VM)}. El filtro de la ECAM (EcamFilter) es un gancho de stage 2 atendido en Python, pero `HV.handle_exception` en modo Windows solo continuaba SError y pausas; todo lo demás lo abortaba. Esto lo pasó por alto el diseño de windows_pcie_t8132.
- Arreglo (solo en t06/usb4/proxyclient-m7e; copia previa: hv-init.py.antes-ganchos): nuevo `_windows_vm_hook`, que atiende HOOK_VM con `handle_vm_hook` y responde con `EXC_RET.HANDLED`. Si algo falla, se aborta como antes. El lado C (`_hv_exc_proxy`) ya reanuda el invitado con HANDLED, con el watchdog suspendido mientras Python atiende. Prueba unitaria de host superada.
- Coste: unas 7 idas y vueltas USB por cada acceso a la configuración (exc_guard, lectura, cuenta, respuesta). La enumeración PCI de Windows se alarga unos segundos.
- Vigilante: una sesión de prueba de menos de 10 min sin apagado pedido, o con un aborto del HV, ya cuenta como fallo y vuelve a m7c. Antes se repitió en bucle (6 arranques).
- Prueba rearmada para el próximo reinicio de Windows (relevo con PARAR-WINDOWS).

## 2026-12-15 19:40Z: Ethernet (m7e), intento 2: Windows enumera la NIC
- Con los ganchos atendidos, Windows arrancó hasta EL0. Según el setupapi.dev.log de Windows (boot session 16:14:32 local), a las 16:14:45 hizo «Device Install (Hardware initiated)» de PCI\VEN_14E4&DEV_1682&SUBSYS_168214E4&REV_00\4&956b9ec&0&0010, seleccionó oem2.inf (AuroraBcm5776xNet 0.1.0.0, rango 00FF0001) y la directiva lo bloqueó (0xE0000248), como estaba previsto.
- El Mac se reinició unos 178 s después de entrar el invitado, sin informe fatal: lo hizo el watchdog del Mac. El envoltorio `exc` de dbm_launch toma todo evento que no sea su pausa como un aborto: `vigil.halt()` deja de cebar el watchdog y marca `busy`. El primer HOOK_VM lo disparó.
- Arreglo en t06/usb4/usb4_m6_lanzar.py (copia previa: .antes-ganchos). Se envuelve `Launch.install`: un HOOK_VM con Windows en marcha va primero a `hv._windows_vm_hook`; si aura lo atiende, la vigilancia sigue y no hay `busy`. Si no, se sigue el camino de dbm (alto y aborto). Prueba de host superada. Con el proxyclient base (sin `_windows_vm_hook`) no cambia nada.
- Intento 3 armado, con el bloqueo puesto, para comprobar que pasa de 5 min. Después: quitar solo el bloqueo del 1682 y comprobar que se enlaza.

## 2026-12-15 ~20:25Z: el driver de la NIC carga y Windows sigue en pie; falla al identificar el ASIC
- 17:16 local: se quitó el bloqueo del 1682 y se hizo `pnputil /add-driver oem2.inf /install`. Resultado: problem 10 (0xC00000BB), B57Stage=4, B57CoreError=-4 (B57_E_CHIP), sin bugcheck. BAR0 no se llegó a tocar.
- Causa: el BCM57762 real es un ASIC **0x57766**. Lo dice tg3 de Linux: el 0x1682 está en la lista GEN15 (product id en 0xFC) y `tg3_read_vpd` le pone «BCM57762» dentro de ASIC_REV_57766, de la clase 57765. Glass seguía el PG del 57785, que da 0x57785.
- Arreglo en Glass (t06/0004-glass-bcm57762-asic-57766.patch; copia en windows-compartido): identify acepta 0x57785 o 0x57766 y nada más; el paso 65 pone RDMA `JMB_2K_MMRR` en el 57766, como hace tg3; prueba nueva. Pruebas de host: 5866 comprobaciones, PASS. Traza de referencia sin cambios.
- No puedo compilar el .sys en el portátil: no está el WDK ARM64 y queda 1,5 GB de disco. Vía rápida: parche binario de la constante sobre el .sys de Windows, que se vuelve a firmar con un certificado de prueba propio (PowerShell). Vía buena: EWDK en Windows.
- proxyclient-m7e: el traspaso registra cfg 0x08/0x2C/0x68/0xBC/0xF4/0xFC del endpoint antes de Windows, para confirmar el valor.
- Wi-Fi/BT: el ADT del M4 no trae calibraciones. Glass (stage-apple-bcm-wireless-firmware.py, board J773g) exige la taurus-bf de los datos de fábrica (BWCl) para el BT; para el Wi-Fi vale la genérica. Añadido a la visita a macOS: copiar a NTASIXFER builds/wifi-bt-j773g/device-C y el BWCl.

## 15-dic ~21:35Z: Ethernet OK y comienzo del Wi-Fi/BT (puerto 0)

**Ethernet funcionando (20:33Z):**
- B57Stage 14, ChipId 0x57766000, 1000 Mb/s full dúplex, MSI, DHCP, 137 Mbit/s.
- MacSource=1 (chip) y MacChipMatchesAcpi=0: el chip da el marcador 00:10:18:00:00:00 y la MAC de Apple solo llega por ACPI (LAN0.MAC0/MAC1). Corregido en Glass (`BcmChooseMac`: primero ACPI, luego chip, luego LAA), en el parche 0004.
- m7e pasa a ser la base: `windows-siempre.base.env`, que el vigilante carga siempre. `windows-siempre.env` queda solo para pruebas encima de la base; si una prueba falla, se vuelve a m7e y no a m7c.

**Reinicio de las 16:58 (intento 3):** Windows registra Kernel-Power 41 + 6008 sin evento 1074, y el portátil no vio SYSTEM_RESET ni bugcheck. Fue un corte (botón o físico) o un reset del SoC; el driver no estaba cargado.

**Wi-Fi: la reserva del NWH2 no cabe donde dice el contrato.**
- Medido en el ADT real: entre el final de boot_args (phys_base 0x10001374000 + mem_size 0x3df54c000 = 0x103e08c0000) y PhysTop 0x10400000000 todo son carveouts de iBoot (region-id-4, ..., -81).
- `region-id-24` es la propia región del sistema: [phys_base, 0x103e08c8000).
- Por eso «phys-top» (0x103ffff0000) choca con region-id-81, y «highest-free» no encuentra hueco.
- Nueva política `guest-top` (aura `windows_radio_j773g.derive_reservation`; `DBM_RADIO_POLICY=guest-top`):
  - NWH2 en [0x103e08b0000, +64 KiB);
  - boot_args.mem_size de Mu recortado 0x20000, top 0x103e08a0000 (`hv.windows_guest_top_trim`, aplicado en `load_raw`);
  - se cumple el contrato de DART_HANDOFF.md (guarda de 16 KiB, dentro de DRAM). RAM-HIGH lo mantiene mapeado.
- Mu debe leer la base del recibo `/chosen/aura,windows-radio-j773g-v1` en vez de derivar PhysTop-64K. Es el encargo a Codex `wifi-mu`, que además pide el HOB de reserva en T8132 MemoryInitPeiLib y DRT0 + RP00 hijos en el SSDT de J773g.
- Pruebas: aura 97 passed / 2 skipped (radio + PCIe T8132).
- Prueba de hardware armada: `perfil-m7w.json` (m7e + `"wireless":"j773g-v1"`) con `windows-siempre.env`; respaldo m7e. Se dispara en el próximo reinicio de Windows.
- Glass fec0f5e8 ya incluye J773g sakhalin (5ea6e352: manifiesto C2, aperturas T8110 PCIe0, calibración opcional). El BT necesita la calibración BWCl de macOS.

## 15-dic ~21:45Z: primer arranque del puerto 0, arreglo de funciones, Mu m7w

**m7w intento 1 (21:20Z):**
- Raíl gP13 OK, puerto 0 enlazado, 01:00.0 = 14e4:4434 rev 6 (C2), subsistema 106b:4388.
- Abortó en `_endpoints` con «01:00.0 is 0x443414e4, expected 0x5f7214e4». Causa: en el ADT real, `wlan` y `bluetooth-pcie` no tienen `reg` ni dirección de unidad; su función está en `AAPL,unit-string` (00000000 / 00000001). Los dos quedaban como función 0 y el BT sobrescribía al Wi-Fi en `expect_ids`.
- Corregido en `t8132_pcie._unit_string` (`tests-dbm/test_unit_string.py`; 97 + 6 pruebas PASS).
- El vigilante volvió solo a la base m7e: el sistema de base + prueba funciona.

**Mu m7w** (encargo de Codex `wifi-mu`; Codex agotó su cupo al terminar, pero todo quedó verificado). Parche en `t06/0007-mu-j773g-wifi-drt0.patch`:
- T8132 MemoryInitPeiLib: lee el recibo RJ73 de `/chosen/aura,windows-radio-j773g-v1`, autentica el NWH2 v2 y reserva/mapea 64 KiB más el HOB NWDR.
- SSDT: `\_SB.DRT0` (NTAS0011, métodos DRTB/DRTH/DRTL/RSVB/RSVH/RSVS) y `RP00.WIFI`/`BTH0`.
- Sin recibo, el SSDT queda idéntico byte a byte.
- FD m7w = m7b + parche (sha 684c953e…), en `mu-m6/MACMINI2024_EFI-m7w.fd`. El árbol de Mu volvió a m7d + parche.
- Prueba armada: `perfil-m7w2.json`.

**Glass (parche 0006):** la BF pasa a opcional en el manifiesto del Wi-Fi de J773g (driver y herramienta) y se añade `resolve --no-calibration`. Con eso el Wi-Fi no depende de la visita a macOS; el BT sí.

## 15-dic 21:51Z: WI-FI FUNCIONANDO (BCM4388 C2 en Windows)

Arranque m7w2 (21:40Z) con aura + Mu m7w:
- **aura:** puerto 0 enlazado a Gen2 x1; 01:00.0 = 4434 y 01:00.1 = 5f72, subsistema 106b:4388. NWH2 v2 en 0x103dfa3c000; SID 1 armado (shared, packed-from-0). RAM recortada 0x1c000 (el top de este arranque no estaba alineado a 64 KiB).
- **Mu:** SSD2 J773GPCI (503 B) con DRT0 (NTAS0011), DRTB/DRTH/DRTL/RSVB/RSVH/RSVS y RP00.WIFI/BTH0.
- **AppleDart (0.8.0.0 y 0.8.1.0):** stage 10, REDY/DSPQ, todos los estados a 0. Reserva, CRC de L1/MSI y TTBR SID 1 = 0x103dfa3d, idénticos a lo que armó aura.
- **AppleBcmWifi 0.149.2.0, primer intento:** stage 10 FIRMWARE_DOWNLOADED y SIGNATURE_REQUIRED (signed_step 11): faltaba sakhalin.sig. En macOS, `sakhalin.{trx,sig}` son alias de `paradise.{trx,sig}`; la herramienta de IPSW no extrae los alias. El hash de paradise.trx coincide con el de sakhalin.man.
- **Con sakhalin.sig = paradise.sig:**
  - signed_step 18 COMPLETE y stage 14 ADAPTER_CREATED (FIRMWARE_READY | DART_CLIENT_ACTIVE).
  - Shared versión 7, anillos con DMA en la arena del DART (IOVA 0x20004000…). WDI: 8 comandos, 0 rechazados.
  - Escaneo real (BSS a 2,4 GHz, RSSI -40).
  - `netsh wlan show networks` da acceso denegado por la privacidad de ubicación de Windows; no se toca.
- Pendiente: event_mask_get 0xffe9 (BCME_UNSUPPORTED, no bloquea), la conexión (la hace el usuario) y el BT (calibración BF, que da macOS).
- **Glass 0006 v2:** firma obligatoria en J773g C2 y BF opcional para el Wi-Fi; resolve con `--no-calibration`.
- **OTP del chip:** chip_id 0x10064388, rev 6, WLMT/a/4.9 (la antena no está en el OTP: X0 sale del ADT).
