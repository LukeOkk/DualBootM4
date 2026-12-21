# Instalador de la edición Normal: diseño (controladores para un Windows 11 ARM64 ya instalado en J773g)

Workflow wf_b943c0c4-f5c, leído 18-dic-2026 01:00Z. Verificador adversarial pendiente al escribir esto. Nada implementado todavía.

Diseño completo para el alcance verificable hoy; nada está implementado ni probado, y no modifiqué ningún árbol ni escribí temporales.

El producto es un ejecutable de mantenimiento nativo ARM64 para un Windows 11 ARM64 26H2 ya arrancado en un Mac mini M4 (J773g). Diagnostica sin escribir, muestra el plan exacto, pide confirmación, eleva y solo entonces instala los paquetes de su edición descritos en un manifiesto firmado. No activa la firma de prueba ni toca BCD, discos, Secure Boot, Windows Update, certificados o la extensión HAL, y no usa red.

Sobre la base pedida: el instalador original es una app de macOS en Swift que instala Linux. Declara la familia `windows` como punto de extensión, pero no trae motor ni código de Windows, y admite `apple,j773g` solo como experimental sin arrancar. Por eso se hereda su contrato y no su motor: firma Ed25519 separada verificada antes de leer el JSON, `sequence` contra retrocesos, lote sellado sin descargas, inspección → plan con resumen → diario → resultado, ensayo con máquinas grabadas y edición como variante de compilación. El mismo manifiesto (campo `phases`) servirá al futuro componente de macOS.

Dos repositorios: Normal aloja el motor, los esquemas, los vectores de prueba y la guía de recuperación común. Rust nace del árbol de la etiqueta `normal-vX.Y.Z` y lleva una copia fijada de esas piezas. La mezcla de ediciones se impide con una clave de manifiesto y una hoja de firma por edición, la edición compilada en el ejecutable, la verificación de mundo cerrado del lote y un único paquete del proyecto por INF en el almacén.

Datos reales que condicionan el diseño:
- Hay 6 paquetes activos (1,33 MiB) y 27 en el almacén; 15 son versiones sustituidas y 3 son ajenos, uno de Apple con firma WHCP.
- El manifiesto del estado A tiene firmante nulo, una fecha incoherente y proveedor vacío en Wi-Fi y Bluetooth. La salida de `pnputil` está traducida y mal codificada. Hay que leer PnP por API e identificar paquetes por nombre de INF, hoja firmante y SHA-256.
- La compilación actual no es reproducible: carpeta con marca de tiempo, ruta de PDB incrustada, rutas de usuario, versiones pasadas por parámetro, cuatro controladores sin optimizar y sin InfVerif.

Tecnología: en Normal, C11 sin CRT con clang-cl y lld-link, como ya hace `aurora-j773g-disks.exe`, reutilizando el SHA-256 y el estilo de pruebas del árbol. En Rust recomiendo el mismo motor y dejar Rust para los controladores.

Bloqueos:
- Decisiones del usuario: cuenta y nombres de los repositorios, custodia de claves, política ante revisiones de Windows no probadas.
- La extensión HAL: su certificado de prueba caduca el 2027-01-06 22:25:27 UTC y no se sabe qué hará el arranque después. Hay que medirlo antes, con el usuario presente.
- El alcance real: el instalador solo sirve a quien ya arranca Windows en un J773g, y hoy eso exige el portátil y commits locales sin publicar.

Siguiente paso sin tocar el Mac: el núcleo portátil con sus pruebas de rechazo en host, usando el estado A como primer perfil de máquina.

## Esquema

# Instalador de controladores para Windows ARM64 existente · Mac mini M4 (J773g) · ediciones Normal y Rust

Estado: diseño. Nada implementado ni probado. Alcance: instalar, verificar y retirar controladores sobre un Windows ya arrancado. No instala Windows, no prepara macOS y no arranca el equipo.

Leyenda: **[C]** confirmado (ruta:línea) · **[I]** inferido · **[D]** desconocido · **[P]** propuesta.

Rutas: `O:` = /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer (main 75eeb66, MIT) · `N:` = /home/deck/dualbootm4-tareas/encargo/normal/Glass (rama normal/j773g) · `EA` = /home/deck/dualbootm4-tareas/encargo/estado-A-manifiesto-20261217.json · `INV` = /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt · `BGD` = /tmp/claude-1000/s/364554157834/scratchpad/bgd.ps1 · `SCR` = /tmp/claude-1000/s/364554157834/scratchpad · `MU` = /home/deck/dualbootm4-build/work/DualBootM4/mu

## 0. Contrato heredado del instalador original

| Original [C] | En este instalador [P] |
|---|---|
| App de macOS en Swift para Linux; familia `windows` declarada sin motor (`O:README.md:3`; `O:macOS/Sources/AuroraAppleInstallerApp/Flavour/InstallerFlavour.swift:6-12`; `O:macOS/docs/making-a-flavour.md:22`) | El componente de macOS queda pendiente. Cuando exista, su destino `.windows` usará este mismo lote y manifiesto (campo `phases`). |
| Firma Ed25519 separada de 64 bytes sobre los bytes exactos, verificada antes de decodificar; raíz pública de 32 bytes (`O:macOS/Sources/AuroraAppleInstaller/SignedSupportCatalog.swift:154`; `O:macOS/Packaging/README.md:49`; `O:macOS/Release/README.md:3`) | `manifest.json` + `manifest.json.sig`, misma primitiva y mismo orden |
| `schemaVersion`, `sequence` > 0, `issuedAt`, caducidad opcional, versión mínima del instalador (`…/SignedSupportCatalog.swift:168,174,188,389-402`) | Mismos nombres de campo |
| Retroceso, suelo de compilación y secuencia reutilizada se rechazan (`O:macOS/Sources/AuroraAppleInstaller/AppleInstallerTrustCore.swift:92-135`); un suelo por canal (`…/AcceptedCatalogIdentityStore.swift:30-37`) | Un suelo por edición; solo `rollback` desciende, y solo a N-1 |
| Catálogo sellado: si falta o está dañado falla en local, sin descargar (`O:macOS/Packaging/README.md:60`) | Lote sin red |
| Inspección → inventario → plan con `planDigest` → puntos de control → resultado (`…/AppleInstallerTrustCore.swift:7-86`) | `diag` → `plan` → diario → resultado |
| Ensayo con máquina grabada y matriz esperada (`…/NativeInstallerDryRun.swift:6-20`; `O:.github/workflows/installer-conformance.yml:3-7`); perfiles sin series ni UUID (`O:macOS/test/conformance/import-machine-profile.py:4-7`) | `plan --maquina perfil.json`, fixtures y `expected.json` |
| Simulación solo en depuración; no acredita hardware (`O:macOS/Development/Simulation.md:13,71`) | Plataforma simulada solo en binarios de prueba |
| `--check` de solo lectura, `--cancel`, cerrojo (`O:tools/upgrade/README.md:12,16,48`); un diario incompleto bloquea y nunca se repite una operación (`O:macOS/Development/Removal.md:35`; `O:macOS/docs/native-jobs.md:9`) | `diag`, `rollback`, `recover` |
| Redacción del registro (`O:macOS/Development/InstallerLog.md:27-37`) | Mismas reglas, y PnP sin sufijo de instancia (`N:targets/j773g/windows/INSTALL.md:255`) |
| Una variante de producto es el mismo motor con otra identidad (`O:macOS/docs/making-a-flavour.md:3-5`; `O:macOS/Packaging/identity.conf:1-10`) | Edición = constante de compilación + `release/edition.conf` |
| Sin intérprete en la ruta privilegiada (`O:macOS/Packaging/README.md:27`) | Ejecutable nativo; PowerShell y Python solo para compilar y probar |

## 1. Dos repositorios públicos [P]

### 1.1 Contenido

```
<repo-normal>/
  README.md  LICENSE  NOTICE  PROVENANCE.md  SECURITY.md  CHANGELOG.md
  docs/        INSTALAR  RECUPERACION  COMPATIBILIDAD  LIMITACIONES  FIRMA-DE-PRUEBA  COMPILAR
  drivers/     exportación limpia de Glass: solo lo que se compila y prueba para J773g
  installer/
    core/      C11 portátil: firma, SHA-256, JSON estricto, plan, diario      (COMPARTIDO)
    win/       capa Win32: PnP, registro, tareas, consola; manifiesto asInvoker
    sim/       plataforma simulada para pruebas de host                        (COMPARTIDO)
    schema/    manifest.v1  machine-profile.v1  journal.v1  state.v1           (COMPARTIDO)
    tests/     vectores, rechazos, mutación, fuzz, fixtures/machines, expected.json (COMPARTIDO)
  release/
    edition.conf             proyecto, edición=normal, raíz del nombre de archivo, huella de la raíz
    trust-root.ed25519.pub   32 bytes
    packages.lock.json       por paquete: INF, DriverVer, variante, lista de fuentes
    toolchain.lock.json      LLVM exacto; NuGet WDK/SDK con SHA-256
    certs/                   solo .cer públicos y sus huellas
  build/       Build-Drivers.ps1  build-installer  make-manifest.py  verify-release.py
  .github/workflows/host-tests.yml    sin secretos, permisos de solo lectura
```

`<repo-rust>/` nace del árbol de la etiqueta pública `normal-vX.Y.Z` (encargo §17). Cambia `edition.conf` (edición=rust, clave propia) y añade `rust/` con los controladores migrados, `docs/VOLVER-A-NORMAL.md` y `docs/COMPARACION.md`.

Fuera de ambos: binarios de aura y Mu, ISO/WIM, firmware Wi-Fi/BT, calibraciones, volcados ADT, claves privadas, PDB, registros de laboratorio, el repositorio privado y su historial.

### 1.2 Qué se comparte y cómo

- Normal es el hogar canónico de `installer/{core,sim,schema,tests}` y de la parte común de `RECUPERACION.md`.
- Rust lleva una copia fijada. `SHARED.lock` anota la etiqueta de origen y el hash del árbol, y la CI falla si la copia difiere. Los cambios fluyen solo de Normal a Rust.
- Cada repositorio compila desde su propia exportación limpia, sin submódulos ni un tercer repositorio.

### 1.3 Cómo se impide mezclar ediciones

| Capa | Regla |
|---|---|
| Clave | Una clave Ed25519 por edición. El ejecutable Normal no puede validar un manifiesto Rust: falla la firma antes de leerlo. |
| Identidad | `edition` y `project` compilados en el ejecutable; el manifiesto debe coincidir. |
| Lote | Mundo cerrado: todo archivo declarado existe con su tamaño y SHA-256, y no hay ningún archivo sin declarar. |
| Firma de controladores | Una hoja de firma de prueba por edición. El manifiesto fija la huella de la hoja por paquete. |
| Edición híbrida | Cada paquete Rust declara `implementation: rust` o `normal-conserved`. Los conservados deben tener el mismo SHA-256 que en el manifiesto Normal citado. |
| Equipo | El estado local guarda edición, secuencia y resumen del manifiesto. Instalar la otra edición exige `--cambiar-edicion` y un plan de cambio. |
| Almacén | Tras instalar queda un solo paquete del proyecto por nombre de INF. N-1 se guarda exportado fuera del almacén, así el orden de preferencia de Windows no puede elegir otra edición o versión. |
| Publicación | El guion de entrega rechaza un adjunto cuyo manifiesto no sea de la edición del repositorio o cuya etiqueta no lleve su prefijo. |

### 1.4 Etiquetas y archivos de entrega (encargo §16.3 y §18)

| Repositorio | Etiqueta | Adjuntos |
|---|---|---|
| Normal | `normal-v0.1.0`, marcada preliminar | `<proyecto>-normal-macmini-m4-j773g-windows-arm64-v0.1.0.zip` · `<proyecto>-normal-v0.1.0-manifest.json` y `.json.sig` · `SHA256SUMS.txt` · `NOTAS-normal-v0.1.0.md` · `RECUPERACION-normal-v0.1.0.md` · `.cer` público de firma de prueba |
| Rust | `rust-v0.1.0`, marcada preliminar; título «Rust híbrida» si no migran todos | Lo mismo con `rust`, más `VOLVER-A-NORMAL-rust-v0.1.0.md` |

- El ZIP contiene `<proyecto>-<edición>.exe`, `manifest.json`, `manifest.json.sig`, `packages/<id>/`, `LEEME.txt`, `RECUPERACION.md`, `LICENSES/` y `NOTICE`.
- El componente de macOS se llamaría `…-macos-vX.Y.Z.dmg`. No se enlaza hasta que exista.
- Los README enlazan cada entrega por su etiqueta, nunca por `latest`.

## 2. Manifiesto autenticado [P]

### 2.1 Ejemplo

Los hashes de `apple-dart` son los del estado A (`EA:56-68`), una compilación de laboratorio. La entrega se recompila y cambiarán.

```jsonc
{
  "schemaVersion": 1,
  "kind": "windows-driver-bundle",
  "project": "<id-proyecto>",
  "edition": "normal",
  "version": "0.1.0",
  "tag": "normal-v0.1.0",
  "sequence": 1,
  "issuedAt": "<UTC ISO 8601>",
  "stability": "experimental-lab",
  "source": { "repository": "https://github.com/<prop>/<repo-normal>", "revision": "<40 hex>",
              "upstream": { "repository": "aurora-silicon/Glass", "revision": "<40 hex>" } },
  "installer": { "minimumVersion": "0.1.0" },
  "target": { "deviceIdentifier": "apple,j773g", "board": "J773gAP", "boardId": "0x2a",
              "model": "Mac16,10", "chipId": "0x8132",
              "smbios": { "systemManufacturer": "Apple Inc.", "systemProductName": "Mac mini (M4, 2024)",
                          "systemVersion": "Mac16,10", "systemSku": "Mac mini (M4, 2024) (J773g)",
                          "baseBoardProduct": "J773g" } },
  "os": { "family": "windows", "architecture": "arm64", "product": "Windows 11", "displayVersion": "26H2",
          "build": 26300, "ubrMinTested": 10251, "ubrMaxTested": 10251,
          "outsideTestedRange": "refuse", "installationType": "Client" },
  "requires": { "testSigningActive": true, "freeBytes": 67108864 },
  "signing": {
    "manifest": { "algorithm": "ed25519", "signature": "manifest.json.sig", "trustRoot": "sha256:<64 hex>" },
    "drivers":  { "kind": "authenticode-test", "rootSha256": "<hex>", "notAfter": "<fecha>", "timestamped": false } },
  "packages": [
    { "id": "apple-dart", "order": 10, "dependsOn": [], "phases": ["maintenance"],
      "implementation": "normal", "variant": "diagnostic",
      "inf": "AppleDart.inf", "class": "System", "driverVer": "12/15/2026,0.8.1.0",
      "service": "AppleDart", "startType": 3, "bootCritical": false,
      "signerLeafSha256": "<hex>",
      "devices": [ { "match": "ACPI\\NTAS0011", "tested": "ACPI\\VEN_NTAS&DEV_0011" } ],
      "files": [
        { "name": "AppleDart.inf", "role": "inf", "size": 5410,
          "sha256": "961d948872765355668efd8f28743c2ac556ad8480e19f26c80ce3b823182248" },
        { "name": "AppleDart.sys", "role": "driver", "machine": "ARM64", "size": 71616,
          "sha256": "197ca87d699df7d2fe59c898910adefe513940b8f8955c9dc8287898d4246e9e",
          "authenticodeSha256": "<hex>" },
        { "name": "AppleDart.cat", "role": "catalog", "size": 1907,
          "sha256": "8023102d99bfdaa55e4046fe2ffa23788a75d6709f4b8889c256dd4e52e205fe" } ] }
    // apple-bcm-wifi (order 30) y apple-bcm-bluetooth (40): dependsOn ["apple-dart"], resources ["wireless-firmware"]
    // aurora-bcm5776x-net (20), apple-aop-audio (50), apple-serial (60)
  ],
  "resources": [ { "id": "wireless-firmware", "kind": "user-supplied",
                   "path": "C:\\NTASI\\wireless\\manifest.json", "redistributable": false } ],
  "settings": [ { "id": "audio.speaker.ceiling", "device": "ACPI\\NTAS0081", "value": "SpeakerCeilingJ773g",
                  "type": "REG_DWORD", "default": 40, "range": [8, 200], "optIn": true } ],
  "bootTasks": [ { "id": "audio-arm", "trigger": "boot+PT45S", "principal": "SYSTEM",
                   "action": "engine:boot-apply audio",
                   "writes": [ { "device": "ACPI\\NTAS0081", "value": "T8132BootPolicy", "type": "REG_DWORD", "data": 1 } ],
                   "guards": [ "bound==manifest", "T8132RunArmed==0", "T8132StreamArmed==0" ] } ],
  "store": { "projectInfNames": ["appledart.inf", "aurorabcm5776xnet.inf", "applebcmwifi.inf",
                                 "applebcmbluetooth.inf", "appleaopaudio.inf", "appleserial.inf"],
             "historicSigners": ["<sha256 hoja CA lab 1>", "<sha256 hoja CA lab 2>"],
             "neverTouch": ["halextappleinterruptcontroller.inf"], "keepPrevious": 1 },
  "notices": [ { "id": "hal-extension", "managed": false,
                 "signerNotAfter": "2027-01-06T22:25:27Z", "bootAfterExpiry": "unmeasured" } ]
}
```

### 2.2 Campos y de dónde sale el dato

| Campo | Regla | Dato real hoy |
|---|---|---|
| `edition`, `version`, `tag` | `version` estricta `X.Y.Z` como en `O:…/InstallerVersion.swift:21-41`; la etiqueta lleva el prefijo de edición | Sin entrega aún |
| `source.revision` | 40 hex de la exportación pública | [D] no existe todavía |
| `target` | Identificador `apple,` + minúsculas y cifras, como exige `O:…/SignedSupportCatalog.swift:344-353` | [C] `N:targets/j773g/windows/profile.json:6-9`; SMBIOS en `MU/Platform/MacMini2024Pkg/GLASS-CONTRACT.md:316` y `MacMini2024.dsc:203-205` |
| `os` | `build` es puerta dura; el rango de UBR es el probado | [C] 26300.10251 (`INV:14-18`); suelo de los INF 26100 (`N:drivers/AppleAopAudio/AppleAopAudio.inx:27`); medio 9457 sin evidencia de pruebas |
| `packages[].order`, `dependsOn` | DART antes de Wi-Fi y Bluetooth; desinstalación en orden inverso | [C] `N:targets/j773g/windows/INSTALL.md:238-243`; `BGD:54-56,66-67` |
| `packages[].files[]` | `sha256` del archivo entregado; `authenticodeSha256` del PE sin firma, reproducible por terceros | [C] SHA-256 de laboratorio en `EA` |
| `variant` | `diagnostic` u `optimized`; solo se publica la variante probada en el Mac | [C] cuatro de cinco sin `/O`; tres con `DBG=1` (`BGD:39-40,49-51,62-63,73-76`) |
| `resources` | Se comprueba presencia y estructura; nunca se copia, descarga ni reporta | [C] `N:drivers/AppleBcmWifi/AppleBcmWifi.inx:160`; `N:drivers/AppleBcmBluetooth/AppleBcmBluetooth.inx:73` |
| `settings` | Ajustes posteriores, cerrados por defecto, con valor previo guardado | [C] `N:drivers/AppleAopAudio/T8132-AUDIO.md:198-209`; `AppleAopAudio.inx:3-5` |
| `bootTasks` | La tarea ejecuta el propio motor, que revalida el manifiesto | [C] hoy es un guion PowerShell: `SCR/instalar-tarea-audio.ps1:5-8`; `SCR/audio-arranque.ps1:16-21` |
| `store` | Un paquete es del proyecto si coinciden nombre de INF y hoja firmante | [C] nombres en `EA`; huellas por leer de los `.cer` |
| `notices` | Avisos con fecha que el diagnóstico muestra siempre | [C] `N:targets/j773g/windows/INSTALL.md:576-585` |

### 2.3 Firma y verificación

Firma: fuera de línea, con la clave privada Ed25519 de la edición, sobre los bytes exactos de `manifest.json` (UTF-8, sin BOM, claves ordenadas). La clave no entra en el repositorio ni en la CI.

Verificación, en este orden; cualquier fallo termina antes de la primera escritura:

1. Tamaños acotados: firma de 64 bytes exactos, manifiesto de 1 MiB como máximo.
2. Ed25519 con la raíz compilada en el ejecutable, antes de analizar el JSON.
3. JSON estricto; `schemaVersion`, `project`, `edition`, `installer.minimumVersion` y regla de `sequence` frente al estado local.
4. Mundo cerrado del lote: archivos regulares, sin puntos de reanálisis, tamaño y SHA-256.
5. Cabecera PE de cada `.sys` (ARM64) y coherencia del INF con `devices` y `driverVer`.
6. Authenticode en Windows: hoja del catálogo igual a `signerLeafSha256`, cada `.inf` y `.sys` listado en su `.cat`, firma incrustada del `.sys`.
7. Se informa aparte si el equipo confía en esa raíz. Validez criptográfica y aceptación por la política del equipo son resultados distintos (encargo §11).
8. Tras elevar, el lote se copia a una carpeta solo para administradores y se vuelve a comprobar antes de usarlo.

No hay caducidad dura: el reloj del Mac puede estar mal y la protección real es la secuencia (`O:…/SignedSupportCatalog.swift:188`).

## 3. Flujo en Windows [P]

### 3.1 Verbos

| Verbo | Privilegio | Escribe | Función |
|---|---|---|---|
| `diag` | Usuario | Nada. Salida por consola, o al archivo que el usuario indique | Inspección completa y, si hay lote, su verificación |
| `plan` | Usuario | Nada | Cambios exactos y `planDigest` |
| `install` | Confirma y eleva | Sí | Instala, actualiza o repara según el plan |
| `verify` | Usuario | Nada | Compara lo vinculado con el manifiesto activo |
| `clean` | Confirma y eleva | Sí | Limpieza del almacén |
| `rollback` | Confirma y eleva | Sí | Vuelve a N-1 |
| `uninstall` | Confirma y eleva | Sí | Retira la edición |
| `recover` | Confirma y eleva | Sí | Resuelve un diario incompleto |
| `boot-apply <perfil>` | SYSTEM, desde la tarea | Solo los valores declarados | Tarea de arranque |

Códigos de salida como en el instalador WinPE del proyecto: 0 correcto, 10–49 rechazado antes de escribir, 50–79 fallo después (`N:targets/j773g/windows/INSTALL.md:445`).

### 3.2 Diagnóstico sin escrituras

Las API concretas son propuesta y hay que validarlas en el Mac. Ninguna comprobación necesita administrador.

| Qué | Cómo | Dato de hoy |
|---|---|---|
| Modelo y placa | SMBIOS tipos 1 y 2; deben coincidir los cinco campos de `target.smbios`. Segundo factor: procesador «Apple M4» con 10 lógicos | [C] Fabricante y modelo en `INV:25-26`. Versión, SKU y placa: [C] en fuente de Mu, [I] en el Windows vivo. Mu no publica número de serie |
| Arquitectura | Máquina nativa ARM64 y proceso ARM64 sin emulación | [C] «ARM64-based PC» en `INV` |
| Compilación | `CurrentBuild`, `UBR`, `DisplayVersion`, `EditionID`, `InstallationType` | [C] `INV:14-18` |
| Firma de prueba | Consulta de solo lectura de las opciones de integridad de código | [C] «testsigning Yes» se leyó con `bcdedit`, que exige administrador (`INV:53`) |
| Secure Boot | Tres estados: activo, inactivo, variable no definida. Solo se informa | [C] no definida, 0xC0000100 (`INV:55`) |
| Confianza | Presencia de la raíz de prueba de la entrega en los almacenes de la máquina | [I] hoy hay raíces de laboratorio |
| Dispositivos | Por cada HWID: presente, lista de ID, estado y código de problema, INF vinculado, versión, fecha en UTC, servicio, y SHA-256 de los archivos del almacén frente al manifiesto | [C] seis dispositivos OK en `EA` |
| Veredicto por dispositivo | `absent`, `unbound`, `bound_manifest`, `bound_project_other`, `bound_foreign`, `problem_N`, `resource_missing` | Vocabulario de `N:targets/j773g/windows/INSTALL.md:244` |
| Almacén | Cada `oemNN.inf`: nombre original, versión, hoja firmante, si está vinculado. Clases: vigente, sustituido, del proyecto sin gestionar, ajeno | [C] 27 paquetes: 6 activos, 15 sustituidos, HAL, 2 inactivos, 3 ajenos |
| Recursos | Existencia y estructura de `C:\NTASI\wireless\manifest.json` | [C] ruta fija en los INF |
| Tareas y valores | Tareas presentes, valores declarados frente a su valor por defecto, marcas `T8132RunArmed` y `T8132StreamArmed` | [C] `SCR/audio-arranque.ps1:19` |
| Estado propio | Edición activa, secuencia, diario pendiente, cerrojo, espacio libre | Carga útil actual: 1 396 052 bytes |
| Avisos | Caducidad del firmante de la extensión HAL; política de controladores de Windows Update, solo informativa | [C] 2027-01-06 22:25:27 UTC |

El informe no incluye series, UUID, MAC, nombre de equipo ni de usuario, y omite el sufijo de instancia de PnP. El usuario lo revisa antes de guardarlo.

### 3.3 Confirmación informada y elevación

- El ejecutable se declara `asInvoker`. Diagnóstico y plan corren sin privilegios.
- Antes de elevar muestra: proyecto, edición, versión, etiqueta, revisión pública, «EXPERIMENTAL · LABORATORIO», equipo y sistema admitidos, espacio necesario y limitaciones.
- Muestra la lista exacta de cambios: paquete a paquete con versión y `oemNN`, tareas, valores de registro (anterior → nuevo) y retiradas del almacén.
- Muestra qué no se toca, el resumen de recuperación y el `planDigest`.
- El usuario escribe la edición y la versión para confirmar. Cancelar aquí o en UAC no deja ninguna escritura.
- La instancia elevada vuelve a verificar, vuelve a inspeccionar y recalcula el plan. Si el resumen no coincide con el aprobado, rechaza.

### 3.4 Ejecución y mantenimiento

Cada paso anota intención y resultado en un diario que se vuelca a disco antes de la mutación.

1. Cerrojo y diario en una carpeta solo para administradores.
2. Copia y nueva verificación del lote.
3. Exportación de los paquetes del proyecto hoy vinculados (N-1) y registro de cada valor y tarea tal como estaba, o de que no existía (precedente: `N:targets/j773g/windows/INSTALL.md:480`).
4. Por paquete, en `order`: se omite si el dispositivo falta, si falta su recurso o si ya está `bound_manifest`. Si no, se instala por la vía PnP admitida.
5. Verificación de lo vinculado por SHA-256. Si Windows mantiene otra versión o un controlador ajeno, el resultado es inválido para ese dispositivo y no se fuerza.
6. Tareas y ajustes, solo los aceptados.
7. Estado (edición, secuencia, resumen) y cierre del diario. El reinicio se propone, nunca se ejecuta solo.

Si un paso falla se compensa en orden inverso con N-1. Si la compensación falla, el diario queda abierto y solo se admite `recover`.

- **Reparación**: `install` con el mismo manifiesto; el plan contiene solo lo que difiere.
- **Actualización**: manifiesto de la misma edición con `sequence` mayor; el actual pasa a N-1.
- **Limpieza**: retira paquetes con nombre de INF y hoja firmante del proyecto que no estén vinculados, no sean el vigente ni N-1. Lista exacta y confirmación previa.
- **Desinstalación**: retira paquetes en orden inverso, tareas y valores (restaura el previo o borra si no existía). No toca certificados ni la firma de prueba.
- **Vuelta atrás**: retira N del almacén, repone N-1 desde la copia exportada y verificada, y comprueba lo vinculado.
- **Recuperación manual**: la guía documenta el equivalente con `pnputil /delete-driver oemNN.inf /uninstall`, por si el ejecutable no puede usarse.

### 3.5 Lo que no hace nunca

- Activar o desactivar la firma de prueba; leer o escribir el BCD.
- Cambiar Secure Boot, integridad de memoria o cualquier política de integridad de código.
- Operar sobre discos, particiones o volúmenes, o elegirlos.
- Instalar, sustituir o retirar la extensión HAL u otro componente crítico de arranque.
- Importar certificados raíz en silencio.
- Cambiar la política de Windows Update.
- Usar red, enviar telemetría o descargar una versión flotante.
- Tocar paquetes ajenos. En el almacén hay un `appleusb.inf` de Apple con firma WHCP (`EA:257-260`); por eso se identifica por nombre exacto y firmante, no por subcadena ni por proveedor.
- Forzar un controlador contra el orden de preferencia de Windows.
- Reiniciar sin pedirlo, o seguir tras un diario ambiguo.

Dos guardas de compilación lo sostienen, al estilo de `N:targets/j773g/windows/tools/build-disktool.sh:46-85`: la tabla de importaciones no puede contener bibliotecas de red, y el código no puede nombrar IOCTL de disco ni API de BCD.

## 4. Construcción reproducible y firma

### 4.1 Hoy [C]

- `build-glass-driver.ps1` cubre cinco controladores (`BGD:5`). AppleSerial y la extensión HAL instalados vienen de macOS.
- Rutas de usuario y huella del certificado fijadas en el guion (`BGD:7-9,13`).
- Salida en carpeta con marca de tiempo, con `/debug:full` y ruta de PDB dentro de ella (`BGD:95,113`): el hash cambia en cada compilación. `/timestamp:0` ya está.
- La versión llega por parámetro (`BGD:116-118`). Las fuentes aún dicen 0.8.0.0, 0.1.0.0, 0.33.0.0 y 0.149.0.0; lo instalado es 0.8.1.0, 0.1.1.0, 0.33.2.0 y 0.149.2.0.
- Firma sin sello de tiempo y sin InfVerif (`BGD:146-152`).

### 4.2 Propuesta [P]

1. Guion versionado en el repositorio, ampliado a todos los paquetes de la entrega, que toma `DriverVer` y fuentes de `packages.lock.json`.
2. Compilación desde `git archive` de la etiqueta en una ruta neutra y corta, con salida determinista.
3. Remapeo de rutas de fuente y de PDB. Los PDB no se publican. Opciones exactas por validar con el clang fijado.
4. `toolchain.lock.json`: una sola versión de LLVM (el Mac tiene 23.1.6 [I], el portátil 23.1.7 [C]) y los NuGet 26100.6584 con su SHA-256.
5. Dos etapas. A: compilación sin firma, reproducible por cualquiera, con `BUILD-INFO.json`. B: estación de firma, que comprueba esos hashes y ejecuta `makecat` y `signtool`.
6. El manifiesto guarda el hash del PE sin firma y el del archivo entregado. El `.cat` no se espera reproducible bit a bit [I].
7. InfVerif como puerta. Los INF de Wi-Fi y Bluetooth no tienen `Provider` en `[Version]` (`N:drivers/AppleBcmWifi/AppleBcmWifi.inx:3-16`).
8. Análisis de privacidad sobre cada `.sys`, el ejecutable y el ZIP antes y después de firmar.
9. ZIP determinista: entradas ordenadas y fecha fija.

Requisitos que quedan:
- Un Windows con el LLVM fijado y los NuGet WDK/SDK, que obtiene quien compila y no se redistribuyen. No hace falta Visual Studio, MSBuild ni EWDK.
- El Mac para la validación en hardware.
- Las dos claves, fuera de línea.

Opcional: compilación cruzada sin firma en Linux o en CI, sin secretos, para demostrar la reproducibilidad. Glass ya compila así en macOS (`N:drivers/AppleAopAudio/build-macos.sh:98`); en Linux no está probado [D].

### 4.3 Firma de prueba

| Hecho | Implicación |
|---|---|
| [C] Dos CA de laboratorio en el almacén: 12 paquetes «Aurora J773g Windows test» y 7 «Aurora J773g Driver Test Signing» (`INV`, recuento de firmantes) | La entrega usa una sola identidad comunitaria nueva, con nombre propio y sin «Aurora». Las dos antiguas solo figuran en `store.historicSigners` para limpiar. |
| [C] La CA de macOS vale de 2000 a 2099 (`N:targets/j773g/windows/tools/package-drivers.sh:15-16`). [I] La creada en Windows vale cinco años (/home/deck/dualbootm4-tareas/windows-compartido/RESPUESTA-NIC-20261215.md:36-45) | Sin sello de tiempo, una firma deja de validar cuando caduca su certificado. Conviene una validez larga. |
| [C] Las claves privadas no están en el portátil (/home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:523) | Publicar solo `.cer` y huella. Quien confíe en esa raíz confía en todo lo que firme su titular; la confirmación informada lo dice. |
| [C] La instalación silenciosa por PnP exige la raíz en los almacenes de la máquina y la firma de prueba ya activa | El instalador lo comprueba y rechaza un equipo no preparado. La guía explica los pasos manuales. |
| [C] La extensión HAL va firmada con el certificado OEM HAL de prueba del WDK, válido hasta el 2027-01-06 22:25:27 UTC; el guion se niega a firmar después (`package-drivers.sh:50-54,231-234`). [D] No se sabe si winload comprueba la caducidad | La v0.1 no gestiona la extensión HAL: solo la diagnostica y avisa con fecha. Hay que medir el arranque antes de esa fecha con `--aichal skip` preparado (`N:targets/j773g/windows/INSTALL.md:525,585`). |

## 5. Pruebas de aceptación

Resultados con el vocabulario del encargo: aprobado, fallido, pendiente, no observable, no aplica.

| Caso | Comprobación y resultado esperado | Host con simulación | Exige el Mac |
|---|---|---|---|
| Flujo correcto | Plan esperado, diario completo, lo vinculado coincide por hash | Perfil J773g derivado del estado A | Instalación real, reinicio y `verify` |
| Diagnóstico sin escrituras | Cero escrituras | Contador de la plataforma simulada y guarda estática | Instantánea antes y después de almacén, registro, tareas y carpeta de estado |
| Modelo equivocado | Rechazo antes de pedir privilegios | Perfiles: J773s («Mac mini (M4 Pro, 2024)», `O:…/MacModelNames.swift:100`), PC ARM64 genérico, coincidencia parcial, SMBIOS ausente | No |
| Arquitectura incorrecta | Rechazo | Máquina nativa no ARM64, proceso emulado, `.sys` de otra arquitectura | No |
| Windows no admitido | Rechazo, o aviso según la política elegida | Otras compilaciones, UBR bajo el mínimo o sobre el máximo, WinPE, Server | No |
| Paquete alterado | Rechazo sin escrituras | Un byte cambiado, truncado, archivo sin declarar, ruta con `..`, enlace | No |
| Firma inválida | Rechazo | Firma del manifiesto corta, ausente, de otra clave o de la otra edición | Catálogo o hoja incorrectos: necesita la criptografía de Windows; es de solo lectura |
| Recurso ausente | Wi-Fi y Bluetooth quedan `resource_missing`; el resto sigue | Perfil sin la carpeta de firmware | Solo lectura |
| Espacio insuficiente | Rechazo previo, y compensación si ocurre a mitad | Espacio libre bajo el umbral; error inyectado | No |
| Cancelación | Cero escrituras antes del primer paso | Cada punto de confirmación | Rechazo de UAC, manual |
| Interrupción | El estado final es el anterior o el nuevo, nunca mixto; un diario ambiguo bloquea | Caída inyectada tras cada paso, de forma exhaustiva | Una o dos terminaciones forzadas representativas, con el usuario presente |
| Reinstalación | Segunda ejecución sin cambios; el almacén no acumula | Sí | Sí |
| Recuperación | `rollback`, `uninstall` y la vía manual dejan el estado previsto | Lógica y diario | Una vez cada una, con reinicio |
| Almacén apilado real | La limpieza lista exactamente 15 paquetes y nunca `oem1`, `oem3`, `oem7`, `oem8`, `oem9`, `oem10` | Perfil del estado A | Ejecución con permiso del usuario |
| Edición cruzada | Rechazo sin `--cambiar-edicion` | Sí | Transición Normal → Rust → Normal, con copia recuperable |
| Después de reiniciar | Edición activa, imagen, almacenamiento, entrada, red y audio | No | Sí. Aceleración gráfica: no aplica en v0.1, no hay controlador gráfico en el manifiesto |

- Las pruebas de host siguen el patrón que el árbol ya usa: rechazos que dejan el destino idéntico y mutación de cada comprobación (`N:targets/j773g/windows/tests/host/hostinstall-refusals.py:10`; `mutate-hostinstall.py:8`).
- La simulación no acredita hardware.
- El portátil tiene `/home` al 99 %; las pruebas deben ser pequeñas y escribir en tmpfs.

## 6. Lenguaje y tecnología

**Normal: C11, sin CRT, con clang-cl y lld-link.**
- Es la cadena que ya compila los controladores. El árbol tiene un precedente exacto: `aurora-j773g-disks.exe`, consola ARM64 sin CRT con guarda estática (`N:targets/j773g/windows/tools/build-disktool.sh:3,42-50`).
- El núcleo portátil se prueba en host con ASan y UBSan, como los núcleos de los controladores.
- El árbol ya trae un SHA-256 portátil con pruebas y un analizador de manifiesto JSON en C (`N:drivers/AppleBcmWifi/AppleBcmWifiCore.h:1617-1635,1640-1710`).
- La verificación Ed25519 se incluye como código propio de solo verificación, con los vectores de RFC 8032. No se sabe si CNG la ofrece en esta compilación [D].
- Interfaz de consola en español e inglés. Sin GUI en la v0.1.
- PowerShell no: los guiones actuales dependen de texto traducido (`INV:56-66`) y de `-ExecutionPolicy Bypass` (`SCR/instalar-tarea-audio.ps1:5`).
- .NET no: añade un entorno de ejecución y una cadena que el proyecto no tiene.
- Swift no: el motor original está ligado a macOS y condicionado con `#if os(macOS)`.
- Por comprobar: si el Windows del Mac tiene el NuGet `windows-sdk-cpp-arm64`, con las bibliotecas de modo usuario que usa `build-disktool.sh:14` [D].

**Rust: el mismo motor en C, copia fijada de Normal.**
- Un solo motor cualificado y formatos idénticos de diario y estado hacen viable la transición entre ediciones.
- Un instalador en Rust no cuenta como controlador en Rust (encargo §17).
- Como piloto opcional de menor riesgo: reescribir en Rust el verificador de entregas de host, con pruebas de equivalencia frente al núcleo en C.
- Hoy no hay destino Rust para Windows ARM64 ni crates en el proyecto (/home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:444).

## Hallazgos
- [confirmado] **El instalador original no tiene motor para Windows** — aurora-installer (main 75eeb66) es una app nativa de macOS en Swift que instala Linux. Declara la familia de destino `windows` como punto de extensión, pero ningún destino la usa y no hay código de NTFS, WinPE, DISM, BCD ni PnP.
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer/README.md:3; macOS/Sources/AuroraAppleInstallerApp/Flavour/InstallerFlavour.swift:6-12 y :35; macOS/docs/making-a-flavour.md:22. Búsqueda de ntfs|bootmgfw|winpe|pnputil|testsigning|bcdedit|.wim|dism en todo el clon: solo coincidencias de «dismiss».
  - Implicación: «Usarlo como base para Windows» significa hoy heredar su contrato (firma, catálogo, plan, diario, simulación) y, más adelante, bifurcar la app de macOS añadiendo un destino `.windows`. El ejecutable de mantenimiento de Windows es código nuevo.
- [confirmado] **El original admite apple,j773g solo como experimental** — J773g figura en la lista de modelos admitidos con un aviso de «experimental, not yet booted by the Aurora team», y tiene receta de firmware de radio («sakhalin») y datos de placa (J773gAP, board-id 0x2a, chip 0x8132).
  - Evidencia: ref/aurora-installer/macOS/scripts/supported-models.json:44 y :79; macOS/Sources/AuroraInstallerUXCore/ExperimentalMac.swift:55; MacModelNames.swift:95; macOS/Sources/AuroraFirmware/Resources/radio-firmware/index.json:51; macOS/scripts/board-launch-builds.json:671-683.
  - Implicación: El futuro componente de macOS puede reutilizar la admisión del modelo, el aviso y la extracción local de firmware. Nada de eso está probado para Windows.
- [desconocido] **Ramas de J773G del original sin evaluar** — El clon solo contiene main. No se sabe qué aportan las ramas remotas con trabajo provisional de J773G.
  - Evidencia: `git branch -a` en /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer: main y origin/main únicamente. Esta tarea no permite red.
  - Implicación: Antes de fijar la revisión base del componente de macOS hay que leer esas ramas.
- [confirmado] **Contrato de confianza del original** — El catálogo se firma con Ed25519 en archivo separado de 64 bytes y se verifica sobre los bytes exactos antes de decodificar. Exige esquema 5 y secuencia mayor que cero, y rechaza retroceso, suelo de compilación y secuencia reutilizada. Un catálogo sellado ausente o dañado falla en local sin descargar.
  - Evidencia: ref/aurora-installer/macOS/Sources/AuroraAppleInstaller/SignedSupportCatalog.swift:154,168,174,188; AppleInstallerTrustCore.swift:92-135 y :281-288; macOS/Packaging/README.md:49 y :60; macOS/Release/README.md:3; macOS/scripts/catalog-signing.swift:14-17.
  - Implicación: El manifiesto de controladores puede usar la misma primitiva y los mismos nombres de campo, y servir después como metadatos del destino Windows del componente de macOS.
- [confirmado] **Ensayo con máquinas grabadas en el original** — El original reproduce perfiles de máquinas reales, sin series ni UUID, por su inspección y planificación, y compara con una matriz esperada. La simulación está excluida de los binarios de entrega y se declara que no acredita hardware.
  - Evidencia: ref/aurora-installer/macOS/Sources/AuroraAppleInstaller/NativeInstallerDryRun.swift:6-20; .github/workflows/installer-conformance.yml:3-7; macOS/test/conformance/import-machine-profile.py:4-7; macOS/Development/Simulation.md:13 y :71.
  - Implicación: Es el patrón para automatizar en host los casos de rechazo. El estado A sirve de primer perfil.
- [confirmado] **Datos de plataforma para identificar el Mac desde Windows** — Mu publica en SMBIOS el producto «Mac mini (M4, 2024)», la versión «Mac16,10» leída del ADT, el SKU con «(J773g)» y la placa «J773g», sin número de serie. El inventario del Windows vivo muestra fabricante «Apple Inc.» y modelo «Mac mini (M4, 2024)». Versión, SKU y placa no figuran en ese inventario.
  - Evidencia: /home/deck/dualbootm4-build/work/DualBootM4/mu/Platform/MacMini2024Pkg/GLASS-CONTRACT.md:316; MacMini2024.dsc:203-205; /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:25-26.
  - Implicación: La puerta de modelo puede exigir los cinco campos sin leer ningún identificador único. Falta una lectura de solo lectura en el Mac para confirmar los tres campos restantes. La puerta evita errores, no a un adversario: una máquina virtual puede imitar esas cadenas.
- [confirmado] **Estado A: 6 paquetes activos y 27 en el almacén** — Los seis paquetes activos del proyecto suman 1 396 052 bytes. En el almacén hay 27: 6 activos, 15 versiones sustituidas (11 de audio y 4 antiguas de red, DART, Wi-Fi y Bluetooth), la extensión HAL, 2 inactivos (AppleAgxWddm 0.1.900.0 y AppleDisplayExt 0.1.22.0) y 3 ajenos (appleusb.inf de Apple, prnms009.inf y Voice Clarity de Microsoft).
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/estado-A-manifiesto-20261217.json, recuento con un guion de solo lectura; appleusb.inf en :257-260.
  - Implicación: La limpieza debe listar exactamente esos 15 y no tocar los otros 6. Identificar por subcadena «apple» o por proveedor borraría un paquete de Apple con firma WHCP.
- [confirmado] **El manifiesto del estado A no sirve como formato de entrega** — Todos los paquetes del proyecto tienen `firmante: null`. AppleSerial aparece con fecha 2026-01-07 como activo y 2026-08-01 en el almacén, cuando su INF dice 08/01/2026. Wi-Fi y Bluetooth tienen proveedor vacío porque sus INF no llevan `Provider` en `[Version]`. Además está desfasado: registra audio 0.2.13.14 y el registro del proyecto dice que hoy está instalado 0.2.13.17.
  - Evidencia: estado-A-manifiesto-20261217.json:46,79,112,145,178,211 (firmante); :210 frente a :243 (fecha); :108 y :141 (proveedor); normal/Glass/drivers/AppleSerial/AppleSerial.inx:13; drivers/AppleBcmWifi/AppleBcmWifi.inx:3-16; /home/deck/dualbootm4-tareas/encargo/REGISTRO.md (bitácora del 18-dic 00:45Z).
  - Implicación: El generador debe leer fechas en UTC por API y el firmante del catálogo. El proveedor no vale como criterio de pertenencia. InfVerif debe pasar sobre esos dos INF antes de publicar.
- [confirmado] **La salida de pnputil está traducida y mal codificada** — El inventario recoge etiquetas en español y caracteres rotos («Versi¾n del controlador»).
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:56-66.
  - Implicación: El instalador no debe analizar texto de herramientas. Debe consultar PnP por API, como ya pide el propio proyecto («PnP directo, sin texto traducido», normal/Glass/targets/j773g/windows/INSTALL.md:255).
- [confirmado] **La compilación actual de los .sys no es reproducible ni publicable** — El guion cubre cinco controladores, lleva rutas de usuario y la huella del certificado, escribe en una carpeta con marca de tiempo con `/debug:full` y ruta de PDB dentro de ella, firma sin sello de tiempo y no ejecuta InfVerif. Cuatro de los cinco se compilan sin optimización y tres con `DBG=1`. Ya usa `/timestamp:0`.
  - Evidencia: /tmp/claude-1000/s/364554157834/scratchpad/bgd.ps1:5,7-9,13,39-40,49-51,62-63,73-76,85,95,113,146-152.
  - Implicación: Hace falta una ruta neutra, salida determinista, remapeo de rutas, herramientas fijadas y separar compilación sin firma de firma. La variante publicada debe declararse en el manifiesto.
- [confirmado] **Las versiones instaladas no están en las fuentes** — Los INF del árbol Normal dicen 0.8.0.0 (DART), 0.1.0.0 (red), 0.33.0.0 (Bluetooth) y 0.149.0.0 (Wi-Fi). Lo instalado es 0.8.1.0, 0.1.1.0, 0.33.2.0 y 0.149.2.0, porque la versión se pasa por parámetro al compilar. AppleSerial y la extensión HAL no los compila ese guion.
  - Evidencia: normal/Glass/drivers/AppleDart/AppleDart.inx:56; AuroraBcm5776xNet/AuroraBcm5776xNet.inx:19; AppleBcmBluetooth/AppleBcmBluetooth.inx:14; AppleBcmWifi/AppleBcmWifi.inx:14; estado-A-manifiesto-20261217.json:44,77,110,143; bgd.ps1:5 y :116-118.
  - Implicación: `DriverVer` debe salir de un archivo versionado. AppleSerial necesita portar su receta para entrar en la entrega.
- [confirmado] **Tarea de arranque y valores de registro actuales** — La tarea «DualBootM4 Audio» corre como SYSTEM 45 s después del arranque y lanza PowerShell con `-ExecutionPolicy Bypass`. El guion escribe `T8132BootPolicy=1` en los parámetros del dispositivo ACPI NTAS0081 y lo reinicia, salvo que la versión no sea la esperada o existan las marcas `T8132RunArmed` o `T8132StreamArmed`. Registra en C:\ProgramData\DualBootM4.
  - Evidencia: /tmp/claude-1000/s/364554157834/scratchpad/instalar-tarea-audio.ps1:4-8; /tmp/claude-1000/s/364554157834/scratchpad/audio-arranque.ps1:7-9,16,19-21.
  - Implicación: En la entrega, la tarea debe ejecutar el motor, cuyo hash cubre el manifiesto, y la guarda debe ser «lo vinculado coincide con el manifiesto», no un patrón de versión escrito a mano.
- [confirmado] **Audio: puertas cerradas por defecto, valores de laboratorio abiertos** — Los valores del altavoz son del nodo de dispositivo y la instalación no los escribe: permiso 0, audible 0, techo 40 (rango 8–200) y DAC −12. El laboratorio usa techo 9 y refuerzo de jack 19. La compilación de laboratorio define la autorización de salida del altavoz en tiempo de compilación.
  - Evidencia: normal/Glass/drivers/AppleAopAudio/AppleAopAudio.inx:3-5; T8132-AUDIO.md:198-209; bgd.ps1:76; /home/deck/dualbootm4-tareas/encargo/REGISTRO.md (decisiones del 17-dic).
  - Implicación: El manifiesto separa lo que instala el INF de los ajustes opcionales, que van cerrados por defecto y con su valor previo guardado. Los valores por defecto públicos son decisión del usuario.
- [confirmado] **Wi-Fi y Bluetooth dependen de firmware local no redistribuible** — Los INF fijan la ruta C:\NTASI\wireless (manifiesto y blobs). Ambos controladores usan el cliente de DART. El árbol ya trae un SHA-256 portátil y un analizador de manifiesto JSON en C con pruebas de host.
  - Evidencia: normal/Glass/drivers/AppleBcmWifi/AppleBcmWifi.inx:160; AppleBcmBluetooth/AppleBcmBluetooth.inx:73; bgd.ps1:54-56 y :66-67; drivers/AppleBcmWifi/AppleBcmWifiCore.h:1617-1635 y :1640-1710; tests/AppleBcmWifiSha256Tests.c y AppleBcmWifiManifestTests.c.
  - Implicación: El manifiesto declara el recurso como aportado por el usuario y la dependencia de DART. El instalador solo comprueba presencia y estructura. Hay código MIT del mismo árbol reutilizable en el núcleo.
- [confirmado] **Los seis controladores son de inicio bajo demanda** — Los seis INF declaran `StartType = 3`.
  - Evidencia: normal/Glass/drivers/AppleDart/AppleDart.inx:87; AuroraBcm5776xNet/AuroraBcm5776xNet.inx:71; AppleBcmBluetooth/AppleBcmBluetooth.inx:92; AppleBcmWifi/AppleBcmWifi.inx:183; AppleAopAudio/AppleAopAudio.inx:53; AppleSerial/AppleSerial.inx:74.
  - Implicación: Ninguno es crítico de arranque, lo que acota el riesgo del instalador. Un controlador que falle al iniciar su dispositivo durante el arranque sí puede provocar caídas repetidas; la guía de recuperación debe cubrirlo.
- [desconocido] **Extensión HAL: caducidad a 20 días y comportamiento sin medir** — La extensión HAL 1.0.0.7 se enlaza por OSEDB y va firmada con el certificado OEM HAL de prueba del WDK, válido hasta el 2027-01-06 22:25:27 UTC y sin sello de tiempo. El guion de empaquetado se niega a firmar después de esa fecha. No se sabe si winload comprueba la caducidad.
  - Evidencia: normal/Glass/drivers/AicHal/HalExtAppleInterruptController.inf:11 y :41; targets/j773g/windows/INSTALL.md:576-585 y :525; tools/package-drivers.sh:50-54 y :227-234.
  - Implicación: El instalador v0.1 no debe instalar ni sustituir la extensión HAL: solo diagnosticarla y avisar con fecha. La medición exige el Mac, al usuario presente y la alternativa `--aichal skip` preparada, antes del 6 de enero.
- [confirmado] **Dos CA de laboratorio con nombres que sugieren origen oficial** — El inventario cuenta 12 paquetes firmados por «Aurora J773g Windows test», 7 por «Aurora J773g Driver Test Signing» y 1 por el certificado HAL del WDK. Los INF declaran «Aurora Silicon» como proveedor. Las claves privadas no están en el portátil.
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt (recuento de «Nombre del firmante»); normal/Glass/drivers/AppleAopAudio/AppleAopAudio.inx:104-105; /home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:523 y :563.
  - Implicación: La entrega necesita una sola identidad comunitaria nueva con nombre propio. Las dos antiguas solo sirven para reconocer paquetes que limpiar.
- [inferido] **Validez del certificado creado en Windows** — Las instrucciones con las que se creó piden cinco años de validez y lo importan en Root y TrustedPublisher. No se han leído las propiedades reales del certificado.
  - Evidencia: /home/deck/dualbootm4-tareas/windows-compartido/RESPUESTA-NIC-20261215.md:36-45.
  - Implicación: Las firmas van sin sello de tiempo y dejan de validar al caducar el certificado. El certificado de la entrega debe tener una validez larga y declarada.
- [confirmado] **Precedentes en el árbol Normal para el ejecutable y sus pruebas** — Existe una herramienta de consola ARM64 en C sin CRT, compilada con clang-cl y lld-link y el SDK de NuGet, con comprobación de importaciones y guarda estática de operaciones prohibidas. Existen pruebas de host de rechazos, que exigen el destino idéntico byte a byte, y una pasada de mutación sobre cada comprobación.
  - Evidencia: normal/Glass/targets/j773g/windows/tools/build-disktool.sh:3,42-50,55-85; tests/host/hostinstall-refusals.py:3-26; tests/host/mutate-hostinstall.py:3-11.
  - Implicación: La edición Normal puede escribir su ejecutable en C con la cadena ya usada y el mismo estilo de pruebas, sin dependencias nuevas.
- [confirmado] **La instalación de laboratorio cambió la política de arranque** — El instalador WinPE del proyecto deja `testsigning on`, `recoveryenabled No` y `bootstatuspolicy IgnoreAllFailures`, y registra la tarea de laboratorio `J773gBootEvidence`, que escribe en la ESP.
  - Evidencia: normal/Glass/targets/j773g/windows/INSTALL.md:427 y :439.
  - Implicación: El instalador público no reproduce nada de eso. La guía de recuperación no puede apoyarse en el entorno de recuperación de Windows, que quedó desactivado en esa instalación.
- [confirmado] **Solo hay evidencia de una compilación de Windows** — El Windows vivo es 26300 con UBR 10251. Los INF admiten desde 26100. El medio de instalación era 26300.9457 y no consta por qué cambió ni con qué UBR se probó cada controlador.
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:14-18; normal/Glass/drivers/AppleAopAudio/AppleAopAudio.inx:27; normal/Glass/targets/j773g/windows/profile.json:20.
  - Implicación: El rango probado del manifiesto es hoy un único valor. Como Windows Update sigue moviendo el UBR, hay que decidir la política ante revisiones no probadas.
- [confirmado] **Alcance real de la entrega** — Windows solo arranca en el Mac con el portátil conectado, y los tres árboles de trabajo están en commits locales que no existen en ninguna rama remota. Un instalador de controladores solo sirve a quien ya arranca Windows en un J773g.
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:346, :389 y :431.
  - Implicación: La entrega debe decirlo en el README y en la confirmación informada. Sin publicar las fuentes de la cadena de arranque, nadie fuera del laboratorio puede cumplir el requisito previo.
- [desconocido] **Datos que faltan para cerrar la elección técnica** — No se sabe si CNG ofrece Ed25519 en esta compilación, si el Windows del Mac tiene el NuGet con las bibliotecas ARM64 de modo usuario, ni si la compilación cruzada de los .sys funciona en Linux.
  - Evidencia: Sin acceso al Mac ni a red en esta tarea. bgd.ps1:14-15 solo nombra dos paquetes NuGet; build-disktool.sh:14 usa un tercero. /home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:492 recoge el estado de herramientas del 16-dic como inferido.
  - Implicación: El diseño no depende de CNG, porque incluye su propia verificación. Los otros dos puntos se resuelven con una consulta de solo lectura en el Mac y una prueba en una máquina con espacio.
- [confirmado] **No hay cadena Rust para Windows en el proyecto** — No hay controladores de Windows en Rust, ni el destino aarch64-pc-windows-msvc, ni crates de windows-drivers-rs, ni red en el portátil.
  - Evidencia: /home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:444.
  - Implicación: Reescribir el motor en Rust añadiría una cadena nueva sin acercar el requisito de «controladores Rust». Conviene reutilizar el motor en C en la edición Rust.
- [confirmado] **Licencias y puerta de distribución binaria** — El original es MIT con tres avisos de copyright distintos. Glass exige, antes de distribuir un controlador, inventario de lo enlazado, correspondencia con fuente y licencia, y exclusión de archivos de Microsoft y firmware de Apple; declara que ninguna imagen combinada ha pasado esa puerta.
  - Evidencia: ref/aurora-installer/LICENSE:1; macOS/LICENSE:1; macOS/image-builder/LICENSE:1-3; normal/Glass/LICENSES.md:69-82.
  - Implicación: El manifiesto y `BUILD-INFO.json` cubren el inventario y los hashes. Falta revisar las condiciones del WDK sobre las bibliotecas estáticas que se enlazan en cada .sys.

## Decisiones para el usuario
- Alcance de la primera entrega Normal: confirmar «instalador de controladores para Windows ARM64 existente en Mac mini M4 (J773g)», experimental y de laboratorio, y que el README diga que hoy exige arrancar con un segundo equipo.
- Cuenta propietaria, nombres de los dos repositorios, nombre público del proyecto (hoy «DualBootM4» en rutas y tareas) e identidad de publicación.
- Uso del nombre «Aurora»: mantener «Aurora Silicon» como proveedor en los INF o cambiarlo por el nombre comunitario, conservando la atribución en NOTICE. Recomiendo cambiarlo.
- Destino publicado: confirmar Windows 11 ARM64 26H2 (compilación 26300) y la política ante un UBR fuera del rango probado: rechazar, o avisar y exigir reconocimiento expreso. Recomiendo rechazar, con una opción de laboratorio explícita.
- Clave Ed25519 del manifiesto: una por edición (recomendado) o una común, quién la custodia y dónde. Nunca en el repositorio, en la CI ni en el Windows del Mac.
- Certificado comunitario de firma de prueba: crear una CA nueva única con una hoja por edición, su validez y quién guarda la clave. Decidir si la descarga lleva los .sys ya firmados con ella (recomendado) o si se exige firma local por cada usuario, cuya viabilidad no está verificada.
- Confianza en el certificado: si el instalador puede ofrecer, con confirmación propia, importarlo en los almacenes de la máquina, o si debe limitarse a rechazar equipos no preparados y remitir a la guía. Recomiendo lo segundo.
- Extensión HAL: autorizar, estando presente y antes del 2027-01-06, la medición del arranque con fecha posterior a la caducidad, con `--aichal skip` preparado. Aceptar que la v0.1 solo la diagnostique.
- Paquetes de la v0.1: los seis activos (AppleSerial exige portar su receta de compilación) o un subconjunto. AppleAgxWddm y AppleDisplayExt quedan fuera.
- Audio: si AppleAopAudio entra pese a la procedencia declarada de parte de sus datos; si el binario público lleva compilada la salida del altavoz; y si los valores por defecto son los conservadores (puertas cerradas, techo 40) o los del laboratorio (techo 9, refuerzo 19). Recomiendo los conservadores, con activación expresa.
- Variante publicada: la de diagnóstico, que es la probada, o una optimizada, que obliga a repetir las pruebas de hardware.
- Cadena de arranque: si la entrega incluye las fuentes de aura y Mu del proyecto (sin binarios) para que el requisito previo sea reproducible, o si solo se documentan sus revisiones.
- Dónde se compila la entrega: el Windows del Mac desde un checkout limpio en ruta neutra, o además una compilación cruzada sin firma en otra máquina o en CI. El portátil no tiene espacio.
- Autorización y ventana en el Mac para las pruebas de aceptación: instalar, desinstalar, reiniciar, interrumpir, y limpiar las 15 versiones sustituidas del almacén. Decidir qué hacer con los dos paquetes inactivos de GPU y pantalla.
- Versión inicial y marca de la entrega: propongo `normal-v0.1.0`, publicada como preliminar.
- Edición Rust: usar el mismo motor en C como copia fijada desde Normal (recomendado) o reescribirlo en Rust; y si el repositorio Rust se crea importando el historial de Normal hasta la etiqueta.


# VERIFICACIÓN ADVERSARIAL (wf_b943c0c4-f5c, leída 18-dic 04:58Z)

Veredicto: el diseño sirve como base y sus hechos resisten la comprobación, pero hay que corregir trece puntos antes de implementarlo. Nada está implementado ni probado. Mi revisión fue de solo lectura, sin red y sin tocar el Mac.

QUÉ QUEDA CONFIRMADO
- Los 25 hallazgos se sostienen con evidencia propia. La única excepción es la validez del certificado creado en Windows, que sigue sin leer.
- El instalador original (main 75eeb66) es una app solo para macOS que instala Linux: Package.swift admite únicamente macOS 15 y 139 de sus 259 fuentes Swift van bajo `#if os(macOS)`. No trae código de Windows.
- Heredar su contrato y escribir en C el ejecutable de Windows es la lectura viable de «usarlo como base». Es una interpretación, y debe confirmarla el usuario.
- El diseño respeta las prohibiciones del encargo: no activa la firma de prueba, no toca BCD ni discos, no importa certificados en silencio y no publica material vedado.

CORRECCIONES AL DISEÑO
1. Base de Normal sin fijar. La carpeta /home/deck/dualbootm4-tareas/encargo/normal/Glass ya no está en normal/j773g (17554f13): durante esta revisión pasó a normal/j773g-upstream (299dd622), la fusión con upstream que nadie ha compilado ni instalado. Las citas del diseño valen para 17554f13 y deben fijarse por commit.
2. Regla de DriverVer. En la rama fusionada, Wi-Fi y Bluetooth llevan 12/12/2026 (0.150.0.0 y 0.35.0.0), fecha anterior a lo instalado (12/15 y 12/16). Windows desempata por fecha y luego por versión, así que conservaría los paquetes de laboratorio. Cada entrega debe sellar un DriverVer posterior a todo lo instalado y único por contenido; el propio árbol documenta esa trampa en drivers/AppleSerial/AppleSerial.inx:8-12.
3. Contrato heredado, no formato. El verificador original exige esquema 5 y una lista `models` (SignedSupportCatalog.swift:168 y :389-396), así que no aceptaría este manifiesto. Se comparten las primitivas: firma Ed25519 separada, verificación antes de analizar y secuencia. «Sin descargas» solo existe en su modo offline opcional (macOS/Packaging/README.md:46-60).
4. Tarea de arranque. El INF instala BootPolicy=3 (solo sonda) y el controlador vuelve a 3 en el primer arranque del dispositivo tras cada inicio (T8132-AUDIO.md:105-110). Sin la tarea no hay audio, y lo esencial de la tarea es escribir 1 y reiniciar el dispositivo. El ejemplo de `bootTasks` solo declara la escritura. El motor que la tarea ejecuta como SYSTEM debe quedar instalado en una carpeta que los usuarios no puedan escribir, y figurar en el plan y en la desinstalación.
5. Arquitectura incorrecta. Un ejecutable ARM64 no se carga en Windows x64: lo rechaza el sistema, no el instalador. O se documenta así, o se añade un lanzador x86 mínimo.
6. Interrupción. No se puede prometer «nunca mixto»: PnP no es transaccional entre paquetes, las sesiones se cortan a las 12 h y un WDT puede perder lo escrito en NTFS en los minutos previos. El motor debe vaciar el volumen al cerrar cada fase y, al reanudar, creer al estado real de PnP antes que al diario.
7. Guardas de compilación. La tabla de importaciones no prueba nada: la herramienta precedente carga cfgmgr32 en ejecución, y la verificación Authenticode de Windows puede salir a la red por su cuenta. Hace falta una lista cerrada de bibliotecas, vetar la creación de procesos, pedir verificación solo con caché y medirlo.
8. Firma.
   - No se define cómo se firma ni cómo se verifica el propio ejecutable, que el encargo pide comprobar por separado. SHA256SUMS.txt tampoco va firmado.
   - La «estación de firma» no existe fuera del Windows del Mac: el portátil no tiene makecat, signtool, osslsigncode ni espacio.
   - Hay que publicar raíz y hoja; el almacén de editores de confianza recibe la hoja.
9. Rango de Windows. Con UBR 10251 a 10251 y rechazo, la entrega solo se instalaría en ese Windows exacto; Microsoft ya va por 10253. Recomiendo puerta dura por compilación (26300) y, para un UBR no probado, aviso con reconocimiento expreso que quede en el informe. La decisión es del usuario.
10. Edición híbrida. «Mismo SHA-256 que Normal» y «una hoja por edición» no caben a la vez. O los paquetes conservados van idénticos y firmados con la hoja de Normal, o se refirman y se comparan por el hash del PE sin firma.
11. Privilegios y canal. «Ninguna comprobación necesita administrador» está sin medir. El laboratorio trabaja por SSH, donde la sesión ya está elevada y no hay UAC: falta un modo no interactivo con confirmación por `planDigest`.
12. Pruebas.
   - Falta una tercera categoría, «otro Windows ARM64 o una VM», para probar el binario real con modelo, arquitectura o compilación equivocados. El portátil no tiene Wine ni QEMU.
   - «Exactamente 15» vale solo para el perfil del estado A.
   - Desinstalar o revertir red, Wi-Fi y serie corta el canal remoto: exige al usuario delante del equipo.
   - `verify` debe distinguir vinculado de cargado y detectar un reinicio pendiente.
   - La aceleración gráfica debe constar como limitación (BasicDisplay) con su justificación, no como un simple «no aplica».
13. Extensión HAL. `--aichal skip` es una opción de reinstalación desde macOS (INSTALL.md:333 y :525), con guiones que no están en el portátil. No es una recuperación «preparada». La medición debe plantearse de modo que volver a la fecha real sea la recuperación; cómo adelantar el reloj está por determinar.

Correcciones menores de etiquetado:
- «La instalación silenciosa por PnP exige la raíz…» debe ir como inferido.
- «Sin sufijo de instancia» está en INSTALL.md:264, no en :255.
- El recuento 12/7 de firmantes sale del inventario de 23 paquetes, no del de 27.

TECNOLOGÍA
- C11 se mantiene para Normal, y el mismo motor para Rust.
- Antes de elegir cadena hay que comparar clang-cl sin CRT con llvm-mingw. El árbol usa llvm-mingw para todo lo de modo usuario (umd/build-macos.sh:7-11), ya está en el Windows del Mac y evita depender del NuGet de bibliotecas ARM64, cuya presencia allí se desconoce.
- Ed25519 y SHA-512 no existen en Glass: es criptografía nueva. Conviene incorporar una implementación pública conocida y probarla con vectores de casos límite, no solo con los de RFC 8032.
- En el portátil, OpenSSL 3.6.5 puede firmar y verificar para las pruebas; Python no tiene bibliotecas de Ed25519.
- Del árbol es reutilizable el SHA-256. El analizador JSON es un subconjunto atado al esquema del firmware inalámbrico: sirve de estilo.
- Ya existe un fichero de versiones fijadas con SHA-256 de los tres NuGet y de osslsigncode: /home/deck/dualbootm4-build/buildhost/lock/toolchain.lock.json. Conviene reutilizarlo.

BLOQUEOS
Los tres del informe (decisiones del usuario, extensión HAL, alcance real) y dos más:
- La rama base de Normal está sin fijar.
- El encargo exige terminar las dos pasadas y la revisión de memoria y estabilidad antes de publicar Normal (secciones 11 y 16.1).

DECISIONES DEL USUARIO QUE FALTABAN
- Confirmar que «usar el original como base» se cumple heredando su contrato y escribiendo en C el ejecutable de Windows, y cuándo se aborda el componente de macOS.
- Permiso de red para leer las ramas remotas de J773G del original.
- Rama base de Normal: 17554f13 (lo probado en el Mac) o la fusión con upstream.
- Dónde se firma y dónde vive la clave de firma de prueba de la entrega.
- Si el ejecutable se firma con la CA de prueba o se publica sin firma con su hash.
- Procedencia del ISO, pendiente en el registro del proyecto.
- Licencia del código nuevo del instalador.

SIGUIENTE PASO SIN TOCAR EL MAC
Núcleo portátil (verificación del manifiesto, plan y diario) con pruebas de rechazo y de mutación en host, sobre tmpfs. El perfil de máquina sale del estado A y se completa con una lectura de solo lectura en el Mac: versión, SKU y placa de SMBIOS, hoja firmante de cada paquete y estado actual del almacén.

## Veredictos
- [confirmado] **El instalador original no tiene motor para Windows** — /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer/README.md:3 lo define como app de macOS para instalar Linux. macOS/Sources/AuroraAppleInstallerApp/Flavour/InstallerFlavour.swift:6-12 declara la familia `windows` y :35 fija `.linux` en el único tipo que implementa el protocolo; macOS/docs/making-a-flavour.md:22 habla de un destino Windows futuro con motor propio. Mi búsqueda de ntfs, bootmgfw, winpe, pnputil, testsigning, bcdedit, .wim y dism en todo el clon solo devuelve `dismantleNSView` y 33 «dismiss». Añado: macOS/Package.swift:33-35 admite solo macOS 15 y 139 de las 259 fuentes Swift empiezan por `#if os(macOS)`.
- [confirmado] **El original admite apple,j773g solo como experimental** — Bajo /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer: macOS/scripts/supported-models.json:44 y :79 («experimental, not yet booted by the Aurora team»); macOS/Sources/AuroraInstallerUXCore/ExperimentalMac.swift:55; MacModelNames.swift:95; macOS/Sources/AuroraFirmware/Resources/radio-firmware/index.json:51 (`j773gap`: `sakhalin`); macOS/scripts/board-launch-builds.json:671-683 (J773gAP, 0x2a, 0x8132).
- [confirmado] **Ramas de J773G del original sin evaluar** — `git branch -a` en /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer muestra solo main y origin/main (75eeb66). Que existan ramas remotas de J773G lo afirma el enunciado; sin red no se puede comprobar ni evaluar. El hallazgo, como desconocido, se sostiene.
- [confirmado] **Contrato de confianza del original** — /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer/macOS/Sources/AuroraAppleInstaller/SignedSupportCatalog.swift:154 (firma antes de decodificar), :168 (esquema 5), :174 (secuencia mayor que cero), :188-190 (sin caducidad obligatoria); AppleInstallerTrustCore.swift:92-135 y :281-288; macOS/Packaging/README.md:49; macOS/Release/README.md:3; macOS/scripts/catalog-signing.swift:14-17. Dos matices: la secuencia repetida solo se rechaza si cambia el resumen del contenido (AppleInstallerTrustCore.swift:127-133), y la frase sobre el catálogo sellado se juzga aparte porque no describe el comportamiento por defecto.
- [confirmado] **Ensayo con máquinas grabadas en el original** — /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer/macOS/Sources/AuroraAppleInstaller/NativeInstallerDryRun.swift:6-20 (y :1, `#if os(macOS)`); .github/workflows/installer-conformance.yml:3-7; macOS/test/conformance/import-machine-profile.py:4-7; macOS/Development/Simulation.md:13 y :71.
- [confirmado] **Datos de plataforma para identificar el Mac desde Windows** — /home/deck/dualbootm4-build/work/DualBootM4/mu/Platform/MacMini2024Pkg/GLASS-CONTRACT.md:316 y MacMini2024.dsc:203-205; /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:25-26 y :38-41. Límites que añado: los datos los publica el propio Mu del proyecto, y la versión de firmware es la constante «1.0» (/home/deck/dualbootm4-build/work/DualBootM4/mu/Silicon/Apple/AppleSiliconPkg/AppleSiliconPkg.dsc.inc:56-57), así que Windows no puede saber qué revisión de Mu o de aura arrancó el equipo.
- [confirmado] **Estado A: 6 paquetes activos y 27 en el almacén** — Recuento propio sobre /home/deck/dualbootm4-tareas/encargo/estado-A-manifiesto-20261217.json: 6 paquetes del proyecto activos, 1 396 052 bytes; 27 en el almacén = 6 activos + 15 sustituidos (11 de audio, oem15 a oem25, más oem2, oem4, oem5 y oem6) + extensión HAL + 2 inactivos + 3 ajenos. La firma WHCP de appleusb.inf no está en las líneas 257-260 de ese archivo, sino en la entrada oem10 de /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt. El dato caducó: /home/deck/dualbootm4-tareas/encargo/REGISTRO.md anota después audio 0.2.13.15 y 0.2.13.17.
- [confirmado] **El manifiesto del estado A no sirve como formato de entrega** — /home/deck/dualbootm4-tareas/encargo/estado-A-manifiesto-20261217.json:46, :79, :112, :145, :178 y :211 (`firmante: null`); :108 y :141 (proveedor vacío); :210 frente a :243. Los INF de Wi-Fi y Bluetooth no llevan `Provider` (drivers/AppleBcmWifi/AppleBcmWifi.inx:3-16 y drivers/AppleBcmBluetooth/AppleBcmBluetooth.inx:3-16 en la rama normal/j773g). Matiz: todas las fechas de los activos van un día por detrás de las del almacén, no solo la de AppleSerial; es un desfase horario general.
- [confirmado] **La salida de pnputil está traducida y mal codificada** — /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:56-67 («Versi¾n del controlador», etiquetas en español). La regla «PnP directo, sin texto traducido» está en targets/j773g/windows/INSTALL.md:255 de la rama normal/j773g.
- [confirmado] **La compilación actual de los .sys no es reproducible ni publicable** — /tmp/claude-1000/s/364554157834/scratchpad/bgd.ps1:5, :7-9, :13, :39-40, :49-51, :62-63, :73-76, :85, :95, :113, :116-118 y :146-152. Evidencia propia: /tmp/claude-1000/s/364554157834/scratchpad/aop-0013f.sys, compilado con ese guion, lleva incrustada la ruta del PDB con la carpeta personal del usuario y la carpeta con marca de tiempo, y tiene marca de tiempo PE 0. Cada compilación cambia de bytes y el binario delata el alias del usuario: los .sys de laboratorio no son publicables.
- [confirmado] **Las versiones instaladas no están en las fuentes** — En normal/j773g (17554f13) de /home/deck/dualbootm4-tareas/encargo/normal/Glass: drivers/AppleDart/AppleDart.inx:56, AuroraBcm5776xNet/AuroraBcm5776xNet.inx:19, AppleBcmBluetooth/AppleBcmBluetooth.inx:14, AppleBcmWifi/AppleBcmWifi.inx:14; estado A :44, :77, :110, :143; bgd.ps1:116-118. Audio usa `$DRIVERVER$` (AppleAopAudio.inx:13). Aviso: esa carpeta está ahora extraída en normal/j773g-upstream (299dd622), donde Wi-Fi y Bluetooth dicen 12/12/2026 con 0.150.0.0 y 0.35.0.0.
- [confirmado] **Tarea de arranque y valores de registro actuales** — /tmp/claude-1000/s/364554157834/scratchpad/instalar-tarea-audio.ps1:4-8 y /tmp/claude-1000/s/364554157834/scratchpad/audio-arranque.ps1:7-9, :16, :19-21. Añado drivers/AppleAopAudio/T8132-AUDIO.md:105-110 (normal/j773g): en el primer arranque del dispositivo tras cada inicio el controlador reescribe la política a 3, así que la tarea debe escribir 1 y reiniciar el dispositivo en cada arranque.
- [confirmado] **Audio: puertas cerradas por defecto, valores de laboratorio abiertos** — drivers/AppleAopAudio/AppleAopAudio.inx:3-5 y T8132-AUDIO.md:198-209 (normal/j773g); bgd.ps1:76; /home/deck/dualbootm4-tareas/encargo/REGISTRO.md (techo 9, refuerzo de jack 19). Añado AppleAopAudio.inx:92-93: el INF instala BootPolicy=3, solo sonda. Sin la tarea de arranque no hay audio.
- [confirmado] **Wi-Fi y Bluetooth dependen de firmware local no redistribuible** — drivers/AppleBcmWifi/AppleBcmWifi.inx:160; drivers/AppleBcmBluetooth/AppleBcmBluetooth.inx:73; bgd.ps1:54-56 y :66-67; drivers/AppleBcmWifi/AppleBcmWifiCore.h:1617-1636 y :1640-1714; existen tests/AppleBcmWifiSha256Tests.c y AppleBcmWifiManifestTests.c. Matiz: el analizador es un subconjunto de JSON atado a un esquema fijo (AppleBcmWifiCore.h:1643; funciones estáticas en AppleBcmWifiCore.c:2298-2550) y el SHA-256 declara solo dos vectores de prueba (:1619). El SHA-256 es reutilizable; el analizador sirve como estilo, no como pieza.
- [confirmado] **Los seis controladores son de inicio bajo demanda** — `StartType = 3` en AppleDart.inx:87, AuroraBcm5776xNet.inx:71, AppleBcmBluetooth.inx:92, AppleBcmWifi.inx:183, AppleAopAudio.inx:53 y AppleSerial.inx:74, leídos de la rama normal/j773g (17554f13).
- [confirmado] **Extensión HAL: caducidad a 20 días y comportamiento sin medir** — Evidencia propia: `openssl x509` sobre /home/deck/dualbootm4-kit/repos/Glass/build/j773g-windows/packages/certs/OEM_HAL_Extension_Test_Cert_2017.cer da notAfter 6 ene 2027 22:25:27 GMT. drivers/AicHal/HalExtAppleInterruptController.inf:11 y :41; targets/j773g/windows/INSTALL.md:575-585; tools/package-drivers.sh:50-54 y :227-234. Lo que haga winload sigue sin medir. Corrección: `--aichal skip` es una opción de reinstalación desde macOS (INSTALL.md:333 y :525), no una recuperación disponible desde el portátil.
- [confirmado] **Dos CA de laboratorio con nombres que sugieren origen oficial** — /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt da 12, 7 y 1 firmantes sobre 23 paquetes; el estado A lista 27, así que el recuento de «Windows test» ya era mayor a las 22:22Z. AppleAopAudio.inx:104-105 («Aurora Silicon»). Búsqueda propia por nombre bajo /home/deck/dualbootm4-*: ningún .pfx, .pvk, .p12 ni .key de esas CA; solo 5 .cer. Matices: el segundo firmante sería un certificado autofirmado, no una CA, y su .cer no está en el portátil, de modo que su huella SHA-256 no se puede leer aquí.
- [incierto] **Validez del certificado creado en Windows** — /home/deck/dualbootm4-tareas/windows-compartido/RESPUESTA-NIC-20261215.md:36-45 pide cinco años, pero su sujeto no lleva «(TEST ONLY)» y el firmante del inventario sí: el certificado real no es literalmente el de esas instrucciones. Sus propiedades siguen sin leer.
- [confirmado] **Precedentes en el árbol Normal para el ejecutable y sus pruebas** — targets/j773g/windows/tools/build-disktool.sh:3-4, :14, :42-50 y :55-85; tests/host/hostinstall-refusals.py:3-26; tests/host/mutate-hostinstall.py:3-11 (normal/j773g). Matices: es un guion zsh con rutas de Homebrew, acreditado solo en macOS; y la herramienta carga cfgmgr32 en ejecución (tools/aurora-j773g-disks.c:1908-1909), de modo que su tabla de importaciones no refleja sus dependencias.
- [confirmado] **La instalación de laboratorio cambió la política de arranque** — targets/j773g/windows/INSTALL.md:427 (testsigning on, recoveryenabled No, bootstatuspolicy IgnoreAllFailures) y :439-442 (tarea J773gBootEvidence que escribe en la ESP). Además :419-422: pila USB como arranque, SanPolicy y otros valores de SYSTEM.
- [confirmado] **Solo hay evidencia de una compilación de Windows** — /home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:14-18 (26300.10251); AppleAopAudio.inx:27 (suelo 26100); targets/j773g/windows/profile.json:20 (medio 9457). /home/deck/dualbootm4-tareas/encargo/REGISTRO.md añade que la última revisión pública es 26300.10253.
- [confirmado] **Alcance real de la entrega** — /home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:346, :389 y :431: Windows arranca solo con el portátil conectado y los tres árboles están en commits locales sin rama remota.
- [confirmado] **Datos que faltan para cerrar la elección técnica** — bgd.ps1:14-15 nombra dos NuGet y build-disktool.sh:14 un tercero. Añado: /home/deck/dualbootm4-build/buildhost/lock/toolchain.lock.json ya fija con SHA-256 los tres NuGet (incluido el de bibliotecas ARM64) y osslsigncode 2.16; y Glass ubica InfVerif dentro del NuGet del WDK (tools/internal/driver/build-apple-display-package.sh:41). Que estén en el Windows del Mac sigue sin saberse.
- [confirmado] **No hay cadena Rust para Windows en el proyecto** — Comprobación propia: /home/deck/dualbootm4-build/opt/rust-1.100.1/lib/rustlib y rust-1.98.1 solo traen aarch64-unknown-none-softfloat y x86_64-unknown-linux-gnu. Glass tiene 8 archivos `reference.rs` de pruebas bajo integration/ y ningún Cargo.toml. Coincide con /home/deck/dualbootm4-tareas/encargo/inventario-wf-crudo.md:444.
- [confirmado] **Licencias y puerta de distribución binaria** — Tres licencias MIT con titulares distintos en /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer (LICENSE:1, macOS/LICENSE:1, macOS/image-builder/LICENSE:1-3). LICENSES.md:69-82 de Glass (normal/j773g) define la puerta de distribución binaria y dice que ninguna imagen combinada la ha pasado.
- [refutado] **Diseño: «catálogo sellado, sin descargas» como contrato heredado** — /home/deck/dualbootm4-tareas/encargo/ref/aurora-installer/macOS/Packaging/README.md:53-60 describe un modo opcional (AURORA_OFFLINE_BUILD=1) con archivos incrustados. Por defecto, sin el par sellado la app descarga el catálogo (:46-51), y los canales Nightly y Edge lo leen de la red en cada instalación (macOS/Release/README.md:19). «Sin red» es una decisión nueva de este diseño, válida, pero no un contrato heredado.
- [incierto] **Diseño: el mismo manifiesto servirá al futuro componente de macOS** — El verificador original rechaza todo esquema distinto de 5 (SignedSupportCatalog.swift:168) y exige `models` (:389-396) e `installer` con tres campos obligatorios (:398-402). El manifiesto propuesto (esquema 1, `packages`) no pasaría. Se comparten primitivas y nombres, no el formato; que un destino `.windows` futuro lo consuma es una intención sin demostrar.
- [refutado] **Diseño: el ejemplo de `bootTasks` describe la tarea de audio** — El ejemplo declara solo la escritura de T8132BootPolicy. El guion real además reinicia el dispositivo (/tmp/claude-1000/s/364554157834/scratchpad/audio-arranque.ps1:21) y el controlador lo exige (drivers/AppleAopAudio/T8132-AUDIO.md:105-110). Falta también declarar dónde queda instalado el motor que la tarea ejecuta como SYSTEM.
- [refutado] **Diseño: la prueba de «arquitectura incorrecta» termina en un rechazo del instalador** — Conocimiento general de Windows, sin medir aquí: un ejecutable ARM64 no se carga en Windows x64 o x86, lo rechaza el cargador del sistema, y un proceso ARM64 nunca corre emulado. El rechazo propio solo existe en la simulación de host. Hace falta un lanzador x86 mínimo o documentar que el rechazo lo da el sistema.
- [refutado] **Diseño: tras una interrupción el estado es «el anterior o el nuevo, nunca mixto»** — El propio diseño prevé compensaciones fallidas con el diario abierto, y la instalación PnP de varios paquetes no es transaccional. /home/deck/dualbootm4-tareas/encargo/REGISTRO.md documenta WDT que dejan a ceros lo escrito en NTFS en los ~10 min previos, y el inventario, cortes de sesión a las 12 h: un diario volcado puede sobrevivir a cambios del almacén que se pierden.
- [refutado] **Diseño: las guardas de compilación sostienen «sin red» y «sin BCD»** — La herramienta precedente carga cfgmgr32 en ejecución (targets/j773g/windows/tools/aurora-j773g-disks.c:1908-1909), así que una tabla de importaciones limpia no excluye ninguna biblioteca. Conocimiento general, sin medir: la verificación Authenticode de Windows puede consultar la red por su cuenta. La guarda necesita lista cerrada de bibliotecas cargables, veto a crear procesos y verificación solo con caché, más una medición en el Mac.
- [incierto] **Diseño: etapa B en una «estación de firma» con makecat y signtool** — El único Windows del proyecto es el del Mac. En el portátil no hay makecat, signtool ni osslsigncode (/home/deck/dualbootm4-build/opt/winsdk vacío; 425 MiB libres en /home), y la vía de macOS (targets/j773g/windows/tools/package-drivers.sh:6-11, MakeCat dentro de WinPE bajo QEMU) exige volver a macOS. El diseño no dice dónde vive la clave Authenticode ni quién ejecuta esa etapa.
- [incierto] **Diseño: recomendar «rechazar» fuera del rango de UBR probado** — Con rango 10251 a 10251, la entrega solo se instalaría en un Windows exactamente en 26300.10251. /home/deck/dualbootm4-tareas/encargo/REGISTRO.md sitúa la última revisión en 10253 y el medio era 9457. Un paquete que casi nadie puede instalar choca con la condición de avance del encargo (sección 16). Es decisión del usuario, pero la recomendación es arriesgada.
- [incierto] **Diseño: edición híbrida con «mismo SHA-256 que Normal» y «una hoja por edición»** — Si los paquetes conservados se refirman con la hoja de Rust, cambian el .sys y el .cat y su SHA-256 ya no coincide con el de Normal. Si se entregan idénticos, van firmados con la hoja de Normal y el lote Rust exige confiar en dos hojas. El diseño no elige; la comparación debe hacerse por el hash del PE sin firma o declararse la segunda opción.
- [incierto] **Diseño: «ninguna comprobación del diagnóstico necesita administrador»** — Sin medir. El inventario leyó testsigning con bcdedit y Secure Boot con un cmdlet, ambos con privilegios (/home/deck/dualbootm4-tareas/encargo/inventario-windows-20261217.txt:53-55). Las alternativas sin privilegios son plausibles, pero las tareas registradas como SYSTEM pueden no ser legibles con un testigo sin elevar. El resultado honrado en ese caso es «no observable sin elevar».
- [refutado] **Diseño: en el Mac la limpieza listará «exactamente 15» paquetes** — El número vale para el perfil del estado A (lo recuento igual). En el Mac ya no: /home/deck/dualbootm4-tareas/encargo/REGISTRO.md anota después audio 0.2.13.15 y 0.2.13.17 instalados. La prueba en el Mac debe comparar con un inventario tomado en ese momento.
- [incierto] **Diseño: «la instalación silenciosa por PnP exige la raíz y la firma de prueba» marcada como confirmada** — El diseño la marca [C] sin ruta ni línea. Es conocimiento general plausible; el único apoyo local es indirecto (INSTALL.md:409, «confía los certificados de prueba en la imagen»). Además mezcla dos cosas: almacenar el paquete exige confianza en la cadena; cargar el .sys exige la firma de prueba activa. Debe ir como inferido.
- [confirmado] **Recomendación de C11 sin CRT con clang-cl para el ejecutable** — El lenguaje es correcto y hay precedente (build-disktool.sh). La justificación omite dos cosas: el árbol usa llvm-mingw para todos los artefactos de modo usuario (umd/build-macos.sh:7-11) y esa cadena ya está en el Windows del Mac según sus mensajes del 16-dic; y no hay Ed25519 ni SHA-512 en Glass (búsqueda propia), de modo que la verificación de firma es criptografía nueva.
- [confirmado] **Respuesta global** — Los 25 hallazgos se sostienen con evidencia propia, salvo la validez del certificado creado en Windows, que sigue sin medir. El diseño cumple las prohibiciones del encargo (no activa la firma de prueba, no toca BCD ni discos, no publica material vedado). Necesita las correcciones de las entradas de «Diseño» y de las omisiones antes de implementarse.

## Omisiones
- Base de la edición Normal sin fijar: /home/deck/dualbootm4-tareas/encargo/normal/Glass pasó durante la revisión de normal/j773g (17554f13) a normal/j773g-upstream (299dd622). Las citas del diseño valen para 17554f13 y los números de línea difieren entre ramas (por ejemplo drivers/AppleAopAudio/build-macos.sh:98).
- Regla de DriverVer ausente: cada entrega debe sellar fecha y versión posteriores a todo lo instalado y únicas por contenido. En la rama fusionada Wi-Fi y Bluetooth llevan 12/12/2026 (0.150.0.0 y 0.35.0.0), anterior a lo instalado (12/15 y 12/16); el árbol documenta la trampa en drivers/AppleSerial/AppleSerial.inx:8-12.
- Firma y verificación del propio ejecutable de Windows, que la sección 15 del encargo pide comprobar por separado: no se define si va firmado, con qué, ni cómo lo comprueba el usuario antes de ejecutarlo. SHA256SUMS.txt no va firmado. Tampoco se contemplan SmartScreen, Smart App Control ni la marca de descarga.
- Ejecución no interactiva: el laboratorio opera por SSH, con sesión ya elevada y sin UAC. Falta un modo con confirmación por `planDigest` y una salida de texto que no dependa de la página de códigos.
- Huella persistente sin enumerar: motor instalado para la tarea SYSTEM, estado, copia N-1 y sus permisos. Tampoco se modelan los restos de laboratorio: tarea «DualBootM4 Audio», carpeta de ProgramData del proyecto, tarea J773gBootEvidence y los valores guardados por el paso wu:off (INSTALL.md:474-481).
- `verify` no distingue paquete vinculado de módulo cargado ni detecta un reinicio pendiente; las secciones 11 y 15.3 del encargo piden comprobar qué controlador está realmente cargado.
- Ruta de vuelta cuando Windows no arranca o queda sin red: el entorno de recuperación está desactivado (INSTALL.md:427) y las palancas reales dependen del portátil (perfil base de aura que retira el dispositivo ACPI, WinPE con DISM sin conexión). Desinstalar o revertir Ethernet, Wi-Fi y AppleSerial corta SSH y el puerto serie.
- Revisión de Mu y aura no comprobable desde Windows: la versión de firmware SMBIOS es la constante «1.0» (/home/deck/dualbootm4-build/work/DualBootM4/mu/Silicon/Apple/AppleSiliconPkg/AppleSiliconPkg.dsc.inc:56-57) y los dispositivos aparecen o no según banderas de aura (GLASS-CONTRACT.md:312-314). El manifiesto no puede fijar con qué cadena de arranque se probaron los paquetes.
- Cortes bruscos propios de este laboratorio: sesiones de 12 h y WDT que pierden lo escrito en NTFS en los minutos previos (/home/deck/dualbootm4-tareas/encargo/REGISTRO.md). El motor debe vaciar el volumen al cerrar cada fase y reinspeccionar el estado real al reanudar.
- Entorno de prueba desechable: el portátil no tiene Wine ni QEMU en el host, tiene 2 núcleos, 3,7 GB de RAM y /home al 100 %. Probar el binario real con modelo, arquitectura o compilación equivocados exige otra máquina Windows o una VM en macOS; la tabla de aceptación solo distingue host y Mac.
- Decisiones del usuario que faltan en la lista: interpretación de «usar el original como base»; permiso de red para leer las ramas de J773G; rama base de Normal; dónde se firma y dónde vive la clave Authenticode; firma del ejecutable; procedencia del ISO (pendiente en el REGISTRO); licencia del código nuevo.
- Bloqueo no citado: el encargo exige terminar las dos pasadas y la revisión de memoria y estabilidad antes de publicar Normal (secciones 11 y 16.1). La entrega normal-v0.1.0 depende también de eso.
- Declarar el Rust preexistente en la edición Normal (encargo, sección 10): 8 archivos `reference.rs` de pruebas en Glass/integration y la biblioteca Rust del firmware aura.
- Detalles de compilación que la exportación debe conservar: bgd.ps1:97-98 genera una copia parcheada de wdm.h del WDK, que no debe versionarse por ser cabecera de Microsoft; bgd.ps1:79 saca la lista de fuentes de audio de build-macos.sh, que por tanto debe exportarse.
- Ya existe un fichero de versiones fijadas reutilizable, /home/deck/dualbootm4-build/buildhost/lock/toolchain.lock.json, con SHA-256 de LLVM 23.1.7, los tres NuGet 26100.6584 y osslsigncode 2.16. El diseño propone uno nuevo sin mencionarlo.
- CI pública: sobre el árbol consolidado pasan 40 de 44 suites en el host y la puerta de GPU exige /usr/bin/cc (REGISTRO, 00:44Z). El flujo host-tests.yml propuesto fallaría sin fijar el entorno o sin los arreglos del arnés, que hoy solo están en la rama fusionada.
- El diagnóstico no informa de integridad de memoria ni de virtualización de seguridad, que el encargo prohíbe desactivar; conviene mostrarlas junto a la firma de prueba y Secure Boot.
- Rotación y compromiso de claves: no hay plan para sustituir la clave Ed25519 de una edición ni la CA de prueba, ni para lo que ocurre con el motor ya instalado que valida con la raíz compilada.
- Alternativa de cadena no evaluada: llvm-mingw es la convención del árbol para artefactos de modo usuario (umd/build-macos.sh:7-11) y ya está en el Windows del Mac. Aporta CRT y cabeceras Win32 y COM sin depender del NuGet de bibliotecas ARM64.
- Certificados de la entrega: hay que adjuntar raíz y hoja, y explicar que la raíz va al almacén de raíces y la hoja al de editores de confianza. El diseño adjunta un único .cer.

## Añadido 18-dic 06:00Z (verificar:contratos, wf_6616dc28-34f)
- `profile.json` e `INSTALL.md:412-414` fijan `OPTIONAL_DRIVERS=auto` = nic,gpu,wifi,display: el instalador actual ya instala la sonda GPU v1
  (desarmada) en el Windows del usuario. El instalador v0.1 no debe incluir `gpu` por defecto mientras la GPU no pase de diagnóstico.
- Windows Update: el instalador debe dejarlo pausado o apagado por defecto mientras el HAL dependa de identidades fijadas de ntoskrnl
  (ficha aichal H3). Y la documentación debe decir qué identidad funciona hoy: 10.0.26100.10248.
- La caducidad del certificado de prueba de la extensión HAL (2027-01-06) no impide arrancar (ensayo del 18-dic, arranque 26). Pero pasada esa
  fecha, reinstalar con drvload/DISM fallaría en WinVerifyTrust: el instalador necesita otro certificado o un paso offline que no dependa de él.
