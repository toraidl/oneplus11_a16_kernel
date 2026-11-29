#!/usr/bin/env python3
"""Audit the combined package: peer closure, explicit load order, DT contract,
and boot-image header. Host-only; never opens a device."""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import struct
import subprocess
import tempfile
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
C = TASK / "candidate"
EV = TASK / "evidence"
SRC = TASK.parent / "iommu-cma-provider-stage-a-r1-20261129/source/kernel"

KERNEL_SYMVERS = SRC / "kernel-Module.symvers"
PEER_SYMVERS = SRC / "peer-Module.symvers"
KERNEL = C / "kernel.Image"
DTB = C / "dtb-v3e.dtb"
CPIO_GZ = C / "initramfs-kcap.cpio.gz"
IMAGE = C / "d1c2-msm-dwc3-breadcrumb.img"

EXPECTED = {
    "kernel": "5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4",
    "dtb": "6c96569bbdb7d24a05a9c1499120be06ad7284d9e4463087b8d7ce50d134cf06",
    "kernel_symvers": "b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f",
    "peer_symvers": "925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae",
}

REQUIRED_ACTIVE = [
    "/modules/qcom-scm.ko",
    "/modules/secure_buffer.ko",
    "/modules/iommu-logger.ko",
    "/modules/qcom_iommu_util.ko",
    "/modules/phy-msm-ssusb-qmp.ko",
    "/modules/phy-generic.ko",
    "/modules/redriver.ko",
    "/modules/eud.ko",
    "/modules/dwc3-msm.ko",
]

FORBIDDEN_ACTIVE = [
    "/modules/arm_smmu.ko",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_newc(data: bytes):
    rows = []
    off = 0
    while off + 110 <= len(data):
        header = data[off:off + 110]
        if header[:6] != b"070701":
            raise ValueError(f"bad newc magic at {off}")
        fields = [int(header[6 + i * 8:14 + i * 8], 16) for i in range(13)]
        namesize, size = fields[11], fields[6]
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode()
        file_off = (name_off + namesize + 3) & ~3
        end = file_off + size
        if name == "TRAILER!!!":
            return rows
        if end > len(data):
            raise ValueError(f"truncated entry {name}")
        rows.append((name, data[file_off:end], fields))
        off = (end + 3) & ~3
    raise ValueError("no trailer")


def parse_symvers(path: Path) -> dict[str, list]:
    result = {}
    for line in path.read_text(errors="replace").splitlines():
        fields = line.split("\t")
        if len(fields) >= 3 and fields[0].startswith("0x"):
            result[fields[1]] = [fields[0], fields[2]]
    return result


def module_imports(blob: bytes) -> list[str]:
    with tempfile.TemporaryDirectory() as temp_dir:
        path = Path(temp_dir) / "m.ko"
        path.write_bytes(blob)
        result = subprocess.run(
            ["modprobe", "--show-modversions", str(path)],
            capture_output=True, text=True, check=True,
        )
    return [
        line.split()[1]
        for line in result.stdout.splitlines()
        if len(line.split()) >= 2 and line.split()[0].startswith("0x")
    ]


def parse_fdt(data: bytes) -> dict:
    magic, total, off_struct, off_strings, off_rsv, version, compat, _, size_strings, size_struct = (
        struct.unpack(">10I", data[:40])
    )
    if magic != 0xD00DFEED:
        raise ValueError("bad DTB magic")
    nodes = {}
    order = []
    stack = []
    pos = off_struct
    while pos + 4 <= off_struct + size_struct:
        token = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if token == 1:
            end = data.index(b"\0", pos)
            name = data[pos:end].decode("utf-8", "replace")
            pos = (end + 4) & ~3
            if not stack:
                path = "/" if name == "" else "/" + name
            elif stack[-1] == "/":
                path = "/" + name
            else:
                path = stack[-1] + "/" + name
            stack.append(path)
            nodes[path] = {"props": {}, "order": []}
            order.append(path)
        elif token == 2:
            stack.pop()
        elif token == 3:
            length, name_off = struct.unpack_from(">II", data, pos)
            pos += 8
            end = data.index(b"\0", off_strings + name_off)
            prop = data[off_strings + name_off:end].decode("utf-8", "replace")
            value = data[pos:pos + length]
            nodes[stack[-1]]["props"][prop] = value
            nodes[stack[-1]]["order"].append(prop)
            pos = (pos + length + 3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            break
        else:
            raise ValueError(f"bad token {token}")
    return {"nodes": nodes, "order": order}


def be32(blob: bytes) -> int:
    return struct.unpack(">I", blob[:4])[0]


def string_value(blob: bytes) -> str:
    return blob.split(b"\0")[0].decode("utf-8", "replace")


def audit_dt() -> dict:
    fdt = parse_fdt(DTB.read_bytes())
    nodes = fdt["nodes"]
    checks = {}
    problems = []

    scm = nodes.get("/firmware/qcom_scm")
    checks["scm_node"] = bool(scm)
    if not scm:
        problems.append("missing /firmware/qcom_scm")
    else:
        compat = scm["props"].get("compatible", b"")
        checks["scm_compatible"] = string_value(compat) == "qcom,scm"
        if not checks["scm_compatible"]:
            problems.append("qcom_scm compatible mismatch")
        checks["scm_no_irq"] = not any(
            p in scm["props"] for p in ("interrupts", "interrupts-extended")
        )
        checks["scm_no_clocks"] = "clocks" not in scm["props"]
        checks["scm_no_reg"] = "reg" not in scm["props"]
        checks["scm_no_dload"] = not any("dload" in p for p in scm["props"])

    dma = nodes.get("/soc/dma_dev")
    checks["dma_dev_node"] = bool(dma)
    if not dma:
        problems.append("missing /soc/dma_dev")
    else:
        checks["dma_dev_compatible"] = (
            string_value(dma["props"].get("compatible", b"")) == "qcom,iommu-dma"
        )
        region = dma["props"].get("memory-region", b"")
        checks["dma_dev_memory_region"] = len(region) == 4
        if len(region) == 4:
            phandle = be32(region)
            target = next(
                (
                    path
                    for path, node in nodes.items()
                    if "phandle" in node["props"] and be32(node["props"]["phandle"]) == phandle
                ),
                None,
            )
            checks["dma_dev_region_target"] = target
            checks["dma_dev_region_is_cma"] = bool(
                target
                and "linux,cma-default" in nodes[target]["props"]
                and string_value(nodes[target]["props"].get("compatible", b""))
                == "shared-dma-pool"
            )
            if not checks["dma_dev_region_is_cma"]:
                problems.append("dma_dev memory-region is not the CMA pool")

    tbu_nodes = [p for p in nodes if "tbu@" in p]
    checks["tbu_count"] = len(tbu_nodes)
    checks["tbu_iova_width_count"] = sum(
        1 for p in tbu_nodes if "qcom,iova-width" in nodes[p]["props"]
    )
    if checks["tbu_iova_width_count"] != 10:
        problems.append(
            f"expected 10 TBU iova-width properties, found {checks['tbu_iova_width_count']}"
        )

    ssusb = nodes.get("/soc/ssusb@a600000")
    checks["ssusb_present"] = bool(ssusb)
    checks["ssusb_no_iommus"] = bool(ssusb) and "iommus" not in ssusb["props"]
    if ssusb and "iommus" in ssusb["props"]:
        problems.append("ssusb still has iommus in D1-C")

    ssphy = nodes.get("/soc/ssphy@88e8000")
    checks["ssphy_node"] = bool(ssphy)
    if ssphy:
        props = ssphy["props"]
        checks["ssphy_compatible"] = string_value(props.get("compatible", b""))
        checks["ssphy_has_vdd"] = "vdd-supply" in props
        checks["ssphy_has_core"] = "core-supply" in props
        checks["ssphy_has_clocks"] = "clocks" in props and "clock-names" in props
        checks["ssphy_has_resets"] = "resets" in props and "reset-names" in props
        checks["ssphy_no_power_domains"] = "power-domains" not in props
        checks["ssphy_no_gdsc_supply"] = not any(
            "gdsc" in p for p in props
        )
        for key in (
            "ssphy_has_vdd", "ssphy_has_core", "ssphy_has_clocks",
            "ssphy_has_resets", "ssphy_no_power_domains", "ssphy_no_gdsc_supply",
        ):
            if not checks[key]:
                problems.append(f"{key} failed")
    else:
        problems.append("missing /soc/ssphy@88e8000")

    for path in (
        "/soc/qcom,gcc@100000",
        "/soc/rsc@18200000/drv@2/clock-controller",
        "/soc/clocks/usb3-phy-wrapper-gcc-usb30-pipe-clk",
        "/soc/clocks/sleep-clk",
    ):
        checks[f"provider:{path}"] = path in nodes
        if path not in nodes:
            problems.append(f"missing DT provider {path}")

    return {"result": "PASS" if not problems else "FAIL",
            "checks": checks, "problems": problems}


def audit_boot_image() -> dict:
    data = IMAGE.read_bytes()
    header = data[:1660]
    if header[:8] != b"ANDROID!":
        raise SystemExit("FAIL: bad boot image magic")
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr = struct.unpack_from("<IIII", header, 8)
    page = struct.unpack_from("<I", header, 36)[0]
    header_version = struct.unpack_from("<I", header, 40)[0]
    os_version = struct.unpack_from("<I", header, 44)[0]
    cmdline = (header[64:576] + header[608:1632]).split(b"\0")[0].decode()
    dtb_size = struct.unpack_from("<I", header, 1648)[0]
    dtb_addr = struct.unpack_from("<Q", header, 1652)[0]
    header_size = struct.unpack_from("<I", header, 1644)[0]
    return {
        "header_version": header_version,
        "header_size": header_size,
        "page_size": page,
        "os_version": f"{(os_version >> 25) & 0x7f}.{(os_version >> 18) & 0x7f}.{(os_version >> 11) & 0x7f}",
        "kernel_size": kernel_size,
        "kernel_addr": hex(kernel_addr),
        "ramdisk_size": ramdisk_size,
        "ramdisk_addr": hex(ramdisk_addr),
        "dtb_size": dtb_size,
        "dtb_addr": hex(dtb_addr),
        "cmdline": cmdline,
        "cmdline_sha256": hashlib.sha256(cmdline.encode()).hexdigest(),
        "total_size": len(data),
        "kernel_matches_file": data[page:page + kernel_size] == KERNEL.read_bytes(),
        "ramdisk_matches_file": data[page + ((kernel_size + page - 1) // page) * page:
                                      page + ((kernel_size + page - 1) // page) * page
                                      + ramdisk_size] == CPIO_GZ.read_bytes(),
    }


def audit_closure() -> dict:
    rows = parse_newc(gzip.decompress(CPIO_GZ.read_bytes()))
    modules = {name: blob for name, blob, _ in rows
               if name.startswith("modules/") and name.endswith(".ko")}
    kernel = parse_symvers(KERNEL_SYMVERS)
    peer = parse_symvers(PEER_SYMVERS)
    packaged = {Path(name).stem: name for name in modules}
    problems = []
    graph = {name: set() for name in modules}
    for name, blob in sorted(modules.items()):
        for symbol in module_imports(blob):
            if symbol in kernel:
                continue
            if symbol not in peer:
                problems.append({"module": name, "symbol": symbol, "problem": "untracked"})
                continue
            owner = Path(peer[symbol][1]).name
            for suffix in (".ko", ".o"):
                if owner.endswith(suffix):
                    owner = owner[:-len(suffix)]
            provider = packaged.get(owner)
            if provider is None:
                if owner not in ("vmlinux", "built-in"):
                    problems.append({"module": name, "symbol": symbol,
                                     "owner": peer[symbol][1],
                                     "problem": "provider not packaged"})
            elif provider != name:
                graph[name].add(provider)

    init = (C / "init_kexecfull.c").read_text()
    active = []
    for line in init.splitlines():
        stripped = line.strip()
        if stripped.startswith("/*") or stripped.startswith("//"):
            continue
        for match in re.finditer(
            r'loadrep(?:_params|_scm_once)?\("(/modules/[^"]+)"', line
        ):
            active.append(match.group(1))
    order = {name: index for index, name in enumerate(active)}
    order_errors = []
    for required in REQUIRED_ACTIVE:
        if required not in order:
            order_errors.append(f"missing required active load {required}")
    for forbidden in FORBIDDEN_ACTIVE:
        if forbidden in order:
            order_errors.append(f"forbidden active load {forbidden}")
    if "/modules/arm_smmu.ko" in active:
        order_errors.append("arm_smmu active load present")
    if 'loadrep("/modules/phy-msm-ssusb-qmp.ko");' not in init:
        order_errors.append("SSPHY active load missing")

    secseq = '\tloadrep("/modules/secure_buffer.ko");\n\tstagea_iommu_load_sequence();'
    if secseq not in init:
        order_errors.append("secure_buffer is not immediately followed by stagea sequence call")

    fstart = init.index("static void stagea_iommu_load_sequence(void)")
    fend = init.index("\n}\n", fstart)
    body = init[fstart:fend]
    a = body.find('loadrep("/modules/iommu-logger.ko")')
    b = body.find('loadrep("/modules/qcom_iommu_util.ko")')
    if a < 0 or b < 0 or a > b:
        order_errors.append("stagea internal order is not iommu-logger then qcom_iommu_util")

    # SCM gate must run before the dependent chain loads.
    scm_pos = order.get("/modules/qcom-scm.ko")
    if scm_pos is None:
        order_errors.append("SCM load not in active order")
    else:
        for dependent in ("/modules/pinctrl-msm.ko", "/modules/usbpd.ko"):
            if dependent in order and order[dependent] < scm_pos:
                order_errors.append(f"{dependent} loads before qcom-scm")

    # The SCM gate reads these module parameters after load.  The upstream
    # build lacks them, which short-circuited the first combined boot.
    scm_blob = modules.get("modules/qcom-scm.ko")
    scm_params = []
    if scm_blob is None:
        order_errors.append("qcom-scm.ko missing from initramfs")
    else:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "qcom-scm.ko"
            path.write_bytes(scm_blob)
            info = subprocess.run(["modinfo", str(path)], capture_output=True,
                                  text=True, check=True).stdout
        scm_params = sorted(
            line.split(":", 1)[1].strip().split(":")[0]
            for line in info.splitlines() if line.startswith("parm:")
        )
        for required_param in ("diag_skip_dload_query",
                               "diag_skip_kexec_poweroff_actions"):
            if required_param not in scm_params:
                order_errors.append(
                    f"qcom-scm.ko lacks SCM gate parameter {required_param}")

    return {
        "result": "PASS" if not problems and not order_errors else "FAIL",
        "module_count": len(modules),
        "peer_dependencies": {n: sorted(x) for n, x in sorted(graph.items()) if x},
        "problems": problems,
        "order_errors": order_errors,
        "active_load_order": active,
        "required_active": REQUIRED_ACTIVE,
        "forbidden_active": FORBIDDEN_ACTIVE,
        "arm_smmu_active_load": "/modules/arm_smmu.ko" in active,
        "ssphy_active_load": "/modules/phy-msm-ssusb-qmp.ko" in active,
        "dwc3_active_load": "/modules/dwc3-msm.ko" in active,
        "arm_smmu_forbidden": "/modules/arm_smmu.ko" not in active,
        "dwc3_gdsc_only_param": 'loadrep_params("/modules/dwc3-msm.ko", "gdsc_only=1")' in init,
        "scm_module_parameters": scm_params,
    }


def main() -> int:
    EV.mkdir(exist_ok=True)
    kernel_sha = sha(KERNEL)
    dtb_sha = sha(DTB)
    if kernel_sha != EXPECTED["kernel"]:
        raise SystemExit(f"FAIL: kernel {kernel_sha}")
    if dtb_sha != EXPECTED["dtb"]:
        raise SystemExit(f"FAIL: dtb {dtb_sha}")
    if sha(KERNEL_SYMVERS) != EXPECTED["kernel_symvers"]:
        raise SystemExit("FAIL: kernel symvers")
    if sha(PEER_SYMVERS) != EXPECTED["peer_symvers"]:
        raise SystemExit("FAIL: peer symvers")

    dt = audit_dt()
    boot = audit_boot_image()
    closure = audit_closure()
    boot["kernel_matches_file"] = boot["kernel_matches_file"] and kernel_sha == EXPECTED["kernel"]
    boot["dtb_matches_file"] = boot["dtb_size"] == DTB.stat().st_size

    result = "PASS" if dt["result"] == "PASS" and closure["result"] == "PASS" else "FAIL"
    report = {
        "result": result,
        "kernel_sha256": kernel_sha,
        "dtb_sha256": dtb_sha,
        "dt_contract": dt,
        "boot_image": boot,
        "closure": closure,
    }
    (EV / "offline-audit.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps({
        "result": result,
        "dt": dt["result"],
        "closure": closure["result"],
        "problems": dt["problems"] + closure["problems"] + closure["order_errors"],
        "boot": {k: boot[k] for k in (
            "header_version", "page_size", "kernel_size", "ramdisk_size",
            "dtb_size", "cmdline_sha256", "total_size",
            "kernel_matches_file", "dtb_matches_file")},
    }, indent=2, sort_keys=True))
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
