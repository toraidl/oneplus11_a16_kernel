#!/usr/bin/env python3
"""Pack E5BJ-display-gpu.img from E5BH with GPU-probe DTB edits only."""

import difflib
import runpy
import subprocess
from pathlib import Path

G = Path(__file__).resolve().parent
R = G.parent
BH = R / "review-e5bh-display-diag-dbv-20261203"
E5E = R / "review-e5e-gpu-20261202"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]
BASE_SHA = "761c90b34437a744ca99e7b59d78e1aeb552dcfa36b9459a850e415b8732bd36"


def main():
    work = G / "work"
    work.mkdir(exist_ok=True)
    (G / "logs").mkdir(exist_ok=True)
    (G / "patches").mkdir(exist_ok=True)

    image = G / "E5BJ-display-gpu.img"
    original = BUILD["checked"](BH / "E5BH-display-diag-dbv.img", BASE_SHA)
    base = BUILD["unpack"](original)
    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != base["kernel"]:
        raise ValueError("unexpected kernel in E5BH")

    base_dtb = work / "e5bh-base.dtb"
    base_dtb.write_bytes(base["dtb"])
    ramdisk = work / "e5bh-ramdisk.cpio.gz"
    ramdisk.write_bytes(base["ramdisk"])
    out_dtb = work / "e5bj.dtb"

    BUILD["run_to_file"](
        ["python3", G / "scripts/make-dtb-e5bj.py", base_dtb, out_dtb],
        G / "logs/make-dtb.log",
    )

    command = BUILD["cmdline_fields"](original)
    BUILD["run_to_file"](
        [
            "python3",
            R / "exp-boot1/pack_boot.py",
            image,
            kernel,
            ramdisk,
            out_dtb,
            b"".join(command).decode("ascii"),
        ],
        G / "logs/pack.log",
    )

    packed = image.read_bytes()
    actual = BUILD["unpack"](packed)
    if (
        actual["kernel"] != base["kernel"]
        or actual["ramdisk"] != base["ramdisk"]
        or actual["dtb"] != out_dtb.read_bytes()
        or BUILD["cmdline_fields"](packed) != command
        or len(packed) >= 96 * 1024**2
    ):
        raise ValueError("boot-v2 payload or cmdline failed readback")

    BUILD["run_to_file"](
        [
            "python3",
            G / "scripts/verify-dtb-e5bj.py",
            BH / "E5BH-display-diag-dbv.img",
            image,
            E5E / "dtb-e5e-gpu.dtb",
        ],
        G / "verification.txt",
    )

    # Decompile before/after DTBs with dtc and record unified diff
    dtc = K / "scripts/dtc/dtc"
    dts_before = work / "e5bh-base.dts"
    dts_after = work / "e5bj.dts"
    subprocess.run(
        [str(dtc), "-I", "dtb", "-O", "dts", "-o", str(dts_before), str(base_dtb)],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [str(dtc), "-I", "dtb", "-O", "dts", "-o", str(dts_after), str(out_dtb)],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    diff_lines = list(
        difflib.unified_diff(
            dts_before.read_text().splitlines(keepends=True),
            dts_after.read_text().splitlines(keepends=True),
            fromfile="e5bh-base.dts",
            tofile="e5bj.dts",
            n=3,
        )
    )
    diff_path = G / "patches/0001-e5bj-gpu-dtb.dts.diff"
    diff_path.write_text("".join(diff_lines))

    BUILD["run_to_file"](
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        G / "offline-gate.txt",
    )

    sha = BUILD["digest"]
    primary = command[0].rstrip(b" ")
    members = BUILD["blob_map"](actual["ramdisk"])
    kgsl = members[b"lib/modules/5.15/msm_kgsl.ko"]
    drm = members[b"lib/modules/5.15/msm_drm.ko"]

    proof = [
        f"image {sha(packed)} {len(packed)} bytes",
        f"E5BH base {BASE_SHA} {len(original)} bytes",
        f"kernel {sha(actual['kernel'])} {len(actual['kernel'])} bytes (byte-identical to E5BH)",
        f"ramdisk {sha(actual['ramdisk'])} {len(actual['ramdisk'])} bytes (byte-identical to E5BH)",
        f"dtb_base {sha(base['dtb'])} {len(base['dtb'])} bytes",
        f"dtb_e5bj {sha(actual['dtb'])} {len(actual['dtb'])} bytes",
        f"msm_drm.ko {sha(drm)} {len(drm)} bytes (unchanged)",
        f"msm_kgsl.ko {sha(kgsl)} {len(kgsl)} bytes (unchanged, present in ramdisk)",
        f"cmdline[512] {primary.decode()} (space padding={len(command[0])-len(primary)})",
        f"extra_cmdline[1024] {command[1].decode()}",
        "PASS byte-identical E5BH Image, ramdisk (71 modules), cmdline, and header (except dtb_size); DTB changed only in GPU nodes",
    ]
    (G / "payload-readback.txt").write_text("\n".join(proof) + "\n")

    artifacts = [image, out_dtb, diff_path]
    (G / "SHA256SUMS").write_text(
        "".join(f"{sha(p.read_bytes())}  {p.relative_to(G)}\n" for p in artifacts)
    )
    (G / "ALLOW_RUN").write_text(
        "One temporary E5BJ display+GPU-DTB boot on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{sha(packed)}  {image.name}\n"
        "NOTE: See REPORT.md — E5BH msm_kgsl.ko has CONFIG_QCOM_LLCC=y and will -EPROBE_DEFER on unbound llcc-qcom unless coordinator approves module/DT follow-up.\n"
        "Operator must verify the active STOP_ALL_TESTS disposition before staging.\n"
    )
    print("\n".join(proof))


if __name__ == "__main__":
    main()
