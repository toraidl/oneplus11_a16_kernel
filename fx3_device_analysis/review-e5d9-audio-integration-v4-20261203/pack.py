#!/usr/bin/env python3
"""Pack E5D9-audio v4: transplant the 22-module audio closure onto the
E5D0 full-boot base, apply the reviewed LPASS+APR DT delta, and emit a
candidate (per falsification variant) that reopens cleanly or fails loudly.

Base: E5D0-kona-kgsl-full (71 modules, full-boot lineage).
Donor: E5D1-kona-audio-fifo (98 modules, audio lineage).
Result: 93 modules (71 E5D0 order + 22 E5D1 relative order), DT delta
applied, bootconfig footer preserved. No phone/boot/flash/commit ops.

Variants (falsification arms, same source, one -D flag each; the baked
arm string in the glink ELF selects and verifies the arm BEFORE the first
send): hold (default), delay (validated-UP delay window reaches CORE),
bypass (open control, identical instrumentation).  --variant selects which
pair is packed and which IMAGE name is emitted.

FAIL fixes vs v3 (Sol re-audit NO-GO on bd3e3c1e):
- The glink patch adds ZERO imports (no msleep/module_param/param_ops) and
  the pdr patch adds EXACTLY the four validated-path imports; every import
  CRC is pinned in PINNED_IMPORT_CRC and proven from rebuilt ELF metadata
  (nm -u + __versions, never __crc_ map splicing).  The pdr dep line is
  REGENERATED from the rebuilt ELF (provider walk), never spliced.
- The packer writes the image SHA entry into SHA256SUMS itself.
- verify.sh/--verify enforces IDENTICAL dep/alias/payload checks (no skip).
- Boot header cmdline bytes + /init first bytes are pinned (any change
  rejected); merged-tree PAS IRQ/SMEM + APR domain/service assertions;
  GPR absence enforced (Kona = APR; gpr_dlkm dropped with written reason).
- Negative C (GPR node without compatible rejected) + D (changed
  cmdline/init byte rejected) join negatives A/B.
"""

import difflib
import json
import os
import runpy
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
E5D0 = R / "review-e5d0-kgsl-full-20261203"
E5D1 = R / "review-e5d1-audio-fifo-20261203"
R47 = R / "review-r47-qseecom-module-20261201"
BASE = E5D0 / "E5D0-kona-kgsl-full.img"
BASE_SHA = (E5D0 / "SHA256SUMS").read_text().split()[0]
E5D1_IMG = E5D1 / "E5D1-kona-audio-fifo.img"
E5D1_SHA = (E5D1 / "SHA256SUMS").read_text().split()[0]

def _variant():
    for i, arg in enumerate(sys.argv):
        if arg == "--variant" and i + 1 < len(sys.argv):
            v = sys.argv[i + 1]
            if v not in ("hold", "delay", "bypass"):
                raise SystemExit(f"unknown --variant {v}")
            return v
    return "hold"

VARIANT = _variant()
IMAGE_SUFFIX = {"hold": "", "delay": "-delay", "bypass": "-bypass"}[VARIANT]
IMAGE = HERE / f"E5D9-kona-audio-integration{IMAGE_SUFFIX}.img"
VARIANT_DIR = HERE / "work" / "variants" / VARIANT
WORK = HERE / "work"
TOOLS = R47 / "tools"  # existing CPIO editor + offline gate (no vendored copy)
FDT = runpy.run_path(str(R / "review-r47msg-display-stagec1-20261202/tools/fdt.py"))
DTC_HOST = (Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/"
                 "kona-thinlto/external/dtc"))
DTC = DTC_HOST / "dtc"
FDTGET = DTC_HOST / "fdtget"
LLVM_NM_PINNED = (Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin/llvm-nm"))
DTBO = (R / "iommu-cma-provider-stage-a-20261129/source/dt/stock-dtbo-entry-0")
DTBO_SHA = "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6"

UPSTREAM = runpy.run_path(str(E5D0 / "pack.py"))
BUILD = UPSTREAM["BUILD"]
GATE = BUILD["GATE"]

FSTAB_SHA = "572fa7479e766b84dea58299491e268a5011990bd0f501fbd643a4e8fe5bbc94"
HELPER_SHA = "97eef80b92ed5cb61752608130f318717b1e4d894923f6f534cc18eeee045b30"

# Pinned expected import CRCs for the four v4 cross-module symbols
# (glink exports, pdr imports).  Filled from the reviewed build
# (work/Module.symvers.* + nm -u outputs); audit_modules() below proves
# the rebuilt ELFs carry exactly these CRCs.  Zero until the build lands.
PINNED_IMPORT_CRC = {
    "fx3_e5d9_audio_pd_up": 0x33a026b6,
    "fx3_e5d9_get_gen": 0x246980e9,
    "fx3_e5d9_ssr_event": 0xae131471,
    "fx3_e5d9_timed_open": 0x1f0a2fb4,
}
NEW_EXPORTS = frozenset(PINNED_IMPORT_CRC)

# Boot-header cmdline pin: SHA256 of header[64:1632] (cmdline + extra).
CMDLINE_SHA256 = "9444fd60b002bb45d43b384a6b66f218659908ab0949bbcea7cc6d13e738e8b5"
# /init first bytes pin (ELF magic at the ramdisk root).
INIT_FIRST4 = bytes.fromhex("7f454c46")
# GPR decision (DLKM binding P0): Kona ADSP audio is APR-owned
# (apr_audio_svc, domain 4).  gpr_dlkm.ko (audio-kernel ipc/Kbuild,
# compatible qcom,gpr) is in NEITHER the stock init list NOR the stock
# vendor module set, and NO Kona DT carries a qcom,gpr node — so the GPR
# driver is DROPPED from the rebuild set (no compatible is added anywhere).
# Any GPR node in a candidate tree is rejected (negative C).

# 22 additions in E5D1 modules.load relative order (§3). The 2 rebuilt
# modules come from the build tree; the other 20 are donor bytes.
REBUILT = ("qcom_glink.ko", "pdr_interface.ko")
CARRIED = ("qcom_ipcc.ko", "smp2p.ko", "qcom_aoss.ko", "qcom_smd.ko",
           "qcom_glink_smem.ko", "qcom_glink_spss.ko",
           "rproc_qcom_common.ko", "glink_probe.ko", "qrtr.ko",
           "qrtr-smd.ko", "qmi_helpers.ko", "qcom_sysmon.ko",
           "qcom_pil_info.ko", "qcom_ramdump.ko", "oplus_mdmrst.ko",
           "qcom_q6v5.ko", "qcom_q6v5_pas.ko", "frpc-adsprpc.ko",
           "qcom_apr.ko", "q6core.ko")
ADD22 = ("qcom_ipcc.ko", "smp2p.ko", "qcom_aoss.ko", "qcom_smd.ko",
         "qcom_glink.ko", "qcom_glink_smem.ko", "qcom_glink_spss.ko",
         "rproc_qcom_common.ko", "glink_probe.ko", "qrtr.ko",
         "qrtr-smd.ko", "qmi_helpers.ko", "qcom_sysmon.ko",
         "qcom_pil_info.ko", "qcom_ramdump.ko", "oplus_mdmrst.ko",
         "qcom_q6v5.ko", "qcom_q6v5_pas.ko", "pdr_interface.ko",
         "frpc-adsprpc.ko", "qcom_apr.ko", "q6core.ko")
EXCLUDED = ("msm_qmp.ko", "q6dsp-common.ko", "q6afe.ko", "q6asm.ko",
            "q6adm.ko")

HOLD_KEEP = [b"glink_hold gate=", b"listener_first", b"FX3E5D9 apr_hold",
             b"FX3E5D9 apr_allow", b"FX3E5D9 audio_pd_up",
             b"FX3E5D9 apr_resume", b"FX3E5D9 ssr_reset",
             b"FX3E5D9 first_frame_tx", b"FX3E5D9 rxd_first"]
STRIP_DROP = [b"fifo_throttle", b"rxd_throttle", b"adsprpc_throttle",
              b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
              b"FX3E5D1 intent_sel", b"FX3E5D1 intent_dsp",
              b"FX3E5D4 ", b"fx3_e5d4_", b"msleep",
              b"fx3_e5d9_register_sender", b"fx3_e5d9_defer_ms",
              b"fx3_e5d9_up_delay_ms", b"fx3_e5d9_hold_bypass"]

APR = "/soc/qcom,glink/adsp/qcom,apr_tal_rpmsg"
EDGE = "/soc/qcom,glink/adsp"
LPASS = "/soc/qcom,lpass@17300000"
CARD = "/soc/qcom,msm-audio-apr/qcom,q6core-audio/sound"
SERVICES = ((3, "q6core"), (4, "q6afe"), (7, "q6asm"), (8, "q6adm"))
FASTRPC_EDGES = ("/soc/qcom,glink/adsp/qcom,msm_fastrpc_rpmsg",
                 "/soc/qcom,glink/cdsp/qcom,msm_fastrpc_rpmsg",
                 "/soc/qcom,glink/dsps/qcom,msm_fastrpc_rpmsg")
FASTRPC_COMPUTE = "/soc/qcom,msm_fastrpc"


def mod_key(name):
    """CPIO key for a module-dir file (every .ko + modules.*)."""
    return BUILD["path_key"](name)


def root_key(name):
    """CPIO key for an image-root file (fstab, helper).  FAIL 6 fix:
    these NEVER take a module-dir prefix — both bases carry them at
    the archive root."""
    return name.encode()


def u32(value):
    return struct.pack(">I", value)


def split_footer(ramdisk):
    """Split the bootconfig footer BEFORE gunzip (v1 BadGzipFile fix)."""
    magic = b"#BOOTCONFIG\n"
    if not ramdisk.endswith(magic):
        return ramdisk, b""
    footer = len(ramdisk) - len(magic) - 8
    size, checksum = struct.unpack_from("<II", ramdisk, footer)
    if not 0 < size <= footer:
        raise ValueError("invalid bootconfig extent")
    config = ramdisk[footer - size:footer]
    if sum(config) != checksum:
        raise ValueError("bootconfig checksum mismatch")
    return ramdisk[:footer - size], ramdisk[footer - size:]


def _dtc(*args, **kwargs):
    return subprocess.run([str(DTC), *args], check=True, **kwargs)


def _fdtoverlay(*args):
    libdir = WORK / "fdt-host"
    libdir.mkdir(exist_ok=True)
    lib = libdir / "libfdt.so.1"
    lib.unlink(missing_ok=True)
    dtc_lib = DTC_HOST / "libfdt/libfdt-1.6.0.so"
    if not dtc_lib.exists():
        raise ValueError(f"DTC host lib missing: {dtc_lib}")
    lib.symlink_to(dtc_lib)
    env = dict(os.environ, LD_LIBRARY_PATH=str(libdir))
    subprocess.run([str(DTC_HOST / "fdtoverlay"), *args], env=env, check=True)


# Pinned donor-parity LPASS/PAS node body (byte-identical to the E5D1
# decompile; cross-checked against the live donor DTB at build time
# by validate_dt, property by property).  Deltas vs the E5D0 base:
# compatible pil-tz-generic -> kona-adsp-pas (PAS bind requires it);
# interrupt-names qcom,* -> donor short names (qcom_q6v5_init looks up
# wdog/fatal/ready/handover/stop-ack — the E5D0 names resolve NONE);
# qcom,smem-state-names qcom,force-stop -> stop (qcom_smem_state_get
# asks for "stop"); +reg-names/+vdd_* donor adds; -mboxes/-mbox-names/
# -qcom,signal-aop PIL leftovers (absent in donor).
DONOR_LPASS_BODY = """\t\tqcom,lpass@17300000 {
\t\t\tcompatible = "qcom,kona-adsp-pas";
\t\t\treg = <0x17300000 0x100>;
\t\t\tvdd_cx-supply = <0x90>;
\t\t\tqcom,vdd_cx-uV-uA = <0x180 0x00>;
\t\t\tvdd_mx-supply = <0x91>;
\t\t\tqcom,vdd_mx-uV-uA = <0x180 0x00>;
\t\t\tqcom,proxy-reg-names = "vdd_cx\\0vdd_mx";
\t\t\tclocks = <0x15 0x00>;
\t\t\tclock-names = "xo";
\t\t\tqcom,proxy-clock-names = "xo";
\t\t\tqcom,pas-id = <0x01>;
\t\t\tqcom,proxy-timeout-ms = <0x2710>;
\t\t\tqcom,smem-id = <0x1a7>;
\t\t\tqcom,sysmon-id = <0x01>;
\t\t\tqcom,ssctl-instance-id = <0x14>;
\t\t\tqcom,firmware-name = "adsp";
\t\t\tmemory-region = <0x92>;
\t\t\tqcom,complete-ramdump;
\t\t\tinterrupts-extended = <0x75 0x06 0x04 0x93 0x00 0x00 0x93 0x02 0x00 0x93 0x01 0x00 0x93 0x03 0x00>;
\t\t\tinterrupt-names = "wdog\\0fatal\\0handover\\0ready\\0stop-ack";
\t\t\tqcom,smem-states = <0x94 0x00>;
\t\t\tqcom,smem-state-names = "stop";
\t\t\treg-names = "vdd_cx\\0vdd_mx";
\t\t\tvdd_cx-uV-uA = <0x180 0x00>;
\t\t\tvdd_mx-uV-uA = <0x180 0x00>;
\t\t};
"""

# Pinned donor-parity APR node body (E5D1 decompile verbatim).
DONOR_APR_BODY = """\t\t\t\tqcom,apr_tal_rpmsg {
\t\t\t\t\t#size-cells = <0x00>;
\t\t\t\t\t#address-cells = <0x01>;
\t\t\t\t\tqcom,apr-domain = <0x04>;
\t\t\t\t\tcompatible = "qcom,apr-v2";
\t\t\t\t\tqcom,glink-channels = "apr_audio_svc";
\t\t\t\t\tqcom,intents = <0x200 0x14>;

\t\t\t\t\tapr-service@3 {
\t\t\t\t\t\treg = <0x03>;
\t\t\t\t\t\tcompatible = "qcom,q6core";
\t\t\t\t\t};

\t\t\t\t\tapr-service@4 {
\t\t\t\t\t\treg = <0x04>;
\t\t\t\t\t\tcompatible = "qcom,q6afe";
\t\t\t\t\t};

\t\t\t\t\tapr-service@7 {
\t\t\t\t\t\treg = <0x07>;
\t\t\t\t\t\tcompatible = "qcom,q6asm";
\t\t\t\t\t};

\t\t\t\t\tapr-service@8 {
\t\t\t\t\t\treg = <0x08>;
\t\t\t\t\t\tcompatible = "qcom,q6adm";
\t\t\t\t\t};
\t\t\t\t};
"""


def stage_dtb(work, original, donor_dtb):
    """Apply the reviewed LPASS+APR delta by DTS text surgery
    (decompile -> exact-count text edits -> recompile), validate raw
    AND stock-DTBO-merged trees, return the new DTB bytes.

    Text surgery (not fdtput) is used because the LPASS/PAS port
    DELETES three PIL properties (mboxes/mbox-names/qcom,signal-aop)
    the donor never had; the validator asserts decode-equality
    everywhere outside the allow-list (byte-identity is NOT claimed:
    a recompile moves sizes/offsets).
    """
    work.mkdir(parents=True, exist_ok=True)
    (work / "base.dtb").write_bytes(original)
    base_dts = work / "base.dts"
    new_dts = work / "e5d9.dts"
    new_dtb = work / "e5d9.dtb"
    _dtc("-q", "-I", "dtb", "-O", "dts", "-o", str(base_dts),
         str(work / "base.dtb"))
    text = base_dts.read_text()

    # Edit 1: LPASS edge label adsp -> lpass (donor parity).  The
    # native driver reads `label` into glink->name; the hold keys on
    # "lpass", so the E5D0 "adsp" label would silently disable the
    # hold.  Scoped: the replaced line must sit inside the adsp edge
    # block (qcom,glink-label = "lpass" follows it).
    old_label = '\n\t\t\t\tlabel = "adsp";\n\t\t\t\tqcom,glink-label = "lpass";'
    assert text.count(old_label) == 1, "edge label anchor not unique"
    text = text.replace(old_label,
                        '\n\t\t\t\tlabel = "lpass";\n\t\t\t\tqcom,glink-label = "lpass";')

    # Edit 2: whole LPASS/PAS node body -> donor parity.
    start = text.find("\n\t\tqcom,lpass@17300000 {\n")
    assert start != -1, "lpass node missing"
    end = text.find("\n\t\t};\n", start)
    assert end != -1, "lpass node unterminated"
    end += len("\n\t\t};\n")
    old_lpass = text[start:end]
    assert old_lpass.count("qcom,pil-tz-generic") == 1, "lpass body unexpected"
    text = text[:start] + "\n" + DONOR_LPASS_BODY + text[end:]

    # Edit 3: whole APR node body -> donor parity (domain + children).
    old_apr = ("\n\t\t\t\tqcom,apr_tal_rpmsg {\n"
               '\t\t\t\t\tqcom,glink-channels = "apr_audio_svc";\n'
               "\t\t\t\t\tqcom,intents = <0x200 0x14>;\n"
               "\t\t\t\t};\n")
    assert text.count(old_apr) == 1, "APR anchor not unique"
    text = text.replace(old_apr, "\n" + DONOR_APR_BODY)
    new_dts.write_text(text)
    _dtc("-I", "dts", "-O", "dtb", "-o", str(new_dtb), str(new_dts))
    return validate_dt(work, original, donor_dtb, new_dtb.read_bytes())


def _write_tmp(work, blob):
    tmp = work / "base.dtb"
    tmp.write_bytes(blob)
    return str(tmp)


def validate_dt(work, original, donor_dtb, new_blob):
    """Decode-level validation of the DT delta.  Raises on ANY
    discrepancy outside the allow-list.  Returns new_blob."""
    before, _ = FDT["parse"](original)
    after, _ = FDT["parse"](new_blob)
    donor, _ = FDT["parse"](donor_dtb)

    # Cross-check: pinned literal bodies must decode to the DONOR's
    # live nodes (pinned text can never drift from the donor tree).
    for path in (LPASS, APR):
        live = donor.get(path)
        assert live is not None, f"donor missing {path}"
    exp_lpass = dict(donor[LPASS])
    exp_apr = dict(donor[APR])
    assert after[LPASS] == exp_lpass, "LPASS node != donor decode"
    assert after[APR] == exp_apr, "APR node != donor decode"
    assert after[EDGE].get("label") == b"lpass\0", "edge label != lpass"
    # qcom,glink-channels lives on the APR CHILD (FAIL 2 fix): the
    # parent edge never carried it in either tree.
    assert after[APR].get("qcom,glink-channels") == b"apr_audio_svc\0", \
        "APR child channels wrong"
    assert "qcom,glink-channels" not in after[EDGE], \
        "edge must not sprout qcom,glink-channels"
    # Service children exact.
    for svc_id, name in SERVICES:
        node = f"{APR}/apr-service@{svc_id:x}"
        assert after[node] == {"compatible": f"qcom,{name}\0".encode(),
                               "reg": u32(svc_id)}, f"{node} wrong"
    # PAS/IRQ/SMEM exact values + phandle targets (FAIL 1 fix).
    pas = after[LPASS]
    assert pas.get("compatible") == b"qcom,kona-adsp-pas\0"
    assert pas.get("qcom,pas-id") == u32(1)
    assert pas.get("qcom,firmware-name") == b"adsp\0"
    assert pas.get("memory-region") == u32(0x92)
    assert pas.get("interrupt-names") == b"wdog\0fatal\0handover\0ready\0stop-ack\0", \
        "PAS IRQ names != donor short names"
    assert pas.get("qcom,smem-state-names") == b"stop\0", "stop state name wrong"
    assert u32(0x93) in pas.get("interrupts-extended", b""), \
        "PAS IRQs must reference slave-kernel phandle 0x93"
    assert pas.get("qcom,smem-states") == u32(0x94) + b"\0\0\0\0", \
        "smem stop-state extent wrong"
    for gone in ("mboxes", "mbox-names", "qcom,signal-aop"):
        assert gone not in pas, f"PIL leftover {gone} not removed"
    # Full-tree allow-list: every path outside {LPASS, EDGE, APR and
    # the 4 new children} must decode IDENTICAL to the base.
    allowed = {LPASS, EDGE, APR} | {f"{APR}/apr-service@{s:x}" for s, _ in SERVICES}
    for path, props in before.items():
        if path in allowed:
            continue
        assert path in after, f"node lost: {path}"
        assert after[path] == props, f"non-delta node changed: {path}"
    for path in after:
        if path in allowed:
            continue
        assert path in before, f"unexpected node added: {path}"
    # Allow-listed nodes: only the reviewed keys may differ.
    assert set(after[EDGE]) == set(before[EDGE]), "edge keys changed"
    assert after[EDGE]["label"] == b"lpass\0" and before[EDGE]["label"] == b"adsp\0"
    for key in after[LPASS]:
        if key not in before[LPASS]:
            assert key in ("reg-names", "vdd_cx-uV-uA", "vdd_mx-uV-uA"), \
                f"unexpected LPASS add: {key}"
    for key in before[LPASS]:
        if key not in after[LPASS]:
            assert key in ("mboxes", "mbox-names", "qcom,signal-aop"), \
                f"unexpected LPASS drop: {key}"
    # GPR absence on the raw tree (DLKM binding P0): no Kona tree carries
    # a qcom,gpr node; the GPR driver is dropped from the rebuild set.
    for path, props in after.items():
        if "gpr" in path.split("/")[-1].lower():
            raise ValueError(f"raw tree carries unexpected GPR node: {path}")
        if b"qcom,gpr\0" in props.get("compatible", b""):
            raise ValueError(f"raw tree carries qcom,gpr compatible: {path}")

    # Effective trees (stock DTBO entry-0 merged): same delta, plus
    # binding validation on the MERGED tree (raw trees never carry
    # the sound model string — asserting it raw was a v2 defect).
    if (E5D0 / "SHA256SUMS").read_text().split()[0] != BASE_SHA:
        raise ValueError("base SHA drift")
    with open(DTBO, "rb") as f:
        dtbo_blob = f.read()
    if BUILD["digest"](dtbo_blob) != DTBO_SHA:
        raise ValueError("stock DTBO entry-0 SHA mismatch")
    (work / "base.dtb").write_bytes(original)
    eff = []
    for tag, blob in (("base", original), ("e5d9", new_blob)):
        src = work / f"{tag}.dtb"
        src.write_bytes(blob)
        merged = work / f"{tag}-effective.dtb"
        _fdtoverlay("-i", str(src), "-o", str(merged), str(DTBO))
        nodes, _ = FDT["parse"](merged.read_bytes())
        eff.append(nodes)
    base_eff, new_eff = eff
    for path in base_eff:
        if path in allowed:
            continue
        assert new_eff.get(path) == base_eff[path], f"effective non-delta changed: {path}"
    assert new_eff[APR].get("qcom,glink-channels") == b"apr_audio_svc\0", \
        "effective APR child channels wrong (must read the CHILD, not the edge)"
    e = new_eff
    assert e[CARD].get("qcom,model") == b"kona-mtp-snd-card\0", \
        "effective sound model wrong"
    for token, node in (("msm-lsm-client", CARD), ("bolero_codec", CARD)):
        blob = e[node].get(
            "asoc-platform-names" if "lsm" in token else "asoc-codec-names", b"")
        assert token.encode() + b"\0" in blob, f"effective sound binding missing {token}"
    for node, key in (("/soc/qcom,lpass@17300000", "compatible"),
                      ("/soc/qcom,ipcc@408000", "compatible"),
                      ("/soc/qcom,smp2p-adsp", "compatible"),
                      (FASTRPC_COMPUTE, "compatible")):
        assert key in e.get(node, {}), f"effective binding missing {node}"
    assert e[LPASS].get("compatible") == b"qcom,kona-adsp-pas\0", \
        "effective PAS compatible wrong"
    # P1 gap (v3 asserted these raw only): explicit merged-tree PAS
    # IRQ/SMEM + APR domain/service assertions.
    assert e[LPASS].get("interrupt-names") == donor[LPASS].get("interrupt-names"), \
        "effective PAS IRQ names wrong"
    assert e[LPASS].get("qcom,smem-state-names") == b"stop\0", \
        "effective PAS stop state wrong"
    assert u32(0x93) in e[LPASS].get("interrupts-extended", b""), \
        "effective PAS IRQs must reference slave-kernel phandle 0x93"
    assert e[LPASS].get("qcom,smem-states") == u32(0x94) + b"\0\0\0\0", \
        "effective PAS smem stop-state extent wrong"
    assert e[APR].get("compatible") == b"qcom,apr-v2\0", \
        "effective APR compatible wrong"
    assert e[APR].get("qcom,apr-domain") == u32(4), \
        "effective APR domain != 4"
    for svc_id, name in SERVICES:
        enode = f"{APR}/apr-service@{svc_id:x}"
        assert enode in e, f"effective {enode} missing"
        assert e[enode] == {"compatible": f"qcom,{name}\0".encode(),
                            "reg": u32(svc_id)}, f"effective {enode} wrong"
    # GPR absence (DLKM binding P0): Kona carries no qcom,gpr node on any
    # tree; a GPR node/compatible in a candidate tree is rejected.
    for path, props in new_eff.items():
        if "gpr" in path.split("/")[-1].lower():
            raise ValueError(f"effective tree carries unexpected GPR node: {path}")
        if b"qcom,gpr\0" in props.get("compatible", b""):
            raise ValueError(f"effective tree carries qcom,gpr compatible: {path}")
    edge = e[EDGE]
    assert edge.get("qcom,glink-channels", None) is None, \
        "effective edge must not carry qcom,glink-channels"
    assert edge.get("label") == b"lpass\0", "effective edge label wrong"
    assert edge.get("mboxes") == b"\0\0\0\x89\0\0\0\x03\0\0\0\0", \
        "effective mboxes wrong"
    assert edge.get("interrupt-parent") == b"\0\0\0\x89", \
        "effective interrupt-parent != IPCC 0x89"
    assert "interrupts" in edge, "effective GLINK IRQ binding missing"
    for fnode in FASTRPC_EDGES:
        assert fnode in e, f"effective FastRPC channel missing: {fnode}"
        assert e[fnode] == donor.get(fnode), f"effective {fnode} != donor"
    assert e[FASTRPC_COMPUTE] == donor.get(FASTRPC_COMPUTE), "effective compute node != donor"
    # dsps-edge label surveyed but OUT OF SCOPE (audio path uses the
    # lpass edge only); recorded, not asserted.
    normalized = [_dtc("-s", "-q", "-I", "dtb", "-O", "dts", work / f"{t}.dtb",
                       capture_output=True).stdout.decode()
                  .splitlines(True) for t in ("base", "e5d9")]
    (HERE / "dtb-delta.diff").write_text("".join(
        difflib.unified_diff(*normalized, fromfile="E5D0", tofile="E5D9")))
    return new_blob


def _undef(path):
    import subprocess as _sp
    for nm in (str(LLVM_NM_PINNED), "llvm-nm"):
        try:
            r = _sp.run([nm, "-u", str(path)], capture_output=True, text=True)
        except FileNotFoundError:
            continue
        if r.returncode == 0:
            return {l.split()[-1] for l in r.stdout.splitlines() if l.split()}
    raise ValueError("no working llvm-nm")


def _symvers_map(path):
    """Parse a Module.symvers file: {symbol: (crc_int, module)}."""
    out = {}
    for line in Path(path).read_text().splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            crc = int(parts[0], 16)
        except ValueError:
            continue
        out[parts[1]] = (crc, parts[2])
    return out


def _vmlinux_defined(vmlinux):
    """Set of globally-defined symbols in vmlinux (builtin providers)."""
    import subprocess as _sp
    nm = str(LLVM_NM_PINNED)
    try:
        r = _sp.run([nm, str(vmlinux)], capture_output=True, text=True)
    except FileNotFoundError:
        raise ValueError("llvm-nm missing for vmlinux walk")
    if r.returncode != 0:
        raise ValueError("llvm-nm failed on vmlinux")
    defined = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] not in ("U", "w", "v"):
            defined.add(parts[2])
        elif len(parts) == 2 and len(parts[0]) == 1 and parts[0] not in ("U", "w", "v"):
            defined.add(parts[1])
    return defined


def gen_rebuilt_dep_lines(variant_dir, donor_dep, peer_symvers, vmlinux,
                          expect_extra=None):
    """Derive the modules.dep lines for the REBUILT pair FROM the rebuilt
    ELF metadata (never spliced from the donor).  For every undefined
    symbol: if the paired module exports it -> that module; elif a peer
    Module.symvers entry exports it -> that module; elif vmlinux defines
    it -> builtin (no dep); else FAIL (unresolved).  Returns
    {name: dep_line} with sorted unique deps.
    expect_extra maps module -> set of additional deps beyond the donor
    line (e.g. the rebuilt pdr gains qcom_glink.ko; the oracle run over
    the donor pair expects none)."""
    pair_map = _symvers_map(variant_dir / "Module.symvers")
    peer_map = _symvers_map(peer_symvers)
    builtin = _vmlinux_defined(vmlinux)
    lines = {}
    for name, ko in (("qcom_glink.ko", variant_dir / "qcom_glink.ko"),
                     ("pdr_interface.ko", variant_dir / "pdr_interface.ko")):
        deps = set()
        for sym in sorted(_undef(ko)):
            if sym in pair_map and Path(pair_map[sym][1]).name not in (name.replace(".ko", ""),):
                deps.add(Path(pair_map[sym][1]).name + ".ko")
            elif sym in pair_map:
                continue  # self-provided (should not happen for undef)
            elif sym in peer_map:
                deps.add(Path(peer_map[sym][1]).name + ".ko")
            elif sym in builtin:
                continue
            else:
                raise ValueError(f"{name}: undefined symbol {sym} has no provider")
        lines[name] = f"{name}:" + ("" if not deps else " " + " ".join(sorted(deps)))
    # The donor lines are the ORACLE for the non-new edges only: the
    # rebuilt lines must equal the donor line plus the proven new edge.
    expect_extra = expect_extra or {}
    for name in lines:
        donor_line = [l for l in donor_dep.splitlines()
                      if l.split(":")[0].split("/")[-1] == name]
        assert len(donor_line) == 1, f"donor dep line missing for {name}"
        donor_deps = set(donor_line[0].split(":")[1].split())
        gen_deps = set(lines[name].split(":")[1].split())
        extra = set(expect_extra.get(name, ()))
        assert gen_deps == donor_deps | extra, \
            f"{name} dep walk != donor + {extra}: {gen_deps}"
        assert donor_deps - gen_deps == set(), \
            f"{name} dep walk lost donor edges: {donor_deps - gen_deps}"
    return lines


def audit_modules(staged, donor_members, variant_dir, donor_dep_text,
                  peer_symvers, vmlinux):
    out = []
    if set(staged) != set(ADD22):
        raise ValueError("staged set != ADD22")
    for name in CARRIED:
        if staged[name] != donor_members[mod_key(name)]:
            raise ValueError(f"{name}: differs from donor (must be "
                             "byte-identical)")
    out.append("carried 20/20 audio/binding binaries byte-identical "
               "to donor: PASS")
    if b"adsprpc_throttle" in staged["frpc-adsprpc.ko"]:
        raise ValueError("frpc-adsprpc.ko carries a throttle")
    for marker in (b"FX3E5BQ init_enter", b"FX3E5BQ static_init_done",
                   b"FX3E5BV pg_tx"):
        if marker not in staged["frpc-adsprpc.ko"]:
            raise ValueError(f"FastRPC evidence marker missing: {marker!r}")
    out.append("frpc-adsprpc.ko is donor original (per-PD/error + "
               "first-transaction markers present, no throttle): PASS")
    glink = staged["qcom_glink.ko"]
    pdr_blob = staged["pdr_interface.ko"]
    for keep in HOLD_KEEP:
        if keep not in glink and keep not in pdr_blob:
            raise ValueError(f"hold marker missing: {keep!r}")
    for drop in STRIP_DROP:
        if drop in glink:
            raise ValueError(f"stripped build still contains {drop!r}")
        if drop in pdr_blob:
            # The v4 identifier names must be absent from BOTH ELFs as
            # string bytes (macros leave no trace): no exemptions.
            raise ValueError(f"stripped build still contains {drop!r} (pdr)")
    # Variant arm string: exactly one arm baked per variant.
    arm = b"FX3E5D9 arm=bypass" if VARIANT == "bypass" else b"FX3E5D9 arm=hold"
    if arm not in glink:
        raise ValueError(f"variant {VARIANT} lacks baked {arm!r}")
    other = b"FX3E5D9 arm=hold" if VARIANT == "bypass" else b"FX3E5D9 arm=bypass"
    if other in glink:
        raise ValueError(f"variant {VARIANT} leaks {other!r}")
    out.append(f"qcom_glink.ko holds only the validated-UP gate ({VARIANT} "
               "arm baked, zero throttle/spam/E5D4/msleep/params): PASS")
    # UP literals must be emitted by the PDR patch into the PDR ELF.
    if b"FX3E5D9 audio_pd_up path=" not in pdr_blob:
        raise ValueError("UP literal missing from rebuilt pdr ELF")
    out.append("pdr_interface.ko carries the FX3E5D9 audio_pd_up literal: PASS")
    # Rebuilt-pair metadata, v4: glink adds EXACTLY the four exports and
    # ZERO imports; pdr adds EXACTLY the four imports.  Proven via (a) the
    # llvm-nm -u undefined-symbol delta, (b) __versions entries carrying the
    # imported symbols' CRCs (modpost.c puts import CRCs in __versions),
    # (c) the pinned expected CRCs.  modinfo must carry NO parm/par-type
    # lines (moduleparam.h:149 emits parmtype per param; v4 has no params).
    old_g = donor_members[mod_key("qcom_glink.ko")]
    old_p = donor_members[mod_key("pdr_interface.ko")]
    for tag, blob in (("_old_g.ko", old_g), ("_new_g.ko", glink),
                      ("_old_p.ko", old_p), ("_new_p.ko", pdr_blob)):
        with open(WORK / tag, "wb") as f:
            f.write(blob)
    old_ge, old_gc = GATE["symbols"](WORK / "_old_g.ko")
    new_ge, new_gc = GATE["symbols"](WORK / "_new_g.ko")
    if set(new_ge) - set(old_ge) != set(NEW_EXPORTS):
        raise ValueError(f"glink export delta != +4 v4 exports: {set(new_ge) - set(old_ge)}")
    if set(old_ge) - set(new_ge):
        raise ValueError(f"glink lost exports: {set(old_ge) - set(new_ge)}")
    if {k: v for k, v in dict(new_gc).items() if k not in NEW_EXPORTS} != dict(old_gc):
        raise ValueError("glink export-CRC drift beyond added exports")
    old_pe, old_pc = GATE["symbols"](WORK / "_old_p.ko")
    new_pe, new_pc = GATE["symbols"](WORK / "_new_p.ko")
    if set(new_pe) != set(old_pe):
        raise ValueError("pdr exports changed")
    if {k: v for k, v in dict(new_pc).items()} != {k: v for k, v in dict(old_pc).items()}:
        raise ValueError("pdr export-CRC map changed (imports are not in this map)")
    if _undef(WORK / "_new_g.ko") - _undef(WORK / "_old_g.ko"):
        raise ValueError("rebuilt glink gained undefined symbols (new imports forbidden)")
    if _undef(WORK / "_new_p.ko") - _undef(WORK / "_old_p.ko") != set(NEW_EXPORTS):
        raise ValueError("pdr nm -u import delta != +4 v4 imports")
    old_v = dict(GATE["versions"](old_p))
    new_v = dict(GATE["versions"](pdr_blob))
    if set(new_v) - set(old_v) != set(NEW_EXPORTS):
        raise ValueError("__versions delta != +4 v4 imports")
    if any(new_v[k] != v for k, v in old_v.items()):
        raise ValueError("pdr __versions CRC drift beyond added imports")
    for sym in NEW_EXPORTS:
        if new_v[sym] != dict(new_gc)[sym]:
            raise ValueError(f"{sym}: import CRC != export CRC")
        if new_v[sym] != PINNED_IMPORT_CRC[sym]:
            raise ValueError(f"{sym}: import CRC {new_v[sym]:#x} != pinned {PINNED_IMPORT_CRC[sym]:#x}")
    out.append("rebuilt pair metadata: +4 exports/+4 imports (nm -u + "
               "__versions, CRCs match pinned), zero new glink imports, "
               "all else pinned: PASS")
    # modules.dep lines for the pair, REGENERATED from rebuilt ELF
    # metadata (provider walk), never spliced from the donor.
    dep_lines = gen_rebuilt_dep_lines(variant_dir, donor_dep_text,
                                      peer_symvers, vmlinux,
                                      {"pdr_interface.ko": {"qcom_glink.ko"}})
    out.append(f"rebuilt dep lines from ELF walk ({dep_lines['qcom_glink.ko']} ; "
               f"{dep_lines['pdr_interface.ko']}): PASS")
    # modinfo: no parm/par-type lines; vermagic pinned 5.15.197.
    import subprocess as _sp2
    for ko_path in (WORK / "_new_g.ko", WORK / "_new_p.ko"):
        mi = _sp2.run(["modinfo", str(ko_path)], capture_output=True,
                      text=True, check=True).stdout
        if "\nparm:" in "\n" + mi or "\nparmtype:" in "\n" + mi:
            raise ValueError(f"{ko_path.name}: carries parm/par-type (params dropped in v4)")
        if "vermagic:       5.15.197-" not in mi:
            raise ValueError(f"{ko_path.name}: vermagic drift")
    out.append("modinfo: no parm/par-type (FAIL 4 fix), vermagic 5.15.197: PASS")
    # Device-ID aliases: rebuilt pair must match the donor exactly.
    out_alias = {}
    for tag in ("_old_g.ko", "_new_g.ko", "_old_p.ko", "_new_p.ko"):
        mi = _sp2.run(["modinfo", "-F", "alias", str(WORK / tag)],
                      capture_output=True, text=True, check=True).stdout
        out_alias[tag] = mi
    if out_alias["_old_g.ko"] != out_alias["_new_g.ko"]:
        raise ValueError("glink alias drift")
    if out_alias["_old_p.ko"] != out_alias["_new_p.ko"]:
        raise ValueError("pdr alias drift")
    out.append("device-ID aliases identical to donor (no new bindings): PASS")
    return out, dep_lines


def load_bases():
    """Unpack base + donor; return dict of shared build inputs."""
    baseline = BUILD["checked"](BASE, BASE_SHA)
    before = BUILD["unpack"](baseline)
    base_archive, base_config = split_footer(before["ramdisk"])
    base_members = BUILD["blob_map"](base_archive)
    donor_base = BUILD["checked"](E5D1_IMG, E5D1_SHA)
    donor_archive, donor_config = split_footer(
        BUILD["unpack"](donor_base)["ramdisk"])
    if donor_config:
        raise ValueError("donor ramdisk unexpectedly carries a footer")
    donor_members = BUILD["blob_map"](donor_archive)

    base_load = base_members[mod_key("modules.load")].decode().splitlines()
    donor_load = donor_members[mod_key("modules.load")].decode().splitlines()
    if len(base_load) != 71:
        raise ValueError(f"E5D0 modules.load != 71: {len(base_load)}")
    if any(name in base_load for name in ADD22):
        raise ValueError("ADD22 collides with the base set")
    missing = [n for n in ADD22 if n not in donor_load]
    if missing:
        raise ValueError(f"ADD22 missing from donor: {missing}")
    if sorted(donor_load.index(n) for n in ADD22) != \
            [donor_load.index(n) for n in ADD22]:
        raise ValueError("ADD22 order mismatch vs donor")
    final_load = base_load + [n for n in donor_load if n in ADD22]
    if len(final_load) != 93:
        raise ValueError(f"final modules.load != 93: {len(final_load)}")
    return {"baseline": baseline, "before": before,
            "base_archive": base_archive, "base_config": base_config,
            "base_members": base_members, "donor_members": donor_members,
            "base_load": base_load, "donor_load": donor_load,
            "final_load": final_load}


E5BQ_PEER_SYMVERS = R / "review-e5bq-audio-pd-20261203/work/module-build/peer.Module.symvers"
VMLINUX = R / "review-e5aw-dmaheap-20261202/kernel/vmlinux"


def stage_inputs(ctx):
    """Read staged/rebuilt modules + helper.
    Returns (staged, helper, fstab, checks, rebuilt_dep).  The rebuilt
    pair comes from the PINNED variant tree (work/variants/<v>/); the
    dep lines for the pair are REGENERATED from the rebuilt ELFs."""
    staged = {}
    for name in CARRIED:
        staged[name] = ctx["donor_members"][mod_key(name)]
    for name in REBUILT:
        blob = (VARIANT_DIR / name).read_bytes()
        staged[name] = blob
    donor_dep_text = ctx["donor_members"][mod_key("modules.dep")].decode()
    checks, rebuilt_dep = audit_modules(
        staged, ctx["donor_members"], VARIANT_DIR, donor_dep_text,
        E5BQ_PEER_SYMVERS, VMLINUX)
    # FAIL 6 fix: fstab + helper are IMAGE-ROOT files in both bases.
    base_members = ctx["base_members"]
    assert root_key("fstab.qcom") in base_members, "fstab not at image root"
    fstab = base_members[root_key("fstab.qcom")]
    if BUILD["digest"](fstab) != FSTAB_SHA or len(fstab) != 11129:
        raise ValueError("fstab.qcom differs from 572fa747…/11129")
    checks.append("fstab.qcom at image root, byte-identical (572fa747…, 11129 B): PASS")
    assert root_key("fx3-drm-test") in base_members, "E5D0 helper not at image root"
    helper = (HERE / "work" / "fx3-drm-test").read_bytes()
    if BUILD["digest"](helper) != HELPER_SHA:
        raise ValueError("helper differs from E5D1 mechanism (c)")
    checks.append("helper fx3-drm-test at image root, byte-identical to donor (=E5C4 "
                  "mechanism c): PASS")
    return staged, helper, fstab, checks, rebuilt_dep


def check_header(image, baseline):
    if image[:8] != b"ANDROID!":
        raise ValueError("not an Android boot image")
    import struct as _st
    page = _st.unpack_from("<I", image, 36)[0]
    if page != 4096:
        raise ValueError("unexpected page size")
    if any(_st.unpack_from("<I", image, off)[0] for off in (24, 1632)):
        raise ValueError("unexpected second stage / recovery DTBO")
    if image[:4096][:8] != baseline[:8]:
        raise ValueError("header magic drift")
    # Boot-header cmdline pin (FAIL P1 fix): the full cmdline + extra
    # field must be byte-identical; any change is rejected.
    if BUILD["digest"](image[64:1632]) != CMDLINE_SHA256:
        raise ValueError("boot header cmdline/extra bytes changed (pin mismatch)")


def check_sections(image, kernel, ramdisk, dtb):
    import struct as _st
    for name, off, blob in (("kernel", 8, kernel), ("ramdisk", 16, ramdisk),
                            ("dtb", 1648, dtb)):
        if _st.unpack_from("<I", image, off)[0] != len(blob):
            raise ValueError(f"header {name} size != section size")
    page = 4096
    off = page
    for blob in (kernel, ramdisk, dtb):
        end = off + len(blob)
        nxt = (end + page - 1) // page * page
        if image[off:end] != blob:
            raise ValueError("section bytes != header-described extent")
        if any(image[end:nxt]):
            raise ValueError("nonzero section padding")
        off = nxt
    if off != len(image):
        raise ValueError("unexpected image trailer")


def check_ramdisk(cand_archive, ctx, staged, helper, fstab, final_dep=None,
                  final_alias=None):
    members = BUILD["blob_map"](cand_archive)
    base_members = ctx["base_members"]
    # Exact CPIO set: base + 22 modules; replaced files keep their keys.
    expect_keys = (set(base_members) | {mod_key(n) for n in ADD22})
    if set(members) != expect_keys:
        extra = set(members) - expect_keys
        missing = expect_keys - set(members)
        raise ValueError(f"CPIO set mismatch extra={len(extra)} missing={len(missing)}")
    load = members[mod_key("modules.load")].decode().splitlines()
    if load != ctx["final_load"]:
        raise ValueError("modules.load order/count mismatch")
    for name in CARRIED:
        if members[mod_key(name)] != ctx["donor_members"][mod_key(name)]:
            raise ValueError(f"carried {name} changed")
    for name in REBUILT:
        if members[mod_key(name)] != staged[name]:
            raise ValueError(f"rebuilt {name} != build tree")
    if members[root_key("fx3-drm-test")] != helper:
        raise ValueError("helper changed (must stay E5D1 mechanism c at root)")
    if members[root_key("fstab.qcom")] != fstab:
        raise ValueError("fstab changed")
    # /init first-bytes pin (FAIL P1 fix): ELF magic at the ramdisk root.
    init_blob = members.get(b"init")
    if init_blob is None or init_blob[:4] != INIT_FIRST4:
        raise ValueError("ramdisk /init first bytes changed (pin mismatch)")
    # modules.dep: base lines + donor lines for ADD22.  Both bases use
    # bare-name left-hand sides (e.g. `qcom_apr.ko: qcom_smd.ko`), so
    # match on basenames; the 5 excluded donor lines must be absent
    # beyond what the base already carries.
    dep = members[mod_key("modules.dep")].decode()
    dep_lhs = {l.split(":")[0].split("/")[-1] for l in dep.splitlines() if ":" in l}
    base_lhs = {l.split(":")[0].split("/")[-1]
                for l in base_members[mod_key("modules.dep")].decode().splitlines() if ":" in l}
    for x in EXCLUDED:
        if x in dep_lhs and x not in base_lhs:
            raise ValueError(f"excluded donor line present: {x}")
    for name in ADD22:
        if name not in dep_lhs:
            raise ValueError(f"modules.dep missing {name}")
    if final_dep is not None and dep != final_dep:
        raise ValueError("modules.dep != staged dep text")
    if final_alias is not None and \
            members[mod_key("modules.alias")].decode() != final_alias:
        raise ValueError("modules.alias != staged alias text")
    return members


def verify_candidate(image_bytes, ctx, staged, helper, fstab, dtb,
                     final_dep, final_alias):
    """THE candidate verifier (FAIL 6 fix): the single implementation
    used by `pack.py --verify` and by verify.sh.  Raises on ANY
    discrepancy; returns the check lines on PASS."""
    checks = []
    check_header(image_bytes, ctx["baseline"])
    sections = BUILD["unpack"](image_bytes)
    if sections["kernel"] != ctx["before"]["kernel"]:
        raise ValueError("kernel Image changed")
    checks.append("kernel Image byte-identical to E5D0: PASS")
    if sections["dtb"] != dtb:
        raise ValueError("DTB != delta-applied DTB (LPASS label+PAS port and/or APR domain/services delta missing)")
    checks.append("DTB == delta-applied DTB (LPASS+APR delta): PASS")
    cand_archive, cand_config = split_footer(sections["ramdisk"])
    if cand_config != ctx["base_config"]:
        raise ValueError("bootconfig footer changed")
    if not cand_config.startswith(b"kernel.firmware_class.path"):
        raise ValueError("bootconfig footer missing/changed")
    checks.append("bootconfig footer preserved: PASS")
    check_sections(image_bytes, sections["kernel"], sections["ramdisk"],
                   sections["dtb"])
    checks.append("header sizes + section extents + zero padding exact: PASS")
    check_ramdisk(cand_archive, ctx, staged, helper, fstab, final_dep,
                  final_alias)
    checks.append("CPIO set/order/content exact (93 modules, root "
                  "fstab+helper, dep/alias staged): PASS")
    # ELF-level: the candidate's rebuilt pair must be byte-identical to
    # the audited build tree (check_ramdisk already asserts this).  The
    # UP-literal and nm -u/__versions gates live in audit_modules,
    # which every production path (--verify, --full) runs via
    # stage_inputs before reaching here — so the literal is gated
    # without duplicating the check.
    checks.append("candidate ELF == audited build tree (UP literal + "
                  "undef/__versions covered by audit): PASS")
    return checks


def splice_lists(ctx, rebuilt_dep):
    """Staged modules.load/dep/alias texts for the 93-module set.
    Carried-module dep lines come from the donor (byte-identical modules);
    the REBUILT pair's lines are the ELF-walk-regenerated ones (never a
    spliced donor line for the rebuilt pair)."""
    load_text = "\n".join(ctx["final_load"]) + "\n"
    dep = ctx["donor_members"][mod_key("modules.dep")].decode().splitlines()
    base_dep = ctx["base_members"][mod_key("modules.dep")].decode().splitlines()
    dep_by_name = {line.split(":")[0].split("/")[-1]: line for line in dep}
    final_dep = base_dep + [dep_by_name[n] if n in CARRIED else rebuilt_dep[n]
                            for n in ADD22]
    for x in EXCLUDED:
        assert not any(l.split(":")[0].split("/")[-1] == x for l in final_dep), \
            f"excluded {x} leaked into modules.dep"
    alias = ctx["donor_members"][mod_key("modules.alias")].decode().splitlines()
    base_alias = ctx["base_members"][mod_key("modules.alias")].decode().splitlines()
    want_mods = {n.replace(".ko", "").replace("-", "_") for n in ADD22}
    extra_alias = [l for l in alias
                   if l.split()[-1].replace("-", "_") in want_mods]
    return load_text, "\n".join(final_dep) + "\n", \
        "\n".join(base_alias + extra_alias) + "\n"


def self_test():
    print("SELF-TEST: E5D9-audio v4 packer/verifier (no image needed)")
    ctx = load_bases()
    # 1. Footer-aware open of both bases (v1 BadGzipFile root cause).
    for tag, n_ko, has_footer in (("E5D0", 71, True), ("E5D1", 98, False)):
        if tag == "E5D1":
            d_arc, d_cfg = split_footer(
                BUILD["unpack"](BUILD["checked"](E5D1_IMG, E5D1_SHA))["ramdisk"])
            assert not d_cfg, "donor unexpectedly carries a footer"
            members = BUILD["blob_map"](d_arc)
        else:
            members = BUILD["blob_map"](ctx["base_archive"])
        n = sum(1 for k in members if k.decode().endswith(".ko"))
        print(f"self-test {tag}: footer={'yes' if has_footer else 'no'}, modules={n}")
        assert n == n_ko, f"{tag} module count changed"
        # FAIL 6 fix: root files at root, modules under MODDIR.
        assert root_key("fstab.qcom") in members, f"{tag}: fstab not at root"
        assert mod_key("modules.load") in members, f"{tag}: modules.load not under MODDIR"
    # 2. Closure re-derivation: 93.
    l0 = set(ctx["base_load"])
    l1 = set(ctx["donor_load"])
    assert not (set(ADD22) & l0) and set(ADD22) <= l1 and len(l0) + len(ADD22) == 93
    print("self-test closure: 71 + 22 = 93 PASS")
    # 3. DTB gaps on the bases (the v3 delta rationale, re-derived).
    donor_dtb = BUILD["unpack"](BUILD["checked"](E5D1_IMG, E5D1_SHA))["dtb"]
    for tag, dtb, n_apr, label, compat in (
            ("E5D0", ctx["before"]["dtb"], 0, b"adsp\0", b"qcom,pil-tz-generic\0"),
            ("E5D1", donor_dtb, 4, b"lpass\0", b"qcom,kona-adsp-pas\0")):
        nodes, _ = FDT["parse"](dtb)
        kids = [p for p in nodes if p.startswith(APR + "/")]
        assert len(kids) == n_apr, f"{tag} APR children changed"
        assert nodes[EDGE].get("label") == label, f"{tag} edge label changed"
        assert nodes[LPASS].get("compatible") == compat, f"{tag} PAS compatible changed"
        # GPR absence on both bases (DLKM binding P0: Kona drops GPR).
        for path, props in nodes.items():
            assert "gpr" not in path.split("/")[-1].lower(), f"{tag}: GPR node {path}"
            assert b"qcom,gpr\0" not in props.get("compatible", b""), f"{tag}: qcom,gpr compatible"
        print(f"self-test {tag} DTB: APR children={len(kids)}, edge={label!r}, PAS={compat!r}, no-GPR PASS")
    # 4. Real editor round trip on a tmp copy (FAIL 6 fix): transplant
    # a sentinel via the existing r47 editor, reopen, assert the
    # sentinel stuck and everything else is identical.
    WORK.mkdir(exist_ok=True)
    base_cpio = WORK / "selftest-base.cpio.gz"
    base_cpio.write_bytes(ctx["base_archive"])
    out_cpio = WORK / "selftest-out.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    tampered_cpio = WORK / "selftest-tampered.cpio.gz"
    tampered_cpio.unlink(missing_ok=True)
    sentinel = WORK / "selftest-sentinel"
    sentinel.write_bytes(b"e5d9-selftest-roundtrip\n")
    spec = {"add": {"e5d9-selftest": str(sentinel)},
            "add_template": BUILD["MODDIR"] + "smem.ko"}
    spec_path = WORK / "selftest-transplant.json"
    spec_path.write_text(json.dumps(spec) + "\n")
    BUILD["run_to_file"](["python3", str(TOOLS / "edit-initramfs.py"),
                           str(base_cpio), str(out_cpio), str(spec_path)],
                          HERE / "logs" / "selftest-ramdisk.log")
    back = BUILD["blob_map"](out_cpio.read_bytes())
    assert back[b"e5d9-selftest"] == b"e5d9-selftest-roundtrip\n", "editor round trip lost the sentinel"
    for k, v in ctx["base_members"].items():
        assert back.get(k) == v, f"editor round trip changed {k}"
    print("self-test editor round trip (sentinel in, all else identical): PASS")
    # 5. Real DT readback round trip: decompile, apply
    # the v4 delta, recompile, reopen, validate targeted delta +
    # decode-equality + effective bindings.
    st_work = WORK / "selftest-dt"
    if st_work.exists():
        import shutil as _sh
        _sh.rmtree(st_work)
    st_work.mkdir(parents=True)
    (st_work / "base.dtb").write_bytes(ctx["before"]["dtb"])
    new_dtb = stage_dtb(st_work, ctx["before"]["dtb"], donor_dtb)
    assert FDT["parse"](new_dtb)[0][APR].get("qcom,glink-channels") == b"apr_audio_svc\0"
    print("self-test DT readback round trip (delta + decode-equality + effective): PASS")
    # 6. Positive control + deliberately-broken-candidate NEGATIVE
    # tests (FAIL 6 fix): the verifier must ACCEPT a well-formed
    # 93-module candidate and REJECT broken ones, proving it is not
    # a rubber stamp.  The 93-module ramdisk is assembled with the
    # real editor path (donor bytes stand in for the build tree,
    # which does not exist in spec mode).
    import struct as _st
    def _pack(kernel, ramdisk, dtb):
        header = bytearray(ctx["baseline"][:4096])
        _st.pack_into("<I", header, 8, len(kernel))
        _st.pack_into("<I", header, 16, len(ramdisk))
        _st.pack_into("<I", header, 1648, len(dtb))
        def _pad(d):
            return d + bytes(-len(d) % 4096)
        return bytes(header) + b"".join(_pad(x) for x in (kernel, ramdisk, dtb))
    staged_probe = {n: ctx["donor_members"][mod_key(n)] for n in CARRIED}
    staged_probe.update({n: ctx["donor_members"][mod_key(n)] for n in REBUILT})
    helper_probe = ctx["base_members"][root_key("fx3-drm-test")]
    fstab_probe = ctx["base_members"][root_key("fstab.qcom")]
    # Dep-walk oracle (FAIL P0 fix): derive the DONOR pair's dep lines from
    # ELF metadata alone (synthesized symvers from the donor export maps)
    # and require byte-equality with the donor modules.dep lines.  This
    # proves the walk derives rather than asserts; the production walk
    # runs on the rebuilt pair and must equal donor + qcom_glink.ko.
    oracle_dir = WORK / "selftest-oracle"
    oracle_dir.mkdir(exist_ok=True)
    symvers_lines = []
    for oname, omod in (("qcom_glink.ko", "qcom_glink"),
                        ("pdr_interface.ko", "pdr_interface")):
        ex, crc = GATE["symbols"](E5D1 / "modules" / oname)
        for sym in sorted(ex):
            symvers_lines.append(f"0x{crc[sym]:08x}\t{sym}\t{omod}\tEXPORT_SYMBOL")
        (oracle_dir / oname).write_bytes(
            (E5D1 / "modules" / oname).read_bytes())
    (oracle_dir / "Module.symvers").write_text("\n".join(symvers_lines) + "\n")
    donor_dep_oracle = ctx["donor_members"][mod_key("modules.dep")].decode()
    oracle_lines = gen_rebuilt_dep_lines(oracle_dir, donor_dep_oracle,
                                         E5BQ_PEER_SYMVERS, VMLINUX)
    for oname in ("qcom_glink.ko", "pdr_interface.ko"):
        want = [l for l in donor_dep_oracle.splitlines()
                if l.split(":")[0].split("/")[-1] == oname][0]
        assert oracle_lines[oname] == want, \
            f"dep-walk oracle drift for {oname}: {oracle_lines[oname]!r} != {want!r}"
    print("self-test dep-walk oracle (donor lines derived from ELF, not spliced): PASS")
    load_text, dep_text, alias_text = splice_lists(ctx, oracle_lines)
    donor_dir = WORK / "selftest-donor"
    donor_dir.mkdir(exist_ok=True)
    add_map = {}
    for n in ADD22:
        fp = donor_dir / n
        fp.write_bytes(ctx["donor_members"][mod_key(n)])
        add_map[BUILD["MODDIR"] + n] = str(fp)
    for tag, fname, content in (("load", "selftest-93-load", load_text),
                                ("dep", "selftest-93-dep", dep_text),
                                ("alias", "selftest-93-alias", alias_text)):
        (WORK / fname).write_text(content)
    spec93 = {"add": add_map,
              "replace": {BUILD["MODDIR"] + "modules.load": str(WORK / "selftest-93-load"),
                          BUILD["MODDIR"] + "modules.dep": str(WORK / "selftest-93-dep"),
                          BUILD["MODDIR"] + "modules.alias": str(WORK / "selftest-93-alias"),
                          "fx3-drm-test": str(WORK / "selftest-93-helper")},
              "add_template": BUILD["MODDIR"] + "smem.ko"}
    (WORK / "selftest-93-helper").write_bytes(helper_probe)
    cpio93 = WORK / "selftest-93.cpio.gz"
    cpio93.unlink(missing_ok=True)
    spec93_path = WORK / "selftest-transplant93.json"
    spec93_path.write_text(json.dumps(spec93) + "\n")
    BUILD["run_to_file"](["python3", str(TOOLS / "edit-initramfs.py"),
                           str(base_cpio), str(cpio93), str(spec93_path)],
                          HERE / "logs" / "selftest-ramdisk93.log")
    good_img = _pack(ctx["before"]["kernel"],
                     cpio93.read_bytes() + ctx["base_config"], new_dtb)
    dep_probe = dep_text
    alias_probe = alias_text
    checks0 = verify_candidate(good_img, ctx, staged_probe, helper_probe,
                               fstab_probe, new_dtb, dep_probe, alias_probe)
    assert any("93 modules" in c for c in checks0), "positive control missed the 93-module check"
    print("self-test positive control (well-formed 93-module candidate) accepted: PASS")
    broken_dtb_img = _pack(ctx["before"]["kernel"],
                           ctx["base_archive"] + ctx["base_config"], ctx["before"]["dtb"])
    try:
        verify_candidate(broken_dtb_img, ctx, staged_probe, helper_probe,
                         fstab_probe, new_dtb, dep_probe, alias_probe)
    except ValueError as e:
        print(f"self-test negative A (undeltad DTB) rejected: {e} PASS")
    else:
        raise SystemExit("NEGATIVE TEST A FAILED: undelta'd DTB accepted")
    # Negative B: a 92-entry modules.load (one entry dropped) must be
    # rejected even though the CPIO set and DTB are fine.  Built with
    # the real editor path from the 93-module archive, not bit-twiddling.
    fake_load = WORK / "selftest-fakeload"
    fake_load.write_bytes(("\n".join(ctx["final_load"][:-1]) + "\n").encode())
    spec2 = {"replace": {BUILD["MODDIR"] + "modules.load": str(fake_load)},
             "add_template": BUILD["MODDIR"] + "smem.ko"}
    spec2_path = WORK / "selftest-transplant2.json"
    spec2_path.write_text(json.dumps(spec2) + "\n")
    BUILD["run_to_file"](["python3", str(TOOLS / "edit-initramfs.py"),
                           str(cpio93), str(tampered_cpio), str(spec2_path)],
                          HERE / "logs" / "selftest-ramdisk2.log")
    bad_img2 = _pack(ctx["before"]["kernel"],
                     tampered_cpio.read_bytes() + ctx["base_config"], new_dtb)
    try:
        verify_candidate(bad_img2, ctx, staged_probe, helper_probe,
                         fstab_probe, new_dtb, dep_probe, alias_probe)
    except ValueError as e:
        print(f"self-test negative B (92-entry modules.load) rejected: {e} PASS")
    else:
        raise SystemExit("NEGATIVE TEST B FAILED: short modules.load accepted")
    # Negative C: a GPR channel node WITHOUT the qcom,gpr compatible is
    # rejected (DLKM binding P0: Kona drops GPR; any GPR node fails the
    # tree, with or without a compatible).
    gpr_dts = (st_work / "e5d9.dts").read_text()
    gpr_anchor = "\t\t\t\tqcom,msm_fastrpc_rpmsg {"
    assert gpr_dts.count(gpr_anchor) >= 1, "fastrpc anchor missing for negative C"
    gpr_bad = gpr_dts.replace(
        gpr_anchor,
        "\t\t\t\tqcom,gpr_tal_rpmsg {\n"
        "\t\t\t\t\tqcom,glink-channels = \"gpr_audio_svc\";\n"
        "\t\t\t\t};\n" + gpr_anchor, 1)
    (st_work / "gpr_bad.dts").write_text(gpr_bad)
    _dtc("-I", "dts", "-O", "dtb", "-o", str(st_work / "gpr_bad.dtb"),
         str(st_work / "gpr_bad.dts"))
    gpr_dtb = (st_work / "gpr_bad.dtb").read_bytes()
    try:
        validate_dt(st_work / "gpr_validate", ctx["before"]["dtb"],
                    donor_dtb, gpr_dtb)
    except (ValueError, AssertionError) as e:
        print(f"self-test negative C (GPR node without compatible) rejected: {e} PASS")
    else:
        raise SystemExit("NEGATIVE TEST C FAILED: GPR-without-compatible accepted")
    # Negative D: changed boot-header cmdline byte / changed /init first
    # byte are rejected (P1 pins).
    bad_header = bytearray(ctx["baseline"][:4096])
    bad_header[100] ^= 0x01
    bad_img_d1 = bytes(bad_header) + _pack(
        ctx["before"]["kernel"],
        cpio93.read_bytes() + ctx["base_config"], new_dtb)[4096:]
    try:
        verify_candidate(bad_img_d1, ctx, staged_probe, helper_probe,
                         fstab_probe, new_dtb, dep_probe, alias_probe)
    except ValueError as e:
        print(f"self-test negative D1 (changed cmdline byte) rejected: {e} PASS")
    else:
        raise SystemExit("NEGATIVE TEST D1 FAILED: changed cmdline accepted")
    # Negative D2: changed /init first byte (ELF magic) is rejected.
    bad_init = WORK / "selftest-bad-init"
    bad_init.write_bytes(b"\x00" + ctx["base_members"][b"init"][1:64])
    spec_d2 = {"replace": {"init": str(bad_init)},
               "add_template": BUILD["MODDIR"] + "smem.ko"}
    spec_d2_path = WORK / "selftest-transplant-d2.json"
    spec_d2_path.write_text(json.dumps(spec_d2) + "\n")
    tampered_d2 = WORK / "selftest-tampered-d2.cpio.gz"
    tampered_d2.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(TOOLS / "edit-initramfs.py"),
                           str(cpio93), str(tampered_d2), str(spec_d2_path)],
                          HERE / "logs" / "selftest-ramdisk-d2.log")
    bad_img_d2 = _pack(ctx["before"]["kernel"],
                       tampered_d2.read_bytes() + ctx["base_config"], new_dtb)
    try:
        verify_candidate(bad_img_d2, ctx, staged_probe, helper_probe,
                         fstab_probe, new_dtb, dep_probe, alias_probe)
    except ValueError as e:
        print(f"self-test negative D2 (changed /init byte) rejected: {e} PASS")
    else:
        raise SystemExit("NEGATIVE TEST D2 FAILED: changed /init accepted")
    print("SELF-TEST PASS")


def _write_sha_entry():
    """The packer WRITES the image SHA entry into SHA256SUMS (FAIL P1 fix):
    the entry for IMAGE.name is replaced (or appended); all other lines are
    preserved byte-for-byte."""
    digest = BUILD["digest"](IMAGE.read_bytes())
    sums_path = HERE / "SHA256SUMS"
    kept = [l for l in sums_path.read_text().splitlines()
            if l.split()[-1] != IMAGE.name]
    kept.append(f"{digest}  {IMAGE.name}")
    sums_path.write_text("\n".join(kept) + "\n")
    return digest


def main():
    if "--self-test" in sys.argv:
        self_test()
        return
    ctx = load_bases()
    WORK.mkdir(exist_ok=True)
    (HERE / "logs").mkdir(exist_ok=True)
    donor_dtb = BUILD["unpack"](BUILD["checked"](E5D1_IMG, E5D1_SHA))["dtb"]
    if "--verify" in sys.argv:
        # The candidate SHA is compared against the IMAGE entry of
        # SHA256SUMS (never the first line), and a missing image is a
        # SKIP (exit 2), not a failure.  Standalone verify enforces
        # IDENTICAL dep/alias/payload checks as pack: dep/alias texts are
        # RECOMPUTED from the ELF walk (no WORK-file shortcut, no skip).
        if not IMAGE.exists():
            print("VERIFY SKIP: no candidate image built yet (spec mode)")
            raise SystemExit(2)
        sums = (HERE / "SHA256SUMS").read_text().splitlines()
        want = [l.split()[0] for l in sums if l.split()[-1] == IMAGE.name]
        if not want:
            print(f"VERIFY FAIL: no {IMAGE.name} entry in SHA256SUMS")
            raise SystemExit(1)
        candidate = IMAGE.read_bytes()
        if BUILD["digest"](candidate) != want[0]:
            print("VERIFY FAIL: candidate hash != SHA256SUMS image entry")
            raise SystemExit(1)
        if not (VARIANT_DIR / "qcom_glink.ko").exists():
            print(f"VERIFY FAIL: variant build tree missing ({VARIANT_DIR})")
            raise SystemExit(1)
        staged, helper, fstab, _, rebuilt_dep = stage_inputs(ctx)
        dtb = stage_dtb(WORK / "verify-dt", ctx["before"]["dtb"], donor_dtb)
        load_text, final_dep_text, final_alias_text = splice_lists(
            ctx, rebuilt_dep)
        try:
            checks = verify_candidate(candidate, ctx, staged, helper,
                                      fstab, dtb, final_dep_text,
                                      final_alias_text)
        except ValueError as e:
            print(f"VERIFY FAIL: {e}")
            raise SystemExit(1)
        print("\n".join(checks))
        print(f"VERIFY PASS (variant {VARIANT}): candidate reopens cleanly, "
              "93 modules, payload/order/ABI/metadata/effective-DT/helper "
              "all match; dep/alias recomputed, nothing skipped")
        return

    # --full pack.
    if not (VARIANT_DIR / "qcom_glink.ko").exists() or \
            not (VARIANT_DIR / "pdr_interface.ko").exists():
        print(f"PACK REFUSED: run build.sh --full first (no {VARIANT} variant modules). "
              "Spec mode stops here; no image, no phone.")
        raise SystemExit(3)
    staged, helper, fstab, checks, rebuilt_dep = stage_inputs(ctx)
    dtb = stage_dtb(WORK / "dt", ctx["before"]["dtb"], donor_dtb)
    checks.append("DTB LPASS+APR delta + effective stock-DTBO-merged "
                  "bindings (PAS/mailbox/IRQ/SMEM/APR-child/domain/services/"
                  "FastRPC/sound, GPR absent) PASS raw and merged")

    # Stage the carried binaries from the donor (rebuilt pair comes from
    # the variant tree via stage_inputs, above).
    (HERE / "staged-audio").mkdir(exist_ok=True)
    for name in CARRIED:
        (HERE / "staged-audio" / name).write_bytes(
            ctx["donor_members"][mod_key(name)])
    for name in REBUILT:
        (HERE / "staged-audio" / name).write_bytes(staged[name])
    spec = {
        "add": {BUILD["MODDIR"] + name: str(HERE / "staged-audio" / name)
                for name in ADD22},
        "replace": {BUILD["MODDIR"] + "modules.load": str(WORK / "modules.load"),
                    BUILD["MODDIR"] + "modules.dep": str(WORK / "modules.dep"),
                    BUILD["MODDIR"] + "modules.alias": str(WORK / "modules.alias"),
                    "fx3-drm-test": str(HERE / "work" / "fx3-drm-test")},
        "add_template": BUILD["MODDIR"] + "smem.ko",
    }
    load_text, final_dep_text, final_alias_text = splice_lists(ctx, rebuilt_dep)
    (WORK / "modules.load").write_text(load_text)
    (WORK / "modules.dep").write_text(final_dep_text)
    (WORK / "modules.alias").write_text(final_alias_text)
    spec_path = WORK / "transplant.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")

    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(ctx["base_archive"])
    out_cpio = WORK / "e5d9.cpio.gz"
    out_cpio.unlink(missing_ok=True)
    ramdisk = WORK / "e5d9-initrd.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](["python3", str(TOOLS / "edit-initramfs.py"),
                           str(base_cpio), str(out_cpio), str(spec_path)],
                          HERE / "logs" / "ramdisk.log")

    compressed = out_cpio.read_bytes()
    compressed += bytes(-len(compressed) % 4)
    out_cpio.write_bytes(compressed)
    # Naked ramdisk (pre-bootconfig footer) for the offline ABI gate,
    # which expects the gzipped CPIO, not the full boot image.
    gate_cpio = WORK / "e5d9-naked.cpio.gz"
    gate_cpio.write_bytes(out_cpio.read_bytes())

    ramdisk.write_bytes(out_cpio.read_bytes())
    subprocess.run([str(E5D0 / "work" / "bootconfig"), "-a",
                    str(E5D0 / "gpu-firmware.bootconfig"), str(ramdisk)],
                   check=True)
    packed_sections = {"kernel": ctx["before"]["kernel"],
                       "ramdisk": ramdisk.read_bytes(),
                       "dtb": dtb}

    def pad(data):
        return data + bytes(-len(data) % 4096)

    baseline = ctx["baseline"]
    header = bytearray(baseline[:4096])
    struct.pack_into("<I", header, 8, len(packed_sections["kernel"]))
    struct.pack_into("<I", header, 16, len(packed_sections["ramdisk"]))
    struct.pack_into("<I", header, 1648, len(packed_sections["dtb"]))
    # FAIL 6 fix: the image is emitted at HERE (not work/).
    IMAGE.write_bytes(bytes(header) + b"".join(
        pad(packed_sections[name]) for name in ("kernel", "ramdisk",
                                                "dtb")))

    # FAIL P1 fix: the packer WRITES the image SHA entry itself.
    digest = _write_sha_entry()

    # Reopen gate through the ONE verifier (no second implementation).
    final_dep_text = (WORK / "modules.dep").read_text()
    final_alias_read = (WORK / "modules.alias").read_text()
    gate_checks = verify_candidate(IMAGE.read_bytes(), ctx, staged,
                                   helper, fstab, dtb, final_dep_text,
                                   final_alias_read)

    kdir = R / "review-e5aw-dmaheap-20261202/kernel"
    BUILD["run_to_file"](["python3", str(TOOLS / "offline-gate.py"),
                           str(kdir / "vmlinux"),
                           str(kdir / "modules.builtin"), gate_cpio],
                          HERE / "logs" / "offline-gate.log")
    (HERE / "payload-readback.txt").write_text(
        f"E5D9-audio v4 readback ({VARIANT}, {digest})\n" + "\n".join(checks + gate_checks) + "\n")
    print("\n".join(checks + gate_checks))


if __name__ == "__main__":
    main()
