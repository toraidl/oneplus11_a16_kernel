#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Gate G-LKM-1 offline static & ABI verifier for SM8250 5.15 KernelSU LKM."""

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

EXPECTED_VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
EXPECTED_MODULE_LAYOUT_CRC = 0x0222DD63
MAX_STRIPPED_KO_BYTES = 1_572_864  # 1.5 MiB
FROZEN_KDIR_MAX_EPOCH = 1796515200.0  # 2026-12-06 00:00:00 UTC (out-control built 2026-12-05)

DEFAULT_REPO = Path("/home/bruce/kernel_build")
DEFAULT_KO = DEFAULT_REPO / "sm8250_ksu_lkm/out/kernelsu.stripped.ko"
DEFAULT_RAW_KO = DEFAULT_REPO / "sm8250_ksu_lkm/out/kernelsu.ko"
DEFAULT_SYMVERS = DEFAULT_REPO / "fx3_device_analysis/review-ksu-20261205/impl/vmlinux.symvers-control-noksu"
DEFAULT_SYSMAP = DEFAULT_REPO / "fx3_device_analysis/review-ksu-20261205/impl/System.map-control-noksu"
DEFAULT_KDIR = DEFAULT_REPO / "fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-control"
DEFAULT_PIN = DEFAULT_REPO / "sm8250_ksu_lkm/upstream/PIN.txt"
DEFAULT_CLANG_BIN = DEFAULT_REPO / "oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin"
DEFAULT_OUT_JSON = DEFAULT_REPO / "sm8250_ksu_lkm/out/verify-lkm.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pin(path: Path) -> dict[str, str]:
    pin: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        pin[k.strip()] = v.strip()
    return pin


def parse_elf64_sections_and_syms(blob: bytes) -> dict:
    if blob[:4] != b"\x7fELF" or blob[4] != 2 or blob[5] != 1:
        raise ValueError("Not a valid 64-bit little-endian ELF")
    e_type, e_machine = struct.unpack_from("<HH", blob, 16)
    e_shoff = struct.unpack_from("<Q", blob, 40)[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 58)

    shdrs = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh = struct.unpack_from("<IIQQQQIIQQ", blob, off)
        shdrs.append({
            "index": i,
            "sh_name": sh[0],
            "sh_type": sh[1],
            "sh_flags": sh[2],
            "sh_addr": sh[3],
            "sh_offset": sh[4],
            "sh_size": sh[5],
            "sh_link": sh[6],
            "sh_info": sh[7],
            "sh_addralign": sh[8],
            "sh_entsize": sh[9],
        })

    shstr_sh = shdrs[e_shstrndx]
    shstr = blob[shstr_sh["sh_offset"] : shstr_sh["sh_offset"] + shstr_sh["sh_size"]]

    def cstr(buf: bytes, start: int) -> str:
        end = buf.find(b"\x00", start)
        return buf[start:end].decode("utf-8", errors="replace") if end != -1 else buf[start:].decode("utf-8", errors="replace")

    sections: dict[str, dict] = {}
    for sh in shdrs:
        name = cstr(shstr, sh["sh_name"])
        sh["name"] = name
        sections[name] = sh

    # Parse SHT_SYMTAB (type == 2)
    defined_syms: dict[str, dict] = {}
    undef_syms: list[str] = []
    symtab_sh = next((s for s in shdrs if s["sh_type"] == 2), None)
    if symtab_sh is not None:
        strtab_sh = shdrs[symtab_sh["sh_link"]]
        strtab = blob[strtab_sh["sh_offset"] : strtab_sh["sh_offset"] + strtab_sh["sh_size"]]
        entsize = symtab_sh["sh_entsize"] or 24
        count = symtab_sh["sh_size"] // entsize
        for idx in range(1, count):
            st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack_from(
                "<IBBHQQ", blob, symtab_sh["sh_offset"] + idx * entsize
            )
            if st_name == 0:
                continue
            name = cstr(strtab, st_name)
            if not name:
                continue
            if st_shndx == 0:
                undef_syms.append(name)
            else:
                defined_syms[name] = {
                    "bind": st_info >> 4,
                    "type": st_info & 0xF,
                    "shndx": st_shndx,
                    "value": st_value,
                    "size": st_size,
                }

    # Parse __versions (64-byte entries: u64 crc + char[56] name on 64-bit)
    versions: list[tuple[str, int]] = []
    if "__versions" in sections:
        vsh = sections["__versions"]
        vdata = blob[vsh["sh_offset"] : vsh["sh_offset"] + vsh["sh_size"]]
        for off in range(0, len(vdata) - (len(vdata) % 64), 64):
            crc_u64, raw_name = struct.unpack_from("<Q56s", vdata, off)
            sname = raw_name.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
            if sname:
                versions.append((sname, crc_u64 & 0xFFFFFFFF))

    # Parse .modinfo
    modinfo: dict[str, list[str]] = {}
    if ".modinfo" in sections:
        msh = sections[".modinfo"]
        mdata = blob[msh["sh_offset"] : msh["sh_offset"] + msh["sh_size"]]
        for entry in mdata.split(b"\x00"):
            if not entry:
                continue
            s = entry.decode("utf-8", errors="replace")
            if "=" in s:
                k, v = s.split("=", 1)
                modinfo.setdefault(k, []).append(v)

    return {
        "e_type": e_type,
        "e_machine": e_machine,
        "sections": {k: {"size": v["sh_size"], "flags": v["sh_flags"]} for k, v in sections.items()},
        "defined_syms": defined_syms,
        "undef_syms": sorted(set(undef_syms)),
        "versions": versions,
        "modinfo": modinfo,
    }


def load_symvers(path: Path) -> dict[str, dict]:
    table: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        crc = int(parts[0], 16)
        sym = parts[1]
        owner = parts[2]
        export_type = parts[3]
        ns = parts[4] if len(parts) > 4 else ""
        table[sym] = {"crc": crc, "owner": owner, "export_type": export_type, "ns": ns}
    return table


def ksuinit_normalize_sym(name: str) -> str:
    """Exact mirror of userspace/ksuinit/src/lib.rs symbol stripping rule."""
    pos = name.find("$")
    if pos != -1:
        return name[:pos]
    pos = name.find(".llvm.")
    if pos != -1:
        return name[:pos]
    return name


def load_sysmap(path: Path) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    exact: dict[str, list[str]] = {}
    normalized: dict[str, list[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        addr, sym_type, name = parts[0], parts[1], parts[2]
        exact.setdefault(name, []).append(f"{addr}:{sym_type}")
        norm = ksuinit_normalize_sym(name)
        if norm != name:
            normalized.setdefault(norm, []).append(f"{name}@{addr}:{sym_type}")
    return exact, normalized


def extract_ascii_strings(blob: bytes, min_len: int = 6) -> list[str]:
    return [m.decode("ascii") for m in re.findall(rb"[ -~]{%d,}" % min_len, blob)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ko", type=Path, default=DEFAULT_KO)
    ap.add_argument("--raw-ko", type=Path, default=DEFAULT_RAW_KO)
    ap.add_argument("--symvers", type=Path, default=DEFAULT_SYMVERS)
    ap.add_argument("--sysmap", type=Path, default=DEFAULT_SYSMAP)
    ap.add_argument("--kdir", type=Path, default=DEFAULT_KDIR)
    ap.add_argument("--pin", type=Path, default=DEFAULT_PIN)
    ap.add_argument("--clang-bin", type=Path, default=DEFAULT_CLANG_BIN)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT_JSON)
    args = ap.parse_args()

    pin = parse_pin(args.pin)
    blob = args.ko.read_bytes()
    elf = parse_elf64_sections_and_syms(blob)
    symvers = load_symvers(args.symvers)
    sysmap_exact, sysmap_norm = load_sysmap(args.sysmap)

    checks: dict[str, dict] = {}

    # 1. Vermagic check (+ cross-check with /sbin/modinfo)
    modinfo_vermagics = elf["modinfo"].get("vermagic", [])
    modinfo_vermagic = modinfo_vermagics[0] if modinfo_vermagics else ""
    cli_vermagic = subprocess.check_output(
        ["/sbin/modinfo", "-F", "vermagic", str(args.ko)], text=True
    ).strip()
    checks["1_vermagic"] = {
        "pass": (modinfo_vermagic == EXPECTED_VERMAGIC and cli_vermagic == EXPECTED_VERMAGIC),
        "expected": EXPECTED_VERMAGIC,
        "elf_modinfo": modinfo_vermagic,
        "cli_modinfo": cli_vermagic,
    }

    # 2. Exported symbol CRC check
    version_map = dict(elf["versions"])
    module_layout_crc = version_map.get("module_layout")
    matched_exports = []
    mismatched_exports = []
    versions_not_in_symvers = []
    for sym, crc in elf["versions"]:
        if sym in symvers:
            expected_crc = symvers[sym]["crc"]
            if crc == expected_crc:
                matched_exports.append(sym)
            else:
                mismatched_exports.append({
                    "symbol": sym,
                    "ko_crc": f"0x{crc:08x}",
                    "vmlinux_crc": f"0x{expected_crc:08x}",
                })
        else:
            versions_not_in_symvers.append({"symbol": sym, "ko_crc": f"0x{crc:08x}"})

    # Also cross-check modprobe --dump-modversions count
    modprobe_out = subprocess.check_output(
        ["/sbin/modprobe", "--dump-modversions", str(args.ko)], text=True
    ).splitlines()
    checks["2_exported_crc"] = {
        "pass": (
            module_layout_crc == EXPECTED_MODULE_LAYOUT_CRC
            and len(mismatched_exports) == 0
            and len(versions_not_in_symvers) == 0
            and len(matched_exports) == len(modprobe_out)
        ),
        "module_layout_crc": f"0x{module_layout_crc:08x}" if module_layout_crc is not None else None,
        "expected_module_layout_crc": f"0x{EXPECTED_MODULE_LAYOUT_CRC:08x}",
        "total_versioned_entries": len(elf["versions"]),
        "modprobe_entry_count": len(modprobe_out),
        "matched_count": len(matched_exports),
        "mismatched": mismatched_exports,
        "not_in_vmlinux_symvers": versions_not_in_symvers,
    }

    # 3. Unexported symbol whitelist audit (must all resolve in System.map via ksuinit rules)
    unexported_resolved_exact = []
    unexported_resolved_norm = []
    unexported_missing = []
    for sym in elf["undef_syms"]:
        if sym in symvers:
            continue
        if sym in sysmap_exact:
            unexported_resolved_exact.append({"symbol": sym, "matches": sysmap_exact[sym][:3]})
        elif sym in sysmap_norm:
            unexported_resolved_norm.append({"symbol": sym, "matches": sysmap_norm[sym][:3]})
        else:
            unexported_missing.append(sym)

    checks["3_unexported_symbols"] = {
        "pass": len(unexported_missing) == 0,
        "total_undef_symbols": len(elf["undef_syms"]),
        "exported_undef_count": sum(1 for s in elf["undef_syms"] if s in symvers),
        "unexported_count": len(unexported_resolved_exact) + len(unexported_resolved_norm) + len(unexported_missing),
        "resolved_exact_count": len(unexported_resolved_exact),
        "resolved_normalized_count": len(unexported_resolved_norm),
        "missing": unexported_missing,
        "unexported_exact": unexported_resolved_exact,
        "unexported_normalized": unexported_resolved_norm,
    }

    # 4. Strict CFI & ThinLTO / ELF arch check
    has_cfi_check = "__cfi_check" in elf["defined_syms"]
    has_cfi_slowpath = "__cfi_slowpath" in elf["undef_syms"] or "__cfi_slowpath_diag" in elf["undef_syms"]
    is_aarch64_rel = (elf["e_machine"] == 183 and elf["e_type"] == 1)
    # Cross-check with llvm-nm
    llvm_nm = args.clang_bin / "llvm-nm"
    nm_lines = subprocess.check_output([str(llvm_nm), str(args.ko)], text=True).splitlines()
    nm_cfi_check = [l for l in nm_lines if re.search(r"\b__cfi_check$", l)]
    checks["4_cfi_and_elf"] = {
        "pass": is_aarch64_rel and has_cfi_check and has_cfi_slowpath,
        "e_machine": elf["e_machine"],
        "e_type": elf["e_type"],
        "has_defined___cfi_check": has_cfi_check,
        "has_undef___cfi_slowpath": has_cfi_slowpath,
        "nm___cfi_check": nm_cfi_check,
        "import_ns": elf["modinfo"].get("import_ns", []),
        "license": elf["modinfo"].get("license", []),
    }

    # 5. Version, LKM mode strings & frozen KDIR mtime check
    expected_ver = pin.get("expected_ksu_version", "")
    expected_pkg = pin.get("expected_package_name", "me.weishu.kernelsu")
    expected_banner = f"welcome to KernelSU version {expected_ver}, package name {expected_pkg}"
    ascii_strings = extract_ascii_strings(blob, min_len=6)
    has_banner = any(expected_banner in s for s in ascii_strings)
    has_late_load_str = any("late load mode" in s for s in ascii_strings)
    mod_params = elf["modinfo"].get("parmtype", [])
    has_bundled_param = any(p.startswith("bundled:") for p in mod_params)
    has_preinit = any("preinit:" in s for s in ascii_strings)

    # Check frozen KDIR max mtime
    max_mtime = 0.0
    max_mtime_path = ""
    for p in args.kdir.rglob("*"):
        st = p.lstat()
        if st.st_mtime > max_mtime:
            max_mtime = st.st_mtime
            max_mtime_path = str(p)
    kdir_unmodified = max_mtime < FROZEN_KDIR_MAX_EPOCH

    checks["5_version_mode_and_kdir"] = {
        "pass": (
            bool(expected_ver)
            and expected_ver != "16"
            and has_banner
            and has_late_load_str
            and has_bundled_param
            and kdir_unmodified
        ),
        "expected_version": expected_ver,
        "expected_banner": expected_banner,
        "banner_found": has_banner,
        "late_load_string_found": has_late_load_str,
        "bundled_param_found": has_bundled_param,
        "preinit_strings_present": has_preinit,
        "modinfo_params": mod_params,
        "frozen_kdir_max_mtime_epoch": max_mtime,
        "frozen_kdir_max_mtime_path": max_mtime_path,
        "frozen_kdir_untouched": kdir_unmodified,
    }

    # 6. Size check
    stripped_size = args.ko.stat().st_size
    raw_size = args.raw_ko.stat().st_size if args.raw_ko.exists() else None
    checks["6_size"] = {
        "pass": 0 < stripped_size < MAX_STRIPPED_KO_BYTES,
        "stripped_bytes": stripped_size,
        "raw_bytes": raw_size,
        "limit_bytes": MAX_STRIPPED_KO_BYTES,
    }

    all_pass = all(c["pass"] for c in checks.values())
    report = {
        "gate": "G-LKM-1",
        "verdict": "PASS" if all_pass else "FAIL",
        "upstream_pin": pin,
        "artifacts": {
            "kernelsu_stripped_ko": str(args.ko),
            "kernelsu_stripped_sha256": sha256_file(args.ko),
            "kernelsu_raw_ko": str(args.raw_ko) if args.raw_ko.exists() else None,
            "kernelsu_raw_sha256": sha256_file(args.raw_ko) if args.raw_ko.exists() else None,
        },
        "checks": checks,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Gate G-LKM-1 Verdict: {report['verdict']}")
    for name, res in checks.items():
        status = "PASS" if res["pass"] else "FAIL"
        print(f"  [{status}] {name}")
    print(f"Report written to: {args.out}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
