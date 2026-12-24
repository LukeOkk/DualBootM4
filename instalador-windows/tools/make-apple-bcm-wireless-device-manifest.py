#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Emit the device-facing BCM4388 firmware tree for any board in the table.

Generalises tools/make-j414s-wireless-device-manifest.py (kept for J414s) to
the board table of tools/stage-apple-bcm-wireless-firmware.py, so J773g
(sakhalin, BCM4388 C2) gets the same treatment:

  * every blob is re-hashed and checked against the resolved package;
  * every "path" becomes an NT object-manager path under the directory the
    package will occupy on the Windows volume (AppleBcmWifiOpenBlobPath and
    AppleBcmBluetooth hand it to ZwCreateFile with no base directory);
  * the emitted manifest carries exactly the keys AppleBcmWifiManifestParse
    consumes, and passes the Python mirror of the board rules first;
  * roles the board may omit (J773g: Wi-Fi calibration, plain taurus) are
    simply absent; they are never invented.

The output directory (created, never overwritten) holds:

  blobs/                              the files plus manifest.json
  ntasi-wireless-firmware-install.cmd copies blobs\\ to <drive>\\NTASI\\wireless
  SHA256SUMS                          sha256sum format, for the blobs
  provenance.json                     where each byte came from (no addresses)

The install script runs in full Windows (no argument: the drive of the
device root, normally C:) or in WinPE/installer against the installed system
(argument: its drive letter, e.g. W:). Online it re-asserts the INF values
where each driver reads them: ManifestPath on the Wi-Fi devnode's Device
Parameters (PLUGPLAY_REGKEY_DEVICE, PCI\\VEN_14E4&DEV_4434) and
FirmwarePackagePath on the Bluetooth DRIVER key (PLUGPLAY_REGKEY_DRIVER,
Control\\Class\\<the devnode's Driver value>, DEV_5F72: AppleBcmBluetooth.inx
and AppleBcmBtQueryPackageDirectory); offline the INF sets them at device
install. With --addresses-from-macos it also provisions the Wi-Fi MAC
(Services\\AppleBcmWifi\\Parameters ProvisionedMacAddress, REG_BINARY, read
by AppleBcmWifiReadProvisionedMac) and records the Bluetooth address as
Services\\AppleBcmBluetooth\\Parameters ProvisionedBdAddress for the Write_BD_ADDR
step the Bluetooth driver does not have yet. Both are read from this Mac's ADT
(/chosen mac-address-wifi0, mac-address-bluetooth0) and only ever written into
the install script, never printed.

Like the package itself, the output holds Apple firmware and per-unit
calibration: create it outside every repository.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pathlib
import plistlib
import re
import shutil
import subprocess
import sys
from typing import Optional


def _load_stage():
    path = pathlib.Path(__file__).resolve().with_name(
        "stage-apple-bcm-wireless-firmware.py")
    spec = importlib.util.spec_from_file_location(
        "stage_apple_bcm_wireless_firmware", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


STAGE = _load_stage()

ROLE_ORDER = STAGE.ALL_ROLES
OTP_KEYS = STAGE.OTP_KEYS
# AppleBcmWifiCore.h APPLE_BCM_WIFI_MANIFEST_MAX_PATH / _MAX_NAME and
# AppleBcmWifi.h manifest/blob ceilings.
MAX_PATH = 260
MAX_NAME = 96
MAX_MANIFEST_BYTES = 1 * 1024 * 1024
MAX_BLOB_BYTES = 16 * 1024 * 1024
DEFAULT_DEVICE_ROOT = r"\??\C:\NTASI\wireless"
# drivers/AppleBcmWifi/AppleBcmWifi.inx [Device_FirmwarePolicy] and
# drivers/AppleBcmBluetooth/AppleBcmBluetooth.inx FirmwarePackagePath.
INF_MANIFEST_PATH = r"\??\C:\NTASI\wireless\manifest.json"
INF_PACKAGE_PATH = r"\??\C:\NTASI\wireless"
IOREG = "/usr/sbin/ioreg"


class ManifestError(ValueError):
    pass


def fail(message: str) -> None:
    raise ManifestError(message)


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_package(package: pathlib.Path):
    try:
        data = json.loads((package / "manifest.json").read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read the package manifest: {exc}")
    try:
        board = STAGE.board_by_type((data.get("machine") or {}).get("board_type", ""))
        by_role = STAGE.validate_rules(board, data)
    except STAGE.StageError as exc:
        fail(f"package does not satisfy its board rules: {exc}")
    for role, entry in by_role.items():
        source = (package / entry["path"]).resolve()
        try:
            source.relative_to(package.resolve())
        except ValueError:
            fail(f"{role}.path escapes the package directory")
        if not source.is_file():
            fail(f"{role} file does not exist in the package: {entry['path']}")
        size = source.stat().st_size
        if size == 0 or size > MAX_BLOB_BYTES:
            fail(f"{role} is {size} bytes, outside the driver's (0, "
                 f"{MAX_BLOB_BYTES}] blob limit")
        if _sha256(source) != entry["sha256"].lower():
            fail(f"{role} SHA-256 drifted since the package was resolved")
        entry["_source"] = source
        entry["_size"] = size
    return data, board, by_role


def nt_join(root: str, name: str) -> str:
    return root.rstrip("\\") + "\\" + name


def split_device_root(root: str) -> tuple[str, str]:
    """\\??\\C:\\NTASI\\wireless -> ('C:', 'NTASI\\wireless')."""
    match = re.fullmatch(r"\\\?\?\\([A-Za-z]:)\\(.+?)\\?", root)
    if match is None or "/" in root:
        fail(f"device root {root!r} must look like \\??\\C:\\dir\\subdir")
    return match.group(1).upper(), match.group(2)


def build_device_manifest(data: dict, board, by_role: dict,
                          device_root: str) -> dict:
    files = []
    for role in ROLE_ORDER:
        entry = by_role.get(role)
        if entry is None:
            continue
        path = nt_join(device_root, entry["_source"].name)
        if len(path) >= MAX_PATH:
            fail(f"{role} device path is {len(path)} chars, over the driver's "
                 f"{MAX_PATH}-byte field")
        if len(entry["source_name"]) >= MAX_NAME:
            fail(f"{role}.source_name is too long for the driver")
        files.append({"role": role, "path": path,
                      "source_name": entry["source_name"],
                      "sha256": entry["sha256"].lower()})
    otp = data["otp"]
    manifest = {
        "schema_version": 2,
        "machine": board.machine,
        "pci": dict(STAGE.PCI),
        "otp": {key: otp[key] for key in OTP_KEYS},
        "firmware_source": {
            "wifi_family": "C-4388__s-" + otp["wifi_chip_revision"].upper()},
        "files": files,
    }
    try:
        STAGE.validate_rules(board, manifest)
    except STAGE.StageError as exc:
        fail(f"device manifest fails the board rules: {exc}")
    for entry in files:
        if not entry["path"].startswith("\\??\\"):
            fail(f"{entry['role']}.path is not an NT object-manager path")
    return manifest


# --------------------------------------------------------------------------
# Addresses (opt-in)
# --------------------------------------------------------------------------

def _valid_unicast(value: bytes) -> bool:
    return (len(value) == 6 and value != b"\0" * 6 and value != b"\xff" * 6
            and not value[0] & 1)


def read_addresses_from_adt(plist_bytes: Optional[bytes] = None) -> dict:
    """Wi-Fi and Bluetooth addresses from this Mac's ADT /chosen (read-only)."""
    if plist_bytes is None:
        try:
            plist_bytes = subprocess.run(
                [IOREG, "-a", "-p", "IODeviceTree", "-r", "-n", "chosen", "-d", "1"],
                capture_output=True, check=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            fail(f"cannot read the ADT: {exc}")
    try:
        tree = plistlib.loads(plist_bytes)
    except Exception as exc:  # plistlib raises several unrelated types
        fail(f"cannot parse the ADT dump: {exc}")
    found: dict[str, bytes] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            for key in ("mac-address-wifi0", "mac-address-bluetooth0"):
                value = node.get(key)
                if isinstance(value, bytes):
                    found.setdefault(key, value)
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(tree)
    wifi = found.get("mac-address-wifi0")
    bt = found.get("mac-address-bluetooth0")
    if wifi is None or not _valid_unicast(wifi):
        fail("ADT /chosen mac-address-wifi0 is absent or not a unicast address")
    if bt is None or not _valid_unicast(bt):
        fail("ADT /chosen mac-address-bluetooth0 is absent or not a unicast "
             "address")
    return {"wifi": wifi.hex().upper(), "bluetooth": bt.hex().upper()}


# --------------------------------------------------------------------------
# Install script
# --------------------------------------------------------------------------

INSTALL_CMD = r"""@echo off
setlocal enabledelayedexpansion
rem SPDX-License-Identifier: MIT
rem Generated by tools/make-apple-bcm-wireless-device-manifest.py
rem for __TARGET__ (__BOARD_TYPE__, Wi-Fi family __FAMILY__).
rem
rem   ntasi-wireless-firmware-install.cmd            running Windows (online)
rem   ntasi-wireless-firmware-install.cmd W:         installed system on W:
rem                                                  (WinPE / installer)
rem
rem Copies blobs\ to <drive>\__SUBDIR__ (the drivers open
rem __DEVICE_ROOT__\<name>), checks every file, and online re-asserts the INF
rem registry values. Uses reg.exe and find.exe (both exist in WinPE); certutil
rem is used for the SHA-256 check only when present. The NT paths contain "?",
rem so they are never placed in a FOR set (FOR would read them as wildcards).

set "SOURCE=%~dp0blobs"
set "SUBDIR=__SUBDIR__"
set "MANIFESTPATH=__DEVICE_ROOT__\manifest.json"
set "PACKAGEPATH=__DEVICE_ROOT__"
set "MODE=online"
set "DRIVE=__DRIVE__"
if not "%~1"=="" (
    set "DRIVE=%~d1"
    set "MODE=offline"
)
if /i "!DRIVE!"=="%SystemDrive%" set "MODE=online"
set "TARGET=!DRIVE!\%SUBDIR%"

echo [ntasi] wireless firmware: !MODE! install into "!TARGET!"
if not exist "%SOURCE%\manifest.json" (
    echo [ntasi] FATAL: payload not found next to this script: "%SOURCE%"
    exit /b 2
)
if "!MODE!"=="offline" if not exist "!DRIVE!\Windows\System32\config\SYSTEM" (
    echo [ntasi] FATAL: !DRIVE! does not hold an installed Windows
    exit /b 2
)
if not exist "!TARGET!" mkdir "!TARGET!" || exit /b 2
copy /y "%SOURCE%\*" "!TARGET!\" >nul || exit /b 2

set "HAVE_CERTUTIL=0"
if exist "%SystemRoot%\System32\certutil.exe" set "HAVE_CERTUTIL=1"
for %%E in (__FILE_HASHES__) do (
    for /f "tokens=1,2 delims=|" %%A in ("%%~E") do (
        if not exist "%TARGET%\%%A" (
            echo [ntasi] FATAL: %%A did not land in "%TARGET%"
            exit /b 3
        )
        if "!HAVE_CERTUTIL!"=="1" (
            set "GOT=none"
            for /f "delims=" %%H in ('certutil -hashfile "%TARGET%\%%A" SHA256 ^| find /v ":"') do if "!GOT!"=="none" set "GOT=%%H"
            set "GOT=!GOT: =!"
            if /i not "!GOT!"=="%%B" (
                echo [ntasi] FATAL: SHA-256 mismatch for %%A
                exit /b 4
            )
        )
    )
)
if "!HAVE_CERTUTIL!"=="1" (
    echo [ntasi] payload staged and SHA-256 verified
) else (
    echo [ntasi] payload staged; no certutil here, the drivers verify the SHA-256 pins at load
)

if "!MODE!"=="offline" goto offline
call :setdev DEV_4434 ManifestPath "%MANIFESTPATH%"
call :setdrv DEV_5F72 FirmwarePackagePath "%PACKAGEPATH%"
__ONLINE_ADDRESSES__
goto done

:offline
__OFFLINE_ADDRESSES__
goto done

:setdev
set "FOUND=0"
for /f "delims=" %%K in ('reg query "HKLM\SYSTEM\CurrentControlSet\Enum\PCI" /f "VEN_14E4&%~1" /k 2^>nul ^| find "VEN_14E4"') do (
    for /f "delims=" %%I in ('reg query "%%K" 2^>nul ^| find "\PCI\"') do (
        reg add "%%I\Device Parameters" /v %~2 /t REG_SZ /d "%~3" /f >nul 2>&1 && (
            set "FOUND=1"
            echo [ntasi] %~2 set on %%I
        )
    )
)
if "!FOUND!"=="0" echo [ntasi] note: no PCI\VEN_14E4^&%~1 devnode yet; the INF sets %~2 at install
exit /b 0

:setdrv
rem AppleBcmBluetooth reads %~2 from its DRIVER software key (PLUGPLAY_REGKEY_DRIVER,
rem Control\Class\ plus the devnode Driver value), never Device Parameters.
set "FOUND=0"
for /f "delims=" %%K in ('reg query "HKLM\SYSTEM\CurrentControlSet\Enum\PCI" /f "VEN_14E4&%~1" /k 2^>nul ^| find "VEN_14E4"') do (
    for /f "delims=" %%I in ('reg query "%%K" 2^>nul ^| find "\PCI\"') do (
        for /f "tokens=3" %%D in ('reg query "%%I" /v Driver 2^>nul ^| find "REG_SZ"') do (
            reg add "HKLM\SYSTEM\CurrentControlSet\Control\Class\%%D" /v %~2 /t REG_SZ /d "%~3" /f >nul 2>&1 && (
                set "FOUND=1"
                echo [ntasi] %~2 set on the driver key of %%I
            )
        )
    )
)
if "!FOUND!"=="0" echo [ntasi] note: no installed PCI\VEN_14E4^&%~1 driver yet; the INF sets %~2 at install
exit /b 0

:done
echo [ntasi] done. Bring-up stages: AppleBcmWifi / AppleBcmBluetooth telemetry under HKLM\SYSTEM\CurrentControlSet\Services
exit /b 0
"""

ONLINE_ADDRESSES = r"""reg add "HKLM\SYSTEM\CurrentControlSet\Services\AppleBcmWifi\Parameters" /v ProvisionedMacAddress /t REG_BINARY /d __WIFI__ /f >nul || exit /b 5
reg add "HKLM\SYSTEM\CurrentControlSet\Services\AppleBcmBluetooth\Parameters" /v ProvisionedBdAddress /t REG_BINARY /d __BT__ /f >nul || exit /b 5
echo [ntasi] Wi-Fi and Bluetooth addresses provisioned"""

OFFLINE_ADDRESSES = r"""reg load HKLM\NTASI_OFFLINE "!DRIVE!\Windows\System32\config\SYSTEM" >nul || exit /b 5
set "CS="
for /f "tokens=3" %%V in ('reg query HKLM\NTASI_OFFLINE\Select /v Current 2^>nul ^| find "Current"') do set /a CS=%%V
if not defined CS (
    reg unload HKLM\NTASI_OFFLINE >nul
    echo [ntasi] FATAL: the offline SYSTEM hive has no Select\Current
    exit /b 5
)
set "CSN=00!CS!"
set "CSN=!CSN:~-3!"
set "RC=0"
reg add "HKLM\NTASI_OFFLINE\ControlSet!CSN!\Services\AppleBcmWifi\Parameters" /v ProvisionedMacAddress /t REG_BINARY /d __WIFI__ /f >nul || set "RC=5"
reg add "HKLM\NTASI_OFFLINE\ControlSet!CSN!\Services\AppleBcmBluetooth\Parameters" /v ProvisionedBdAddress /t REG_BINARY /d __BT__ /f >nul || set "RC=5"
reg unload HKLM\NTASI_OFFLINE >nul
if not "!RC!"=="0" exit /b !RC!
echo [ntasi] Wi-Fi and Bluetooth addresses provisioned in ControlSet!CSN!"""


def render_install_script(board, data: dict, device_root: str,
                          names_hashes: list[tuple[str, str]],
                          addresses: Optional[dict]) -> str:
    drive, subdir = split_device_root(device_root)
    for name, _digest in names_hashes:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            fail(f"{name!r} cannot be quoted safely in a .cmd")
    script = (INSTALL_CMD
              .replace("__TARGET__", board.target)
              .replace("__BOARD_TYPE__", board.board_type)
              .replace("__FAMILY__", "C-4388__s-" + data["otp"]["wifi_chip_revision"].upper())
              .replace("__SUBDIR__", subdir)
              .replace("__DEVICE_ROOT__", device_root.rstrip("\\"))
              .replace("__DRIVE__", drive)
              .replace("__FILE_HASHES__", " ".join(
                  f'"{name}|{digest}"' for name, digest in names_hashes)))
    if addresses is None:
        online = "rem no addresses provisioned (generator run without --addresses-from-macos)"
        offline = online
    else:
        online = (ONLINE_ADDRESSES.replace("__WIFI__", addresses["wifi"])
                  .replace("__BT__", addresses["bluetooth"]))
        offline = (OFFLINE_ADDRESSES.replace("__WIFI__", addresses["wifi"])
                   .replace("__BT__", addresses["bluetooth"]))
    script = script.replace("__ONLINE_ADDRESSES__", online).replace(
        "__OFFLINE_ADDRESSES__", offline)
    return script.replace("\r\n", "\n").replace("\n", "\r\n")


def emit(package: pathlib.Path, output: pathlib.Path, device_root: str,
         addresses: Optional[dict]) -> pathlib.Path:
    if output.exists():
        fail(f"refusing to overwrite an existing staging tree: {output}")
    split_device_root(device_root)
    data, board, by_role = load_package(package)
    manifest = build_device_manifest(data, board, by_role, device_root)
    serialized = json.dumps(manifest, indent=2) + "\n"
    if len(serialized.encode("utf-8")) > MAX_MANIFEST_BYTES:
        fail("device manifest exceeds the driver's 1 MiB ceiling")

    blobs = output / "blobs"
    blobs.mkdir(parents=True)
    names_hashes = []
    for role in ROLE_ORDER:
        entry = by_role.get(role)
        if entry is None:
            continue
        destination = blobs / entry["_source"].name
        shutil.copyfile(entry["_source"], destination)
        if _sha256(destination) != entry["sha256"].lower():
            fail(f"copy verification failed for {role}")
        names_hashes.append((destination.name, entry["sha256"].lower()))
    manifest_path = blobs / "manifest.json"
    manifest_path.write_text(serialized, encoding="utf-8")
    names_hashes.append(("manifest.json", _sha256(manifest_path)))

    (output / "ntasi-wireless-firmware-install.cmd").write_bytes(
        render_install_script(board, data, device_root, names_hashes,
                              addresses).encode("ascii"))
    (output / "SHA256SUMS").write_text(
        "".join(f"{digest}  blobs/{name}\n" for name, digest in names_hashes),
        encoding="ascii")
    provenance = {
        "generator": "tools/make-apple-bcm-wireless-device-manifest.py",
        "board": board.target,
        "device_root": device_root,
        "inf_defaults": {"wifi_manifest_path": INF_MANIFEST_PATH,
                         "bluetooth_package_path": INF_PACKAGE_PATH},
        "source_package_manifest_sha256": _sha256(package / "manifest.json"),
        "package_otp": data.get("otp"),
        "package_capture_provenance": data.get("capture_provenance"),
        "package_firmware_source": data.get("firmware_source"),
        "package_extras_not_staged": data.get("extras", []),
        "omitted_optional_roles": sorted(
            set(board.optional_roles) - set(by_role)),
        "addresses": ("provisioned by the install script (values only there)"
                      if addresses else "not provisioned"),
        "staged_files": [
            {"role": role, "name": by_role[role]["_source"].name,
             "size": by_role[role]["_size"],
             "sha256": by_role[role]["sha256"].lower(),
             "provenance": by_role[role].get("provenance", "firmware store")}
            for role in ROLE_ORDER if role in by_role
        ],
    }
    (output / "provenance.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--package", type=pathlib.Path, required=True,
                        help="stage-apple-bcm-wireless-firmware.py resolve output")
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--device-root", default=DEFAULT_DEVICE_ROOT,
                        help=f"NT directory on the target (default {DEFAULT_DEVICE_ROOT})")
    parser.add_argument("--addresses-from-macos", action="store_true",
                        help="provision the Wi-Fi MAC and Bluetooth address "
                             "from this Mac's ADT into the install script")
    args = parser.parse_args(argv)
    try:
        addresses = read_addresses_from_adt() if args.addresses_from_macos else None
        manifest_path = emit(args.package, args.output, args.device_root,
                             addresses)
    except ManifestError as exc:
        print(f"device manifest generation failed: {exc}", file=sys.stderr)
        return 2
    if args.device_root.rstrip("\\") + "\\manifest.json" != INF_MANIFEST_PATH:
        print("NOTE: --device-root differs from the INF defaults; the install "
              "script re-asserts ManifestPath/FirmwarePackagePath online",
              file=sys.stderr)
    print(f"device manifest: {manifest_path}")
    print(f"install script : {args.output / 'ntasi-wireless-firmware-install.cmd'}")
    print("addresses      : " + ("provisioned" if addresses else "not provisioned"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
