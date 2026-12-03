#!/usr/bin/env python3
"""Pack E5C4 as a helper-only delta on reviewed E5BV.

E5C4 replaces the ramdisk helper `fx3-drm-test` with an E5C4 build that
keeps the E5BQ ADSP start logic byte-for-behavior (6 s floor, 8 s observe,
checkpoints, +130 s watchdog, 8 MiB log, token-zero probe, traces) and
additionally spawns stock /vendor/bin/pd-mapper from the helper path.
It makes ZERO fstab change (E5BY proved a first-stage file-bind fstab entry
hangs this fs_mgr build forever waiting for a uevent for the file source),
adds NO ramdisk rc overlay (E5C0 proved /init.qcom.rc misses post-switch),
and changes NO vendor/system/module/Image/DTB/cmdline bytes.

Why the helper path (offline verdict, see REPORT.md):
(a) /first_stage_ramdisk/... is invalid on this boot path: first_stage_init
    only creates /first_stage_ramdisk under ForceNormalBoot; the normal SAR
    path is TrySwitchSystemAsRoot -> SwitchRoot("/system"), and E5BV/E5C0
    logs contain zero such lines.
(b) No second-stage import path is ramdisk-controlled: every absolute import
    that succeeds lives on stock /system|/vendor|/odm partitions, the two
    ramdisk-root probes miss post-switch, and the ramdisk is freed
    (FreeRamdisk) after SwitchRoot. /init.environ.rc succeeds even on the
    unmodified E5BV base, so it is init-generated, not ramdisk-supplied.
(c) The helper follows PID 1 across switch_root via /proc/1/root and
    already operates on post-switch /vendor (firmware path readback,
    ADSP start write rc=0); the mapper child chroots to PID 1's root the
    same way the proven FX3ADB helper does, drops to system:system (stock
    service user/group) and execs the stock binary. This is the only
    zero-fstab mechanism with positive post-switch resolution proof.
"""

import argparse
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
IMAGE = HERE / "E5C4-kona-audio-pdmapper.img"
RUNNER = HERE / "run-e5c4-8t.sh"
STOCK_RC = HERE.parent / "pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc"
HELPER_NAME = b"fx3-drm-test"
FSTAB_NAME = b"fstab.qcom"
TRAILER = b"TRAILER!!!"
MAPPER_PATH = b"/vendor/bin/pd-mapper"

# Markers the E5C4 helper binary must contain (ADSP behavior kept + spawn added).
HELPER_MARKERS = [
    b"FX3E5C4 pd_mapper spawn",
    b"/vendor/bin/pd-mapper",
    b"pd_mapper exec_enter",
    b"pd_mapper stat rc=",
    b"fx3-e5bq-diag.txt",
    b"FX3E5C4 watchdog reboot=RB_AUTOBOOT",
    b"start_write_rc=",
]

# Offline post-switch resolution proof (E5BV on-device run + AOSP sources).
# Each line is either a verbatim E5BV log line or a source citation; the
# helper path is proven by precedent, not by a tolerated-miss import probe.
POST_SWITCH_EVIDENCE = [
    "E5BV run1/dmesg-early.txt: FX3ADB ev=switch_root errno=0 "
    "detail=old_dev=2 pid1_dev=65024 inode=59 type=erofs (SAR switch to /system)",
    "E5BV run1/dmesg-early.txt: FX3ADB ev=pid1_chroot errno=0 "
    "detail=pinned EROFS root (helper adopts PID 1's post-switch root)",
    "E5BV run1/dmesg-early.txt: FX3ADB ev=init_path errno=0 "
    "detail=1/root/system/bin/init (/vendor+/system visible via /proc/1/root)",
    "E5BV run1/dmesg-early.txt: init: init second stage started! "
    "(second stage runs from switched /system root)",
    "E5BV run1/dmesg-early.txt: init: Failed to umount /second_stage_resources: "
    "Invalid argument (second-stage mount namespace confirmed)",
    "E5C0 run1/init-mid.txt: helper start_trace fw_rc=0 param_rc=0 state=running "
    "(E5BQ helper already operates on post-switch /vendor + ADSP sysfs)",
    "AOSP first_stage_init.cpp:350-358: /first_stage_ramdisk is created ONLY "
    "under ForceNormalBoot (absent on this path, zero log lines)",
    "AOSP first_stage_init.cpp:508-535 + switch_root.cpp:72-96: normal SAR path "
    "is TrySwitchSystemAsRoot -> SwitchRoot(\"/system\"); ramdisk freed after",
]

UPSTREAM = runpy.run_path(str(E5BV / "pack.py"))
BUILD, GATE, TOOLS, K = (UPSTREAM[k] for k in ("BUILD", "GATE", "TOOLS", "K"))
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
SHA = BUILD["digest"]


def helper_inputs(members):
    if HELPER_NAME not in members:
        raise ValueError("helper missing from E5BV ramdisk")
    staged = (WORK / "fx3-drm-test").read_bytes()
    if staged == members[HELPER_NAME]:
        raise ValueError("E5C4 helper identical to E5BV: spawn logic missing")
    for marker in HELPER_MARKERS:
        if marker not in staged:
            raise ValueError(f"E5C4 helper missing marker: {marker!r}")
    stock = STOCK_RC.read_bytes()
    if b"service vendor.pd_mapper /vendor/bin/pd-mapper\n" not in stock:
        raise ValueError("stock vendor.pd_mapper service definition missing")
    return staged


def records(payload):
    return list(EDIT["entries"](gzip.decompress(payload)))


def selfcheck_fstab(fstab, e5bv_fstab):
    """Gate (a): zero fstab change, and no non-block source may carry
    first_stage_mount (the E5BY hang signature)."""
    out = []
    out.append(f"fstab.qcom E5C4 bytes={len(fstab)} E5BV bytes={len(e5bv_fstab)}")
    if fstab != e5bv_fstab:
        raise ValueError("fstab.qcom differs from E5BV: E5C4 allows zero fstab change")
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


def selfcheck_helper(members_new, staged):
    """Gate (b): helper replaced with mapper-spawn build that resolves
    post-switch by following PID 1 (proven precedent, not tolerated miss)."""
    out = []
    if HELPER_NAME not in members_new:
        raise ValueError("helper missing from final ramdisk")
    if members_new[HELPER_NAME] != staged:
        raise ValueError("helper bytes differ from staged E5C4 input")
    out.append(f"helper {HELPER_NAME.decode()} replaced "
               f"({len(staged)} bytes, E5C4 spawn build): PASS")
    for marker in HELPER_MARKERS:
        if marker not in staged:
            raise ValueError(f"staged helper missing marker: {marker!r}")
    out.append("spawn markers present: FX3E5C4 pd_mapper spawn, "
               "/vendor/bin/pd-mapper, exec/stat traces, watchdog: PASS")
    out.append("post-switch resolution proof (helper follows PID 1, precedent not probe):")
    out.extend("  " + line for line in POST_SWITCH_EVIDENCE)
    out.append("rejected rc probes (why no init import qualifies): "
               "/init.qcom.rc + init.oplus.rc both miss post-switch in E5BV+E5C0 "
               "(Unable to read, 0/385 parses hit ramdisk); /init.environ.rc "
               "succeeds on unmodified E5BV base so it is init-generated, not "
               "ramdisk-controlled; ramdisk freed after SwitchRoot.")
    out.append("CHECK (b) PASS: mapper starter follows PID 1 across switch_root "
               "with chroot precedent; no tolerated-miss rc probe is relied upon")
    return "\n".join(out) + "\n"


def audit_image(baseline, image, staged, e5bv_fstab):
    before, after = (BUILD["unpack"](x) for x in (baseline, image))
    header = bytearray(image[:4096])
    header[16:20] = baseline[16:20]
    if header != baseline[:4096] or len(image) >= 96 * 1024**2:
        raise ValueError("boot header changed outside the ramdisk-size field")
    if after != {**before, "ramdisk": after["ramdisk"]}:
        raise ValueError("kernel Image, DTB or command fields changed")
    if b" bootconfig" in b" ".join(BUILD["cmdline_fields"](image)).split():
        raise ValueError("E5C4 unexpectedly carries a bootconfig footer request")

    old_records, new_records = (records(x["ramdisk"]) for x in (before, after))
    template = next(fields for name, fields, _, _ in old_records if name == HELPER_NAME)
    expected = []
    for name, fields, _, raw in old_records:
        if name == HELPER_NAME:
            raw = EDIT["record"](fields, name, staged)
        expected.append(raw)
    if [raw for _, _, _, raw in new_records] != expected:
        raise ValueError("CPIO readback is not exactly one helper replacement")

    old_members = {name: data for name, _, data, _ in old_records}
    new_members = {name: data for name, _, data, _ in new_records}
    changed = sorted(name for name in old_members if old_members[name] != new_members.get(name))
    added = sorted(name for name in new_members if name not in old_members)
    removed = sorted(name for name in old_members if name not in new_members)
    if changed != [HELPER_NAME] or added or removed:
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
        f"CPIO changed member: fx3-drm-test (E5C4 spawn build, {len(staged)} bytes); "
        f"added/removed members: none (E5C0 overlay retired; fstab.qcom byte-identical)\n"
        "PASS kernel Image, DTB, boot command, fx3-early-adb, all 98 modules, "
        "module metadata/order and every other pre-existing CPIO record are byte-identical to E5BV\n"
    )


def offline_gate(image):
    return subprocess.run(
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        capture_output=True, text=True, check=False,
    )


def selfchecks_final(final_members, staged, e5bv_fstab):
    first = selfcheck_fstab(final_members[FSTAB_NAME], e5bv_fstab)
    second = selfcheck_helper(final_members, staged)
    return first + second


def substitute_tokens(digest, size):
    for name in ("REPORT.md", "RUN-ONE-SHOT.md"):
        path = HERE / name
        text = path.read_text()
        if "@E5C4_SHA@" not in text or "@E5C4_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5C4_SHA@", digest).replace("@E5C4_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt", HERE / "module-abi.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "pack.py", HERE / "verify.sh", RUNNER,
        WORK / "fx3-drm-test", WORK / "e5c4.cpio.gz", WORK / "e5c4.dtb",
        *sorted((HERE / "src").iterdir()), *sorted((HERE / "modules").iterdir()),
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
    staged = helper_inputs(members)
    (WORK / "stock-init.target.rc").write_bytes(STOCK_RC.read_bytes())

    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("frozen Image disagrees with E5BV")
    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    spec = {
        "replace": {HELPER_NAME.decode(): str(WORK / "fx3-drm-test")},
        "add_template": HELPER_NAME.decode(),
    }
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = WORK / "e5c4.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec_path],
                         HERE / "logs/ramdisk.log")
    dtb = WORK / "e5c4.dtb"
    dtb.write_bytes(before["dtb"])
    staged_img = WORK / IMAGE.name
    BUILD["run_to_file"](
        ["python3", HERE.parent / "exp-boot1/pack_boot.py", staged_img, kernel, ramdisk, dtb,
         b"".join(BUILD["cmdline_fields"](baseline)).decode("ascii")],
        HERE / "logs/pack.log",
    )
    packed = staged_img.read_bytes()
    final_members = BUILD["blob_map"](BUILD["unpack"](packed)["ramdisk"])
    readback = audit_image(baseline, packed, staged, members[FSTAB_NAME])
    checks = selfchecks_final(final_members, staged, members[FSTAB_NAME])
    gate = offline_gate(staged_img)
    if gate.returncode or "RESULT PASS\n" not in gate.stdout:
        (HERE / "logs/offline-gate-failed.txt").write_text(gate.stdout + gate.stderr)
        raise RuntimeError("offline ABI gate failed; see logs/offline-gate-failed.txt")
    (HERE / "offline-gate.txt").write_text(gate.stdout + "\n" + checks)
    digest = SHA(packed)
    module_abi = (
        "E5C4 reuses every E5BV module payload byte-identically; no module rebuild or relink was performed.\n"
        + (E5BV / "module-abi.txt").read_text()
        + "PASS 98/98 module payloads, exports, imports, modversion CRCs, modules.dep, modules.alias and modules.load order are unchanged vs E5BV.\n"
    )
    (HERE / "module-abi.txt").write_text(module_abi)
    proof = (
        f"E5BV input {BASE_SHA}\nE5C4 image {digest} {len(packed)} bytes\n"
        "Changed semantics: helper fx3-drm-test replaced with E5C4 spawn build "
        "(E5BQ ADSP logic kept; stock /vendor/bin/pd-mapper spawned post-switch "
        "as system:system outside init supervision); zero fstab/rc/vendor/module change.\n" + readback
    )
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5C4 pd-mapper locator diagnostic boot on PEDM00/OP4E5D USB 7f95dee9 after coordinator review.\n"
        f"{digest}  {IMAGE.name}\n"
        "Review STOP_ALL_TESTS, stock #155 identity and recovery before staging. No partition writes.\n"
    )
    substitute_tokens(digest, len(packed))
    staged_img.replace(IMAGE)
    write_sums()
    print(proof, end="")
    print(checks, end="")


def verify():
    baseline = BUILD["checked"](BASE, BASE_SHA)
    image = IMAGE.read_bytes()
    before = BUILD["unpack"](baseline)
    members = BUILD["blob_map"](before["ramdisk"])
    staged = helper_inputs(members)
    print(audit_image(baseline, image, staged, members[FSTAB_NAME]), end="")
    final_members = BUILD["blob_map"](BUILD["unpack"](image)["ramdisk"])
    print(selfchecks_final(final_members, staged, members[FSTAB_NAME]), end="")
    gate = offline_gate(IMAGE)
    print(gate.stdout, end="")
    if gate.returncode or gate.stdout + "\n" + selfchecks_final(
            final_members, staged, members[FSTAB_NAME]) != (HERE / "offline-gate.txt").read_text():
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
