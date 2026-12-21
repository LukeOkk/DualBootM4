# Plan de paquetes del candidato B (edición Normal, J773g)

Regla: cada paquete que se instale lleva un DriverVer con fecha y versión **posteriores** a lo instalado (estado A) y **únicas por
contenido**. Si no, PnP prefiere el paquete instalado y la prueba de B no vale. Fuente de verdad de A:
`encargo/estado-A-manifiesto-20261217.json` más el audio 0.2.13.17 (17554f13).

| Controlador | Instalado (A) | DriverVer en la fuente fusionada (B0) | Propuesta para B | Nota |
|---|---|---|---|---|
| AppleDart | 12/15/2026, 0.8.1.0 (recompilado en Windows; la fuente dice 0.8.0.0) | 08/01/2026, 0.8.0.0 | fecha del día, 0.8.2.0 | la fuente no se ha puesto al día con lo instalado |
| AppleBcmWifi | 12/15/2026, 0.149.2.0 | 12/12/2026, 0.150.0.0 | fecha del día, 0.150.1.0 | fecha de la fuente anterior a A: PnP no la preferiría |
| AppleBcmBluetooth | 12/16/2026, 0.33.2.0 | 12/12/2026, 0.35.0.0 | fecha del día, 0.35.1.0 | ídem |
| AuroraBcm5776xNet | 12/15/2026, 0.1.1.0 | 12/13/2026, 0.1.0.0 | fecha del día, 0.1.2.0 solo si cambia el código | compilar con `build-nic-windows.ps1` (el guion general falla al enlazar) |
| AppleAopAudio | 12/17/2026, 0.2.13.17 | `$DRIVERVER$` (lo pone el guion) | fecha del día, 0.2.14.0 | B0 ya incluye AppleAopT8142Core.c y AppleMcaSgv2Core.c de la fusión |
| AppleSerial | 08/01/2026, 0.2.0.0 | igual | sin cambio salvo corrección | no está en `build-glass-driver.ps1` |
| AicHal | 1.0.0.7 | (+34/−8 en la fusión) | solo con plan para la firma de extensión HAL | crítico para el arranque; certificado hasta 2027-01-06 |
| AppleDisplayExt | 0.1.22.0 (sin dispositivo) | 12/17/2026, 0.1.24.0 | queda para el hito HDMI | |

Compilación de B0 (fusión sin cambios): las 5 primeras compilan en Windows con /W4 /WX sin avisos (REGISTRO, 18-dic 05:13Z).
Orden de despliegue propuesto, uno por arranque y con recuperación preparada: AppleDart → Wi-Fi → BT → audio → red
(DART primero porque Wi-Fi y BT son sus clientes). AicHal aparte, con el usuario delante.
