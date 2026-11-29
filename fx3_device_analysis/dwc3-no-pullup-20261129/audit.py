#!/usr/bin/env python3
"""Offline ABI and static-correctness audit for dwc3-no-pullup.ko."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
K = Path("/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builds/src-controlled")
CLANG_BIN = Path("/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin")
MODULE = OUT / "dwc3-no-pullup.ko"
SOURCE = OUT / "dwc3-no-pullup.c"
MAKEFILE = OUT / "Makefile"
EXPECTED_RELEASE = "5.15.197-o-g5f6c469e916c-dirty"
EXPECTED_VERMAGIC = EXPECTED_RELEASE + " SMP preempt mod_unload modversions aarch64"
EXPECTED_MODULE_LAYOUT_CRC = "0x0222dd63"
EXPECTED_TARGET_ADDR = "ffffffc008b3eb74"
CONTROLLED_TREE_SCAN_AFTER = datetime(2026, 11, 29, 23, 56, tzinfo=timezone(timedelta(hours=8))).timestamp()

EXPECTED_INPUT_HASHES = {
    ".config": "2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a",
    "Module.symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "System.map": "cbfbf10926d07eedb5ac774ca4ab5ccee2f23b21640ceaa6a34f6919a85828bd",
    "vmlinux": "cd94c7d794d75712ef706fa9c57342b4ab0860479421f6866acf811edec2a7dc",
    "include/config/kernel.release": "9116555098e84eabcd3d962741712b3592b6f54ace72d81ac0724937d8d137e9",
    "include/generated/utsrelease.h": "1d0f4a303c75a79b3a76a8b0150a9969b46d3c2bf2820582d986bac1fb16509e",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def require_file(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(path)


def parse_symvers(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line_no, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        fields = line.split("\t")
        if len(fields) < 3 or not fields[0].startswith("0x"):
            continue
        crc, symbol = fields[0].lower(), fields[1]
        if symbol in result and result[symbol] != crc:
            raise ValueError(f"conflicting CRC for {symbol} at {path}:{line_no}")
        result[symbol] = crc
    return result


def modinfo_field(module: Path, field: str) -> str:
    result = run(["modinfo", "-F", field, str(module)])
    if result.returncode != 0:
        raise RuntimeError(f"modinfo -F {field} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def system_map_rows(system_map: Path, symbol: str) -> list[dict[str, str]]:
    rows = []
    for line in system_map.read_text(errors="replace").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[2] == symbol:
            rows.append({"address": fields[0], "type": fields[1], "symbol": fields[2]})
    return rows


def prefixed_system_map_rows(system_map: Path, prefix: str) -> list[dict[str, str]]:
    rows = []
    for line in system_map.read_text(errors="replace").splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[2].startswith(prefix):
            rows.append({"address": fields[0], "type": fields[1], "symbol": fields[2]})
    return rows


def config_value(config: str, name: str) -> str:
    enabled = re.search(rf"^{re.escape(name)}=(y|m)$", config, re.M)
    if enabled:
        return enabled.group(1)
    disabled = re.search(rf"^# {re.escape(name)} is not set$", config, re.M)
    if disabled:
        return "n"
    return "absent"


def first_target_instruction() -> str:
    objdump = CLANG_BIN / "llvm-objdump"
    result = run([
        str(objdump), "-d", "--no-show-raw-insn",
        "--start-address=0x" + EXPECTED_TARGET_ADDR,
        "--stop-address=0xffffffc008b3eb78",
        str(K / "vmlinux"),
    ])
    if result.returncode != 0:
        raise RuntimeError("llvm-objdump target-entry audit failed: " + result.stderr.strip())
    prefix = EXPECTED_TARGET_ADDR + ":"
    for line in result.stdout.splitlines():
        stripped = line.strip()
        if stripped.startswith(prefix):
            return " ".join(stripped.split(":", 1)[1].split())
    return "missing"


def module_machine_sequence() -> dict[str, object]:
    objdump = CLANG_BIN / "llvm-objdump"
    result = run([str(objdump), "-d", "--no-show-raw-insn", str(MODULE)])
    if result.returncode != 0:
        raise RuntimeError("llvm-objdump module audit failed: " + result.stderr.strip())
    text = result.stdout
    expected_needles = {
        "loads_lr_x30_from_pt_regs": "ldr\tx9, [x1, #240]",
        "stores_zero_to_x0": "str\txzr, [x1]",
        "stores_lr_to_pc": "str\tx9, [x1, #256]",
        "returns_constant_one": "mov\tw0, #1",
    }
    findings = {name: needle in text for name, needle in expected_needles.items()}
    return {
        "findings": findings,
        "all_expected_instructions_present": all(findings.values()),
        "interpretation": "x0=0; pc=x30; pre_handler returns non-zero so arm64 kprobes do not single-step",
    }


def controlled_tree_modified_scan() -> dict[str, object]:
    count = 0
    samples: list[str] = []
    for root, _dirs, files in os.walk(K):
        for filename in files:
            path = Path(root) / filename
            try:
                if path.stat().st_mtime >= CONTROLLED_TREE_SCAN_AFTER:
                    count += 1
                    if len(samples) < 20:
                        samples.append(str(path))
            except FileNotFoundError:
                continue
    return {
        "scan_after": datetime.fromtimestamp(CONTROLLED_TREE_SCAN_AFTER, timezone(timedelta(hours=8))).isoformat(),
        "files_modified_count": count,
        "samples": samples,
        "unchanged": count == 0,
    }


def main() -> int:
    for path in [MODULE, SOURCE, MAKEFILE, K / "Module.symvers", K / "System.map", K / ".config", K / "vmlinux"]:
        require_file(path)

    input_hashes = {}
    input_hash_matches = {}
    for relative, expected in EXPECTED_INPUT_HASHES.items():
        actual = sha256_file(K / relative)
        input_hashes[relative] = actual
        input_hash_matches[relative] = actual == expected

    config_text = (K / ".config").read_text(errors="replace")
    config = {name: config_value(config_text, name) for name in [
        "CONFIG_KPROBES", "CONFIG_KALLSYMS", "CONFIG_KALLSYMS_ALL", "CONFIG_MODVERSIONS",
        "CONFIG_ARM64_PTR_AUTH", "CONFIG_ARM64_PTR_AUTH_KERNEL", "CONFIG_ARM64_BTI",
        "CONFIG_ARM64_BTI_KERNEL", "CONFIG_SHADOW_CALL_STACK", "CONFIG_CFI_CLANG",
        "CONFIG_KPROBE_EVENTS", "CONFIG_FUNCTION_ERROR_INJECTION",
    ]}

    kernel_symvers = parse_symvers(K / "Module.symvers")
    modversions = run(["modprobe", "--show-modversions", str(MODULE)])
    if modversions.returncode != 0:
        raise RuntimeError("modprobe --show-modversions failed: " + modversions.stderr.strip())

    imports = []
    mismatches = []
    for line in modversions.stdout.splitlines():
        fields = line.split()
        if len(fields) < 2 or not fields[0].startswith("0x"):
            continue
        module_crc, symbol = fields[0].lower(), fields[1]
        kernel_crc = kernel_symvers.get(symbol)
        row = {
            "symbol": symbol,
            "module_crc": module_crc,
            "controlled_kernel_crc": kernel_crc,
            "match": kernel_crc == module_crc,
        }
        imports.append(row)
        if kernel_crc != module_crc:
            mismatches.append(row)

    module_layout_rows = [row for row in imports if row["symbol"] == "module_layout"]
    vermagic = modinfo_field(MODULE, "vermagic")
    modinfo = {
        "name": modinfo_field(MODULE, "name"),
        "license": modinfo_field(MODULE, "license"),
        "depends": modinfo_field(MODULE, "depends"),
        "vermagic": vermagic,
        "scmversion": modinfo_field(MODULE, "scmversion"),
    }

    readelf = run(["readelf", "-h", str(MODULE)])
    elf = {}
    if readelf.returncode == 0:
        for key in ["Class", "Type", "Machine"]:
            match = re.search(rf"^\s*{key}:\s*(.+)$", readelf.stdout, re.M)
            elf[key.lower()] = match.group(1).strip() if match else "missing"

    pullup_rows = system_map_rows(K / "System.map", "dwc3_gadget_pullup")
    pullup_prefixed = prefixed_system_map_rows(K / "System.map", "dwc3_gadget_pullup")
    usb_udc_rows = system_map_rows(K / "System.map", "usb_udc_connect_control")
    probe_driver_rows = system_map_rows(K / "System.map", "usb_gadget_probe_driver")
    first_instruction = first_target_instruction()
    machine_sequence = module_machine_sequence()

    source_text = SOURCE.read_text(errors="replace")
    source_checks = {
        "symbol_name_exact": '.symbol_name = "dwc3_gadget_pullup"' in source_text,
        "sets_x0_zero": "regs->regs[0] = 0;" in source_text,
        "sets_pc_to_x30": "regs->pc = regs->regs[30];" in source_text,
        "pre_handler_returns_nonzero": re.search(r"return\s+1\s*;", source_text) is not None,
        "single_hit_print": "DWC3-NO-PULLUP hit=1" in source_text and "hit == 1" in source_text,
        "unregisters_kprobe": "unregister_kprobe(&dwc3_no_pullup_kp);" in source_text,
        "gpl_license": 'MODULE_LICENSE("GPL")' in source_text,
    }

    gadget_source = K / "drivers/usb/dwc3/gadget.c"
    gadget_text = gadget_source.read_text(errors="replace") if gadget_source.is_file() else ""
    no_nokprobe = "NOKPROBE_SYMBOL(dwc3_gadget_pullup)" not in gadget_text

    before = OUT / "controlled-key-stat.before.txt"
    after = OUT / "controlled-key-stat.after.txt"
    controlled_key_files_unchanged = before.is_file() and after.is_file() and before.read_bytes() == after.read_bytes()
    controlled_tree_scan = controlled_tree_modified_scan()

    input_hashes_match = all(input_hash_matches.values())
    imports_match = bool(imports) and not mismatches
    module_layout_ok = bool(module_layout_rows) and module_layout_rows[0]["module_crc"] == EXPECTED_MODULE_LAYOUT_CRC
    vermagic_ok = vermagic == EXPECTED_VERMAGIC
    target_ok = bool(pullup_rows) and pullup_rows[0]["address"] == EXPECTED_TARGET_ADDR
    inline_fact_ok = not usb_udc_rows
    first_instruction_ok = first_instruction == "hint #25"
    static_source_ok = all(source_checks.values())
    machine_sequence_ok = bool(machine_sequence["all_expected_instructions_present"])
    elf_ok = elf.get("class") == "ELF64" and elf.get("machine") == "AArch64" and "REL" in elf.get("type", "")
    config_ok = config.get("CONFIG_KPROBES") == "y" and config.get("CONFIG_KALLSYMS_ALL") == "y" and config.get("CONFIG_MODVERSIONS") == "y"

    verdict_pass = all([
        input_hashes_match, imports_match, module_layout_ok, vermagic_ok, target_ok,
        inline_fact_ok, first_instruction_ok, static_source_ok, machine_sequence_ok,
        elf_ok, config_ok, controlled_key_files_unchanged,
        bool(controlled_tree_scan["unchanged"]), no_nokprobe,
    ])

    report = {
        "audit": "dwc3-no-pullup kprobe diagnostic module offline build/ABI audit",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "device_access": {
            "adb_fastboot_su_device_io_flash_boot": "none",
            "scope": "host-only source compilation and static ELF/System.map audit",
        },
        "paths": {
            "output": str(OUT),
            "controlled_kernel": str(K),
            "module": str(MODULE),
            "source": str(SOURCE),
            "makefile": str(MAKEFILE),
        },
        "controlled_kernel": {
            "release": (K / "include/config/kernel.release").read_text().strip(),
            "expected_release": EXPECTED_RELEASE,
            "input_hashes": input_hashes,
            "expected_input_hashes": EXPECTED_INPUT_HASHES,
            "input_hash_matches": input_hash_matches,
            "all_input_hashes_match": input_hashes_match,
            "key_files_stat_unchanged_by_build": controlled_key_files_unchanged,
            "post_session_start_modified_file_scan": controlled_tree_scan,
            "config": config,
        },
        "symbol_facts": {
            "dwc3_gadget_pullup_exact_rows": pullup_rows,
            "dwc3_gadget_pullup_prefixed_rows_including_lto_alias": pullup_prefixed,
            "dwc3_gadget_pullup_expected_address": EXPECTED_TARGET_ADDR,
            "dwc3_gadget_pullup_address_match": target_ok,
            "usb_udc_connect_control_rows": usb_udc_rows,
            "usb_udc_connect_control_absent_inline_assumption": inline_fact_ok,
            "usb_gadget_probe_driver_rows": probe_driver_rows,
            "usb_gadget_probe_driver_export_crc": kernel_symvers.get("usb_gadget_probe_driver"),
            "register_kprobe_export_crc": kernel_symvers.get("register_kprobe"),
            "unregister_kprobe_export_crc": kernel_symvers.get("unregister_kprobe"),
            "target_has_no_nokprobe_symbol_in_gadget_c": no_nokprobe,
        },
        "build": {
            "command": "make -C $CONTROLLED M=$OUT ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- -j6 V=1 modules",
            "compiler": run([str(CLANG_BIN / "clang"), "--version"]).stdout.splitlines()[0],
            "kbuild_log_sha256": sha256_file(OUT / "kbuild.log") if (OUT / "kbuild.log").is_file() else None,
            "source_sha256": sha256_file(SOURCE),
            "makefile_sha256": sha256_file(MAKEFILE),
            "build_script_sha256": sha256_file(OUT / "build.sh") if (OUT / "build.sh").is_file() else None,
            "scmversion_file_sha256": sha256_file(OUT / ".scmversion") if (OUT / ".scmversion").is_file() else None,
            "scmversion_isolation": "empty .scmversion in module directory; MODULE_INFO(scmversion) absent",
        },
        "module": {
            "file": str(MODULE),
            "size_bytes": MODULE.stat().st_size,
            "sha256": sha256_file(MODULE),
            "elf": elf,
            "modinfo": modinfo,
            "vermagic_expected": EXPECTED_VERMAGIC,
            "vermagic_match": vermagic_ok,
        },
        "abi": {
            "modversions_command": "modprobe --show-modversions dwc3-no-pullup.ko",
            "kernel_symvers": str(K / "Module.symvers"),
            "kernel_symvers_sha256": input_hashes["Module.symvers"],
            "imports": imports,
            "import_count": len(imports),
            "mismatches": mismatches,
            "all_import_crcs_match_controlled_kernel": imports_match,
            "module_layout_crc": module_layout_rows[0]["module_crc"] if module_layout_rows else None,
            "module_layout_expected": EXPECTED_MODULE_LAYOUT_CRC,
            "module_layout_match": module_layout_ok,
            "peer_imports": 0,
            "untracked_imports": [row for row in imports if row["controlled_kernel_crc"] is None],
        },
        "static_probe_audit": {
            "target_first_instruction": first_instruction,
            "target_first_instruction_interpretation": "hint #25 is PACIASP; it is in this kernel's steppable-hint whitelist",
            "target_first_instruction_expected": "hint #25",
            "target_first_instruction_match": first_instruction_ok,
            "prehandler_machine_sequence": machine_sequence,
            "source_checks": source_checks,
            "all_source_checks_pass": static_source_ok,
        },
        "kprobe_registration_failure_alternatives": [
            "若基名解析失败但 frozen System.map 仍含 LTO 后缀别名，可改用完整别名 dwc3_gadget_pullup.03df821701b870fa6a70fdb3dfe5b9b1 重新构建；该别名是构建特异的，不能跨内核沿用。",
            "若真实函数入口因 PACIASP/CFI 组合被运行态拒绝，可评估探测本构建的 dwc3_gadget_pullup.03df821701b870fa6a70fdb3dfe5b9b1.cfi_jt；源码中 pullup 只经 ops 间接引用，x30 在 jump-table 入口仍是原始返回地址，但必须重新审查覆盖率和 CFI 前提。不要简单改用 offset=4：那时 PACIASP 已执行，x30 可能已是签名指针。",
            "若符号消失、被黑名单覆盖或 kprobe 被策略禁用，最后手段是在 controlled 内核源码中给 dwc3_gadget_pullup 增加显式 early-return 诊断补丁并重整镜像；这不再是纯模块实验，必须单独审查。",
            "不建议把 usb_gadget_connect 作为等价替代直接跳过：那会连 gadget->connected 状态更新一起绕过，语义比跳过 DWC3 pullup 更宽。",
        ],
        "verdict": {
            "pass": verdict_pass,
            "build_success": MODULE.is_file(),
            "abi_success": imports_match and module_layout_ok,
            "summary": "PASS: module built against frozen controlled tree; all import CRCs, module_layout and vermagic match" if verdict_pass else "FAIL: inspect mismatches in this report",
        },
    }

    rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    (OUT / "evidence.json").write_text(rendered)
    print(rendered, end="")
    return 0 if verdict_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
