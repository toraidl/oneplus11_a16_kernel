#!/usr/bin/env python3
"""Rebuild the isolated 32-module SS-PHY provider boot candidate."""
from __future__ import annotations

import gzip
import hashlib
import difflib
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SOURCE = HERE / "source"
BASE = SOURCE / "base-candidate"
OUT = HERE / "candidate"
COMPILER = Path(
    "/home/bruce/kernel_build/oneplus11_a16/kernel_platform/"
    "prebuilts/clang/host/linux-x86/clang-r450784e/bin/clang"
)
TARGET_MODULE = "modules/phy-msm-ssusb-qmp.ko"
TARGET_COMPATIBLE = "qcom,usb-ssphy-qmp-dp-combo"
TARGET_REG = [0x088E8000, 0x3000]
TARGET_FULLPATH = "/soc/ssphy@88e8000"
PDPHY_COMPATIBLE = "qcom,qpnp-pdphy"
PDPHY_REG = [0x1700, 0x100]
PDPHY_FULLPATH = "/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700"
EXPECTED_BASE_IMAGE = "49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af"
EXPECTED_KERNEL = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
EXPECTED_DTB = "fbbc3359587697fd572097014290f5f5a0efc0f30e8c3fd0902de136cc332aca"
EXPECTED_DTBO = "6bee2bd77ef98ac154fa26c6415605985270b804f3a8803e5b1a58ed29169f99"
EXPECTED_DTBO_ENTRY = "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6"
EXPECTED_MODULE = "a7c0f5db289182e1af1a77619aafe0b9708571c52b240029497bdddd597ded0d"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_newc(data: bytes) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    off = 0
    while off + 110 <= len(data):
        header = data[off : off + 110]
        if header[:6] != b"070701":
            raise ValueError(f"bad newc magic at offset {off}")
        fields = [int(header[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
        size, namesize = fields[6], fields[11]
        name_start = off + 110
        name_end = name_start + namesize
        if namesize < 1 or name_end > len(data):
            raise ValueError("invalid newc name size")
        name = data[name_start : name_end - 1].decode("utf-8")
        payload_start = (name_end + 3) & ~3
        payload_end = payload_start + size
        next_off = (payload_end + 3) & ~3
        if payload_end > len(data) or next_off > len(data):
            raise ValueError(f"truncated newc entry {name}")
        rows.append(
            {
                "name": name,
                "fields": fields,
                "payload": data[payload_start:payload_end],
                "raw": data[off:next_off],
            }
        )
        off = next_off
        if name == "TRAILER!!!":
            if any(data[off:]):
                raise ValueError("unexpected bytes after CPIO trailer")
            return rows
    raise ValueError("missing CPIO trailer")


def newc_entry(name: str, payload: bytes, mode: int, ino: int) -> bytes:
    encoded = name.encode() + b"\0"
    fields = [ino, mode, 0, 1, 1, 0, len(payload), 0, 0, 0, 0, len(encoded), 0]
    header = b"070701" + b"".join(f"{x:08x}".encode() for x in fields)
    record = header + encoded
    record += b"\0" * ((-len(record)) & 3)
    record += payload
    record += b"\0" * ((-len(record)) & 3)
    return record


def create_init_source() -> bytes:
    base = (BASE / "init_kexecfull.c").read_text()
    original = base
    helper = (SOURCE / "ssphy_runtime.c.inc").read_text()
    block = (SOURCE / "ssphy_load_block.c.inc").read_text()
    diag_anchor = "static void diag(void){"
    phase_anchor = (
        '\tklog("FX3ISO: phase=usbpd-pdphy-live-iio-gated; '
        'ssphy_generic_phy_redriver_eud_dwc3_loads=0\\n");'
    )
    if base.count(diag_anchor) != 1 or base.count(phase_anchor) != 1:
        raise ValueError("baseline init anchors are not unique")
    if "SSPHY-LOAD" in base or "ssphy_runtime" in base:
        raise ValueError("baseline init already contains SS-PHY candidate code")
    wrong_device_probe = (
        '\tif(exists("/sys/bus/platform/devices/88eb000.ssphy/driver"))'
        'klog("FX3DIAG: 88eb000.ssphy BOUND\\n");else '
        'klog("FX3DIAG: 88eb000.ssphy not-bound\\n");'
    )
    dynamic_device_probe = (
        '\t{char device[192] = "", driver[512] = "";'
        'ssphy_platform_match("/soc/ssphy@88e8000", device, driver);}'
    )
    if base.count(wrong_device_probe) != 1:
        raise ValueError("baseline 88eb000 diagnostic anchor is not unique")
    base = base.replace(wrong_device_probe, dynamic_device_probe, 1)
    base = base.replace(diag_anchor, helper + "\n" + diag_anchor, 1)
    base = base.replace(phase_anchor, block, 1)
    (OUT / "init_kexecfull.patch").write_text(
        "".join(
            difflib.unified_diff(
                original.splitlines(True),
                base.splitlines(True),
                fromfile="frozen-baseline-init.c",
                tofile="ssphy-provider-init.c",
            )
        )
    )
    return base.encode()


def module_imports(module: Path) -> list[tuple[str, int]]:
    result = subprocess.run(
        ["modprobe", "--show-modversions", str(module)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"cannot read module imports for {module}: {result.stderr.strip()}")
    imports = []
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0].startswith("0x"):
            imports.append((fields[1], int(fields[0], 16)))
    return imports


def parse_symvers(path: Path) -> dict[str, tuple[int, str]]:
    values: dict[str, tuple[int, str]] = {}
    for line in path.read_text(errors="replace").splitlines():
        fields = line.split("\t")
        if len(fields) < 3 or not fields[0].startswith("0x"):
            continue
        name, crc, owner = fields[1], int(fields[0], 16), fields[2]
        if name in values and values[name][0] != crc:
            raise ValueError(f"conflicting CRC for {name} in {path}")
        values[name] = (crc, owner)
    return values


def build_module_dependency_map(module_blobs: dict[str, bytes]) -> dict[str, list[str]]:
    kernel_symvers = SOURCE / "kernel/kernel-Module.symvers"
    peer_symvers = SOURCE / "kernel/peer-Module.symvers"
    kernel = parse_symvers(kernel_symvers)
    peers = parse_symvers(peer_symvers)
    packaged = {Path(path).stem: path for path in module_blobs}
    edges: dict[str, set[str]] = {path: set() for path in module_blobs}
    problems: list[dict[str, str]] = []
    import_count = 0

    for name, blob in module_blobs.items():
        temp = OUT / ".abi-module.tmp.ko"
        temp.write_bytes(blob)
        imports = module_imports(temp)
        import_count += len(imports)
        if not any(symbol == "module_layout" for symbol, _ in imports):
            problems.append({"module": name, "reason": "module_layout missing"})
        for symbol, crc in imports:
            if symbol in kernel:
                actual, _owner = kernel[symbol]
            elif symbol in peers:
                actual, owner = peers[symbol]
                owner_base = Path(owner).name.removesuffix(".ko").removesuffix(".o")
                provider = packaged.get(owner_base)
                if provider is None and owner_base not in ("vmlinux", "built-in"):
                    problems.append(
                        {"module": name, "reason": f"peer provider not packaged: {symbol} from {owner}"}
                    )
                elif provider is not None and provider != name:
                    edges[name].add(provider)
            else:
                problems.append({"module": name, "reason": f"untracked import: {symbol}"})
                continue
            if actual != crc:
                problems.append(
                    {"module": name, "reason": f"CRC mismatch {symbol}: module=0x{crc:08x} target=0x{actual:08x}"}
                )
        temp.unlink()
    if problems:
        raise RuntimeError("module ABI/closure audit failed: " + json.dumps(problems[:12]))

    graph = {name: sorted(deps) for name, deps in edges.items()}
    (OUT / "module-dependency-closure.json").write_text(
        json.dumps(
            {
                "module_count": len(module_blobs),
                "total_imports": import_count,
                "kernel_symvers_sha256": sha(kernel_symvers.read_bytes()),
                "peer_symvers_sha256": sha(peer_symvers.read_bytes()),
                "kernel_first": True,
                "peer_dependencies_are_packaged": True,
                "modules": graph,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    return graph


def cpio_with_changes(base_cpio: bytes, init_blob: bytes, module_blob: bytes,
                      dependency_graph: dict[str, list[str]]) -> tuple[bytes, list[dict[str, object]]]:
    rows = parse_newc(base_cpio)
    by_name = {str(r["name"]): r for r in rows}
    if len(by_name) != len(rows):
        raise ValueError("duplicate paths in baseline CPIO")
    module_entries = {
        str(r["name"]): bytes(r["payload"])
        for r in rows
        if str(r["name"]).startswith("modules/") and str(r["name"]).endswith(".ko")
    }
    if len(module_entries) != 31:
        raise ValueError(f"expected 31 baseline modules, found {len(module_entries)}")
    if TARGET_MODULE in by_name:
        raise ValueError("SS-PHY module already exists in baseline CPIO")
    if "modules.dep" in by_name:
        raise ValueError("baseline CPIO unexpectedly contains modules.dep")
    module_entries[TARGET_MODULE] = module_blob
    dependency_text = "".join(
        f"{name}:" + (" " + " ".join(deps) if deps else "") + "\n"
        for name, deps in sorted(dependency_graph.items())
    ).encode()
    max_ino = max(int(r["fields"][0]) for r in rows if r["name"] != "TRAILER!!!")
    new_module = newc_entry(TARGET_MODULE, module_blob, 0o100644, max_ino + 1)
    new_dep = newc_entry("modules.dep", dependency_text, 0o100644, max_ino + 2)
    out: list[bytes] = []
    diffs: list[dict[str, object]] = []
    for row in rows:
        name = str(row["name"])
        if name == "init":
            out.append(newc_entry(name, init_blob, int(row["fields"][1]), int(row["fields"][0])))
            diffs.append({"path": name, "change": "payload replaced"})
        elif name == "TRAILER!!!":
            out.extend([new_dep, new_module, bytes(row["raw"])])
            diffs.extend(
                [
                    {"path": "modules.dep", "change": "added dependency map"},
                    {"path": TARGET_MODULE, "change": "added module"},
                ]
            )
        else:
            out.append(bytes(row["raw"]))
    new_cpio = b"".join(out)
    result = {str(r["name"]): r for r in parse_newc(new_cpio)}
    if len(result) != len(rows) + 2:
        raise ValueError("CPIO entry count changed unexpectedly")
    for name, payload in module_entries.items():
        if bytes(result[name]["payload"]) != payload:
            raise ValueError(f"module payload changed while repacking: {name}")
    return new_cpio, diffs


def read_bootv2(image: bytes) -> dict[str, object]:
    if image[:8] != b"ANDROID!":
        raise ValueError("boot image magic mismatch")
    kernel_size = struct.unpack_from("<I", image, 8)[0]
    ramdisk_size = struct.unpack_from("<I", image, 16)[0]
    version = struct.unpack_from("<I", image, 40)[0]
    dtb_size = struct.unpack_from("<I", image, 1648)[0]
    page = struct.unpack_from("<I", image, 36)[0]
    if version != 2 or page != 4096:
        raise ValueError("unexpected boot-v2 header/page size")
    k0 = page
    r0 = k0 + ((kernel_size + page - 1) // page) * page
    d0 = r0 + ((ramdisk_size + page - 1) // page) * page
    if image[k0 + kernel_size : r0] != b"\0" * (r0 - k0 - kernel_size):
        raise ValueError("kernel padding mismatch")
    if image[r0 + ramdisk_size : d0] != b"\0" * (d0 - r0 - ramdisk_size):
        raise ValueError("ramdisk padding mismatch")
    cmd = image[64:576].split(b"\0", 1)[0] + image[608:1632].split(b"\0", 1)[0]
    return {
        "header_version": version,
        "page_size": page,
        "kernel_size": kernel_size,
        "ramdisk_size": ramdisk_size,
        "dtb_size": dtb_size,
        "kernel_offset": k0,
        "ramdisk_offset": r0,
        "dtb_offset": d0,
        "kernel_sha256": sha(image[k0 : k0 + kernel_size]),
        "ramdisk_gzip_sha256": sha(image[r0 : r0 + ramdisk_size]),
        "dtb_sha256": sha(image[d0 : d0 + dtb_size]),
        "cmdline": cmd.decode("ascii"),
        "cmdline_sha256": sha(cmd),
        "all_component_padding_valid": True,
    }


def node_body(dts: str, node_name: str) -> str:
    import re
    match = re.search(rf"(?m)^\s*{re.escape(node_name)}\s*\{{", dts)
    if not match:
        raise ValueError(f"node missing from effective DT: {node_name}")
    opening = dts.index("{", match.start())
    depth = 0
    for pos in range(opening, len(dts)):
        if dts[pos] == "{":
            depth += 1
        elif dts[pos] == "}":
            depth -= 1
            if depth == 0:
                return dts[opening + 1 : pos]
    raise ValueError(f"unterminated node in effective DT: {node_name}")


def node_properties(body: str) -> dict[str, object]:
    import re
    direct: list[str] = []
    depth = 0
    for char in body:
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        elif depth == 0:
            direct.append(char)
    body = "".join(direct)
    props: dict[str, object] = {}
    for match in re.finditer(r"(?m)^\s*([A-Za-z0-9,._+-]+)\s*=\s*<([^>]*)>;", body):
        props[match.group(1)] = [int(x, 16) for x in match.group(2).split()]
    for match in re.finditer(r'(?m)^\s*([A-Za-z0-9,._+-]+)\s*=\s*"([^"\n]*)";', body):
        props[match.group(1)] = [x for x in match.group(2).split(r"\0")]
    for match in re.finditer(r"(?m)^\s*([A-Za-z0-9,._+-]+);\s*$", body):
        props[match.group(1)] = True
    return props


def resolve_phandle(dts: str, phandle: int) -> dict[str, object]:
    import re
    declarations = re.finditer(
        r"(?m)^\s*([A-Za-z0-9,._@+-]+)\s*\{", dts
    )
    matches = []
    for match in declarations:
        body = node_body(dts[match.start() :], match.group(1))
        # node_body starts at a slice and finds the same first node declaration.
        props = node_properties(body)
        if props.get("phandle") == [phandle]:
            matches.append({"node": match.group(1), **props})
    if len(matches) != 1:
        raise ValueError(f"phandle 0x{phandle:x} resolves to {len(matches)} DT nodes")
    return matches[0]


def static_dt_target_readback() -> dict[str, object]:
    dts_path = SOURCE / "dt/candidate-base-plus-stock-dtbo-effective.dts"
    dts = dts_path.read_text()
    dtbo_report = json.loads((SOURCE / "dt/iio-stock-dtbo-readback.json").read_text())
    if dtbo_report["base_dtb_candidate_sha256"] != EXPECTED_DTB:
        raise ValueError("effective-DT readback was not generated from packaged DTB")
    ssphy = node_properties(node_body(dts, "ssphy@88e8000"))
    pdphy = node_properties(node_body(dts, "qcom,usb-pdphy@1700"))
    if ssphy.get("compatible") != [TARGET_COMPATIBLE] or ssphy.get("reg") != TARGET_REG:
        raise ValueError("packaged effective SS-PHY node compatible/reg mismatch")
    if ssphy.get("status") not in (None, ["okay"], ["ok"]):
        raise ValueError("packaged SS-PHY node is disabled")
    if pdphy.get("compatible") != [PDPHY_COMPATIBLE] or pdphy.get("reg") != PDPHY_REG:
        raise ValueError("packaged effective PDPHY node compatible/reg mismatch")
    if ssphy.get("extcon") != pdphy.get("phandle"):
        raise ValueError("packaged SS-PHY extcon does not resolve to PDPHY")
    provider_map = {
        "ssphy_vdd": resolve_phandle(dts, ssphy["vdd-supply"][0]),
        "ssphy_core": resolve_phandle(dts, ssphy["core-supply"][0]),
        "ssphy_extcon": resolve_phandle(dts, ssphy["extcon"][0]),
    }
    clock_refs = ssphy.get("clocks", [])
    providers = []
    for i, name in enumerate(ssphy.get("clock-names", [])):
        phandle = clock_refs[2 * i]
        provider = resolve_phandle(dts, phandle)
        providers.append({"name": name, "phandle": phandle, "provider": provider})
    reset_refs = ssphy.get("resets", [])
    resets = []
    for i, name in enumerate(ssphy.get("reset-names", [])):
        phandle = reset_refs[2 * i]
        resets.append({"name": name, "phandle": phandle, "provider": resolve_phandle(dts, phandle)})
    return {
        "packaged_dtb_sha256": EXPECTED_DTB,
        "stock_dtbo_image_sha256": EXPECTED_DTBO,
        "stock_dtbo_entry0_sha256": EXPECTED_DTBO_ENTRY,
        "stock_dtbo_entry_count": dtbo_report["stock_dtbo_entry_count"],
        "stock_dtbo_modified": dtbo_report["stock_dtbo_modified"],
        "effective_tree_dts_sha256": sha(dts_path.read_bytes()),
        "effective_tree_merge_roundtrip": dtbo_report["stock_dtbo_effective_merge_roundtrip"],
        "ssphy": {
            "of_fullpath": TARGET_FULLPATH,
            "compatible": ssphy["compatible"],
            "reg_cells": ssphy["reg"],
            "status": ssphy.get("status", "absent; enabled by OF default"),
            "phandle": ssphy["phandle"][0],
            "extcon": ssphy["extcon"],
            "vdd_supply": ssphy["vdd-supply"],
            "core_supply": ssphy["core-supply"],
            "clock_names": ssphy["clock-names"],
            "clocks": providers,
            "reset_names": ssphy["reset-names"],
            "resets": resets,
        },
        "pdphy": {
            "of_fullpath": PDPHY_FULLPATH,
            "compatible": pdphy["compatible"],
            "reg_cells": pdphy["reg"],
            "status": pdphy.get("status", "absent; enabled by OF default"),
            "phandle": pdphy["phandle"][0],
        },
        "resolved_supply_and_extcon_nodes": provider_map,
        "iio_gate_readback_sha256": dtbo_report["base_effective_iio_names"] and sha(
            (SOURCE / "dt/iio-stock-dtbo-readback.json").read_bytes()
        ),
    }


def write_exact(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != payload:
        raise RuntimeError(f"refusing to replace non-identical output: {path}")
    path.write_bytes(payload)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    base_image = BASE / "usb-cascade-repair.img"
    frozen_cmdline = (BASE / "cmdline.txt").read_text().strip()
    baseline_img = base_image.read_bytes()
    if sha(baseline_img) != EXPECTED_BASE_IMAGE:
        raise RuntimeError(f"baseline image pin mismatch: {sha(baseline_img)}")
    if sha((BASE / "kernel.Image").read_bytes()) != EXPECTED_KERNEL:
        raise RuntimeError("frozen kernel image mismatch")
    if sha((BASE / "dtb-v3e.dtb").read_bytes()) != EXPECTED_DTB:
        raise RuntimeError("frozen DTB mismatch")
    if sha((SOURCE / "dt/stock-dtbo.img").read_bytes()) != EXPECTED_DTBO:
        raise RuntimeError("stock DTBO image mismatch")
    if sha((SOURCE / "dt/stock-dtbo-entry-0").read_bytes()) != EXPECTED_DTBO_ENTRY:
        raise RuntimeError("stock DTBO entry-0 mismatch")
    if sha((SOURCE / "phy-msm-ssusb-qmp.ko").read_bytes()) != EXPECTED_MODULE:
        raise RuntimeError("SS-PHY module payload differs from pinned dist artifact")

    module = SOURCE / "phy-msm-ssusb-qmp.ko"
    init_source = create_init_source()
    init_c = OUT / "init_kexecfull.c"
    write_exact(init_c, init_source)
    command = [
        str(COMPILER), "--target=aarch64-linux-gnu", "-fuse-ld=lld",
        "-nostdlib", "-static", "-fno-pie", "-fno-builtin",
        "-Werror=implicit-function-declaration", "-Wl,-e,_start",
        "-Wl,--build-id=none", "-O2", "-o", str(OUT / "init_kexecfull"),
        str(init_c),
    ]
    env = os.environ.copy()
    env["TMPDIR"] = str(OUT)
    subprocess.run(command, check=True, env=env)
    compiler_version = subprocess.run(
        [str(COMPILER), "--version"], capture_output=True, text=True, check=True
    ).stdout
    write_exact(OUT / "init-compile-command.txt", (" ".join(command) + "\n").encode())
    write_exact(OUT / "compiler-version.txt", compiler_version.encode())
    base_cpio = (BASE / "initramfs-kcap.cpio").read_bytes()
    original_rows = parse_newc(base_cpio)
    base_modules = {
        str(r["name"]): bytes(r["payload"])
        for r in original_rows
        if str(r["name"]).startswith("modules/") and str(r["name"]).endswith(".ko")
    }
    all_modules = dict(base_modules)
    all_modules[TARGET_MODULE] = module.read_bytes()
    graph = build_module_dependency_map(all_modules)
    cpio, diffs = cpio_with_changes(
        base_cpio, (OUT / "init_kexecfull").read_bytes(), module.read_bytes(), graph
    )
    gz = gzip.compress(cpio, compresslevel=9, mtime=0)
    write_exact(OUT / "initramfs-kcap.cpio", cpio)
    write_exact(OUT / "initramfs-kcap.cpio.gz", gz)
    dep_entry = next(r for r in parse_newc(cpio) if r["name"] == "modules.dep")
    write_exact(OUT / "modules.dep", bytes(dep_entry["payload"]))
    for name in ("kernel.Image", "dtb-v3e.dtb", "cmdline.txt", "pack_boot.py"):
        write_exact(OUT / name, (BASE / name).read_bytes())
    write_exact(OUT / "phy-msm-ssusb-qmp.ko", module.read_bytes())

    pack_command = [
        sys.executable, str(OUT / "pack_boot.py"), str(OUT / "usb-cascade-repair.img"),
        str(OUT / "kernel.Image"), str(OUT / "initramfs-kcap.cpio.gz"),
        str(OUT / "dtb-v3e.dtb"), frozen_cmdline,
    ]
    subprocess.run(pack_command, check=True)
    image = (OUT / "usb-cascade-repair.img").read_bytes()
    boot_readback = read_bootv2(image)
    if boot_readback["kernel_sha256"] != EXPECTED_KERNEL or boot_readback["dtb_sha256"] != EXPECTED_DTB:
        raise RuntimeError("boot-v2 component readback mismatch")
    if boot_readback["cmdline"] != (BASE / "cmdline.txt").read_text().strip():
        raise RuntimeError("boot-v2 cmdline readback mismatch")
    (OUT / "bootv2-readback.json").write_text(json.dumps(boot_readback, indent=2, sort_keys=True) + "\n")
    (OUT / "cpio-entry-diff.json").write_text(json.dumps(diffs, indent=2, sort_keys=True) + "\n")

    # Re-use the strict independent ABI implementation, including module_layout.
    audit_command = [
        sys.executable, str(HERE / "builder/audit_module_abi.py"),
        str(OUT / "initramfs-kcap.cpio.gz"), "--kernel-image", str(OUT / "kernel.Image"),
        "--kernel-symvers", str(SOURCE / "kernel/kernel-Module.symvers"),
        "--peer-symvers", str(SOURCE / "kernel/peer-Module.symvers"),
        "--report", str(OUT / "module-abi-audit.json"),
    ]
    subprocess.run(audit_command, check=True, stdout=subprocess.DEVNULL)
    abi = json.loads((OUT / "module-abi-audit.json").read_text())
    if not abi["all_import_crcs_match"] or abi["module_count"] != 32:
        raise RuntimeError("strict 32-module ABI audit did not pass")
    if diffs != [
        {"path": "init", "change": "payload replaced"},
        {"path": "modules.dep", "change": "added dependency map"},
        {"path": TARGET_MODULE, "change": "added module"},
    ]:
        raise RuntimeError(f"unexpected CPIO diff set: {diffs}")
    diff_record = {
        "changed_paths": [item["path"] for item in diffs],
        "module_count": 32,
        "baseline_module_count": 31,
        "baseline_modules_byte_identical": all(
            next(bytes(r["payload"]) for r in parse_newc(cpio) if r["name"] == name) == payload
            for name, payload in base_modules.items()
        ),
        "new_module_sha256": sha(module.read_bytes()),
        "kernel_sha256": EXPECTED_KERNEL,
        "dtb_sha256": EXPECTED_DTB,
        "cmdline_sha256": sha(frozen_cmdline.encode()),
    }
    (OUT / "cpio-entry-diff-summary.json").write_text(json.dumps(diff_record, indent=2, sort_keys=True) + "\n")
    (OUT / "dt-target-readback.json").write_text(
        json.dumps(static_dt_target_readback(), indent=2, sort_keys=True) + "\n"
    )
    module_source = SOURCE / "kernel/phy-msm-ssusb-qmp.c"
    module_source_text = module_source.read_text()
    probe_start = module_source_text.index("static int msm_ssphy_qmp_probe(")
    probe_end = module_source_text.index("static int msm_ssphy_qmp_remove(", probe_start)
    probe_source = module_source_text[probe_start:probe_end]
    get_clks_start = module_source_text.index("static int msm_ssphy_qmp_get_clks(")
    get_clks_end = module_source_text.index("static void msm_ssphy_qmp_enable_clks(", get_clks_start)
    get_clks_source = module_source_text[get_clks_start:get_clks_end]
    init_start = module_source_text.index("static int msm_ssphy_qmp_init(")
    init_end = module_source_text.index("static int msm_ssphy_qmp_notify_connect(", init_start)
    init_source = module_source_text[init_start:init_end]
    probe_code = re.sub(r"/\*.*?\*/|//[^\n]*", "", probe_source, flags=re.S)
    get_clks_code = re.sub(r"/\*.*?\*/|//[^\n]*", "", get_clks_source, flags=re.S)
    init_code = re.sub(r"/\*.*?\*/|//[^\n]*", "", init_source, flags=re.S)
    if re.search(r"\bmsm_ssphy_qmp_init\s*\(", probe_code) or re.search(r"\busb_phy_init\s*\(", probe_code):
        raise RuntimeError("probe unexpectedly calls the PHY init path")
    source_facts = {
        "module_sha256": EXPECTED_MODULE,
        "source_sha256": sha(module_source.read_bytes()),
        "kbuild_link_command_sha256": sha((SOURCE / "kernel/phy-msm-ssusb-qmp.ko.cmd").read_bytes()),
        "kbuild_compile_command_sha256": sha((SOURCE / "kernel/phy-msm-ssusb-qmp.o.cmd").read_bytes()),
        "driver_name": "msm-usb-ssphy-qmp",
        "of_match": TARGET_COMPATIBLE,
        "probe_calls": [
            "msm_ssphy_qmp_get_clks",
            "devm_reset_control_get",
            "platform_get_resource_byname",
            "devm_ioremap / devm_ioremap_resource",
            "devm_regulator_get",
            "usb_add_phy_dev",
        ],
        "probe_does_not_call_phy_init": not re.search(r"\bmsm_ssphy_qmp_init\s*\(", probe_code) and not re.search(r"\busb_phy_init\s*\(", probe_code),
        "probe_registers_phy_init_callback_only": bool(
            re.search(r"\bphy\s*->\s*phy\s*\.\s*init\s*=\s*msm_ssphy_qmp_init\s*;", probe_code)
        ),
        "probe_clock_side_effect": "clk_set_rate(phy->aux_clk, clk_round_rate(phy->aux_clk, ULONG_MAX))" in get_clks_code,
        "probe_clock_side_effect_note": "msm_ssphy_qmp_get_clks sets aux_clk to clk_round_rate(aux_clk, ULONG_MAX); this is an existing probe-time rate change, but it does not prepare/enable clocks or call PHY init.",
        "probe_enable_or_reset_calls": any(token in probe_code + get_clks_code for token in (
            "clk_prepare_enable", "reset_control_assert", "reset_control_deassert", "writel_relaxed", "readl_relaxed"
        )),
        "phy_init_calls_hardware_paths": any(token in init_code for token in (
            "msm_ssusb_qmp_ldo_enable", "msm_ssphy_qmp_enable_clks", "reset", "writel_relaxed", "readl_relaxed"
        )),
        "resource_map_is_not_register_init": True,
    }
    (OUT / "module-source-audit.json").write_text(json.dumps(source_facts, indent=2, sort_keys=True) + "\n")

    baseline_init = (BASE / "init_kexecfull.c").read_text()
    candidate_init = (OUT / "init_kexecfull.c").read_text()
    def slice_between(text: str, start: str, end: str) -> str:
        a = text.index(start)
        b = text.index(end, a)
        return text[a:b]
    preservation = {
        "baseline_image_sha256": EXPECTED_BASE_IMAGE,
        "iio_14_channel_gate_source_byte_identical": slice_between(
            baseline_init, "static int pdphy_live_iio_gate(void)", "static void diag_pdphy_live(void)"
        ) == slice_between(candidate_init, "static int pdphy_live_iio_gate(void)", "static void diag_pdphy_live(void)"),
        "pdphy_irq_observer_source_byte_identical": slice_between(
            baseline_init, "static void diag_pdphy_irq_actions(void)", "static void diag_usbpd_and_extcon(void)"
        ) == slice_between(candidate_init, "static void diag_pdphy_irq_actions(void)", "static void diag_usbpd_and_extcon(void)"),
        "tlmm_real_direction_observer_source_byte_identical": slice_between(
            baseline_init, "static void diag_tlmm_live(void)", "static void diag_pmic_gpio(void)"
        ) == slice_between(candidate_init, "static void diag_tlmm_live(void)", "static void diag_pmic_gpio(void)"),
        "173_gpio_direction_module_parameters_unchanged": (
            'fx3_diag_real_direction_first=0 fx3_diag_real_direction_last=1000000 '
            'fx3_diag_force_input_first=0 fx3_diag_force_input_last=-1 '
            'fx3_diag_skip_range_first=0 fx3_diag_skip_range_last=-1 fx3_diag_trace_direction=1'
        ) in candidate_init,
        "pdc_module_load_order_source_unchanged": slice_between(
            baseline_init, "\t{\n\t\tklog(\"FX3ISO: pdc_before", "\n\t/*pdc now builtin*/"
        ) == slice_between(candidate_init, "\t{\n\t\tklog(\"FX3ISO: pdc_before", "\n\t/*pdc now builtin*/"),
        "correct_ssphy_old_device_name_probe_removed": "88eb000.ssphy" not in candidate_init,
        "all_required": True,
    }
    preservation["all_required"] = all(
        value for key, value in preservation.items() if key not in ("baseline_image_sha256", "all_required")
    )
    (OUT / "baseline-preservation-audit.json").write_text(json.dumps(preservation, indent=2, sort_keys=True) + "\n")
    if not preservation["all_required"]:
        raise RuntimeError("baseline IIO/PDC/TLMM/IRQ preservation check failed")
    provenance = {
        "baseline_image_sha256": EXPECTED_BASE_IMAGE,
        "image_sha256": sha(image),
        "kernel_sha256": EXPECTED_KERNEL,
        "dtb_sha256": EXPECTED_DTB,
        "stock_dtbo_image_sha256": EXPECTED_DTBO,
        "stock_dtbo_entry0_sha256": EXPECTED_DTBO_ENTRY,
        "new_module_sha256": EXPECTED_MODULE,
        "module_count": 32,
        "cpio_changed_paths": diff_record["changed_paths"],
        "bootv2_payload_cmdline_readback": "PASS",
        "abi_audit": {
            "all_import_crcs_match": abi["all_import_crcs_match"],
            "module_count": abi["module_count"],
            "total_imports": abi["total_imports"],
            "kernel_imports_checked": abi["kernel_imports_checked"],
            "peer_imports_checked": abi["peer_imports_checked"],
            "mismatches": abi["mismatches"],
            "untracked_imports": abi["untracked_imports"],
        },
        "runtime_module_load_performed": False,
        "device_operations_performed": False,
    }
    (OUT / "build-provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    manifest_path = HERE / "SHA256SUMS.txt"
    manifest_lines = []
    for path in sorted(HERE.rglob("*")):
        if not path.is_file() or path == manifest_path or "__pycache__" in path.parts:
            continue
        manifest_lines.append(f"{sha(path.read_bytes())}  {path.relative_to(HERE).as_posix()}\n")
    manifest_path.write_text("".join(manifest_lines))
    print(json.dumps({k: v for k, v in provenance.items() if k != "abi_audit"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
