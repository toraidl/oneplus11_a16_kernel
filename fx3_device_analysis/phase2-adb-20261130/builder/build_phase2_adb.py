#!/usr/bin/env python3
"""Build phase2 ADB candidate R1: S2 + FunctionFS ADB gadget + minimal userspace
ADB server inside the freestanding init.

Derived from s2-iommus-20261130/builder/build_s2_iommus.py.  The deltas against
S2 are deliberately limited to:

  init source : take S2's already-built init source verbatim, replace the one
                _start call `configure_acm_gadget();` with `phase2_adb_start();`,
                insert builder/adb_core.c + builder/adb_ffs.c before the shared
                helpers anchor, and replace the S2 phase banner.
  initramfs   : S2's initramfs with ONLY the `init` entry replaced; every other
                entry (39 modules, /rkernel, /rinitrd, dev nodes) stays
                byte-identical.
  image       : phase2-adb.img instead of s2-iommus.img.

Untouched and re-asserted: Arm-B kernel Image, d1e DTB (ssusb iommus),
SCM-r1 gate, Stage-A IOMMU CMA sequence, Arm-B SSPHY block, early arm_smmu
block before gcc-sm8250, real pullup, 39-module set, kexec handoff.

Kernel rebuild: none.  CONFIG_USB_F_FS=y / CONFIG_USB_CONFIGFS_F_FS=y are
already built into the pinned Arm-B Image (see the audit evidence).

Host-only: no adb/fastboot/su, no device access, no boot, no flashing.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "adb_r1"
LOG = OUT / "logs"

D1 = ANALYSIS / "msm-dwc3-consumer-stage-d1-20261129"
S2 = ANALYSIS / "s2-iommus-20261130"
ARM_B = ANALYSIS / "usb-phy-core-controlled-pair-20261129/packages/arm-b-patched"
STAGE_A = ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/candidate"
CTRL = ANALYSIS / "usb-phy-core-controlled-pair-20261129/builds/patched-artifacts"

CLANG = (
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/"
    "host/linux-x86/clang-r450784e/bin/clang"
)

EXPECTED = {
    "arm_b_kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "s2_dtb": "33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d",
    "s1_dtb": "44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec",
    "s2_init_source": "493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281",
    "s2_cpio": "902ca905dbb08f341ded4c15545f25d3615ac4fc67fcc76a46547919a28de207",
    "s2_cpio_gz": "db66361549246c5ce4d79990e0fffef74b671397a1aa0c4e2f19167bef1ca7ca",
    "s2_image": "3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d",
    "m5_image": "10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "pack_boot": "97aba566d3174a32a45e58e4d5db127d359407b5dc6e3ca7f9845058181e7b9a",
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
    "fdt_probe": "ffda522b7555cb0943307f525c96fccce84f5d1927ea9c51d18b34d7a267655b",
}

S2_BANNER = (
    '\tklog("FX3ISO: phase=msm-dwc3-s2-iommus; ssphy_load=1 '
    'arm_smmu_load=early-skip-init dwc3_load=1 gdsc_only=0 phy_init=allowed '
    'dt_ssusb_iommus=present iommu_dma=atomic gadget_pullup=real '
    'udc=observed gadget=configfs-acm\\n");'
)

ADB_BANNER = (
    '\tklog("FX3ISO: phase=msm-dwc3-phase2-adb; ssphy_load=1 '
    'arm_smmu_load=early-skip-init dwc3_load=1 gdsc_only=0 phy_init=allowed '
    'dt_ssusb_iommus=present iommu_dma=atomic gadget_pullup=real '
    'udc=observed gadget=functionfs-adb window_s=60\\n");'
)

ADB_CALL = "\t\tconfigure_acm_gadget();\n"
ADB_CALL_NEW = "\t\tphase2_adb_start();\n"
SHARED_ANCHOR = "/* Shared by the freestanding init and host fixture harness. */"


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
            rows.append({"name": name, "fields": fields, "data": b"",
                         "trailer": True})
            break
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        must(end <= len(data), f"truncated entry {name}")
        rows.append({"name": name, "fields": fields,
                     "data": data[file_off:end], "trailer": False})
        off = (end + 3) & ~3
    else:
        raise SystemExit("FAIL: no newc trailer")
    return rows


def newc_bytes(rows: list[dict]) -> bytes:
    out = bytearray()
    for row in rows:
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
        header = b"070701" + b"".join(f"{v:08x}".encode() for v in fields)
        must(len(name) == fields[11], f"namesize mismatch for {row['name']}")
        out += header
        out += name
        out += b"\0" * ((4 - (110 + len(name)) % 4) % 4)
        out += payload
        out += b"\0" * ((4 - len(payload) % 4) % 4)
    return bytes(out)


def compile_init(source: Path, output: Path) -> dict:
    cmd = [
        CLANG, "--target=aarch64-linux-gnu", "-fuse-ld=lld", "-nostdlib",
        "-static", "-fno-pie", "-fno-builtin",
        "-Werror=implicit-function-declaration", "-Wl,-e,_start",
        "-Wl,--build-id=none", "-O2", "-o", str(output), str(source),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    (LOG / "init-compile.log").write_text(
        "$ " + " ".join(cmd) + "\n" + result.stdout + result.stderr)
    must(result.returncode == 0, "init compile failed; see logs/init-compile.log")
    readelf = subprocess.run(["readelf", "-h", "-sW", str(output)],
                             capture_output=True, text=True)
    must(readelf.returncode == 0, "readelf failed")
    und = [line for line in readelf.stdout.splitlines()
           if " UND " in line and "0000000000000000" in line]
    must(len(und) == 1, f"init has unexpected undefined symbols: {und[:4]}")
    must("AArch64" in readelf.stdout, "init is not AArch64")
    return {"size": output.stat().st_size, "undefined_symbols": len(und) - 1}


def gate_config_and_ffs() -> dict:
    cfg = (CTRL / ".config").read_text()
    wanted = [
        "CONFIG_USB_GADGET=y",
        "CONFIG_USB_CONFIGFS=y",
        "CONFIG_USB_CONFIGFS_F_FS=y",
        "CONFIG_USB_F_FS=y",
        "CONFIG_USB_LIBCOMPOSITE=y",
        "CONFIG_CONFIGFS_FS=y",
        "CONFIG_USB_DWC3=y",
        "CONFIG_USB_DWC3_DUAL_ROLE=y",
    ]
    for line in wanted:
        must(line in cfg, f"controlled config lacks {line}")
    sym = (CTRL / "System.map").read_text()
    for symbol in ["ffs_fs_type", "ffs_alloc_inst", "ffs_func_bind",
                   "ffs_fs_get_tree", "ffs_ep0_write", "ffs_epfile_io"]:
        must(f" {symbol}\n" in sym, f"System.map lacks {symbol}")
    builtin = (CTRL / "modules.builtin").read_text()
    must("function/usb_f_fs.ko" in builtin, "usb_f_fs is not builtin")
    img = (ARM_B / "kernel.Image").read_bytes()
    for marker in [b"functionfs", b"FFS_ACTIVE", b"FFS_DEACTIVATED",
                   b"drivers/usb/gadget/function/f_fs.c"]:
        must(marker in img, f"kernel Image lacks marker {marker!r}")
    return {
        "config": str(CTRL / ".config"),
        "config_sha256": sha(CTRL / ".config"),
        "system_map": str(CTRL / "System.map"),
        "system_map_sha256": sha(CTRL / "System.map"),
        "modules_builtin_sha256": sha(CTRL / "modules.builtin"),
        "symbols": ["ffs_fs_type", "ffs_alloc_inst", "ffs_func_bind",
                    "ffs_fs_get_tree", "ffs_ep0_write", "ffs_epfile_io"],
        "builtin_entry": "kernel/drivers/usb/gadget/function/usb_f_fs.ko",
    }


def build_init_source() -> tuple[str, dict]:
    base = (S2 / "s2_iommus/init_kexecfull.c").read_text()
    core = (TASK / "builder/adb_core.c").read_text()
    glue = (TASK / "builder/adb_ffs.c").read_text()

    must(base.count(ADB_CALL) == 1, "ACM call site not unique in S2 source")
    must(base.count(S2_BANNER) == 1, "S2 banner not unique in S2 source")
    must(base.count(SHARED_ANCHOR) == 1, "shared helpers anchor not unique")

    merged = base.replace(ADB_CALL, ADB_CALL_NEW, 1)
    merged = merged.replace(S2_BANNER, ADB_BANNER, 1)
    block = (
        "\n/* ===== phase2 ADB: protocol core (I/O agnostic) ===== */\n"
        + core
        + "\n/* ===== phase2 ADB: FunctionFS gadget + server ===== */\n"
        + glue
        + "\n"
    )
    merged = merged.replace(SHARED_ANCHOR, block + SHARED_ANCHOR, 1)

    removed = sorted(set(base.splitlines()) - set(merged.splitlines()))
    # The _start call line also exists inside the new fallback helper, so the
    # unique-line set can only see the banner disappearing.  The call-site move
    # is proven by position instead.
    must(removed == [S2_BANNER],
         f"unexpected removed lines: {removed}")
    start = merged.index("void _start(void)")
    must(merged.index(ADB_CALL_NEW.strip()) > start,
         "phase2_adb_start call is not inside _start")
    must(merged.index("configure_acm_gadget();") < start,
         "ACM fallback must only be called from phase2_adb_start")
    added = sorted(set(merged.splitlines()) - set(base.splitlines()))
    must(ADB_CALL_NEW.rstrip("\n") in added, "new ADB call line missing")
    must(ADB_BANNER in added, "new ADB banner missing")
    for forbidden in ["dwc3-no-pullup", "ttyGS0", "execve", "system("]:
        must(forbidden not in merged, f"forbidden token in merged source: {forbidden}")
    must(merged.count("phase2_adb_start();") == 1, "ADB start call count")
    must(merged.count("configure_acm_gadget();") == 1,
         "ACM fallback call should appear exactly once (inside phase2_adb_start)")
    must(merged.count("static void configure_acm_gadget(void){") == 1,
         "ACM gadget helper missing")
    must(merged.count('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")') == 1,
         "early arm_smmu block missing")
    must(merged.count("static void adb_serve(int seconds)") == 1, "ADB serve missing")
    must(merged.count("struct adb_ctx") >= 3, "ADB ctx missing")
    must(merged.count("device::") == 1, "ADB banner string missing")
    must(merged.count("0xff, 0x42, 0x01") == 2, "ADB interface fingerprint missing")
    stats = {
        "s2_lines": base.count("\n"),
        "merged_lines": merged.count("\n"),
        "removed_lines": removed,
        "added_line_count": len(added),
        "adb_core_sha256": sha_bytes(core.encode()),
        "adb_ffs_sha256": sha_bytes(glue.encode()),
    }
    return merged, stats


def readback_image(path: Path) -> dict:
    data = path.read_bytes()
    must(data[:8] == b"ANDROID!", "boot magic")
    page = struct.unpack_from("<I", data, 36)[0]
    hdrver = struct.unpack_from("<I", data, 40)[0]
    ksize, kaddr, rsize, raddr = struct.unpack_from("<IIII", data, 8)
    dsize = struct.unpack_from("<I", data, 1648)[0]
    must(page == 4096 and hdrver == 2, "boot header v2/page")
    first = data[64:64 + 512].split(b"\0", 1)[0]
    extra = data[608:608 + 1024].split(b"\0", 1)[0]
    cmdline = (first + extra).decode()
    k = data[page:page + ksize]
    r = data[page + ((ksize + page - 1) // page) * page:]
    r = r[:rsize]
    d_off = page + ((ksize + page - 1) // page) * page
    d_off += ((rsize + page - 1) // page) * page
    d = data[d_off:d_off + dsize]
    must(len(data) == d_off + ((dsize + page - 1) // page) * page,
         "boot image size does not equal padded sections")
    return {
        "kernel_sha256": sha_bytes(k),
        "ramdisk_sha256": sha_bytes(r),
        "dtb_sha256": sha_bytes(d),
        "cmdline": cmdline,
        "kernel_size": ksize,
        "ramdisk_size": rsize,
        "dtb_size": dsize,
        "image_size": len(data),
    }


def main() -> int:
    OUT.mkdir(exist_ok=True)
    LOG.mkdir(exist_ok=True)

    pinned = [
        ("arm_b_kernel", ARM_B / "kernel.Image"),
        ("s2_dtb", D1 / "d1e/dtb-v3e.dtb"),
        ("s1_dtb", D1 / "d2/dtb-v3e.dtb"),
        ("s2_init_source", S2 / "s2_iommus/init_kexecfull.c"),
        ("s2_cpio", S2 / "s2_iommus/initramfs-kcap.cpio"),
        ("s2_cpio_gz", S2 / "s2_iommus/initramfs-kcap.cpio.gz"),
        ("s2_image", S2 / "s2_iommus/s2-iommus.img"),
        ("m5_image", ANALYSIS / "m5-acm-20261130/m5_acm/m5-acm.img"),
        ("cmdline", STAGE_A / "cmdline.txt"),
        ("pack_boot", STAGE_A / "pack_boot.py"),
        ("fdt_probe", S2 / "builder/fdt_probe.py"),
    ]
    for key, path in pinned:
        must(path.exists(), f"missing pinned input {path}")
        actual = sha(path)
        must(actual == EXPECTED[key], f"{path} hash {actual} != {EXPECTED[key]}")
    must(
        sha(ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/source/kernel/"
            "kernel-Module.symvers") == EXPECTED["kernel_symvers"],
        "kernel Module.symvers changed")
    must(
        sha(ANALYSIS / "iommu-cma-provider-stage-a-r1-20261129/source/kernel/"
            "peer-Module.symvers") == EXPECTED["peer_symvers"],
        "peer Module.symvers changed")

    ffs_facts = gate_config_and_ffs()

    source, stats = build_init_source()
    init_c = OUT / "init_kexecfull.c"
    init_bin = OUT / "init_kexecfull"
    init_c.write_text(source)
    elf = compile_init(init_c, init_bin)

    # ---- initramfs: S2's cpio with only /init replaced ----
    rows = parse_newc((S2 / "s2_iommus/initramfs-kcap.cpio").read_bytes())
    before = {row["name"]: (sha_bytes(row["data"]), len(row["data"]))
              for row in rows if not row["trailer"]}
    init_row = [row for row in rows if row["name"] == "init"]
    must(len(init_row) == 1, "exactly one init entry")
    is_init = init_row[0]
    must(is_init["fields"][1] == 0o100755, "S2 init mode changed")
    must(is_init["fields"][5] == 0, "S2 init mtime changed")
    is_init["data"] = init_bin.read_bytes()
    cpio = newc_bytes(rows)
    cpio_gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    (OUT / "initramfs-kcap.cpio").write_bytes(cpio)
    (OUT / "initramfs-kcap.cpio.gz").write_bytes(cpio_gz)

    modules = sorted(row["name"][len("modules/"):] for row in rows
                     if row["name"].startswith("modules/") and
                     row["name"].endswith(".ko"))
    must(len(modules) == 39, f"expected 39 modules, got {len(modules)}")
    must("dwc3-no-pullup.ko" not in modules, "dwc3-no-pullup.ko packed")
    for row in rows:
        if row["trailer"] or row["name"] == "init":
            continue
        must(before[row["name"]] == (sha_bytes(row["data"]), len(row["data"])),
             f"entry {row['name']} changed relative to S2")

    # ---- kernel / dtb / cmdline ----
    (OUT / "kernel.Image").write_bytes((ARM_B / "kernel.Image").read_bytes())
    (OUT / "dtb-v3e.dtb").write_bytes((D1 / "d1e/dtb-v3e.dtb").read_bytes())
    (OUT / "cmdline.txt").write_bytes((STAGE_A / "cmdline.txt").read_bytes())
    (OUT / "modules.dep").write_bytes(
        next(row["data"] for row in rows if row["name"] == "modules/modules.dep"))

    # ---- boot image ----
    image = OUT / "phase2-adb.img"
    cmdline = (OUT / "cmdline.txt").read_text().strip()
    pack = subprocess.run(
        [sys.executable, str(STAGE_A / "pack_boot.py"), str(image),
         str(OUT / "kernel.Image"), str(OUT / "initramfs-kcap.cpio.gz"),
         str(OUT / "dtb-v3e.dtb"), cmdline],
        capture_output=True, text=True)
    (LOG / "pack_boot.log").write_text(pack.stdout + pack.stderr)
    must(pack.returncode == 0, "boot image pack failed; see logs/pack_boot.log")

    rb = readback_image(image)
    must(rb["kernel_sha256"] == EXPECTED["arm_b_kernel"], "kernel readback")
    must(rb["ramdisk_sha256"] == sha(OUT / "initramfs-kcap.cpio.gz"),
         "ramdisk readback")
    must(rb["dtb_sha256"] == EXPECTED["s2_dtb"], "dtb readback")
    must(rb["cmdline"] == cmdline, "cmdline readback")

    binary = init_bin.read_bytes()
    for marker in [b"FX3ADB: ", b"FX3ADB: gadget result=BOUND",
                   b"FX3ADB: window result=closed", b"device::",
                   b"phase2-adb", b"functionfs"]:
        must(marker in binary, f"init binary lacks {marker!r}")

    provenance = {
        "package": "msm-dwc3-phase2-adb",
        "revision": "r1",
        "device_operations_performed": False,
        "boot_authorized": False,
        "kernel_rebuild_required": False,
        "kernel_ffs": ffs_facts,
        "baseline": {
            "package": "msm-dwc3-s2-iommus",
            "image_sha256": EXPECTED["s2_image"],
            "init_source_sha256": EXPECTED["s2_init_source"],
            "cmake": "not applicable",
        },
        "inputs": {
            "arm_b_kernel": EXPECTED["arm_b_kernel"],
            "s2_dtb": EXPECTED["s2_dtb"],
            "s1_dtb_control": EXPECTED["s1_dtb"],
            "s2_init_source": EXPECTED["s2_init_source"],
            "s2_initramfs_cpio": EXPECTED["s2_cpio"],
            "s2_image": EXPECTED["s2_image"],
            "m5_image_fallback": EXPECTED["m5_image"],
            "cmdline": EXPECTED["cmdline"],
            "pack_boot": EXPECTED["pack_boot"],
        },
        "init": {
            "source_sha256": sha(init_c),
            "binary_sha256": sha(init_bin),
            "binary_size": elf["size"],
            "undefined_symbols": elf["undefined_symbols"],
            "stats": stats,
        },
        "initramfs": {
            "cpio_sha256": sha_bytes(cpio),
            "cpio_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
            "entry_count": len(rows) - 1,
            "module_count": len(modules),
            "modules": modules,
            "only_init_replaced": True,
        },
        "image": {
            "path": str(image),
            "sha256": sha(image),
            "size": image.stat().st_size,
            "readback": rb,
        },
        "ffs_gadget": {
            "configfs_root": "/sys/kernel/config/usb_gadget/g1",
            "function": "ffs.adb",
            "ffs_mount": "/dev/usb-ffs/adb",
            "ffs_mount_source": "adb",
            "vid_pid": "18d1:4ee7",
            "bcdUSB": "0x0200",
            "bcdDevice": "0x0100",
            "max_speed": "high-speed",
            "interface": "class 0xff subclass 0x42 protocol 0x01",
            "endpoints": ["ep1 = 0x81 bulk IN (64/512)", "ep2 = 0x02 bulk OUT (64/512)"],
            "serial": "FX3ADB0001",
            "adb_window_seconds": 60,
            "server": "minimal userspace ADB (CNXN/OPEN/OKAY/WRTE/CLSE)",
            "features_advertised": [],
            "shell": "legacy shell:, builtins echo/uname/id/cat/dmesg/help/phase2-exit",
        },
        "checks": {
            "s2_source_only_two_lines_removed": True,
            "acm_fallback_kept": True,
            "early_arm_smmu_present": True,
            "ffs_builtin_in_pinned_kernel": True,
            "init_has_no_undefined_symbols": True,
            "cpio_entries_other_than_init_identical": True,
            "boot_readback_matches_inputs": True,
        },
    }
    (OUT / "build-provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "image": str(image),
        "image_sha256": sha(image),
        "image_size": image.stat().st_size,
        "init_sha256": sha(init_bin),
        "cpio_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
        "module_count": len(modules),
        "removed_lines": stats["removed_lines"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
