#!/usr/bin/env python3
"""Read the pinned v5 image and stock ELFs to check the APR-free inventory."""

import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
MANIFEST = json.loads((HERE / "cohort-manifest.json").read_text())
IMAGE = ANALYSIS / MANIFEST["reference_image"]
PACK = runpy.run_path(str(IMAGE.parent / "pack.py"))
BUILD = PACK["BUILD"]
GATE = PACK["GATE"]
STOCK = ANALYSIS / "android-firststage-inputs-20261130/vendor/lib/modules"
OWNER = MANIFEST["apr"]["transport_owner"]
CORE = MANIFEST["apr"]["core_consumer"]
STOCK_APR = "audio_apr.ko"


def deps(contents):
    return {
        Path(name).name: {Path(dep).name for dep in required.split()}
        for line in contents.splitlines()
        for name, required in [line.split(":", 1)]
    }


def closure(graph, roots):
    visited = set()
    pending = list(roots)
    while pending:
        module = pending.pop()
        if module not in visited:
            visited.add(module)
            pending.extend(graph[module])
    return visited


def audit_stock_inventory():
    anchors = MANIFEST["apr"]["evidence"]
    lines = (ANALYSIS / anchors["path"]).read_bytes().split(b"\n")
    failed_batch = lines[anchors["stock_batch_exit_line"] - 1]
    stock_targets = re.search(rb"/vendor/lib/modules (audio_q6_pdr [^)]*)\)", failed_batch)
    stock_targets = [name + ".ko" for name in stock_targets[1].decode().split()]
    assert b"exited with status 1" in failed_batch
    assert b"Loaded kernel module /lib/modules/5.15/qcom_apr.ko" in lines[anchors["early_module_loaded_line"] - 1]
    assert b"q6core_probe" in lines[anchors["core_probe_line"] - 1]
    assert b"op=0x1290d token=0 payload=4 svc=3 rc=0" in lines[anchors["core_response_line"] - 1]
    assert b"rc=0 state=1" in lines[anchors["core_ready_line"] - 1]

    stock_deps = deps((STOCK / "modules.dep").read_text())
    stock_closure = closure(stock_deps, stock_targets)
    proposed = [module for module in stock_targets if module != STOCK_APR]
    extras = sorted(stock_closure - set(stock_targets))
    assert len(stock_targets) == 28 and len(stock_closure) == 31
    assert proposed == MANIFEST["vendor_init_target_inventory"]
    assert extras == MANIFEST["stock_elf_closure_extras"]
    print(f"Stock init targets={len(stock_targets)} closure={len(stock_closure)}; "
          f"single-owner vendor inventory={len(proposed)}+{len(extras)}")
    return stock_closure


def audit_dt(raw, tmp, infos):
    raw_path = tmp / "raw.dtb"
    merged_path = tmp / "merged.dtb"
    raw_path.write_bytes(raw)
    overlay = BUILD["checked"](PACK["DTBO"], PACK["DTBO_SHA"])
    overlay_path = tmp / "overlay.dtb"
    overlay_path.write_bytes(overlay)
    host = PACK["DTC_HOST"]
    (tmp / "libfdt.so.1").symlink_to(host / "libfdt/libfdt-1.6.0.so")
    subprocess.run([host / "fdtoverlay", "-i", raw_path, "-o", merged_path, overlay_path],
                   env=dict(os.environ, LD_LIBRARY_PATH=str(tmp)), check=True)
    apr_path = PACK["APR"]
    assert "of:N*T*Cqcom,apr-v2" in infos[OWNER]["alias"]
    assert "of:N*T*Cqcom,q6core" in infos[CORE]["alias"]
    for label, blob in (("raw", raw), ("stock DTBO #0 merged", merged_path.read_bytes())):
        nodes, _ = PACK["FDT"]["parse"](blob)
        assert nodes[apr_path]["compatible"] == b"qcom,apr-v2\0"
        assert nodes[apr_path]["qcom,glink-channels"] == b"apr_audio_svc\0"
        assert nodes[apr_path]["qcom,apr-domain"] == PACK["u32"](4)
        for service_id, service in PACK["SERVICES"]:
            node = nodes[f"{apr_path}/apr-service@{service_id:x}"]
            assert node["reg"] == PACK["u32"](service_id)
            assert node["compatible"] == f"qcom,{service}\0".encode()
        assert all(b"qcom,gpr\0" not in props.get("compatible", b"") for props in nodes.values())
        assert PACK["CARD"] in nodes
        print(f"DT {label}: APRv2 domain 4 on apr_audio_svc; CORE/AFE/ASM/ADM nodes and legacy card node present")


def main():
    assert not MANIFEST["deployable"] and MANIFEST["audited_vendor_load_order"] is None
    stock_closure = audit_stock_inventory()
    image_sha = next(line.split()[0] for line in (IMAGE.parent / "SHA256SUMS").read_text().splitlines()
                     if line.split()[-1] == IMAGE.name)
    sections = BUILD["unpack"](BUILD["checked"](IMAGE, image_sha))
    cpio, _ = PACK["split_footer"](sections["ramdisk"])
    members = BUILD["blob_map"](cpio)
    key = PACK["mod_key"]
    load = members[key("modules.load")].decode().split()
    dep_graph = deps(members[key("modules.dep")].decode())
    assert len(load) == len(set(load)) == 93
    assert set(load) == set(dep_graph)
    assert not set(MANIFEST["apr"]["exclude_filenames"]) & set(load)

    with tempfile.TemporaryDirectory(prefix="e5d9-apr-audit.") as work:
        tmp = Path(work)
        infos, providers = {}, {}
        for name in load:
            blob = members[key(name)]
            (tmp / name).write_bytes(blob)
            infos[name] = GATE["modinfo"](blob)
            for symbol in GATE["symbols"](tmp / name)[0]:
                assert symbol not in providers, (symbol, providers[symbol], name)
                providers[symbol] = name
        assert not set(MANIFEST["apr"]["exclude_module_names"]) & {
            info.get("name", [""])[0] for info in infos.values()
        }
        assert providers["apr_send_pkt"] == OWNER
        _, early_crcs = GATE["symbols"](tmp / OWNER)
        stock_exports, stock_crcs = GATE["symbols"](STOCK / STOCK_APR)
        core_crc = dict(GATE["versions"](members[key(CORE)]))["apr_send_pkt"]
        assert stock_crcs["apr_send_pkt"] == 0xd93f171c
        assert early_crcs["apr_send_pkt"] == core_crc == 0x9a4d5908
        assert dep_graph[OWNER] == {"pdr_interface.ko"} and dep_graph[CORE] == {OWNER}
        print(f"Packed v5 SHA-256 {image_sha}")
        print(f"APR load positions (one-based): pdr_interface.ko={load.index('pdr_interface.ko') + 1} "
              f"{OWNER}={load.index(OWNER) + 1} {CORE}={load.index(CORE) + 1}")
        print(f"apr_send_pkt CRC: stock {stock_crcs['apr_send_pkt']:#010x}; "
              f"packed {early_crcs['apr_send_pkt']:#010x}; CORE import {core_crc:#010x}")
        for name in sorted(stock_closure - {STOCK_APR}):
            imports = {fields[-1] for fields in GATE["nm"](STOCK / name, "-u")}
            legacy = sorted(imports & stock_exports)
            if legacy:
                print(f"{name} imports from {STOCK_APR}: {', '.join(legacy)}")
                print("  missing in packed module exports: " +
                      ", ".join(symbol for symbol in legacy if symbol not in providers))
                if "apr_send_pkt" in legacy:
                    print("  apr_send_pkt has the incompatible provider CRC listed above")
        drivers = {"q6afe.ko", "q6asm.ko", "q6adm.ko"}
        assert not drivers & set(load)
        print("AFE/ASM/ADM DT devices have no corresponding client module in this packed load list")
        audit_dt(sections["dtb"], tmp, infos)
        ramdisk = tmp / "v5-ramdisk.cpio.gz"
        ramdisk.write_bytes(cpio)
        vmlinux = PACK["VMLINUX"]
        subprocess.run([sys.executable, PACK["TOOLS"] / "offline-gate.py", vmlinux,
                        vmlinux.parent / "modules.builtin", ramdisk], check=True)


if __name__ == "__main__":
    main()
