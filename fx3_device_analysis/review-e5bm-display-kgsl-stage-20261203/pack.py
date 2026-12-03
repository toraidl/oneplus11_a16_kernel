#!/usr/bin/env python3
"""Pack E5BM-display-kgsl-stage.img from E5BL with 11-stage msm_kgsl.ko + stage-aware fx3-drm-test."""

import json
import runpy
import subprocess
import tempfile
from pathlib import Path

G = Path(__file__).resolve().parent
R = G.parent
BL = R / "review-e5bl-display-gpu2-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]

E5BL_SHA = "db60ae110e512c47f6eaf2f337d86528a630490a7463fd0895d3c5e72c6b4b43"
E5BJ_DTB_SHA = "b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49"
EXPECTED_VERMAGIC = "5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64"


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

    image = G / "E5BM-display-kgsl-stage.img"
    original = BUILD["checked"](BL / "E5BL-display-gpu2.img", E5BL_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BL")

    dtb = work / "e5bj.dtb"
    dtb.write_bytes(base["dtb"])
    if BUILD["digest"](base["dtb"]) != E5BJ_DTB_SHA:
        raise ValueError("unexpected DTB in E5BL")

    base_ramdisk = work / "base.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])

    msm_kgsl = work / "msm_kgsl.ko"
    if not msm_kgsl.is_file():
        raise FileNotFoundError(f"missing {msm_kgsl}; run scripts/build-kgsl.sh first")

    helper = work / "fx3-drm-test"
    subprocess.run(
        [
            BUILD["NDK"] / "aarch64-linux-android35-clang",
            "-static",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            R,
            G / "src/fx3-e5bm-kgsl-stage.c",
            "-o",
            helper,
        ],
        check=True,
    )

    old_kgsl_bytes = members[b"lib/modules/5.15/msm_kgsl.ko"]
    new_kgsl_bytes = msm_kgsl.read_bytes()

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
        f"old (E5BL) msm_kgsl.ko: {BUILD['digest'](old_kgsl_bytes)} ({len(old_kgsl_bytes)} B) vermagic={old_vm}",
        f"new (E5BM) msm_kgsl.ko: {BUILD['digest'](new_kgsl_bytes)} ({len(new_kgsl_bytes)} B) vermagic={new_vm}",
        f"shared symbols: {len(set(old_vers) & set(new_vers))}, CRC mismatches: {len(changed_crc)}",
        f"removed imports ({len(removed)}): {', '.join(removed) if removed else 'none'}",
        f"added imports ({len(added)}): {', '.join(added) if added else 'none'}",
    ]
    (G / "kgsl-abi-diff.txt").write_text("\n".join(abi_diff_lines) + "\n")

    spec = {
        "replace": {
            "fx3-drm-test": str(helper),
            "lib/modules/5.15/msm_kgsl.ko": str(msm_kgsl),
        },
        "add_template": "fx3-early-adb",
    }
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bm.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](
        ["python3", TOOLS / "edit-initramfs.py", base_ramdisk, ramdisk, specfile],
        G / "logs/ramdisk.log",
    )

    orig_cmd = BUILD["cmdline_fields"](original)
    full_cmdline = (orig_cmd[0] + orig_cmd[1]).decode("ascii")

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
        or packed_cmd != orig_cmd
        or len(packed) >= 96 * 1024**2
    ):
        raise ValueError("boot-v2 payload, cmdline, or size failed readback")

    readback = BUILD["blob_map"](actual["ramdisk"])
    expected_members = {
        **members,
        b"fx3-drm-test": helper.read_bytes(),
        b"lib/modules/5.15/msm_kgsl.ko": new_kgsl_bytes,
    }
    if readback != expected_members:
        raise ValueError("unexpected CPIO delta (only msm_kgsl.ko and fx3-drm-test may change)")

    BUILD["run_to_file"](
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        G / "offline-gate.txt",
    )

    sha = BUILD["digest"]
    primary = packed_cmd[0].rstrip(b" ")
    proof = [
        f"image {sha(packed)} {len(packed)} bytes",
        f"E5BL base {E5BL_SHA} {len(original)} bytes",
        f"kernel {sha(actual['kernel'])} {len(actual['kernel'])} bytes (byte-identical to E5BH/E5BJ/E5BL)",
        f"dtb {sha(actual['dtb'])} {len(actual['dtb'])} bytes (byte-identical to E5BJ/E5BL)",
        f"ramdisk {sha(actual['ramdisk'])} {len(actual['ramdisk'])} bytes (2 files replaced: lib/modules/5.15/msm_kgsl.ko, fx3-drm-test)",
        f"msm_drm.ko {sha(readback[b'lib/modules/5.15/msm_drm.ko'])} {len(readback[b'lib/modules/5.15/msm_drm.ko'])} bytes (byte-identical to E5BH/E5BJ/E5BL)",
        f"fx3-drm-test {sha(helper.read_bytes())} {len(helper.read_bytes())} bytes (rebuilt with early /data/local/tmp/fx3_kgsl_stage -> sysfs apply)",
        f"msm_kgsl.ko {sha(new_kgsl_bytes)} {len(new_kgsl_bytes)} bytes (rebuilt with 0001 + 0002 11-stage probe + 60s first_boot watchdog)",
        f"cmdline[512] {primary.decode()} (byte-identical to E5BL, space padding={len(packed_cmd[0])-len(primary)})",
        f"extra_cmdline[1024] {packed_cmd[1].decode()} (byte-identical to E5BL)",
        "CPIO exact replacements (2): fx3-drm-test, lib/modules/5.15/msm_kgsl.ko",
        "PASS byte-identical E5BL Image, DTB, cmdline[512], extra_cmdline[1024], msm_drm.ko, and other 70 modules",
    ]
    (G / "payload-readback.txt").write_text("\n".join(proof) + "\n")

    artifacts = [
        image,
        dtb,
        ramdisk,
        msm_kgsl,
        helper,
        G / "patches/0001-kgsl-e5b-provider-stubs.patch",
        G / "patches/0002-kgsl-e5bm-stage-probe.patch",
        G / "src/fx3-e5bm-kgsl-stage.c",
    ]
    (G / "SHA256SUMS").write_text(
        "".join(f"{sha(p.read_bytes())}  {p.relative_to(G)}\n" for p in artifacts)
    )
    (G / "ALLOW_RUN").write_text(
        "Temporary E5BM staged-probe KGSL bisection image (base E5BL + 11-stage pr_emerg/fx3_kgsl_stop_stage + early helper) on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{sha(packed)}  {image.name}\n"
        "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n"
    )
    print("\n".join(proof))


if __name__ == "__main__":
    main()
