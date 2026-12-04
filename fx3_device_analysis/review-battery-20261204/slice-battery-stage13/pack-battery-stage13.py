#!/usr/bin/env python3
"""Build and verify the Stage 4 ramdisk on the exact Stage 1 boot image."""
import argparse
import gzip
import runpy
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_IMAGE = HERE.parent / "slice-battery-stage1/boot.img"
BASE_SHA = "2cd5d845c04c2f745e58acf642b8a2824445ef185b27541f8148ef8ac6663032"
IMAGE = HERE / "boot.img"
WORK = HERE / "work"
NDK = Path("/home/bruce/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin")
BASE = runpy.run_path(str(HERE.parent / "slice-battery-stage2/pack-battery-stage2.py"))
image_parts = BASE["image_parts"]
split_footer = BASE["split_footer"]
sha = BASE["sha"]
INIT, HELPER = b"init", b"fx3-stage4-probe"
SCRIPT = b"fx3-persist.sh"
I2CKO = b"lib/modules/5.15/i2c-qcom-geni.ko"
PAGE = 4096
FOOTER_SHA = "87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c"
LOAD, DEP, SHIM = (BASE[key].encode() for key in ("LOAD_MEMBER", "DEP_MEMBER", "MODULE_MEMBER"))
SHIM_NAME = b"fx3_battery_bringup.ko"
SMB5 = b"qpnp-smb5-main.ko"
EDITED = {INIT, LOAD, DEP}


def remove_shim_row(data, row):
    lines = data.splitlines(keepends=True)
    if sum(line.rstrip(b"\r\n") == row for line in lines) != 1:
        raise ValueError(f"expected one shim row: {row.decode()}")
    return b"".join(line for line in lines if line.rstrip(b"\r\n") != row)


def require(condition, message):
    if not condition:
        raise ValueError(message)
    print(f"ok: {message}")


def archive_records(archive):
    entries = list(BASE["edit_entries"](gzip.decompress(archive)))
    if len({name for name, *_ in entries}) != len(entries):
        raise ValueError("duplicate CPIO names")
    return entries


def build():
    WORK.mkdir(exist_ok=True)
    cc = str(NDK / "aarch64-linux-android35-clang")
    common = ["-static", "-O2", "-Wall", "-Wextra", "-Werror"]
    subprocess.run([cc, *common, "-Wno-unused-command-line-argument", "-nostdlib",
                    "-fno-stack-protector", "-fno-builtin", "-no-pie",
                    "-Wl,-z,norelro", "-o", str(WORK / "init-stage4"),
                    str(HERE / "tools/init-stage4.c")], check=True)
    subprocess.run([cc, *common, "-o", str(WORK / "fx3-stage4-probe"),
                    str(HERE / "tools/stage4-probe.c")], check=True)
    base = image_parts(BASE_IMAGE, BASE_SHA)
    archive, footer = split_footer(base["ramdisk"])
    require(sha(base["kernel"]) == BASE["KERNEL_SHA"] and sha(base["dtb"]) == BASE["DTB_SHA"]
            and sha(footer) == FOOTER_SHA, "Stage 1 component hashes match the pins")
    entries = archive_records(archive)
    init_attrs = next(fields for name, fields, *_ in entries if name == INIT)
    probe_attrs = init_attrs.copy()
    probe_attrs[0] = max(fields[0] for _, fields, *_ in entries) + 1
    writer = runpy.run_path(str(BASE["EDIT"]))["record"]
    packed_records = []
    for name, fields, data, raw in entries:
        if name == SHIM:
            continue
        if name == INIT:
            raw = writer(fields, name, (WORK / "init-stage4").read_bytes())
        elif name in (LOAD, DEP):
            row = SHIM_NAME if name == LOAD else SHIM_NAME + b":"
            raw = writer(fields, name, remove_shim_row(data, row))
        elif name == b"TRAILER!!!":
            packed_records.append(writer(probe_attrs, HELPER, (WORK / "fx3-stage4-probe").read_bytes()))
            script_attrs = probe_attrs.copy()
            script_attrs[0] = probe_attrs[0] + 1
            packed_records.append(writer(script_attrs, SCRIPT, (HERE / "fx3-persist.sh").read_bytes()))
            i2c_attrs = probe_attrs.copy()
            i2c_attrs[0] = probe_attrs[0] + 2
            packed_records.append(writer(i2c_attrs, I2CKO, (HERE / "i2c-qcom-geni.ko").read_bytes()))
        packed_records.append(raw)
    initramfs = gzip.compress(b"".join(packed_records), compresslevel=9, mtime=0)
    root = initramfs + bytes(-len(initramfs) % 4) + footer
    header = bytearray(BASE_IMAGE.read_bytes()[:PAGE])
    struct.pack_into("<I", header, 16, len(root))

    def pad(section):
        return section + bytes(-len(section) % PAGE)

    packed = header + pad(base["kernel"]) + pad(root) + pad(base["dtb"])
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(packed)
    image_parts(tmp, sha(packed))
    tmp.replace(IMAGE)
    IMAGE.with_suffix(".img.sha256").write_text(f"{sha(packed)}  boot.img\n")
    print(f"base boot.img SHA-256 {BASE_SHA}")
    print(f"packed boot.img {len(packed)} bytes SHA-256 {sha(packed)}")


def verify():
    base, candidate = image_parts(BASE_IMAGE, BASE_SHA), image_parts(IMAGE)
    old_image, new_image = BASE_IMAGE.read_bytes(), IMAGE.read_bytes()
    for key, label, pin in (("kernel", "Image", BASE["KERNEL_SHA"]),
                            ("dtb", "DTB", BASE["DTB_SHA"])):
        require(candidate[key] == base[key] and sha(candidate[key]) == pin,
                f"{label} pinned and byte-identical {pin}")
    require(old_image[:16] == new_image[:16] and old_image[20:PAGE] == new_image[20:PAGE],
            "header changes only the ramdisk size field")
    old_archive, old_footer = split_footer(base["ramdisk"])
    new_archive, new_footer = split_footer(candidate["ramdisk"])
    require(old_footer == new_footer and sha(new_footer) == FOOTER_SHA,
            f"bootconfig/footer unchanged ({len(new_footer)} bytes, SHA-256 {sha(new_footer)})")
    old_entries, new_entries = map(archive_records, (old_archive, new_archive))
    old = {entry[0]: entry[1:] for entry in old_entries}
    new = {entry[0]: entry[1:] for entry in new_entries}
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = sorted(name for name in old.keys() & new.keys()
                     if old[name][2] != new[name][2])
    require(added == [HELPER] and removed == [SHIM] and set(changed) == EDITED,
            f"CPIO added {added}; changed {changed}; removed {removed}")
    delta = [f"{kind}\t{name.decode()}" for kind, members in
             (("added", added), ("changed", changed), ("removed", removed)) for name in members]
    (HERE / "CPIO-DELTA.txt").write_text("\n".join(delta) + "\n")
    require([entry[0] for entry in new_entries if entry[0] != HELPER] ==
            [entry[0] for entry in old_entries if entry[0] != SHIM],
            "all surviving CPIO member positions are preserved relative to each other")
    require(all(old[name][2] == new[name][2] for name in old.keys() - EDITED - {SHIM}),
            "all other CPIO raw records are byte-identical")
    for member, row in ((LOAD, SHIM_NAME), (DEP, SHIM_NAME + b":")):
        expected = remove_shim_row(old[member][1], row)
        attrs = old[member][0].copy()
        attrs[6] = len(expected)
        require(new[member][:2] == (attrs, expected) and SHIM_NAME not in expected,
                f"{member.decode()} differs only by removal of its shim row")
    expected_init_fields = old[INIT][0].copy()
    for member, binary in ((INIT, "init-stage4"), (HELPER, "fx3-stage4-probe")):
        fields, data, _ = new[member]
        require(data == (WORK / binary).read_bytes(),
                f"/{member.decode()} matches compiled ELF ({len(data)} bytes, SHA-256 {sha(data)})")
        require(data.startswith(b"\x7fELF\x02\x01") and data[18:20] == b"\xb7\x00",
                f"/{member.decode()} is an ELF64 little-endian AArch64 executable")
        phdr = subprocess.check_output([str(NDK / "llvm-readelf"), "-l", str(WORK / binary)], text=True)
        require("INTERP" not in phdr, f"/{member.decode()} has no ELF interpreter")
        expected = expected_init_fields.copy()
        expected[6] = len(data)
        if member == HELPER:
            expected[0] = max(attrs[0] for _, attrs, *_ in old_entries) + 1
            expected[11] = len(member) + 1
        require(fields == expected, f"/{member.decode()} has expected CPIO metadata")
    load = new[LOAD][1].splitlines()
    old_load = old[LOAD][1].splitlines()
    require(load.count(SMB5) == 1 and load.index(SMB5) == old_load.index(SMB5),
            f"qpnp-smb5-main.ko present at original line {load.index(SMB5) + 1}")
    require(b"camera.ko" not in load and all(not m.endswith(b"/camera.ko") for m in new),
            "camera.ko absent from load list and CPIO")
    modules = sorted(name for name in new if name.endswith(b".ko"))
    require(set(modules) == {name for name in old if name.endswith(b".ko")} - {SHIM} and
            all(new[name][2] == old[name][2] for name in modules),
            f"all {len(modules)} retained module CPIO records byte-identical to Stage 1")
    print(subprocess.check_output(["sha256sum", "boot.img"], cwd=HERE, text=True), end="")
    print(f"boot.img {len(new_image)} bytes")
    print("VERIFY PASS")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    try:
        (build if args.build else verify)()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
