#!/usr/bin/env python3
"""Audit the v6 probe ELFs against the SHA-pinned v5 hold image and its vmlinux."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import csv
import json
import os
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
V6 = HERE.parent / "review-e5d9-audio-integration-v6-20261203"
MANIFEST = json.loads((V6 / "cohort-manifest.json").read_text())
IMAGE = HERE.parent / MANIFEST["reference_image"]
PACK = runpy.run_path(str(IMAGE.parent / "pack.py"))
BUILD = PACK["BUILD"]
GATE = PACK["GATE"]


def inspect(path):
    data = path.read_bytes()
    info = GATE["modinfo"](data)
    exports, crcs = GATE["symbols"](path)
    imports = GATE["nm"](path, "-u")
    undef = {fields[-1] for fields in imports if fields[-2] == "U"}
    weak = {fields[-1] for fields in imports if fields[-2] in {"w", "v"}}
    return {
        "name": info["name"][0],
        "sha256": sha256(data).hexdigest(),
        "vermagic": info["vermagic"][0],
        "module_size": GATE["elf_sections"](data)[".gnu.linkonce.this_module"][5],
        "modinfo_depends": list(filter(None, info["depends"][0].split(","))),
        "import_ns": info.get("import_ns", []),
        "exports": {symbol: crcs.get(symbol) for symbol in sorted(exports)},
        "strong_imports": sorted(undef),
        "weak_imports": sorted(weak),
        "versions": dict(GATE["versions"](data)),
    }


def resolve(mod, providers):
    edges = defaultdict(list)
    findings = defaultdict(list)
    imports = set(mod["strong_imports"]) | mod["versions"].keys()
    for sym in sorted(imports):
        matches = providers.get(sym, {})
        want = mod["versions"].get(sym)
        if not matches:
            findings["missing"].append(sym)
        elif len(matches) != 1:
            findings["ambiguous"].append({"symbol": sym, "providers": matches})
        else:
            owner, have = next(iter(matches.items()))
            if owner != "vmlinux":
                edges[owner].append(sym)
            if want is None:
                findings["without_crc"].append(sym)
            elif have != want:
                findings["crc_mismatch"].append(
                    {"symbol": sym, "provider": owner, "import": want, "export": have}
                )
    return {"edges": dict(sorted(edges.items())), **dict(findings)}


def add_exports(providers, owner, exports):
    for sym, crc in exports.items():
        providers[sym][owner] = crc


def dt_readback(raw):
    with tempfile.TemporaryDirectory(prefix="e5d9-v7-dt.") as work:
        scratch = Path(work)
        raw_path = scratch / "raw.dtb"
        effective = scratch / "effective.dtb"
        raw_path.write_bytes(raw)
        BUILD["checked"](PACK["DTBO"], PACK["DTBO_SHA"])
        host_tools = PACK["DTC_HOST"]
        (scratch / "libfdt.so.1").symlink_to(host_tools / "libfdt/libfdt-1.6.0.so")
        subprocess.run(
            [host_tools / "fdtoverlay", "-i", raw_path, "-o", effective, PACK["DTBO"]],
            env=dict(os.environ, LD_LIBRARY_PATH=str(scratch)), check=True,
        )
        nodes, _ = PACK["FDT"]["parse"](effective.read_bytes())
    phandles = {props["phandle"]: path for path, props in nodes.items() if "phandle" in props}
    card_path = PACK["CARD"]
    card = nodes[card_path]
    decode = lambda raw: raw.rstrip(b"\0").decode().split("\0")
    resolved = {}
    for prop in ("asoc-platform", "asoc-cpu", "asoc-codec", "qcom,codec-aux-devs",
                 "qcom,wsa-devs", "fsa4480-i2c-handle"):
        raw_handles = card.get(prop, b"")
        names = decode(card[prop + "-names"]) if prop + "-names" in card else []
        resolved[prop] = [
            {"name": names[i] if i < len(names) else None, "path": phandles.get(handle)}
            for i, handle in enumerate(raw_handles[j:j + 4] for j in range(0, len(raw_handles), 4))
        ]
    return {
        "card_path": card_path,
        "card_status": decode(card.get("status", b"okay"))[0],
        "card_model": decode(card.get("qcom,model", b""))[0],
        "aux_counts": {
            prop: struct.unpack(">I", card[prop])[0]
            for prop in ("qcom,wsa-max-devs", "qcom,codec-max-aux-devs") if prop in card
        },
        "parent_compatibles": {
            path: decode(nodes[path].get("compatible", b""))
            for path in (str(Path(card_path).parent), str(Path(card_path).parent.parent))
        },
        "phandles": resolved,
        "apr_services": {
            path: decode(props["compatible"]) for path, props in nodes.items()
            if path.startswith(PACK["APR"] + "/apr-service@")
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kona-object", type=Path)
    args = parser.parse_args()
    image_sha = next(
        line.split()[0] for line in (IMAGE.parent / "SHA256SUMS").read_text().splitlines()
        if line.split()[-1] == IMAGE.name
    )
    sections = BUILD["unpack"](BUILD["checked"](IMAGE, image_sha))
    cpio, _ = PACK["split_footer"](sections["ramdisk"])
    members = BUILD["blob_map"](cpio)
    key = PACK["mod_key"]
    early = members[key("modules.load")].decode().split()
    assert len(early) == len(set(early)) == 93

    kernel = PACK["VMLINUX"]
    kernel_sha = sha256(sections["kernel"]).hexdigest()
    assert kernel_sha == sha256((kernel.parent / "arch/arm64/boot/Image").read_bytes()).hexdigest()
    display_base = HERE.parent / "review-e5d9-display-apriv-bracket-20261203"
    display_images = [
        HERE.parent / "review-e5d8-display-no-preempt-20261203/E5D8-kona-display-no-preempt.img",
        display_base / "E5D9-kona-display-apriv-bracket.img",
    ]
    for image in display_images:
        with image.open("rb") as boot:
            hdr = boot.read(4096)
            assert hdr[:8] == b"ANDROID!" and struct.unpack_from("<I", hdr, 36)[0] == 4096
            assert sha256(boot.read(struct.unpack_from("<I", hdr, 8)[0])).hexdigest() == kernel_sha
    kexports, kcrcs = GATE["symbols"](kernel)
    _, _, kmagic = GATE["builtin_param_prefixes"](kernel)
    kernel_exports = {sym: kcrcs.get(sym) for sym in kexports}
    with tempfile.TemporaryDirectory(prefix="e5d9-v7-audit.") as work:
        carried = {}
        for name in early:
            target = Path(work) / name
            target.write_bytes(members[key(name)])
            carried[name] = inspect(target)
    cohort = {
        path.name: inspect(path) for path in sorted((V6 / "port-shims/merged-ko").glob("*.ko"))
    }
    assert len(cohort) == 24
    with (V6 / "logs/module-probe.tsv").open() as source:
        stock = {
            Path(row["kbuild_target"]).name: row["stock_filename"]
            for row in csv.DictReader(source, delimiter="\t")
        }
    stock["apr_dlkm.ko"] = "audio_apr.ko"
    vendor_order = MANIFEST["vendor_init_target_inventory"]

    full = defaultdict(dict)
    deploy = defaultdict(dict)
    for providers in (full, deploy):
        add_exports(providers, "vmlinux", kernel_exports)
        for name, mod in carried.items():
            add_exports(providers, name, mod["exports"])
        for name, mod in cohort.items():
            if providers is full or name != "apr_dlkm.ko":
                add_exports(providers, name, mod["exports"])

    opposite_order = []
    for name, mod in cohort.items():
        mod["stock_filename"] = stock[name]
        mod["v6_stock_init_index"] = (
            vendor_order.index(stock[name]) + 1 if stock[name] in vendor_order else None
        )
        mod["all_24"] = resolve(mod, full)
        mod["without_apr_dlkm"] = resolve(mod, deploy)
        possible = mod["v6_stock_init_index"]
        if possible is not None:
            for peer in mod["without_apr_dlkm"]["edges"]:
                if peer not in cohort:
                    continue
                stock_peer = stock[peer]
                if stock_peer not in vendor_order or vendor_order.index(stock_peer) + 1 >= possible:
                    opposite_order.append([stock[name], stock_peer])

    data = {
        "image": str(IMAGE.relative_to(HERE.parent)),
        "image_sha256": image_sha,
        "common_kernel_image_sha256_v5_e5d8_e5d9": kernel_sha,
        "vmlinux": str(kernel.relative_to(HERE.parent)),
        "vmlinux_sha256": sha256(kernel.read_bytes()).hexdigest(),
        "vmlinux_ksymtab_count": len(kexports),
        "vmlinux_vermagic": kmagic,
        "early_module_count": len(early),
        "early_apr": {
            "symbols": carried["qcom_apr.ko"]["exports"],
            "position": early.index("qcom_apr.ko") + 1,
        },
        "cohort_vermagic": dict(Counter(mod["vermagic"] for mod in cohort.values())),
        "cohort_module_sizes": dict(Counter(mod["module_size"] for mod in cohort.values())),
        "cohort_collisions_with_apr_dlkm": {
            sym: owners for sym, owners in sorted(full.items()) if len(owners) > 1
        },
        "cohort_collisions_without_apr_dlkm": {
            sym: owners for sym, owners in sorted(deploy.items()) if len(owners) > 1
        },
        "providers_missing_from_v6_stock_init_or_ordered_late": opposite_order,
        "missing_v6_vendor_modules": sorted(set(stock) - set(cohort)),
        "effective_dt_after_stock_overlay_0": dt_readback(sections["dtb"]),
        "cohort": cohort,
    }

    candidate_dir = display_base / "work/vendor-out"
    extra_paths = [
        candidate_dir / "drivers/bus/mhi/host/mhi.ko",
        candidate_dir / "drivers/pci/controller/pci-msm-drv.ko",
        candidate_dir / "drivers/soc/oplus/boot/project_info/boot_mode.ko",
        candidate_dir / "drivers/soc/qcom/fsa4480-i2c.ko",
    ]
    extras = {p.name: inspect(p) for p in extra_paths}
    for name, mod in extras.items():
        add_exports(deploy, name, mod["exports"])
    data["unstaged_provider_probes"] = {
        name: {"sha256": mod["sha256"], "vermagic": mod["vermagic"],
               "resolution": resolve(mod, deploy)}
        for name, mod in extras.items()
    }
    data["with_unstaged_providers"] = {
        name: resolve(cohort[name], deploy) for name in ("q6_dlkm.ko", "tfa98xx-v6_dlkm.ko")
    }
    data["collisions_with_unstaged_providers"] = {
        sym: owners for sym, owners in sorted(deploy.items()) if len(owners) > 1
    }

    if args.kona_object:
        # ThinLTO object probe only. Imports and edges are provisional until MODPOST.
        obj = args.kona_object
        imports = sorted({f[-1] for f in GATE["nm"](obj, "-u") if f[-2] == "U"})
        owners = {
            symbol: sorted(deploy.get(symbol, {})) for symbol in imports
            if set(deploy.get(symbol, {})) != {"vmlinux"}
        }
        data["kona_object"] = {"sha256": sha256(obj.read_bytes()).hexdigest(),
                               "strong_imports": imports, "non_builtin_providers": owners}
    json.dump(data, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
