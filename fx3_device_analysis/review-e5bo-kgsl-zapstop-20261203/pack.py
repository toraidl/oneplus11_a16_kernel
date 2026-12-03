#!/usr/bin/env python3
"""Pack and offline-verify E5BO-kona-kgsl-zapstop.img from the frozen E5BM image.

Intentional payload deltas versus E5BM are exactly:
  * lib/modules/5.15/msm_kgsl.ko  (compiled defaults stop_stage=9, wdt_sec=0)
  * fx3-drm-test                  (legacy /data KGSL override removed; diagnostics kept)
plus the extra-cmdline addition "panic=5".  Everything else is read back
byte-for-byte from E5BM.
"""

import json
import runpy
import struct
import subprocess
import tempfile
from pathlib import Path

G = Path(__file__).resolve().parent
R = G.parent
BM = R / "review-e5bm-display-kgsl-stage-20261203"
BH = R / "review-e5bh-display-diag-dbv-20261203"
BJ = R / "review-e5bj-display-gpu-20261203"
TOOLS = R / "review-r47-qseecom-module-20261201" / "tools"
BUILD = runpy.run_path(str(R / "build-pid1-diag.py"))
K = BUILD["K"]

IMAGE = G / "E5BO-kona-kgsl-zapstop.img"
E5BM_SHA = "01714aba2c37c525603d0aafb33fcc799d9b4c65f1502cc994072212b46f6f09"
E5BJ_DTB_SHA = "b38ae4b57d184269f534869e50bdaf482fc7ee335c252c2710eed1f111d94f49"
EXPECTED_VERMAGIC = "5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64"
KGSL_MEMBER = b"lib/modules/5.15/msm_kgsl.ko"
DRM_MEMBER = b"lib/modules/5.15/msm_drm.ko"
HELPER_MEMBER = b"fx3-drm-test"
OPTIONS_MEMBER = b"lib/modules/5.15/modules.options"
EXPECTED_CMDLINE_ADDITION = b" panic=5"
REQUIRED_CMDLINE_TOKENS = (b"panic=5", b"reboot=panic_warm", b"printk.devkmsg=on", b"log_buf_len=16M")
FIRMWARE_TOKEN = b"firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def mod_versions(blob: bytes) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".ko") as f:
        f.write(blob)
        f.flush()
        out = subprocess.check_output(["modprobe", "--dump-modversions", f.name]).decode()
    result = {}
    for line in out.splitlines():
        parts = line.strip().split()
        if len(parts) == 2:
            result[parts[1]] = parts[0]
    return result


def mod_vermagic(blob: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".ko") as f:
        f.write(blob)
        f.flush()
        return subprocess.check_output(["modinfo", "-F", "vermagic", f.name]).decode().strip()


def cstring(blob: bytes, offset: int) -> str:
    end = blob.index(b"\0", offset)
    return blob[offset:end].decode("utf-8", "replace")


def elf_int_defaults(blob: bytes, names):
    """Return ELF relocatable integer symbol values and section names.

    This is not a general ELF relocator.  It is deliberately small and strict:
    for an ET_REL little-endian aarch64 module, a data symbol's st_value is its
    offset inside the named section.  NOBITS storage is zero by definition.
    """
    require(blob[:6] == b"\x7fELF\x02\x01", "expected little-endian ELF64 module")
    require(struct.unpack_from("<H", blob, 16)[0] == 1, "expected ET_REL module")
    shoff = struct.unpack_from("<Q", blob, 0x28)[0]
    shentsize = struct.unpack_from("<H", blob, 0x3A)[0]
    shnum = struct.unpack_from("<H", blob, 0x3C)[0]
    shstrndx = struct.unpack_from("<H", blob, 0x3E)[0]
    require(shentsize >= 64 and shnum and shstrndx < shnum, "bad ELF section table")

    sections = []
    for index in range(shnum):
        off = shoff + index * shentsize
        fields = struct.unpack_from("<IIQQQQIIQQ", blob, off)
        sections.append({
            "name_off": fields[0], "type": fields[1], "offset": fields[4],
            "size": fields[5], "link": fields[6], "entsize": fields[9],
        })
    shstr = sections[shstrndx]
    for sec in sections:
        sec["name"] = cstring(blob, shstr["offset"] + sec["name_off"])

    symtab = next((s for s in sections if s["type"] == 2 and s["entsize"] == 24), None)
    require(symtab is not None, "module has no ELF symbol table")
    strtab = sections[symtab["link"]]
    wanted = set(names)
    found = {}
    for pos in range(symtab["offset"], symtab["offset"] + symtab["size"], 24):
        st_name, _info, _other, st_shndx, st_value, st_size = struct.unpack_from("<IBBHQQ", blob, pos)
        if not st_name:
            continue
        name = cstring(blob, strtab["offset"] + st_name)
        if name not in wanted or st_shndx == 0 or st_shndx >= len(sections):
            continue
        sec = sections[st_shndx]
        require(st_size == 4, f"{name}: expected 32-bit int storage, got {st_size}")
        require(st_value + st_size <= sec["size"], f"{name}: symbol outside {sec['name']}")
        if sec["type"] == 8:  # SHT_NOBITS: zero-initialized storage
            value = 0
        else:
            file_off = sec["offset"] + st_value
            value = int.from_bytes(blob[file_off:file_off + 4], "little", signed=True)
        found[name] = {"value": value, "section": sec["name"]}
    missing = sorted(wanted - set(found))
    require(not missing, f"missing compiled default symbols: {missing}")
    return found


def main():
    work = G / "work"
    logs = G / "logs"
    work.mkdir(exist_ok=True)
    logs.mkdir(exist_ok=True)

    original = BUILD["checked"](BM / "E5BM-display-kgsl-stage.img", E5BM_SHA)
    base = BUILD["unpack"](original)
    members = BUILD["blob_map"](base["ramdisk"])
    require(len([k for k in members if k.startswith(b"lib/modules/5.15/") and k.endswith(b".ko")]) == 71,
            "E5BM baseline does not contain exactly 71 modules")

    kernel = K / "arch/arm64/boot/Image"
    require(BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) == base["kernel"],
            "E5BM kernel is not the frozen E5BH/E5AW Image")
    require(BUILD["digest"](base["dtb"]) == E5BJ_DTB_SHA, "E5BM DTB is not the frozen E5BJ GPU DTB")

    dtb = work / "e5bj.dtb"
    dtb.write_bytes(base["dtb"])
    base_ramdisk = work / "base-e5bm.cpio.gz"
    base_ramdisk.write_bytes(base["ramdisk"])

    msm_kgsl = work / "msm_kgsl.ko"
    if not msm_kgsl.is_file():
        raise FileNotFoundError(f"missing {msm_kgsl}; run scripts/build-kgsl.sh first")

    helper = work / "fx3-drm-test"
    subprocess.run(
        [
            BUILD["NDK"] / "aarch64-linux-android35-clang",
            "-static", "-O2", "-Wall", "-Wextra", "-Werror",
            "-I", R,
            G / "src/fx3-e5bo-zapstop.c",
            "-o", helper,
        ],
        check=True,
    )

    helper_source = (G / "src/fx3-e5bo-zapstop.c").read_text()
    require("data/local/tmp/fx3_kgsl_stage" not in helper_source,
            "legacy fx3_kgsl_stage path still present in helper source")
    require("data/local/tmp/fx3_kgsl_wdt_sec" not in helper_source,
            "legacy fx3_kgsl_wdt_sec path still present in helper source")
    require("apply_kgsl_param_file" not in helper_source,
            "legacy KGSL apply helper still present in helper source")

    old_kgsl_bytes = members[KGSL_MEMBER]
    new_kgsl_bytes = msm_kgsl.read_bytes()
    old_vm = mod_vermagic(old_kgsl_bytes)
    new_vm = mod_vermagic(new_kgsl_bytes)
    require(new_vm == EXPECTED_VERMAGIC and new_vm == old_vm,
            f"vermagic mismatch: old={old_vm!r} new={new_vm!r}")

    old_vers = mod_versions(old_kgsl_bytes)
    new_vers = mod_versions(new_kgsl_bytes)
    removed = sorted(set(old_vers) - set(new_vers))
    added = sorted(set(new_vers) - set(old_vers))
    changed_crc = sorted(sym for sym in (set(old_vers) & set(new_vers))
                         if old_vers[sym] != new_vers[sym])
    require(not removed and not added and not changed_crc,
            f"module ABI drift: removed={removed} added={added} crc_changed={changed_crc}")

    defaults = elf_int_defaults(new_kgsl_bytes, ("fx3_kgsl_stop_stage", "fx3_kgsl_wdt_sec"))
    require(defaults["fx3_kgsl_stop_stage"]["value"] == 9,
            f"compiled fx3_kgsl_stop_stage is {defaults['fx3_kgsl_stop_stage']['value']}, not 9")
    require(defaults["fx3_kgsl_wdt_sec"]["value"] == 0,
            f"compiled fx3_kgsl_wdt_sec is {defaults['fx3_kgsl_wdt_sec']['value']}, not 0")

    abi_lines = [
        f"old (E5BM) msm_kgsl.ko: {BUILD['digest'](old_kgsl_bytes)} ({len(old_kgsl_bytes)} B) vermagic={old_vm}",
        f"new (E5BO) msm_kgsl.ko: {BUILD['digest'](new_kgsl_bytes)} ({len(new_kgsl_bytes)} B) vermagic={new_vm}",
        f"shared symbols: {len(set(old_vers) & set(new_vers))}, CRC mismatches: {len(changed_crc)}",
        f"removed imports ({len(removed)}): {', '.join(removed) if removed else 'none'}",
        f"added imports ({len(added)}): {', '.join(added) if added else 'none'}",
        "compiled defaults in new module: "
        f"fx3_kgsl_stop_stage={defaults['fx3_kgsl_stop_stage']['value']} "
        f"({defaults['fx3_kgsl_stop_stage']['section']}), "
        f"fx3_kgsl_wdt_sec={defaults['fx3_kgsl_wdt_sec']['value']} "
        f"({defaults['fx3_kgsl_wdt_sec']['section']})",
    ]
    (G / "kgsl-abi-diff.txt").write_text("\n".join(abi_lines) + "\n")

    spec = {
        "replace": {
            "fx3-drm-test": str(helper),
            "lib/modules/5.15/msm_kgsl.ko": str(msm_kgsl),
        },
        "add_template": "fx3-early-adb",
    }
    specfile = work / "spec.json"
    specfile.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = work / "e5bo.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](
        ["python3", TOOLS / "edit-initramfs.py", base_ramdisk, ramdisk, specfile],
        logs / "ramdisk.log",
    )

    orig_cmd = BUILD["cmdline_fields"](original)
    combined = orig_cmd[0] + orig_cmd[1]
    tokens = combined.split()
    require(FIRMWARE_TOKEN in tokens, "firmware_class.path token missing or changed in E5BM")
    missing_tokens = [token for token in REQUIRED_CMDLINE_TOKENS if token not in tokens]
    addition = b"".join(b" " + token for token in missing_tokens)
    require(addition == EXPECTED_CMDLINE_ADDITION,
            f"unexpected cmdline additions required: {addition!r}; expected only {EXPECTED_CMDLINE_ADDITION!r}")
    full_cmdline = (combined + addition).decode("ascii")
    expected_cmd = [orig_cmd[0], orig_cmd[1] + addition]

    BUILD["run_to_file"](
        ["python3", R / "exp-boot1/pack_boot.py", IMAGE, kernel, ramdisk, dtb, full_cmdline],
        logs / "pack.log",
    )

    packed = IMAGE.read_bytes()
    actual = BUILD["unpack"](packed)
    packed_cmd = BUILD["cmdline_fields"](packed)
    require(actual["kernel"] == base["kernel"], "kernel changed")
    require(actual["dtb"] == base["dtb"], "DTB changed")
    require(actual["ramdisk"] == ramdisk.read_bytes(), "ramdisk readback mismatch")
    require(packed_cmd == expected_cmd, f"cmdline readback mismatch: {packed_cmd!r} != {expected_cmd!r}")
    require(len(packed) < 96 * 1024**2, "boot image size exceeds 96 MiB limit")

    readback = BUILD["blob_map"](actual["ramdisk"])
    expected_members = {
        **members,
        HELPER_MEMBER: helper.read_bytes(),
        KGSL_MEMBER: new_kgsl_bytes,
    }
    require(readback == expected_members,
            "unexpected CPIO delta (only msm_kgsl.ko and fx3-drm-test may change)")
    modules = sorted(k for k in readback if k.startswith(b"lib/modules/5.15/") and k.endswith(b".ko"))
    require(len(modules) == 71, f"expected 71 modules, got {len(modules)}")
    unchanged_modules = [m for m in modules if m != KGSL_MEMBER]
    require(all(readback[m] == members[m] for m in unchanged_modules),
            "a module other than msm_kgsl.ko changed")

    BUILD["run_to_file"](
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", IMAGE],
        G / "offline-gate.txt",
    )

    sha = BUILD["digest"]
    primary = packed_cmd[0].rstrip(b" ")
    proof = [
        f"image {sha(packed)} {len(packed)} bytes",
        f"E5BM base {E5BM_SHA} {len(original)} bytes",
        f"kernel {sha(actual['kernel'])} {len(actual['kernel'])} bytes (byte-identical to E5BH/E5BJ/E5BL/E5BM)",
        f"dtb {sha(actual['dtb'])} {len(actual['dtb'])} bytes (byte-identical to E5BJ/E5BL/E5BM)",
        f"ramdisk {sha(actual['ramdisk'])} {len(actual['ramdisk'])} bytes (2 files replaced: lib/modules/5.15/msm_kgsl.ko, fx3-drm-test)",
        f"msm_drm.ko {sha(readback[DRM_MEMBER])} {len(readback[DRM_MEMBER])} bytes (byte-identical to E5BM)",
        f"modules.options {sha(readback[OPTIONS_MEMBER])} {len(readback[OPTIONS_MEMBER])} bytes (byte-identical to E5BM; no msm_kgsl option line)",
        f"fx3-drm-test {sha(helper.read_bytes())} {len(helper.read_bytes())} bytes (legacy /data KGSL override removed; display/backlight diagnostics kept)",
        f"msm_kgsl.ko {sha(new_kgsl_bytes)} {len(new_kgsl_bytes)} bytes (E5BM 11-stage probe; compiled fx3_kgsl_stop_stage=9, fx3_kgsl_wdt_sec=0)",
        f"msm_kgsl ABI: {len(new_vers)} imports identical to E5BM, 0 CRC mismatches, vermagic identical",
        f"compiled default ELF evidence: fx3_kgsl_stop_stage=9 in {defaults['fx3_kgsl_stop_stage']['section']}; fx3_kgsl_wdt_sec=0 in {defaults['fx3_kgsl_wdt_sec']['section']}",
        f"cmdline[512] {primary.decode()} (byte-identical to E5BM, space padding={len(packed_cmd[0])-len(primary)})",
        f"extra_cmdline[1024] {packed_cmd[1].decode()} (E5BM extra cmdline plus only 'panic=5'; firmware_class.path intact)",
        "CPIO exact replacements (2): fx3-drm-test, lib/modules/5.15/msm_kgsl.ko",
        "PASS byte-identical E5BM Image, DTB, cmdline[512], firmware_class.path, msm_drm.ko, modules.options, and other 70 modules",
    ]
    (G / "payload-readback.txt").write_text("\n".join(proof) + "\n")

    artifacts = [
        IMAGE,
        dtb,
        ramdisk,
        msm_kgsl,
        helper,
        G / "patches/0001-kgsl-e5b-provider-stubs.patch",
        G / "patches/0002-kgsl-e5bm-stage-probe.patch",
        G / "patches/0003-kgsl-e5bo-compiled-defaults.patch",
        G / "src/fx3-e5bo-zapstop.c",
        G / "scripts/build-kgsl.sh",
        G / "scripts/verify-e5bo.py",
        G / "pack.py",
    ]
    (G / "SHA256SUMS").write_text(
        "".join(f"{sha(p.read_bytes())}  {p.relative_to(G)}\n" for p in artifacts if p.is_file())
    )
    (G / "ALLOW_RUN").write_text(
        "Temporary E5BO deterministic KGSL zap-stop diagnostic image (base E5BM; compiled fx3_kgsl_stop_stage=9, fx3_kgsl_wdt_sec=0; no /data KGSL override) on USB serial 7f95dee9 (PEDM00/OP4E5D).\n"
        f"{sha(packed)}  {IMAGE.name}\n"
        "Exactly one fastboot boot only after operator verification of the active STOP_ALL_TESTS disposition. Do not write or erase any partition. Do not create or modify /data/local/tmp/fx3_kgsl_stage or fx3_kgsl_wdt_sec; this image does not consume them.\n"
    )
    print("\n".join(proof))


if __name__ == "__main__":
    main()
