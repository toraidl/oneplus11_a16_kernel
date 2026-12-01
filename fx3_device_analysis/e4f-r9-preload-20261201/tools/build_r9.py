#!/usr/bin/env python3
"""Build the offline E4f-r9 preload candidate entirely in this task directory."""
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE / "tools"))
import build_initramfs as cpio  # noqa: E402

INPUTS = HERE / "inputs"
CANDIDATE = HERE / "candidate"
SOURCE = HERE / "source" / "init_r9.c"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_ramdisk(wrapper):
    source = INPUTS / "initramfs-stock-e4f-r8b.cpio.gz"
    entries = cpio.read_newc(gzip.decompress(source.read_bytes()))
    names = [e["name"] for e in entries]
    if names.count("init") != 1 or names.count("init.stock") != 1:
        raise ValueError("r8b must contain exactly one init wrapper and init.stock")
    out = bytearray()
    for entry in entries:
        data = wrapper if entry["name"] == "init" else entry["data"]
        out.extend(cpio.pack_entry(entry["name"], entry["fields"], data))
    raw = bytes(out)
    raw_path = CANDIDATE / "initramfs-stock-e4f-r9.cpio"
    gz_path = CANDIDATE / "initramfs-stock-e4f-r9.cpio.gz"
    raw_path.write_bytes(raw)
    gz_path.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    check = cpio.read_newc(raw_path.read_bytes())
    old_by_name = {e["name"]: e for e in entries}
    new_by_name = {e["name"]: e for e in check}
    if names != [e["name"] for e in check]:
        raise AssertionError("archive entry order changed")
    for name in names:
        if name == "init":
            if new_by_name[name]["data"] != wrapper:
                raise AssertionError("new init payload readback mismatch")
        elif new_by_name[name]["data"] != old_by_name[name]["data"] or new_by_name[name]["fields"] != old_by_name[name]["fields"]:
            raise AssertionError(f"non-init CPIO entry changed: {name}")
    return raw_path, gz_path, len(entries) - 1


def main():
    CANDIDATE.mkdir(parents=True, exist_ok=True)
    clang = ROOT / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"
    wrapper = CANDIDATE / "init"
    cmd = [str(clang), "--target=aarch64-linux-android21", "-nostdlib", "-static", "-fuse-ld=lld",
           "-Wl,-e,_start", "-Wl,--build-id=none", "-Wl,-z,max-page-size=4096",
           "-fno-builtin", "-fno-stack-protector", "-fno-pic", "-fno-PIE", "-O2", str(SOURCE), "-o", str(wrapper)]
    subprocess.run(cmd, check=True)
    raw, gz, count = build_ramdisk(wrapper.read_bytes())
    image = CANDIDATE / "phase2-ufs-e4f-r9-preload.img"
    packer = HERE / "tools" / "pack_boot.py"
    boot_cmd = [sys.executable, str(packer), str(image), str(INPUTS / "kernel.Image"), str(gz),
                str(INPUTS / "dtb-v3e-clockfix.dtb"), (INPUTS / "cmdline.txt").read_text().strip()]
    packed = subprocess.run(boot_cmd, check=True, text=True, capture_output=True)
    (CANDIDATE / "build.log").write_text("compile: " + " ".join(cmd) + "\n" + packed.stdout)
    result = {
        "base_e4f_image_sha256": sha256(INPUTS / "base-e4f.img"),
        "r8b_cpio_gzip_sha256": sha256(INPUTS / "initramfs-stock-e4f-r8b.cpio.gz"),
        "wrapper_source_sha256": sha256(SOURCE),
        "wrapper_sha256": sha256(wrapper),
        "cpio_sha256": sha256(raw),
        "cpio_gzip_sha256": sha256(gz),
        "image_sha256": sha256(image),
        "kernel_sha256": sha256(INPUTS / "kernel.Image"),
        "dtb_sha256": sha256(INPUTS / "dtb-v3e-clockfix.dtb"),
        "cmdline_sha256": sha256(INPUTS / "cmdline.txt"),
        "cpio_entries_excluding_trailer": count,
        "only_init_payload_changed_vs_r8b": True,
        "device_accessed": False,
    }
    (CANDIDATE / "build-provenance.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
