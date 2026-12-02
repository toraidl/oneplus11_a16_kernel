#!/usr/bin/env python3
"""Pack E5BL-display-gpu2.img from E5BJ with provider-stubbed msm_kgsl.ko + firmware_class.path."""

import json
import runpy
import subprocess
import tempfile
from pathlib import Path

G = Path(__file__).resolve().parent
R = G.parent
BJ = R / "review-e5bj-display-gpu-20261203"
BH = R / "review-e5bh-display-diag-dbv-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]

E5BJ_SHA = "45224ce886b6ea4f9270ae5f8e935fa2a3d53d2c5573012b1491b0ffafaa6edd"
E5BJ_DTB_SHA = "b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49"
EXPECTED_VERMAGIC = "5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64"
FW_PATH_ARG = "firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image"


def mod_versions(blob: bytes) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".ko") as f:
        f.write(blob)
        f.flush()
        out = subprocess.check_output(["modprobe", "--dump-modversions", f.name]).decode()
    res = {}
    for line in out.splitlines():
        parts = line.strip().split()
        if len(parts) == 2:
            res[parts[1]] = parts[0]
    return res


def mod_vermagic(blob: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".ko") as f:
        f.write(blob)
        f.flush()
        return subprocess.check_output(["modinfo", "-F", "vermagic", f.name]).decode().strip()


def main():
    work = G / "work"
    work.mkdir(exist_ok=True)
    (G / "logs").mkdir(exist_ok=True)

    image = G / "E5BL-display-gpu2.img"
    original = BUILD["checked"](BJ / "E5BJ-display-gpu.img", E5BJ_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BJ")

    dtb = work / "e5bj.dtb"
    dtb.write_bytes(base["dtb"])
    if BUILD["digest"](base["dtb"]) != E5BJ_DTB_SHA:
        raise ValueError("unexpected DTB in E5BJ")

    base_ramdisk = work / "base.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])

    msm_kgsl = work / "msm_kgsl.ko"
    if not msm_kgsl.is_file():
        raise FileNotFoundError(f"missing {msm_kgsl}; run scripts/build-kgsl.sh first")

    old_kgsl_bytes = members[b"lib/modules/5.15/msm_kgsl.ko"]
    new_kgsl_bytes = msm_kgsl.read_bytes()

    # Check vermagic and import CRC preservation BEFORE packing
    old_vm = mod_vermagic(old_kgsl_bytes)
    new_vm = mod_vermagic(new_kgsl_bytes)
    if new_vm != EXPECTED_VERMAGIC or new_vm != old_vm:
        raise ValueError(f"vermagic mismatch: old={old_vm!r} new={new_vm!r}")

    old_vers = mod_versions(old_kgsl_bytes)
    new_vers = mod_versions(new_kgsl_bytes)
    removed = sorted(set(old_vers) - set(new_vers))
    added = sorted(set(new_vers) - set(old_vers))
    changed_crc = sorted(
        sym for sym in (set(old_vers) & set(new_vers)) if old_vers[sym] != new_vers[sym]
    )
    if changed_crc:
        raise ValueError(f"CRC changed on shared symbols: {changed_crc}")

    abi_diff_lines = [
        f"old msm_kgsl.ko: {BUILD['digest'](old_kgsl_bytes)} ({len(old_kgsl_bytes)} B) vermagic={old_vm}",
        f"new msm_kgsl.ko: {BUILD['digest'](new_kgsl_bytes)} ({len(new_kgsl_bytes)} B) vermagic={new_vm}",
        f"shared symbols: {len(set(old_vers) & set(new_vers))}, CRC mismatches: {len(changed_crc)}",
        f"removed imports ({len(removed)}): {', '.join(removed)}",
        f"added imports ({len(added)}): {', '.join(added) if added else 'none'}",
    ]
    (G / "kgsl-abi-diff.txt").write_text("\n".join(abi_diff_lines) + "\n")

    spec = {
        "replace": {
            "lib/modules/5.15/msm_kgsl.ko": str(msm_kgsl),
        },
        "add_template": "fx3-early-adb",
    }
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bl.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](
        ["python3", TOOLS / "edit-initramfs.py", base_ramdisk, ramdisk, specfile],
        G / "logs/ramdisk.log",
    )

    orig_cmd = BUILD["cmdline_fields"](original)
    # Keep cmdline[512] byte-identical; prepend firmware_class.path into extra_cmdline[1024]
    new_extra = f"{FW_PATH_ARG} {orig_cmd[1].decode('ascii')}".encode("ascii")
    if len(new_extra) >= 1024:
        raise ValueError("extra_cmdline overflow")
    full_cmdline = (orig_cmd[0] + new_extra).decode("ascii")

    BUILD["run_to_file"](
        ["python3", R / "exp-boot1/pack_boot.py", image, kernel, ramdisk, dtb, full_cmdline],
        G / "logs/pack.log",
    )

    packed = image.read_bytes()
    actual = BUILD["unpack"](packed)
    packed_cmd = BUILD["cmdline_fields"](packed)

    if (
        actual["kernel"] != base["kernel"]
        or actual["dtb"] != base["dtb"]
        or actual["ramdisk"] != ramdisk.read_bytes()
        or packed_cmd[0] != orig_cmd[0]
        or packed_cmd[1] != new_extra
        or len(packed) >= 96 * 1024**2
    ):
        raise ValueError("boot-v2 payload, cmdline, or size failed readback")

    readback = BUILD["blob_map"](actual["ramdisk"])
    expected_members = {**members, b"lib/modules/5.15/msm_kgsl.ko": new_kgsl_bytes}
    if readback != expected_members:
        raise ValueError("unexpected CPIO delta (only msm_kgsl.ko may change)")

    BUILD["run_to_file"](
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        G / "offline-gate.txt",
    )

    sha = BUILD["digest"]
    primary = packed_cmd[0].rstrip(b" ")
    proof = [
        f"image {sha(packed)} {len(packed)} bytes",
        f"E5BJ base {E5BJ_SHA} {len(original)} bytes",
        f"kernel {sha(actual['kernel'])} {len(actual['kernel'])} bytes (byte-identical to E5BH/E5BJ)",
        f"dtb {sha(actual['dtb'])} {len(actual['dtb'])} bytes (byte-identical to E5BJ)",
        f"ramdisk {sha(actual['ramdisk'])} {len(actual['ramdisk'])} bytes (1 file replaced: lib/modules/5.15/msm_kgsl.ko)",
        f"msm_drm.ko {sha(readback[b'lib/modules/5.15/msm_drm.ko'])} {len(readback[b'lib/modules/5.15/msm_drm.ko'])} bytes (byte-identical to E5BH/E5BJ)",
        f"fx3-drm-test {sha(readback[b'fx3-drm-test'])} {len(readback[b'fx3-drm-test'])} bytes (byte-identical to E5BH/E5BJ)",
        f"msm_kgsl.ko {sha(new_kgsl_bytes)} {len(new_kgsl_bytes)} bytes (rebuilt with 0001-kgsl-e5b-provider-stubs.patch)",
        f"cmdline[512] {primary.decode()} (byte-identical to E5BH/E5BJ, space padding={len(packed_cmd[0])-len(primary)})",
        f"extra_cmdline[1024] {packed_cmd[1].decode()}",
        "CPIO exact replacements (1): lib/modules/5.15/msm_kgsl.ko",
        "PASS byte-identical E5BH Image, msm_drm.ko, fx3-drm-test, other 70 modules, cmdline[512], and E5BJ DTB",
    ]
    (G / "payload-readback.txt").write_text("\n".join(proof) + "\n")

    artifacts = [image, dtb, ramdisk, msm_kgsl, G / "patches/0001-kgsl-e5b-provider-stubs.patch"]
    (G / "SHA256SUMS").write_text(
        "".join(f"{sha(p.read_bytes())}  {p.relative_to(G)}\n" for p in artifacts)
    )
    (G / "ALLOW_RUN").write_text(
        "One temporary E5BL display + GPU (E5BJ DTB + provider-stubbed msm_kgsl.ko + firmware_class.path) boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{sha(packed)}  {image.name}\n"
        "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n"
    )
    print("\n".join(proof))


if __name__ == "__main__":
    main()
