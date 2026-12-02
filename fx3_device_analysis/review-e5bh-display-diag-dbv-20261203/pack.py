#!/usr/bin/env python3
"""Build E5BH from E5BG with msm_drm display trace + S6E3HC3 big-endian DBV fix."""

import json
import runpy
import subprocess
from pathlib import Path

G = Path(__file__).resolve().parent
R = G.parent
BG = R / "review-e5bg-device-present-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]
BASE_SHA = "cbb78c1796818f12f429a2e75ed0273d8f161b3d11c141f2c8c2995e017eea70"
RUNNER_SHA = "6e36337b8757bc982aa82d0671e80b2a190c9f756a8d08e357011dc6f6b47e53"


def stage_runner(work, image):
    runner_src = (BG / "work/run-e5bg-8t.sh").read_text()
    swaps = (
        ("BASE=/data/local/tmp/fx3-e5bg", "BASE=/data/local/tmp/fx3-e5bh"),
        ("NAME=E5BG-device-present.img", f"NAME={image.name}"),
        ("/dev/fx3-e5bg-kernel-", "/dev/fx3-e5bh-kernel-"),
        ("/dev/fx3-e5bg-backlight.txt", "/dev/fx3-e5bh-backlight.txt"),
        ("FX3SEL E5BG", "FX3SEL E5BH|bl_dcs|dcs_tx|dcs_rx|set_pwr"),
        ("    capture_to backlight.txt 3 exec-out cat /dev/fx3-e5bh-backlight.txt\n",
         "    capture_to disp-trace.txt 3 exec-out cat /dev/fx3-e5bh-disp-trace.txt\n"
         "    capture_to backlight.txt 3 exec-out cat /dev/fx3-e5bh-backlight.txt\n"),
    )
    for old, new in swaps:
        if runner_src.count(old) != 1:
            raise ValueError(f"unexpected runner template at {old!r}")
        runner_src = runner_src.replace(old, new)
    runner = work / "run-e5bh-8t.sh"
    runner.write_text(runner_src)
    runner.chmod(0o755)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def main():
    work = G / "work"
    work.mkdir(exist_ok=True)
    (G / "logs").mkdir(exist_ok=True)
    image = G / "E5BH-display-diag-dbv.img"
    original = BUILD["checked"](BG / "E5BG-device-present.img", BASE_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BG")
    dtb = work / "e5bh.dtb"
    dtb.write_bytes(base["dtb"])
    base_ramdisk = work / "base.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])

    msm_drm = work / "display-drivers/msm/msm_drm.ko"
    if not msm_drm.is_file():
        raise FileNotFoundError(f"missing built module {msm_drm}; run ./build-drm.sh first")

    helper = work / "fx3-drm-test"
    subprocess.run([BUILD["NDK"] / "aarch64-linux-android35-clang", "-static", "-O2",
                    "-Wall", "-Wextra", "-Werror", "-I", R, G / "src/fx3-e5bh-display.c",
                    "-o", helper], check=True)
    spec = {
        "replace": {
            "fx3-drm-test": str(helper),
            "lib/modules/5.15/msm_drm.ko": str(msm_drm),
        },
        "add_template": "fx3-early-adb",
    }
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bh.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_ramdisk,
                          ramdisk, specfile], G / "logs/ramdisk.log")

    command = BUILD["cmdline_fields"](original)
    BUILD["run_to_file"](["python3", R / "exp-boot1/pack_boot.py", image, kernel,
                          ramdisk, dtb, b"".join(command).decode("ascii")],
                         G / "logs/pack.log")
    packed = image.read_bytes()
    actual = BUILD["unpack"](packed)
    header = bytearray(packed[:4096])
    header[16:20] = original[16:20]
    if (header != original[:4096] or actual != {**base, "ramdisk": ramdisk.read_bytes()}
        or BUILD["cmdline_fields"](packed) != command or len(packed) >= 96 * 1024**2):
        raise ValueError("boot-v2 header, payload or size failed readback")
    readback = BUILD["blob_map"](actual["ramdisk"])
    expected_members = {
        **members,
        b"fx3-drm-test": helper.read_bytes(),
        b"lib/modules/5.15/msm_drm.ko": msm_drm.read_bytes(),
    }
    if readback != expected_members:
        raise ValueError("unexpected CPIO delta")

    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", image], G / "offline-gate.txt")
    runner = stage_runner(work, image)
    sha = BUILD["digest"]
    primary = command[0].rstrip(b" ")
    proof = [
        f"image {sha(packed)} {len(packed)} bytes",
        f"E5BG base {BASE_SHA}",
    ]
    proof.extend(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in actual.items())
    proof += [
        f"msm_drm.ko {sha(msm_drm.read_bytes())} {msm_drm.stat().st_size} bytes",
        f"fx3-drm-test {sha(helper.read_bytes())} {helper.stat().st_size} bytes",
        f"cmdline[512] {primary.decode()} (space padding={len(command[0])-len(primary)})",
        f"extra_cmdline[1024] {command[1].decode()}",
        "CPIO exact replacements (2): fx3-drm-test, lib/modules/5.15/msm_drm.ko",
        "PASS exact E5BG Image, DTB, cmdline, other 70 modules and loader metadata",
    ]
    (G / "payload-readback.txt").write_text("\n".join(proof) + "\n")
    artifacts = [image, dtb, ramdisk, helper, runner]
    (G / "SHA256SUMS").write_text("".join(
        f"{sha(p.read_bytes())}  {p.relative_to(G)}\n" for p in artifacts))
    (G / "ALLOW_RUN").write_text(
        "One temporary E5BH display diagnostic + S6E3HC3 DBV boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{sha(packed)}  {image.name}\n"
        "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n"
    )
    print("\n".join(proof))


if __name__ == "__main__":
    main()
