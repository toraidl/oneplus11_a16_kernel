#!/usr/bin/env python3
"""Stage-1 heavy-integration ABI manifest generator (offline).
Reads the staged ELFs + build logs and writes ABI-MANIFEST.md.
Run from the stage1 work dir after build-modules.sh goes green.
"""
import gzip
import hashlib
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

W = Path(__file__).resolve().parent
ROOT = Path("/home/bruce/kernel_build")
GATE = runpy.run_path(str(ROOT / "fx3_device_analysis/review-r47-qseecom-module-20261201/tools/offline-gate.py"))
E5D9 = ROOT / "fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/E5D9-kona-display-apriv-bracket.img"
OUT = Path("/tmp/e5d9-v8-kernel-out")

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def modinfo(field, ko):
    out = subprocess.run(["modinfo", "-F", field, str(ko)],
                         capture_output=True, text=True, check=True).stdout
    return out.strip().splitlines()

def main():
    lines = []
    lines.append("# Stage-1 ABI manifest (heavy integration)")
    lines.append("")
    lines.append("Pinned tree: `/tmp/e5d9-v8-kernel-out`")
    lines.append(f"- kernel.release: {Path(OUT/'include/config/kernel.release').read_text().strip()}")
    lines.append(f"- vmlinux SHA-256: {sha(OUT/'vmlinux')}")
    kexp, kcrc = GATE["symbols"](str(OUT / "vmlinux"))
    lines.append(f"- vmlinux exports: {len(kexp)}")
    lines.append("")
    lines.append("## Provider symvers (KBUILD_EXTRA_SYMBOLS, in order)")
    for s in ["review-r47-qseecom-module-20261201/qcom-scm.Module.symvers",
              "review-r47-qseecom-module-20261201/qseecom.Module.symvers",
              "provider-peers.symvers (stage1 copy of E5D8 work file)",
              "review-e5bt-kgsl-securefix-20261203/work/secure-buffer/Module.symvers"]:
        p = ROOT / "fx3_device_analysis" / s if not s.startswith("provider") else W / "provider-peers.symvers"
        lines.append(f"- {s}: sha256={sha(p)} lines={sum(1 for _ in open(p))}")
    lines.append("")
    # ramdisk provider exports
    blob = E5D9.read_bytes()
    page, = struct.unpack_from("<I", blob, 36)
    ksize, rsize = struct.unpack_from("<I", blob, 8)[0], struct.unpack_from("<I", blob, 16)[0]
    start = page + ((ksize + page - 1) & ~(page - 1))
    raw = blob[start:start + rsize]
    magic = b"#BOOTCONFIG\n"
    footer = len(raw) - len(magic) - 8
    size, chk = struct.unpack_from("<II", raw, footer)
    files = GATE["newc"](gzip.decompress(raw[:footer - size]))
    kos = {n[len(b"lib/modules/5.15/"):].decode(): d
           for n, d in files.items()
           if n.startswith(b"lib/modules/5.15/") and n.endswith(b".ko")}
    modexp, modcrc = {}, {}
    for name, data in kos.items():
        with tempfile.NamedTemporaryFile(suffix=".ko") as t:
            t.write(data)
            t.flush()
            e, c = GATE["symbols"](t.name)
        for s in e:
            modexp[s] = name
            modcrc[s] = c[s]
    lines.append(f"Ramdisk reference: E5D9 image, {len(kos)} modules parsed, "
                 f"{len(modexp)} module exports.")
    lines.append("")
    for ko_rel, title in [("elf/camera.ko", "camera.ko"),
                          ("elf/camcc-sm8250.ko", "camcc-sm8250.ko")]:
        ko = W / ko_rel
        data = ko.read_bytes()
        versions = GATE["versions"](data)
        with tempfile.NamedTemporaryFile(suffix=".ko") as t:
            t.write(data)
            t.flush()
            exports, ecrc = GATE["symbols"](t.name)
        lines.append(f"## {title}")
        lines.append(f"- path: `{ko}`")
        lines.append(f"- SHA-256: {sha(ko)}")
        lines.append(f"- size: {len(data)} bytes")
        lines.append(f"- name: {modinfo('name', ko)[0]}")
        lines.append(f"- vermagic: {modinfo('vermagic', ko)[0]}")
        lines.append(f"- depends: {modinfo('depends', ko)[0]}")
        aliases = modinfo("alias", ko)
        lines.append(f"- aliases: {len(aliases)} entries")
        for a in aliases[:8]:
            lines.append(f"  - {a}")
        if len(aliases) > 8:
            lines.append(f"  - ... ({len(aliases) - 8} more)")
        lines.append(f"- __versions imports: {len(versions)}")
        bad, unres = [], []
        owners = {}
        for s, c in versions:
            if s == "module_layout":
                owners[s] = "vmlinux(special)"
                continue
            if s in kcrc:
                owners[s] = "vmlinux"
                if kcrc[s] != c:
                    bad.append((s, c, kcrc[s]))
            elif s in modcrc:
                owners[s] = modexp[s]
                if modcrc[s] != c:
                    bad.append((s, c, modcrc[s]))
            else:
                unres.append(s)
        from collections import Counter
        lines.append(f"- owner histogram: {dict(Counter(owners.values()))}")
        lines.append(f"- CRC mismatches vs pinned vmlinux + E5D9 ramdisk ELFs: {bad}")
        lines.append(f"- unresolved: {unres}")
        lines.append(f"- non-vmlinux imports (symbol, recorded CRC, ramdisk owner):")
        for s, c in sorted(versions):
            if s in kcrc or s == "module_layout":
                continue
            lines.append(f"  - {s} 0x{c:08x} {modexp.get(s, '?')}")
        lines.append(f"- exports: {len(exports)}")
        for s in sorted(exports)[:10]:
            lines.append(f"  - {s} 0x{ecrc[s]:08x}")
        if len(exports) > 10:
            lines.append(f"  - ... ({len(exports) - 10} more; full list via llvm-nm)")
        lines.append("")
    lines.append("## Dependency / load-order rows (for modules.dep)")
    lines.append("- camcc-sm8250.ko: clk-qcom.ko  (direct owner of all 17 "
                 "non-vmlinux imports; OF suppliers need no symbol edge)")
    lines.append("- camera.ko: qcom-scm.ko qcom_iommu_util.ko clk-qcom.ko "
                 "mem_buf_dev.ko  (direct owners of the 9 non-vmlinux imports)")
    lines.append("- OF/DTS suppliers with no imported-symbol edge (enforce "
                 "earlier order in modules.load independently): qnoc-kona "
                 "(ICC provider), arm_smmu (apps SMMU), gcc-sm8250, "
                 "regulators/RPMh/TLMM/pinctrl, camcc-sm8250 before camera.")
    lines.append("")
    lines.append("## GDSC single-owner review (CAMCC)")
    lines.append("- Staged `camcc/camcc-sm8250.c`: legacy `cam_cc_sm8250_desc` "
                 "keeps `.gdscs/.num_gdscs` for `qcom,sm8250-camcc`; new "
                 "`cam_cc_sm8250_kona_v2_desc` (selected by "
                 "`of_device_is_compatible(..., \"qcom,camcc-kona-v2\")` in "
                 "`qcom_cc_map`, `qcom_cc_runtime_init`, "
                 "`qcom_cc_really_probe`, `qcom_cc_sync_state`) omits both. "
                 "The E5D9 ramdisk `gdsc-regulator.ko` remains the sole "
                 "registrant of titan_top/ife_0/ife_1 GDSCs as regulators.")
    (W / "ABI-MANIFEST.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {W/'ABI-MANIFEST.md'}")

if __name__ == "__main__":
    main()
