#!/usr/bin/env python3
"""Pack E5D9 combined v2.18: v2.17 boot.img with ONLY /init and machine_dlkm.ko replaced.

Base: v2.17 boot.img (SHA-256 134b2005...). Changed members (2):
  * init                              <- work/init-v218
  * lib/modules/5.15/machine_dlkm.ko  <- ko/machine_dlkm.ko
Image (94c4cc16), DTB (8f5378f8), bootconfig trailer (87929f6a), wsa_macro_dlkm.ko (eb1219a4...),
bolero_cdc_dlkm.ko (ddaa6b00...), modules.load, modules.dep, and all other 122 .ko members stay
byte-identical to v2.17.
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
V217_DIR = V8 / "slice-combined-v2.17"
V217_IMAGE = V217_DIR / "boot.img"
V217_SHA = "134b2005bf9b768efaa7a62b34e56639045bcbc432e627a9f0fc1ec9cf7c98f7"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
WSA_V217_SHA = "eb1219a4cb96d26b015437dc9aedb94aff3411f2660d29168efa0c46dd1a872c"
INIT_BIN = WORK / "init-v218"
MACHINE_KO = HERE / "ko" / "machine_dlkm.ko"
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"
INIT_MEMBER = "init"
MACHINE_MEMBER = "lib/modules/5.15/machine_dlkm.ko"
EXPECTED_FILES = {INIT_MEMBER: INIT_BIN, MACHINE_MEMBER: MACHINE_KO}
CHANGED_EXPECT = sorted(EXPECTED_FILES)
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
    for member, path in EXPECTED_FILES.items():
        assert path.exists(), f"missing staged {member}: {path}"
    base = BUILD["unpack"](BUILD["checked"](V217_IMAGE, V217_SHA))
    assert digest(base["kernel"]) == KERNEL_SHA, "Image drift"
    assert digest(base["dtb"]) == DTB_SHA, "DTB drift"
    archive, footer = split_footer(base["ramdisk"])
    (WORK / "base-v217.cpio.gz").write_bytes(archive)
    spec = {
        "replace": {member: str(path) for member, path in EXPECTED_FILES.items()},
        "add_template": INIT_MEMBER,
    }
    (WORK / "spec-v218.json").write_text(json.dumps(spec, indent=2))
    out_cpio = WORK / "combined-v218.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(EDIT_INITRAMFS), str(WORK / "base-v217.cpio.gz"),
                          str(out_cpio), str(WORK / "spec-v218.json")],
                         HERE / "logs" / "ramdisk-v218.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    ramdisk = raw + footer
    (WORK / "combined-v218-initrd.gz").write_bytes(ramdisk)
    sections = {"kernel": base["kernel"], "ramdisk": ramdisk, "dtb": base["dtb"]}
    header = bytearray(V217_IMAGE.read_bytes()[:4096])
    struct.pack_into("<I", header, 16, len(ramdisk))
    pad = lambda b: b + bytes(-len(b) % 4096)
    image = header + b"".join(pad(sections[n]) for n in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {IMAGE} from v2.17, {len(image)} B sha256 {digest(image)}")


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

    v217 = BUILD["unpack"](BUILD["checked"](V217_IMAGE, V217_SHA))
    new = BUILD["unpack"](IMAGE.read_bytes())
    check(digest(new["kernel"]) == KERNEL_SHA, "Image section is 94c4cc16 (unchanged)")
    check(digest(new["dtb"]) == DTB_SHA, "DTB section is 8f5378f8 (unchanged)")
    check(new["kernel"] == v217["kernel"], "Image bytes identical to v2.17")
    check(new["dtb"] == v217["dtb"], "DTB bytes identical to v2.17")

    v217_img = V217_IMAGE.read_bytes()
    img = IMAGE.read_bytes()
    diff = {i for i in range(4096) if v217_img[i] != img[i]}
    check(diff <= {16, 17, 18, 19}, f"header differs only in ramdisk-size field: {sorted(diff)}")

    _, footer217 = split_footer(v217["ramdisk"])
    arch_new, footer_new = split_footer(new["ramdisk"])
    arch_old, _ = split_footer(v217["ramdisk"])
    check(footer_new == footer217, "bootconfig/footer trailer identical to v2.17")

    old_m = members_of(arch_old)
    new_m = members_of(arch_new)
    check(list(old_m) == list(new_m), "member names and order identical")
    changed = sorted(k.decode() for k in old_m if old_m[k][2] != new_m[k][2])
    check(changed == CHANGED_EXPECT, f"exactly two changed CPIO records: {changed}")

    for member in CHANGED_EXPECT:
        key = member.encode()
        old_fields, old_data, _ = old_m[key]
        new_fields, new_data, _ = new_m[key]
        check(old_fields[:6] + old_fields[7:] == new_fields[:6] + new_fields[7:],
              f"{member} metadata identical except file size")
        check(new_data == EXPECTED_FILES[member].read_bytes(), f"{member} matches staged ELF")
        check(new_data.startswith(b"\x7fELF"), f"{member} is ELF")
        print(f"delta {member}: {len(old_data)} {digest(old_data)} -> "
              f"{len(new_data)} {digest(new_data)}")

    ko_names = sorted(k for k in new_m if k.endswith(b".ko"))
    check(len(ko_names) == EXPECT_KO, f"{EXPECT_KO} total .ko records")
    stable = [k for k in ko_names if k.decode() != MACHINE_MEMBER]
    check(len(stable) == 124 and all(new_m[k] == old_m[k] for k in stable),
          "all other 124 .ko records byte-identical to v2.17")
    check(digest(new_m[mod_key("wsa_macro_dlkm.ko")][1]) == WSA_V217_SHA,
          "wsa_macro_dlkm.ko preserved from v2.17 (WSA SWR skip gate intact)")
    for name in ("modules.load", "modules.dep"):
        check(new_m[mod_key(name)] == old_m[mod_key(name)], f"{name} unchanged")

    pad = lambda b: b + bytes(-len(b) % 4096)
    check(img == img[:4096] + b"".join(pad(new[name]) for name in ("kernel", "ramdisk", "dtb")),
          "exact packed section extents and zero padding")
    check(digest(img) == (HERE / "boot.img.sha256").read_text().split()[0], "image hash sidecar")
    check(len(img) <= 96 * 1024**2 - 65536, "fits boot partition with 64 KiB reserve")
    (WORK / "readback.cpio.gz").write_bytes(arch_new)
    (WORK / "readback-machine.ko").write_bytes(new_m[MACHINE_MEMBER.encode()][1])
    print(f"bootconfig/footer sha256 {digest(footer_new)}")
    print(f"boot.img sha256 {digest(img)} bytes {len(img)}")
    if failures:
        print(f"VERIFY FAIL: {len(failures)} failures")
        sys.exit(1)
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
