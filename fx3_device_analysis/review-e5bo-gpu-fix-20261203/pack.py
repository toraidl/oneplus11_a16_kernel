#!/usr/bin/env python3
"""Build and verify the E5BO pre-zap diagnostic boot image."""
import json
import runpy
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
BUILD = runpy.run_path(str(ANALYSIS / "build-pid1-diag.py"))
TOOLS = BUILD["TOOLS"]
KERNEL = BUILD["K"]
BASE = ANALYSIS / "review-e5bl-display-gpu2-20261203/E5BL-display-gpu2.img"
BASE_SHA = "db60ae110e512c47f6eaf2f337d86528a630490a7463fd0895d3c5e72c6b4b43"
OPTIONS = b"lib/modules/5.15/modules.options"
KGSL = b"lib/modules/5.15/msm_kgsl.ko"
OPTION = b"options msm_kgsl fx3_kgsl_stop_stage=9\n"
CMDLINE = b" pstore.backend=ramoops panic=5"
IMAGE = HERE / "E5BO-kona-gpu-diag.img"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def versions(path):
    lines = subprocess.check_output(["modprobe", "--dump-modversions", path], text=True)
    return {symbol: crc for crc, symbol in map(str.split, lines.splitlines())}


def main():
    work = HERE / "work"
    logs = HERE / "logs"
    work.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)

    base_bytes = BUILD["checked"](BASE, BASE_SHA)
    base = BUILD["unpack"](base_bytes)
    base_cmd = BUILD["cmdline_fields"](base_bytes)
    members = BUILD["blob_map"](base["ramdisk"])
    require(base_cmd[0].endswith(b" "), "expected E5BL primary field padded with spaces")
    require(b"pstore.backend=" not in b"".join(base_cmd) and b" panic=" not in b"".join(base_cmd),
            "pstore/panic option already specified")
    require(b"fx3_kgsl_" not in members[OPTIONS] and members[OPTIONS].endswith(b"\n"),
            "unexpected baseline module options")

    module = work / "msm_kgsl.ko"
    old_module = work / "E5BL-msm_kgsl.ko"
    old_module.write_bytes(members[KGSL])
    old_versions, new_versions = versions(old_module), versions(module)
    require(set(new_versions) - set(old_versions) == {"param_ops_int", "_dev_emerg"},
            "unexpected diagnostic imports")
    require(all(new_versions.get(symbol) == crc for symbol, crc in old_versions.items()),
            "E5BL import missing or CRC changed")
    require(subprocess.check_output(["modinfo", "-F", "vermagic", old_module]) ==
            subprocess.check_output(["modinfo", "-F", "vermagic", module]), "vermagic change")

    input_ramdisk = work / "base.cpio.gz"
    input_ramdisk.write_bytes(base["ramdisk"])
    options = work / "modules.options"
    options.write_bytes(members[OPTIONS] + OPTION)
    ramdisk = work / "e5bo.cpio.gz"
    spec = work / "spec.json"
    spec.write_text(json.dumps({"replace": {OPTIONS.decode(): str(options), KGSL.decode(): str(module)},
                                "add_template": "fx3-early-adb"}, indent=2) + "\n")
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](
        ["python3", TOOLS / "edit-initramfs.py", input_ramdisk, ramdisk, spec], logs / "ramdisk.log"
    )

    kernel = KERNEL / "arch/arm64/boot/Image"
    require(BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) == base["kernel"], "E5BL Image mismatch")
    dtb = work / "e5bl.dtb"
    dtb.write_bytes(base["dtb"])
    BUILD["run_to_file"](
        ["python3", ANALYSIS / "exp-boot1/pack_boot.py", IMAGE, kernel, ramdisk, dtb,
         (b"".join(base_cmd) + CMDLINE).decode("ascii")], logs / "pack.log"
    )

    packed = IMAGE.read_bytes()
    actual = BUILD["unpack"](packed)
    expected = {**members, OPTIONS: options.read_bytes(), KGSL: module.read_bytes()}
    require(actual["kernel"] == base["kernel"] and actual["dtb"] == base["dtb"], "Image or DTB changed")
    require(actual["ramdisk"] == ramdisk.read_bytes(), "ramdisk readback mismatch")
    require(BUILD["blob_map"](actual["ramdisk"]) == expected, "unexpected CPIO member delta")
    require(BUILD["cmdline_fields"](packed) == [base_cmd[0], base_cmd[1] + CMDLINE], "cmdline readback")
    require(len(packed) < 96 * 1024**2, "boot image size exceeds limit")

    BUILD["run_to_file"](
        ["python3", TOOLS / "offline-gate.py", KERNEL / "vmlinux", KERNEL / "modules.builtin", IMAGE],
        HERE / "offline-gate.txt"
    )
    sha = BUILD["digest"]
    (HERE / "payload-readback.txt").write_text(
        f"image {sha(packed)} ({len(packed)} bytes)\n"
        f"E5BL {BASE_SHA}\n"
        f"Image {sha(actual['kernel'])} (identical to E5BL)\n"
        f"DTB {sha(actual['dtb'])} (identical to E5BL)\n"
        f"msm_drm.ko {sha(expected[b'lib/modules/5.15/msm_drm.ko'])} (identical to E5BL)\n"
        f"cpiogz {sha(actual['ramdisk'])}\n"
        f"msm_kgsl.ko {sha(expected[KGSL])}; all {len(old_versions)} E5BL imports retain CRC; add param_ops_int and _dev_emerg\n"
        f"modules.options {sha(expected[OPTIONS])}; appended {OPTION.decode().strip()}\n"
        "All other CPIO member payloads, including fx3-drm-test, match E5BL.\n"
        "Boot primary cmdline matches E5BL. Extra cmdline appends " + CMDLINE.decode().strip() + ".\n"
    )
    (HERE / "ALLOW_RUN").write_text(
        "Offline candidate for one separately authorized temporary PEDM00 run on 7f95dee9.\n"
        f"{sha(packed)}  {IMAGE.name}\n"
        "Requires operator review of the STOP disposition and the one-run instructions in GPU-FIX-ANALYSIS.md.\n"
        "This manifest records the artifact and scope. It grants no live execution permission.\n"
    )
    artifacts = [IMAGE, module, HERE / "pack.py", HERE / "scripts/build-kgsl.sh",
                 *sorted((HERE / "patches").glob("*.patch"))]
    (HERE / "SHA256SUMS").write_text(
        "".join(f"{sha(path.read_bytes())}  {path.relative_to(HERE)}\n" for path in artifacts)
    )


if __name__ == "__main__":
    main()
