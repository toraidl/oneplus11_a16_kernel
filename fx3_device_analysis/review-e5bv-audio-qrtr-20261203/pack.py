#!/usr/bin/env python3
"""Pack and audit the E5BV diagnostics against the hash-pinned E5BQ boot."""

import argparse
import gzip
import json
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
BASE = HERE.parent / "review-e5bq-audio-pd-20261203"
BASE_SHA = "e43dd324e56097664d21287a29952ba2cceb2b2770df96784c64c18b29992502"
IMAGE = HERE / "E5BV-kona-audio-qrtr.img"
RUNNER = HERE / "run-e5bv-8t.sh"
REPLACE = {
    "qcom_glink.ko": (
        "glink_irq", "glink_announce_enter", "glink_intent_tx", "glink_announce_done",
        "glink_tx_data", "glink_rx_done", "glink_rx_data", "glink_rx_handoff",
        "glink_rx_drop", "glink_rpmsg_open",
    ),
    "pdr_interface.ko": ("pdr_locator_server", "pdr_locate", "pdr_notifier_lookup", "pdr_listener"),
    "frpc-adsprpc.ko": ("pg_tx", "pg_rx", "pg_wait_enter", "pg_wait_done", "pdr_gate", "pdr_state"),
}
QRTR = ("qrtr.ko", "qrtr-smd.ko")
UPSTREAM = runpy.run_path(str(BASE / "pack.py"))
BUILD, GATE, TOOLS, K = (UPSTREAM[k] for k in ("BUILD", "GATE", "TOOLS", "K"))
EDIT = runpy.run_path(str(TOOLS / "edit-initramfs.py"))
SHA, KEY = BUILD["digest"], BUILD["path_key"]
TRAILER = b"TRAILER!!!"


def module_path(name):
    return HERE / "modules" / name


def module_info(name, blob):
    if blob[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", blob, 18)[0] != 183:
        raise ValueError(f"{name}: expected AArch64 ELF64 LE")
    if struct.unpack_from("<H", blob, 16)[0] != 1:
        raise ValueError(f"{name}: expected relocatable kernel module")
    return GATE["modinfo"](blob)


def imports(path):
    return {row[-1] for row in GATE["nm"](path, "-u")}


def audit_modules(base_members, added):
    proof = []
    for name, markers in REPLACE.items():
        path = module_path(name)
        original = base_members[KEY(name)]
        updated = path.read_bytes()
        before, after = (module_info(name, x) for x in (original, updated))
        for info in (before, after):
            # GLINK and PDR were in-tree modules in E5BQ.
            for key in ("intree", "scmversion"):
                info.pop(key, None)
        if before != after:
            raise ValueError(f"{name}: changed module metadata: {before} -> {after}")
        with tempfile.TemporaryDirectory(dir=WORK) as temp:
            old_path = Path(temp) / name
            old_path.write_bytes(original)
            if GATE["symbols"](old_path) != GATE["symbols"](path):
                raise ValueError(f"{name}: changed exported symbol ABI")
            extra_imports = imports(path) - imports(old_path)
            missing_imports = imports(old_path) - imports(path)
            if missing_imports or extra_imports - {"___ratelimit"}:
                raise ValueError(f"{name}: imports added={extra_imports} removed={missing_imports}")
        old_crcs, new_crcs = (dict(GATE["versions"](x)) for x in (original, updated))
        if set(new_crcs) - set(old_crcs) != extra_imports or any(
            new_crcs.get(sym) != crc for sym, crc in old_crcs.items()
        ):
            raise ValueError(f"{name}: unexpected import CRC change")
        for marker in markers:
            if f"FX3E5BV {marker}".encode() not in updated:
                raise ValueError(f"{name}: diagnostic marker missing: {marker}")
        proof.append(
            f"{name}: E5BQ exports and CRCs identical; imports {len(old_crcs)} -> "
            f"{len(new_crcs)}; added={','.join(sorted(extra_imports)) or 'none'}"
        )
    frpc = module_path("frpc-adsprpc.ko").read_bytes()
    if b"ctx_is_work_done=%u" not in frpc or b" isworkdone=" in frpc:
        raise ValueError("FastRPC waiter diagnostic field is stale")
    for name in added:
        path = module_path(name)
        data = path.read_bytes()
        info = module_info(name, data)
        defining = {row[-1] for row in GATE["nm"](path, "--defined-only")}
        if "init_module" not in defining or not GATE["versions"](data):
            raise ValueError(f"{name}: missing module init or version table")
        alias = "net-pf-42" if name == "qrtr.ko" else "rpmsg:IPCRTR"
        if alias not in info.get("alias", []):
            raise ValueError(f"{name}: missing {alias} alias")
        if name == "qrtr-smd.ko" and b"FX3E5BV qrtr_smd_bound" not in data:
            raise ValueError("missing successful QRTR endpoint registration marker")
        proof.append(
            f"{name}: init_module present; alias {alias}; "
            f"depends={info['depends'][0]}; imports with CRC={len(GATE['versions'](data))}"
        )
    return "\n".join(proof) + "\n"


def metadata(members, added):
    if not added:
        return {}
    load, dep, alias = (KEY(f"modules.{ext}") for ext in ("load", "dep", "alias"))
    order = members[load].decode().splitlines()
    index = order.index("qmi_helpers.ko")
    if any(KEY(name) in members or name in order for name in added):
        raise ValueError("QRTR module already present in E5BQ")
    order[index:index] = added
    position = {name: i for i, name in enumerate(order)}
    if len(position) != len(order) or not (
        position["qcom_glink.ko"] < position["qrtr.ko"] < position["qrtr-smd.ko"]
        < position["qmi_helpers.ko"] < position["pdr_interface.ko"]
        < position["frpc-adsprpc.ko"]
    ):
        raise ValueError("QRTR/PDR load order is invalid")
    dependencies, aliases = members[dep].decode(), members[alias].decode()
    names = {Path(path.decode()).stem.replace("-", "_"): Path(path.decode()).name
             for path in members if path.endswith(b".ko")}
    names.update({Path(name).stem.replace("-", "_"): name for name in added})
    for name in added:
        info = module_info(name, module_path(name).read_bytes())
        providers = [names[x.replace("-", "_")] for x in info["depends"][0].split(",") if x]
        if any(position[provider] >= position[name] for provider in providers):
            raise ValueError(f"dependency must load before {name}: {providers}")
        dependencies += f"{name}:" + "".join(f" {provider}" for provider in providers) + "\n"
        for item in info["alias"]:
            if any(line.split()[:2] == ["alias", item] for line in aliases.splitlines()):
                raise ValueError(f"conflicting module alias: {item}")
            aliases += f"alias {item} {info['name'][0]}\n"
    return {load: ("\n".join(order) + "\n").encode(),
            dep: dependencies.encode(), alias: aliases.encode()}


def audit_image(baseline, image, replacements, additions):
    before, after = (BUILD["unpack"](image_bytes) for image_bytes in (baseline, image))
    header = bytearray(image[:4096])
    header[16:20] = baseline[16:20]  # ramdisk_size
    if (header != baseline[:4096] or len(image) >= 96 * 1024**2
            or after != {**before, "ramdisk": after["ramdisk"]}):
        raise ValueError("kernel Image, DTB or boot header unexpectedly changed")
    cmdline = b" ".join(BUILD["cmdline_fields"](image)).split()
    if {arg for arg in cmdline if arg.startswith(b"log_buf_len=")} != {b"log_buf_len=8M"}:
        raise ValueError("boot log buffer changed")
    old_records, new_records = (
        list(EDIT["entries"](gzip.decompress(payload["ramdisk"]))) for payload in (before, after)
    )
    template = next(fields for name, fields, _, _ in old_records if name == KEY("qcom_glink.ko"))
    inode = max(fields[0] for _, fields, _, _ in old_records)
    expected = []
    for name, fields, _, raw in old_records:
        if name in replacements:
            raw = EDIT["record"](fields, name, replacements[name])
        elif name == TRAILER:
            for path, blob in additions.items():
                inode += 1
                add_fields = template.copy()
                add_fields[0] = inode
                expected.append(EDIT["record"](add_fields, path, blob))
        expected.append(raw)
    if [raw for _, _, _, raw in new_records] != expected:
        raise ValueError("CPIO readback differs in member content, metadata or order")
    packed = {name: data for name, _, data, _ in new_records if name.endswith(b".ko")}
    base_modules = sum(name.endswith(b".ko") for name, _, _, _ in old_records)
    if len(packed) != base_modules + len(additions):
        raise ValueError("unexpected module count or duplicate")
    return (
        f"kernel Image SHA256 {SHA(after['kernel'])}\nDTB SHA256 {SHA(after['dtb'])}\n"
        f"CPIO {len(old_records)} -> {len(new_records)}; modules {base_modules} -> {len(packed)}\n"
        f"PASS E5BQ boot header (except ramdisk size), Image, DTB, cmdline, helper and "
        f"{base_modules - len(REPLACE)} untouched modules are byte-identical\n"
    )


def offline_gate(image):
    return subprocess.run(
        ["python3", TOOLS / "offline-gate.py", K / "vmlinux", K / "modules.builtin", image],
        capture_output=True, text=True, check=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify", action="store_true", help="recheck the published image")
    modes.add_argument("--without-qrtr", action="store_true", help="pack a tracing-only fallback")
    args = parser.parse_args()
    (WORK / "tmp").mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(WORK / "tmp")
    baseline = BUILD["checked"](BASE / "E5BQ-kona-audio-pd.img", BASE_SHA)
    before = BUILD["unpack"](baseline)
    members = BUILD["blob_map"](before["ramdisk"])
    image_bytes = IMAGE.read_bytes() if args.verify else None
    if args.verify:
        packed_members = BUILD["blob_map"](BUILD["unpack"](image_bytes)["ramdisk"])
        added = tuple(name for name in QRTR if KEY(name) in packed_members)
        if added not in ((), QRTR):
            raise ValueError("partial QRTR transport packaged")
    else:
        added = () if args.without_qrtr else QRTR
    abi = audit_modules(members, added)
    lists = metadata(members, added)
    replacements = {KEY(name): module_path(name).read_bytes() for name in REPLACE}
    additions = {KEY(name): module_path(name).read_bytes() for name in added}
    if args.verify:
        print(audit_image(baseline, image_bytes, replacements | lists, additions), end="")
        gate = offline_gate(IMAGE)
        print(gate.stdout, end="")
        if gate.returncode or gate.stdout != (HERE / "offline-gate.txt").read_text():
            raise RuntimeError(f"offline gate verification failed: {gate.stderr}")
        if abi != (HERE / "module-abi.txt").read_text():
            raise ValueError("module ABI readback differs from published evidence")
        return

    kernel = K / "arch/arm64/boot/Image"
    if BUILD["checked"](kernel, BUILD["IMAGE_SHA"]) != before["kernel"]:
        raise ValueError("frozen Image disagrees with E5BQ")
    if b"fx3-e5bq-diag.txt" not in members[b"fx3-drm-test"]:
        raise ValueError("expected the E5BQ ADSP helper")
    cpio = WORK / "base.cpio.gz"
    cpio.write_bytes(before["ramdisk"])
    dtb = WORK / "e5bv.dtb"
    dtb.write_bytes(before["dtb"])
    for path, data in lists.items():
        (WORK / Path(path.decode()).name).write_bytes(data)
    spec = {
        "replace": {KEY(name).decode(): str(module_path(name)) for name in REPLACE},
        "add": {KEY(name).decode(): str(module_path(name)) for name in added},
        "add_template": KEY("qcom_glink.ko").decode(),
    }
    spec["replace"].update({path.decode(): str(WORK / Path(path.decode()).name) for path in lists})
    spec_path = WORK / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2) + "\n")
    ramdisk = WORK / "e5bv.cpio.gz"
    ramdisk.unlink(missing_ok=True)
    BUILD["run_to_file"](
        ["python3", TOOLS / "edit-initramfs.py", cpio, ramdisk, spec_path],
        HERE / "logs/ramdisk.log",
    )
    staged = WORK / IMAGE.name
    BUILD["run_to_file"](
        ["python3", HERE.parent / "exp-boot1/pack_boot.py", staged, kernel, ramdisk, dtb,
         b"".join(BUILD["cmdline_fields"](baseline)).decode("ascii")],
        HERE / "logs/pack.log",
    )
    packed = staged.read_bytes()
    readback = audit_image(baseline, packed, replacements | lists, additions)
    # Evaluate the final image's modules against the actual booted kernel ABI.
    gate = offline_gate(staged)
    if gate.returncode or "RESULT PASS\n" not in gate.stdout:
        (HERE / "logs/offline-gate-failed.txt").write_text(gate.stdout + gate.stderr)
        raise RuntimeError("offline ABI gate failed; see logs/offline-gate-failed.txt")
    (HERE / "offline-gate.txt").write_text(gate.stdout)
    (HERE / "module-abi.txt").write_text(abi)
    digest = SHA(packed)
    proof = (f"E5BQ input {BASE_SHA}\nE5BV image {digest} {len(packed)} bytes\n"
             + f"Replaced modules: {', '.join(REPLACE)}\n"
             + f"Added modules: {', '.join(added) or 'none (tracing-only)'}\n" + readback)
    (HERE / "payload-readback.txt").write_text(proof)
    (HERE / "ALLOW_RUN").write_text(
        "One temporary E5BV diagnostic boot on PEDM00/OP4E5D USB 7f95dee9 after coordinator review.\n"
        f"{digest}  {IMAGE.name}\n"
        "Review STOP_ALL_TESTS, stock #155 identity and recovery before staging.\n"
    )
    staged.replace(IMAGE)
    artifacts = [
        IMAGE, HERE / "ALLOW_RUN", HERE / "offline-gate.txt", HERE / "module-abi.txt",
        HERE / "payload-readback.txt", HERE / "REPORT.md", HERE / "build.sh", HERE / "pack.py",
        HERE / "verify.sh", HERE / "logs/audio-build.log",
        RUNNER, ramdisk, dtb, *sorted((HERE / "src").iterdir()),
        *(module_path(name) for name in (*REPLACE, *added)),
        *(WORK / Path(path.decode()).name for path in lists),
    ]
    if added:
        artifacts.append(HERE / "logs/qrtr-build.log")
    (HERE / "SHA256SUMS").write_text("".join(
        f"{SHA(path.read_bytes())}  {path.relative_to(HERE)}\n" for path in artifacts
    ))
    print(proof, end="")


if __name__ == "__main__":
    main()
