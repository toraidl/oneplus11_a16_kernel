#!/usr/bin/env python3
"""Pack E5D6-audio v2: transplant the 22-module audio closure onto the
E5D0 full-boot base, apply the minimal reviewed APR DT delta, and emit
a candidate that reopens cleanly or fails loudly.

Base: E5D0-kona-kgsl-full (71 modules, full-boot lineage).
Donor: E5D1-kona-audio-fifo (98 modules, audio lineage).
Result: 93 modules (71 E5D0 order + 22 E5D1 relative order), DT delta
applied, bootconfig footer preserved. No phone/boot/flash/commit ops.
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
IMAGE = HERE / "E5D6-kona-audio-integration.img"
WORK = HERE / "work"
TOOLS = R47 / "tools"  # existing CPIO editor + offline gate (no vendored copy)
FDT = runpy.run_path(str(R / "review-r47msg-display-stagec1-20261202/tools/fdt.py"))
DTC_HOST = (Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/"
                 "kona-thinlto/external/dtc"))
DTBO = (R / "iommu-cma-provider-stage-a-20261129/source/dt/stock-dtbo-entry-0")
DTBO_SHA = "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6"

UPSTREAM = runpy.run_path(str(E5D0 / "pack.py"))
BUILD = UPSTREAM["BUILD"]
GATE = BUILD["GATE"]

FSTAB_SHA = "572fa7479e766b84dea58299491e268a5011990bd0f501fbd643a4e8fe5bbc94"
HELPER_SHA = "97eef80b92ed5cb61752608130f318717b1e4d894923f6f534cc18eeee045b30"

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

HOLD_KEEP = [b"glink_hold gate=", b"listener_first", b"FX3E5D6 apr_hold",
             b"FX3E5D6 apr_allow", b"FX3E5D6 audio_pd_up"]
STRIP_DROP = [b"fifo_throttle", b"rxd_throttle", b"adsprpc_throttle",
              b"FX3E5D1 fifo_tx", b"FX3E5D1 rx_done_raw",
              b"FX3E5D1 intent_sel", b"FX3E5D1 intent_dsp",
              b"FX3E5D4 ", b"fx3_e5d4_"]

APR = "/soc/qcom,glink/adsp/qcom,apr_tal_rpmsg"
CARD = "/soc/qcom,msm-audio-apr/qcom,q6core-audio/sound"
SERVICES = ((3, "q6core"), (4, "q6afe"), (7, "q6asm"), (8, "q6adm"))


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


def stage_dtb(work, original):
    """Apply the minimal reviewed APR delta (E5BH precedent), validate
    raw AND stock-DTBO-merged trees, return the new DTB."""
    libdir = work / "fdt-host"
    libdir.mkdir(exist_ok=True)
    lib = libdir / "libfdt.so.1"
    lib.unlink(missing_ok=True)
    dtc_lib = DTC_HOST / "libfdt/libfdt-1.6.0.so"
    if not dtc_lib.exists():
        raise ValueError(f"DTC host lib missing: {dtc_lib}")
    lib.symlink_to(dtc_lib)
    env = dict(os.environ, LD_LIBRARY_PATH=str(libdir))

    def run(tool, *args):
        subprocess.run([DTC_HOST / tool, *args], env=env, check=True)

    old = work / "base.dtb"
    new = work / "e5d6.dtb"
    old.write_bytes(original)
    new.write_bytes(original)
    for typ, name, value in (("s", "compatible", "qcom,apr-v2"),
                             ("x", "qcom,apr-domain", "4"),
                             ("x", "#address-cells", "1"),
                             ("x", "#size-cells", "0")):
        run("fdtput", "-t", typ, new, APR, name, value)
    for svc_id, name in SERVICES:
        node = f"{APR}/apr-service@{svc_id:x}"
        run("fdtput", "-c", new, node)
        run("fdtput", "-t", "s", new, node, "compatible",
            f"qcom,{name}")
        run("fdtput", "-t", "x", new, node, "reg", f"{svc_id:x}")

    def check_delta(before, after):
        if before[APR].get("qcom,glink-channels") != b"apr_audio_svc\0":
            raise ValueError("APR glink-channels changed by delta")
        expected = {path: dict(props) for path, props in before.items()}
        expected[APR].update({
            "compatible": b"qcom,apr-v2\0",
            "qcom,apr-domain": u32(4),
            "#address-cells": u32(1),
            "#size-cells": u32(0),
        })
        for svc, name in SERVICES:
            path = f"{APR}/apr-service@{svc:x}"
            if path in before:
                raise ValueError(f"{path} already present pre-delta")
            expected[path] = {"compatible": f"qcom,{name}\0".encode(),
                              "reg": u32(svc)}
        if expected != after:
            extra = set(after) - set(expected)
            missing = set(expected) - set(after)
            changed = [p for p in expected if p in after
                       and expected[p] != after[p]]
            raise ValueError(f"unexpected DTB delta extra={extra} "
                             f"missing={missing} changed={changed}")

    before_nodes, _ = FDT["parse"](old.read_bytes())
    after_nodes, _ = FDT["parse"](new.read_bytes())
    check_delta(before_nodes, after_nodes)

    if (E5D0 / "SHA256SUMS").read_text().split()[0] != BASE_SHA:
        raise ValueError("base SHA drift")
    with open(DTBO, "rb") as f:
        dtbo_blob = f.read()
    if BUILD["digest"](dtbo_blob) != DTBO_SHA:
        raise ValueError("stock DTBO entry-0 SHA mismatch")
    effective = []
    for path in (old, new):
        merged = work / (path.stem + "-effective.dtb")
        run("fdtoverlay", "-i", path, "-o", merged, DTBO)
        nodes, _ = FDT["parse"](merged.read_bytes())
        effective.append(nodes)
    check_delta(*effective)
    # Effective-tree bindings (both raw trees advertise the card string;
    # the string alone is insufficient — check the full binding set).
    eff = effective[1]
    if eff[CARD].get("qcom,model") != b"kona-mtp-snd-card\0":
        raise ValueError("effective sound card model mismatch")
    for token, node in (("msm-lsm-client", CARD), ("bolero_codec", CARD)):
        blob = eff[node].get(
            "asoc-platform-names" if "lsm" in token else "asoc-codec-names",
            b"")
        if token.encode() + b"\0" not in blob:
            raise ValueError(f"effective sound binding missing {token}")
    for node, key in (("/soc/qcom,lpass@17300000", "compatible"),
                      ("/soc/qcom,ipcc@408000", "compatible"),
                      ("/soc/qcom,smp2p-adsp", "compatible"),
                      ("/soc/qcom,msm_fastrpc", "compatible")):
        if key not in eff.get(node, {}):
            raise ValueError(f"effective binding missing {node}")
    edge = eff["/soc/qcom,glink/adsp"]
    if edge.get("qcom,glink-channels") != b"apr_audio_svc\0":
        raise ValueError("effective GLINK lpass edge channels mismatch")
    if "mboxes" not in edge or "interrupt-parent" not in edge:
        raise ValueError("effective GLINK mailbox/IRQ binding missing")
    normalized = [BUILD["dtc"]("-s", "-q", "-I", "dtb", "-O", "dts", path,
                               capture_output=True).stdout.decode()
                  .splitlines(True) for path in (old, new)]
    (HERE / "dtb-delta.diff").write_text("".join(
        difflib.unified_diff(*normalized, fromfile="E5D0",
                             tofile="E5D6")))
    return new


def audit_modules(staged, donor_members):
    out = []
    if set(staged) != set(ADD22):
        raise ValueError("staged set != ADD22")
    for name in CARRIED:
        if staged[name] != donor_members[BUILD["path_key"](name)]:
            raise ValueError(f"{name}: differs from donor (must be "
                             "byte-identical)")
    out.append(f"carried 20/20 audio/binding binaries byte-identical "
               f"to donor: PASS")
    if b"adsprpc_throttle" in staged["frpc-adsprpc.ko"]:
        raise ValueError("frpc-adsprpc.ko carries a throttle")
    for marker in (b"FX3E5BQ init_enter", b"FX3E5BQ static_init_done",
                   b"FX3E5BV pg_tx"):
        if marker not in staged["frpc-adsprpc.ko"]:
            raise ValueError(f"FastRPC evidence marker missing: {marker!r}")
    out.append("frpc-adsprpc.ko is donor original (per-PD/error + "
               "first-transaction markers present, no throttle): PASS")
    glink = staged["qcom_glink.ko"]
    for keep in HOLD_KEEP:
        if keep not in glink:
            raise ValueError(f"hold marker missing: {keep!r}")
    for drop in STRIP_DROP:
        if drop in glink:
            raise ValueError(f"stripped build still contains {drop!r}")
    out.append("qcom_glink.ko holds only the validated-UP gate "
               "(hold markers present, zero throttle/spam/E5D4): PASS")
    # Rebuilt-pair metadata: exactly one added export/import pair.
    old_g = donor_members[BUILD["path_key"]("qcom_glink.ko")]
    old_p = donor_members[BUILD["path_key"]("pdr_interface.ko")]
    with open(WORK / "_old_g.ko", "wb") as f:
        f.write(old_g)
    with open(WORK / "_new_g.ko", "wb") as f:
        f.write(glink)
    with open(WORK / "_old_p.ko", "wb") as f:
        f.write(old_p)
    with open(WORK / "_new_p.ko", "wb") as f:
        f.write(staged["pdr_interface.ko"])
    old_ge, old_gc = GATE["symbols"](WORK / "_old_g.ko")
    new_ge, new_gc = GATE["symbols"](WORK / "_new_g.ko")
    if new_ge - old_ge != {"fx3_e5d6_audio_pd_up"}:
        raise ValueError(f"glink export delta != +audio_pd_up: "
                         f"{new_ge - old_ge}")
    if old_ge - new_ge:
        raise ValueError(f"glink lost exports: {old_ge - new_ge}")
    if dict(new_gc) != {**dict(old_gc),
                        "fx3_e5d6_audio_pd_up":
                        dict(new_gc)["fx3_e5d6_audio_pd_up"]}:
        raise ValueError("glink CRC delta beyond the added export")
    old_pe, old_pc = GATE["symbols"](WORK / "_old_p.ko")
    new_pe, new_pc = GATE["symbols"](WORK / "_new_p.ko")
    if new_pe != old_pe:
        raise ValueError("pdr exports changed")
    if set(dict(new_pc)) - set(dict(old_pc)) != {"fx3_e5d6_audio_pd_up"}:
        raise ValueError("pdr import delta != +audio_pd_up")
    out.append("rebuilt pair metadata: exactly +1 export/+1 import, "
               "all other exports/imports/CRCs unchanged: PASS")
    return out


def main():
    verify = "--verify" in sys.argv
    WORK.mkdir(exist_ok=True)
    (HERE / "logs").mkdir(exist_ok=True)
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

    base_load = base_members[BUILD["path_key"]("modules.load")].decode() \
        .splitlines()
    donor_load = donor_members[BUILD["path_key"]("modules.load")].decode() \
        .splitlines()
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

    key = BUILD["path_key"]
    staged = {}
    for name in CARRIED:
        staged[name] = donor_members[key(name)]
    for name in REBUILT:
        blob = (HERE / "modules" / name).read_bytes()
        staged[name] = blob

    checks = audit_modules(staged, donor_members)

    fstab = base_members[key("fstab.qcom")]
    if GATE["digest"](fstab) != FSTAB_SHA or len(fstab) != 11129:
        raise ValueError("fstab.qcom differs from 572fa747…/11129")
    checks.append("fstab.qcom byte-identical (572fa747…, 11129 B): PASS")
    helper = (HERE / "work" / "fx3-drm-test").read_bytes()
    if GATE["digest"](helper) != HELPER_SHA:
        raise ValueError("helper differs from E5D1 mechanism (c)")
    checks.append("helper fx3-drm-test byte-identical to donor (=E5C4 "
                  "mechanism c): PASS")

    dtb = stage_dtb(WORK, before["dtb"])
    checks.append("DTB APR delta minimal + effective stock-DTBO-merged "
                  "bindings (PAS/mailbox/IRQ/GLINK/FastRPC/APR/sound) "
                  "PASS raw and merged")

    if verify:
        if not IMAGE.exists():
            print("VERIFY FAIL: no candidate image built yet")
            raise SystemExit(1)
        candidate = IMAGE.read_bytes()
        if BUILD["digest"](candidate) != \
                (HERE / "SHA256SUMS").read_text().split()[0]:
            print("VERIFY FAIL: candidate hash != SHA256SUMS head")
            raise SystemExit(1)
        readback = BUILD["unpack"](candidate)
        cand_archive, cand_config = split_footer(readback["ramdisk"])
        if not cand_config.startswith(b"kernel.firmware_class.path"):
            print("VERIFY FAIL: bootconfig footer missing/changed")
            raise SystemExit(1)
        if readback["kernel"] != before["kernel"]:
            print("VERIFY FAIL: kernel Image changed")
            raise SystemExit(1)
        if readback["dtb"] != dtb.read_bytes():
            print("VERIFY FAIL: DTB != delta-applied DTB")
            raise SystemExit(1)
        members = BUILD["blob_map"](cand_archive)
        load = members[key("modules.load")].decode().splitlines()
        if load != final_load:
            print("VERIFY FAIL: modules.load order/count mismatch")
            raise SystemExit(1)
        if set(members) != set(base_members) | {key(n) for n in ADD22} | \
                {key("fx3-drm-test")}:
            extra = set(members) - set(base_members) - \
                {key(n) for n in ADD22} - {key("fx3-drm-test")}
            print(f"VERIFY FAIL: unexpected CPIO delta: {extra}")
            raise SystemExit(1)
        for name in CARRIED:
            if members[key(name)] != donor_members[key(name)]:
                print(f"VERIFY FAIL: carried {name} changed")
                raise SystemExit(1)
        for name in REBUILT:
            if members[key(name)] != staged[name]:
                print(f"VERIFY FAIL: rebuilt {name} != build tree")
                raise SystemExit(1)
        if members[key("fx3-drm-test")] != helper:
            print("VERIFY FAIL: helper changed")
            raise SystemExit(1)
        if members[key("fstab.qcom")] != fstab:
            print("VERIFY FAIL: fstab changed")
            raise SystemExit(1)
        print("\n".join(checks))
        print("VERIFY PASS: candidate reopens cleanly, 93 modules, "
              "payload/order/ABI/metadata/effective-DT/helper all match")
        return

    spec = {
        "add": {BUILD["MODDIR"] + name: str(HERE / "modules" / name)
                if name in REBUILT else
                str(HERE / "staged-audio" / name) for name in ADD22},
        "replace": {BUILD["MODDIR"] + "modules.load": str(WORK / "modules.load"),
                    BUILD["MODDIR"] + "modules.dep": str(WORK / "modules.dep"),
                    BUILD["MODDIR"] + "modules.alias": str(WORK / "modules.alias"),
                    "fx3-drm-test": str(HERE / "work" / "fx3-drm-test")},
        "add_template": BUILD["MODDIR"] + "smem.ko",
    }
    load_text = "\n".join(final_load) + "\n"
    (WORK / "modules.load").write_text(load_text)
    dep = donor_members[key("modules.dep")].decode().splitlines()
    base_dep = base_members[key("modules.dep")].decode().splitlines()
    dep_by_name = {line.split(":")[0].split("/")[-1]: line for line in dep}
    final_dep = base_dep + [dep_by_name[n] for n in ADD22]
    (WORK / "modules.dep").write_text("\n".join(final_dep) + "\n")
    alias = donor_members[key("modules.alias")].decode().splitlines()
    base_alias = base_members[key("modules.alias")].decode().splitlines()
    want_mods = {n.replace(".ko", "").replace("-", "_") for n in ADD22}
    extra_alias = [l for l in alias
                   if l.split()[-1].replace("-", "_") in want_mods]
    (WORK / "modules.alias").write_text(
        "\n".join(base_alias + extra_alias) + "\n")
    spec_path = WORK / "transplant.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")

    base_cpio = WORK / "base.cpio.gz"
    base_cpio.write_bytes(base_archive)
    out_cpio = WORK / "e5d6.cpio.gz"
    BUILD["run_to_file"](["python3", TOOLS / "edit-initramfs.py",
                           base_cpio, out_cpio, spec_path],
                          HERE / "logs" / "ramdisk.log")

    compressed = out_cpio.read_bytes()
    compressed += bytes(-len(compressed) % 4)
    out_cpio.write_bytes(compressed)

    ramdisk = WORK / "e5d6-initrd.gz"
    ramdisk.write_bytes(out_cpio.read_bytes())
    subprocess.run([E5D0 / "work" / "bootconfig", "-a",
                    E5D0 / "gpu-firmware.bootconfig", ramdisk],
                   check=True)
    packed_sections = {"kernel": before["kernel"],
                       "ramdisk": ramdisk.read_bytes(),
                       "dtb": dtb.read_bytes()}

    def pad(data):
        return data + bytes(-len(data) % 4096)

    header = bytearray(baseline[:4096])
    struct.pack_into("<I", header, 8, len(packed_sections["kernel"]))
    struct.pack_into("<I", header, 16, len(packed_sections["ramdisk"]))
    struct.pack_into("<I", header, 1648, len(packed_sections["dtb"]))
    pending = WORK / IMAGE.name
    pending.write_bytes(bytes(header) + b"".join(
        pad(packed_sections[name]) for name in ("kernel", "ramdisk",
                                                "dtb")))

    # Reopen gate: FAIL on ANY discrepancy (no unconditional PASS).
    readback = BUILD["unpack"](pending.read_bytes())
    if readback["kernel"] != before["kernel"]:
        raise ValueError("readback: kernel changed")
    if readback["dtb"] != dtb.read_bytes():
        raise ValueError("readback: DTB != delta-applied DTB")
    cand_archive2, cand_config2 = split_footer(readback["ramdisk"])
    if cand_config2 != base_config:
        raise ValueError("readback: bootconfig footer changed")
    if BUILD["blob_map"](cand_archive2) != \
            {**base_members,
             **{key(n): staged[n] for n in ADD22},
             key("modules.load"): (WORK / "modules.load").read_bytes(),
             key("modules.dep"): (WORK / "modules.dep").read_bytes(),
             key("modules.alias"): (WORK / "modules.alias").read_bytes(),
             key("fx3-drm-test"): helper,
             key("fstab.qcom"): fstab}:
        raise ValueError("readback: unexpected ramdisk delta")
    final_members = BUILD["blob_map"](cand_archive2)
    if final_members[key("modules.load")].decode().splitlines() != \
            final_load:
        raise ValueError("readback: modules.load mismatch")

    gate_sections = {"kernel": before["kernel"],
                     "ramdisk": cand_archive2,
                     "dtb": dtb.read_bytes()}
    gate_header = bytearray(baseline[:4096])
    struct.pack_into("<I", gate_header, 16, len(cand_archive2))
    gate_image = WORK / "gate-image.bin"
    gate_image.write_bytes(bytes(gate_header) + b"".join(
        pad(gate_sections[name]) for name in ("kernel", "ramdisk",
                                              "dtb")))
    kdir = R / "review-e5aw-dmaheap-20261202/kernel"
    BUILD["run_to_file"](["python3", TOOLS / "offline-gate.py",
                           str(kdir / "vmlinux"),
                           str(kdir / "modules.builtin"), gate_image],
                          HERE / "logs" / "offline-gate.log")
    (HERE / "payload-readback.txt").write_text(
        "E5D6-audio v2 SPEC readback (not built)\n" + "\n".join(checks)
        + "\n")
    (HERE / "offline-gate.txt").write_text(
        "RESULT NOT RUN — spec only\n" + "\n".join(checks) + "\n")
    print("\n".join(checks))


if __name__ == "__main__":
    main()
