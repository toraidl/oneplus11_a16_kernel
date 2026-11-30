#!/usr/bin/env python3
"""Offline audit of the phase-2 candidate image.

  * boot header v2 self-consistency + per-segment hashes
  * module ABI: every versioned import resolved with a matching CRC against
    the pinned kernel/peer Module.symvers, module_layout, vermagic
  * static content checks: DTB facts, init markers, no dwc3-no-pullup
  * determinism: rebuild and compare the three artifact hashes

No device access; everything is read from the build outputs.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
OUT = TASK / "candidate"
EV = OUT / "evidence"

KERNEL_SYMVERS = Path("/home/bruce/kernel_build/fx3_device_analysis/"
                      "arm_smmu-breadcrumb-20261129/kernel/Module.symvers")
PEER_SYMVERS = Path("/home/bruce/kernel_build/fx3_device_analysis/"
                    "adc5-channel-repair-20261129/build/kbuild-out/Module.symvers")
S2 = TASK.parent / "s2-iommus-20261130/s2_iommus"

sys.path.insert(0, str(TASK / "tools"))
from build_phase2 import parse_newc  # noqa: E402


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load_symvers(p):
    d = {}
    for line in p.read_text().splitlines():
        f = line.split()
        if len(f) >= 4:
            d[f[1]] = int(f[0], 16)
    return d


def modversions(path):
    r = subprocess.run(["modprobe", "--dump-modversions", str(path)],
                       capture_output=True, text=True)
    out = {}
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2:
            out[parts[1]] = int(parts[0], 16)
    return out


def main() -> int:
    EV.mkdir(parents=True, exist_ok=True)
    checks = {}
    image = OUT / "phase2-icc.img"
    blob = image.read_bytes()

    # ---- boot header ----
    checks["boot_magic"] = blob[:8] == b"ANDROID!"
    import struct
    ksize, kaddr, rsize, raddr = struct.unpack_from("<IIII", blob, 8)
    page = struct.unpack_from("<I", blob, 36)[0]
    hdrver = struct.unpack_from("<I", blob, 40)[0]
    dsize = struct.unpack_from("<I", blob, 1648)[0]
    checks["page_4096"] = page == 4096
    checks["header_v2"] = hdrver == 2
    checks["sizes_match_files"] = (
        ksize == (OUT / "kernel.Image").stat().st_size and
        rsize == (OUT / "initramfs-kcap.cpio.gz").stat().st_size and
        dsize == (OUT / "dtb-v3e.dtb").stat().st_size)
    checks["image_size_consistent"] = len(blob) == (
        page + (ksize + page - 1) // page * page +
        (rsize + page - 1) // page * page +
        (dsize + page - 1) // page * page)

    def seg(off, size):
        start = page
        return blob[start:start + size]

    kseg = blob[page:page + ksize]
    rstart = page + (ksize + page - 1) // page * page
    rseg = blob[rstart:rstart + rsize]
    dstart = rstart + (rsize + page - 1) // page * page
    dseg = blob[dstart:dstart + dsize]
    checks["kernel_segment_hash"] = sha(kseg) == sha((OUT / "kernel.Image").read_bytes())
    checks["ramdisk_segment_hash"] = sha(rseg) == sha((OUT / "initramfs-kcap.cpio.gz").read_bytes())
    checks["dtb_segment_hash"] = sha(dseg) == sha((OUT / "dtb-v3e.dtb").read_bytes())

    # ---- initramfs ----
    rows = parse_newc(gzip.decompress((OUT / "initramfs-kcap.cpio.gz").read_bytes()))
    mods = {r["name"]: r["data"] for r in rows
            if r["name"].startswith("modules/") and r["name"].endswith(".ko")}
    checks["module_count_41"] = len(mods) == 41
    checks["no_dwc3_no_pullup"] = "modules/dwc3-no-pullup.ko" not in mods
    checks["qnoc_qos_present"] = "modules/qnoc-qos.ko" in mods
    checks["qnoc_kona_present"] = "modules/qnoc-kona.ko" in mods
    checks["arm_smmu_pinned"] = sha(mods["modules/arm_smmu.ko"]) == \
        "926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86"
    checks["kernel_identical_to_s2"] = sha((OUT / "kernel.Image").read_bytes()) == \
        sha((S2 / "kernel.Image").read_bytes())
    checks["cmdline_identical_to_s2"] = sha((OUT / "cmdline.txt").read_bytes()) == \
        sha((S2 / "cmdline.txt").read_bytes())

    init = next(r["data"] for r in rows if r["name"] == "init")
    # NOTE: clang inlines addstr()/addfile() and materialises known-length
    # string literals from constants that the constant-merging pass is free to
    # split, so long markers are NOT contiguous in .rodata (the accepted S2
    # binary behaves the same and still printed FX3S2: dt_ssusb_iommus= at
    # runtime).  Binary checks therefore use the tokens that must exist as
    # real .rodata strings (module paths, sysfs paths) plus short markers,
    # and the exact literals are asserted on the generated C source.
    for needle, key in [
        (b"FX3P2", "init_icc_marker"),
        (b"/modules/qnoc-qos.ko", "init_qnoc_qos"),
        (b"/modules/qnoc-kona.ko", "init_qnoc_kona"),
        (b"FX3S2", "init_s2_marker_kept"),
        (b"FX3S1", "init_early_smmu_kept"),
        (b"gadget_pullup=real", "init_pullup_real"),
    ]:
        checks[key] = needle in init
    checks["init_no_no_pullup"] = b"no-pullup" not in init and b"no_pullup" not in init
    src_c = (OUT / "init_kexecfull.c").read_text()
    checks["init_source_marker"] = 'FX3P2: icc_providers_bound=' in src_c
    checks["init_source_qnoc_order"] = (
        src_c.index('loadrep("/modules/qnoc-qos.ko");') <
        src_c.index('loadrep("/modules/qnoc-kona.ko");') <
        src_c.index('loadrep("/modules/dwc3-msm.ko");'))
    checks["init_source_early_block"] = (
        src_c.index("FX3S1: early_arm_smmu before_gcc=1") <
        src_c.index('loadrep("/modules/gcc-sm8250.ko");'))

    # ---- module ABI ----
    kern = load_symvers(KERNEL_SYMVERS)
    peer = load_symvers(PEER_SYMVERS)
    abi = {"modules": {}, "mismatches": 0, "untracked": 0, "checked": 0}
    for name, data in sorted(mods.items()):
        tmp = Path("/tmp/opencode/p2_" + Path(name).name)
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(data)
        mv = modversions(tmp)
        bad, untracked = [], []
        for sym, crc in mv.items():
            if sym == "module_layout":
                continue
            abi["checked"] += 1
            if sym in kern:
                if kern[sym] != crc:
                    bad.append([sym, hex(crc), hex(kern[sym])])
            elif sym in peer:
                if peer[sym] != crc:
                    bad.append([sym, hex(crc), hex(peer[sym])])
            else:
                untracked.append(sym)
        abi["modules"][name] = {
            "imports": len(mv),
            "module_layout": hex(mv.get("module_layout", 0)),
            "mismatches": bad,
            "untracked": untracked,
        }
        abi["mismatches"] += len(bad)
        abi["untracked"] += len(untracked)
    checks["abi_zero_mismatch"] = abi["mismatches"] == 0
    checks["abi_zero_untracked"] = abi["untracked"] == 0
    checks["abi_module_layout"] = all(
        m["module_layout"] == "0x222dd63" for m in abi["modules"].values())
    (EV / "module-abi-audit.json").write_text(json.dumps(abi, indent=2) + "\n")

    # ---- DTB facts (structural diff is produced by tools/verify_dtb.py) ----
    diff = json.loads((TASK / "dtb/diff-vs-s2.json").read_text())
    checks["dtb_diff_clean"] = all(diff["checks"].values())

    # ---- determinism ----
    before = {"img": sha(image.read_bytes()),
              "cpio": sha((OUT / "initramfs-kcap.cpio").read_bytes()),
              "gz": sha((OUT / "initramfs-kcap.cpio.gz").read_bytes()),
              "init": sha((OUT / "init_kexecfull").read_bytes())}
    r = subprocess.run([sys.executable, str(TASK / "tools/build_phase2.py")],
                       capture_output=True, text=True)
    after = {"img": sha(image.read_bytes()),
             "cpio": sha((OUT / "initramfs-kcap.cpio").read_bytes()),
             "gz": sha((OUT / "initramfs-kcap.cpio.gz").read_bytes()),
             "init": sha((OUT / "init_kexecfull").read_bytes())}
    checks["deterministic_rebuild"] = (r.returncode == 0 and before == after)

    report = {
        "image": str(image),
        "image_sha256": before["img"],
        "image_size": image.stat().st_size,
        "initramfs_cpio_sha256": before["cpio"],
        "initramfs_cpio_gz_sha256": before["gz"],
        "init_binary_sha256": before["init"],
        "abi": {k: abi[k] for k in ("mismatches", "untracked", "checked")},
        "checks": checks,
        "failed": [k for k, v in checks.items() if not v],
    }
    (EV / "static-checks.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not report["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
