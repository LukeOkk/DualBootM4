#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fill the J773g aura stub's volumes, as aurora-installer's NativeStubFiles does.

Called by j773g_disk.py internal apply once the stub container and the ESP exist (or by hand
with --state for a stub that j773g_disk.py made earlier). It writes only inside the stub's four
volumes, which it finds by the UUIDs apply recorded:

  System    usr/standalone/bootcaches.plist, System/Library/CoreServices/PlatformSupport.plist,
            SystemVersion (as SystemVersion-disabled.plist, as after the installer's handoff),
            the Restore link into Preboot, .IAPhysicalMedia and Finish Installation.app (the
            installer's legacy shell Step 2 contract, here opening the 1TR kit), aura-j773g/
            (the 1TR kit: j773g-1tr.sh and the filled, padded Stage 1), the custom-icon flag
            and the stub marking fsctl that NativeStubFilePlatform.configureSystem applies
  Data      private/var/db/dslocal
  Preboot   <group>/Restore/... (Apple's restore bundle for J773g, BuildManifest with the one
            J773g identity) and <group>/var/db/AdminUserRecoveryInfo.plist, the owner list
            1TR shows, copied from the source macOS Preboot (immutable, as the installer
            leaves it)
  Recovery  <group>/usr/standalone/firmware/arm64eBaseSystem.dmg, the decrypted paired
            recoveryOS image, HFS-compressed

Every copied file is read back and its SHA-256 compared with stub-plan.json.

  sudo python3 -I tools/j773g/j773g_stub_install.py --state <state.json> \\
      --stub-dir ../builds/stub/26B123-j773g --stage1 ../builds/aura-j773g/stage1/stage1-aura.bin
"""

import argparse
import ctypes
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import j773g_stage1  # noqa: E402
import j773g_stub  # noqa: E402

DISKUTIL = "/usr/sbin/diskutil"
IA_MARKER = {"AppName": "Finish Installation.app", "ProductBuildVersion": "00A191",
             "ProductVersion": "12.1"}
STUB_FSCTL = 0xC0044A57          # NativeStubFilePlatform.configureSystem, command 1
SF_IMMUTABLE = 0x00020000


class InstallError(Exception):
    pass


def sha256(path):
    return j773g_stub.sha256_file(path)


def volume_info(ident):
    out = subprocess.run([DISKUTIL, "info", "-plist", ident], capture_output=True, check=True)
    return plistlib.loads(out.stdout)


def mounted(uuid, writable=True, log=print):
    """Mount point of the volume with this UUID, mounting it (writable) when needed."""
    info = volume_info(uuid)
    if info.get("VolumeUUID", "").upper() != uuid.upper():
        raise InstallError(f"volume {uuid} not found")
    if not info.get("MountPoint"):
        argv = [DISKUTIL, "mount"] + ([] if writable else ["readOnly"]) + [info["DeviceIdentifier"]]
        log("+ " + " ".join(argv))
        subprocess.run(argv, check=True, capture_output=True)
        info = volume_info(uuid)
    point = info.get("MountPoint", "")
    if not point.startswith("/Volumes/") or info.get("VolumeUUID", "").upper() != uuid.upper():
        raise InstallError(f"volume {uuid} is mounted at {point!r}, not under /Volumes")
    if writable and not info.get("WritableVolume", False):
        raise InstallError(f"{point} is read-only")
    return Path(point)


def place(root, relative):
    if not j773g_stub.safe_relative(relative):
        raise InstallError(f"unsafe path {relative}")
    target = root / relative
    real_root = os.path.realpath(root)
    parent = os.path.realpath(target.parent) if target.parent.exists() else None
    if parent is not None and not (parent + "/").startswith(real_root + "/"):
        raise InstallError(f"{relative} leaves {root}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(target):
        raise InstallError(f"{target} exists already")
    return target


def copy_checked(source, target, digest, compress=False):
    if compress:
        subprocess.run(["/usr/bin/ditto", "--hfsCompression", str(source), str(target)],
                       check=True)
    else:
        shutil.copyfile(source, target)
    with open(target, "rb+") as stream:
        os.fsync(stream.fileno())
    os.chmod(target, 0o644)
    if sha256(target) != digest:
        raise InstallError(f"{target} did not read back with SHA-256 {digest}")


def configure_system(root, log=print):
    """com.apple.FinderInfo with the custom-icon flag and the APFS stub fsctl (installer)."""
    info = bytearray(32)
    info[8] = 4
    subprocess.run(["/usr/bin/xattr", "-wx", "com.apple.FinderInfo", info.hex(), str(root)],
                   check=True)
    libc = ctypes.CDLL(None, use_errno=True)
    command = ctypes.c_uint32(1)
    if libc.fsctl(str(root).encode(), ctypes.c_ulong(STUB_FSCTL), ctypes.byref(command), 0) != 0:
        error = ctypes.get_errno()
        raise InstallError(f"fsctl {STUB_FSCTL:#x} on {root} failed: {os.strerror(error)}")
    log(f"  System volume marked (FinderInfo custom icon, fsctl {STUB_FSCTL:#x} 1)")


def admin_list(state, args, log=print):
    """The owner list of the source macOS, as NativeHandoffFiles.sourceOwnerMetadata reads it."""
    if args.admin_list:
        data = args.admin_list.read_bytes()
        source = str(args.admin_list)
    elif args.owner_source == "booted":
        root = volume_info("/")
        group = root.get("APFSVolumeGroupID")
        path = Path("/System/Volumes/Preboot") / group / "var/db/AdminUserRecoveryInfo.plist"
        data, source = _read_root_owned(path), str(path)
    else:
        group = state.get("internal_group")
        preboot = state.get("internal_preboot")
        if not group or not preboot:
            raise InstallError("--owner-source internal needs the internal macOS group and "
                               "Preboot in the state (recorded by apply)")
        point = mounted(preboot, writable=False, log=log)
        path = point / group / "var/db/AdminUserRecoveryInfo.plist"
        data, source = _read_root_owned(path), str(path)
    users = plistlib.loads(data)
    if not isinstance(users, dict) or not users or not all(
            isinstance(v, dict) and "GeneratedUID" in v for v in users.values()):
        raise InstallError(f"{source} is not an owner list")
    log(f"  owner list from {source}: {len(users)} account(s)")
    return data, source


def _read_root_owned(path):
    info = os.lstat(path)
    if not os.path.isfile(path) or os.path.islink(path) or info.st_uid != 0 \
            or info.st_mode & 0o022 or info.st_size > 1 << 20:
        raise InstallError(f"{path} is not a root-owned regular file others cannot write")
    return Path(path).read_bytes()


NATIVE_APP = HERE / "finish-installation" / "build" / "Finish Installation.app"


def finish_installation_app(root, kit_rel):
    # recoveryOS 27 launches the .IAPhysicalMedia app directly: it needs a signed native
    # executable and a localized CFBundleDisplayName (aurora-installer Recovery/README.md).
    # The script-only bundle this used to write left Recovery on the Apple logo on J773g
    # (KeyRecoveryAssistant crash in NVRAM IDInstallerDataV2, 2026-12-11).
    if kit_rel != "aura-j773g":
        raise InstallError(f"the native launcher opens aura-j773g, not {kit_rel}")
    exe = NATIVE_APP / "Contents" / "MacOS" / "Finish Installation"
    if not exe.is_file():
        raise InstallError(f"build {NATIVE_APP} first: tools/j773g/finish-installation/build.sh")
    target = root / "Finish Installation.app"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(NATIVE_APP, target, symlinks=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(target)],
                   check=True)


def _legacy_script_app(root, kit_rel):
    app = root / "Finish Installation.app" / "Contents"
    (app / "MacOS").mkdir(parents=True, exist_ok=True)
    (app / "Resources").mkdir(parents=True, exist_ok=True)
    step2 = app / "Resources" / "step2.sh"
    step2.write_text("#!/bin/bash\n# Opens the J773g 1TR kit (docs/j773g-install.md).\n"
                     "here=$(cd \"${0%/*}\" && pwd)\n"
                     f"exec /bin/bash \"$here/../../../{kit_rel}/j773g-1tr.sh\" \"$@\"\n")
    step2.chmod(0o755)
    # recoveryOS has no /usr/bin/open (checked in the 26B123 BaseSystem), and running the kit
    # without a terminal leaves Recovery on the Apple logo waiting for input nobody can type
    # (seen on J773g, 2026-12-10). Start Terminal's own binary with a .command document, the
    # type Terminal itself declares as a shell script.
    command = app / "Resources" / "step2.command"
    command.write_text("#!/bin/bash\n# Runs the J773g 1TR kit in this Terminal window.\n"
                       "here=$(cd \"${0%/*}\" && pwd)\n"
                       f"kit=\"$here/../../../{kit_rel}/j773g-1tr.sh\"\n"
                       "if /bin/bash \"$kit\" --check; then\n    echo\n    /bin/bash \"$kit\"\nfi\n"
                       "echo\necho \"Para repetir: bash $kit --check   |   bash $kit\"\n"
                       "exec /bin/bash\n")
    command.chmod(0o755)
    launcher = app / "MacOS" / "Finish Installation"
    launcher.write_text("#!/bin/bash\nhere=$(cd \"${0%/*}\" && pwd)\n"
                        "for app in /System/Applications/Utilities/Terminal.app"
                        " /Applications/Utilities/Terminal.app /Applications/Terminal.app; do\n"
                        "    if [ -x \"$app/Contents/MacOS/Terminal\" ]; then\n"
                        "        exec \"$app/Contents/MacOS/Terminal\""
                        " \"$here/../Resources/step2.command\"\n"
                        "    fi\ndone\nexit 1\n")
    launcher.chmod(0o755)


def populate(runner, state, args):
    log = runner.log
    stub = state["added"][0]
    group = stub["group_uuid"].upper()
    volumes = stub["volumes"]
    record = json.loads((args.stub_dir / "stub-plan.json").read_text())
    if j773g_stub.verify_tree(args.stub_dir.resolve()):
        raise InstallError(f"{args.stub_dir} does not verify")
    if not args.stage1:
        raise InstallError("--stage1 (the generic stage1-aura.bin) is required")
    roots = {role: mounted(volumes[role], log=log)
             for role in ("System", "Data", "Preboot", "Recovery")}
    log(f"  stub volumes: {', '.join(f'{r} {p}' for r, p in roots.items())}")
    installed = []
    for entry in record["files"]:
        role, path = entry["role"], entry["path"]
        if path.split("/", 1)[0] == j773g_stub.GROUP:
            path = group + "/" + path.split("/", 1)[1]
        if entry.get("generated") and path.endswith("SystemVersion.plist") and role == "System":
            path = path.replace("SystemVersion.plist", "SystemVersion-disabled.plist")
        target = place(roots[role], path)
        if "link" in entry:
            os.symlink(entry["link"], target)
            installed.append({"role": role, "path": path, "link": entry["link"]})
            continue
        copy_checked(args.stub_dir / entry["file"], target, entry["sha256"],
                     compress=entry.get("compress", False))
        installed.append({"role": role, "path": path, "sha256": entry["sha256"]})
    (roots["Data"] / "private/var/db/dslocal").mkdir(parents=True, exist_ok=True)
    data, source = admin_list(state, args, log)
    admin = place(roots["Preboot"], f"{group}/var/db/AdminUserRecoveryInfo.plist")
    admin.write_bytes(data)
    os.chmod(admin, 0o600)
    if os.geteuid() == 0:
        os.chflags(admin, SF_IMMUTABLE)
    installed.append({"role": "Preboot", "path": f"{group}/var/db/AdminUserRecoveryInfo.plist",
                      "sha256": hashlib.sha256(data).hexdigest(), "source": source})
    restore = record["restore_bundle"]
    link = place(roots["System"], restore)
    os.symlink(str(roots["Preboot"] / group / restore), link)
    # The 1TR kit with the Stage 1 filled for this ESP.
    configured = runner.state_dir / "stage1"
    j773g_stage1.configure(args.stage1, state["esp_partuuid"], configured,
                           inspect=not args.test_image)
    kit_rel = "aura-j773g"
    kit = j773g_stage1.kit(configured, group, volumes["System"], state["label"],
                           runner.state_dir / kit_rel, state["esp_partuuid"])
    target_kit = place(roots["System"], kit_rel)
    shutil.copytree(runner.state_dir / kit_rel, target_kit)
    for name in ("stage1-j773g.macho", "j773g-1tr.sh"):
        if j773g_stage1.digests(target_kit / name)[0] != \
                j773g_stage1.digests(runner.state_dir / kit_rel / name)[0]:
            raise InstallError(f"{name} did not read back on the stub")
    finish_installation_app(roots["System"], kit_rel)
    marker = place(roots["System"], ".IAPhysicalMedia")
    marker.write_bytes(plistlib.dumps(IA_MARKER, fmt=plistlib.FMT_XML))
    try:
        configure_system(roots["System"], log)
    except InstallError as error:
        if not args.test_image:
            raise
        log(f"  note (test image): {error}")
    state["stub_files"] = {"count": len(installed), "group": group, "source_owner": source,
                           "kit": kit, "plan": str((args.stub_dir / 'stub-plan.json').resolve())}
    runner.journal("stub-files.json", installed)
    runner.journal("state.json", state)
    for role in ("Preboot", "Recovery", "Data"):
        subprocess.run([DISKUTIL, "unmount", str(roots[role])], capture_output=True)
    log(f"  stub filled: {len(installed)} files, 1TR kit at {roots['System']}/{kit_rel}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--stub-dir", type=Path, required=True)
    parser.add_argument("--stage1", type=Path, required=True)
    parser.add_argument("--owner-source", choices=("booted", "internal"), default="booted")
    parser.add_argument("--admin-list", type=Path)
    parser.add_argument("--test-image", type=Path)
    args = parser.parse_args()
    import j773g_disk
    state = json.loads(args.state.read_text())
    runner = j773g_disk.Runner(j773g_disk.Live(), args.state.parent, args.test_image)
    if not args.test_image and os.geteuid() != 0:
        print("run as root (sudo)", file=sys.stderr)
        return 2
    try:
        populate(runner, state, args)
    except (InstallError, OSError, subprocess.CalledProcessError, ValueError) as error:
        print(f"j773g_stub_install.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
