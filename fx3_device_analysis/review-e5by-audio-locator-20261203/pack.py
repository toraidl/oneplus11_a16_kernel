#!/usr/bin/env python3
"""Pack E5BY as the byte-minimal init-overlay delta on reviewed E5BV."""

import argparse
import difflib
import gzip
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
E5BV = HERE.parent / "review-e5bv-audio-qrtr-20261203"
BASE = E5BV / "E5BV-kona-audio-qrtr.img"
BASE_SHA = "cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35"
IMAGE = HERE / "E5BY-kona-audio-pdmapper.img"
RUNNER = HERE / "run-e5by-8t.sh"
STOCK_RC = HERE.parent / "pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc"
OVERLAY_NAME = b"fx3-init.target.rc"
FSTAB_NAME = b"fstab.qcom"
TRAILER = b"TRAILER!!!"
START_LINE = b"    start vendor.pd_mapper\n"
BIND_LINE = (
    b"/fx3-init.target.rc       /vendor/etc/init/hw/init.target.rc       none    "
    b"ro,bind                                                wait,nofail,first_stage_mount\n"
)

UPSTREAM = runpy.run_path(str(E5BV / "pack.py"))
BUILD, GATE, TOOLS, K = (UPSTREAM[k] for k in ("BUILD", "GATE", "TOOLS", "K"))
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
SHA = BUILD["digest"]


def overlay_inputs(members):
    stock = STOCK_RC.read_bytes()
    old = b"    write /dev/ipa 1\n\non late-fs\n"
    new = b"    write /dev/ipa 1\n" + START_LINE + b"\non late-fs\n"
    if stock.count(old) != 1:
        raise ValueError("stock init.target.rc post-fs insertion point is not unique")
    rc = stock.replace(old, new)
    if rc.count(START_LINE) != 1 or rc.count(b"service vendor.pd_mapper /vendor/bin/pd-mapper\n") != 1:
        raise ValueError("overlay rc does not contain exactly one mapper start and one stock service")
    if b"service vendor.pd_mapper" not in stock or stock != rc.replace(START_LINE, b"", 1):
        raise ValueError("overlay rc differs from stock beyond the single start line")

    fstab = members[FSTAB_NAME]
    anchor = (
        b"vendor                                                  /vendor                erofs   ro                                                   "
        b"wait,avb=vbmeta_vendor,logical,first_stage_mount\n"
    )
    if fstab.count(anchor) != 1 or fstab.count(BIND_LINE) != 0:
        raise ValueError("fstab vendor anchor is not unique or overlay already present")
    overlaid_fstab = fstab.replace(anchor, anchor + BIND_LINE)
    return rc, overlaid_fstab


def records(payload):
    return list(EDIT["entries"](gzip.decompress(payload)))


def audit_image(baseline, image, overlay_rc, overlaid_fstab):
    before, after = (BUILD["unpack"](x) for x in (baseline, image))
    header = bytearray(image[:4096])
    header[16:20] = baseline[16:20]
    if header != baseline[:4096] or len(image) >= 96 * 1024**2:
        raise ValueError("boot header changed outside the ramdisk-size field")
    if after != {**before, "ramdisk": after["ramdisk"]}:
        raise ValueError("kernel Image, DTB or command fields changed")
    if b" bootconfig" in b" ".join(BUILD["cmdline_fields"](image)).split():
        raise ValueError("E5BY unexpectedly carries a bootconfig footer request")

    old_records, new_records = (records(x["ramdisk"]) for x in (before, after))
    template = next(fields for name, fields, _, _ in old_records if name == b"oplus.fstab")
    inode = max(fields[0] for _, fields, _, _ in old_records) + 1
    expected = []
    for name, fields, _, raw in old_records:
        if name == FSTAB_NAME:
            raw = EDIT["record"](fields, name, overlaid_fstab)
        elif name == TRAILER:
            add_fields = template.copy()
            add_fields[0] = inode
            expected.append(EDIT["record"](add_fields, OVERLAY_NAME, overlay_rc))
        expected.append(raw)
    if [raw for _, _, _, raw in new_records] != expected:
        raise ValueError("CPIO readback is not exactly fstab replacement plus overlay addition")

    old_members = {name: data for name, _, data, _ in old_records}
    new_members = {name: data for name, _, data, _ in new_records}
    changed = sorted(name for name in old_members if old_members[name] != new_members.get(name))
    added = sorted(name for name in new_members if name not in old_members)
    removed = sorted(name for name in old_members if name not in new_members)
    if changed != [FSTAB_NAME] or added != [OVERLAY_NAME] or removed:
        raise ValueError(f"unexpected member delta changed={changed} added={added} removed={removed}")

    old_mods = {name: data for name, data in old_members.items() if name.endswith(b".ko")}
    new_mods = {name: data for name, data in new_members.items() if name.endswith(b".ko")}
    if old_mods != new_mods or len(new_mods) != 98:
        raise ValueError("module payload set changed or is not 98 modules")
    module_meta = [b"lib/modules/5.15/modules.load", b"lib/modules/5.15/modules.dep",
                   b"lib/modules/5.15/modules.alias", b"lib/modules/5.15/modules.options"]
    if any(old_members[x] != new_members[x] for x in module_meta):
        raise ValueError("module load/dependency/alias/options metadata changed")
    crc_entries = sum(len(GATE["versions"](data)) for data in new_mods.values())
    load_order = new_members[module_meta[0]].decode().splitlines()
    if len(load_order) != 98 or load_order != old_members[module_meta[0]].decode().splitlines():
        raise ValueError("modules.load order changed")
    if not (load_order.index("qcom_glink.ko") < load_order.index("qrtr.ko")
            < load_order.index("qrtr-smd.ko") < load_order.index("qmi_helpers.ko")
            < load_order.index("pdr_interface.ko") < load_order.index("frpc-adsprpc.ko")):
        raise ValueError("QRTR/PDR ordering regressed")

    rc_diff = list(difflib.unified_diff(
        STOCK_RC.read_text().splitlines(), overlay_rc.decode().splitlines(), lineterm=""))
    expected_rc_diff = [
        "--- ", "+++ ", "@@ -114,6 +114,7 @@", "     # set RLIMIT_MEMLOCK to 64MB",
        "     setrlimit 8 67108864 67108864", "     write /dev/ipa 1",
        "+    start vendor.pd_mapper", " ", " on late-fs", "     wait_for_prop hwservicemanager.ready true"]
    if rc_diff[:10] != expected_rc_diff or len(rc_diff) != 10:
        raise ValueError("init.target.rc overlay diff is not the single requested line")
    return (
        f"kernel Image SHA256 {SHA(after['kernel'])}\nDTB SHA256 {SHA(after['dtb'])}\n"
        f"CPIO {len(old_records)} -> {len(new_records)}; modules {len(old_mods)} -> {len(new_mods)}\n"
        f"module payload byte map unchanged; modversion CRC entries represented={crc_entries}; load order unchanged\n"
        f"CPIO changed member: fstab.qcom ({len(old_members[FSTAB_NAME])} -> {len(overlaid_fstab)} bytes); "
        f"added member: fx3-init.target.rc ({len(overlay_rc)} bytes)\n"
        "PASS kernel Image, DTB, boot command, helper, fx3-early-adb, all 98 modules, "
        "module metadata/order and every other pre-existing CPIO record are byte-identical to E5BV\n"
    )


def offline_gate(image):
    return subprocess.run(
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        capture_output=True, text=True, check=False,
    )


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt", HERE / "module-abi.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "pack.py", HERE / "verify.sh", RUNNER,
        HERE / "logs/audio-build.log", HERE / "logs/qrtr-build.log",
        WORK / "fx3-init.target.rc", WORK / "fstab.qcom", WORK / "e5by.cpio.gz", WORK / "e5by.dtb",
        *sorted((HERE / "src").iterdir()), *sorted((HERE / "modules").iterdir()),
        WORK / "modules.load", WORK / "modules.dep", WORK / "modules.alias",
    ]
    missing = [str(path) for path in artifacts if not path.exists()]
    if missing:
        raise ValueError("missing artifacts for manifest: " + ",".join(missing))
    (HERE / "SHA256SUMS").write_text("".join(
        f"{SHA(path.read_bytes())}  {path.relative_to(HERE)}\n" for path in artifacts
    ))


def build():
    (WORK / "tmp").mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(WORK / "tmp")
    baseline = BUILD["checked"](BASE, BASE_SHA)
    before = BUILD["unpack"](baseline)
    members = BUILD["blob_map"](before["ramdisk"])
    overlay_rc, overlaid_fstab = overlay_inputs(members)
    (WORK / "fx3-init.target.rc").write_bytes(overlay_rc)
    (WORK / "fstab.qcom").write_bytes(overlaid_fstab)
    (WORK / "stock-init.target.rc").write_bytes(STOCK_RC.read_bytes())

    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("frozen Image disagrees with E5BV")
    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    spec = {
        "replace": {FSTAB_NAME.decode(): str(WORK / "fstab.qcom")},
        "add": {OVERLAY_NAME.decode(): str(WORK / "fx3-init.target.rc")},
        "add_template": "oplus.fstab",
    }
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = WORK / "e5by.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec_path],
                         HERE / "logs/ramdisk.log")
    dtb = WORK / "e5by.dtb"
    dtb.write_bytes(before["dtb"])
    for name in ("modules.load", "modules.dep", "modules.alias"):
        key = b"lib/modules/5.15/" + name.encode()
        (WORK / name).write_bytes(members[key])
    staged = WORK / IMAGE.name
    BUILD["run_to_file"](
        ["python3", HERE.parent / "exp-boot1/pack_boot.py", staged, kernel, ramdisk, dtb,
         b"".join(BUILD["cmdline_fields"](baseline)).decode("ascii")],
        HERE / "logs/pack.log",
    )
    packed = staged.read_bytes()
    readback = audit_image(baseline, packed, overlay_rc, overlaid_fstab)
    gate = offline_gate(staged)
    if gate.returncode or "RESULT PASS\n" not in gate.stdout:
        (HERE / "logs/offline-gate-failed.txt").write_text(gate.stdout + gate.stderr)
        raise RuntimeError("offline ABI gate failed; see logs/offline-gate-failed.txt")
    (HERE / "offline-gate.txt").write_text(gate.stdout)
    digest = SHA(packed)
    module_abi = (
        "E5BY reuses every E5BV module payload byte-identically; no module rebuild or relink was performed.\n"
        + (E5BV / "module-abi.txt").read_text()
        + "PASS 98/98 module payloads, exports, imports, modversion CRCs, modules.dep, modules.alias and modules.load order are unchanged vs E5BV.\n"
    )
    (HERE / "module-abi.txt").write_text(module_abi)
    proof = (
        f"E5BV input {BASE_SHA}\nE5BY image {digest} {len(packed)} bytes\n"
        "Changed semantics: one first-stage fstab bind record plus one ramdisk init.target.rc overlay; "
        "the rc delta is exactly `    start vendor.pd_mapper` in on post-fs.\n" + readback
    )
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5BY pd-mapper locator diagnostic boot on PEDM00/OP4E5D USB 7f95dee9 after coordinator review.\n"
        f"{digest}  {IMAGE.name}\n"
        "Review STOP_ALL_TESTS, stock #155 identity and recovery before staging. No partition writes.\n"
    )
    staged.replace(IMAGE)
    write_sums()
    print(proof, end="")


def verify():
    baseline = BUILD["checked"](BASE, BASE_SHA)
    image = IMAGE.read_bytes()
    before = BUILD["unpack"](baseline)
    members = BUILD["blob_map"](before["ramdisk"])
    overlay_rc, overlaid_fstab = overlay_inputs(members)
    print(audit_image(baseline, image, overlay_rc, overlaid_fstab), end="")
    gate = offline_gate(IMAGE)
    print(gate.stdout, end="")
    if gate.returncode or gate.stdout != (HERE / "offline-gate.txt").read_text():
        raise RuntimeError(f"offline gate verification failed: {gate.stderr}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="recheck the published image")
    args = parser.parse_args()
    if args.verify:
        verify()
    else:
        build()


if __name__ == "__main__":
    main()
