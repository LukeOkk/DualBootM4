# Código base (instantáneas sin historial)

Los parches de `aura/` y `mu/` se aplican sobre estos árboles. Son commits del proyecto que no están en ninguna
rama pública de aurora-silicon. Se suben como instantáneas (`git archive`, sin `.git`) y no como historial, porque el
historial lleva datos privados (emails de autor, UUIDs de discos, número de serie). En el texto, los identificadores
de discos, la IP local y la serie están sustituidos por marcadores, igual que en el resto del repositorio.

| Archivo | Repositorio original | Commit |
|---|---|---|
| `aura-0eee4ebf6.tar.gz` | aurora-silicon/aura (fork del proyecto) | `0eee4ebf6` «r3: USB4 partner keeps its USB 2 pair…» |
| `mu-ef3748b5e.tar.gz` | aurora-silicon/mu (fork del proyecto), sin submódulos | `ef3748b5e` «r3: installed Windows before BootNext…» |
| `Glass-fec0f5e86.tar.gz` | aurora-silicon/Glass (fork del proyecto) | `fec0f5e86` |

Los submódulos de Mu son públicos (Project Mu de Microsoft). Sus commits exactos están en `mu-submodulos.txt`.

Para reconstruir aura:

```sh
mkdir aura && tar -xzf fuentes/aura-0eee4ebf6.tar.gz -C aura
cd aura && patch -p1 < ../aura/aura-j773g.patch
```

Mu se reconstruye igual, con `mu-ef3748b5e.tar.gz` y `mu/mu-j773g.patch`; después hay que clonar los submódulos en
los commits que da `mu-submodulos.txt`.

`fuentes-windows-31dic.tar.xz`: las de los binarios que se compilaron en Windows para la beta 4 (pantalla indirecta 0.1.53.0,
sonido interno 0.2.14.101, sonido HDMI 0.1.3.2, los parches de Mesa de Direct3D 11 y 12 y los programas auxiliares). Su
`LEEME.md` dice de qué base sale cada una y con qué se compiló.
