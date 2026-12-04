#!/usr/bin/env python3
"""Pack E5D9 combined v2.9 from the v2.8 package without rebuilding the Image.

Base: v2.8 boot.img (SHA-256 e6dfad6d...). The only change is the widened
kretprobe observer fx3e5d8_observer.ko, replaced in place in the ramdisk.
Kernel Image 94c4cc16, DTB 8f5378f8, bootconfig, /init, modules.load,
modules.dep and every other module are byte-identical to v2.8.

The v2.9 source change is observer-only. No fix is included: v2.9 is an
instrumentation candidate (see V2.9-REPORT.md).

usage: pack-combined-v29.py [--build | --verify]
"""
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V8 = HERE.parent
R = V8.parent
WORK = HERE / "work"
KO = HERE / "ko"
IMAGE = HERE / "boot.img"
V28_DIR = HERE.parent / "slice-combined-v2.8"
V28_IMAGE = V28_DIR / "boot.img"
V28_SHA = "e6dfad6dca5cc907c61e1fa6a996befffc86923d4d13d773993106417610b718"
V28_KO = V28_DIR / "ko"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
OBSERVER_KO = "fx3e5d8_observer.ko"
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"
EXPECT_VERMAGIC = ("5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload "
                   "modversions aarch64")

v5 = runpy.run_path(str(R / "review-e5d9-audio-integration-v5-20261203" / "pack.py"))
BUILD = v5["BUILD"]
MODDIR = BUILD["MODDIR"]
modkey, split_footer = v5["mod_key"], v5["split_footer"]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def sha_of(p):
    return digest(Path(p).read_bytes())


def build():
    WORK.mkdir(exist_ok=True)
    (HERE / "logs").mkdir(exist_ok=True)
    base = BUILD["unpack"](BUILD["checked"](V28_IMAGE, V28_SHA))
    assert digest(base["kernel"]) == KERNEL_SHA, "Image drift"
    assert digest(base["dtb"]) == DTB_SHA, "DTB drift"
    archive, footer = split_footer(base["ramdisk"])
    (WORK / "base-v28.cpio.gz").write_bytes(archive)
    spec = {"replace": {MODDIR + OBSERVER_KO: str(KO / OBSERVER_KO)},
            "add_template": MODDIR + "smem.ko"}
    (WORK / "spec-v29.json").write_text(json.dumps(spec, indent=2))
    out_cpio = WORK / "combined-v29.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(EDIT_INITRAMFS), str(WORK / "base-v28.cpio.gz"),
                          str(out_cpio), str(WORK / "spec-v29.json")],
                         HERE / "logs" / "ramdisk-v29.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    ramdisk = raw + footer
    (WORK / "combined-v29-initrd.gz").write_bytes(ramdisk)
    sections = {"kernel": base["kernel"], "ramdisk": ramdisk, "dtb": base["dtb"]}
    header = bytearray(V28_IMAGE.read_bytes()[:4096])
    struct.pack_into("<I", header, 16, len(ramdisk))
    pad = lambda b: b + bytes(-len(b) % 4096)
    image = header + b"".join(pad(sections[n]) for n in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {IMAGE} from v2.8, {len(image)} B sha256 {digest(image)}")


def members_of(archive_bytes):
    return BUILD["blob_map"](archive_bytes)


def verify():
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print("FAIL:", msg)
        else:
            print("ok:", msg)

    v28 = BUILD["unpack"](BUILD["checked"](V28_IMAGE, V28_SHA))
    new = BUILD["unpack"](IMAGE.read_bytes())
    check(digest(new["kernel"]) == KERNEL_SHA, "Image section is 94c4cc16 (unchanged)")
    check(digest(new["dtb"]) == DTB_SHA, "DTB section is 8f5378f8 (unchanged)")
    check(new["kernel"] == v28["kernel"], "Image bytes identical to v2.8")
    check(new["dtb"] == v28["dtb"], "DTB bytes identical to v2.8")

    v28_img = V28_IMAGE.read_bytes()
    img = IMAGE.read_bytes()
    diff = {i for i in range(4096) if v28_img[i] != img[i]}
    check(diff <= {16, 17, 18, 19}, f"header differs only in ramdisk-size field: {sorted(diff)}")

    _, footer28 = split_footer(v28["ramdisk"])
    arch_new, footer_new = split_footer(new["ramdisk"])
    arch_old, _ = split_footer(v28["ramdisk"])
    check(footer_new == footer28, "bootconfig/footer trailer identical to v2.8")
    check(digest(footer_new) == digest(footer28), "trailer digest unchanged")

    old_m = members_of(arch_old)
    new_m = members_of(arch_new)
    check(set(old_m) == set(new_m), "member name set identical (no add/remove)")
    changed = sorted(k for k in old_m if old_m[k] != new_m.get(k))
    obs_key = modkey(OBSERVER_KO)
    check(changed == [obs_key], f"exactly one changed member: {changed}")
    check(new_m[obs_key] == (KO / OBSERVER_KO).read_bytes(),
          "packed observer bytes equal ko/fx3e5d8_observer.ko")
    check(old_m[modkey("modules.load")] == new_m[modkey("modules.load")],
          "modules.load identical to v2.8")
    check(old_m[modkey("modules.dep")] == new_m[modkey("modules.dep")],
          "modules.dep identical to v2.8")

    ko_names = sorted(p.name for p in V28_KO.glob("*.ko"))
    check(len(ko_names) == 33, "33 .ko files in v2.8 package")
    for n in ko_names:
        if n == OBSERVER_KO:
            continue
        check(sha_of(KO / n) == sha_of(V28_KO / n), f"ko/{n} byte-identical to v2.8")
    check(sha_of(KO / OBSERVER_KO) != sha_of(V28_KO / OBSERVER_KO),
          "observer module differs from v2.8 (intended)")
    for n in ko_names:
        vm = subprocess.check_output(["modinfo", "-F", "vermagic", str(KO / n)], text=True).strip()
        check(vm == EXPECT_VERMAGIC, f"vermagic ok: {n}")
    check(subprocess.check_output(["modinfo", "-F", "depends", str(KO / OBSERVER_KO)],
                                  text=True).strip() == "",
          "observer has no module dependencies")
    if failures:
        print(f"VERIFY FAIL: {len(failures)} failures")
        sys.exit(1)
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
