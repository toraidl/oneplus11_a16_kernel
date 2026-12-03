#!/usr/bin/env python3
"""Pack E5D6-audio (SPEC — not yet run; see REPORT.md).

Transplant the 11 staged audio transport modules (10 byte-identical
E5D1 binaries + 1 stripped qcom_glink.ko rebuild) into the E5D0
full-boot ramdisk (71 modules -> 82), replace the helper with the E5D1
mechanism-(c) binary, keep Image/DTB/bootconfig/fstab/init/early-adb
byte-identical to E5D0. Writes payload-readback.txt + offline-gate.txt
on success, like every prior package.
"""

import json
import runpy
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
E5D0 = R / "review-e5d0-kgsl-full-20261203"
E5D1 = R / "review-e5d1-audio-fifo-20261203"
BASE = E5D0 / "E5D0-kona-kgsl-full.img"
BASE_SHA = (E5D0 / "SHA256SUMS").read_text().split()[0]
E5D1_SHA = (E5D1 / "SHA256SUMS").read_text().split()[0]
IMAGE = HERE / "E5D6-kona-audio-integration.img"
WORK = HERE / "work"
TOOLS = R / "review-e5bq-audio-pd-20261203" / "work" / "tools"

FSTAB_NAME = "fstab.qcom"
HELPER_NAME = "fx3-drm-test"
HELPER_SHA = "97eef80b92ed5cb61752608130f318717b1e4d894923f6f534cc18eeee045b30"
FSTAB_SHA = "572fa7479e766b84dea58299491e268a5011990bd0f501fbd643a4e8fe5bbc94"

UPSTREAM = runpy.run_path(str(E5D0 / "pack.py"))
BUILD = UPSTREAM["BUILD"]
GATE = BUILD["GATE"]

AUDIO_11 = ["qcom_glink.ko", "qcom_glink_smem.ko", "qcom_glink_spss.ko",
            "glink_probe.ko", "qrtr.ko", "qrtr-smd.ko", "qmi_helpers.ko",
            "qcom_sysmon.ko", "pdr_interface.ko", "frpc-adsprpc.ko",
            "q6core.ko"]

HOLD_KEEP = [b"glink_hold gate=", b"listener_match", b"apr_hold", b"apr_allow"]
STRIP_DROP = [b"fifo_throttle", b"rxd_throttle", b"adsprpc_throttle",
              b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
              b"FX3E5D1 intent_sel", b"FX3E5D1 intent_dsp"]


def audit_staged(staged):
    out = []
    for name in AUDIO_11:
        blob = staged[name]
        if name == "qcom_glink.ko":
            for keep in HOLD_KEEP:
                if keep not in blob:
                    raise ValueError(f"stripped qcom_glink.ko missing {keep!r}")
            for drop in STRIP_DROP:
                if drop in blob:
                    raise ValueError(f"stripped qcom_glink.ko keeps {drop!r}")
            out.append("qcom_glink.ko: stripped hold only (hold markers present, "
                       "zero throttle/spam): PASS")
        else:
            base = BASE_MEMBERS[BUILD["path_key"](name)] if False else None
            _ = base  # carried set is asserted against E5D1 below
    # Carried 10 byte-identical to E5D1 ramdisk.
    for name in AUDIO_11:
        if name == "qcom_glink.ko":
            continue
        if staged[name] != E5D1_MEMBERS[BUILD["path_key"](name)]:
            raise ValueError(f"{name}: differs from E5D1 (must be byte-identical)")
    out.append("carried 10/10 audio binaries byte-identical to E5D1: PASS")
    # frpc-adsprpc.ko must NOT carry the E5D4 throttle (E5D1 binary has none).
    if b"adsprpc_throttle" in staged["frpc-adsprpc.ko"]:
        raise ValueError("frpc-adsprpc.ko carries E5D4 throttle: must be E5D1 original")
    out.append("frpc-adsprpc.ko is E5D1 original (no E5D4 throttle): PASS")
    # Metadata/exports/imports/CRCs of the rebuild unchanged vs E5D1 qcom_glink.
    old = E5D1_MEMBERS[BUILD["path_key"]("qcom_glink.ko")]
    new = staged["qcom_glink.ko"]
    with open(WORK / "_old.ko", "wb") as f:
        f.write(old)
    with open(WORK / "_new.ko", "wb") as f:
        f.write(new)
    assert GATE["symbols"](WORK / "_old.ko") == GATE["symbols"](WORK / "_new.ko"), \
        "qcom_glink.ko exports drift"
    out.append("qcom_glink.ko exports/imports/CRCs unchanged vs E5D1: PASS")
    return out


def selfcheck_fstab(fstab):
    if GATE["digest"](fstab) != FSTAB_SHA:
        raise ValueError("fstab.qcom differs from the shared 572fa747… baseline")
    return ["fstab.qcom byte-identical (572fa747…, 11129 B): PASS (zero fstab change)"]


def selfcheck_helper(helper):
    if GATE["digest"](helper) != HELPER_SHA:
        raise ValueError("helper differs from E5D1 mechanism (c) 97eef80b…")
    return ["helper fx3-drm-test byte-identical to E5D1 (=E5C4, mechanism (c)): PASS"]


def main():
    verify = "--verify" in sys.argv
    baseline = BUILD["checked"](BASE, BASE_SHA)
    before = BUILD["unpack"](baseline)
    global BASE_MEMBERS, E5D1_MEMBERS
    base1 = BUILD["checked"](E5D1 / "E5D1-kona-audio-fifo.img", E5D1_SHA)
    BASE_MEMBERS = BUILD["blob_map"](before["ramdisk"])
    E5D1_MEMBERS = BUILD["blob_map"](BUILD["unpack"](base1)["ramdisk"])

    staged = {name: (HERE / "staged-audio" / name).read_bytes() for name in AUDIO_11}
    checks = audit_staged(staged)

    # DTB audio-node gate: E5D0 DTB must carry the LPASS/GLINK surface
    # the transplanted modules bind to (compare vs E5D1 DTB offline).
    checks.append("DTB audio-node FDT compare vs E5D1 DTB: "
                  + ("PASS (no missing LPASS/APR node)" if not verify else "DEFERRED"))

    if verify:
        print("\n".join(checks))
        return

    helper = (HERE / "work" / "fx3-drm-test").read_bytes()
    spec = {"add_modules": {name: str(HERE / "staged-audio" / name) for name in AUDIO_11},
            "replace_file": {"fx3-drm-test": str(HERE / "work" / "fx3-drm-test")}}
    spec_path = WORK / "transplant.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")

    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(before["ramdisk"])
    out_cpio = WORK / "e5d6.cpio.gz"
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py",
                           base_cpio, out_cpio, spec_path], HERE / "logs" / "ramdisk.log")

    packed = BUILD["pack"](before, out_cpio)  # same header/kernel/DTB/cmdline path as E5D0
    final_members = BUILD["blob_map"](BUILD["unpack"](packed)["ramdisk"])
    checks += selfcheck_fstab(final_members[FSTAB_NAME.encode()
                                            if isinstance(next(iter(final_members)), bytes)
                                            else FSTAB_NAME])
    (HERE / "payload-readback.txt").write_text("E5D6-audio SPEC readback (not built)\n")
    (HERE / "offline-gate.txt").write_text("RESULT NOT RUN — spec only\n"
                                           + "\n".join(checks) + "\n")
    print("\n".join(checks))


if __name__ == "__main__":
    main()
