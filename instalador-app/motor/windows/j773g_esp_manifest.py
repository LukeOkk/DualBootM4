#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""MANIFEST.sha256 / MANIFEST.json for the J773g ESP tree (files only).

write TREE BUILD_ID MU_SHA256 STAGE2_SHA256
    Hash every file under TREE except the manifests themselves and write both
    manifests. Refuses a tree holding macOS metadata (._*, .DS_Store), private
    key material, or an armed \\NTASI\\j773g\\install.cfg.
check TREE
    Re-hash and compare with MANIFEST.sha256 (exit 1 on any difference, extra
    or missing file).
prepare-aura TREE AURA_CFG_EXAMPLE
    EFI/Aurora/aura.cfg.example (the template, disabled: aura reads only
    EFI/Aurora/aura.cfg) and EFI/Aurora/logs/attempt-0001-pre.log, the record
    Mu's AuraBootLogDxe arms for an attempt (512 KiB: "AURA-END-RECORD armed
    attempt=0001" then newline padding), so aura can fill it in place if the
    first attempt ends before Mu runs. The tree must not hold an active
    aura.cfg, NVRAM files or attempt logs of a real boot.
"""

import hashlib
import json
import pathlib
import sys

ROLE = {
    "EFI/BOOT/BOOTAA64.EFI": "Windows Boot Manager (ISO efi/boot/bootaa64.efi): Mu's removable-media default",
    "EFI/Microsoft/Boot/bootmgfw.efi": "same bytes, the path Mu's BootRamdiskHelper and bcdboot use",
    "EFI/Microsoft/Boot/BCD": "ISO WinPE store + testsigning (16000049) on {7619dcc9-fafe-11d9-b411-000476eba25f}",
    "boot/boot.sdi": "ramdisk SDI (BCD ramdisksdipath)",
    "sources/boot.wim": "J773g WinPE: HAL extension bound, scripts, signed packages",
    "aurora/j773g/MACMINI2024_EFI.fd": "Mu J773g + storage (winmu= target)",
    "aurora/j773g/aura-j773g-esp-stage2.bin": "aura ESP Stage 2, unconfigured",
    "aurora/j773g/stage2.bin": "aura ESP Stage 2 + winmu=<this ESP>;aurora/j773g/MACMINI2024_EFI.fd",
    "NTASI/J773G-ESP.TAG": "marks this volume as the WinPE evidence target",
    "NTASI/j773g/winpe.cfg": "WinPE settings (all commented)",
    "NTASI/j773g/install.cfg.example": "installer config, disarmed",
    "EFI/Aurora/aura.cfg.example": "aura quirks= template, disabled (aura reads EFI/Aurora/aura.cfg only)",
    "EFI/Aurora/logs/attempt-0001-pre.log": "armed -pre record for attempt 0001 (aura fills it if that attempt ends before Mu)",
}

PRE_SIZE = 512 << 10
PRE_HEAD = b"AURA-END-RECORD armed attempt=0001\n"


def pre_record():
    return PRE_HEAD + b"\n" * (PRE_SIZE - len(PRE_HEAD))


def files_of(tree):
    out = []
    for path in sorted(p for p in tree.rglob("*") if p.is_file()):
        rel = path.relative_to(tree).as_posix()
        if rel in ("MANIFEST.sha256", "MANIFEST.json"):
            continue
        out.append((rel, path))
    return out


def refuse_bad(tree, files):
    for rel, path in files:
        name = path.name
        if name.startswith("._") or name == ".DS_Store":
            raise SystemExit("macOS metadata in the ESP tree: %s" % rel)
        if name.lower().endswith((".pfx", ".key", ".p12")):
            raise SystemExit("key file in the ESP tree: %s" % rel)
        if path.stat().st_size < (1 << 20) and b"PRIVATE KEY" in path.read_bytes():
            raise SystemExit("private key material in the ESP tree: %s" % rel)
    if (tree / "NTASI" / "j773g" / "install.cfg").exists():
        raise SystemExit("an armed NTASI/j773g/install.cfg is in the ESP tree")
    aurora = tree / "EFI" / "Aurora"
    if (aurora / "aura.cfg").exists():
        raise SystemExit("an active EFI/Aurora/aura.cfg is in the ESP tree (ship aura.cfg.example)")
    for rel, path in files:
        low = rel.lower()
        if low.startswith("efi/aurora/nvram_"):
            raise SystemExit("Mu NVRAM state in the ESP tree: %s" % rel)
        if low.startswith("efi/aurora/logs/") and rel != "EFI/Aurora/logs/attempt-0001-pre.log":
            raise SystemExit("a boot log of a real attempt in the ESP tree: %s" % rel)
    pre = aurora / "logs" / "attempt-0001-pre.log"
    if pre.exists() and pre.read_bytes() != pre_record():
        raise SystemExit("EFI/Aurora/logs/attempt-0001-pre.log is not the armed record")


def write(tree, build, mu, stage2):
    files = files_of(tree)
    refuse_bad(tree, files)
    rows = []
    for rel, path in files:
        data = path.read_bytes()
        rows.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                     "role": ROLE.get(rel, "")})
    (tree / "MANIFEST.sha256").write_text("".join("%s  %s\n" % (r["sha256"], r["path"]) for r in rows))
    (tree / "MANIFEST.json").write_text(json.dumps({
        "schema": "glass.j773g.esp-tree.v1",
        "build": build,
        "mu_fd_sha256": mu,
        "aura_esp_stage2_sha256": stage2,
        "files": rows,
        "total_bytes": sum(r["size"] for r in rows),
        "copy": "COPYFILE_DISABLE=1 cp -RX <tree>/. /Volumes/<ESP>/ && dot_clean -m /Volumes/<ESP>",
        "first_boot_writes": ("only on this ESP: \\NTASI\\j773g\\evidence\\run-NNN and \\NTASI\\last-deploy.txt "
                              "(WinPE); \\EFI\\Aurora\\logs\\ (Mu arms and writes attempt-NNNN.log, state.txt, "
                              "-end.log, -pre.log; aura fills the armed records in place); "
                              "\\EFI\\Aurora\\nvram_a.bin and nvram_b.bin (Mu's AppleEspNvramDxe, on the "
                              "lowest-numbered internal ESP)"),
    }, indent=2) + "\n")
    print("files=%d bytes=%d" % (len(rows), sum(r["size"] for r in rows)))


def check(tree):
    want = {}
    for line in (tree / "MANIFEST.sha256").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        want[rel] = digest
    have = {rel: hashlib.sha256(path.read_bytes()).hexdigest() for rel, path in files_of(tree)}
    bad = sorted(set(want) ^ set(have)) + sorted(r for r in want if r in have and want[r] != have[r])
    for rel in bad:
        print("MISMATCH %s" % rel)
    print("MANIFEST %s (%d files)" % ("OK" if not bad else "FAILED", len(want)))
    return 1 if bad else 0


def prepare_aura(tree, cfg_example):
    data = pathlib.Path(cfg_example).read_bytes()
    if b"quirks=" not in data:
        raise SystemExit("not an aura.cfg template: %s" % cfg_example)
    logs = tree / "EFI" / "Aurora" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (tree / "EFI" / "Aurora" / "aura.cfg.example").write_bytes(data)
    (logs / "attempt-0001-pre.log").write_bytes(pre_record())
    print("aura.cfg.example %d bytes; attempt-0001-pre.log %d bytes" % (len(data), PRE_SIZE))


def main(argv):
    if len(argv) == 3 and argv[0] == "prepare-aura":
        prepare_aura(pathlib.Path(argv[1]), argv[2])
        return 0
    if len(argv) == 5 and argv[0] == "write":
        write(pathlib.Path(argv[1]), argv[2], argv[3], argv[4])
        return 0
    if len(argv) == 2 and argv[0] == "check":
        return check(pathlib.Path(argv[1]))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
