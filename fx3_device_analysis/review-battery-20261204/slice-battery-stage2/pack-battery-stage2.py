#!/usr/bin/env python3
"""Pack the stage2 battery ownership module (smb5 dropped so the shim owns "battery") onto the v2.21 candidate."""
import gzip
import hashlib
import json
import runpy
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent / "stage1"
V8 = HERE.parents[1] / "review-e5d9-audio-integration-v8-20261203"
R = HERE.parents[1]
BASE_DIR = V8 / "slice-combined-v2.21"
BASE_IMAGE = BASE_DIR / "boot.img"
BASE_SHA = "60e023ca283a0472e749f4f303eeb4954532b41007d1d6c6a8b8d60b1a9bd571"
IMAGE = HERE / "boot.img"
WORK = HERE / "work"
LOGS = HERE / "logs"
MODULE = STAGE / "ko/fx3_battery_bringup.ko"
MODULE_MEMBER = "lib/modules/5.15/fx3_battery_bringup.ko"
LOAD_MEMBER = "lib/modules/5.15/modules.load"
DEP_MEMBER = "lib/modules/5.15/modules.dep"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
EDIT = BASE_DIR / "tools/edit-initramfs-v2.py"

build = runpy.run_path(str(R / "review-e5d9-audio-integration-v5-20261203/pack.py"))
BUILD = build["BUILD"]
split_footer = build["split_footer"]
edit_entries = runpy.run_path(str(EDIT))["entries"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def image_parts(path, expected=None):
    raw = path.read_bytes()
    if expected is None:
        sidecar = path.with_suffix(path.suffix + ".sha256")
        expected = sidecar.read_text().split()[0]
    if sha(raw) != expected:
        raise ValueError(f"image SHA mismatch: got {sha(raw)}, expected {expected}")
    checked = BUILD["checked"](path, expected)
    return BUILD["unpack"](checked)


def members(archive):
    return {name: (fields, data, record)
            for name, fields, data, record in edit_entries(gzip.decompress(archive))}


def build_image():
    if not MODULE.is_file():
        raise SystemExit("build stage1/ko/fx3_battery_bringup.ko first")
    WORK.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    base = image_parts(BASE_IMAGE, BASE_SHA)
    assert sha(base["kernel"]) == KERNEL_SHA
    assert sha(base["dtb"]) == DTB_SHA
    archive, footer = split_footer(base["ramdisk"])
    old_members = members(archive)
    load_key, dep_key = LOAD_MEMBER.encode(), DEP_MEMBER.encode()
    old_load, old_dep = old_members[load_key][1], old_members[dep_key][1]
    load_lines = old_load.decode().splitlines()
    dep_lines = old_dep.decode().splitlines()
    assert "qpnp-smb5-main.ko" in load_lines
    assert "fx3_battery_bringup.ko" not in load_lines
    assert load_lines[-1] == "machine_dlkm.ko"
    assert not any(line.startswith("fx3_battery_bringup.ko:") for line in dep_lines)

    new_load = ("\n".join([l for l in load_lines if l != "qpnp-smb5-main.ko"] +
                        ["fx3_battery_bringup.ko"]) + "\n").encode()
    new_dep = ("\n".join(dep_lines + ["fx3_battery_bringup.ko:"]) + "\n").encode()
    (WORK / "modules.load").write_bytes(new_load)
    (WORK / "modules.dep").write_bytes(new_dep)
    (WORK / "base-v221.cpio.gz").write_bytes(archive)
    spec = {
        "replace": {
            LOAD_MEMBER: str(WORK / "modules.load"),
            DEP_MEMBER: str(WORK / "modules.dep"),
        },
        "add": {MODULE_MEMBER: str(MODULE)},
        "add_template": "lib/modules/5.15/machine_dlkm.ko",
        "add_mode": {MODULE_MEMBER: "0644"},
    }
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    out_archive = WORK / "battery-stage1.cpio.gz"
    out_archive.unlink(missing_ok=True)
    with (LOGS / "ramdisk-pack.log").open("w") as log:
        subprocess.run([sys.executable, str(EDIT), str(WORK / "base-v221.cpio.gz"),
                        str(out_archive), str(spec_path)], check=True,
                       stdout=log, stderr=subprocess.STDOUT)
    raw = out_archive.read_bytes()
    raw += bytes(-len(raw) % 4)
    out_archive.write_bytes(raw)
    ramdisk = raw + footer
    (WORK / "battery-stage1-initrd.gz").write_bytes(ramdisk)

    sections = {"kernel": base["kernel"], "ramdisk": ramdisk, "dtb": base["dtb"]}
    header = bytearray(BASE_IMAGE.read_bytes()[:4096])
    struct.pack_into("<I", header, 16, len(ramdisk))
    pad = lambda data: data + bytes(-len(data) % 4096)
    packed = header + b"".join(pad(sections[name]) for name in ("kernel", "ramdisk", "dtb"))
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(packed)
    tmp.replace(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{sha(packed)}  boot.img\n")
    print(f"packed {IMAGE} from v2.21 ({BASE_SHA}), {len(packed)} bytes sha256 {sha(packed)}")


def verify():
    failures = []

    def check(ok, message):
        print(("ok: " if ok else "FAIL: ") + message)
        if not ok:
            failures.append(message)

    old = image_parts(BASE_IMAGE, BASE_SHA)
    new = image_parts(IMAGE)
    check(sha(new["kernel"]) == KERNEL_SHA, "Image is pinned 94c4cc16 baseline")
    check(sha(new["dtb"]) == DTB_SHA, "DTB is pinned 8f5378f8 baseline")
    check(new["kernel"] == old["kernel"], "Image bytes are unchanged from v2.21")
    check(new["dtb"] == old["dtb"], "DTB bytes are unchanged from v2.21")
    old_img, new_img = BASE_IMAGE.read_bytes(), IMAGE.read_bytes()
    header_diff = {i for i in range(4096) if old_img[i] != new_img[i]}
    check(header_diff <= {16, 17, 18, 19},
          f"boot header changes only ramdisk-size field ({sorted(header_diff)})")

    old_archive, old_footer = split_footer(old["ramdisk"])
    new_archive, new_footer = split_footer(new["ramdisk"])
    check(old_footer == new_footer, "bootconfig/footer is unchanged")
    old_m, new_m = members(old_archive), members(new_archive)
    changed = sorted(name.decode() for name in old_m
                     if old_m[name][2] != new_m[name][2])
    added = sorted(name.decode() for name in new_m if name not in old_m)
    expected_changed = sorted([LOAD_MEMBER, DEP_MEMBER])
    check(changed == expected_changed, f"changed existing CPIO records are {changed}")
    check(added == [MODULE_MEMBER], f"one module CPIO record added: {added}")
    check(new_m[MODULE_MEMBER.encode()][1] == MODULE.read_bytes(),
          "packed module equals staged ELF")
    check(sha(new_m[MODULE_MEMBER.encode()][1]) == sha(MODULE.read_bytes()),
          "module readback SHA matches stage1 ELF")
    check(subprocess.check_output(["modinfo", "-F", "vermagic", str(MODULE)], text=True).strip()
          == VERMAGIC, "module vermagic is exact E5 5.15.197")

    load = new_m[LOAD_MEMBER.encode()][1].decode().splitlines()
    dep = new_m[DEP_MEMBER.encode()][1].decode().splitlines()
    check("qpnp-smb5-main.ko" not in load,
          "Qualcomm SMB5 charger is NOT loaded so the shim owns 'battery'")
    check(load[-1] == "fx3_battery_bringup.ko",
          "interim module loads last, after all other providers")
    check(dep[-1] == "fx3_battery_bringup.ko:",
          "modules.dep row has no module symbol dependency")
    check(len([n for n in new_m if n.endswith(b".ko")]) ==
          len([n for n in old_m if n.endswith(b".ko")]) + 1,
          "ramdisk module count increases by one")

    (WORK / "readback.cpio.gz").write_bytes(new_archive)
    (LOGS / "packed-readback.log").write_text("\n".join([
        f"base_boot_sha256={BASE_SHA}",
        f"candidate_boot_sha256={sha(new_img)}",
        f"Image_sha256={sha(new['kernel'])}",
        f"DTB_sha256={sha(new['dtb'])}",
        f"new_module_sha256={sha(new_m[MODULE_MEMBER.encode()][1])}",
        f"modules_load_last={load[-1]}",
        "modules_dep_row=" + dep[-1],
        "RESULT " + ("PASS" if not failures else "FAIL"),
    ]) + "\n")
    print(f"boot.img sha256 {sha(new_img)} bytes {len(new_img)}")
    if failures:
        raise SystemExit(f"VERIFY FAIL: {len(failures)} checks")
    print("VERIFY PASS")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("--build", "--verify"):
        raise SystemExit("usage: pack-battery-stage1.py --build|--verify")
    {"--build": build_image, "--verify": verify}[sys.argv[1]]()
