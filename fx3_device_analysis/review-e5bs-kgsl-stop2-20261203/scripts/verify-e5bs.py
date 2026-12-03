#!/usr/bin/env python3
"""Independent offline verification for E5BS-kona-kgsl-stop2.img.

This script deliberately re-checks the packed image rather than trusting the
packer: payload identity versus E5BO/E5BM/E5BJ/E5BH, exact cmdline identity,
exact CPIO deltas, 71-module count, msm_kgsl ABI, compiled parameter defaults,
source-level override removal, gate result, and ALLOW_RUN hash consistency.
"""

import re
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

D = Path(__file__).resolve().parents[1]
R = D.parent
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))

IMAGE = D / "E5BS-kona-kgsl-stop2.img"
BO_IMAGE = R / "review-e5bo-kgsl-zapstop-20261203/E5BO-kona-kgsl-zapstop.img"
BM_IMAGE = R / "review-e5bm-display-kgsl-stage-20261203/E5BM-display-kgsl-stage.img"
BH_IMAGE = R / "review-e5bh-display-diag-dbv-20261203/E5BH-display-diag-dbv.img"
BJ_IMAGE = R / "review-e5bj-display-gpu-20261203/E5BJ-display-gpu.img"
E5BO_HELPER_SHA = "8970747818715372e4209bed2ebc86eed1eb73271f24158f63527a028b49b474"
KGSL = b"lib/modules/5.15/msm_kgsl.ko"
HELPER = b"fx3-drm-test"
OPTIONS = b"lib/modules/5.15/modules.options"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def versions(blob):
    with tempfile.NamedTemporaryFile(suffix=".ko") as f:
        f.write(blob)
        f.flush()
        out = subprocess.check_output(["modprobe", "--dump-modversions", f.name], text=True)
    return {parts[1]: parts[0] for parts in map(str.split, out.splitlines()) if len(parts) == 2}


def vermagic(blob):
    with tempfile.NamedTemporaryFile(suffix=".ko") as f:
        f.write(blob)
        f.flush()
        return subprocess.check_output(["modinfo", "-F", "vermagic", f.name], text=True).strip()


def cstring(blob, offset):
    return blob[offset:blob.index(b"\0", offset)].decode("utf-8", "replace")


def elf_int(blob, name):
    require(blob[:6] == b"\x7fELF\x02\x01", "not a little-endian ELF64 object")
    require(struct.unpack_from("<H", blob, 16)[0] == 1, "not an ET_REL object")
    shoff = struct.unpack_from("<Q", blob, 0x28)[0]
    shentsize = struct.unpack_from("<H", blob, 0x3A)[0]
    shnum = struct.unpack_from("<H", blob, 0x3C)[0]
    shstrndx = struct.unpack_from("<H", blob, 0x3E)[0]
    sections = []
    for index in range(shnum):
        fields = struct.unpack_from("<IIQQQQIIQQ", blob, shoff + index * shentsize)
        sections.append({"name_off": fields[0], "type": fields[1], "offset": fields[4],
                         "size": fields[5], "link": fields[6], "entsize": fields[9]})
    shstr = sections[shstrndx]
    for sec in sections:
        sec["name"] = cstring(blob, shstr["offset"] + sec["name_off"])
    symtab = next(sec for sec in sections if sec["type"] == 2 and sec["entsize"] == 24)
    strtab = sections[symtab["link"]]
    for pos in range(symtab["offset"], symtab["offset"] + symtab["size"], 24):
        st_name, _info, _other, st_shndx, st_value, st_size = struct.unpack_from("<IBBHQQ", blob, pos)
        if not st_name or cstring(blob, strtab["offset"] + st_name) != name:
            continue
        sec = sections[st_shndx]
        require(st_size == 4, f"{name}: expected 4-byte integer")
        if sec["type"] == 8:
            return 0, sec["name"]
        return int.from_bytes(blob[sec["offset"] + st_value:sec["offset"] + st_value + 4],
                              "little", signed=True), sec["name"]
    raise AssertionError(f"symbol {name} not found")


def main():
    e5bs_bytes = IMAGE.read_bytes()
    e5bo_bytes = BO_IMAGE.read_bytes()
    e5bm_bytes = BM_IMAGE.read_bytes()
    e5bs = BUILD["unpack"](e5bs_bytes)
    e5bo = BUILD["unpack"](e5bo_bytes)
    e5bm = BUILD["unpack"](e5bm_bytes)
    e5bh = BUILD["unpack"](BH_IMAGE.read_bytes())
    e5bj = BUILD["unpack"](BJ_IMAGE.read_bytes())

    require(e5bs["kernel"] == e5bo["kernel"] == e5bm["kernel"] == e5bj["kernel"] == e5bh["kernel"],
            "kernel Image mismatch")
    require(e5bs["dtb"] == e5bo["dtb"] == e5bm["dtb"] == e5bj["dtb"], "DTB mismatch")

    cmd_br = BUILD["cmdline_fields"](e5bs_bytes)
    cmd_bo = BUILD["cmdline_fields"](e5bo_bytes)
    cmd_bm = BUILD["cmdline_fields"](e5bm_bytes)
    require(cmd_br == cmd_bo, "E5BS cmdline is not byte-identical to E5BO")
    require(cmd_bo[0] == cmd_bm[0], "E5BO primary cmdline[512] changed from E5BM")
    require(cmd_bo[1] == cmd_bm[1] + b" panic=5",
            f"E5BO extra cmdline delta is not exactly ' panic=5': {cmd_bo[1]!r} vs {cmd_bm[1]!r}")
    tokens = (cmd_br[0] + cmd_br[1]).split()
    for token in (b"panic=5", b"reboot=panic_warm", b"printk.devkmsg=on", b"log_buf_len=16M",
                  b"firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image"):
        require(token in tokens, f"missing cmdline token {token.decode()}")
    require(not any(token.startswith(b"msm_kgsl.") for token in tokens),
            "kernel cmdline contains an msm_kgsl parameter override")

    m_br = BUILD["blob_map"](e5bs["ramdisk"])
    m_bo = BUILD["blob_map"](e5bo["ramdisk"])
    m_bm = BUILD["blob_map"](e5bm["ramdisk"])
    changed_vs_bo = sorted(k for k in (set(m_br) | set(m_bo)) if m_br.get(k) != m_bo.get(k))
    changed_vs_bm = sorted(k for k in (set(m_br) | set(m_bm)) if m_br.get(k) != m_bm.get(k))
    require(changed_vs_bo == [KGSL], f"unexpected CPIO changes versus E5BO: {changed_vs_bo}")
    require(changed_vs_bm == [HELPER, KGSL], f"unexpected CPIO changes versus E5BM: {changed_vs_bm}")

    mods_br = sorted(k for k in m_br if k.startswith(b"lib/modules/5.15/") and k.endswith(b".ko"))
    require(len(mods_br) == 71, f"expected 71 modules, got {len(mods_br)}")
    require(all(m_br[k] == m_bm[k] == m_bo[k] for k in mods_br if k != KGSL),
            "module other than msm_kgsl.ko changed")
    require(m_br[OPTIONS] == m_bm[OPTIONS] == m_bo[OPTIONS], "modules.options changed")
    require(b"msm_kgsl" not in m_br[OPTIONS], "modules.options contains an msm_kgsl override")
    helper_blob = m_br[HELPER]
    require(helper_blob == m_bo[HELPER], "fx3-drm-test is not byte-identical to E5BO")
    require(BUILD["digest"](helper_blob) == E5BO_HELPER_SHA,
            "fx3-drm-test hash is not the E5BO helper hash")
    require(b"data/local/tmp/fx3_kgsl_stage" not in helper_blob,
            "packed helper contains legacy fx3_kgsl_stage path")
    require(b"data/local/tmp/fx3_kgsl_wdt_sec" not in helper_blob,
            "packed helper contains legacy fx3_kgsl_wdt_sec path")
    require(b"kgsl_override_removed" in helper_blob,
            "packed helper lacks E5BO override-removed marker")

    old_versions = versions(m_bm[KGSL])
    bo_versions = versions(m_bo[KGSL])
    new_versions = versions(m_br[KGSL])
    require(old_versions == bo_versions == new_versions,
            "msm_kgsl __versions symbol/CRC set differs from E5BM/E5BO")
    require(vermagic(m_br[KGSL]) == vermagic(m_bm[KGSL]) == vermagic(m_bo[KGSL]),
            "msm_kgsl vermagic differs from E5BM/E5BO")

    stop, stop_sec = elf_int(m_br[KGSL], "fx3_kgsl_stop_stage")
    wdt, wdt_sec = elf_int(m_br[KGSL], "fx3_kgsl_wdt_sec")
    require(stop == 2, f"packed fx3_kgsl_stop_stage default is {stop}, not 2")
    require(wdt == 0, f"packed fx3_kgsl_wdt_sec default is {wdt}, not 0")

    probe_patch = (D / "patches/0002-kgsl-e5bm-stage-probe.patch").read_text()
    require('fx3_kgsl_stage_enter(1, "rb_ucode_gmu_init")' in probe_patch,
            "the unchanged probe does not label stage 1 as rb_ucode_gmu_init")
    require('fx3_kgsl_stage_enter(2, "gmu_gdsc_clks")' in probe_patch,
            "the unchanged probe does not label stage 2 as gmu_gdsc_clks")
    defaults_patch = (D / "patches/0003-kgsl-e5bs-compiled-defaults.patch").read_text()
    require("int fx3_kgsl_stop_stage = 2;" in defaults_patch,
            "E5BS compiled-defaults patch does not set stop_stage=2")
    require("int fx3_kgsl_wdt_sec = 0;" in defaults_patch,
            "E5BS compiled-defaults patch does not set wdt_sec=0")

    source = (D / "src/fx3-e5bo-zapstop.c").read_text()
    require("data/local/tmp/fx3_kgsl_stage" not in source, "legacy stage file path still present")
    require("data/local/tmp/fx3_kgsl_wdt_sec" not in source, "legacy watchdog file path still present")
    require("apply_kgsl_param_file" not in source, "legacy apply function still present")
    require(not re.search(r"write_attr\s*\([^;]*KGSL_PARAMS", source),
            "helper source contains a direct KGSL sysfs write")

    gate = (D / "offline-gate.txt").read_text()
    require("RESULT PASS" in gate, "offline gate is not PASS")
    require("ramdisk modules: 71" in gate, "offline gate did not count 71 modules")
    require("crc_mismatch=0 unresolved=0" in gate, "offline gate CRC/unresolved check is not clean")

    digest = BUILD["digest"](e5bs_bytes)
    allow = (D / "ALLOW_RUN").read_text()
    require(digest in allow, "ALLOW_RUN does not name the packed image SHA256")
    sums = (D / "SHA256SUMS").read_text()
    require(f"{digest}  {IMAGE.name}" in sums, "SHA256SUMS does not name the packed image SHA256")

    print("PASS kernel Image byte-identical to E5BO/E5BM/E5BJ/E5BH")
    print("PASS GPU DTB byte-identical to E5BO/E5BM/E5BJ")
    print("PASS complete cmdline byte-identical to E5BO; E5BM delta remains exactly ' panic=5'")
    print("PASS firmware_class path, panic=5, reboot=panic_warm, printk.devkmsg=on and log_buf_len=16M preserved/present")
    print("PASS CPIO delta vs E5BO is strictly lib/modules/5.15/msm_kgsl.ko")
    print("PASS CPIO delta vs E5BM is strictly fx3-drm-test and lib/modules/5.15/msm_kgsl.ko")
    print("PASS 71-module set intact; msm_drm.ko and the other 70 modules byte-identical to E5BO/E5BM")
    print(f"PASS msm_kgsl ABI identical to E5BM/E5BO ({len(new_versions)} import CRCs, vermagic identical)")
    print(f"PASS compiled defaults in packed module: stop_stage={stop} ({stop_sec}), wdt_sec={wdt} ({wdt_sec})")
    print("PASS probe numbering unchanged: stage 1=rb_ucode_gmu_init, stage 2=gmu_gdsc_clks")
    print("PASS helper byte-identical to E5BO; legacy /data KGSL override absent in source and packed binary")
    print("PASS offline gate RESULT PASS, ALLOW_RUN and SHA256SUMS image hash consistent")


if __name__ == "__main__":
    main()
