#!/usr/bin/env python3
"""Offline ABI, byte-order, baseline and ramdisk-capacity checks."""

from __future__ import annotations

import gzip
import hashlib
import json
import runpy
import struct
import subprocess
from pathlib import Path

from elftools.elf.elffile import ELFFile


IMPL = Path(__file__).resolve().parent
ROOT = IMPL.parents[2]
OUT = IMPL / "out/msm_drm.ko"
WORK = IMPL / "work"
BOOT19 = ROOT / "fx3_device_analysis/bringup-20261207/boot19"
KERNEL_OUT = ROOT / ".kernel-sources/e5d9-v8-kernel-out"
RAMDISK_EXPORTS = ROOT / "fx3_device_analysis/bringup-20261207/ramdisk-exports.symvers"
ALL_EXPORTS = ROOT / "fx3_device_analysis/bringup-20261207/all-exports.symvers"
BASELINE_MODULE_SHA256 = "116b63682192c019939c38f3cf9ce619b96a88854cce6e9bdad4a1c2ba27f685"
EXPECTED_VERMAGIC = (
    "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload "
    "modversions aarch64"
)
PAGE_SIZE = 4096
BOOT_CAP_BYTES = 100_663_296


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def need(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def read_symvers(paths: list[Path]) -> dict[str, set[int]]:
    result: dict[str, set[int]] = {}
    for path in paths:
        for line in path.read_text().splitlines():
            fields = line.split()
            if len(fields) < 3:
                continue
            crc, symbol = int(fields[0], 16), fields[1]
            result.setdefault(symbol, set()).add(crc)
    return result


def elf_data(path: Path) -> tuple[
    dict[str, str], set[str], set[str], dict[str, int], set[str], set[str]
]:
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        modinfo_section = elf.get_section_by_name(".modinfo")
        need(modinfo_section is not None, "module has no .modinfo section")
        modinfo: dict[str, str] = {}
        for entry in modinfo_section.data().split(b"\0"):
            if b"=" in entry:
                key, value = entry.split(b"=", 1)
                modinfo[key.decode(errors="replace")] = value.decode(errors="replace")

        symtab = elf.get_section_by_name(".symtab")
        need(symtab is not None, "stripped module has no symbol table")
        defined = {
            symbol.name
            for symbol in symtab.iter_symbols()
            if symbol.name and symbol["st_shndx"] != "SHN_UNDEF"
        }
        undefined = {
            symbol.name
            for symbol in symtab.iter_symbols()
            if symbol.name and symbol["st_shndx"] == "SHN_UNDEF"
        }

        versions_section = elf.get_section_by_name("__versions")
        need(versions_section is not None, "module has no __versions section")
        raw_versions = versions_section.data()
        need(len(raw_versions) % 64 == 0, "unexpected __versions entry size")
        versions: dict[str, int] = {}
        for offset in range(0, len(raw_versions), 64):
            crc = struct.unpack_from("<Q", raw_versions, offset)[0] & 0xFFFFFFFF
            name = raw_versions[offset + 8 : offset + 64].split(b"\0", 1)[0].decode()
            if name:
                need(name not in versions, f"duplicate __versions entry: {name}")
                versions[name] = crc

        export_strings = elf.get_section_by_name("__ksymtab_strings")
        exported = set()
        if export_strings:
            exported = {
                item.decode(errors="replace")
                for item in export_strings.data().split(b"\0")
                if item
            }
        debug_sections = {
            section.name
            for section in elf.iter_sections()
            if section.name.startswith(".debug")
        }
        return modinfo, defined, undefined, versions, exported, debug_sections


def module_exports(path: Path) -> dict[str, int]:
    exports: dict[str, int] = {}
    for line in path.read_text().splitlines():
        fields = line.split()
        if len(fields) < 4 or Path(fields[2]).name != "msm_drm":
            continue
        exports[fields[1]] = int(fields[0], 16)
    return exports


def exact_boot_repack(candidate: bytes) -> dict[str, int]:
    pack_helpers = runpy.run_path(str(BOOT19 / "pack-boot19.py"))
    image_path = BOOT19 / "boot-integrated-19-bringup.img"
    image = image_path.read_bytes()
    parts = pack_helpers["boot_parts"](image)
    compressed, footer = pack_helpers["split_footer"](parts["ramdisk"])
    entries = pack_helpers["parse_cpio"](gzip.decompress(compressed))
    target = b"lib/modules/5.15/msm_drm.ko"
    matching = [entry for entry in entries if entry[0] == target]
    need(len(matching) == 1, f"boot-19d has {len(matching)} msm_drm.ko records")
    active_module = matching[0][2]
    active_sha = sha256(active_module)
    need(active_sha == BASELINE_MODULE_SHA256, "boot-19d msm_drm baseline hash changed")
    (WORK / "msm_drm.boot19-baseline.ko").write_bytes(active_module)

    new_cpio = b"".join(
        pack_helpers["cpio_record"](fields, name, candidate)
        if name == target
        else record
        for name, fields, _data, record in entries
    )
    new_gzip = subprocess.run(
        ["gzip", "-9", "-n", "-c"],
        input=new_cpio,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    new_ramdisk = pack_helpers["pad"](new_gzip, 4) + footer
    pad = pack_helpers["pad"]
    image_size = (
        PAGE_SIZE
        + len(pad(parts["kernel"], PAGE_SIZE))
        + len(pad(new_ramdisk, PAGE_SIZE))
        + len(pad(parts["dtb"], PAGE_SIZE))
    )
    return {
        "boot19_image_bytes": len(image),
        "candidate_image_bytes": image_size,
        "candidate_image_delta_bytes": image_size - len(image),
        "active_module_bytes": len(active_module),
        "candidate_module_bytes": len(candidate),
        "ramdisk_gzip_bytes": len(compressed),
        "candidate_ramdisk_gzip_bytes": len(new_gzip),
        "ramdisk_gzip_delta_bytes": len(new_gzip) - len(compressed),
        "boot19_baseline_sha256": active_sha,
    }


def verify_source() -> None:
    root = WORK / "build-source/display-drivers"
    source = root / "msm"
    panel = (source / "dsi/dsi_panel.c").read_text()
    header = (source / "dsi/dsi_panel.h").read_text()
    connector = (source / "sde/sde_connector.c").read_text()
    config = (root / "config/gki_konadisp.conf").read_text()
    conf_h = (root / "config/gki_konadispconf.h").read_text()
    adfr = (root / "oplus/oplus_adfr.c").read_text()
    need('"qcom,mdss-brightness-default-level"' in panel,
         "panel parser does not read the DT brightness default")
    need("panel->bl_config.brightness_default_level = val;" in panel,
         "panel parser does not save the clamped default")
    need("props.brightness = bl_config->brightness_default_level;" in connector,
         "connector does not initialize from the DT default")
    need("props.max_brightness = bl_config->brightness_max_level;" in connector,
         "connector maximum brightness changed")
    need('strstr(panel->name, "S6E3HC3")' in panel and
         "BL_UPDATE_DELAY_UNTIL_FIRST_FRAME" in panel,
         "S6E3HC3 first-frame backlight gate is missing")
    need("if (panel->bl_config.bl_inverted_dbv)" in panel and
         "((bl_lvl & 0xff) << 8) | (bl_lvl >> 8)" in panel,
         "S6E3HC3 big-endian DBV source fix is missing")
    need("u32 brightness_default_level;" in header,
         "default brightness field is missing from the common backlight config")
    need("export CONFIG_DRM_OPLUS=y" in config,
         "CONFIG_DRM_OPLUS is not enabled for the external module")
    need("export OPLUS_FEATURE_DISPLAY_ADFR=y" in config,
         "ADFR is not enabled in gki_konadisp.conf")
    need("#define OPLUS_FEATURE_DISPLAY 1" in conf_h,
         "OPLUS_FEATURE_DISPLAY is not enabled in gki_konadispconf.h")
    need("#define OPLUS_FEATURE_DISPLAY_ADFR 1" in conf_h,
         "OPLUS_FEATURE_DISPLAY_ADFR is not enabled in gki_konadispconf.h")
    need('"oplus,adfr-config"' in adfr,
         "ADFR code does not parse oplus,adfr-config")
    need("pinctrl te1 active state is not present" in adfr,
         "missing-TE1-pinctrl fallback is not compiled in")
    need(adfr.count("te1_active") >= 2 and
         "if (!state)" in adfr,
         "TE1 pinctrl selection is not guarded against missing states")

    def wire_bytes(request: int) -> tuple[int, int]:
        swapped = ((request & 0xFF) << 8) | (request >> 8)
        return swapped & 0xFF, (swapped >> 8) & 0xFF

    need(wire_bytes(400) == (0x01, 0x90), "400 DBV does not map to wire bytes 01 90")
    need(wire_bytes(4095) == (0x0F, 0xFF), "4095 DBV does not map to wire bytes 0f ff")


def main() -> None:
    need(OUT.is_file(), f"missing output module: {OUT}")
    need((WORK / "msm_drm.reproduced-baseline.ko").is_file(),
         "baseline source rebuild was not captured")
    need((WORK / "baseline.Module.symvers").is_file(),
         "baseline Module.symvers was not captured")
    need(KERNEL_OUT.joinpath("include/config/kernel.release").read_text().strip()
         == EXPECTED_VERMAGIC.split()[0], "pinned kernel release changed")
    config = (KERNEL_OUT / ".config").read_text()
    need("CONFIG_CFI_CLANG=y" in config and "CONFIG_LTO_CLANG_THIN=y" in config,
         "pinned kernel config is missing CFI or ThinLTO")

    modinfo, defined, undefined, versions, exported, debug_sections = elf_data(OUT)
    need(modinfo.get("name") == "msm_drm", "wrong module name")
    need(modinfo.get("vermagic") == EXPECTED_VERMAGIC,
         f"unexpected vermagic: {modinfo.get('vermagic')}")
    need("__cfi_check" in defined, "__cfi_check is absent")
    need(not debug_sections, f"debug sections remain after strip: {sorted(debug_sections)}")
    need(OUT.stat().st_size < (WORK / "msm_drm.reproduced-baseline.ko").stat().st_size,
         "stripped output is not smaller than the unstripped baseline")

    available = read_symvers([
        KERNEL_OUT / "Module.symvers",
        RAMDISK_EXPORTS,
        ALL_EXPORTS,
    ])
    unresolved = sorted(symbol for symbol in undefined if symbol not in available)
    missing_versions = sorted(symbol for symbol in versions if symbol not in available)
    crc_mismatches = sorted(
        (symbol, crc, sorted(available.get(symbol, set())))
        for symbol, crc in versions.items()
        if symbol in available and crc not in available[symbol]
    )
    need(not unresolved, f"unresolved symbols: {unresolved[:20]}")
    need(not missing_versions, f"version imports without providers: {missing_versions[:20]}")
    need(not crc_mismatches, f"CRC mismatches: {crc_mismatches[:20]}")

    active = WORK / "msm_drm.boot19-baseline.ko"
    active_info, _active_defined, _active_undefined, _active_versions, active_exports, _ = elf_data(active)
    _rebuilt_info, _rebuilt_defined, _rebuilt_undefined, _rebuilt_versions, rebuilt_exports, _ = elf_data(
        WORK / "msm_drm.reproduced-baseline.ko"
    )
    need(active_exports == rebuilt_exports,
         "baseline source rebuild changed the baseline exported symbol set")
    removed_exports = sorted(active_exports - exported)
    added_exports = sorted(exported - active_exports)
    need(not removed_exports,
         f"baseline exported symbols disappeared: {removed_exports}")
    baseline_symvers = module_exports(WORK / "baseline.Module.symvers")
    final_symvers = module_exports(WORK / "build-source/display-drivers/msm/Module.symvers")
    need(exported == set(final_symvers),
         "Module.symvers does not match the module export table")
    missing_baseline = sorted(set(baseline_symvers) - set(final_symvers))
    changed_baseline = sorted(
        (symbol, baseline_symvers[symbol], final_symvers[symbol])
        for symbol in baseline_symvers
        if symbol in final_symvers and baseline_symvers[symbol] != final_symvers[symbol]
    )
    need(not missing_baseline,
         f"baseline exports removed from Module.symvers: {missing_baseline}")
    need(not changed_baseline,
         f"baseline export CRCs changed: {changed_baseline}")
    added_export_crcs = {
        symbol: final_symvers[symbol]
        for symbol in sorted(set(final_symvers) - set(baseline_symvers))
    }
    duplicate_exports = sorted(
        (symbol, sorted(available[symbol]))
        for symbol in added_export_crcs
        if symbol in available
    )
    need(not duplicate_exports,
         f"new exports duplicate symbols already provided by other modules: {duplicate_exports[:10]}")
    need(active_info.get("name") == modinfo.get("name"), "active module identity differs")

    # Packaging check: new OPlus code pulls in module-provided symbols.  Report
    # any dependency that the current boot-19 ramdisk loads after msm_drm or
    # omits from msm_drm's modules.dep line.  This does not fail the offline
    # build; it is a required ramdisk-packaging action before flashing.
    module_depends = [item for item in modinfo.get("depends", "").split(",") if item]
    load_order = (
        BOOT19 / "work/explore/lib__modules__5.15__modules.load"
    ).read_text().splitlines()
    msm_index = load_order.index("msm_drm.ko") if "msm_drm.ko" in load_order else -1
    deps_after_msm = [
        dep for dep in module_depends
        if f"{dep}.ko" in load_order and load_order.index(f"{dep}.ko") > msm_index
    ]
    dep_lines = (
        BOOT19 / "work/explore/lib__modules__5.15__modules.dep"
    ).read_text().splitlines()
    msm_dep_line = next(
        (line for line in dep_lines if line.startswith("msm_drm.ko:")), ""
    )
    deps_missing_from_dep = [
        dep for dep in module_depends if f"{dep}.ko" not in msm_dep_line
    ]
    if deps_after_msm or deps_missing_from_dep:
        print(
            "WARNING: boot-19 ramdisk must load these msm_drm dependencies first "
            f"and add them to modules.dep: after={deps_after_msm} "
            f"missing_from_dep={deps_missing_from_dep}"
        )

    verify_source()
    out_bytes = OUT.read_bytes()
    for marker in (
        b"FX3_SPLASH: adopt active splash",
        b"FX3_SPLASH: seamless handoff adopted",
        b"FX3_SPLASH: splash resource released",
        b"FX3_SPLASH: fallback cold enable",
        b"FX3_SPLASH: post_on dcs=0x29 lp=1",
        b"oplus,adfr-config",
        b"oplus_display",
    ):
        need(marker in out_bytes, f"missing compiled marker in out/msm_drm.ko: {marker.decode()}")
    size = exact_boot_repack(out_bytes)
    validation = json.loads((BOOT19 / "validation.json").read_text())
    headroom = int(validation["headroom_bytes"])
    need(headroom == 708_608, f"unexpected boot-19d headroom: {headroom}")
    need(size["candidate_image_bytes"] <= BOOT_CAP_BYTES,
         f"candidate image exceeds cap: {size['candidate_image_bytes']}")
    need(size["candidate_image_delta_bytes"] <= headroom,
         f"candidate delta exceeds boot-19d headroom: {size['candidate_image_delta_bytes']}")

    report = {
        "module": str(OUT),
        "module_sha256": sha256(OUT.read_bytes()),
        "module_bytes": OUT.stat().st_size,
        "vermagic": modinfo["vermagic"],
        "cfi_check": True,
        "debug_sections_after_strip": sorted(debug_sections),
        "undefined_symbols": len(undefined),
        "unresolved_symbols": len(unresolved),
        "version_imports": len(versions),
        "crc_mismatches": len(crc_mismatches),
        "exported_symbol_names": len(exported),
        "baseline_exported_symbols": len(active_exports),
        "added_exported_symbols": len(added_export_crcs),
        "removed_exported_symbols": removed_exports,
        "changed_exported_symbol_crcs": changed_baseline,
        "added_exported_symbol_crcs": added_export_crcs,
        "duplicate_exports_with_loaded_modules": duplicate_exports,
        "exported_symbol_crc_table_unchanged": True,
        "module_depends": module_depends,
        "boot19_deps_loaded_after_msm_drm": deps_after_msm,
        "boot19_modules_dep_missing": deps_missing_from_dep,
        "baseline_stripped_bytes": (WORK / "msm_drm.reproduced-baseline.stripped.ko").stat().st_size,
        "stripped_size_delta_bytes": OUT.stat().st_size
        - (WORK / "msm_drm.reproduced-baseline.stripped.ko").stat().st_size,
        "active_boot19_vermagic": active_info.get("vermagic"),
        "active_boot19_baseline_hash": size["boot19_baseline_sha256"],
        "boot_cap_bytes": BOOT_CAP_BYTES,
        "boot19_headroom_bytes": headroom,
        **size,
    }
    (WORK / "offline-verify.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
