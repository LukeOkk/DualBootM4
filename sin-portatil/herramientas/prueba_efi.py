"""Offline activation, power-loss, rollback and real FAT32 file round trip, no raw devices."""

import dbm as d
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def refused(fn):
    try:
        fn()
    except d.Stop:
        return
    raise AssertionError("Se aceptó una condición insegura")


def roundtrip(root, tmp):
    img = tmp / "efi.img"
    with img.open("xb") as f:
        f.truncate(384 * 1024 * 1024)

    def mt(cmd, *args):
        subprocess.run(["/opt/homebrew/bin/" + cmd, "-i", str(img), *args], check=True)

    mt("mformat", "-F", "-S", "5", "-c", "1", "-v", "J773GESP", "::")
    mt("mcopy", "-s", *map(str, root.iterdir()), "::/")
    out = tmp / "leido"
    out.mkdir()
    mt("mcopy", "-s", "::/*", str(out))
    for file in root.rglob("*"):
        if file.is_file():
            assert file.read_bytes() == (out / file.relative_to(root)).read_bytes()
    assert (out / d.MARK).read_bytes() == d.ARMED
    print("FAT32 con sectores de 4096 bytes, copia y relectura completas.")


def main():
    profile = d.PROFILES[sys.argv[1]] if len(sys.argv) > 1 else d.BASIC
    other = d.EXTENDED if profile is d.BASIC else d.BASIC
    cfg = d.readspec(profile)
    contents = d.material(cfg, profile)
    original = (
        d.BASE.parent / "esp/aurora/j773g/aura-j773g-esp-stage2.bin"
    ).read_bytes()
    assert d.sha(original) == d.ORIGINAL
    assert d.detect(True)[1] == cfg
    bad = dict(cfg, windows=cfg["internal"])
    refused(lambda: d.material(bad, profile))
    refused(
        lambda: d.compose(
            cfg,
            (profile.folder / "aura/build/aura.bin").read_bytes(),
            contents[d.MU],
            other,
        )
    )
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "EFI-simulada"
        (root / d.ACTIVE).parent.mkdir(parents=True)
        (root / d.CFG).parent.mkdir(parents=True)
        (root / d.ACTIVE).write_bytes(b"otro cargador")
        refused(lambda: d.arm(root, contents))
        (root / d.ACTIVE).write_bytes(original)
        for path in [d.MARK, d.CFG, d.MU, d.TRIAL, "aura-proxy", "EFI/Aurora/aura.cfg"]:
            (root / path).write_bytes(b"otro archivo")
            refused(lambda: d.arm(root, contents))
            assert (root / path).read_bytes() == b"otro archivo"
            (root / path).unlink()
        write = d.replace
        for stop in (d.SAVE, d.MU, d.CFG, d.TRIAL, d.MARK):

            def fail(path, data):
                if path == root / stop:
                    raise OSError("copia interrumpida")
                return write(path, data)

            with patch.object(d, "replace", fail):
                try:
                    d.arm(root, contents)
                except OSError:
                    pass
                else:
                    raise AssertionError("no se interrumpió")
            assert (root / d.ACTIVE).read_bytes() == original and not (
                root / d.MARK
            ).exists()
        (root / d.RECORD).parent.mkdir(exist_ok=True)
        (root / d.RECORD).write_bytes(b"AURA-END-RECORD written attempt=0001 reason=x\n")
        d.arm(root, contents)
        assert (root / d.RECORD).read_bytes() == d.RECORD_ARMED
        assert (root / d.RECORD_OLD).read_bytes().startswith(b"AURA-END-RECORD written")
        assert (root / d.ACTIVE).read_bytes() == original
        if other.kit.exists():
            other_files = d.material(d.readspec(other), other)
            refused(lambda: d.restore(root, other_files))
            assert (root / d.MARK).read_bytes() == d.ARMED
        roundtrip(root, Path(tmp))
        refused(lambda: d.keep(root, contents))
        d.restore(root, contents)
        assert not (root / d.MARK).exists()
        assert (root / d.ACTIVE).read_bytes() == original
        d.arm(root, contents)
        (root / d.MARK).write_bytes(d.SPENT)
        (root / d.TRIAL).write_bytes(b"fallo")
        refused(lambda: d.keep(root, contents))
        (root / d.TRIAL).write_bytes(contents[d.TRIAL])
        d.keep(root, contents)
        assert (root / d.ACTIVE).read_bytes() == contents[d.TRIAL]
        d.restore(root, contents)
        assert (root / d.ACTIVE).read_bytes() == original
        assert not (root / d.MARK).exists()
        basic = profile is d.BASIC
        folders = [
            "anterior-sin-kpp/" + ("Kit-basico" if basic else "Kit-extendido"),
            "anterior-puerto-dormido/" + ("Kit" if basic else "extendido/Kit"),
        ]
        old = [(d.BASE / folder / d.TRIAL).read_bytes() for folder in folders]
        assert all(d.sha(b) in d.OLD_TRIALS and b != contents[d.TRIAL] for b in old)
        for previous, mark, active in (
            (b, mark, b if fixed else original)
            for b in old
            for mark, fixed in ((d.ARMED, False), (d.SPENT, False), (d.SPENT, True))
        ):
            d.arm(root, contents)
            (root / d.TRIAL).write_bytes(previous)
            (root / d.MARK).write_bytes(mark)
            (root / d.ACTIVE).write_bytes(active)
            refused(lambda: d.arm(root, contents))
            refused(lambda: d.keep(root, contents))
            d.restore(root, contents)
            assert (root / d.ACTIVE).read_bytes() == original
            assert not (root / d.MARK).exists() and not (root / d.TRIAL).exists()
    print(
        "Prueba única, interrupciones, rechazo de cambios, fijación y recuperación OK."
    )


if __name__ == "__main__":
    main()
