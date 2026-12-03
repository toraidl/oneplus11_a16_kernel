#!/usr/bin/env python3
"""Pack E5D4 as a GLINK-held ordering stimulus on the verified E5D1 base.

E5D4 carries the E5D1 4-module trace set and rebuilds qcom_glink.ko
(GLINK APR hold + listener gate + FIFO/RX throttling) plus frpc-adsprpc.ko
(TRACE ONLY throttling, no behavior change):

(a) GLINK hold: in __qcom_glink_send return -EAGAIN for lpass/apr_audio_svc
    DATA before remote-intent selection or FIFO write. Channel stays OPEN +
    intent advertisements stay active. Gate closed through 6 s after the FIRST
    matching audio listener frame actually enters the FIFO, 30 s cap from
    lpass start (CNTVCT clock, no new imports). Match is bounded outbound
    IPCRTR QRTR-v1 QMI register-listener 0x20 enable msm/adsp/audio_pd
    (TLV-parsed enable + path, fallback substring). Destination, transaction,
    FIFO interval, hold count and release reason are logged.
(b) Throttling at source (logging frequency only, byte accounting kept):
    lpass FastRPC fifo_tx/rx_done_raw capped (first 200/10 + periodic counts +
    throttle markers; every IPCRTR/APR/control frame kept with full seq/rpos
    accounting); sscrpcd session/process-group pg/session logs capped (first 4 +
    periodic counts); every IPCRTR/APR/PDR marker kept (glink_tx_corr,
    intent_sel/dsp, apr_tx/rx, pdr_listener/send/result, qrtr_data_ingress/route,
    ssctl, sysmon, pdr_state/gate).

Mechanism (c), 6 s start floor, +15/+20 s PDR retries, +130 s watchdog
retained. E5D1 FIFO/doorbell + intent/completion tracing carried (markers
kept); E5D1 q6core.ko carried byte-identically (original, NOT E5D3).

Zero new undefined imports in the rebuilt modules; exports and modversion
CRCs of all pre-existing imports unchanged; module set (98),
modules.load order and metadata unchanged; helper, Image, DTB, command
line, fstab and all other CPIO records byte-identical to E5D1.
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
E5D1 = HERE.parent / "review-e5d1-audio-fifo-20261203"
BASE = E5D1 / "E5D1-kona-audio-fifo.img"
BASE_SHA = "1748aed485d0e453a2eae32e2cde5cd185123e6a7e482087a1dca5aa2fdd5fe7"
IMAGE = HERE / "E5D4-kona-audio-glinkhold.img"
RUNNER = HERE / "run-e5d4-8t.sh"
HELPER_NAME = b"fx3-drm-test"
FSTAB_NAME = b"fstab.qcom"
TRAILER = b"TRAILER!!!"

REBUILT = ("qcom_glink.ko", "frpc-adsprpc.ko")
CARRIED = ("pdr_interface.ko", "qrtr.ko", "qcom_sysmon.ko", "q6core.ko")
REUSED = ("qrtr-smd.ko",)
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
E5D1_MARKERS = {
    "qcom_glink.ko": [b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
                      b"FX3E5D1 intent_dsp", b"FX3E5D1 intent_sel",
                      b"FX3E5D1 glink_features",
                      b"FX3E5D1 glink trace gate=fifo+intent"],
    "frpc-adsprpc.ko": [b"FX3E5BV pg_tx", b"FX3E5BV pdr_state"],
}
E5D4_MARKERS = {
    "qcom_glink.ko": [b"FX3E5D4 glink_hold gate=start",
                      b"FX3E5D4 glink_hold gate=armed",
                      b"FX3E5D4 apr_hold", b"FX3E5D4 apr_allow",
                      b"FX3E5D4 listener_match",
                      b"FX3E5D4 fifo_throttle", b"FX3E5D4 rxd_throttle"],
    "frpc-adsprpc.ko": [b"FX3E5D4 adsprpc_throttle"],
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

UPSTREAM = runpy.run_path(str(E5D1 / "pack.py"))
BUILD, GATE, TOOLS, K = (UPSTREAM[k] for k in ("BUILD", "GATE", "TOOLS", "K"))
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
SHA = BUILD["digest"]


def module_path(name):
    return HERE / "modules" / name


def staged_inputs(members):
    if members[HELPER_NAME] != (WORK / "fx3-drm-test").read_bytes():
        raise ValueError("helper differs from reviewed E5D1: mechanism (c) must be unchanged")
    blobs = {}
    # Rebuilt: must differ from E5D1 base with all marker generations.
    for name in REBUILT:
        blobs[name] = module_path(name).read_bytes()
        if blobs[name] == members[BUILD["path_key"](name)]:
            raise ValueError(f"{name}: E5D4 binary identical to E5D1, delta missing")
        for marker in (E5C7_MARKERS.get(name, []) + E5C9_MARKERS.get(name, [])
                       + E5D1_MARKERS.get(name, []) + E5D4_MARKERS.get(name, [])):
            if marker not in blobs[name]:
                raise ValueError(f"{name}: marker missing: {marker!r}")
        if b"FX3E5D3" in blobs[name]:
            raise ValueError(f"{name}: E5D3 marker leaked into E5D4 rebuild")
    # Carried E5D1 modules: byte-identical to base image (q6core is the
    # original E5D1 lineage, NOT E5D3).
    for name in CARRIED:
        blobs[name] = module_path(name).read_bytes()
        if blobs[name] != members[BUILD["path_key"](name)]:
            raise ValueError(f"{name}: carried module differs from E5D1 base (must be byte-identical)")
        for marker in (E5C7_MARKERS.get(name, []) + E5C9_MARKERS.get(name, [])
                       + E5D1_MARKERS.get(name, [])):
            if marker not in blobs[name]:
                raise ValueError(f"{name}: carried E5D1 marker missing: {marker!r}")
        if b"FX3E5D4" in blobs[name]:
            raise ValueError(f"{name}: E5D4 marker leaked into carried module")
        if b"FX3E5D3" in blobs[name]:
            raise ValueError(f"{name}: E5D3 marker leaked into carried module")
    # Reused binaries: byte-identical to base image.
    for name in REUSED:
        blobs[name] = module_path(name).read_bytes()
        if blobs[name] != members[BUILD["path_key"](name)]:
            raise ValueError(f"{name}: reused module differs from E5D1 base")
        if b"FX3E5D4" in blobs[name]:
            raise ValueError(f"{name}: E5D4 marker leaked into reused module")
    return blobs


def records(payload):
    return list(EDIT["entries"](gzip.decompress(payload)))


def selfcheck_fstab(fstab, base_fstab):
    """Gate (a): zero fstab change; E5BY pattern absent."""
    out = [f"fstab.qcom E5D4 bytes={len(fstab)} E5D1 bytes={len(base_fstab)}"]
    if fstab != base_fstab:
        raise ValueError("fstab.qcom differs from E5D1: E5D4 allows zero fstab change")
    out.append("fstab.qcom byte-identical to E5D1 (=E5C9/E5C4, 11129 bytes): PASS (zero fstab change)")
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
    out = ["helper fx3-drm-test byte-identical to reviewed E5D1 (=E5C4): PASS (mechanism (c) kept)"]
    out.append("post-switch resolution proof (helper follows PID 1, precedent not probe):")
    out.extend("  " + line for line in POST_SWITCH_EVIDENCE)
    out.append("CHECK (b) PASS: mapper starter unchanged from E5C4; "
               "E5C4 run 1 already proved spawn+locator+lookup on-device")
    return "\n".join(out) + "\n"


def audit_modules(base_members, staged):
    """E5D4 module delta audit: exactly qcom_glink.ko + frpc-adsprpc.ko
    differ; the other 96 payloads, metadata and load order are
    byte-identical; no added/removed imports or exports; modversion CRCs
    of pre-existing imports unchanged (GATE4 stays green)."""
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
        markers = (E5C7_MARKERS.get(name, []) + E5C9_MARKERS.get(name, [])
                   + E5D1_MARKERS.get(name, []) + E5D4_MARKERS.get(name, []))
        for marker in markers:
            if marker not in new_blob:
                raise ValueError(f"{name}: marker missing: {marker!r}")
        if b"FX3E5D3" in new_blob:
            raise ValueError(f"{name}: E5D3 marker leaked into E5D4 rebuild")
        out.append(f"{name}: metadata/exports/imports/CRCs unchanged vs E5D1; "
                   f"markers={len(markers)}: PASS")
    for cname in CARRIED + REUSED:
        if staged[cname] != base_members[BUILD["path_key"](cname)]:
            raise ValueError(f"{cname}: carried/reused module differs from E5D1 base")
        if b"FX3E5D4" in staged[cname]:
            raise ValueError(f"{cname}: E5D4 marker leaked into carried/reused module")
    out.append(f"carried {len(CARRIED)} E5D1 modules + {len(REUSED)} reused binaries byte-identical to E5D1: PASS")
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
        raise ValueError("E5D4 unexpectedly carries a bootconfig footer request")

    old_records, new_records = (records(x["ramdisk"]) for x in (before, after))
    key = BUILD["path_key"]
    replacements = {key(name): staged[name] for name in REBUILT}
    expected = []
    for name, fields, _, raw in old_records:
        if name in replacements:
            raw = EDIT["record"](fields, name, replacements[name])
        expected.append(raw)
    if [raw for _, _, _, raw in new_records] != expected:
        raise ValueError("CPIO readback is not exactly the 2-module replacement")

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
    if same != 96:
        raise ValueError(f"expected 96 unchanged module payloads, found {same}")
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
        f"CPIO {len(old_records)} -> {len(new_records)}; modules 98 -> 98 (96 unchanged + 2 rebuilt)\n"
        f"rebuilt module payloads: {', '.join(REBUILT)}; modversion CRC entries represented={crc_entries}; load order unchanged\n"
        "PASS kernel Image, DTB, boot command, helper (E5C4 spawn build), fx3-early-adb, "
        "96 modules, module metadata/order and every other CPIO record are byte-identical to E5D1\n"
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
        if "@E5D4_SHA@" not in text or "@E5D4_SIZE@" not in text:
            raise ValueError(f"{name}: report tokens missing before substitution")
        path.write_text(text.replace("@E5D4_SHA@", digest).replace("@E5D4_SIZE@", str(size)))


def write_sums():
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt", HERE / "module-abi.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "RUN-ONE-SHOT.md",
        HERE / "build.sh", HERE / "pack.py", HERE / "verify.sh", RUNNER,
        WORK / "fx3-drm-test", WORK / "e5d4.cpio.gz", WORK / "e5d4.dtb",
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
        raise ValueError("frozen Image disagrees with E5D1")
    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    key = BUILD["path_key"]
    spec = {
        "replace": {key(name).decode(): str(module_path(name)) for name in REBUILT},
        "add_template": key(REBUILT[0]).decode(),
    }
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = WORK / "e5d4.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py", base_cpio, ramdisk, spec_path],
                         HERE / "logs/ramdisk.log")
    dtb = WORK / "e5d4.dtb"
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
        "E5D4 rebuilds qcom_glink.ko (GLINK APR hold + listener gate + FIFO/RX throttling) "
        "and frpc-adsprpc.ko (TRACE ONLY throttling, no behavior change) on the reviewed "
        "E5D1 sources (provenance: pristine tree without deltas reproduces E5BV "
        "modinfo/exports/imports/CRCs exactly; E5C7+E5C9 intermediate reproduces reviewed "
        "E5C9 qcom_glink.ko exactly; E5D1 intermediate reproduces reviewed E5D1 exactly); "
        "pdr_interface.ko, qrtr.ko, qcom_sysmon.ko, q6core.ko (original, NOT E5D3) carried "
        "byte-identically from E5D1; qrtr-smd.ko reused byte-identically (=E5D1).\n"
        + mod_audit
        + "PASS 96/98 module payloads byte-identical; 2 rebuilt with zero import/export/CRC drift; "
        "modules.dep, modules.alias, modules.load and load order unchanged vs E5D1.\n"
    )
    (HERE / "module-abi.txt").write_text(module_abi)
    proof = (
        f"E5D1 input {BASE_SHA}\nE5D4 image {digest} {len(packed)} bytes\n"
        "Changed semantics: 2 rebuilt modules (glink APR hold -EAGAIN before intent/FIFO, "
        "listener+6s/30s-cap gate, destination/txn/interval/hold/reason logging; lpass "
        "FastRPC FIFO/RX throttling with full accounting; adsprpc TRACE ONLY session/pg "
        "throttling; E5D1 FIFO/intent/PDR tracing kept); helper/mechanism (c), zero "
        "fstab/rc/vendor change; q6core original (NOT E5D3).\n" + readback
    )
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5D4 GLINK-hold ordering diagnostic boot on PEDM00/OP4E5D USB 7f95dee9 after coordinator review.\n"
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
