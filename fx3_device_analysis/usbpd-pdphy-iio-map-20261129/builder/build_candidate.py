#!/usr/bin/env python3
"""Rebuild and statically audit the USBPD/PDPHY standard-DT IIO-map candidate."""
import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
ROOT = TASK.parents[1]
PREV = ROOT / "fx3_device_analysis/usbpd-pdphy-candidate-20261129/candidate"
OUT = TASK / "candidate"
SRC = TASK / "source"
DTTOOLS = ROOT / "oneplus11_a16/kernel_platform/out/kona-thinlto/host/bin"
DTBO = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/mask-baseline/stock-dtbo-entry0"
DTBO_IMG = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/mask-baseline/stock-dtbo.img"
DTBO_MERGE_EVIDENCE = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/mask-baseline/dtbo-merge-evidence.json"
KSV = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/abi/kernel-Module.symvers"
PSV = ROOT / "fx3_device_analysis/hsphy-dpdm-smb5-20261129/source/input/abi/peer-Module.symvers"
MAP_JSON = SRC / "usbpd-smb5-iio-map.json"
OLD_IMAGE_SHA = "4fb4d67b9aecc5a74bceae53252981402fd1676d256c8ec7a32e0d3c4acfa29e"
OLD_DTB_SHA = "0839955a245bb45e3210814833c818c230b1c372bea2daf37c0fccdd075b40db"
OLD_KERNEL_SHA = "0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d"
OLD_CPIO_SHA = "6eff2406ced29781da105b659bae60b5134a2d1e78ce5525e6da2ea0aaa9137c"
DTBO_SHA = "568bfdda1182c544dff3c6b3d5f1aeed0c75210b4c59b5435527c967792c1cf6"
DTBO_IMG_SHA = "6bee2bd77ef98ac154fa26c6415605985270b804f3a8803e5b1a58ed29169f99"
SMB5_PHANDLE = None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shaf(path):
    return sha(Path(path).read_bytes())


def run(args, log):
    result = subprocess.run([str(x) for x in args], text=True, capture_output=True)
    Path(log).write_text("$ " + " ".join(map(str, args)) + "\n" + result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {args}; see {log}")
    return result


def parse_newc(data):
    rows, off = [], 0
    while off + 110 <= len(data):
        h = data[off:off + 110]
        if h[:6] != b"070701":
            raise ValueError(f"bad newc magic at {off}")
        f = [int(h[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesz, size = f[11], f[6]
        no = off + 110
        name = data[no:no + namesz - 1].decode()
        po = (no + namesz + 3) & ~3
        end = po + size
        nxt = (end + 3) & ~3
        if namesz < 1 or nxt > len(data):
            raise ValueError("truncated newc archive")
        rows.append({"name": name, "fields": f, "payload": data[po:end]})
        off = nxt
        if name == "TRAILER!!!":
            if any(data[off:]):
                raise ValueError("nonzero bytes after CPIO trailer")
            return rows
    raise ValueError("missing newc trailer")


def node_block(dts, node):
    matches = list(re.finditer(rf"^(?P<indent>[ \t]*){re.escape(node)}\s*\{{\s*$", dts, re.M))
    if len(matches) != 1:
        raise ValueError(f"expected one target node anchor for {node!r}, found {len(matches)}")
    start = matches[0].start()
    level = 1
    end = dts.find("\n", matches[0].end()) + 1
    while end < len(dts):
        line_end = dts.find("\n", end)
        if line_end < 0:
            line_end = len(dts)
        line = dts[end:line_end]
        opens, closes = line.count("{"), line.count("}")
        level += opens - closes
        end = min(line_end + 1, len(dts))
        if level == 0:
            return start, end, dts[start:end]
    raise ValueError(f"unterminated node block {node!r}")


def prop(block, name):
    first = block.splitlines()[0]
    node_indent = len(first) - len(first.lstrip(" \t"))
    m = re.search(rf"^[ \t]{{{node_indent + 1}}}{re.escape(name)}\s*=\s*(.*?);\s*$", block, re.M)
    return m.group(1) if m else None


def phandle_values(dts):
    return [int(x, 0) for x in re.findall(r"^\s*phandle\s*=\s*<\s*(0x[0-9a-fA-F]+|\d+)\s*>;", dts, re.M)]


def parse_cells(value):
    if value is None:
        return []
    return [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", value)]


def parse_strings(value):
    if value is None:
        return []
    return [part for item in re.findall(r'"([^"]*)"', value) for part in item.split(r"\0")]


def dts_node_properties(dts):
    stack, result = [], {}
    for line in dts.splitlines():
        s = line.strip()
        node = re.match(r"^(?P<name>/|[A-Za-z0-9_.,@+-]+)\s*\{\s*$", s)
        if node:
            stack.append(node.group("name"))
            path = "/" + "/".join(x for x in stack if x != "/")
            result.setdefault(path, {})
            continue
        if s.startswith("};"):
            if stack:
                stack.pop()
            continue
        m = re.match(r"^([A-Za-z0-9_.,#@+-]+)(?:\s*=\s*(.*?))?;\s*$", s)
        if m and stack:
            path = "/" + "/".join(x for x in stack if x != "/")
            result.setdefault(path, {})[m.group(1)] = m.group(2) if m.group(2) is not None else True
    return result


def main():
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit(f"refusing to overwrite non-empty candidate output: {OUT}")
    if shaf(PREV / "usb-cascade-repair.img") != OLD_IMAGE_SHA:
        raise SystemExit("the retained 31-module candidate image digest changed")
    for path, expected in ((PREV / "dtb-v3e.dtb", OLD_DTB_SHA),
                           (PREV / "kernel.Image", OLD_KERNEL_SHA),
                           (PREV / "initramfs-kcap.cpio", OLD_CPIO_SHA),
                           (DTBO, DTBO_SHA), (DTBO_IMG, DTBO_IMG_SHA)):
        if shaf(path) != expected:
            raise SystemExit(f"pinned input hash mismatch: {path}")
    merge_evidence = json.loads(DTBO_MERGE_EVIDENCE.read_text())
    if not merge_evidence.get("dtbo_entry_matches_recorded_dtbo0") or merge_evidence.get("dtbo_table", {}).get("entry_count") != 1:
        raise SystemExit("frozen stock-DTBO evidence no longer confirms its sole entry 0")
    dtbo_image = DTBO_IMG.read_bytes()
    # Android DT table fields are stored big-endian.
    header = struct.unpack_from(">8I", dtbo_image, 0)
    entry = struct.unpack_from(">8I", dtbo_image, header[5])
    if header[0] != 0xD7B7AB1E or header[4] != 1 or entry[1] + entry[0] > len(dtbo_image):
        raise SystemExit("stock DTBO image header or sole entry is invalid")
    if dtbo_image[entry[1]:entry[1] + entry[0]] != DTBO.read_bytes():
        raise SystemExit("pinned stock DTBO entry 0 differs from the actual stock DTBO image")
    OUT.mkdir(parents=True, exist_ok=True)
    logs = SRC / "build-logs"
    logs.mkdir(exist_ok=True)

    mapping = json.loads(MAP_JSON.read_text())
    names = [x["consumer_name"] for x in mapping["channels"]]
    ids = [x["channel_id"] for x in mapping["channels"]]
    if len(names) != 14 or len(set(names)) != 14 or len(set(ids)) != 14:
        raise ValueError("consumer names and provider channel IDs must be 14 unique entries")

    # Patch only the candidate base DTB, never the stock DTBO image or its entry.
    run([DTTOOLS / "dtc", "-I", "dtb", "-O", "dts", "-o", SRC / "candidate-base-original.dts", PREV / "dtb-v3e.dtb"], logs / "dtc-base-decompile.log")
    original = (SRC / "candidate-base-original.dts").read_text()
    smb_start, smb_end, smb_block = node_block(original, "qcom,qpnp-smb5")
    pd_start, pd_end, pd_block = node_block(original, "qcom,usb-pdphy@1700")
    if prop(smb_block, "#io-channel-cells") is not None:
        raise ValueError("SMB5 unexpectedly already has #io-channel-cells; re-review required")
    if prop(pd_block, "io-channels") is not None or prop(pd_block, "io-channel-names") is not None:
        raise ValueError("PDPHY unexpectedly already has IIO consumer properties; re-review required")
    prior_phandles = phandle_values(original)
    if not prior_phandles or len(prior_phandles) != len(set(prior_phandles)):
        raise ValueError("base DTB phandle inventory is empty or has collisions")
    smb5_phandles = parse_cells(prop(smb_block, "phandle"))
    if len(smb5_phandles) != 1 or smb5_phandles[0] not in prior_phandles:
        raise ValueError("SMB5 base node does not have one unique reusable phandle")
    base_smb5_phandle = smb5_phandles[0]
    # The stock DTBO's overlay replaces/rebases this node's phandle. Resolve the
    # consumer specifier against that exact effective tree; the kernel receives
    # base+DTBO, so use its provider phandle in the candidate base property.
    pre_effective = SRC / "retained-base-plus-stock-dtbo.dtb"
    run([DTTOOLS / "ufdt_apply_overlay", PREV / "dtb-v3e.dtb", DTBO, pre_effective], logs / "ufdt-retained-baseline-merge.log")
    pre_effective_dts = SRC / "retained-base-plus-stock-dtbo.dts"
    run([DTTOOLS / "dtc", "-I", "dtb", "-O", "dts", "-o", pre_effective_dts, pre_effective], logs / "dtc-retained-effective-decompile.log")
    baseline_eff_smb = node_block(pre_effective_dts.read_text(), "qcom,qpnp-smb5")[2]
    effective_smb5_phandles = parse_cells(prop(baseline_eff_smb, "phandle"))
    if len(effective_smb5_phandles) != 1 or effective_smb5_phandles[0] in prior_phandles:
        raise ValueError("baseline stock-DTBO SMB5 provider phandle is missing or collides with base phandles")
    SMB5_PHANDLE = effective_smb5_phandles[0]

    cell_pairs = " ".join(f"0x{SMB5_PHANDLE:x} 0x{item['channel_id']:x}" for item in mapping["channels"])
    dts_names = ",\n\t\t\t\t\t".join(json.dumps(x) for x in names)
    smb_add = "\t\t\t\t\t#io-channel-cells = <0x01>;\n"
    pd_add = f"\t\t\t\t\tio-channels = <{cell_pairs}>;\n\t\t\t\t\tio-channel-names = {dts_names};\n"
    if smb_end >= pd_start:
        raise ValueError("unexpected target node ordering")
    smb_anchor = '\t\t\t\t\tcompatible = "qcom,qpnp-smb5";\n'
    if smb_block.count(smb_anchor) != 1:
        raise ValueError("SMB5 compatible insertion anchor is ambiguous")
    original = original[:smb_start] + smb_block.replace(smb_anchor, smb_anchor + smb_add, 1) + original[smb_end:]
    # Recompute the PDPHY block after the SMB5 insertion and append properties after compatible.
    pd_start, pd_end, pd_block = node_block(original, "qcom,usb-pdphy@1700")
    pd_anchor = '\t\t\t\t\tcompatible = "qcom,qpnp-pdphy";\n'
    if pd_block.count(pd_anchor) != 1:
        raise ValueError("PDPHY compatible insertion anchor is ambiguous")
    original = original[:pd_start] + pd_block.replace(pd_anchor, pd_anchor + pd_add, 1) + original[pd_end:]
    (SRC / "candidate-base.dts").write_text(original)
    (SRC / "candidate-base.dts.patch").write_text(
        "--- retained candidate base DTB\n+++ IIO-mapped candidate base DTB\n"
        f"@@ SMB5 provider @@\n+\t#io-channel-cells = <1>;\n reuse base phandle 0x{base_smb5_phandle:x};\n"
        f"@@ effective SMB5 phandle @@\n io-channels reference stock-DTBO merged value 0x{SMB5_PHANDLE:x}\n"
        "@@ PDPHY consumer @@\n+\tio-channels = <SMB5 phandle, 14 QTI PSY_IIO channel IDs>;\n"
        "+\tio-channel-names = <usbpd_iio_channel_map in source order>;\n")
    base_dtb = OUT / "dtb-v3e.dtb"
    run([DTTOOLS / "dtc", "-I", "dts", "-O", "dtb", "-o", base_dtb, SRC / "candidate-base.dts"], logs / "dtc-base-compile.log")
    run([DTTOOLS / "dtc", "-I", "dtb", "-O", "dts", "-o", SRC / "candidate-base-roundtrip.dts", base_dtb], logs / "dtc-base-roundtrip.log")
    base_rt = (SRC / "candidate-base-roundtrip.dts").read_text()
    base_smb = node_block(base_rt, "qcom,qpnp-smb5")[2]
    base_pd = node_block(base_rt, "qcom,usb-pdphy@1700")[2]
    if parse_cells(prop(base_smb, "#io-channel-cells")) != [1] or parse_cells(prop(base_smb, "phandle")) != [base_smb5_phandle]:
        raise ValueError("base DTB SMB5 provider readback mismatch")
    if parse_cells(prop(base_pd, "io-channels")) != [v for item in mapping["channels"] for v in (SMB5_PHANDLE, item["channel_id"] )]:
        raise ValueError("base DTB io-channels readback mismatch")
    if parse_strings(prop(base_pd, "io-channel-names")) != names:
        raise ValueError("base DTB io-channel-names readback mismatch")
    if len(phandle_values(base_rt)) != len(set(phandle_values(base_rt))):
        raise ValueError("base DTB has phandle collision after adding SMB5 provider")

    effective = SRC / "candidate-effective-base-plus-stock-dtbo.dtb"
    run([DTTOOLS / "ufdt_apply_overlay", base_dtb, DTBO, effective], logs / "ufdt-stock-dtbo-merge.log")
    effective_dts = SRC / "candidate-effective-base-plus-stock-dtbo.dts"
    run([DTTOOLS / "dtc", "-I", "dtb", "-O", "dts", "-o", effective_dts, effective], logs / "dtc-effective-roundtrip.log")
    eff = effective_dts.read_text()
    eff_smb = node_block(eff, "qcom,qpnp-smb5")[2]
    eff_pd = node_block(eff, "qcom,usb-pdphy@1700")[2]
    ph = parse_cells(prop(eff_smb, "phandle"))
    if len(ph) != 1 or ph[0] != SMB5_PHANDLE or parse_cells(prop(eff_smb, "#io-channel-cells")) != [1]:
        raise ValueError("effective stock-DTBO merge dropped SMB5 provider metadata")
    if parse_cells(prop(eff_pd, "io-channels")) != [v for item in mapping["channels"] for v in (ph[0], item["channel_id"] )]:
        raise ValueError("effective stock-DTBO merge changed one or more IIO phandle/channel pairs")
    got_names = parse_strings(prop(eff_pd, "io-channel-names"))
    if got_names != names:
        raise ValueError("effective stock-DTBO merge changed IIO names or ordering")
    effective_phandles = phandle_values(eff)
    if len(effective_phandles) != len(set(effective_phandles)):
        raise ValueError("effective base+stock-DTBO tree contains phandle collisions")
    if len(phandle_values(eff)) < len(phandle_values(base_rt)):
        raise ValueError("effective tree lost base phandles during overlay merge")
    node_props = dts_node_properties(eff)
    pdphy_path = "/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700"
    pdphy_ancestors = ["/", "/soc", "/soc/qcom,spmi@c440000",
                       "/soc/qcom,spmi@c440000/qcom,pm8150b@2", pdphy_path]
    ancestor_audit = [{"path": path, "has_io_channel_ranges": "io-channel-ranges" in node_props.get(path, {})}
                      for path in pdphy_ancestors]
    if any(row["has_io_channel_ranges"] for row in ancestor_audit):
        raise ValueError("unexpected io-channel-ranges in PDPHY ancestor chain")
    all_range_nodes = sorted(path for path, props in node_props.items() if "io-channel-ranges" in props)
    (SRC / "dt-ancestor-map-audit.json").write_text(json.dumps({
        "pdphy_path": pdphy_path, "consumer_ancestor_chain": ancestor_audit,
        "io_channel_ranges_nodes_in_effective_tree": all_range_nodes,
        "result": "PASS; PDPHY and its ancestors have no io-channel-ranges; listed provider nodes are separate VADC children"
    }, indent=2) + "\n")

    # Verify the named channel list in the actual packaged consumer ELF and IIO-map API use.
    cpio = (PREV / "initramfs-kcap.cpio").read_bytes()
    entries = {r["name"]: r for r in parse_newc(cpio)}
    modules = {k: v["payload"] for k, v in entries.items() if k.startswith("modules/") and k.endswith(".ko")}
    if len(modules) != 31:
        raise ValueError(f"expected current 31-module package; got {len(modules)}")
    for path, expected in (("modules/usbpd.ko", "caf208afa13311f007025c47c4179e6f68f6703d79dd0e6b32907ef250fce811"),
                           ("modules/qpnp-pdphy.ko", "1075668f93d8aaf2b2ac4a09d55c17ef6df6494bc332444eec9eb800f0b10001")):
        if sha(modules[path]) != expected:
            raise ValueError(f"actual packaged ELF hash mismatch: {path}")
    audit_dir = SRC / "elf-audit"
    audit_dir.mkdir(exist_ok=True)
    map_importers = []
    module_imports = {}
    all_strings = {}
    for idx, (name, blob) in enumerate(sorted(modules.items())):
        path = audit_dir / f"{idx:02d}-{Path(name).name}"
        path.write_bytes(blob)
        sym = subprocess.run(["readelf", "-Ws", str(path)], capture_output=True, text=True, check=True).stdout
        imports = [line.split()[-1] for line in sym.splitlines() if " UND " in line]
        module_imports[name] = imports
        map_syms = [x for x in imports if x in ("iio_map_array_register", "iio_map_array_unregister")]
        if map_syms:
            map_importers.append({"module": name, "symbols": map_syms})
        all_strings[name] = subprocess.run(["strings", "-a", str(path)], capture_output=True, text=True, check=True).stdout
    usbpd_imports = module_imports["modules/usbpd.ko"]
    required_imports = {"devm_iio_channel_get", "iio_read_channel_processed", "iio_write_channel_raw"}
    if not required_imports.issubset(set(usbpd_imports)):
        raise ValueError("actual packaged usbpd.ko lacks expected IIO consumer call imports")
    if any(n not in all_strings["modules/usbpd.ko"] for n in names):
        raise ValueError("actual packaged usbpd.ko does not contain all 14 consumer channel names")
    provider_names = [x["provider_name"] for x in mapping["channels"]]
    if any(n not in all_strings["modules/qpnp-smb5-main.ko"] for n in provider_names):
        raise ValueError("actual packaged SMB5 ELF lacks one or more provider channel labels")
    if map_importers:
        raise ValueError(f"packaged module uses IIO legacy map registration: {map_importers}")
    (SRC / "source-module-map-audit.json").write_text(json.dumps({
        "actual_package_cpio_sha256": sha(cpio), "module_count": len(modules),
        "usbpd_elf_sha256": sha(modules["modules/usbpd.ko"]),
        "usbpd_required_channel_strings": names,
        "usbpd_iio_imports": sorted(required_imports),
        "smb5_elf_sha256": sha(modules["modules/qpnp-smb5-main.ko"]),
        "smb5_provider_channel_strings": provider_names,
        "iio_map_array_register_importers": map_importers,
        "all_module_imports_scanned": True,
        "interpretation": "No legacy IIO map registration API is imported by any of the 31 packaged module ELFs; qpnp-smb5 source and ELF register an IIO device but expose no fallback map table."
    }, indent=2) + "\n")

    # Re-read/compare every packaged module ABI import against the pinned 5.15 tables.
    kernel, peer = {}, {}
    for path, dest in ((KSV, kernel), (PSV, peer)):
        for line in path.read_text().splitlines():
            fields = line.split("\t")
            if len(fields) >= 3 and fields[0].startswith("0x"):
                dest[fields[1]] = int(fields[0], 16)
    rows, mismatches, unknown, total = [], [], [], 0
    for name, blob in sorted(modules.items()):
        path = audit_dir / ("abi-" + Path(name).name)
        path.write_bytes(blob)
        output = subprocess.run(["modprobe", "--show-modversions", str(path)], capture_output=True, text=True, check=True).stdout
        ir = []
        for line in output.splitlines():
            f = line.split()
            if len(f) >= 2 and f[0].startswith("0x"):
                ir.append((f[1], int(f[0], 16)))
        total += len(ir)
        layout = False
        for sym, crc in ir:
            layout |= sym == "module_layout"
            table = kernel if sym in kernel else peer if sym in peer else None
            if table is None:
                unknown.append({"module": name, "symbol": sym, "crc": f"0x{crc:08x}"})
            elif table[sym] != crc:
                mismatches.append({"module": name, "symbol": sym, "import_crc": f"0x{crc:08x}", "table_crc": f"0x{table[sym]:08x}"})
        rows.append({"module": name, "imports": len(ir), "module_layout_present": layout})
    if total != 1448 or mismatches or unknown or not all(x["module_layout_present"] for x in rows):
        raise ValueError(f"strict module ABI audit failed: total={total}, mismatches={len(mismatches)}, unknown={len(unknown)}")
    (SRC / "module-abi-audit.json").write_text(json.dumps({
        "strict_crc_match": True, "module_count": len(modules), "total_imports": total,
        "kernel_symvers_sha256": shaf(KSV), "peer_symvers_sha256": shaf(PSV),
        "mismatches": mismatches, "untracked_imports": unknown, "modules": rows
    }, indent=2) + "\n")

    # Preserve all CPIO bytes and every prior image component except the DTB.
    for name in ("kernel.Image", "initramfs-kcap.cpio", "initramfs-kcap.cpio.gz", "cmdline.txt", "pack_boot.py"):
        shutil.copy2(PREV / name, OUT / name)
    old_gz = (PREV / "initramfs-kcap.cpio.gz").read_bytes()
    if gzip.decompress(old_gz) != cpio:
        raise ValueError("retained ramdisk gzip and CPIO differ")
    cmdline = (OUT / "cmdline.txt").read_text().strip()
    pack_command = [sys.executable, str(OUT / "pack_boot.py"), str(OUT / "usb-cascade-repair.img"),
                    str(OUT / "kernel.Image"), str(OUT / "initramfs-kcap.cpio.gz"), str(base_dtb), cmdline]
    subprocess.run(pack_command, check=True, cwd=TASK)
    image = (OUT / "usb-cascade-repair.img").read_bytes()
    page = 4096
    ks, rs = struct.unpack_from("<I", image, 8)[0], struct.unpack_from("<I", image, 16)[0]
    ds = struct.unpack_from("<I", image, 1648)[0]
    kstart = page
    rstart = kstart + ((ks + page - 1) // page) * page
    dstart = rstart + ((rs + page - 1) // page) * page
    if image[:8] != b"ANDROID!" or (struct.unpack_from("<I", image, 40)[0], struct.unpack_from("<I", image, 36)[0], struct.unpack_from("<I", image, 1644)[0]) != (2, 4096, 1660):
        raise ValueError("boot-v2 header mismatch")
    parts = {"kernel.Image": image[kstart:kstart + ks], "initramfs-kcap.cpio.gz": image[rstart:rstart + rs], "dtb-v3e.dtb": image[dstart:dstart + ds]}
    if parts["kernel.Image"] != (OUT / "kernel.Image").read_bytes() or parts["initramfs-kcap.cpio.gz"] != old_gz or parts["dtb-v3e.dtb"] != base_dtb.read_bytes():
        raise ValueError("boot-v2 component readback mismatch")
    cmd = image[64:576].split(b"\0", 1)[0] + image[608:1632].split(b"\0", 1)[0]
    if cmd != cmdline.encode("ascii"):
        raise ValueError("boot-v2 commandline readback mismatch")
    readback = {"result": "PASS", "header_version": 2, "page_size": page, "kernel_bytes": ks, "ramdisk_bytes": rs, "dtb_bytes": ds,
                "kernel_sha256": sha(parts["kernel.Image"]), "ramdisk_sha256": sha(parts["initramfs-kcap.cpio.gz"]),
                "dtb_sha256": sha(parts["dtb-v3e.dtb"]), "cmdline_sha256": sha(cmd), "image_sha256": sha(image),
                "against_previous_candidate": {"kernel_unchanged": sha(parts["kernel.Image"]) == OLD_KERNEL_SHA,
                                                "ramdisk_unchanged": sha(parts["initramfs-kcap.cpio.gz"]) == sha(old_gz),
                                                "cmdline_unchanged": sha(cmd) == shaf(PREV / "cmdline.txt"),
                                                "dtb_changed": sha(parts["dtb-v3e.dtb"]) != OLD_DTB_SHA}}
    if not all(readback["against_previous_candidate"].values()):
        raise ValueError("candidate component delta is not limited to DTB")
    (OUT / "bootv2-readback.json").write_text(json.dumps(readback, indent=2) + "\n")
    (OUT / "cpio-entry-diff.json").write_text(json.dumps({
        "baseline_candidate_image_sha256": OLD_IMAGE_SHA,
        "baseline_cpio_sha256": sha(cpio), "candidate_cpio_sha256": sha((OUT / "initramfs-kcap.cpio").read_bytes()),
        "all_cpio_bytes_identical": cpio == (OUT / "initramfs-kcap.cpio").read_bytes(),
        "entry_count": len(entries) - 1, "module_count": len(modules), "changed_or_added_entries": []
    }, indent=2) + "\n")
    (OUT / "dtbo-iio-readback.json").write_text(json.dumps({
        "base_dtb_before_sha256": OLD_DTB_SHA, "base_dtb_candidate_sha256": sha(base_dtb.read_bytes()),
        "stock_dtbo_entry0_sha256": DTBO_SHA, "stock_dtbo_modified": False,
        "stock_dtbo_image_sha256": DTBO_IMG_SHA,
        "stock_dtbo_entry_count": merge_evidence["dtbo_table"]["entry_count"],
        "merged_stock_dtbo_entry": 0,
        "dtbo_selection_source": "frozen prior merge evidence; the DTBO image has one entry",
        "cmdline_contains_androidboot_dtbo_idx_0": "androidboot.dtbo_idx=0" in cmdline,
        "base_smb5_existing_phandle": base_smb5_phandle, "io_channels_reference_effective_smb5_phandle": SMB5_PHANDLE,
        "effective_smb5_phandle": ph[0],
        "base_smb5_io_channel_cells": 1, "effective_smb5_io_channel_cells": 1,
        "base_phandles_unique": True, "effective_phandles_unique": True,
        "base_effective_iio_names": names, "merged_effective_iio_names": got_names,
        "effective_consumer_pairs": [{"name": x["consumer_name"], "phandle": ph[0], "channel_id": x["channel_id"]} for x in mapping["channels"]],
        "base_dtb_roundtrip": "PASS", "stock_dtbo_effective_merge_roundtrip": "PASS",
        "gpio_reserved_ranges_preserved": parse_cells(prop(node_block(eff, "pinctrl@f000000")[2], "gpio-reserved-ranges")) == [28,4,40,4]
    }, indent=2) + "\n")
    # Source facts and artifact provenance; no driver source, Kbuild output, or prior candidate is written.
    source_root = ROOT / "oneplus11_a16/kernel_platform/msm-kernel"
    provenance = {
        "candidate": "standard DT IIO wiring added to the retained 31-module USBPD/PDPHY diagnostic candidate",
        "previous_candidate_image_sha256": OLD_IMAGE_SHA, "previous_candidate_cpio_sha256": OLD_CPIO_SHA,
        "candidate_image_sha256": sha(image), "candidate_cpio_sha256": sha(cpio),
        "candidate_base_dtb_sha256": sha(base_dtb.read_bytes()), "merged_effective_dtb_sha256": shaf(effective),
        "stock_dtbo_entry0_sha256": DTBO_SHA, "device_operations_performed": False,
        "cpio_unchanged": True, "module_count": len(modules), "imports_checked": total,
        "changed_boot_component": "dtb-v3e.dtb only; init and module set unchanged",
        "source_sha256": {rel: shaf(source_root / rel) for rel in (
            "drivers/usb/pd/policy_engine.c", "drivers/power/supply/qcom/smb5-iio.h",
            "drivers/power/supply/qcom/smb5-iio.c", "drivers/power/supply/qcom/qpnp-smb5.c",
            "drivers/iio/inkern.c", "include/dt-bindings/iio/qti_power_supply_iio.h",
            "include/linux/qti_power_supply.h")},
        "build_command": "python3 /home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-map-20261129/builder/build_candidate.py",
        "device_wrapper_command_for_later_review_only": "python3 /home/bruce/kernel_build/fx3_device_analysis/usbpd-pdphy-iio-map-20261129/builder/reviewed_run.py iio-map --boot"
    }
    (OUT / "build-provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    shutil.rmtree(audit_dir)
    sums = []
    for p in sorted(x for x in OUT.rglob("*") if x.is_file() and x.name != "SHA256SUMS.txt"):
        sums.append(f"{shaf(p)}  {p.relative_to(OUT)}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n")
    print(json.dumps({"candidate_image_sha256": sha(image), "candidate_dtb_sha256": sha(base_dtb.read_bytes()),
                      "effective_dtb_sha256": shaf(effective), "cpio_unchanged": True,
                      "modules": len(modules), "abi_imports": total, "IIO_channel_mappings": len(names)}, indent=2))


if __name__ == "__main__":
    main()
