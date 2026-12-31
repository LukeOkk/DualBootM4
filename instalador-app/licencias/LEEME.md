# Licencias de lo que va en esta app

| Parte | Licencia | Texto |
|---|---|---|
| App (SwiftUI), motor, `winpe.py`, `regf.py`, `poner_drivers.py` | MIT | `MIT-drivers-y-app.txt` |
| Drivers, programas y guiones de Windows (`motor/drivers/DBM`) y herramientas de firmware (Glass, Aurora Silicon, DualBootM4) | MIT, con partes de terceros (ISC, BSD y otras) | `MIT-drivers-y-app.txt`; avisos en `motor/drivers/DBM/licencias/` |
| `motor/piezas/aura/*.bin` (aura) | GPL-2.0-only, con partes MIT de m1n1 y de terceros | `GPL-2.0-only.txt`, `MIT-aura-m1n1.txt`, `aura-terceros/` |
| `motor/aura/fill_stage1_config.py`, `macho_boot_object.py`, `j773g/j773g_stage1.py`, `j773g/j773g-1tr.sh`, `j773g/finish-installation/` (aura) | GPL-2.0-only | `GPL-2.0-only.txt` |
| `motor/aura/j773g/j773g_disk.py`, `j773g_stub.py`, `j773g_stub_install.py` (aura) | MIT | `MIT-aura-m1n1.txt` |
| `motor/aura/j773g/omarchy-restore-image` (Eryk Wieliczko y Aurora Silicon) | MIT | `MIT-omarchy-restore-image.txt` |
| Diseño de los pasos, inspirado en Aurora Installer | MIT | `MIT-aurora-installer.txt` |

**Código fuente de los binarios de aura:** `fuentes/ORIGEN.md` del repositorio dice el commit público exacto, el parche y
las órdenes para rehacerlos. `omarchy-restore-image` es el binario publicado en
[aurora-silicon/aurora-installer](https://github.com/aurora-silicon/aurora-installer) (`macOS/RestoreImage`), sin cambios.

Al instalar se descargan aparte el driver de la gráfica, con sus licencias dentro de su zip (Mesa y otras), y Python para
Windows, de python.org (licencia PSF, en su `LICENSE.txt`).

No va ningún archivo de Windows ni de Apple. La app los saca de tu ISO, de tu Mac y de los servidores de Apple y de
Microsoft al instalar, y se quedan en tu equipo.
