#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Make the J773g Stage 1 that 1TR enrolls, and the 1TR kit around it.

  configure  fill the generic Stage 1's AURORA-S1-CFG01 block with the ESP's PARTUUID and the
             Stage 2 path (tools/fill_stage1_config.py), wrap it as a Mach-O boot object and pad
             it for the M4 execute window (tools/macho_boot_object.py --execute-window, the
             padding aurora-installer's Recovery applies): the object `kmutil configure-boot
             --compress` enrolls. Optionally asks `kmutil inspect` (read-only) what kmutil
             would record: kcbz must be 0 and kcrz 0x920c000.
  kit        write j773g-1tr.sh (values filled in), the object and their checksums into a
             folder that goes on the stub's System volume (j773g_stub_install.py does that)

  python3 -I tools/j773g/j773g_stage1.py configure \\
      --stage1 ../builds/aura-j773g/stage1/stage1-aura.bin --esp-partuuid <uuid> --out DIR
  python3 -I tools/j773g/j773g_stage1.py kit --configured DIR --stub-group <UUID> \\
      --stub-system <UUID> --stub-label AuraJ773G --out KIT
"""

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
STAGE2_PATH = "aurora/j773g/stage2.bin"
EXPECTED_KCRZ = 0x920C000          # docs/j713.md: the T8132 padded layout
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")
LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,30}\Z")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fill_tool = _load("fill_stage1_config")
macho_tool = _load("macho_boot_object")


def digests(path):
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""):
            sha.update(block)
            md5.update(block)
    return sha.hexdigest(), md5.hexdigest()


def configure(stage1, esp_partuuid, out, stage2_path=STAGE2_PATH, inspect=False):
    esp_partuuid = esp_partuuid.lower()
    if not UUID_RE.fullmatch(esp_partuuid):
        raise ValueError("the ESP PARTUUID must be a UUID")
    raw = Path(stage1).read_bytes()
    if raw.count(fill_tool.MAGIC) != 1:
        raise ValueError(f"{stage1} has no AURORA-S1-CFG01 block: not a CHAINLOADING Stage 1")
    at = raw.index(fill_tool.MAGIC)
    if any(raw[at + 16 + 8:at + fill_tool.BLOCK_SIZE]):
        raise ValueError(f"{stage1} is filled already; start from the generic image")
    filled = fill_tool.fill(raw, esp_partuuid, stage2_path, 0)
    blob = macho_tool.wrap(filled)
    head, padding, tail, kcrz = macho_tool.expand_execute_window(blob)
    if kcrz != EXPECTED_KCRZ:
        raise ValueError(f"padded kcrz {kcrz:#x} is not the T8132 layout {EXPECTED_KCRZ:#x}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "stage1-j773g-filled.bin").write_bytes(filled)
    macho_tool.write_sparse(out / "stage1-j773g.macho", head, padding, tail)
    whole = out / "stage1-j773g.macho"
    if whole.read_bytes()[macho_tool.IMAGE_OFFSET:macho_tool.IMAGE_OFFSET + len(filled)] != filled:
        raise ValueError("the padded object does not carry the filled image at 0x10000")
    macho_tool.layout(whole.read_bytes()[:len(head)], file_size=whole.stat().st_size)
    record = {
        "schema": "aura.j773g.stage1-configured.v1",
        "source": {"file": str(Path(stage1).resolve()),
                   "sha256": hashlib.sha256(raw).hexdigest()},
        "esp_partuuid": esp_partuuid, "stage2_path": stage2_path, "window_ms": 0,
        "config_offset": at, "kcbz": 0, "kcrz": kcrz,
        "enroll": "kmutil configure-boot -c stage1-j773g.macho --compress -v <stub System volume>",
        "files": {},
    }
    for name in ("stage1-j773g-filled.bin", "stage1-j773g.macho"):
        sha, md5 = digests(out / name)
        record["files"][name] = {"bytes": (out / name).stat().st_size, "sha256": sha, "md5": md5}
    if inspect:
        record["kmutil_inspect"] = kmutil_inspect(whole, kcrz)
    (out / "stage1.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def kmutil_inspect(path, kcrz):
    """Read-only: what kmutil would record for this object (no enrollment)."""
    out = subprocess.run(["/usr/bin/kmutil", "inspect", "-z", "-B", str(path),
                          "--show-mach-boot-properties"], capture_output=True, text=True,
                         check=False, timeout=300)
    text = out.stdout + out.stderr
    found = dict(re.findall(r"\b(kc[a-z]{2})\s*:\s*(\S+)", text))
    if out.returncode or found.get("kcbz") != "0":
        raise ValueError(f"kmutil inspect: exit {out.returncode}, kcbz {found.get('kcbz')!r}\n{text}")
    if "kcrz" in found and int(found["kcrz"], 0) != kcrz:
        raise ValueError(f"kmutil derives kcrz {found['kcrz']}, the tool {kcrz}")
    return found


TEMPLATE = (HERE / "j773g-1tr.sh").read_text() if (HERE / "j773g-1tr.sh").exists() else None


def kit(configured, stub_group, stub_system, stub_label, out, esp_partuuid=None):
    configured = Path(configured)
    record = json.loads((configured / "stage1.json").read_text())
    for value, name in ((stub_group, "stub group"), (stub_system, "stub System volume")):
        if not UUID_RE.fullmatch(value.lower()):
            raise ValueError(f"{name} {value!r} is not a UUID")
    if not LABEL_RE.fullmatch(stub_label):
        raise ValueError(f"stub label {stub_label!r}: letters, digits, - and _ only")
    esp = (esp_partuuid or record["esp_partuuid"]).lower()
    if esp != record["esp_partuuid"]:
        raise ValueError("the Stage 1 was filled for another ESP")
    obj = record["files"]["stage1-j773g.macho"]
    if TEMPLATE is None:
        raise ValueError("j773g-1tr.sh template missing")
    values = {
        "@STUB_GROUP@": stub_group.upper(), "@STUB_SYSTEM@": stub_system.upper(),
        "@STUB_LABEL@": stub_label, "@ESP_PARTUUID@": esp,
        "@OBJ_MD5@": obj["md5"], "@OBJ_BYTES@": str(obj["bytes"]),
        "@KCRZ@": str(record["kcrz"]), "@STAGE2_PATH@": record["stage2_path"],
    }
    script = TEMPLATE
    for key, value in values.items():
        script = script.replace(key, value)
    leftover = re.findall(r"@[A-Z0-9_]+@", script)
    if leftover:
        raise ValueError(f"unfilled template values {leftover}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "j773g-1tr.sh").write_text(script)
    (out / "j773g-1tr.sh").chmod(0o755)
    shutil.copyfile(configured / "stage1-j773g.macho", out / "stage1-j773g.macho")
    shutil.copyfile(configured / "stage1-j773g-filled.bin", out / "stage1-j773g-filled.bin")
    shutil.copyfile(configured / "stage1.json", out / "stage1.json")
    sums = {}
    for name in ("j773g-1tr.sh", "stage1-j773g.macho", "stage1-j773g-filled.bin", "stage1.json"):
        sums[name] = digests(out / name)
    if sums["stage1-j773g.macho"][1] != obj["md5"]:
        raise ValueError("the copied object's MD5 changed")
    (out / "SHA256SUMS").write_text("".join(f"{s}  {n}\n" for n, (s, _) in sums.items()))
    (out / "MD5SUMS").write_text("".join(f"{m}  {n}\n" for n, (_, m) in sums.items()))
    return {"kit": str(out), "obj_md5": obj["md5"], "script_sha256": sums["j773g-1tr.sh"][0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("configure")
    c.add_argument("--stage1", type=Path, required=True)
    c.add_argument("--esp-partuuid", required=True)
    c.add_argument("--stage2-path", default=STAGE2_PATH)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--kmutil-inspect", action="store_true")
    k = sub.add_parser("kit")
    k.add_argument("--configured", type=Path, required=True)
    k.add_argument("--stub-group", required=True)
    k.add_argument("--stub-system", required=True)
    k.add_argument("--stub-label", default="AuraJ773G")
    k.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "configure":
            record = configure(args.stage1, args.esp_partuuid, args.out, args.stage2_path,
                               args.kmutil_inspect)
            for name, f in record["files"].items():
                print(f"{name}: {f['bytes']} bytes sha256 {f['sha256']} md5 {f['md5']}")
            print(f"kcbz 0, kcrz {record['kcrz']:#x}; ESP {record['esp_partuuid']};"
                  f"{record['stage2_path']}")
            if "kmutil_inspect" in record:
                print(f"kmutil inspect: {record['kmutil_inspect']}")
        else:
            print(kit(args.configured, args.stub_group, args.stub_system, args.stub_label,
                      args.out))
        return 0
    except (ValueError, OSError) as error:
        print(f"j773g_stage1.py: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
