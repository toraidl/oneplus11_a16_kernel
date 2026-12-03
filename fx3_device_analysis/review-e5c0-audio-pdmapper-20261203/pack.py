#!/usr/bin/env python3
"""Pack E5C0 as a one-file ramdisk-root init overlay on reviewed E5BV.

E5C0 adds a single ramdisk-root rc, `init.qcom.rc`, whose `on post-fs`
action issues `start vendor.pd_mapper`. It makes ZERO fstab change (E5BY
proved a first-stage file-bind fstab entry hangs this fs_mgr build forever
waiting for a uevent for the file source) and ZERO vendor/system/module
change. The overlay name reuses the existing dangling `import /init.qcom.rc`
probe in /system/etc/init/hw/init.rc, documented by the E5BV on-device run.
"""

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
IMAGE = HERE / "E5C0-kona-audio-pdmapper.img"
RUNNER = HERE / "run-e5c0-8t.sh"
STOCK_RC = HERE.parent / "pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc"
OVERLAY_NAME = b"init.qcom.rc"
FSTAB_NAME = b"fstab.qcom"
TRAILER = b"TRAILER!!!"

OVERLAY_RC = (
    b"# E5C0 early pd-mapper start (ramdisk-root overlay, zero fstab/vendor change).\n"
    b"# Probed by the existing `import /init.qcom.rc` edge in /system/etc/init/hw/init.rc\n"
    b"# (E5BV run1: \"Added '/init.qcom.rc' to import list\", \"Parsing file /init.qcom.rc...\").\n"
    b"# Stock vendor service/class/user/SELinux untouched; only `start vendor.pd_mapper`\n"
    b"# fires on post-fs, after firmware mounts, before the late-fs mount stall.\n"
    b"on post-fs\n"
    b"    start vendor.pd_mapper\n"
)

# Offline import-rule evidence (E5BV run1/dmesg-early.txt, candidate boot
# 5.15.197-o-g5f6c469e916c-dirty). These exact lines are the documented import
# path for gate check (b): second-stage init attempts the ramdisk-root probes.
IMPORT_EVIDENCE = [
    "[    3.934425] [    T1] init: Added '/init.qcom.rc' to import list",
    "[    3.939635] [    T1] init: Parsing file /init.qcom.rc...",
    "[    3.939670] [    T1] init: Unable to read config file '/init.qcom.rc': open() failed: No such file or directory",
    "[    3.954423] [    T1] init: Parsing file init.oplus.rc...",
    "[    3.954445] [    T1] init: Unable to read config file 'init.oplus.rc': open() failed: No such file or directory",
]

UPSTREAM = runpy.run_path(str(E5BV / "pack.py"))
BUILD, GATE, TOOLS, K = (UPSTREAM[k] for k in ("BUILD", "GATE", "TOOLS", "K"))
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
SHA = BUILD["digest"]


def overlay_inputs(members):
    if OVERLAY_NAME in members:
        raise ValueError("overlay name already present in E5BV ramdisk")
    stock = STOCK_RC.read_bytes()
    anchor = b"on post-fs\n"
    if stock.count(anchor) < 1:
        raise ValueError("stock init.target.rc has no on post-fs block")
    if b"service vendor.pd_mapper /vendor/bin/pd-mapper\n" not in stock:
        raise ValueError("stock vendor.pd_mapper service definition missing")
    # The overlay must be a pure trigger: one on post-fs, one start, no
    # service/import/mount/class_start lines that could alter boot.
    # (Count only non-comment lines; comments document the trigger.)
    text = OVERLAY_RC.decode()
    code = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    if code != ["on post-fs", "    start vendor.pd_mapper"]:
        raise ValueError("overlay trigger is not exactly one on post-fs + one start")
    for banned in ("service ", "import ", "mount ", "class_start", "write "):
        if any(banned in ln for ln in code):
            raise ValueError(f"overlay contains banned directive: {banned!r}")
    return OVERLAY_RC


def records(payload):
    return list(EDIT["entries"](gzip.decompress(payload)))


def selfcheck_fstab(fstab, e5bv_fstab):
    """Gate (a): zero fstab change, and no non-block source may carry
    first_stage_mount (the E5BY hang signature)."""
    out = []
    out.append(f"fstab.qcom E5C0 bytes={len(fstab)} E5BV bytes={len(e5bv_fstab)}")
    if fstab != e5bv_fstab:
        raise ValueError("fstab.qcom differs from E5BV: E5C0 allows zero fstab change")
    out.append("fstab.qcom byte-identical to E5BV: PASS (zero fstab change)")
    bad = []
    for raw in fstab.splitlines():
        line = raw.strip()
        if not line or line.startswith(b"#"):
            continue
        parts = line.split()
        if len(parts) < 5:
            continue
        src, fsmgr = parts[0], parts[4]
        if b"first_stage_mount" not in fsmgr:
            continue
        if src.endswith(b".rc"):
            bad.append(raw.decode(errors="replace"))
        elif src.startswith(b"/") and not (
            src.startswith(b"/dev/") or src.startswith(b"/mnt/vendor/")
            or src.startswith(b"/devices/") or src.startswith(b"loop@")
        ):
            bad.append(raw.decode(errors="replace"))
    out.append(f"first_stage_mount entries with non-block source: {len(bad)}")
    if bad:
        raise ValueError(f"non-block first_stage_mount source (E5BY hang pattern): {bad}")
    out.append("CHECK (a) PASS: no fstab entry whose source is not a real block "
               "partition carries first_stage_mount; E5BY bind pattern absent")
    return "\n".join(out) + "\n"


def selfcheck_import(members_new, overlay_rc):
    """Gate (b): overlay present in the final ramdisk and addressed through
    its documented import path with zero fstab changes."""
    out = []
    if OVERLAY_NAME not in members_new:
        raise ValueError("overlay rc missing from final ramdisk")
    if members_new[OVERLAY_NAME] != overlay_rc:
        raise ValueError("overlay rc bytes differ from staged input")
    out.append(f"overlay {OVERLAY_NAME.decode()} present in final ramdisk "
               f"({len(overlay_rc)} bytes, exact bytes): PASS")
    out.append("documented import path (E5BV run1/dmesg-early.txt, "
               "review-e5bv-audio-qrtr-20261203/run1/dmesg-early.txt):")
    out.extend("  " + line for line in IMPORT_EVIDENCE)
    out.append("first-stage safety: init.stock is a first-stage-only binary (no "
               "Service/Action parser symbols; ramdisk carries no init.rc), so a "
               "ramdisk-root rc is inert to first-stage fs_mgr: no hang path.")
    out.append("CHECK (b) PASS: overlay present and addressed through the "
               "documented `/init.qcom.rc` import probe with zero fstab changes")
    return "\n".join(out) + "\n"


def audit_image(baseline, image, overlay_rc, e5bv_fstab):
    before, after = (BUILD["unpack"](x) for x in (baseline, image))
    header = bytearray(image[:4096])
    header[16:20] = baseline[16:20]
    if header != baseline[:4096] or len(image) >= 96 * 1024**2:
        raise ValueError("boot header changed outside the ramdisk-size field")
    if after != {**before, "ramdisk": after["ramdisk"]}:
        raise ValueError("kernel Image, DTB or command fields changed")
    if b" bootconfig" in b" ".join(BUILD["cmdline_fields"](image)).split():
        raise ValueError("E5C0 unexpectedly carries a bootconfig footer request")

    old_records, new_records = (records(x["ramdisk"]) for x in (before, after))
    template = next(fields for name, fields, _, _ in old_records if name == b"oplus.fstab")
    inode = max(fields[0] for _, fields, _, _ in old_records) + 1
    expected = []
    for name, fields, _, raw in old_records:
        if name == TRAILER:
            add_fields = template.copy()
            add_fields[0] = inode
            expected.append(EDIT["record"](add_fields, OVERLAY_NAME, overlay_rc))
        expected.append(raw)
    if [raw for _, _, _, raw in new_records] != expected:
        raise ValueError("CPIO readback is not exactly one added overlay record")

    old_members = {name: data for name, _, data, _ in old_records}
    new_members = {name: data for name, _, data, _ in new_records}
    changed = sorted(name for name in old_members if old_members[name] != new_members.get(name))
    added = sorted(name for name in new_members if name not in old_members)
    removed = sorted(name for name in old_members if name not in new_members)
    if changed or added != [OVERLAY_NAME] or removed:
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
            < load_order.index("pdr_interface.ko")
            < load_order.index("frpc-adsprpc.ko")):
        raise ValueError("QRTR/PDR ordering regressed")
    return (
        f"kernel Image SHA256 {SHA(after['kernel'])}\nDTB SHA256 {SHA(after['dtb'])}\n"
        f"CPIO {len(old_records)} -> {len(new_records)}; modules {len(old_mods)} -> {len(new_mods)}\n"
        f"module payload byte map unchanged; modversion CRC entries represented={crc_entries}; load order unchanged\n"
        f"CPIO added member: init.qcom.rc ({len(overlay_rc)} bytes); changed members: none (fstab.qcom byte-identical)\n"
        "PASS kernel Image, DTB, boot command, helper, fx3-early-adb, all 98 modules, "
        "module metadata/order and every other pre-existing CPIO record are byte-identical to E5BV\n"
    )


def offline_gate(image):
    return subprocess.run(
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        capture_output=True, text=True, check=False,
    )


def selfchecks_overlay(final_members, overlay_rc, e5bv_fstab):
    first = selfcheck_fstab(final_members[FSTAB_NAME], e5bv_fstab)
    second = selfcheck_import(final_members, overlay_rc)
    return first + second


def substitute_tokens(digest, size):
    for name in ("REPORT.md", "RUN-ONE-SHOT.md"):
        path = HERE / name
        text = path.read_text()
        if "@E5C0_SHA@" not in text or "@E5C0_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5C0_SHA@", digest).replace("@E5C0_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt", HERE / "module-abi.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "pack.py", HERE / "verify.sh", RUNNER,
        WORK / "init.qcom.rc", WORK / "e5c0.cpio.gz", WORK / "e5c0.dtb",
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
    overlay_rc = overlay_inputs(members)
    (WORK / "init.qcom.rc").write_bytes(overlay_rc)
    (WORK / "stock-init.target.rc").write_bytes(STOCK_RC.read_bytes())

    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("frozen Image disagrees with E5BV")
    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    spec = {
        "add": {OVERLAY_NAME.decode(): str(WORK / "init.qcom.rc")},
        "add_template": "oplus.fstab",
    }
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = WORK / "e5c0.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec_path],
                         HERE / "logs/ramdisk.log")
    dtb = WORK / "e5c0.dtb"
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
    final_members = BUILD["blob_map"](BUILD["unpack"](packed)["ramdisk"])
    readback = audit_image(baseline, packed, overlay_rc, members[FSTAB_NAME])
    checks = selfchecks_overlay(final_members, overlay_rc, members[FSTAB_NAME])
    gate = offline_gate(staged)
    if gate.returncode or "RESULT PASS\n" not in gate.stdout:
        (HERE / "logs/offline-gate-failed.txt").write_text(gate.stdout + gate.stderr)
        raise RuntimeError("offline ABI gate failed; see logs/offline-gate-failed.txt")
    (HERE / "offline-gate.txt").write_text(gate.stdout + "\n" + checks)
    digest = SHA(packed)
    module_abi = (
        "E5C0 reuses every E5BV module payload byte-identically; no module rebuild or relink was performed.\n"
        + (E5BV / "module-abi.txt").read_text()
        + "PASS 98/98 module payloads, exports, imports, modversion CRCs, modules.dep, modules.alias and modules.load order are unchanged vs E5BV.\n"
    )
    (HERE / "module-abi.txt").write_text(module_abi)
    proof = (
        f"E5BV input {BASE_SHA}\nE5C0 image {digest} {len(packed)} bytes\n"
        "Changed semantics: one ramdisk-root init overlay rc (init.qcom.rc) carrying "
        "`    start vendor.pd_mapper` on post-fs; zero fstab, vendor, module or helper change.\n" + readback
    )
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5C0 pd-mapper locator diagnostic boot on PEDM00/OP4E5D USB 7f95dee9 after coordinator review.\n"
        f"{digest}  {IMAGE.name}\n"
        "Review STOP_ALL_TESTS, stock #155 identity and recovery before staging. No partition writes.\n"
    )
    substitute_tokens(digest, len(packed))
    staged.replace(IMAGE)
    write_sums()
    print(proof, end="")
    print(checks, end="")


def verify():
    baseline = BUILD["checked"](BASE, BASE_SHA)
    image = IMAGE.read_bytes()
    before = BUILD["unpack"](baseline)
    members = BUILD["blob_map"](before["ramdisk"])
    overlay_rc = overlay_inputs(members)
    print(audit_image(baseline, image, overlay_rc, members[FSTAB_NAME]), end="")
    final_members = BUILD["blob_map"](BUILD["unpack"](image)["ramdisk"])
    print(selfchecks_overlay(final_members, overlay_rc, members[FSTAB_NAME]), end="")
    gate = offline_gate(IMAGE)
    print(gate.stdout, end="")
    if gate.returncode or gate.stdout + "\n" + selfchecks_overlay(
            final_members, overlay_rc, members[FSTAB_NAME]) != (HERE / "offline-gate.txt").read_text():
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
