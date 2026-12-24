#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stage a machine-matched Apple BCM4388 Wi-Fi/Bluetooth package, per board.

Generalises tools/stage-j414s-wireless-firmware.py (which stays as it is for
J414s) to a board table and adds J773g (Mac mini M4, BCM4388 C2 "sakhalin").

  stage          copy one board's BCM4388 superset (every C-4388__s-* family,
                 macOS aliases resolved to real bytes, Bluetooth .bin/.ptb,
                 generic calibration, PlatformConfig) out of a macOS firmware
                 store into a new directory with a SHA-256 manifest;
  capture-macos  read, from the macOS running on the target itself, the seven
                 OTP selectors the drivers cross-check (Wi-Fi from IOService
                 HWIdentifiers + ADT antenna SKU, Bluetooth from the firmware
                 file macOS loaded), with every value cross-checked against a
                 second source -- read-only, no addresses or serials kept;
  resolve        emit the pinned schema-2 package for one machine: exactly the
                 files its OTP selects plus its calibration (ADT capture or
                 factory data, per board), with SHA256SUMS;
  validate       re-check a resolved package (hashes and board rules).

tools/make-apple-bcm-wireless-device-manifest.py turns a resolved package into
the device-facing tree (NT paths, install script) the drivers load.

J773g facts used here, all measured on the unit (2026-12-13, macOS 27.2.1
26B131) unless stated:
  * ADT: / compatible J773gAP/Mac16,10/AppleARM, target-type J773g; /chosen
    chip-id 0x8132, board-id 0x2a; /arm-io/wlan module-instance "sakhalin",
    wifi-antenna-sku-info[8:10] "X0".
  * IOService HWIdentifiers {C=4388, s=C2, P=sakhalin, M=WLMT, V=a, m=4.9};
    RequestedFiles C-4388__s-C2/{sakhalin.trx, sakhalin.sig, sakhalin-X0.clmb,
    sakhalin-X0.txcb, sakhalin-X0.pcfb, P-sakhalin-X0_M-WLMT_V-a__m-4.9.txt}.
  * system_profiler: Bluetooth BCM_4388C2, firmware 24.2.241.1929 =
    BCM4388C2_24.2.241.1929_..._Sakhalin_..._AMKOR_20260722.bin, so the BT
    OTP vendor is AMKOR ('a', aurora-installer VENDORMAP).
  * No calibration in the ADT; BWCl.BTBF/WCAL in the factory data
    (tools/apple_factory_data.py). sakhalin_gen.cal is macOS's generic file
    for the Wi-Fi calibration role.

Apple firmware never enters a repository: every output directory must be
outside the tree (the drivers' C:\\NTASI\\wireless contract, LICENSES.md).
Only names, sizes and hashes are printed.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
from typing import Any, Optional


SUPERSET_SCHEMA_VERSION = 2
PINNED_SCHEMA_VERSION = 2
OTP_SCHEMA_VERSION = 1
ADT_CAPTURE_SCHEMA_VERSION = 1

PCI = {"wifi": "14e4:4434", "bluetooth": "14e4:5f72", "chip": "BCM4388"}
OTP_KEYS = (
    "wifi_chip_revision",
    "wifi_module",
    "wifi_vendor",
    "wifi_version",
    "antenna_sku",
    "bluetooth_stepping",
    "bluetooth_vendor",
)
ALL_ROLES = (
    "wifi_firmware",
    "wifi_nvram",
    "wifi_clm",
    "wifi_txcap",
    "wifi_calibration_msf",
    "wifi_signature",
    "bluetooth_firmware",
    "bluetooth_ptb",
    "bluetooth_taurus_bf_calibration",
    "bluetooth_taurus_calibration",
)
BT_BF_NAME = "bluetooth-taurus-calibration-bf.bin"
BT_PLAIN_NAME = "bluetooth-taurus-calibration.bin"
WIFI_MSF_NAME = "wifi-calibration-msf.bin"
WIFI_FDR_NAME = "wifi-calibration-fdr.bin"

# OTP vendor selector <-> macOS Bluetooth file-name token. 'u' USI is proven on
# J414s; 'a' AMKOR is what J773g's macOS loads (system_profiler firmware
# version -> ..._AMKOR_... file); 'm' MUR is aurora-installer's VENDORMAP.
# GEN (and anything else) has no selector: resolution fails closed.
BT_VENDOR_TOKENS = {"USI": "u", "AMKOR": "a", "MUR": "m"}
BT_TOKEN_FOR_SELECTOR = {v: k for k, v in BT_VENDOR_TOKENS.items()}
BT_UNPROVEN_TOKENS = {"GEN"}

SHA256_RE = re.compile(r"[0-9a-fA-F]{64}\Z")
TOKEN_RE = re.compile(r"[A-Za-z0-9]+\Z")
REVISION_RE = re.compile(r"[A-Za-z][0-9]\Z")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\Z")
WIFI_FAMILY_DIR = re.compile(r"C-4388__s-(?P<revision>[A-Z][0-9])\Z")

IOREG = "/usr/sbin/ioreg"
SYSTEM_PROFILER = "/usr/sbin/system_profiler"


class Board:
    """One machine's BCM4388 naming and calibration contract.

    drivers/AppleBcmWifi/AppleBcmWifiCore.c kManifestBoards is the C side.
    """

    def __init__(self, target: str, compatible: str, board_type: str,
                 stem: str, bt_name: str, live_machine: Optional[dict],
                 calibration_sources: tuple[str, ...],
                 optional_roles: frozenset[str],
                 wifi_calibration_names: tuple[str, ...],
                 evidence: str) -> None:
        self.target = target
        self.compatible = compatible
        self.board_type = board_type
        self.stem = stem
        self.bt_name = bt_name
        self.live_machine = live_machine
        self.calibration_sources = calibration_sources
        self.optional_roles = optional_roles
        self.wifi_calibration_names = wifi_calibration_names
        self.evidence = evidence
        self.required_roles = frozenset(ALL_ROLES) - optional_roles
        stem_re = re.escape(stem)
        self.core_re = re.compile(
            rf"{stem_re}(?:-(?P<antenna>[A-Za-z0-9]+))?\."
            r"(?P<kind>trx|clmb|txcb|sig|man|pcfb)\Z")
        self.generic_re = re.compile(rf"{stem_re}_gen\.(?P<kind>cal|clmb)\Z")
        self.nvram_re = re.compile(
            rf"P-{stem_re}(?:-(?P<antenna>[A-Za-z0-9]+))?_M-"
            r"(?P<module>[A-Za-z0-9]+)_V-(?P<vendor>[A-Za-z0-9]+)__m-"
            r"(?P<version>[0-9]+\.[0-9]+)\.txt\Z")
        self.bt_re = re.compile(
            rf"BCM4388(?P<stepping>[A-Za-z][0-9])_(?P<rest>.*)_{re.escape(bt_name)}_"
            r".*\.(?P<kind>bin|ptb|msf)\Z", re.IGNORECASE)
        self.platform_config = f"{stem}-PlatformConfig.plist"

    @property
    def machine(self) -> dict:
        return {"target": self.target, "compatible": self.compatible,
                "board_type": self.board_type}


BOARDS = {
    "J414s": Board(
        "J414s", "apple,j414s", "apple,tokara", "tokara", "Tokara",
        {"target": "J414s", "chip_id": "0x6020", "board_id": 4,
         "model": "Mac14,9", "compatible": ["J414sAP", "Mac14,9", "AppleARM"],
         "board_type": "apple,tokara"},
        ("adt",), frozenset({"wifi_signature"}), (WIFI_MSF_NAME,),
        "tools/stage-j414s-wireless-firmware.py LIVE_MACHINE"),
    "J516c": Board(
        "J516c", "apple,j516c", "apple,jura", "jura", "Jura", None,
        ("adt", "fdr"), frozenset({"wifi_signature"}), (WIFI_MSF_NAME,),
        "AppleBcmWifiCore.c identity row; machine identity and calibration "
        "source not measured in this tree"),
    "J514s": Board(
        "J514s", "apple,j514s", "apple,texa", "texa", "Texa", None,
        ("adt", "fdr"), frozenset({"wifi_signature"}), (WIFI_MSF_NAME,),
        "AppleBcmWifiCore.c identity row; machine identity and calibration "
        "source not measured in this tree"),
    "J773g": Board(
        "J773g", "apple,j773g", "apple,sakhalin", "sakhalin", "Sakhalin",
        {"target": "J773g", "chip_id": "0x8132", "board_id": 0x2a,
         "model": "Mac16,10", "compatible": ["J773gAP", "Mac16,10", "AppleARM"],
         "board_type": "apple,sakhalin"},
        ("fdr",),
        # DualBootM4: bluetooth_taurus_bf_calibration is optional for the Wi-Fi manifest (no
        # AppleBcmWifi code consumes it); AppleBcmBluetooth still refuses a package without it.
        # wifi_signature is required: the C2 refuses to boot without sakhalin.sig (2026-12-15).
        frozenset({"wifi_calibration_msf",
                   "bluetooth_taurus_calibration", "bluetooth_taurus_bf_calibration"}),
        (WIFI_FDR_NAME, "sakhalin_gen.cal"),
        "live ADT/IOService/system_profiler of the unit, 2026-12-13"),
}


class StageError(ValueError):
    pass


def fail(message: str) -> None:
    raise StageError(message)


def board_for(name: str) -> Board:
    board = BOARDS.get(name)
    if board is None:
        fail(f"unknown board {name!r}; known: {', '.join(sorted(BOARDS))}")
    return board


def board_by_type(board_type: str) -> Board:
    for board in BOARDS.values():
        if board.board_type == board_type:
            return board
    fail(f"no board has board_type {board_type!r}")
    raise AssertionError  # unreachable


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_sibling(name: str, filename: str):
    path = pathlib.Path(__file__).resolve().with_name(filename)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def bt_firmware_version(name: str) -> Optional[str]:
    """'24.2.241.1929' from BCM4388C2_24.2.241.1929_PCIE_..., else None."""
    parts = name.split("_")
    if len(parts) > 1 and re.fullmatch(r"\d+(?:\.\d+){3}", parts[1]):
        return parts[1]
    return None


def bt_vendor_selector(name: str) -> Optional[str]:
    """OTP vendor selector of a Bluetooth file name, None when unproven."""
    components = name.rsplit(".", 1)[0].upper().split("_")
    proven = {BT_VENDOR_TOKENS[c] for c in components if c in BT_VENDOR_TOKENS}
    unproven = {c for c in components if c in BT_UNPROVEN_TOKENS}
    if len(proven) != 1 or unproven:
        return None
    return proven.pop()


# --------------------------------------------------------------------------
# stage
# --------------------------------------------------------------------------

def _entry(path: pathlib.Path, relative: str, **extra: Any) -> dict:
    entry: dict[str, Any] = {
        "path": relative,
        "source_name": path.name,
        "size": path.stat().st_size,
        "sha256": _sha256(path),
    }
    if path.is_symlink():
        entry["alias_of"] = os.path.basename(os.readlink(path))
    entry.update(extra)
    return entry


def scan_store(board: Board, store_root: pathlib.Path) -> dict:
    wifi_root = store_root / "wifi"
    bt_root = store_root / "bluetooth"
    if not wifi_root.is_dir() or not bt_root.is_dir():
        fail(f"{store_root} is not a macOS firmware store (wifi/ bluetooth/)")
    families: dict[str, dict] = {}
    skipped: list[str] = []
    for family_dir in sorted(wifi_root.iterdir()):
        match = WIFI_FAMILY_DIR.fullmatch(family_dir.name)
        if match is None or not family_dir.is_dir():
            continue
        core, nvram, generic = [], [], []
        for path in sorted(family_dir.iterdir()):
            relative = f"wifi/{family_dir.name}/{path.name}"
            core_m = board.core_re.fullmatch(path.name)
            nvram_m = board.nvram_re.fullmatch(path.name)
            generic_m = board.generic_re.fullmatch(path.name)
            if core_m is None and nvram_m is None and generic_m is None:
                continue
            if not path.is_file():
                # A dangling macOS alias (25G83's aruba.trx -> missing
                # paradise.trx) carries no firmware: record and skip it.
                skipped.append(relative)
                continue
            if core_m is not None:
                core.append(_entry(path, relative, kind=core_m.group("kind"),
                                   antenna=core_m.group("antenna")))
            elif nvram_m is not None:
                nvram.append(_entry(path, relative,
                                    antenna=nvram_m.group("antenna"),
                                    module=nvram_m.group("module"),
                                    vendor=nvram_m.group("vendor"),
                                    version=nvram_m.group("version")))
            else:
                generic.append(_entry(path, relative,
                                      kind="gen_" + generic_m.group("kind")))
        if core or nvram or generic:
            families[family_dir.name] = {"revision": match.group("revision"),
                                         "core": core, "nvram": nvram,
                                         "generic": generic}
    if not families:
        fail(f"no C-4388__s-* {board.stem} files under {wifi_root}")

    bluetooth = []
    for path in sorted(bt_root.iterdir()):
        match = board.bt_re.fullmatch(path.name)
        if match is None:
            continue
        relative = f"bluetooth/{path.name}"
        if not path.is_file():
            skipped.append(relative)
            continue
        bluetooth.append(_entry(path, relative,
                                stepping=match.group("stepping").upper(),
                                kind=match.group("kind").lower(),
                                vendor=bt_vendor_selector(path.name),
                                version=bt_firmware_version(path.name)))
    if not bluetooth:
        fail(f"no BCM4388 {board.bt_name} Bluetooth firmware under {bt_root}")

    config = wifi_root / board.platform_config
    return {
        "families": families,
        "bluetooth": bluetooth,
        "platform_config": (_entry(config, f"wifi/{config.name}")
                            if config.is_file() else None),
        "skipped_aliases": skipped,
    }


def audit_superset(board: Board, scan: dict) -> list[str]:
    """OTP outcomes this superset cannot serve (resolution fails closed)."""
    gaps = []
    for name, family in sorted(scan["families"].items()):
        base = {i["kind"] for i in family["core"] if i["antenna"] is None}
        for kind in ("trx", "clmb", "txcb", "sig"):
            if kind not in base:
                gaps.append(f"{name}: no base {board.stem}.{kind}")
        if not family["nvram"]:
            gaps.append(f"{name}: no Apple NVRAM")
    for stepping in sorted({i["stepping"] for i in scan["bluetooth"]}):
        for kind in ("bin", "ptb"):
            if not any(i["stepping"] == stepping and i["kind"] == kind and
                       i["vendor"] is not None for i in scan["bluetooth"]):
                gaps.append(f"bluetooth {stepping}: no {board.bt_name} .{kind}")
    return gaps


def _superset_files(scan: dict) -> list[dict]:
    files = []
    for family in scan["families"].values():
        files += family["core"] + family["nvram"] + family["generic"]
    files += scan["bluetooth"]
    if scan["platform_config"] is not None:
        files.append(scan["platform_config"])
    return files


def stage_superset(board: Board, store_root: pathlib.Path,
                   output: pathlib.Path) -> dict:
    if output.exists():
        fail(f"refusing to overwrite an existing superset: {output}")
    scan = scan_store(board, store_root)
    gaps = audit_superset(board, scan)
    output.mkdir(parents=True)
    for item in _superset_files(scan):
        destination = output / item["path"]
        destination.parent.mkdir(parents=True, exist_ok=True)
        # copyfile follows the macOS alias: the superset holds real bytes,
        # which is what a Windows volume can carry.
        shutil.copyfile(store_root / item["path"], destination)
        if _sha256(destination) != item["sha256"]:
            fail(f"copy verification failed for {item['path']}")
    manifest = {
        "superset_schema_version": SUPERSET_SCHEMA_VERSION,
        "generator": "tools/stage-apple-bcm-wireless-firmware.py",
        "board": board.target,
        "machine": board.machine,
        "pci": dict(PCI),
        "source_store": str(store_root),
        "wifi": {"families": scan["families"]},
        "bluetooth": scan["bluetooth"],
        "platform_config": scan["platform_config"],
        "skipped_aliases": scan["skipped_aliases"],
        "known_gaps": gaps,
    }
    (output / "superset.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                          encoding="utf-8")
    return manifest


def load_superset(board: Board, root: pathlib.Path) -> dict:
    try:
        manifest = json.loads((root / "superset.json").read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read superset.json: {exc}")
    if manifest.get("superset_schema_version") != SUPERSET_SCHEMA_VERSION:
        fail("superset schema mismatch (stage it with this tool)")
    if manifest.get("board") != board.target:
        fail(f"superset is for {manifest.get('board')!r}, not {board.target}")
    return manifest


# --------------------------------------------------------------------------
# capture-macos
# --------------------------------------------------------------------------

def _run_plist(argv: list[str]) -> Any:
    try:
        out = subprocess.run(argv, capture_output=True, check=True,
                             timeout=120).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        fail(f"cannot run {argv[0]}: {exc}")
    try:
        return plistlib.loads(out)
    except Exception as exc:  # plistlib raises several unrelated types
        fail(f"cannot parse {argv[0]} output: {exc}")


def _adt_nodes(tree: Any) -> dict[str, dict]:
    """IODeviceTree plist -> {'/', '/chosen', '/arm-io/wlan', ...: props}."""
    roots: list[dict] = []

    def find(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("IORegistryEntryName") == "device-tree":
                roots.append(node)
                return
            for child in node.get("IORegistryEntryChildren", []):
                find(child)
        elif isinstance(node, list):
            for child in node:
                find(child)

    find(tree)
    if len(roots) != 1:
        fail("the IODeviceTree dump has no single device-tree root")
    nodes: dict[str, dict] = {}

    def walk(node: dict, path: str) -> None:
        nodes.setdefault(path or "/", node)
        for child in node.get("IORegistryEntryChildren", []):
            name = child.get("IORegistryEntryName", "?")
            walk(child, f"{path}/{name}")

    walk(roots[0], "")
    return nodes


def _strings(value: Any) -> list[str]:
    if not isinstance(value, bytes):
        fail("expected an ADT string property")
    return [part.decode("ascii", "replace") for part in value.split(b"\0") if part]


def _u32(value: Any) -> int:
    if not isinstance(value, bytes) or len(value) < 4:
        fail("expected an ADT u32 property")
    return int.from_bytes(value[:4], "little")


def _collect(tree: Any, key: str) -> list[Any]:
    found: list[Any] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if key in node:
                found.append(node[key])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(tree)
    return found


def _single(values: list[Any], what: str) -> Any:
    unique = []
    for value in values:
        if value not in unique:
            unique.append(value)
    if len(unique) != 1:
        fail(f"{what}: expected one value, the IORegistry has {len(unique)}")
    return unique[0]


def capture_from_sources(board: Board, store_root: pathlib.Path, adt_tree: Any,
                         hwid_tree: Any, requested_tree: Any,
                         bluetooth_json: Any) -> dict:
    """Derive the OTP selectors, each from one source and checked by another."""
    nodes = _adt_nodes(adt_tree)
    root = nodes.get("/")
    chosen = nodes.get("/chosen")
    wlan = nodes.get("/arm-io/wlan")
    if root is None or chosen is None or wlan is None:
        fail("the IODeviceTree dump lacks /, /chosen or /arm-io/wlan")
    machine = {
        "target": _strings(root.get("target-type"))[0],
        "chip_id": f"0x{_u32(chosen.get('chip-id')):x}",
        "board_id": _u32(chosen.get("board-id")),
        "model": _strings(root.get("model"))[0],
        "compatible": _strings(root.get("compatible")),
        "board_type": "apple," + _strings(wlan.get("module-instance"))[0],
    }
    if board.live_machine is not None and machine != board.live_machine:
        fail(f"this machine is not the measured {board.target}: {machine}")
    if machine["board_type"] != board.board_type:
        fail(f"ADT wlan module-instance gives {machine['board_type']}, not "
             f"{board.board_type}")

    sku = wlan.get("wifi-antenna-sku-info")
    if not isinstance(sku, bytes) or len(sku) < 10:
        fail("ADT /arm-io/wlan has no wifi-antenna-sku-info")
    antenna = sku[8:16].split(b"\0")[0].decode("ascii", "replace")
    if not TOKEN_RE.fullmatch(antenna):
        fail(f"antenna SKU {antenna!r} is not a token")

    hwid = _single(_collect(hwid_tree, "HWIdentifiers"), "HWIdentifiers")
    if not isinstance(hwid, dict):
        fail("HWIdentifiers is not a dictionary")
    if str(hwid.get("C")) != "4388":
        fail(f"HWIdentifiers chip {hwid.get('C')!r} is not 4388")
    if hwid.get("P") != board.stem:
        fail(f"HWIdentifiers platform {hwid.get('P')!r} is not {board.stem}")
    otp = {
        "wifi_chip_revision": str(hwid.get("s", "")),
        "wifi_module": str(hwid.get("M", "")),
        "wifi_vendor": str(hwid.get("V", "")),
        "wifi_version": str(hwid.get("m", "")),
        "antenna_sku": antenna,
    }

    requested = _single(_collect(requested_tree, "RequestedFiles"),
                        "RequestedFiles")
    if isinstance(requested, list) and len(requested) == 1:
        requested = requested[0]
    if not isinstance(requested, dict):
        fail("RequestedFiles is not a dictionary")
    family = f"C-4388__s-{otp['wifi_chip_revision']}/"
    firmware = requested.get("Firmware", "")
    if firmware != f"{family}{board.stem}.trx":
        fail(f"macOS requested firmware {firmware!r}, not {family}{board.stem}.trx")
    nvram = str(requested.get("NVRAM", ""))
    if not nvram.startswith(family):
        fail(f"macOS NVRAM {nvram!r} is not in {family}")
    match = board.nvram_re.fullmatch(nvram[len(family):])
    if match is None:
        fail(f"macOS NVRAM {nvram!r} is not a {board.stem} NVRAM name")
    for group, key in (("module", "wifi_module"), ("vendor", "wifi_vendor"),
                       ("version", "wifi_version")):
        if match.group(group) != otp[key]:
            fail(f"macOS NVRAM {group} {match.group(group)!r} disagrees with "
                 f"HWIdentifiers {otp[key]!r}")
    if match.group("antenna") not in (None, antenna):
        fail(f"macOS NVRAM antenna {match.group('antenna')!r} disagrees with "
             f"the ADT antenna SKU {antenna!r}")

    controller = None
    for entry in (bluetooth_json or {}).get("SPBluetoothDataType", []):
        if isinstance(entry, dict) and isinstance(
                entry.get("controller_properties"), dict):
            controller = entry["controller_properties"]
    if controller is None:
        fail("system_profiler reports no Bluetooth controller")
    chipset = str(controller.get("controller_chipset", ""))
    chip_match = re.fullmatch(r"BCM_?4388([A-Za-z][0-9])", chipset)
    if chip_match is None:
        fail(f"Bluetooth chipset {chipset!r} is not a BCM4388")
    stepping = chip_match.group(1).upper()
    version = str(controller.get("controller_firmwareVersion", ""))
    bt_root = store_root / "bluetooth"
    loaded = [p.name for p in sorted(bt_root.iterdir())
              if board.bt_re.fullmatch(p.name) and p.suffix == ".bin"
              and bt_firmware_version(p.name) == version] if bt_root.is_dir() else []
    if len(loaded) != 1:
        fail(f"Bluetooth firmware {version!r} matches {len(loaded)} "
             f"{board.bt_name} files in {bt_root}; cannot name its vendor")
    vendor = bt_vendor_selector(loaded[0])
    if vendor is None:
        fail(f"{loaded[0]} has no proven OTP vendor token")
    if board.bt_re.fullmatch(loaded[0]).group("stepping").upper() != stepping:
        fail("the loaded Bluetooth firmware's stepping disagrees with the chipset")
    if stepping != otp["wifi_chip_revision"].upper():
        fail(f"Bluetooth stepping {stepping} differs from the Wi-Fi revision "
             f"{otp['wifi_chip_revision']} of the same die")
    otp["bluetooth_stepping"] = stepping
    otp["bluetooth_vendor"] = vendor

    for key, pattern in (("wifi_chip_revision", REVISION_RE),
                         ("wifi_module", TOKEN_RE), ("wifi_vendor", TOKEN_RE),
                         ("wifi_version", VERSION_RE),
                         ("antenna_sku", TOKEN_RE),
                         ("bluetooth_stepping", REVISION_RE),
                         ("bluetooth_vendor", TOKEN_RE)):
        if not pattern.fullmatch(otp[key]):
            fail(f"derived otp.{key} {otp[key]!r} has an invalid format")
    return {
        "schema_version": OTP_SCHEMA_VERSION,
        "generator": "tools/stage-apple-bcm-wireless-firmware.py capture-macos",
        "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds"),
        "machine": machine,
        "otp": {key: otp[key] for key in OTP_KEYS},
        "evidence": {
            "wifi": {
                "hw_identifiers": {k: hwid[k] for k in sorted(hwid)
                                   if k in ("C", "s", "P", "M", "V", "m")},
                "requested_files": {k: requested[k] for k in sorted(requested)
                                    if isinstance(requested[k], str)},
                "antenna_source": "ADT /arm-io/wlan wifi-antenna-sku-info[8:16]",
            },
            "bluetooth": {
                "chipset": chipset,
                "firmware_version": version,
                "firmware_file": loaded[0],
                "vendor_source": "file macOS loaded (system_profiler version)",
            },
        },
    }


def capture_macos(board: Board, store_root: pathlib.Path) -> dict:
    """Live, read-only capture on the target's own macOS."""
    adt = _run_plist([IOREG, "-a", "-p", "IODeviceTree", "-l", "-w0"])
    hwid = _run_plist([IOREG, "-a", "-l", "-w0", "-r", "-k", "HWIdentifiers"])
    requested = _run_plist([IOREG, "-a", "-l", "-w0", "-r", "-k",
                            "RequestedFiles"])
    try:
        bt_out = subprocess.run([SYSTEM_PROFILER, "SPBluetoothDataType",
                                 "-json"], capture_output=True, check=True,
                                timeout=120).stdout
        bluetooth = json.loads(bt_out)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        fail(f"cannot read system_profiler Bluetooth data: {exc}")
    return capture_from_sources(board, store_root, adt, hwid, requested,
                                bluetooth)


def load_otp(board: Board, path: pathlib.Path) -> dict:
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read the OTP capture: {exc}")
    if not isinstance(data, dict) or data.get("schema_version") != OTP_SCHEMA_VERSION:
        fail("OTP capture schema mismatch")
    if board.live_machine is not None and data.get("machine") != board.live_machine:
        fail(f"OTP capture is not from the measured {board.target}")
    if (data.get("machine") or {}).get("board_type") != board.board_type:
        fail(f"OTP capture board_type is not {board.board_type}")
    otp = data.get("otp")
    if not isinstance(otp, dict) or set(otp) != set(OTP_KEYS):
        fail("OTP capture must hold exactly the seven selectors")
    for key in OTP_KEYS:
        if not isinstance(otp[key], str) or not otp[key]:
            fail(f"otp.{key} is empty")
    return data


# --------------------------------------------------------------------------
# calibration sources
# --------------------------------------------------------------------------

def calibration_from_factory(board: Board, directory: pathlib.Path,
                             wifi_mode: str, legacy_alias: bool) -> list[dict]:
    if "fdr" not in board.calibration_sources:
        fail(f"{board.target} does not take factory-data calibration")
    fdr = _load_sibling("apple_factory_data", "apple_factory_data.py")
    try:
        manifest = fdr.load_manifest(directory)
    except fdr.FactoryDataError as exc:
        fail(str(exc))
    by_role = manifest["_by_role"]
    bf = by_role.get("bluetooth_taurus_bf_calibration")
    if bf is None:
        fail("the factory calibration has no BTBF (Bluetooth beamforming)")
    out = [{"role": "bluetooth_taurus_bf_calibration", "source": bf["_path"],
            "name": BT_BF_NAME, "provenance": "factory-data BWCl.BTBF"}]
    if legacy_alias:
        out.append({"role": "bluetooth_taurus_calibration",
                    "source": bf["_path"], "name": BT_PLAIN_NAME,
                    "provenance": "alias of BWCl.BTBF for drivers that still "
                                  "require the role (BCM4388 never sends it)"})
    if wifi_mode == "fdr":
        wcal = by_role.get("wifi_calibration_fdr")
        if wcal is None:
            fail("--wifi-cal fdr, but the factory calibration has no WCAL")
        out.append({"role": "wifi_calibration_msf", "source": wcal["_path"],
                    "name": WIFI_FDR_NAME, "provenance": "factory-data BWCl.WCAL"})
    return out


def calibration_from_adt(board: Board, directory: pathlib.Path) -> list[dict]:
    """The upstream J414s ADT capture (capture.json + three blobs)."""
    if "adt" not in board.calibration_sources:
        fail(f"{board.target} has no calibration in its ADT; use --factory-cal")
    try:
        manifest = json.loads((directory / "capture.json").read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read the ADT capture manifest: {exc}")
    if manifest.get("schema_version") != ADT_CAPTURE_SCHEMA_VERSION:
        fail("ADT capture schema mismatch")
    if board.live_machine is not None and manifest.get("machine") != board.live_machine:
        fail(f"ADT capture is not from the measured {board.target}")
    by_role = {e.get("role"): e for e in manifest.get("files", [])
               if isinstance(e, dict)}
    out = []
    for role, name in (("wifi_calibration_msf", WIFI_MSF_NAME),
                       ("bluetooth_taurus_bf_calibration", BT_BF_NAME),
                       ("bluetooth_taurus_calibration", BT_PLAIN_NAME)):
        entry = by_role.get(role)
        if entry is None or entry.get("path") != name:
            fail(f"ADT capture does not pin {role} to {name}")
        source = directory / name
        if not source.is_file() or _sha256(source) != entry.get("sha256"):
            fail(f"ADT capture blob missing or drifted: {name}")
        out.append({"role": role, "source": source, "name": name,
                    "provenance": "ADT capture"})
    return out


# --------------------------------------------------------------------------
# resolve / validate
# --------------------------------------------------------------------------

def select_pinned_files(board: Board, superset: dict, otp: dict) -> dict[str, dict]:
    family_name = "C-4388__s-" + otp["wifi_chip_revision"].upper()
    family = superset["wifi"]["families"].get(family_name)
    if family is None:
        fail(f"superset has no {family_name}; staged: "
             + ", ".join(sorted(superset["wifi"]["families"])))
    selected: dict[str, dict] = {}
    roles = {"trx": "wifi_firmware", "clmb": "wifi_clm", "txcb": "wifi_txcap",
             "sig": "wifi_signature"}
    for item in family["core"]:
        if item["antenna"] is None and item["kind"] in roles:
            selected[roles[item["kind"]]] = item
    for role in ("wifi_firmware", "wifi_clm", "wifi_txcap"):
        if role not in selected:
            fail(f"{family_name} has no base file for {role}")
    if "wifi_signature" not in selected and "wifi_signature" in board.required_roles:
        fail(f"{family_name} has no {board.stem}.sig")
    candidates = [i for i in family["nvram"]
                  if i["module"] == otp["wifi_module"]
                  and i["vendor"] == otp["wifi_vendor"]
                  and i["version"] == otp["wifi_version"]
                  and i["antenna"] in (None, otp["antenna_sku"])]
    if not candidates:
        fail(f"{family_name} has no NVRAM for M-{otp['wifi_module']} "
             f"V-{otp['wifi_vendor']} m-{otp['wifi_version']} "
             f"antenna {otp['antenna_sku']}")
    # The antenna-matched name is what macOS requests (P-sakhalin-X0_...);
    # the antenna-less file is the fallback, as in the Asahi candidate order.
    selected["wifi_nvram"] = sorted(
        candidates, key=lambda i: (i["antenna"] is None, i["source_name"]))[0]
    token = BT_TOKEN_FOR_SELECTOR.get(otp["bluetooth_vendor"])
    if token is None:
        fail(f"Bluetooth OTP vendor {otp['bluetooth_vendor']!r} has no proven "
             "macOS file-name token")
    for role, kind in (("bluetooth_firmware", "bin"), ("bluetooth_ptb", "ptb")):
        matches = [i for i in superset["bluetooth"]
                   if i["kind"] == kind
                   and i["stepping"] == otp["bluetooth_stepping"].upper()
                   and i["vendor"] == otp["bluetooth_vendor"]]
        if len(matches) != 1:
            fail(f"superset holds {len(matches)} {board.bt_name} .{kind} for "
                 f"stepping {otp['bluetooth_stepping']} vendor {token}; "
                 "exactly one is required")
        selected[role] = matches[0]
    return selected


def _generic_calibration(board: Board, superset: dict, otp: dict) -> dict:
    family = superset["wifi"]["families"].get(
        "C-4388__s-" + otp["wifi_chip_revision"].upper(), {})
    for item in family.get("generic", []):
        if item["kind"] == "gen_cal" and item["source_name"] in board.wifi_calibration_names:
            return item
    fail(f"--wifi-cal generic, but the superset has no {board.stem}_gen.cal "
         "this board accepts")
    raise AssertionError  # unreachable


def resolve_package(board: Board, superset_root: pathlib.Path,
                    otp_path: pathlib.Path, output: pathlib.Path, *,
                    factory_cal: Optional[pathlib.Path] = None,
                    adt_capture: Optional[pathlib.Path] = None,
                    wifi_cal: Optional[str] = None,
                    legacy_alias: bool = False,
                    no_calibration: bool = False) -> pathlib.Path:
    if output.exists():
        fail(f"refusing to overwrite an existing package: {output}")
    if no_calibration:
        # Wi-Fi-only package before the factory data can be read (Bluetooth refuses it).
        if factory_cal is not None or adt_capture is not None:
            fail("--no-calibration excludes --factory-cal and --capture")
        if "bluetooth_taurus_bf_calibration" in board.required_roles:
            fail(f"{board.target} requires the Bluetooth calibration; "
                 "use --factory-cal or --capture")
        if wifi_cal not in (None, "generic", "none"):
            fail("--no-calibration takes --wifi-cal generic or none")
        if legacy_alias:
            fail("--bt-legacy-cal-alias applies to --factory-cal only")
    elif (factory_cal is None) == (adt_capture is None):
        fail("give exactly one calibration source: --factory-cal or --capture")
    superset = load_superset(board, superset_root)
    otp_doc = load_otp(board, otp_path)
    otp = otp_doc["otp"]
    selected = select_pinned_files(board, superset, otp)

    if no_calibration:
        mode = wifi_cal or "generic"
        calibration = []
        if mode == "generic":
            selected["wifi_calibration_msf"] = _generic_calibration(
                board, superset, otp)
        elif "wifi_calibration_msf" in board.required_roles:
            fail(f"{board.target} requires a Wi-Fi calibration")
        cal_provenance = {"source": "none", "wifi_cal": mode}
    elif factory_cal is not None:
        mode = wifi_cal or "fdr"
        if mode not in ("fdr", "generic", "none"):
            fail(f"unknown --wifi-cal {mode!r}")
        calibration = calibration_from_factory(board, factory_cal, mode,
                                               legacy_alias)
        if mode == "generic":
            selected["wifi_calibration_msf"] = _generic_calibration(
                board, superset, otp)
        elif mode == "none" and "wifi_calibration_msf" in board.required_roles:
            fail(f"{board.target} requires a Wi-Fi calibration")
        cal_provenance = {"source": "factory-data",
                          "manifest_sha256": _sha256(
                              factory_cal / "factory-calibration.json"),
                          "wifi_cal": mode, "legacy_alias": legacy_alias}
    else:
        if wifi_cal not in (None, "adt"):
            fail("--wifi-cal applies to --factory-cal only")
        if legacy_alias:
            fail("--bt-legacy-cal-alias applies to --factory-cal only")
        calibration = calibration_from_adt(board, adt_capture)
        cal_provenance = {"source": "adt-capture",
                          "manifest_sha256": _sha256(adt_capture / "capture.json")}

    files: list[dict] = []
    extras: list[dict] = []
    output.mkdir(parents=True)
    for role in ALL_ROLES:
        if role not in selected:
            continue
        item = selected[role]
        source = superset_root / item["path"]
        if not source.is_file() or _sha256(source) != item["sha256"]:
            fail(f"superset file missing or drifted: {item['path']}")
        destination = output / item["source_name"]
        shutil.copyfile(source, destination)
        files.append({"role": role, "path": destination.name,
                      "source_name": item["source_name"],
                      "sha256": item["sha256"]})
    for cal in calibration:
        destination = output / cal["name"]
        shutil.copyfile(cal["source"], destination)
        files.append({"role": cal["role"], "path": cal["name"],
                      "source_name": cal["name"],
                      "sha256": _sha256(destination),
                      "provenance": cal["provenance"]})
    # macOS also loads <stem>-<antenna>.pcfb ("Platcfg"); no driver role
    # consumes it yet, so it rides along as an extra, outside "files".
    family = superset["wifi"]["families"]["C-4388__s-" + otp["wifi_chip_revision"].upper()]
    pcfb = sorted((i for i in family["core"] if i["kind"] == "pcfb"
                   and i["antenna"] in (otp["antenna_sku"], None)),
                  key=lambda i: (i["antenna"] is None, i["source_name"]))
    if pcfb:
        source = superset_root / pcfb[0]["path"]
        shutil.copyfile(source, output / pcfb[0]["source_name"])
        extras.append({"kind": "platform_config", "path": pcfb[0]["source_name"],
                       "sha256": pcfb[0]["sha256"],
                       "note": "requested by macOS (Platcfg); no driver role yet"})
    roles = {f["role"] for f in files}
    missing = sorted(board.required_roles - roles)
    if missing:
        fail("resolved package lacks required roles: " + ", ".join(missing))

    package = {
        "schema_version": PINNED_SCHEMA_VERSION,
        "machine": board.machine,
        "pci": dict(PCI),
        "otp": {key: otp[key] for key in OTP_KEYS},
        "firmware_source": {
            "wifi_family": "C-4388__s-" + otp["wifi_chip_revision"].upper(),
            "superset_store": superset.get("source_store"),
        },
        "capture_provenance": {
            "machine": otp_doc.get("machine"),
            "otp_manifest_sha256": _sha256(otp_path),
            "otp_captured_at": otp_doc.get("captured_at"),
            "calibration": cal_provenance,
        },
        "files": files,
        "extras": extras,
    }
    (output / "manifest.json").write_text(json.dumps(package, indent=2) + "\n",
                                          encoding="utf-8")
    write_sha256sums(output)
    validate_package(output / "manifest.json")
    return output / "manifest.json"


def write_sha256sums(directory: pathlib.Path) -> None:
    lines = [f"{_sha256(p)}  {p.name}" for p in sorted(directory.iterdir())
             if p.is_file() and p.name != "SHA256SUMS"]
    (directory / "SHA256SUMS").write_text("\n".join(lines) + "\n",
                                          encoding="ascii")


def validate_rules(board: Board, manifest: dict) -> dict[str, dict]:
    """Python side of AppleBcmWifiManifestParse (board table included)."""
    if manifest.get("schema_version") != PINNED_SCHEMA_VERSION:
        fail("schema_version must be 2")
    if manifest.get("machine") != board.machine:
        fail("machine identity mismatch")
    if manifest.get("pci") != PCI:
        fail("pci identity mismatch")
    otp = manifest.get("otp")
    if not isinstance(otp, dict) or set(otp) != set(OTP_KEYS):
        fail("otp must contain exactly the 7 required selector fields")
    for key, pattern in (("wifi_chip_revision", REVISION_RE),
                         ("wifi_module", TOKEN_RE), ("wifi_vendor", TOKEN_RE),
                         ("wifi_version", VERSION_RE), ("antenna_sku", TOKEN_RE),
                         ("bluetooth_stepping", REVISION_RE),
                         ("bluetooth_vendor", TOKEN_RE)):
        if not isinstance(otp[key], str) or not pattern.fullmatch(otp[key]):
            fail(f"otp.{key} has an invalid format")
    family = "C-4388__s-" + otp["wifi_chip_revision"].upper()
    if (manifest.get("firmware_source") or {}).get("wifi_family") != family:
        fail(f"firmware_source.wifi_family must be {family!r}")
    by_role: dict[str, dict] = {}
    for entry in manifest.get("files", []):
        role = entry.get("role")
        if role not in ALL_ROLES:
            fail(f"unknown role {role!r}")
        if role in by_role:
            fail(f"duplicate role {role}")
        if not SHA256_RE.fullmatch(str(entry.get("sha256", ""))):
            fail(f"{role}.sha256 must be a 64-digit hex digest")
        by_role[role] = entry
    missing = sorted(board.required_roles - set(by_role))
    if missing:
        fail("missing roles: " + ", ".join(missing))
    for role, kind in (("wifi_firmware", "trx"), ("wifi_clm", "clmb"),
                       ("wifi_txcap", "txcb"), ("wifi_signature", "sig")):
        entry = by_role.get(role)
        if entry is not None and entry["source_name"] != f"{board.stem}.{kind}":
            fail(f"{role}.source_name must be {board.stem}.{kind}")
    entry = by_role.get("wifi_calibration_msf")
    if entry is not None and entry["source_name"] not in board.wifi_calibration_names:
        fail("wifi calibration source_name is not one this board ships: "
             f"{entry['source_name']!r}")
    for role, name in (("bluetooth_taurus_bf_calibration", BT_BF_NAME),
                       ("bluetooth_taurus_calibration", BT_PLAIN_NAME)):
        entry = by_role.get(role)
        if entry is not None and entry["source_name"] != name:
            fail(f"{role}.source_name must be {name}")
    match = board.nvram_re.fullmatch(by_role["wifi_nvram"]["source_name"])
    if match is None:
        fail(f"wifi_nvram.source_name is not a {board.stem} NVRAM name")
    for group, key in (("module", "wifi_module"), ("vendor", "wifi_vendor"),
                       ("version", "wifi_version")):
        if match.group(group) != otp[key]:
            fail(f"wifi_nvram {group} does not match otp.{key}")
    if match.group("antenna") not in (None, otp["antenna_sku"]):
        fail("wifi_nvram antenna suffix does not match otp.antenna_sku")
    token = BT_TOKEN_FOR_SELECTOR.get(otp["bluetooth_vendor"])
    if token is None:
        fail("bluetooth OTP vendor has no proven macOS-filename mapping")
    for role, suffix in (("bluetooth_firmware", "bin"), ("bluetooth_ptb", "ptb")):
        name = by_role[role]["source_name"]
        match = board.bt_re.fullmatch(name)
        if match is None or match.group("kind").lower() != suffix:
            fail(f"{role}.source_name is not a {board.bt_name} .{suffix} name")
        if match.group("stepping").lower() != otp["bluetooth_stepping"].lower():
            fail(f"{role} stepping does not match otp.bluetooth_stepping")
        if f"_{token}_" not in name.upper():
            fail(f"{role} vendor does not match otp.bluetooth_vendor")
    return by_role


def validate_package(manifest_path: pathlib.Path) -> list[tuple[str, str, int]]:
    try:
        manifest = json.loads(manifest_path.read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read manifest: {exc}")
    board = board_by_type((manifest.get("machine") or {}).get("board_type", ""))
    by_role = validate_rules(board, manifest)
    root = manifest_path.parent.resolve()
    verified = []
    for role, entry in sorted(by_role.items()):
        candidate = (root / entry["path"]).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            fail(f"{role}.path escapes the package directory")
        if not candidate.is_file():
            fail(f"{role} file does not exist: {entry['path']}")
        if _sha256(candidate) != entry["sha256"].lower():
            fail(f"{role} SHA-256 mismatch")
        verified.append((role, entry["path"], candidate.stat().st_size))
    return verified


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    stage = sub.add_parser("stage", help="copy one board's superset")
    stage.add_argument("--board", required=True, choices=sorted(BOARDS))
    stage.add_argument("--store-root", type=pathlib.Path,
                       default=pathlib.Path("/usr/share/firmware"))
    stage.add_argument("--output", type=pathlib.Path, required=True)
    capture = sub.add_parser("capture-macos",
                             help="OTP selectors from this machine's macOS")
    capture.add_argument("--board", required=True, choices=sorted(BOARDS))
    capture.add_argument("--store-root", type=pathlib.Path,
                         default=pathlib.Path("/usr/share/firmware"))
    capture.add_argument("--output", type=pathlib.Path, required=True)
    resolve = sub.add_parser("resolve", help="emit the pinned package")
    resolve.add_argument("--board", required=True, choices=sorted(BOARDS))
    resolve.add_argument("--superset", type=pathlib.Path, required=True)
    resolve.add_argument("--otp", type=pathlib.Path, required=True)
    resolve.add_argument("--factory-cal", type=pathlib.Path,
                         help="tools/apple_factory_data.py extract output")
    resolve.add_argument("--capture", type=pathlib.Path,
                         help="ADT calibration capture (J414s)")
    resolve.add_argument("--wifi-cal", choices=("fdr", "generic", "none"),
                         help="Wi-Fi calibration with --factory-cal "
                              "(default fdr)")
    resolve.add_argument("--bt-legacy-cal-alias", action="store_true",
                         help="also stage BTBF as bluetooth_taurus_calibration "
                              "for Bluetooth drivers that still require it")
    resolve.add_argument("--no-calibration", action="store_true",
                         help="Wi-Fi-only package with no factory calibration "
                              "(boards whose Bluetooth calibration is optional "
                              "to the Wi-Fi manifest; --wifi-cal generic or none)")
    resolve.add_argument("--output", type=pathlib.Path, required=True)
    validate = sub.add_parser("validate", help="re-check a resolved package")
    validate.add_argument("manifest", type=pathlib.Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "stage":
            manifest = stage_superset(board_for(args.board), args.store_root,
                                      args.output)
            count = sum(len(f["core"]) + len(f["nvram"]) + len(f["generic"])
                        for f in manifest["wifi"]["families"].values())
            count += len(manifest["bluetooth"])
            print(f"{args.board} superset staged: families="
                  f"{sorted(manifest['wifi']['families'])} files={count} "
                  f"gaps={len(manifest['known_gaps'])}")
            for gap in manifest["known_gaps"]:
                print(f"  known gap: {gap}")
        elif args.command == "capture-macos":
            if args.output.exists():
                fail(f"refusing to overwrite {args.output}")
            capture_doc = capture_macos(board_for(args.board), args.store_root)
            args.output.write_text(json.dumps(capture_doc, indent=2) + "\n",
                                   encoding="utf-8")
            print(f"{args.board} OTP selectors: " + " ".join(
                f"{k}={v}" for k, v in capture_doc["otp"].items()))
        elif args.command == "resolve":
            path = resolve_package(board_for(args.board), args.superset,
                                   args.otp, args.output,
                                   factory_cal=args.factory_cal,
                                   adt_capture=args.capture,
                                   wifi_cal=args.wifi_cal,
                                   legacy_alias=args.bt_legacy_cal_alias,
                                   no_calibration=args.no_calibration)
            print(f"{args.board} pinned package resolved: {path}")
        else:
            for role, relative, size in validate_package(args.manifest):
                print(f"verified {role}: {relative} ({size} bytes)")
            print("package verified")
    except StageError as exc:
        print(f"wireless firmware staging failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
