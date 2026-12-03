#!/usr/bin/env python3
"""Pack E5C9 as a 4-module addressed-transaction trace on reviewed E5C4.

E5C9 keeps mechanism (c) (E5C4 helper-spawned stock pd-mapper, zero fstab
change) and the E5C7 DSP-side tracing + PDR retry, and adds
addressed-transaction tracing to four kernel modules:

- qcom_glink.ko: E5C9 TX/RX_DONE correlation lines (`glink_tx_corr`,
  `glink_rx_done_corr` with channel name + intent ID) beside the E5C7
  IPCRTR gate; FIFO TX (fifo_rc) vs remote RX_DONE now joinable by
  intent ID + kernel timestamp.
- qrtr.ko (af_qrtr.c): `qrtr_data_ingress` for every addressed QRTR DATA
  frame before validation (QRTR version, src/dst, length, decoded QMI
  type/txn ID/message ID for notifier 0x20/0x22 and SSCTL traffic) plus
  `qrtr_data_route` outcomes (forward / local / drop_no_port /
  drop_queue).
- pdr_interface.ko: `pdr_notifier_match` (announcement vs lookup match),
  `pdr_listener_send` (+ txn ID) / `send_fail` / `wait` /
  `pdr_listener_result` (decoded QMI result/error/state-valid bit,
  origin=remote vs origin=local_timeout fallback), `pdr_indication`
  (origin=remote_indication).
- qcom_sysmon.ko: `sysmon_lookup_add` (ADSP SSCTL lookup),
  `ssctl_new_server` + `ssctl_match` accept/reject reasons (ADSP lookup
  + callback match), `sysmon_notify_skip/attempt` + `sysmon_send_event`
  path/results for peer events. ZERO new transactions.

Zero new undefined imports in any rebuilt module (asserted); exports and
modversion CRCs of all pre-existing imports unchanged; module set (98),
modules.load order and metadata unchanged; helper, Image, DTB, command
line, fstab and all other CPIO records byte-identical to E5C4.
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
E5C4 = HERE.parent / "review-e5c4-audio-pdmapper-20261203"
BASE = E5C4 / "E5C4-kona-audio-pdmapper.img"
BASE_SHA = "2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632"
IMAGE = HERE / "E5C9-kona-audio-txn.img"
RUNNER = HERE / "run-e5c9-8t.sh"
HELPER_NAME = b"fx3-drm-test"
FSTAB_NAME = b"fstab.qcom"
TRAILER = b"TRAILER!!!"

REBUILT = ("qcom_glink.ko", "pdr_interface.ko", "qrtr.ko", "qcom_sysmon.ko")
REUSED = ("frpc-adsprpc.ko", "qrtr-smd.ko")
E5C7_MARKERS = {
    "qcom_glink.ko": [b"FX3E5C7 glink trace gate=apr_audio_svc+IPCRTR"],
    "pdr_interface.ko": [b"FX3E5C7 pdr_retry armed", b"FX3E5C7 pdr_retry fire",
                         b"FX3E5C7 pdr_retry pass", b"FX3E5C7 pdr_retry state"],
    "qrtr.ko": [b"FX3E5C7 qrtr_ns new_server", b"FX3E5C7 qrtr_ns del_server"],
    "qcom_sysmon.ko": [],
}
E5C9_MARKERS = {
    "qcom_glink.ko": [b"FX3E5C9 glink_tx_corr", b"FX3E5C9 glink_rx_done_corr",
                      b"FX3E5C9 glink trace gate=txn"],
    "pdr_interface.ko": [b"FX3E5C9 pdr_listener_send",
                         b"FX3E5C9 pdr_listener_result",
                         b"FX3E5C9 pdr_notifier_match",
                         b"FX3E5C9 pdr_indication"],
    "qrtr.ko": [b"FX3E5C9 qrtr_data_ingress", b"FX3E5C9 qrtr_data_route"],
    "qcom_sysmon.ko": [b"FX3E5C9 sysmon_lookup_add",
                       b"FX3E5C9 ssctl_new_server",
                       b"FX3E5C9 ssctl_match",
                       b"FX3E5C9 sysmon_notify_attempt",
                       b"FX3E5C9 sysmon_send_event"],
}

# Post-switch resolution proof retained from E5C4 (helper unchanged).
POST_SWITCH_EVIDENCE = [
    "E5BV run1/dmesg-early.txt: FX3ADB ev=switch_root errno=0 "
    "detail=old_dev=2 pid1_dev=65024 inode=59 type=erofs (SAR switch to /system)",
    "E5BV run1/dmesg-early.txt: FX3ADB ev=pid1_chroot errno=0 "
    "detail=pinned EROFS root (helper adopts PID 1's post-switch root)",
    "E5BV run1/dmesg-early.txt: FX3ADB ev=init_path errno=0 "
    "detail=1/root/system/bin/init (/vendor+/system visible via /proc/1/root)",
    "E5BV run1/dmesg-early.txt: init: init second stage started! "
    "(second stage runs from switched /system root)",
    "E5C0 run1/init-mid.txt: helper start_trace fw_rc=0 param_rc=0 state=running "
    "(E5BQ helper already operates on post-switch /vendor + ADSP sysfs)",
    "E5C4 run1: helper spawned stock /vendor/bin/pd-mapper at t_ms=6909 "
    "(pid 518, PPID 1, user system, alive at 57 s); locator + lookup rc=0",
]

UPSTREAM = runpy.run_path(str(E5C4 / "pack.py"))
BUILD, GATE, TOOLS, K = (UPSTREAM[k] for k in ("BUILD", "GATE", "TOOLS", "K"))
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
SHA = BUILD["digest"]


def module_path(name):
    return HERE / "modules" / name


def staged_inputs(members):
    if members[HELPER_NAME] != (WORK / "fx3-drm-test").read_bytes():
        raise ValueError("helper differs from reviewed E5C4: mechanism (c) must be unchanged")
    blobs = {}
    for name in REBUILT:
        blobs[name] = module_path(name).read_bytes()
        if blobs[name] == members[BUILD["path_key"](name)]:
            raise ValueError(f"{name}: E5C9 binary identical to E5C4, delta missing")
        for marker in E5C7_MARKERS[name] + E5C9_MARKERS[name]:
            if marker not in blobs[name]:
                raise ValueError(f"{name}: marker missing: {marker!r}")
    return blobs


def records(payload):
    return list(EDIT["entries"](gzip.decompress(payload)))


def selfcheck_fstab(fstab, base_fstab):
    """Gate (a): zero fstab change; E5BY pattern absent."""
    out = [f"fstab.qcom E5C9 bytes={len(fstab)} E5C4 bytes={len(base_fstab)}"]
    if fstab != base_fstab:
        raise ValueError("fstab.qcom differs from E5C4: E5C9 allows zero fstab change")
    out.append("fstab.qcom byte-identical to E5C4 (=E5BV, 11129 bytes): PASS (zero fstab change)")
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


def selfcheck_helper(members_new):
    """Gate (b): E5C4 helper-spawn mechanism byte-identical, post-switch
    resolution proof retained (no tolerated-miss rc probe relied upon)."""
    out = ["helper fx3-drm-test byte-identical to reviewed E5C4: PASS (mechanism (c) kept)"]
    out.append("post-switch resolution proof (helper follows PID 1, precedent not probe):")
    out.extend("  " + line for line in POST_SWITCH_EVIDENCE)
    out.append("CHECK (b) PASS: mapper starter unchanged from E5C4; "
               "E5C4 run 1 already proved spawn+locator+lookup on-device")
    return "\n".join(out) + "\n"


def audit_modules(base_members, staged):
    """E5C9 module delta audit: exactly the 4 rebuilt modules differ; the
    other 94 payloads, metadata and load order are byte-identical; no
    added/removed imports or exports; modversion CRCs of pre-existing
    imports unchanged (GATE4 stays green)."""
    out = []
    for name in REBUILT:
        old_blob = base_members[BUILD["path_key"](name)]
        new_blob = staged[name]
        old_info = GATE["modinfo"](old_blob)
        new_info = GATE["modinfo"](new_blob)
        for info in (old_info, new_info):
            for key in ("intree", "scmversion"):
                info.pop(key, None)
        if old_info != new_info:
            raise ValueError(f"{name}: module metadata drift (non-tracing change?)")
        if GATE["symbols"](HERE / "modules" / name) != GATE["symbols"](
                _tmp(old_blob, name)):
            raise ValueError(f"{name}: exported symbol ABI changed")
        old_u = {r[-1] for r in GATE["nm"](_tmp(old_blob, name), "-u")}
        new_u = {r[-1] for r in GATE["nm"](HERE / "modules" / name, "-u")}
        if old_u != new_u:
            raise ValueError(f"{name}: imports added={sorted(new_u-old_u)} removed={sorted(old_u-new_u)}")
        old_crcs, new_crcs = (dict(GATE["versions"](x)) for x in (old_blob, new_blob))
        if old_crcs != new_crcs:
            raise ValueError(f"{name}: modversion CRC entries changed: "
                             f"{ {k: (old_crcs.get(k), new_crcs.get(k)) for k in set(old_crcs) | set(new_crcs) if old_crcs.get(k) != new_crcs.get(k)} }")
        for marker in E5C7_MARKERS[name] + E5C9_MARKERS[name]:
            if marker not in new_blob:
                raise ValueError(f"{name}: marker missing: {marker!r}")
        out.append(f"{name}: metadata/exports/imports/CRCs unchanged vs E5C4; "
                   f"E5C7+E5C9 markers={len(E5C7_MARKERS[name]) + len(E5C9_MARKERS[name])}: PASS")
    return "\n".join(out) + "\n"


def _tmp(blob, name):
    import tempfile
    path = WORK / f"tmp-{name}"
    path.write_bytes(blob)
    return path


def audit_image(baseline, image, staged):
    before, after = (BUILD["unpack"](x) for x in (baseline, image))
    header = bytearray(image[:4096])
    header[16:20] = baseline[16:20]
    if header != baseline[:4096] or len(image) >= 96 * 1024**2:
        raise ValueError("boot header changed outside the ramdisk-size field")
    if after != {**before, "ramdisk": after["ramdisk"]}:
        raise ValueError("kernel Image, DTB or command fields changed")
    if b" bootconfig" in b" ".join(BUILD["cmdline_fields"](image)).split():
        raise ValueError("E5C9 unexpectedly carries a bootconfig footer request")

    old_records, new_records = (records(x["ramdisk"]) for x in (before, after))
    key = BUILD["path_key"]
    replacements = {key(name): staged[name] for name in REBUILT}
    expected = []
    for name, fields, _, raw in old_records:
        if name in replacements:
            raw = EDIT["record"](fields, name, replacements[name])
        expected.append(raw)
    if [raw for _, _, _, raw in new_records] != expected:
        raise ValueError("CPIO readback is not exactly the 4-module replacement")

    old_members = {name: data for name, _, data, _ in old_records}
    new_members = {name: data for name, _, data, _ in new_records}
    changed = sorted(name.decode() for name in old_members if old_members[name] != new_members.get(name))
    added = sorted(name.decode() for name in new_members if name not in old_members)
    removed = sorted(name.decode() for name in old_members if name not in new_members)
    if sorted(changed) != sorted(f"lib/modules/5.15/{n}" for n in REBUILT) or added or removed:
        raise ValueError(f"unexpected member delta changed={changed} added={added} removed={removed}")

    old_mods = {name: data for name, data in old_members.items() if name.endswith(b".ko")}
    new_mods = {name: data for name, data in new_members.items() if name.endswith(b".ko")}
    if len(new_mods) != 98 or set(new_mods) != set(old_mods):
        raise ValueError("module set changed or is not 98 modules")
    same = sum(1 for name in old_mods if old_mods[name] == new_mods[name])
    if same != 94:
        raise ValueError(f"expected 94 unchanged module payloads, found {same}")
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
        f"CPIO {len(old_records)} -> {len(new_records)}; modules 98 -> 98 (94 unchanged + 4 rebuilt)\n"
        f"rebuilt module payloads: {', '.join(REBUILT)}; modversion CRC entries represented={crc_entries}; load order unchanged\n"
        "PASS kernel Image, DTB, boot command, helper (E5C4 spawn build), fx3-early-adb, "
        "94 modules, module metadata/order and every other CPIO record are byte-identical to E5C4\n"
    )


def offline_gate(image):
    return subprocess.run(
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        capture_output=True, text=True, check=False,
    )


def substitute_tokens(digest, size):
    for name in ("REPORT.md", "RUN-ONE-SHOT.md"):
        path = HERE / name
        text = path.read_text()
        if "@E5C9_SHA@" not in text or "@E5C9_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5C9_SHA@", digest).replace("@E5C9_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt", HERE / "module-abi.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "pack.py", HERE / "verify.sh", RUNNER,
        WORK / "fx3-drm-test", WORK / "e5c9.cpio.gz", WORK / "e5c9.dtb",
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
    staged = staged_inputs(members)
    (WORK / "fx3-drm-test").write_bytes(members[HELPER_NAME])

    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("frozen Image disagrees with E5C4")
    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    key = BUILD["path_key"]
    spec = {
        "replace": {key(name).decode(): str(module_path(name)) for name in REBUILT},
        "add_template": key(REBUILT[0]).decode(),
    }
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = WORK / "e5c9.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec_path],
                         HERE / "logs/ramdisk.log")
    dtb = WORK / "e5c9.dtb"
    dtb.write_bytes(before["dtb"])
    staged_img = WORK / IMAGE.name
    BUILD["run_to_file"](
        ["python3", HERE.parent / "exp-boot1/pack_boot.py", staged_img, kernel, ramdisk, dtb,
         b"".join(BUILD["cmdline_fields"](baseline)).decode("ascii")],
        HERE / "logs/pack.log",
    )
    packed = staged_img.read_bytes()
    final_members = BUILD["blob_map"](BUILD["unpack"](packed)["ramdisk"])
    mod_audit = audit_modules(members, staged)
    readback = audit_image(baseline, packed, staged)
    checks = (selfcheck_fstab(final_members[FSTAB_NAME], members[FSTAB_NAME])
              + selfcheck_helper(final_members))
    gate = offline_gate(staged_img)
    if gate.returncode or "RESULT PASS\n" not in gate.stdout:
        (HERE / "logs/offline-gate-failed.txt").write_text(gate.stdout + gate.stderr)
        raise RuntimeError("offline ABI gate failed; see logs/offline-gate-failed.txt")
    (HERE / "offline-gate.txt").write_text(gate.stdout + "\n" + mod_audit + checks)
    digest = SHA(packed)
    module_abi = (
        "E5C9 rebuilds qcom_glink.ko, pdr_interface.ko, qrtr.ko and qcom_sysmon.ko with "
        "addressed-transaction tracing on the reviewed E5C7 sources (provenance: pristine tree "
        "without the deltas reproduces E5BV modinfo/exports/imports/CRCs exactly for "
        "glink/pdr/qrtr, and the E5C4 ramdisk sysmon behavior exactly); "
        "frpc-adsprpc.ko and qrtr-smd.ko are reused byte-identically from E5BV.\n"
        + mod_audit
        + "PASS 94/98 module payloads byte-identical; 4 rebuilt with zero import/export/CRC drift; "
        "modules.dep, modules.alias, modules.load and load order unchanged vs E5C4.\n"
    )
    (HERE / "module-abi.txt").write_text(module_abi)
    proof = (
        f"E5C4 input {BASE_SHA}\nE5C9 image {digest} {len(packed)} bytes\n"
        "Changed semantics: 4 rebuilt modules (glink TX/RX_DONE correlation, QRTR DATA "
        "ingress + route, PDR listener/match/result decode, sysmon SSCTL/peer-event trace; "
        "PDR +15s/+20s retry kept); helper/mechanism (c), zero fstab/rc/vendor change.\n" + readback
    )
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5C9 addressed-transaction diagnostic boot on PEDM00/OP4E5D USB 7f95dee9 after coordinator review.\n"
        f"{digest}  {IMAGE.name}\n"
        "Review STOP_ALL_TESTS, stock #155 identity and recovery before staging. No partition writes.\n"
    )
    substitute_tokens(digest, len(packed))
    staged_img.replace(IMAGE)
    write_sums()
    print(proof, end="")
    print(mod_audit + checks, end="")


def verify():
    baseline = BUILD["checked"](BASE, BASE_SHA)
    image = IMAGE.read_bytes()
    before = BUILD["unpack"](baseline)
    members = BUILD["blob_map"](before["ramdisk"])
    staged = staged_inputs(members)
    print(audit_modules(members, staged), end="")
    print(audit_image(baseline, image, staged), end="")
    final_members = BUILD["blob_map"](BUILD["unpack"](image)["ramdisk"])
    print(selfcheck_fstab(final_members[FSTAB_NAME], members[FSTAB_NAME])
          + selfcheck_helper(final_members), end="")
    gate = offline_gate(IMAGE)
    print(gate.stdout, end="")
    if gate.returncode or gate.stdout + "\n" + audit_modules(members, staged) + selfcheck_fstab(
            final_members[FSTAB_NAME], members[FSTAB_NAME]) + selfcheck_helper(
            final_members) != (HERE / "offline-gate.txt").read_text():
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
