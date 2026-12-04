#!/usr/bin/env python3
"""Pack and verify the PEDM00 touch/power-key modules on the pinned Stage 6 boot."""

import argparse
import gzip
import hashlib
import io
import json
import os
import runpy
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE_DIR = ROOT / "fx3_device_analysis/review-battery-20261204/slice-battery-stage6"
BASE_IMAGE = BASE_DIR / "boot.img"
BASE_SHA = "4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748"
IMAGE = HERE / "boot.img"
OUT = Path("/tmp/e5d9-v8-kernel-out")
EXPECTED_VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"
EXPECTED_RELEASE = EXPECTED_VERMAGIC.split()[0]
BASE_MSM_DRM_VERMAGIC = "5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64"
VMLINUX_SHA = "e301aa127094b0c4226fb79b5f3b4f2b0b53b0bcda638233e6c4f88a5c48bb92"
SYMVERS_SHA = "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f"
CONFIG_SHA = "e9e5fa7ba91b2a11b97036abf80f2b63a2411530a979386fa349b76e93eb8786"
KERNEL_SHA = "94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53"
DTB_SHA = "8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae"
PAGE = 4096
MODULE_DIR = b"lib/modules/5.15/"
LOAD_MEMBER = MODULE_DIR + b"modules.load"
DEP_MEMBER = MODULE_DIR + b"modules.dep"
OPTIONS_MEMBER = MODULE_DIR + b"modules.options"
SMEM_MEMBER = MODULE_DIR + b"smem.ko"
BATTERY_MODULE = b"fx3_battery_bringup.ko"

# smem.ko is replaced in its existing CPIO slot. The remaining modules are
# appended to modules.load in this provider-before-consumer order.
LOAD_APPEND = [
    "buildvariant.ko",
    "oplusboot.ko",
    "oplus_project.ko",
    "oplus_bsp_fw_update.ko",
    "panel_event_notifier.ko",
    "fingerprint_spi.ko",
    "i2c-qcom-geni.ko",
    "oplus_bsp_tp_custom.ko",
    "oplus_bsp_tp_comon.ko",
    "oplus_bsp_tp_syna_comnon.ko",
    "oplus_bsp_tp_tcm_oncell.ko",
    "qpnp-power-on.ko",
]
KO_NAMES = ["smem.ko", *LOAD_APPEND]
DISPLAY_OPTION = (
    "options oplus_bsp_tp_custom "
    "dsi_display0=synaptics-s3908,mdss_dsi_oplus20061_samsung_1440_3216"
)

STAGE6 = runpy.run_path(str(BASE_DIR / "pack-battery-stage6.py"))
HELPERS = STAGE6["BASE"]
EDIT = runpy.run_path(str(HELPERS["EDIT"]))
parse_entries = HELPERS["edit_entries"]
write_record = EDIT["record"]
image_parts = STAGE6["image_parts"]
split_footer = STAGE6["split_footer"]
sha_bytes = HELPERS["sha"]
LLVM_OBJCOPY = Path(
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/"
    "host/linux-x86/clang-r450784e/bin/llvm-objcopy"
)


class VerifyError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise VerifyError(message)
    print(f"ok: {message}")


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cpio_entries(archive):
    entries = list(parse_entries(gzip.decompress(archive)))
    names = [name for name, *_ in entries]
    require(len(names) == len(set(names)), "CPIO has no duplicate member names")
    return entries


def member_map(entries):
    return {name: (fields, data, raw) for name, fields, data, raw in entries}


def module_paths():
    modules = {path.name: path for path in (HERE / "ko").glob("*.ko")}
    require(set(modules) == set(KO_NAMES),
            f"ko/ contains exactly the {len(KO_NAMES)} staged modules")
    return modules


def parse_symvers(paths):
    providers = {}
    for path in paths:
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            fields = line.split("\t")
            if len(fields) < 4:
                continue
            try:
                crc = int(fields[0], 16) & 0xFFFFFFFF
            except ValueError:
                continue
            symbol, owner = fields[1], fields[2]
            providers.setdefault(symbol, []).append((crc, owner, path))
    return providers


def all_symvers():
    work = HERE / "work"
    paths = [OUT / "Module.symvers"]
    paths.extend(sorted(work.rglob("Module.symvers")))
    paths.extend(sorted(work.rglob("*.Module.symvers")))
    return list(dict.fromkeys(paths))


def module_owner_name(owner):
    if owner == "vmlinux":
        return None
    name = Path(owner).name
    if name.endswith(".o"):
        name = name[:-2]
    if name.endswith(".ko"):
        return name
    return name + ".ko"


def read_undefined(path):
    output = subprocess.check_output(["nm", "-u", str(path)], text=True)
    return output, {line.split()[-1] for line in output.splitlines() if line.split()}


def read_versions(path):
    if not LLVM_OBJCOPY.is_file():
        raise VerifyError(f"llvm-objcopy is missing: {LLVM_OBJCOPY}")
    with tempfile.TemporaryDirectory(prefix="fx3-modversions-") as tmp:
        section = Path(tmp) / "versions.bin"
        subprocess.run(
            [str(LLVM_OBJCOPY), "--dump-section", f"__versions={section}", str(path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        raw = section.read_bytes()
    if len(raw) % 64:
        raise VerifyError(f"{path.name} __versions is not composed of pinned 64-byte records")
    versions = {}
    for offset in range(0, len(raw), 64):
        name = raw[offset + 8:offset + 64].split(b"\0", 1)[0].decode(errors="replace")
        if name:
            versions[name] = struct.unpack_from("<Q", raw, offset)[0] & 0xFFFFFFFF
    return versions


def base_provider_bytes(base_members, module_name):
    name = MODULE_DIR + module_name.encode()
    if name not in base_members:
        return None
    return base_members[name][1]


def module_symbol_closure(base_members, write_logs=True):
    modules = module_paths()
    providers = parse_symvers(all_symvers())
    staged_names = set(modules)
    closure_log = []
    nm_log = []
    dependencies = {}
    base_references = HERE / "work/reference-modules"
    verified_base_providers = set()

    for module_name in KO_NAMES:
        module_path = modules[module_name]
        vermagic = subprocess.check_output(
            ["modinfo", "-F", "vermagic", str(module_path)], text=True
        ).strip()
        require(vermagic == EXPECTED_VERMAGIC, f"{module_name} vermagic matches exact target")
        if module_name == "i2c-qcom-geni.ko":
            aliases = subprocess.check_output(
                ["modinfo", "-F", "alias", str(module_path)], text=True
            ).splitlines()
            require(any("qcom,i2c-geni" in alias for alias in aliases),
                    "i2c-qcom-geni.ko has the target qcom,i2c-geni DT modalias")
        nm_output, undefined = read_undefined(module_path)
        versions = read_versions(module_path)
        nm_log.extend([f"### {module_name}", f"vermagic: {vermagic}", "nm -u:", nm_output])
        module_deps = set()
        closure_log.append(f"[{module_name}] undefined={len(undefined)}")

        for symbol in sorted(undefined | set(versions)):
            candidates = providers.get(symbol, [])
            if not candidates:
                raise VerifyError(f"{module_name}: unresolved symbol {symbol}")
            version_crc = versions.get(symbol)
            matching = [entry for entry in candidates if version_crc is None or entry[0] == version_crc]
            if not matching:
                raise VerifyError(f"{module_name}: {symbol} import CRC has no matching provider")

            def rank(entry):
                crc, owner, symvers = entry
                owner_module = module_owner_name(owner)
                if owner == "vmlinux":
                    return (0, str(symvers))
                if owner_module in staged_names:
                    return (1, owner_module)
                if owner_module and base_provider_bytes(base_members, owner_module):
                    return (2, owner_module)
                return (3, owner)

            selected = sorted(matching, key=rank)[0]
            crc, owner, symvers_path = selected
            owner_module = module_owner_name(owner)
            if owner_module and owner_module != module_name:
                if owner_module not in staged_names:
                    provider_data = base_provider_bytes(base_members, owner_module)
                    if provider_data is None:
                        raise VerifyError(f"{module_name}: provider {owner_module} is absent from base CPIO")
                    if owner_module not in verified_base_providers:
                        ref_module = base_references / owner_module
                        if ref_module.is_file():
                            if ref_module.read_bytes() != provider_data:
                                raise VerifyError(f"base provider {owner_module} differs from its reference bytes")
                            ref_vermagic = subprocess.check_output(
                                ["modinfo", "-F", "vermagic", str(ref_module)], text=True
                            ).strip()
                            if ref_vermagic != EXPECTED_VERMAGIC:
                                raise VerifyError(f"base provider {owner_module} vermagic mismatch: {ref_vermagic}")
                            require(True, f"base provider {owner_module} matches reference bytes and target vermagic")
                        verified_base_providers.add(owner_module)
                module_deps.add(owner_module)
            closure_log.append(
                f"  {symbol}\tcrc=0x{crc:08x}\tprovider={owner}\tsymvers={symvers_path.name}"
            )

        dependencies[module_name] = sorted(module_deps)
        closure_log.append("  module dependencies: " + (", ".join(sorted(module_deps)) or "none"))

    if write_logs:
        (HERE / "logs/nm-u.txt").write_text("\n".join(nm_log))
        (HERE / "logs/symbol-closure.txt").write_text("\n".join(closure_log) + "\n")
    return dependencies


def load_base():
    require(sha_file(BASE_IMAGE) == BASE_SHA, f"Stage 6 base boot.img SHA-256 is pinned ({BASE_SHA})")
    parts = image_parts(BASE_IMAGE, BASE_SHA)
    require(sha_bytes(parts["kernel"]) == KERNEL_SHA, f"base Image SHA-256 is pinned ({KERNEL_SHA})")
    require(sha_bytes(parts["dtb"]) == DTB_SHA, f"base DTB SHA-256 is pinned ({DTB_SHA})")
    archive, footer = split_footer(parts["ramdisk"])
    entries = cpio_entries(archive)
    return parts, archive, footer, entries, member_map(entries)


def module_dep_rows(dependencies):
    rows = []
    for module_name in LOAD_APPEND:
        deps = dependencies[module_name]
        rows.append(f"{module_name}:" + (" " + " ".join(deps) if deps else ""))
    return rows


def new_load_data(old_data):
    old_lines = old_data.decode().splitlines()
    require("qpnp-smb5-main.ko" in old_lines, "qpnp-smb5-main.ko exists in the base modules.load")
    require("fx3_battery_bringup.ko" not in old_lines, "battery bring-up module is absent from the base load list")
    require(not (set(LOAD_APPEND) & set(old_lines)), "all appended modules are new load-list entries")
    return old_data + "".join(name + "\n" for name in LOAD_APPEND).encode()


def new_dep_data(old_data, dependencies):
    old_lines = old_data.decode().splitlines()
    existing = {line.split(":", 1)[0] for line in old_lines if ":" in line}
    require(not (set(LOAD_APPEND) & existing), "no appended module already has a modules.dep row")
    rows = module_dep_rows(dependencies)
    return old_data + "".join(row + "\n" for row in rows).encode(), rows


def new_options_data(old_data):
    lines = old_data.decode().splitlines()
    require(not any(line.startswith("options oplus_bsp_tp_custom ") for line in lines),
            "base modules.options has no stale custom-touch options")
    prefix = old_data if not old_data or old_data.endswith(b"\n") else old_data + b"\n"
    return prefix + DISPLAY_OPTION.encode() + b"\n"


def changed_payloads(base_members, dependencies):
    modules = module_paths()
    old_load = base_members[LOAD_MEMBER][1]
    old_dep = base_members[DEP_MEMBER][1]
    old_options = base_members[OPTIONS_MEMBER][1]
    dep_data, dep_rows = new_dep_data(old_dep, dependencies)
    replace = {
        LOAD_MEMBER: new_load_data(old_load),
        DEP_MEMBER: dep_data,
        OPTIONS_MEMBER: new_options_data(old_options),
        SMEM_MEMBER: modules["smem.ko"].read_bytes(),
    }
    add = {MODULE_DIR + name.encode(): modules[name].read_bytes() for name in LOAD_APPEND}
    return replace, add, dep_rows


def build():
    verify_target_pins()
    parts, archive, footer, entries, base_members = load_base()
    dependencies = module_symbol_closure(base_members)
    replace, add, dep_rows = changed_payloads(base_members, dependencies)
    require("lib/modules/5.15/machine_dlkm.ko".encode() in base_members,
            "module CPIO metadata template exists")

    writer = write_record
    names = {name for name, *_ in entries}
    require(set(replace) <= names, "all replaced CPIO records exist in the pinned base")
    require(not (set(add) & names), "new module paths do not collide with base records")
    template = base_members[MODULE_DIR + b"machine_dlkm.ko"][0]
    next_inode = max(fields[0] for _, fields, _, _ in entries) + 1
    packed_records = []
    for name, fields, data, raw in entries:
        if name in replace:
            raw = writer(fields, name, replace[name])
        if name == b"TRAILER!!!":
            for add_name in (MODULE_DIR + item.encode() for item in LOAD_APPEND):
                add_fields = template.copy()
                add_fields[0] = next_inode
                next_inode += 1
                packed_records.append(writer(add_fields, add_name, add[add_name]))
        packed_records.append(raw)

    cpio = b"".join(packed_records)
    stream = io.BytesIO()
    with gzip.GzipFile(fileobj=stream, mode="wb", compresslevel=9, mtime=0, filename="") as gz:
        gz.write(cpio)
    new_archive = stream.getvalue()
    new_ramdisk = new_archive + bytes(-len(new_archive) % 4) + footer

    header = bytearray(BASE_IMAGE.read_bytes()[:PAGE])
    struct.pack_into("<I", header, 16, len(new_ramdisk))
    pad = lambda data: data + bytes(-len(data) % PAGE)
    packed = header + pad(parts["kernel"]) + pad(new_ramdisk) + pad(parts["dtb"])
    tmp = IMAGE.with_suffix(".img.tmp")
    tmp.write_bytes(packed)
    image_parts(tmp, sha_bytes(packed))
    tmp.replace(IMAGE)
    image_sha = sha_file(IMAGE)
    (HERE / "boot.img.sha256").write_text(f"{image_sha}  boot.img\n")
    (HERE / "logs/modules.load.added.txt").write_text("".join(x + "\n" for x in LOAD_APPEND))
    (HERE / "logs/modules.dep.added.txt").write_text("".join(x + "\n" for x in dep_rows))
    print(f"base boot.img SHA-256 {BASE_SHA}")
    print(f"packed boot.img {len(packed)} bytes SHA-256 {image_sha}")


def verify_target_pins():
    require((OUT / "include/config/kernel.release").read_text().strip() == EXPECTED_RELEASE,
            "pinned kernel.release matches expected target")
    require(sha_file(OUT / "vmlinux") == VMLINUX_SHA, "pinned vmlinux is unchanged")
    require(sha_file(OUT / "Module.symvers") == SYMVERS_SHA, "pinned Module.symvers is unchanged")
    require(sha_file(OUT / ".config") == CONFIG_SHA, "pinned .config is unchanged")


def verify_base_display_notifier(base_members):
    data = base_members[MODULE_DIR + b"msm_drm.ko"][1]
    with tempfile.TemporaryDirectory(prefix="fx3-stage6-msm-drm-") as tmp:
        path = Path(tmp) / "msm_drm.ko"
        path.write_bytes(data)
        vermagic = subprocess.check_output(["modinfo", "-F", "vermagic", str(path)], text=True).strip()
        undefined = subprocess.check_output(["nm", "-u", str(path)], text=True)
    imports = [line.split()[-1] for line in undefined.splitlines() if line.split()]
    qcom_events = sorted(name for name in imports if name.startswith("panel_event_"))
    report = (
        f"Stage 6 msm_drm.ko SHA-256: {sha_bytes(data)}\n"
        f"vermagic: {vermagic}\n"
        f"imports of panel_event_*: {qcom_events or 'none'}\n"
    )
    (HERE / "logs/base-display-notifier.txt").write_text(report)
    require(vermagic == BASE_MSM_DRM_VERMAGIC,
            "base msm_drm.ko retains its pre-existing g8 vermagic cohort")
    require("panel_event_notification_trigger" not in imports,
            "base msm_drm.ko has no import of the QCOM panel-event trigger")


def verify():
    verify_target_pins()
    base_parts, old_archive, old_footer, old_entries, old_members = load_base()
    verify_base_display_notifier(old_members)
    image_sha = sha_file(IMAGE)
    sidecar = HERE / "boot.img.sha256"
    require(sidecar.is_file() and sidecar.read_text().split()[0] == image_sha,
            "boot.img SHA-256 matches its sidecar")
    candidate_parts = image_parts(IMAGE, image_sha)
    old_image = BASE_IMAGE.read_bytes()
    new_image = IMAGE.read_bytes()

    require(candidate_parts["kernel"] == base_parts["kernel"],
            f"kernel Image byte-identical ({KERNEL_SHA})")
    require(candidate_parts["dtb"] == base_parts["dtb"], f"DTB byte-identical ({DTB_SHA})")
    require(old_image[:16] == new_image[:16] and old_image[20:PAGE] == new_image[20:PAGE],
            "boot header changes only the ramdisk-size field")

    new_archive, new_footer = split_footer(candidate_parts["ramdisk"])
    require(new_footer == old_footer,
            f"bootconfig/footer unchanged ({len(new_footer)} bytes, SHA-256 {sha_bytes(new_footer)})")
    new_entries = cpio_entries(new_archive)
    new_members = member_map(new_entries)
    old_names, new_names = set(old_members), set(new_members)
    added = sorted(new_names - old_names)
    removed = sorted(old_names - new_names)
    changed = sorted(name for name in old_names & new_names
                     if old_members[name][2] != new_members[name][2])
    expected_add = sorted(MODULE_DIR + name.encode() for name in LOAD_APPEND)
    expected_changed = sorted([LOAD_MEMBER, DEP_MEMBER, OPTIONS_MEMBER, SMEM_MEMBER])
    require(added == expected_add,
            f"CPIO additions are exactly the {len(LOAD_APPEND)} new modules: " + ", ".join(x.decode() for x in added))
    require(not removed, "no CPIO records were removed")
    require(changed == expected_changed,
            "only modules.load, modules.dep, modules.options, and smem.ko changed")
    old_order = [name for name, *_ in old_entries if name != b"TRAILER!!!"]
    new_order = [name for name, *_ in new_entries if name != b"TRAILER!!!"]
    expected_order = old_order + [MODULE_DIR + name.encode() for name in LOAD_APPEND]
    require(new_order == expected_order and new_entries[-1][0] == b"TRAILER!!!",
            "existing CPIO member order is unchanged and new modules are appended before the trailer")

    dependencies = module_symbol_closure(old_members)
    replace, add, dep_rows = changed_payloads(old_members, dependencies)
    for name, data in replace.items():
        require(new_members[name][1] == data, f"{name.decode()} has expected replacement bytes")
    for name, data in add.items():
        require(new_members[name][1] == data, f"{name.decode()} equals staged module bytes")
        fields = new_members[name][0]
        require(fields[1] == 0o100644 and fields[4] == 1,
                f"{name.decode()} uses regular-file mode 0644 and nlink 1")

    old_load_lines = old_members[LOAD_MEMBER][1].decode().splitlines()
    new_load_lines = new_members[LOAD_MEMBER][1].decode().splitlines()
    require(new_load_lines[:len(old_load_lines)] == old_load_lines and
            new_load_lines[len(old_load_lines):] == LOAD_APPEND,
            "modules.load preserves every original row and appends the provider-ordered list")
    require(new_load_lines.index("qpnp-smb5-main.ko") == old_load_lines.index("qpnp-smb5-main.ko"),
            f"qpnp-smb5-main.ko remains at original line {old_load_lines.index('qpnp-smb5-main.ko') + 1}")
    require(BATTERY_MODULE.decode() not in new_load_lines and
            not any(name.endswith(BATTERY_MODULE) for name in new_names),
            "fx3_battery_bringup.ko remains out of the CPIO and load list")

    old_dep_lines = old_members[DEP_MEMBER][1].decode().splitlines()
    new_dep_lines = new_members[DEP_MEMBER][1].decode().splitlines()
    require(new_dep_lines[:len(old_dep_lines)] == old_dep_lines and
            new_dep_lines[len(old_dep_lines):] == dep_rows,
            "modules.dep preserves old rows and appends the exact generated rows")
    old_options = old_members[OPTIONS_MEMBER][1]
    new_options = new_members[OPTIONS_MEMBER][1]
    require(new_options == (old_options if old_options.endswith(b"\n") else old_options + b"\n") +
            DISPLAY_OPTION.encode() + b"\n",
            "modules.options preserves its original bytes and adds the DTBO-matched panel parameter")

    require(len([n for n in new_names if n.endswith(b".ko")]) ==
            len([n for n in old_names if n.endswith(b".ko")]) + len(LOAD_APPEND),
            f"module record count increases by exactly {len(LOAD_APPEND)}; smem is replaced in place")
    for name in (b"device_info.ko", b"boot_mode.ko"):
        base_data = old_members[MODULE_DIR + name][1]
        reference = HERE / "work/reference-modules" / name.decode()
        require(reference.is_file() and base_data == reference.read_bytes(),
                f"{name.decode()} imported-symbol provider matches the original base module")
        vermagic = subprocess.check_output(["modinfo", "-F", "vermagic", str(reference)], text=True).strip()
        require(vermagic == EXPECTED_VERMAGIC, f"{name.decode()} has exact target vermagic")

    ko_files = module_paths()
    for name in KO_NAMES:
        ko_sha = sha_file(ko_files[name])
        print(f"module {name}\tvermagic={EXPECTED_VERMAGIC}\tsha256={ko_sha}")
    sums = []
    for path in sorted(ko_files.values(), key=lambda p: p.name):
        sums.append(f"{sha_file(path)}  ko/{path.name}")
    sums.append(f"{image_sha}  boot.img")
    (HERE / "SHA256SUMS").write_text("\n".join(sums) + "\n")

    delta_lines = [f"added\t{name.decode()}" for name in added]
    delta_lines.extend(f"changed\t{name.decode()}" for name in changed)
    (HERE / "CPIO-DELTA.txt").write_text("\n".join(delta_lines) + "\n")
    print("CPIO delta:")
    for line in delta_lines:
        print("  " + line)
    print("modules.load rows appended:")
    for line in LOAD_APPEND:
        print("  " + line)
    print("modules.dep rows appended:")
    for line in dep_rows:
        print("  " + line)
    print("modules.options row added:")
    print("  " + DISPLAY_OPTION)
    print(f"boot.img SHA-256 {image_sha}, {len(new_image)} bytes")
    print("VERIFY PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        (build if args.build else verify)()
    except (OSError, subprocess.CalledProcessError, KeyError, ValueError, VerifyError) as error:
        sys.exit(f"VERIFY/BUILD FAIL: {error}")


if __name__ == "__main__":
    main()
