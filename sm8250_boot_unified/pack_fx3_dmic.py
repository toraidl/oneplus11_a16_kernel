#!/usr/bin/env python3
"""Finalize a pinned Find X3 unified boot with the accepted boot53 DMIC route."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import pack_sm8250_boot as boot

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads(Path(__file__).with_name("sm8250_boot_spec.json").read_text())
UNIFIED = ROOT / "out/sm8250-boot-unified-20261214"
BASES = {
    "active": (UNIFIED / "boot-fx3-5.15-unified-ksulkm-mhir7-20261214.img",
               "84408c6faa0e61ef641166ed540a4c6426009f5e02d8333d6654346a9ee344ac"),
    "diagnostic": (ROOT / "out/sm8250-audio-cleanup-cluster-e3-off-20261215/boot-fx3-5.15-cluster-e3-off-audio-cleanup-20261215.img",
                   "564492b52e324515cdc103532b4af15cfa59889c3c66c2b4dccebaefd0aae1f5"),
}
DONOR = ROOT / "fx3_device_analysis/bringup-20261207/voice-audio-20261208/boot53-machine/boot-dmic-fix.img"
VENDOR = ROOT / "out/sm8250-515opt-baseline-20261215/vendor-fx3-5.15-noksu-opt-baseline-20261215.img"
VENDOR_SHA = "a557580a6ff5b58203886dd582c49310fb42f0241da4c94207583c46bdc6dbc2"
TARGET = boot.MOD_PREFIX + "machine_dlkm.ko"
OLD = "76646e009c0c6beadbd989430d4719880ca6feb03adf20a31da9d3622942d10a"
FIXED = "80c1fd389b303fb80f60c19104b86db4b4270e153c506e2b32cc67b9a7631a0e"
SHA = boot.sha256_bytes


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unpack(blob):
    image = boot.parse_boot_v2(blob)
    archive, footer = boot.split_ramdisk_and_bootconfig(image["ramdisk"])
    entries = boot.parse_cpio(archive)
    require(len({n for n, _, _ in entries}) == len(entries), "duplicate cpio member")
    return image, entries, footer


def replacement():
    donor = DONOR.read_bytes()
    require(SHA(donor) == "ed7275e761a471695f85bf1e1cf3a96ad15cbbed6d4ee6af18b218ee05637d0b", "boot53 SHA")
    raw = next(d for n, _, d in unpack(donor)[1] if n == TARGET)
    require(SHA(raw) == "bca72a1b07e140b7bc9ee0e05f7f5fa74426748388a1cb3f8a86993626acafea", "boot53 machine SHA")
    with tempfile.TemporaryDirectory() as td:
        return boot.strip_ko_debug(Path(SPEC["tools"]["llvm_strip"]), raw, Path(td), "machine_dlkm.ko")


def check_machine(old, new):
    require(SHA(old) == OLD and SHA(new) == FIXED, "unexpected machine module")
    require(b"action=reverse_supply_rewire rc=0" in new, "DMIC rewire missing")
    before, after = map(boot.parse_elf64_ko, (old, new))
    require(before["versions"] == after["versions"] and len(after["versions"]) == 102, "import CRC drift")
    require(before["exports"] == after["exports"] == {}, "export drift")
    require(after["has_symtab"] and not after["debug_sections"], "strip failed")
    for prefix in (b"vermagic=", b"depends="):
        values = [next(x for x in m.split(b"\0") if x.startswith(prefix)) for m in (old, new)]
        require(values[0] == values[1], f"modinfo changed: {prefix}")


def verify(base, result):
    a, old, bc = unpack(base)
    b, new, footer = unpack(result)
    require(len(result) <= SPEC["boot_cap_bytes"], "boot too large")
    require(len(bc) == 604 and bc == footer, "bootconfig changed")
    for key in ("kernel", "dtb", "second", "recovery_dtbo", "cmdline_primary", "cmdline_extra"):
        require(a[key] == b[key], f"{key} changed")
    require("module_blacklist=mhi_pci_generic" in b["cmdline_primary"].split(), "r7 blacklist missing")
    for img in (a, b):
        for start, end in ((16, 20), (576, 608)):
            img["header"][start:end] = bytes(end-start)
    require(a["header"] == b["header"], "unexpected header change")
    require(len(old) == len(new), "member count changed")
    changed = []
    for (n, f, d), (k, g, e) in zip(old, new):
        require(n == k and f[:6]+f[7:] == g[:6]+g[7:], f"metadata drift: {n}")
        if d != e:
            changed.append(n)
            if n == TARGET:
                check_machine(d, e)
    require(changed == [TARGET], f"unexpected changes: {changed}")
    files = {n: d for n, _, d in new}
    load = files[boot.MOD_PREFIX+"modules.load"].decode().splitlines()
    deps = dict(row.split(":", 1) for row in files[boot.MOD_PREFIX+"modules.dep"].decode().splitlines() if row)
    modules = {Path(n).name for n in files if n.startswith(boot.MOD_PREFIX) and n.endswith(".ko")}
    require(set(load) == modules and load[0] == "oplus_kmsg_wb.ko", "module list")
    require(all(m in deps and set(deps[m].split()) <= modules for m in modules), "module dependencies")
    return {"changed": changed, "boot_modules": len(modules), "machine_sha256": FIXED,
            "matching_import_crcs": 102, "bootconfig_bytes": len(bc), "dtb_sha256": SHA(a["dtb"]),
            "kernel_sha256": SHA(a["kernel"]), "image_sha256": SHA(result), "size": len(result)}


def verify_abi(entries):
    tools = SPEC["tools"]
    vendor = boot.extract_vendor_515_kos(Path(tools["extract_erofs"]), VENDOR)
    require(len(vendor) == 47, "unexpected vendor inventory")
    modules = {"vendor/" + k: v for k, v in vendor.items()}
    modules.update({"boot/" + Path(n).name: d for n, _, d in entries
                    if n.startswith(boot.MOD_PREFIX) and n.endswith(".ko")})
    parsed = {name: boot.parse_elf64_ko(d) for name, d in modules.items()}
    providers = boot.load_vmlinux_symvers(Path(tools["vmlinux_symvers"]))
    for info in parsed.values():
        providers.update(info["exports"])
    mismatches = []
    for name, info in sorted(parsed.items()):
        for sym, need in sorted(info["versions"].items()):
            require(sym in providers, f"missing {name}:{sym}")
            got = providers[sym]
            if need != got:
                mismatches.append(f"{name}:{sym}(need=0x{need:08x},got=0x{got:08x})")
    require(set(mismatches) <= set(SPEC["known_baseline_crc_mismatches"]),
            f"unexpected ABI mismatch: {mismatches}")
    return {"vendor_modules": len(vendor), "missing_symbols": 0,
            "inherited_crc_mismatches": mismatches}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", choices=BASES, default="active")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    path, expected = BASES[args.base]
    base = path.read_bytes()
    require(SHA(base) == expected and boot.sha256_file(VENDOR) == VENDOR_SHA, "baseline mismatch")
    image, entries, footer = unpack(base)
    fixed = replacement()
    old = next(d for n, _, d in entries if n == TARGET)
    check_machine(old, fixed)
    updated = [(n, f, fixed if n == TARGET else d) for n, f, d in entries]
    gz = subprocess.run(["gzip", "-9", "-n", "-c"], input=boot.build_cpio(updated),
                        check=True, stdout=subprocess.PIPE).stdout
    blob = boot.build_boot_v2(image, image["cmdline_primary"], gz + bytes(-len(gz) % 4) + footer)
    report = verify(base, blob)
    baseline_abi = verify_abi(entries)
    require(verify_abi(unpack(blob)[1]) == baseline_abi, "boot/vendor ABI changed")
    report.update(baseline_abi)
    report.update(base=args.base, base_sha256=expected, vendor_sha256=VENDOR_SHA, old_machine_sha256=OLD)
    out = args.out_dir / f"boot-fx3-{args.base}-dmic.img"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as f:
        f.write(blob)
    require(out.read_bytes() == blob, "disk readback")
    with out.with_suffix(".json").open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(out, report)


if __name__ == "__main__":
    main()
