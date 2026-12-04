#!/usr/bin/env python3
"""Pack E5D9 combined v2.12: the v2.11 boot.img with ONLY /init replaced.

Base: v2.11 boot.img (SHA-256 699f83ba...). Changed member:
  * init <- work/init-v212 (root-side Bolero release path + 24-page FX3EVN01 durable event area)
Image (94c4cc16), DTB (8f5378f8), bootconfig trailer, bolero_cdc_dlkm.ko,
all other 124 .ko members, modules.load, and modules.dep stay byte-identical to v2.11.

usage: pack-combined-v212.py [--build | --verify]
"""
import gzip
import hashlib
import json
import runpy
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V8 = HERE.parent
R = V8.parent
WORK = HERE / "work"
IMAGE = HERE / "boot.img"
V211_DIR = V8 / "slice-combined-v2.11"
V211_IMAGE = V211_DIR / "boot.img"
V211_SHA = "699f83ba02326683331f77510eb8a1d280fb4bd4179e3c2dd6ad474b230193b3"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
BOLERO_SHA = "9bec760d62926e4517a888f7b7ebfc1996b0cb5d87656989dedf6eff715c9d95"
SWR_SHA = "ee6443587a61cf23702d515762ed929894b27bb36a3675e3eb73c07aecd1e3c1"
INIT_BIN = WORK / "init-v212"
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"
INIT_MEMBER = "init"
CHANGED_EXPECT = [INIT_MEMBER]
EXPECT_KO = 125

v5 = runpy.run_path(str(R / "review-e5d9-audio-integration-v5-20261203" / "pack.py"))
BUILD = v5["BUILD"]
split_footer = v5["split_footer"]
mod_key = v5["mod_key"]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def build():
    WORK.mkdir(exist_ok=True)
    (HERE / "logs").mkdir(exist_ok=True)
    assert INIT_BIN.exists(), "build work/init-v212 first"
    base = BUILD["unpack"](BUILD["checked"](V211_IMAGE, V211_SHA))
    assert digest(base["kernel"]) == KERNEL_SHA, "Image drift"
    assert digest(base["dtb"]) == DTB_SHA, "DTB drift"
    archive, footer = split_footer(base["ramdisk"])
    (WORK / "base-v211.cpio.gz").write_bytes(archive)
    spec = {"replace": {INIT_MEMBER: str(INIT_BIN)}, "add_template": INIT_MEMBER}
    (WORK / "spec-v212.json").write_text(json.dumps(spec, indent=2))
    out_cpio = WORK / "combined-v212.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(EDIT_INITRAMFS), str(WORK / "base-v211.cpio.gz"),
                          str(out_cpio), str(WORK / "spec-v212.json")],
                         HERE / "logs" / "ramdisk-v212.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    ramdisk = raw + footer
    (WORK / "combined-v212-initrd.gz").write_bytes(ramdisk)
    sections = {"kernel": base["kernel"], "ramdisk": ramdisk, "dtb": base["dtb"]}
    header = bytearray(V211_IMAGE.read_bytes()[:4096])
    struct.pack_into("<I", header, 16, len(ramdisk))
    pad = lambda b: b + bytes(-len(b) % 4096)
    image = header + b"".join(pad(sections[n]) for n in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {IMAGE} from v2.11, {len(image)} B sha256 {digest(image)}")


def members_of(archive_bytes):
    entries = runpy.run_path(str(EDIT_INITRAMFS))["entries"]
    return {name: (fields, data, record)
            for name, fields, data, record in entries(gzip.decompress(archive_bytes))}


def verify():
    failures = []

    def check(cond, msg):
        if not cond:
            failures.append(msg)
            print("FAIL:", msg)
        else:
            print("ok:", msg)

    v211 = BUILD["unpack"](BUILD["checked"](V211_IMAGE, V211_SHA))
    new = BUILD["unpack"](IMAGE.read_bytes())
    check(digest(new["kernel"]) == KERNEL_SHA, "Image section is 94c4cc16 (unchanged)")
    check(digest(new["dtb"]) == DTB_SHA, "DTB section is 8f5378f8 (unchanged)")
    check(new["kernel"] == v211["kernel"], "Image bytes identical to v2.11")
    check(new["dtb"] == v211["dtb"], "DTB bytes identical to v2.11")

    v211_img = V211_IMAGE.read_bytes()
    img = IMAGE.read_bytes()
    diff = {i for i in range(4096) if v211_img[i] != img[i]}
    check(diff <= {16, 17, 18, 19}, f"header differs only in ramdisk-size field: {sorted(diff)}")

    _, footer211 = split_footer(v211["ramdisk"])
    arch_new, footer_new = split_footer(new["ramdisk"])
    arch_old, _ = split_footer(v211["ramdisk"])
    check(footer_new == footer211, "bootconfig/footer trailer identical to v2.11")

    old_m = members_of(arch_old)
    new_m = members_of(arch_new)
    check(list(old_m) == list(new_m), "member names and order identical")
    changed = sorted(k.decode() for k in old_m if old_m[k][2] != new_m[k][2])
    check(changed == CHANGED_EXPECT, f"exactly one changed CPIO record: {changed}")

    key = INIT_MEMBER.encode()
    old_fields, old_data, _ = old_m[key]
    new_fields, new_data, _ = new_m[key]
    check(old_fields[:6] + old_fields[7:] == new_fields[:6] + new_fields[7:],
          "init metadata identical except file size")
    check(new_data == INIT_BIN.read_bytes(), "init matches staged ELF")
    check(new_data.startswith(b"\x7fELF"), "init is ELF")
    print(f"delta init: {len(old_data)} {digest(old_data)} -> {len(new_data)} {digest(new_data)}")

    ko_names = sorted(k for k in new_m if k.endswith(b".ko"))
    check(len(ko_names) == EXPECT_KO, f"{EXPECT_KO} total .ko records")
    check(all(new_m[k] == old_m[k] for k in ko_names), "all 125 .ko records byte-identical to v2.11")
    check(digest(new_m[mod_key("bolero_cdc_dlkm.ko")][1]) == BOLERO_SHA,
          "bolero_cdc_dlkm.ko digest matches v2.11")
    check(digest(new_m[mod_key("swr_ctrl_dlkm.ko")][1]) == SWR_SHA,
          "swr_ctrl_dlkm.ko digest matches pinned offset audit")
    for name in ("modules.load", "modules.dep"):
        check(new_m[mod_key(name)] == old_m[mod_key(name)], f"{name} unchanged")

    pad = lambda b: b + bytes(-len(b) % 4096)
    check(img == img[:4096] + b"".join(pad(new[name]) for name in ("kernel", "ramdisk", "dtb")),
          "exact packed section extents and zero padding")
    check(digest(img) == (HERE / "boot.img.sha256").read_text().split()[0], "image hash sidecar")
    check(len(img) <= 96 * 1024**2 - 65536, "fits boot partition with 64 KiB reserve")
    (WORK / "readback.cpio.gz").write_bytes(arch_new)
    print(f"bootconfig/footer sha256 {digest(footer_new)}")
    print(f"boot.img sha256 {digest(img)} bytes {len(img)}")
    if failures:
        print(f"VERIFY FAIL: {len(failures)} failures")
        sys.exit(1)
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
