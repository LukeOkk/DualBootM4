# De dónde salen los binarios de aura

Los dos primeros son [aura](https://github.com/aurora-silicon/aura), GPL-2.0-only con partes MIT de m1n1, sobre su commit público
`3cc7ee1979009efa6c91c08b889b7c3a8cab3f3a`. Compilados con clang 23.1.7 (Homebrew), rustc 1.98.1 y el destino
`aarch64-unknown-none-softfloat`.

## `stage1-aura.bin`: ese commit, sin cambios

```sh
git clone https://github.com/aurora-silicon/aura && cd aura && git checkout 3cc7ee1979009efa6c91c08b889b7c3a8cab3f3a
V="USE_CLANG=1 RELEASE=1 CHAINLOADING=1 BUILTIN_LOGO=aurora AURA_VERSION_TAG=1.0.0b19-g3cc7ee19"
make $V build-cfg && make -j8 $V          # build/aura.bin
```

Es el archivo que se enroló en el Mac de pruebas. Comparado con una compilación nueva solo cambian los 20 bytes del
identificador de compilación y el nombre de la carpeta personal en las rutas de depuración, que aquí está sustituido.

## `aura-j773g-esp-stage2.bin`: ese commit más `stage2-j773g.patch`

```sh
git apply --index stage2-j773g.patch
export CARGO_HOME=/private/tmp/aura/.cargo
V="USE_CLANG=1 CHAINLOADING=1 ESP_STAGE2=1 WINDOWS=1 WINDOWS_BOARD=j773g AURA_VERSION_TAG=1.0.0b19-g3cc7ee19-j773g"
make $V build-cfg && make -j8 $V          # build/aura.bin
```

Recompilado el 24-dic-2026. En el Mac real se ha usado una compilación anterior de este mismo trabajo (del 10-dic); esta,
con el código que se publica aquí, pasa las pruebas de aura para el M4 pero **todavía no ha arrancado en un Mac real**.

## `sin-portatil/aura.bin.xz` y `sin-portatil/mu.fd.xz`

Aura es `aurora-silicon/aura` @ `0eee4ebf6` más `aura-sin-portatil.patch`, que está aquí y en `sin-portatil/` del repositorio
con las instrucciones para compilarlo. Es la imagen que arrancó sin portátil el 31-dic-2026; solo cambia el nombre de la
carpeta personal en nueve rutas de depuración. La app le añade al final sus opciones. El UEFI es `MACMINI2024_EFI-m7b`, el
mismo de las betas anteriores; sus fuentes están en `mu/` y `fuentes/`.
