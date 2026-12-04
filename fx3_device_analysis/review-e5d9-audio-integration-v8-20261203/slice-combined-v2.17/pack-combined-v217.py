#!/usr/bin/env python3
"""Pack E5D9 combined v2.17: v2.15 boot.img with ONLY /init and wsa_macro_dlkm.ko replaced.

Base: v2.15 boot.img (SHA-256 79f70b49...). Changed members (2):
  * init                                 <- work/init-v217
  * lib/modules/5.15/wsa_macro_dlkm.ko   <- ko/wsa_macro_dlkm.ko
Image (94c4cc16), DTB (8f5378f8), bootconfig trailer (87929f6a), bolero_cdc_dlkm.ko (ddaa6b00...),
rx_macro_dlkm.ko, tx_macro_dlkm.ko, swr_ctrl_dlkm.ko, wcd938x_dlkm.ko, modules.load, modules.dep,
and all other 119 .ko members stay byte-identical to v2.15.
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
V215_DIR = V8 / "slice-combined-v2.15"
V215_IMAGE = V215_DIR / "boot.img"
V215_SHA = "79f70b495e23d7d99fb9074a2b84ac4a0f897914988ff7bc0553e450d3011b43"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
BOLERO_V214_SHA = "ddaa6b002560c7adc50a59775116d802eae8bd2fe0077aea20a271020d2f2266"
INIT_BIN = WORK / "init-v217"
WSA_KO = HERE / "ko" / "wsa_macro_dlkm.ko"
EDIT_INITRAMFS = HERE / "tools" / "edit-initramfs-v2.py"
INIT_MEMBER = "init"
WSA_MEMBER = "lib/modules/5.15/wsa_macro_dlkm.ko"
EXPECTED_FILES = {INIT_MEMBER: INIT_BIN, WSA_MEMBER: WSA_KO}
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
    base = BUILD["unpack"](BUILD["checked"](V215_IMAGE, V215_SHA))
    assert digest(base["kernel"]) == KERNEL_SHA, "Image drift"
    assert digest(base["dtb"]) == DTB_SHA, "DTB drift"
    archive, footer = split_footer(base["ramdisk"])
    (WORK / "base-v215.cpio.gz").write_bytes(archive)
    spec = {
        "replace": {member: str(path) for member, path in EXPECTED_FILES.items()},
        "add_template": INIT_MEMBER,
    }
    (WORK / "spec-v217.json").write_text(json.dumps(spec, indent=2))
    out_cpio = WORK / "combined-v217.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(EDIT_INITRAMFS), str(WORK / "base-v215.cpio.gz"),
                          str(out_cpio), str(WORK / "spec-v217.json")],
                         HERE / "logs" / "ramdisk-v217.log")
    raw = out_cpio.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_cpio.write_bytes(raw)
    ramdisk = raw + footer
    (WORK / "combined-v217-initrd.gz").write_bytes(ramdisk)
    sections = {"kernel": base["kernel"], "ramdisk": ramdisk, "dtb": base["dtb"]}
    header = bytearray(V215_IMAGE.read_bytes()[:4096])
    struct.pack_into("<I", header, 16, len(ramdisk))
    pad = lambda b: b + bytes(-len(b) % 4096)
    image = header + b"".join(pad(sections[n]) for n in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(image)
    assert tmp.read_bytes() == image
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{digest(image)}  boot.img\n")
    print(f"packed {IMAGE} from v2.15, {len(image)} B sha256 {digest(image)}")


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

    v215 = BUILD["unpack"](BUILD["checked"](V215_IMAGE, V215_SHA))
    new = BUILD["unpack"](IMAGE.read_bytes())
    check(digest(new["kernel"]) == KERNEL_SHA, "Image section is 94c4cc16 (unchanged)")
    check(digest(new["dtb"]) == DTB_SHA, "DTB section is 8f5378f8 (unchanged)")
    check(new["kernel"] == v215["kernel"], "Image bytes identical to v2.15")
    check(new["dtb"] == v215["dtb"], "DTB bytes identical to v2.15")

    v215_img = V215_IMAGE.read_bytes()
    img = IMAGE.read_bytes()
    diff = {i for i in range(4096) if v215_img[i] != img[i]}
    check(diff <= {16, 17, 18, 19}, f"header differs only in ramdisk-size field: {sorted(diff)}")

    _, footer215 = split_footer(v215["ramdisk"])
    arch_new, footer_new = split_footer(new["ramdisk"])
    arch_old, _ = split_footer(v215["ramdisk"])
    check(footer_new == footer215, "bootconfig/footer trailer identical to v2.15")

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
    stable = [k for k in ko_names if k.decode() != WSA_MEMBER]
    check(len(stable) == 124 and all(new_m[k] == old_m[k] for k in stable),
          "all other 124 .ko records byte-identical to v2.15")
    check(digest(new_m[mod_key("bolero_cdc_dlkm.ko")][1]) == BOLERO_V214_SHA,
          "bolero_cdc_dlkm.ko preserved (clock-first vote intact)")
    for name in ("modules.load", "modules.dep"):
        check(new_m[mod_key(name)] == old_m[mod_key(name)], f"{name} unchanged")

    pad = lambda b: b + bytes(-len(b) % 4096)
    check(img == img[:4096] + b"".join(pad(new[name]) for name in ("kernel", "ramdisk", "dtb")),
          "exact packed section extents and zero padding")
    check(digest(img) == (HERE / "boot.img.sha256").read_text().split()[0], "image hash sidecar")
    check(len(img) <= 96 * 1024**2 - 65536, "fits boot partition with 64 KiB reserve")
    (WORK / "readback.cpio.gz").write_bytes(arch_new)
    (WORK / "readback-wsa.ko").write_bytes(new_m[WSA_MEMBER.encode()][1])
    print(f"bootconfig/footer sha256 {digest(footer_new)}")
    print(f"boot.img sha256 {digest(img)} bytes {len(img)}")
    if failures:
        print(f"VERIFY FAIL: {len(failures)} failures")
        sys.exit(1)
    print("VERIFY PASS")


if __name__ == "__main__":
    {"--build": build, "--verify": verify}[sys.argv[1]]()
