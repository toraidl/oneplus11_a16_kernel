#!/usr/bin/env python3
"""Verify E5D5: exactly one DT property delta vs the verified E5D0 base.

Gates: boot header identical; cmdline (both fields) identical; kernel
Image byte-identical; ramdisk byte-identical (all 71 modules, helper,
fstab, CPIO order/metadata, bootconfig footer); DTB differs ONLY in
/soc/qcom,mdss_mdp@ae00000/qcom,sde-ubwc-version <0x400> -> <0x40000000>;
71-module ABI + load-order gate PASS.
"""

import gzip
import os
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parent
R = D.parent
E5D0_DIR = R / "review-e5d0-kgsl-full-20261203"
BASE_NAME = "E5D0-kona-kgsl-full.img"
IMAGE = D / "E5D5-kona-display-ubwc.img"

E5BT_CHECK = runpy.run_path(str(R / "review-e5bt-kgsl-securefix-20261203/scripts/verify-e5bt.py"))
BUILD = E5BT_CHECK["BUILD"]
MOD = E5BT_CHECK["MOD"]
KGSL = E5BT_CHECK["KGSL"]
SEC = E5BT_CHECK["SEC"]
TOOLS = E5BT_CHECK["TOOLS"]
KERNEL = E5BT_CHECK["KERNEL"]
require = E5BT_CHECK["require"]
PAGE = 4096

NODE_PATH = "/soc/qcom,mdss_mdp@ae00000"
PROP_NAME = "qcom,sde-ubwc-version"
OLD_VALUE = struct.pack(">I", 0x400)
NEW_VALUE = struct.pack(">I", 0x40000000)

FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


def base_sha():
    for line in (E5D0_DIR / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split(None, 1)
        if name.strip() == BASE_NAME:
            return sha
    raise ValueError(f"{BASE_NAME} not listed in E5D0 SHA256SUMS")


def fdt_props(dtb):
    magic, totalsize, off_struct, off_strings, off_rsv, version, lastcomp = struct.unpack_from(
        ">7I", dtb, 0
    )
    require(magic == 0xD00DFEED, "bad FDT magic")
    pos = off_struct
    stack = []
    props = []
    while True:
        tok = struct.unpack_from(">I", dtb, pos)[0]
        pos += 4
        if tok == FDT_BEGIN_NODE:
            end = dtb.index(b"\0", pos)
            stack.append(dtb[pos:end].decode())
            pos = (end + 1 + 3) & ~3
        elif tok == FDT_END_NODE:
            stack.pop()
        elif tok == FDT_NOP:
            pass
        elif tok == FDT_PROP:
            plen, noff = struct.unpack_from(">2I", dtb, pos)
            pos += 8
            voff = pos
            val = bytes(dtb[pos:pos + plen])
            send = dtb.index(b"\0", off_strings + noff)
            pname = dtb[off_strings + noff:send].decode()
            props.append(("/".join(stack), voff, plen, pname, val))
            pos = (pos + plen + 3) & ~3
        elif tok == FDT_END:
            break
        else:
            raise ValueError(f"unknown FDT token {tok:#x}")
    return (magic, totalsize, off_struct, off_strings, off_rsv, version, lastcomp), props


def packed_image(header, payload):
    def pad(data):
        return data + bytes(-len(data) % PAGE)

    return bytes(header) + b"".join(pad(payload[name]) for name in ("kernel", "ramdisk", "dtb"))


def verify(image):
    if isinstance(image, Path):
        image = image.read_bytes()
    sha = base_sha()
    base = BUILD["checked"](E5D0_DIR / BASE_NAME, sha)
    before, after = BUILD["unpack"](base), BUILD["unpack"](image)
    require(len(image) < 96 * 1024**2, "boot image exceeds 96 MiB")
    require(image[:PAGE] == base[:PAGE], "boot header changed (ramdisk size must be unchanged)")

    old_fields, new_fields = BUILD["cmdline_fields"](base), BUILD["cmdline_fields"](image)
    require(old_fields == new_fields, "boot cmdline changed (both 512/1024 fields must match)")
    require(after["kernel"] == before["kernel"], "kernel Image changed (must be byte-identical)")
    require(after["ramdisk"] == before["ramdisk"], "ramdisk changed (must be byte-identical)")

    # DTB: exactly one property delta.
    require(len(after["dtb"]) == len(before["dtb"]), "DTB length changed")
    old_hdr, old_props = fdt_props(before["dtb"])
    new_hdr, new_props = fdt_props(after["dtb"])
    require(old_hdr == new_hdr, "FDT header/offsets changed")
    old_map = {(p[0], p[3]): p for p in old_props}
    new_map = {(p[0], p[3]): p for p in new_props}
    require(set(old_map) == set(new_map), "DT node/property set changed")
    changed = [k for k in old_map if old_map[k][4] != new_map[k][4]]
    require(changed == [(NODE_PATH, PROP_NAME)],
            f"expected exactly the ubwc-version delta, found {changed}")
    _, old_voff, old_len, _, old_val = old_map[(NODE_PATH, PROP_NAME)]
    _, new_voff, new_len, _, new_val = new_map[(NODE_PATH, PROP_NAME)]
    require((old_len, old_val) == (4, OLD_VALUE), "E5D0 DT value is not <0x400>")
    require((new_len, new_val) == (4, NEW_VALUE), "E5D5 DT value is not <0x40000000>")
    require(old_voff == new_voff, "DT value struct offset moved")
    n = len(before["dtb"])
    diffs = [i for i in range(n) if before["dtb"][i] != after["dtb"][i]]
    require(diffs == [old_voff, old_voff + 2],
            f"raw DTB byte delta is not the 2-byte cell change: {diffs}")
    require(before["dtb"][old_voff] == 0x00 and after["dtb"][old_voff] == 0x40
            and before["dtb"][old_voff + 2] == 0x04 and after["dtb"][old_voff + 2] == 0x00,
            "DTB cell bytes are not 00 00 04 00 -> 40 00 00 00")

    # Ramdisk deep readback: same CPIO bytes => modules/helper/fstab/bootconfig identical.
    EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
    magic = b"#BOOTCONFIG\n"
    require(after["ramdisk"].endswith(magic), "missing bootconfig footer")
    footer = len(after["ramdisk"]) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", after["ramdisk"], footer)
    require(0 < size <= footer, "invalid bootconfig extent")
    config = after["ramdisk"][footer - size:footer]
    require(sum(config) == checksum, "bootconfig checksum mismatch")
    require(config == before["ramdisk"][footer - size:footer],
            "bootconfig footer changed")
    bootconfig_text = config.rstrip(b"\0")
    require(bootconfig_text == b'kernel.firmware_class.path = "/vendor/firmware"\n',
            "bootconfig text changed")
    old_archive = before["ramdisk"][:footer - size]
    new_archive = after["ramdisk"][:footer - size]
    require(old_archive == new_archive, "compressed CPIO changed")
    old_records = list(EDIT["entries"](gzip.decompress(old_archive)))
    new_records = list(EDIT["entries"](gzip.decompress(new_archive)))
    require([r[0] for r in old_records] == [r[0] for r in new_records],
            "CPIO entry order changed")
    require(all(o[1] == n_[1] and o[3] == n_[3]
                for o, n_ in zip(old_records, new_records)),
            "CPIO metadata changed")
    old_members = {name: data for name, _, data, _ in old_records}
    new_members = {name: data for name, _, data, _ in new_records}
    require(all(o == n_ for o, n_ in zip(old_records, new_records)),
            "CPIO record changed (ramdisk must be byte-identical)")
    modules = {name for name in new_members
               if name.startswith(MOD) and name.endswith(b".ko")}
    load = new_members[MOD + b"modules.load"].split()
    require(len(modules) == len(load) == 71
            and modules == {MOD + name for name in load},
            "expected the same 71 modules in modules.load")
    require(all(new_members[name] == old_members[name] for name in modules),
            "a module changed (all 71 must be byte-identical)")
    require(new_members[MOD + b"modules.dep"] == old_members[MOD + b"modules.dep"]
            and new_members[MOD + b"modules.options"] == old_members[MOD + b"modules.options"]
            and new_members[b"fx3-drm-test"] == old_members[b"fx3-drm-test"]
            and new_members[b"fstab.qcom"] == old_members[b"fstab.qcom"]
            and new_members[b"fx3-early-adb"] == old_members[b"fx3-early-adb"]
            and new_members[b"oplus.fstab"] == old_members[b"oplus.fstab"],
            "helper/fstab/metadata changed")
    digest = BUILD["digest"]
    require(digest(new_members[KGSL]) == digest(old_members[KGSL]), "msm_kgsl.ko changed")
    require(digest(new_members[SEC]) == digest(old_members[SEC]), "secure_buffer.ko changed")
    require(digest(new_members[MOD + b"msm_drm.ko"]) == digest(old_members[MOD + b"msm_drm.ko"]),
            "msm_drm.ko changed")

    with tempfile.TemporaryDirectory(dir=D / "work") as tmp:
        temp = Path(tmp)
        initrd = temp / "e5d5-initrd.gz"
        initrd.write_bytes(after["ramdisk"])
        bootconfig = subprocess.check_output(
            [D / "work" / "bootconfig", "-l", initrd], text=True
        ).strip()
        require(bootconfig == 'kernel.firmware_class.path = "/vendor/firmware"',
                f"wrong kernel firmware path {bootconfig!r}")

        gate_image = temp / "e5d5-gate.img"
        header = bytearray(image[:PAGE])
        struct.pack_into("<I", header, 16, len(new_archive))
        gate_image.write_bytes(packed_image(header, {**after, "ramdisk": new_archive}))
        gate = subprocess.check_output(
            ["python3", "-B", TOOLS / "offline-gate.py",
             KERNEL / "vmlinux", KERNEL / "modules.builtin", gate_image],
            env={**os.environ, "TMPDIR": tmp}, text=True)

    require("ramdisk modules: 71; modules.load entries: 71" in gate
            and "RESULT PASS" in gate, gate)
    import re
    module_counts = re.search(r"ramdisk modules: (\d+); modules\.load entries: (\d+)", gate)
    vmlinux_crcs = re.search(r"__crc entries: (\d+)", gate)
    module_crcs = re.search(r"GATE4 __versions entries=(\d+) crc_mismatch=(\d+) unresolved=(\d+)", gate)
    load_gate = re.search(
        r"GATE5 unresolved_undefined=(\d+) provider_not_in_dep_closure=(\d+) load_order_errors=(\d+)",
        gate)
    require(module_counts and vmlinux_crcs and module_crcs and load_gate,
            "could not parse offline gate counts")
    require(module_counts.groups() == ("71", "71")
            and module_crcs.groups() == ("4918", "0", "0")
            and load_gate.groups() == ("0", "0", "0"),
            "offline gate count mismatch")

    lines = [
        f"image {digest(image)} {len(image)} bytes",
        f"E5D0 base {sha}",
        f"kernel Image {digest(after['kernel'])} {len(after['kernel'])} bytes (byte-identical to E5D0)",
        f"DTB {digest(after['dtb'])} {len(after['dtb'])} bytes "
        f"(E5D0 {digest(before['dtb'])}; single-property delta only)",
        f"ramdisk {digest(after['ramdisk'])} {len(after['ramdisk'])} bytes (byte-identical to E5D0)",
        f"gzip CPIO {digest(new_archive)} {len(new_archive)} bytes (byte-identical to E5D0)",
        f"DT edit {NODE_PATH}/{PROP_NAME}: <0x400> -> <0x40000000> "
        f"at struct offset {old_voff} (0x{old_voff:x}); "
        f"raw DTB delta 2 bytes at {old_voff}, {old_voff + 2}",
        f"compiled fx3_kgsl_stop_stage=0 fx3_kgsl_wdt_sec=0 (inherited E5D0 module, unchanged)",
        f"bootconfig {size} data bytes checksum 0x{checksum:08x}: {bootconfig}",
        "E5D5 vs E5D0: header, cmdline[512]+cmdline[1024], kernel, ramdisk, bootconfig footer, "
        "CPIO order/metadata, all 71 modules, helper, fstab set byte-identical",
        f"PASS {module_counts[1]} ramdisk modules and {module_counts[2]} modules.load entries; "
        "module set, modules.dep/options and load order unchanged",
        f"PASS CRC gate: {module_crcs[1]} module __versions entries, "
        f"{module_crcs[2]} mismatches, {module_crcs[3]} unresolved; "
        f"vmlinux __crc entries {vmlinux_crcs[1]}",
        f"PASS dependency/load-order gate: unresolved={load_gate[1]}, "
        f"missing-closure={load_gate[2]}, load-order-errors={load_gate[3]}",
    ]
    normalized_gate = (
        "Input: packed E5D5 readback with bootconfig footer removed and ramdisk size normalized.\n"
        + gate
    )
    return "\n".join(lines) + "\n", normalized_gate


if __name__ == "__main__":
    proof, gate = verify(IMAGE)
    require((D / "payload-readback.txt").read_text() == proof, "payload readback differs")
    require((D / "offline-gate.txt").read_text() == gate, "offline gate differs")
    image_line = f"{BUILD['digest'](IMAGE.read_bytes())}  {IMAGE.name}"
    require(image_line in (D / "ALLOW_RUN").read_text().splitlines(),
            "ALLOW_RUN image hash differs")
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=D, check=True)
    print(proof, end="")
