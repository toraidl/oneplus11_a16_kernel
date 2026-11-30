#!/usr/bin/env python3
"""Build the D3 configfs-ACM-gadget offline boot package.

D3 keeps the accepted D2 kernel/DTB/module package unchanged and replaces only
the generated init: after dwc3-msm creates a600000.dwc3, init composes a
minimal configfs ACM gadget and binds it. Host-only; no device operation.

Inputs are pinned, already-accepted packages; nothing under them is modified.
The result is a host-only artifact: no device operation is performed here.

  kernel  : Arm B patched Image (phy.c capability-aware charger cables)
  dtb     : Stage-A R1 dtb (superset of SCM r1: qcom_scm + dma_dev + iova-width)
  modules : Stage-A R1 34-module set (SCM r1 32 + iommu-logger + qcom_iommu_util)
  init    : Stage-A R1 init + SCM r1 provider gates + Arm B SSPHY load block
"""
from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "s1_early"
LOG = OUT / "logs"
EV = OUT / "evidence"

ARM_B = ANALYSIS / "usb-phy-core-controlled-pair-20261129/packages/arm-b-patched"
SCM_R1 = ANALYSIS / "scm-readiness-candidate-r1-20261129/candidate"
STAGE_A = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/candidate"
STAGE_A_TASK = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129"

CLANG = (
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/"
    "host/linux-x86/clang-r450784e/bin/clang"
)

EXPECTED = {
    "arm_b_kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "scm_r1_kernel": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "stage_a_kernel": "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d",
    "stage_a_dtb": "712f5f1e832b36b7c69c485deec35020d06d704e89106230b2f7935ac12420e0",
    "combined_dtb": "44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec",
    "scm_r1_dtb": "2544c3edd70d34b3e461eea624eddddf3cf5fcb37e5055b4d588a10099cc9611",
    "arm_b_dtb": "2800295f7065db99cca0e1f5daa044bdaab60b0fc126105b3987c6040111381f",
    "stage_a_cpio": "23651fa3c0d5d841f3f75593464aad0a1ad20dd6aa42b222b94c5a90f7718ff3",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
}

REQUIRED_MODULES = sorted(
    [
        "clk-qcom.ko", "clk-rpmh.ko", "cmd-db.ko", "gcc-sm8250.ko",
        "gdsc-regulator.ko", "iommu-logger.ko", "icc-bcm-voter.ko",
        "icc-debug.ko", "icc-rpmh.ko", "phy-msm-snps-hs.ko",
        "phy-msm-ssusb-qmp.ko", "pinctrl-kona.ko", "pinctrl-msm.ko",
        "pinctrl-spmi-gpio.ko", "qcom_hwspinlock.ko", "qcom_ipc_logging.ko",
        "qcom-pdc.ko", "qcom_rpmh.ko", "qcom-scm.ko", "qcom-spmi-adc5.ko",
        "qcom-spmi-pmic.ko", "qcom-vadc-common.ko", "qcom_iommu_util.ko",
        "qpnp-pdphy.ko", "qpnp-smb5-main.ko", "qti-regmap-debugfs.ko",
        "regmap-spmi.ko", "rpmh-regulator.ko", "rtc-pm8xxx.ko",
        "secure_buffer.ko", "smem.ko", "socinfo.ko", "spmi-pmic-arb.ko",
        "usbpd.ko",
        "phy-generic.ko", "redriver.ko", "eud.ko", "dwc3-msm.ko", "dwc3-no-pullup.ko", "arm_smmu.ko",
    ]
)

# SCM r1 rebuilt qcom-scm.ko with the two diagnostic parameters the SCM gate
# reads.  Stage-A/Arm B carry the upstream build, which lacks them, so the gate
# would short-circuit (observed in the first combined boot).
MODULE_OVERLAY = {
    "modules/qcom-scm.ko": (
        SCM_R1 / "initramfs-kcap.cpio.gz",
        "8eefb6e0332de34f04f2bd20c831e03646d9460e9e9bdec137a061675cbae445",
    ),
}

SCM_GATE_CALL = '''\tif(!scm_runtime_dt_gate()){
\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=runtime_dt_gate_failed capture_preserved=1\\n");
\t\tscm_failure_prepare_capture();
\t\tgoto scm_capture_and_handoff;
\t}
\t{
\t\tlong scm_rc=loadrep_scm_once("/modules/qcom-scm.ko","download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1");
\t\tif(scm_rc<0){
\t\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=module_load_negative capture_preserved=1\\n");
\t\t\tscm_failure_prepare_capture();
\t\t\tgoto scm_capture_and_handoff;
\t\t}
\t\tif(!scm_postload_gate()){
\t\t\tklog("FX3SCM: SCM-EXPERIMENT result=SKIP_DEPENDENT_CHAIN reason=postload_binding_or_params_failed capture_preserved=1\\n");
\t\t\tscm_failure_prepare_capture();
\t\t\tgoto scm_capture_and_handoff;
\t\t}
\t\tdiag_scm_live("postload");
\t}
\tklog("FX3SCM: SCM-EXPERIMENT result=PROVIDER_ONLY_OK combined_package=1 dependent_chain=preserved\\n");
'''

D3_CODE = (TASK / "builder/d3np_insert.c").read_text()
GADGET_HELPERS = (TASK / "builder/d3_gadget_helpers.c").read_text()

D0_CODE = (
    '\t/* D0: msm-dwc3 probe attempt without arm_smmu. ssusb keeps its iommus\n'
    '\t * property, so an apps-SMMU defer is the expected outcome; this stage\n'
    '\t * exists to confirm it. No PHY init unless the glue actually binds. */\n'
    '\tloadrep("/modules/phy-generic.ko");\n'
    '\tloadrep("/modules/redriver.ko");\n'
    '\tloadrep("/modules/eud.ko");\n'
    '\tloadrep("/modules/dwc3-msm.ko");\n'
    '\t{\n'
    '\t\tint retry, reg = 0, bound = 0;\n'
    '\t\tchar dline[700];\n'
    '\t\tint p;\n'
    '\t\tfor (retry = 0; retry < 12; retry++) {\n'
    '\t\t\treg = exists("/sys/bus/platform/drivers/msm-dwc3");\n'
    '\t\t\tbound = exists("/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb");\n'
    '\t\t\tif (reg && bound) break;\n'
    '\t\t\tnsleep(1);\n'
    '\t\t}\n'
    '\t\tp = addstr(dline, 0, sizeof(dline), "FX3DIAG: DWC3-PROBE driver_registered=");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), reg ? "1" : "0");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), " ssusb_driver_symlink=");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), bound ? "BOUND" : "NOT-BOUND");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), " ssusb_device=");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), exists("/sys/bus/platform/devices/a600000.ssusb") ? "1" : "0");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), " udc=");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), exists("/sys/class/udc/a600000.dwc3") ? "PRESENT-UNEXPECTED" : "absent-expected");\n'
    '\t\tp = addstr(dline, p, sizeof(dline), " wait_limit_s=12\\n");\n'
    '\t\tklog(dline);\n'
    '\t}\n'
    '\tklog("FX3ISO: phase=msm-dwc3-consumer-d0; scm_provider=1 '
    'iommu_cma_provider=1 ssphy_load=1 arm_smmu_load=0 dwc3_load=1 udc=0 '
    'usb_phy_init=0 peripheral_dma=0\\n");\n'
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def must(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("FAIL: " + message)


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    must(count == 1, f"{what}: expected exactly one anchor, found {count}")
    return text.replace(old, new, 1)


def build_init_source() -> tuple[str, dict[str, int]]:
    stage_a = (STAGE_A / "init_kexecfull.c").read_text()
    scm = (SCM_R1 / "init_kexecfull.c").read_text()
    arm_b = (ARM_B / "init_kexecfull.c").read_text()

    # 1. SCM r1 provider gate block: its 20 functions, inserted before the
    #    shared pdphy helpers exactly as in the accepted SCM r1 source.
    scm_start = scm.index("/* SCM readiness S0 runtime gates:")
    scm_end = scm.index("/* Shared by the freestanding init and host fixture harness. */")
    scm_block = scm[scm_start:scm_end]

    anchor = "/* Shared by the freestanding init and host fixture harness. */"
    must(stage_a.count(anchor) == 1, "stage-a shared-helper anchor")
    merged = stage_a.replace(anchor, scm_block + GADGET_HELPERS + anchor, 1)

    # 2. Replace the plain qcom-scm load with the gated provider sequence.
    merged = replace_once(
        merged,
        '\tloadrep("/modules/qcom-scm.ko");\n',
        SCM_GATE_CALL,
        "qcom-scm load",
    )

    # 3. Insert the capture/handoff label used by the SCM skip paths.
    merged = replace_once(
        merged,
        "\t/* wait for deferred probe retries + all error output to hit console */\n",
        "scm_capture_and_handoff:\n"
        "\tklog(\"FX3SCM: phase=capture_and_handoff reader_handoff_not_smc_health_proof=1\\n\");\n"
        "\t/* wait for deferred probe retries + all error output to hit console */\n",
        "capture label",
    )

    # 4. Replace the Stage-A SSPHY skip block with the accepted Arm B block.
    a_start = arm_b.index("\t{\n\t\tchar pdphy_device[192] = \"\", pdphy_driver[512] = \"\";\n"
                          "\t\tchar ssphy_device[192] = \"\", ssphy_driver[512] = \"\";")
    a_end = arm_b.index(
        '\tklog("FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation;',
        a_start,
    )
    ssphy_block = arm_b[a_start:a_end]

    c_start = merged.index("\t/* Stage A keeps the PDPHY/IIO baseline observations")
    c_end = merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;', c_start
    )
    merged = merged[:c_start] + ssphy_block + merged[c_end:]

    # 5. Combined phase banner.
    c_phase_end = merged.index("\n", merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;')) + 1
    c_phase_start = merged.rindex("\n", 0, merged.index(
        '\tklog("FX3ISO: phase=iommu-cma-provider-stage-a;')) + 1
    merged = merged[:c_phase_start] + D3_CODE + merged[c_phase_end:]

    # S1: load SCM, IOMMU helpers and arm_smmu before gcc/ICC, at the same
    # point where the raw ID0 read succeeded.  The later SCM gate must accept
    # the already-loaded module instead of skipping the dependent chain.
    merged = merged.replace(
        "long scm_rc=loadrep_scm_once",
        'long scm_rc=exists("/sys/module/qcom_scm")?0:loadrep_scm_once', 1)
    old_gcc = "\tloadrep(\"/modules/gcc-sm8250.ko\");\n"
    early = ("\tloadrep_params(\"/modules/qcom-scm.ko\",\"download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1\");\n"
             "\tloadrep(\"/modules/secure_buffer.ko\");\n"
             "\tloadrep(\"/modules/iommu-logger.ko\");\n"
             "\tloadrep(\"/modules/qcom_iommu_util.ko\");\n"
             "\tloadrep_params(\"/modules/arm_smmu.ko\",\"disable_bypass=0\");\n"
             "\tklog(\"FX3S1: early_arm_smmu before_gcc=1\");\n")
    assert merged.count(old_gcc) == 1
    merged = merged.replace(old_gcc, early + old_gcc, 1)

    # 6. Assertions on the merged source.
    for needle, label in [
        ("static int scm_runtime_dt_gate(void)", "scm gate"),
        ("static int scm_postload_gate(void)", "scm postload"),
        ("loadrep(\"/modules/iommu-logger.ko\")", "iommu logger load"),
        ("loadrep(\"/modules/qcom_iommu_util.ko\")", "iommu util load"),
        ("loadrep(\"/modules/phy-msm-ssusb-qmp.ko\")", "ssphy load"),
        ("scm_capture_and_handoff:", "capture label"),
        ("static void configure_acm_gadget(void)", "gadget configurator"),
        ("GADGET_ROOT \"/UDC\"", "gadget UDC path"),
        ("nsleep(6);", "gadget enumeration wait"),
        ("stagea_iommu_load_sequence();", "stage-a sequence"),
    ]:
        must(needle in merged, f"merged source missing {label}")
    must(merged.count("static int str_eq(") == 1, "duplicate str_eq")
    must(merged.count("static void loadrep(") == 1, "duplicate loadrep")
    must("SSPHY-LOAD skipped=1 reason=stagea_iommu_cma_scope" not in merged,
         "stage-a SSPHY skip still present")

    stats = {
        "stage_a_lines": stage_a.count("\n"),
        "scm_block_lines": scm_block.count("\n"),
        "ssphy_block_lines": ssphy_block.count("\n"),
        "merged_lines": merged.count("\n"),
    }
    return merged, stats


def compile_init(source: Path, output: Path) -> None:
    cmd = [
        CLANG, "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib",
        "-static", "-fno-pie", "-fno-builtin",
        "-Werror=implicit-function-declaration", "-Wl,-e,_start",
        "-Wl,--build-id=none", "-O2", "-o", str(output), str(source),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    (LOG / "init-compile.log").write_text(
        "$ " + " ".join(cmd) + "\n" + result.stdout + result.stderr
    )
    must(result.returncode == 0, "init compile failed; see logs/init-compile.log")


def parse_newc(data: bytes) -> list[dict]:
    rows = []
    off = 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        must(header[:6] == b"070701", f"bad newc magic at {off}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        if name == "TRAILER!!!":
            rows.append({"name": name, "fields": fields, "data": b"", "trailer": True})
            break
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        must(end <= len(data), f"truncated entry {name}")
        rows.append({
            "name": name,
            "fields": fields,
            "data": data[file_off:end],
            "trailer": False,
        })
        off = (end + 3) & ~3
    else:
        raise SystemExit("FAIL: no newc trailer")
    return rows


def newc_bytes(rows: list[dict]) -> bytes:
    out = bytearray()
    for index, row in enumerate(rows):
        fields = list(row["fields"])
        namesize = len(row["name"].encode()) + 1
        size = len(row["data"])
        if row["trailer"]:
            name = b"TRAILER!!!\0"
            fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0]
            payload = b""
        else:
            name = row["name"].encode() + b"\0"
            fields[6] = size
            fields[11] = namesize
            payload = row["data"]
        header = b"070701" + b"".join(f"{value:08x}".encode() for value in fields)
        must(len(name) == fields[11], f"namesize mismatch for {row['name']}")
        out += header
        out += name
        out += b"\0" * ((4 - (110 + len(name)) % 4) % 4)
        out += payload
        out += b"\0" * ((4 - len(payload) % 4) % 4)
    return bytes(out)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)
    EV.mkdir(exist_ok=True)

    # ---- pinned inputs ----
    for key, path in [
        ("arm_b_kernel", ARM_B / "kernel.Image"),
        ("scm_r1_kernel", SCM_R1 / "kernel.Image"),
        ("stage_a_kernel", STAGE_A / "kernel.Image"),
        ("stage_a_dtb", STAGE_A / "dtb-v3e.dtb"),
        ("scm_r1_dtb", SCM_R1 / "dtb-v3e.dtb"),
        ("arm_b_dtb", ARM_B / "dtb-v3e.dtb"),
        ("stage_a_cpio", STAGE_A / "initramfs-kcap.cpio.gz"),
        ("cmdline", STAGE_A / "cmdline.txt"),
    ]:
        actual = sha(path)
        must(actual == EXPECTED[key], f"{path.name} hash {actual} != {EXPECTED[key]}")

    must(EXPECTED["arm_b_kernel"] != EXPECTED["stage_a_kernel"],
         "Arm B kernel must differ from baseline")
    must(
        sha(STAGE_A_TASK / "source/kernel/kernel-Module.symvers")
        == EXPECTED["kernel_symvers"],
        "kernel Module.symvers changed",
    )
    must(
        sha(STAGE_A_TASK / "source/kernel/peer-Module.symvers")
        == EXPECTED["peer_symvers"],
        "peer Module.symvers changed",
    )

    # ---- init source ----
    source, stats = build_init_source()
    init_c = OUT / "init_kexecfull.c"
    init_bin = OUT / "init_kexecfull"
    init_c.write_text(source)
    compile_init(init_c, init_bin)

    # ---- initramfs ----
    rows = parse_newc(gzip.decompress((STAGE_A / "initramfs-kcap.cpio.gz").read_bytes()))
    modules = sorted(
        row["name"][len("modules/"):]
        for row in rows
        if row["name"].startswith("modules/") and row["name"].endswith(".ko")
    )

    # Overlay modules that must come from another accepted package.
    overlays = {}
    for name, (archive, expected_sha) in MODULE_OVERLAY.items():
        target = [row for row in rows if row["name"] == name]
        must(len(target) == 1, f"overlay target {name} not unique")
        source_rows = parse_newc(gzip.decompress(archive.read_bytes()))
        donors = [row for row in source_rows if row["name"] == name]
        must(len(donors) == 1, f"overlay source {name} not unique")
        must(sha_bytes(donors[0]["data"]) == expected_sha,
             f"overlay hash mismatch for {name}: {sha_bytes(donors[0]['data'])}")
        must(donors[0]["data"] != target[0]["data"], f"overlay is a no-op for {name}")
        target[0]["data"] = donors[0]["data"]
        overlays[name] = {"source": str(archive), "sha256": expected_sha}

    init_row = [row for row in rows if row["name"] == "init"]
    must(len(init_row) == 1, "exactly one init entry")
    init_row[0]["data"] = init_bin.read_bytes()

    # Append the msm-dwc3 provider-chain modules from the dist build.  Their
    # CRC closure against the controlled kernel was verified beforehand.
    DIST_MODULES = {
        "modules/phy-generic.ko": ("d2/phy-generic.ko",
            "3eea8d1cdf5f8092ad7373c7a38a6dcf722c7ffd7f4759abafed841902f9cda9"),
        "modules/redriver.ko": ("d2/redriver.ko",
            "8ae9cd77b2d20e0278d973ced41ef07df93b2ce3679df935573407abc1ecb3d5"),
        "modules/eud.ko": ("d2/eud.ko",
            "e886fd4469113547b4b55bd7fbe966c3282d6eeefd46a0b9c7bb335d6d65915a"),
        "modules/dwc3-msm.ko": ("d3np/dwc3-msm.ko",
            "1bdbab1528f5939f21ff0c337c3c029fa3b80da3a59f34684a9a2f6c342d4e5e"),
        "modules/dwc3-no-pullup.ko": ("d3np/dwc3-no-pullup.ko",
            "1ce44b3ac1f875637369137df7e6c07c34da1d64a63fd682e3cf8d7ee27ffd1e"),
        "modules/arm_smmu.ko": ("../arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm_smmu.ko",
            "926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86"),
    }
    template = next(row for row in rows if row["name"] == "modules/qcom-scm.ko")
    trailer_at = next(i for i, row in enumerate(rows) if row["trailer"])
    added = []
    for offset, (name, (rel, expected)) in enumerate(DIST_MODULES.items()):
        blob = (TASK / rel).read_bytes()
        must(sha_bytes(blob) == expected, f"dist module hash {name}")
        fields = list(template["fields"])
        fields[0] = fields[0] + offset + 1  # distinct ino
        rows.insert(trailer_at + offset, {
            "name": name, "fields": fields, "data": blob, "trailer": False,
        })
        added.append(name)
    must(len(added) == 6, "dist overlay count")
    modules = sorted(
        row["name"][len("modules/"):]
        for row in rows
        if row["name"].startswith("modules/") and row["name"].endswith(".ko")
    )
    must(modules == REQUIRED_MODULES,
         f"module set mismatch: {sorted(set(modules) ^ set(REQUIRED_MODULES))}")

    cpio = newc_bytes(rows)
    cpio_gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(cpio_gz)

    # ---- kernel / dtb / cmdline ----
    (OUT / "kernel.Image").write_bytes((ARM_B / "kernel.Image").read_bytes())
    (OUT / "dtb-v3e.dtb").write_bytes((TASK / "d2/dtb-v3e.dtb").read_bytes())
    dtb_path = OUT / "dtb-v3e.dtb"
    must(dtb_path.exists(), "combined dtb missing: run builder/build_dtb.py first")
    must(sha(dtb_path) == EXPECTED["combined_dtb"],
         f"combined dtb hash {sha(dtb_path)} != {EXPECTED['combined_dtb']}")
    (OUT / "cmdline.txt").write_bytes((STAGE_A / "cmdline.txt").read_bytes())
    (OUT / "modules.dep").write_bytes(
        next(row["data"] for row in rows if row["name"] == "modules/modules.dep")
    )

    # ---- boot image ----
    image = OUT / "s1-early.img"
    pack = subprocess.run(
        [
            sys.executable,
            str(STAGE_A / "pack_boot.py"),
            str(image),
            str(OUT / "kernel.Image"),
            str(OUT / "initramfs-kcap.cpio.gz"),
            str(OUT / "dtb-v3e.dtb"),
            (OUT / "cmdline.txt").read_text().strip(),
        ],
        capture_output=True,
        text=True,
    )
    (LOG / "pack_boot.log").write_text(pack.stdout + pack.stderr)
    must(pack.returncode == 0, "boot image pack failed; see logs/pack_boot.log")

    provenance = {
        "package": "msm-dwc3-d3-configfs-acm",
        "device_operations_performed": False,
        "boot_authorized": False,
        "inputs": {
            "arm_b_package": str(ARM_B),
            "scm_r1_package": str(SCM_R1),
            "stage_a_package": str(STAGE_A),
        },
        "kernel_image_sha256": sha(OUT / "kernel.Image"),
        "dtb_sha256": sha(OUT / "dtb-v3e.dtb"),
        "init_source_sha256": sha(init_c),
        "init_binary_sha256": sha(init_bin),
        "initramfs_cpio_sha256": sha_bytes(cpio),
        "initramfs_cpio_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
        "boot_image_sha256": sha(image),
        "boot_image_size": image.stat().st_size,
        "cmdline_sha256": sha(OUT / "cmdline.txt"),
        "module_count": len(modules),
        "modules": modules,
        "module_overlays": overlays,
        "init_source_stats": stats,
        "scm_gate_present": "static int scm_runtime_dt_gate(void)" in source,
        "iommu_stage_present": "stagea_iommu_load_sequence();" in source,
        "ssphy_load_present": 'loadrep("/modules/phy-msm-ssusb-qmp.ko");' in source,
        "gadget_configfs_acm_present": "configure_acm_gadget();" in source,
        "gadget_udc_write_present": 'gadget_write_step("write_UDC"' in source,
        "gadget_enumeration_wait_present": "nsleep(6);" in source,
        "gadget_step_logging_present": "FX3DIAG: GADGET step=" in source,
        "arm_smmu_load_present": 'loadrep("/modules/arm_smmu.ko");' in source.replace(
            '/*loadrep("/modules/arm_smmu.ko");*/', ""
        ),
    }
    (OUT / "build-provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({k: v for k, v in provenance.items() if k != "modules"},
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
