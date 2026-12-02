#!/usr/bin/env python3
"""Build E5BG from E5BD with a single rooted brightness write."""

import json
import runpy
import subprocess
from pathlib import Path

G = Path(__file__).resolve().parent
R = G.parent
BD = R / "review-e5bd-android-composition-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]
BASE_SHA = "001e0bf9b12a3683a029e3df5edb63d838908709df863b97cd673615c44cb0fb"
RUNNER_SHA = "a5064d7cc86f6325e76b9d24bea7ba82fc1d6d2fc601733b0de6e80879d9f4bd"


def stage_runner(work, image):
    source = BUILD["checked"](BD / "work/run-e5bd-8t.sh", RUNNER_SHA).decode()
    swaps = (
        ("BASE=/data/local/tmp/fx3-e5bd", "BASE=/data/local/tmp/fx3-e5bg"),
        ("NAME=E5BD-android-composition.img", f"NAME={image.name}"),
        ("/dev/fx3-e5bd-kernel-", "/dev/fx3-e5bg-kernel-"),
        ("FX3SEL E5BD", "FX3SEL E5BG"),
        ("    local point\n    for point in 08 24 52 80; do",
         '    local point\n    capture_to backlight.txt 3 exec-out cat /dev/fx3-e5bg-backlight.txt\n'
         '    for point in 08 24 52 80; do'),
    )
    for old, new in swaps:
        if source.count(old) != 1:
            raise ValueError(f"unexpected runner template at {old}")
        source = source.replace(old, new)
    runner = work / "run-e5bg-8t.sh"
    runner.write_text(source)
    runner.chmod(0o755)
    subprocess.run(["sh", "-n", runner], check=True)
    return runner


def main():
    work = G / "work"
    work.mkdir(exist_ok=True)
    (G / "logs").mkdir(exist_ok=True)
    image = G / "E5BG-device-present.img"
    original = BUILD["checked"](BD / "E5BD-android-composition.img", BASE_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BD")
    dtb = work / "e5bg.dtb"
    dtb.write_bytes(base["dtb"])
    base_ramdisk = work / "base.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])

    helper = work / "fx3-drm-test"
    subprocess.run([BUILD["NDK"] / "aarch64-linux-android35-clang", "-static", "-O2",
                    "-Wall", "-Wextra", "-Werror", "-I", R, G / "src/fx3-e5bg-display.c",
                    "-o", helper], check=True)
    spec = {"replace": {"fx3-drm-test": str(helper)}, "add_template": "fx3-early-adb"}
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bg.cpio.gz"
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
    if readback != {**members, b"fx3-drm-test": helper.read_bytes()}:
        raise ValueError("unexpected CPIO delta")

    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py", K / "vmlinux",
                          K / "modules.builtin", image], G / "offline-gate.txt")
    runner = stage_runner(work, image)
    sha = BUILD["digest"]
    primary = command[0].rstrip(b" ")
    proof = [f"image {sha(packed)} {len(packed)} bytes", f"E5BD base {BASE_SHA}"]
    proof.extend(f"{name} {sha(blob)} {len(blob)} bytes" for name, blob in actual.items())
    proof += [f"cmdline[512] {primary.decode()} (space padding={len(command[0])-len(primary)})",
              f"extra_cmdline[1024] {command[1].decode()}",
              "CPIO sole replacement: fx3-drm-test",
              "PASS exact E5BD Image, DTB, cmdline, all modules and loader metadata"]
    (G / "payload-readback.txt").write_text("\n".join(proof) + "\n")
    artifacts = [image, dtb, ramdisk, helper, runner]
    (G / "SHA256SUMS").write_text("".join(
        f"{sha(p.read_bytes())}  {p.relative_to(G)}\n" for p in artifacts))
    (G / "ALLOW_RUN").write_text("One temporary E5BG display boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
                                 f"{sha(packed)}  {image.name}\n"
                                 "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n")
    print("\n".join(proof))


if __name__ == "__main__":
    main()
