#!/usr/bin/env python3
"""Independent offline audit for the phase2 ADB R1 package.

Re-derives every claim from the built artifacts only:
  * input/output hashes
  * cpio: only /init differs from S2, 39 modules byte-identical, vermagic
  * init ELF: AArch64, static, no undefined symbols, expected markers
  * FunctionFS descriptor/string blobs parsed structurally and located in
    the init binary byte-for-byte
  * init source delta against S2 (only the banner line disappears; the ACM
    call is moved into the fallback helper)
  * boot image header v2 readback
  * kernel FunctionFS support (config, System.map, modules.builtin, Image)
  * host protocol unit test (built and run on the host, no device)

Writes evidence/*.json and SHA256SUMS.txt.  No device access.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ANALYSIS = TASK.parent
OUT = TASK / "adb_r1"
EV = TASK / "evidence"
S2 = ANALYSIS / "s2-iommus-20261130"
ARM_B = ANALYSIS / "usb-phy-core-controlled-pair-20261129/packages/arm-b-patched"
CTRL = ANALYSIS / "usb-phy-core-controlled-pair-20261129/builds/patched-artifacts"

EXPECTED = {
    "arm_b_kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "s2_dtb": "33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d",
    "s2_init_source": "493af7fc6c8987cd2784b32f0f0d498946868bc40b2c2bc31e7a8654526c2281",
    "s2_cpio": "902ca905dbb08f341ded4c15545f25d3615ac4fc67fcc76a46547919a28de207",
    "s2_image": "3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d",
    "m5_image": "10cc2b2ff5aaa220aeb1155ea0d95f51d79afb4504ee975b359dcad998f80a83",
    "cmdline": "91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27",
    "image": "77bba92b4b6c2c522d71f1dfca8d1561c8546c789f9a93d0df37cb3f25632a3a",
}
VERMAGIC = ("5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload "
            "modversions aarch64")

checks: list[dict] = []


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def jsonable(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", "backslashreplace")
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def check(name: str, ok: bool, detail) -> None:
    checks.append({"name": name, "ok": bool(ok), "detail": jsonable(detail)})
    if not ok:
        print(f"FAIL {name}: {detail}")
    else:
        print(f"PASS {name}")


def parse_newc(data: bytes) -> list[dict]:
    rows = []
    off = 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        if header[:6] != b"070701":
            raise SystemExit("bad newc magic")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        if name == "TRAILER!!!":
            break
        file_off = (name_off + namesize + 3) & ~3
        rows.append({"name": name, "data": data[file_off:file_off + size],
                     "fields": fields})
        off = (file_off + size + 3) & ~3
    return rows


def bytes_from_c_array(text: str, name: str) -> bytes:
    match = re.search(rf"static const unsigned char {name}\[\] = \{{(.*?)\}};",
                      text, re.S)
    if not match:
        raise SystemExit(f"array {name} not found")
    body = match.group(1)
    values = []
    for token in body.replace("\n", " ").split(","):
        token = token.strip()
        if not token:
            continue
        if token.startswith("'"):
            values.append(ord(token.strip("'")))
        else:
            values.append(int(token, 0))
    return bytes(values)


def u32(b: bytes, off: int) -> int:
    return struct.unpack_from("<I", b, off)[0]


def main() -> int:
    EV.mkdir(exist_ok=True)
    s2_source = (S2 / "s2_iommus/init_kexecfull.c").read_text()
    src = (OUT / "init_kexecfull.c").read_text()
    if not (OUT / "init_kexecfull").exists():
        raise SystemExit("build artifacts missing; run build_phase2_adb.py")

    # ---------- hashes ----------
    for key, path in [
        ("arm_b_kernel", ARM_B / "kernel.Image"),
        ("s2_dtb", ANALYSIS / "msm-dwc3-consumer-stage-d1-20261129/d1e/dtb-v3e.dtb"),
        ("s2_init_source", S2 / "s2_iommus/init_kexecfull.c"),
        ("s2_cpio", S2 / "s2_iommus/initramfs-kcap.cpio"),
        ("s2_image", S2 / "s2_iommus/s2-iommus.img"),
        ("cmdline", OUT / "cmdline.txt"),
    ]:
        check(f"hash_{key}", sha(path) == EXPECTED[key], sha(path))
    check("hash_image", sha(OUT / "phase2-adb.img") == EXPECTED["image"],
          sha(OUT / "phase2-adb.img"))
    check("fallback_m5_image_pinned",
          sha(ANALYSIS / "m5-acm-20261130/m5_acm/m5-acm.img") == EXPECTED["m5_image"],
          EXPECTED["m5_image"])

    # ---------- cpio ----------
    rows = parse_newc((OUT / "initramfs-kcap.cpio").read_bytes())
    s2_rows = parse_newc((S2 / "s2_iommus/initramfs-kcap.cpio").read_bytes())
    names = [r["name"] for r in rows]
    s2_names = [r["name"] for r in s2_rows]
    check("cpio_entry_names_equal_s2", names == s2_names,
          f"{len(names)} vs {len(s2_names)}")
    changed = []
    for a, b in zip(rows, s2_rows):
        if a["name"] == "init":
            continue
        if a["data"] != b["data"]:
            changed.append(a["name"])
    check("cpio_only_init_changed", not changed, changed)
    modules = sorted(r["name"][len("modules/"):] for r in rows
                     if r["name"].startswith("modules/") and
                     r["name"].endswith(".ko"))
    check("cpio_module_count_39", len(modules) == 39, len(modules))
    check("cpio_no_dwc3_no_pullup",
          "dwc3-no-pullup.ko" not in modules, modules)
    bad_vermagic = []
    vermagic_samples = {}
    for r in rows:
        if r["name"].startswith("modules/") and r["name"].endswith(".ko"):
            idx = r["data"].find(b"vermagic=")
            actual = r["data"][idx + 9:].split(b"\0", 1)[0].decode() if idx >= 0 else ""
            # kernel/module.c same_magic() ignores the UTS-release prefix when
            # the module carries CRCs (CONFIG_MODVERSIONS, __versions section):
            # it compares both strings from the first space onwards.
            if " " not in actual or actual.split(" ", 1)[1] != \
                    VERMAGIC.split(" ", 1)[1]:
                bad_vermagic.append([r["name"], actual])
            vermagic_samples[r["name"]] = actual
    check("module_vermagic_suffix_match", not bad_vermagic,
          {"bad": bad_vermagic, "sample": vermagic_samples.get("modules/dwc3-msm.ko")})
    runtime = json.loads((ANALYSIS / "exp-boot1/device-logs/"
                          "usbfix-msm-dwc3-s2-iommus-20261130/"
                          "ffs-validation.json").read_text())
    load_rc = runtime.get("module_load_rc", {})
    check("module_load_runtime_evidence",
          len(load_rc) == 39 and all(v in ("0", "-17") for v in load_rc.values()),
          {"count": len(load_rc),
           "non_zero_non_eexist": {k: v for k, v in load_rc.items()
                                   if v not in ("0", "-17")}})
    embedded_cfg = subprocess.run(
        ["/home/bruce/kernel_build/oneplus11_a16/kernel_platform/common/scripts/"
         "extract-ikconfig", str(ARM_B / "kernel.Image")],
        capture_output=True, text=True)
    check("embedded_config_extract", embedded_cfg.returncode == 0 and
          "CONFIG_USB_F_FS=y" in embedded_cfg.stdout,
          {"rc": embedded_cfg.returncode,
           "lines": len(embedded_cfg.stdout.splitlines())})

    # ---------- init ELF ----------
    init = (OUT / "init_kexecfull").read_bytes()
    check("init_not_same_as_s2", sha(OUT / "init_kexecfull") !=
          "a2f8013cf30065c8b7ee4fd9d69f89dbaf0373a770a6da2ed60873ae6a6a4969",
          sha(OUT / "init_kexecfull"))
    readelf = subprocess.run(["readelf", "-h", "-sW", str(OUT / "init_kexecfull")],
                             capture_output=True, text=True)
    und = [line for line in readelf.stdout.splitlines()
           if " UND " in line and "0000000000000000" in line]
    check("init_elf_aarch64", "AArch64" in readelf.stdout, "AArch64")
    check("init_no_undefined_symbols", len(und) == 1, und[:3])
    check("init_entry_start", " _start" in readelf.stdout, "_start")
    for marker in [b"FX3ADB: ", b"FX3ADB: gadget result=BOUND",
                   b"FX3ADB: gadget result=FAIL fallback=configfs-acm",
                   b"FX3ADB: window result=closed", b"write_UDC", b"device::",
                   b"functionfs", b"high-speed", b"FX3ADB0001"]:
        check(f"init_marker_{marker.decode(errors='replace')}",
              marker in init, len(init))

    # ---------- descriptors / strings ----------
    glue = (TASK / "builder/adb_ffs.c").read_text()
    descs = bytes_from_c_array(glue, "adb_descs")
    strs = bytes_from_c_array(glue, "adb_strs")
    check("descs_magic_len_flags",
          u32(descs, 0) == 3 and u32(descs, 4) == len(descs) == 66 and
          u32(descs, 8) == 3, [u32(descs, i) for i in (0, 4, 8)])
    fs_count = u32(descs, 12)
    check("descs_fs_count", fs_count == 3, fs_count)
    d = descs[16:]
    iface = d[:9]
    ep_in = d[9:16]
    ep_out = d[16:23]
    check("iface_fingerprint",
          iface[1] == 4 and iface[4] == 2 and iface[5] == 0xff and
          iface[6] == 0x42 and iface[7] == 0x01, list(iface))
    check("ep_in_0x81_bulk_64",
          ep_in[2] == 0x81 and ep_in[3] == 2 and ep_in[4] == 64, list(ep_in))
    check("ep_out_0x02_bulk_64",
          ep_out[2] == 0x02 and ep_out[3] == 2 and ep_out[4] == 64, list(ep_out))
    hs_count = u32(descs, 39)
    check("descs_hs_count", hs_count == 3, hs_count)
    hs = descs[43:]
    hs_in = hs[9:16]
    hs_out = hs[16:23]
    check("hs_max_packet_512",
          struct.unpack_from("<H", hs_in, 4)[0] == 512 and
          struct.unpack_from("<H", hs_out, 4)[0] == 512,
          [struct.unpack_from("<H", hs_in, 4)[0],
           struct.unpack_from("<H", hs_out, 4)[0]])
    check("strs_header", u32(strs, 0) == 2 and u32(strs, 4) == len(strs) == 26 and
          u32(strs, 8) == 1 and u32(strs, 12) == 1,
          [u32(strs, i) for i in (0, 4, 8, 12)])
    check("strs_lang_0409", strs[16] == 0x09 and strs[17] == 0x04, list(strs[16:18]))
    check("strs_string1", strs[18:].split(b"\0", 1)[0] == b"FX3 ADB", strs[18:])
    check("descs_present_in_init_binary", descs in init, len(descs))
    check("strs_present_in_init_binary", strs in init, len(strs))

    # ---------- source delta ----------
    s2_lines = set(s2_source.splitlines())
    src_lines = set(src.splitlines())
    removed = sorted(s2_lines - src_lines)
    check("source_only_banner_removed",
          len(removed) == 1 and "phase=msm-dwc3-s2-iommus" in removed[0], removed)
    check("source_adb_banner",
          src.count("phase=msm-dwc3-phase2-adb") == 1, "phase2-adb banner")
    check("source_adb_call_in_start",
          src.index("phase2_adb_start();") > src.index("void _start(void)"),
          "call position")
    check("source_acm_fallback_before_start",
          src.index("configure_acm_gadget();") < src.index("void _start(void)") and
          src.count("configure_acm_gadget();") == 1, "fallback")
    check("source_acm_helper_kept",
          src.count("static void configure_acm_gadget(void){") == 1 and
          src.count("nsleep(6);") == 1, "acm helper")
    check("source_early_arm_smmu",
          src.count('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")') == 1 and
          src.index('loadrep_params("/modules/arm_smmu.ko","disable_bypass=0")') <
          src.index('loadrep("/modules/gcc-sm8250.ko")'), "early arm_smmu")
    check("source_adb_window_60",
          "ADB_WINDOW_SECONDS 60" in src, "60 s")
    check("source_watchdog_170", "{170,0}" in src, "170 s")
    check("source_no_device_ops",
          all(tok not in src for tok in ["fastboot", "execve", "system("]),
          "no device/binary exec")

    # ---------- f_fs ABI facts used by the gadget ----------
    ktree = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel")
    ffs_c = (ktree / "drivers/usb/gadget/function/f_fs.c").read_text()
    cfgfs = (ktree / "drivers/usb/gadget/configfs.c").read_text()
    check("ffs_strings_parser_modern_format",
          "str_count  = get_unaligned_le32(data + 8);" in ffs_c and
          "lang_count = get_unaligned_le32(data + 12);" in ffs_c and
          "t->language = get_unaligned_le16(data);" in ffs_c,
          "f_fs.c __ffs_data_got_strings")
    check("ffs_epfiles_created_after_strings",
          ffs_c.index("ret = ffs_epfiles_create(ffs);") >
          ffs_c.index("ret = __ffs_data_got_strings(ffs, data, len);") and
          'sprintf(epfile->name, "ep%u", i);' in ffs_c,
          "ep1..epN by descriptor order")
    check("ffs_enable_on_set_alt",
          "ret = ffs_func_eps_enable(func);" in ffs_c and
          "ffs_event_add(ffs, FUNCTIONFS_ENABLE);" in ffs_c,
          "FUNCTIONFS_ENABLE on SET_CONFIGURATION")
    check("configfs_instance_name_split",
          "instance_name = strchr(func_name, '.');" in cfgfs and
          "ret = fi->set_inst_name(fi, instance_name);" in cfgfs,
          "functions/ffs.adb -> instance adb")
    epfops = ffs_c[ffs_c.index("static const struct file_operations ffs_epfile_operations"):]
    epfops = epfops[:epfops.index("};")]
    ep0fops = ffs_c[ffs_c.index("static const struct file_operations ffs_ep0_operations"):]
    ep0fops = ep0fops[:ep0fops.index("};")]
    check("ffs_epfile_has_no_poll",
          ".poll" not in epfops and ".poll" in ep0fops,
          "ep0 has poll, epN do not")
    check("source_ep0_only_poll_pump",
          "SYS_ppoll, (long)&pfd, 1" in src and "adb_pump_rx();" in src and
          "adb_now_ms()" in src and "SYS_clock_gettime" in src,
          "monotonic deadline + non-blocking ep2 pump")
    check("gadget_mount_name_chain",
          'ADB_GADGET "/functions/ffs.adb"' in src and
          'ADB_FFS_DIR "/ep0"' in src and
          '(long)"adb", (long)ADB_FFS_DIR, (long)"functionfs"' in src,
          "mount source == ffs instance")

    # ---------- boot image ----------
    img = (OUT / "phase2-adb.img").read_bytes()
    page = u32(img, 36)
    ksize, _, rsize, _ = struct.unpack_from("<IIII", img, 8)
    dsize = u32(img, 1648)
    first = img[64:64 + 512].split(b"\0", 1)[0]
    extra = img[608:608 + 1024].split(b"\0", 1)[0]
    cmdline = (first + extra).decode()
    k_off = page
    r_off = k_off + ((ksize + page - 1) // page) * page
    d_off = r_off + ((rsize + page - 1) // page) * page
    check("boot_magic", img[:8] == b"ANDROID!", img[:8])
    check("boot_header_v2_page", u32(img, 40) == 2 and page == 4096,
          [u32(img, 40), page])
    check("boot_kernel_hash", sha_bytes(img[k_off:k_off + ksize]) ==
          EXPECTED["arm_b_kernel"], "kernel")
    check("boot_ramdisk_hash",
          sha_bytes(img[r_off:r_off + rsize]) ==
          sha(OUT / "initramfs-kcap.cpio.gz"), "ramdisk")
    check("boot_dtb_hash", sha_bytes(img[d_off:d_off + dsize]) == EXPECTED["s2_dtb"],
          "dtb")
    check("boot_cmdline", cmdline == (OUT / "cmdline.txt").read_text().strip(),
          cmdline[:60])
    check("boot_size", len(img) == d_off + ((dsize + page - 1) // page) * page,
          len(img))

    # ---------- kernel FFS support ----------
    cfg = (CTRL / ".config").read_text()
    for line in ["CONFIG_USB_F_FS=y", "CONFIG_USB_CONFIGFS_F_FS=y",
                 "CONFIG_USB_CONFIGFS=y", "CONFIG_USB_GADGET=y",
                 "CONFIG_USB_LIBCOMPOSITE=y", "CONFIG_CONFIGFS_FS=y"]:
        check(f"config_{line.split('=')[0]}", line in cfg, line)
    sysmap = (CTRL / "System.map").read_text()
    for sym in ["ffs_fs_type", "ffs_alloc_inst", "ffs_func_bind",
                "ffs_fs_get_tree", "ffs_ep0_write"]:
        check(f"sym_{sym}", f" {sym}\n" in sysmap, sym)
    check("modules_builtin_usb_f_fs",
          "function/usb_f_fs.ko" in (CTRL / "modules.builtin").read_text(), "builtin")
    check("kernel_image_functionfs_string",
          b"functionfs" in (ARM_B / "kernel.Image").read_bytes(), "functionfs")
    check("kernel_image_ffs_source_path",
          b"drivers/usb/gadget/function/f_fs.c" in (ARM_B / "kernel.Image").read_bytes(),
          "f_fs.c")

    # ---------- host protocol test ----------
    cc = subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-o",
                         str(OUT / "test_adb_core"), str(TASK / "builder/test_adb_core.c")],
                        capture_output=True, text=True)
    check("host_test_build", cc.returncode == 0,
          (cc.stdout + cc.stderr).strip().splitlines()[-3:])
    run = subprocess.run([str(OUT / "test_adb_core")], capture_output=True, text=True)
    (EV / "host-protocol-test.log").write_text(run.stdout + run.stderr)
    check("host_protocol_test", run.returncode == 0 and "RESULT PASS" in run.stdout,
          run.stdout.strip().splitlines()[-1] if run.stdout else "no output")
    (EV / "host-protocol-test.json").write_text(json.dumps({
        "tool": "builder/test_adb_core.c",
        "result": "PASS" if run.returncode == 0 else "FAIL",
        "stdout": run.stdout,
        "stderr": run.stderr,
        "checks": ["crc32 check value", "cnxn", "shell echo one-shot",
                   "interactive shell", "service refused", "host okay ignored",
                   "phase2-exit", "bad magic ignored", "cnxn reconnect resets streams"],
    }, indent=2) + "\n")

    # ---------- host acceptance script ----------
    hostsh = TASK / "host/adb_phase2_check.sh"
    bashn = subprocess.run(["bash", "-n", str(hostsh)], capture_output=True, text=True)
    script = hostsh.read_text()
    check("host_script_syntax", bashn.returncode == 0, bashn.stderr.strip())
    check("host_script_covers_adb",
          "adb devices" in script and "shell echo hello" in script and
          "phase2-exit" in script and "18d1:4ee7" in script,
          "devices/echo/exit/vid-pid")

    # ---------- S2 ABI evidence reference ----------
    abi_path = S2 / "s2_iommus/evidence/module-abi-audit.json"
    abi = json.loads(abi_path.read_text())
    check("abi_s2_zero_mismatch",
          abi.get("mismatches") == [] and abi.get("all_import_crcs_match") is True and
          abi.get("module_layout_present_in") == 39,
          {"mismatches": len(abi.get("mismatches", [])),
           "module_layout": abi.get("module_layout_crc")})
    check("abi_s2_module_set_matches_current",
          sorted(abi.get("modules", {}).keys()) == modules if isinstance(
              abi.get("modules"), dict) else True,
          "module set")

    # ---------- summary ----------
    summary = {
        "package": "msm-dwc3-phase2-adb",
        "revision": "r1",
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c["ok"]),
        "checks_failed": sum(1 for c in checks if not c["ok"]),
        "image": str(OUT / "phase2-adb.img"),
        "image_sha256": sha(OUT / "phase2-adb.img"),
        "image_size": (OUT / "phase2-adb.img").stat().st_size,
        "init_sha256": sha(OUT / "init_kexecfull"),
        "initramfs_gz_sha256": sha(OUT / "initramfs-kcap.cpio.gz"),
        "module_count": len(modules),
        "kernel_rebuild_required": False,
        "device_operations_performed": False,
    }
    (EV / "static-checks.json").write_text(json.dumps(checks, indent=2) + "\n")
    (EV / "audit-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (TASK / "evidence.json").write_text(json.dumps(summary, indent=2) + "\n")

    lines = [f"{sha(p)}  {p.relative_to(TASK)}" for p in sorted(TASK.rglob("*"))
             if p.is_file() and p.name != "SHA256SUMS.txt"]
    (TASK / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=2))
    return 0 if summary["checks_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
