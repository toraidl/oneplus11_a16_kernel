#!/usr/bin/env python3
import argparse
from collections import defaultdict
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent / "review-r47-qseecom-module-20261201"
KERNEL = BASE / "kernel/vmlinux"
PEERS = ROOT / "work/peers/lib/modules/5.15"

def run(*args):
    return subprocess.check_output(args, text=True).strip()

def symbols(elf):
    return {row[0]: row[1:] for line in run("nm", "-P", elf).splitlines()
            if len(row := line.split()) >= 2}

def exports(elf):
    sym = symbols(elf)
    return {name[10:]: int(crc[1], 16) if crc and crc[0] == "A" else None
            for name in sym if name.startswith("__ksymtab_")
            for crc in [sym.get("__crc_" + name[10:])]}

def metadata(elf, field):
    return run("modinfo", "-F", field, elf)

def symvers(path):
    return {name: (int(crc, 16), owner)
            for line in path.read_text().splitlines()
            for crc, name, owner, *_ in [line.split()]}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("modules", type=Path, nargs="+")
    args = parser.parse_args()
    provider_files = [KERNEL, *sorted(PEERS.glob("*.ko")), *args.modules]
    index = defaultdict(dict)
    for provider in provider_files:
        for symbol, crc in exports(provider).items():
            index[symbol][provider] = crc
    kernel_expected = symvers(BASE / "kernel/Module.symvers")
    peer_expected = symvers(BASE / "work/peer-only.Module.symvers")
    peer_expected.update(symvers(BASE / "qcom-scm.Module.symvers"))
    print(f"Provider inventory: vmlinux plus {len(list(PEERS.glob("*.ko")))} shipped peers and {len(args.modules)} input module(s)")
    print("Pinned module vermagic:", metadata(PEERS / "sg.ko", "vermagic"))
    failed = False
    for module in args.modules:
        sym = symbols(module)
        undefined = {name: items[0] for name, items in sym.items() if items[0] in {"U", "w", "v"}}
        versions = {name: int(crc, 16)
                    for line in run("modprobe", "--show-modversions", module).splitlines()
                    for crc, name in [line.split()]}
        info = run("readelf", "-Ws", module)
        sizes = [int(row[2]) for line in info.splitlines()
                 if len(row := line.split()) >= 8 and row[7] == "__this_module"]
        cfi = "__cfi_check" in sym and "__ubsan_handle_cfi_check_fail_abort" in undefined
        vermagic = metadata(module, "vermagic")
        abi = cfi and sizes == [960] and vermagic == metadata(PEERS / "sg.ko", "vermagic")
        print(f"\n{module} ({module.stat().st_size} bytes, {hashlib.file_digest(module.open('rb'), 'sha256').hexdigest()})")
        print(f"vermagic={vermagic}\n__this_module={sizes} CFI check+handler={cfi} ABI={'PASS' if abi else 'FAIL'}")
        print("modinfo depends:", metadata(module, "depends"))
        print("modinfo softdep:", metadata(module, "softdep"))
        providers = set()
        failures = 0
        for name in sorted(set(undefined) | versions.keys()):
            crc = versions.get(name)
            candidates = {p: value for p, value in index[name].items() if p != module}
            owners = [p for p, value in candidates.items() if crc is not None and value == crc]
            entry = kernel_expected.get(name) or peer_expected.get(name)
            provenance = f"{entry[1]}@0x{entry[0]:08x}" if entry else "—"
            if not candidates:
                status = "MISSING"
            elif len(candidates) > 1:
                status = "AMBIGUOUS"
            elif not owners:
                status = "CRC_MISSING_OR_MISMATCH"
            elif entry and entry[0] != crc:
                status = "SYMVERS_MISMATCH"
            else:
                status = "OK"
                providers.update(p.name for p in owners if p != KERNEL)
            if status != "OK":
                failures += 1
            seen = ",".join(f"{p.name}@{f'0x{v:08x}' if v is not None else '?'}"
                            for p, v in candidates.items()) or "—"
            encoded = f"0x{crc:08x}" if crc is not None else "—"
            print(f"{status}\t{name}\t{undefined.get(name, 'loader')}\t{encoded}\t{seen}\t{provenance}")
        print(f"{len(undefined)} undefined; {len(versions)} version entries; {failures} import failures")
        print("Required peer providers:", ", ".join(sorted(providers)) or "—")
        failed |= bool(failures) or not abi
    return int(failed)

if __name__ == "__main__":
    raise SystemExit(main())
