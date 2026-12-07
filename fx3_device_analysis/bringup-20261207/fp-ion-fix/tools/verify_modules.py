#!/usr/bin/env python3
"""Check vermagic, CFI entry point, unresolved symbols and modversion CRCs."""

import argparse
import pathlib
import re
import subprocess
import sys


def run(*args):
    return subprocess.run(args, check=True, text=True, capture_output=True).stdout


def read_symvers(paths):
    providers = {}
    conflicts = []
    for path in paths:
        for line in pathlib.Path(path).read_text().splitlines():
            fields = line.split()
            if len(fields) < 3:
                continue
            crc, name, provider = fields[:3]
            prior = providers.get(name)
            if prior is not None and prior[0].lower() != crc.lower():
                conflicts.append((name, prior, (crc, provider, str(path))))
            else:
                providers[name] = (crc, provider, str(path))
    return providers, conflicts


def check_module(path, expected_vermagic, providers):
    failures = []
    vermagic = run("modinfo", "-F", "vermagic", str(path)).strip()
    if vermagic != expected_vermagic:
        failures.append(f"vermagic mismatch: {vermagic!r}")

    symbols = run("readelf", "-sW", str(path))
    cfi_present = bool(
        re.search(r"\bFUNC\s+GLOBAL\s+DEFAULT\s+\S+\s+__cfi_check\b", symbols)
    )
    if not cfi_present:
        failures.append("missing global __cfi_check")

    undefined = set()
    for line in symbols.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[6] == "UND" and parts[7] not in ("", "0"):
            undefined.add(parts[7].split("@", 1)[0])

    for name in sorted(undefined):
        if name not in providers:
            failures.append(f"unresolved symbol: {name}")

    version_dump = run("modprobe", "--dump-modversions", str(path))
    versions = {}
    for line in version_dump.splitlines():
        fields = line.split()
        if len(fields) == 2:
            versions[fields[1]] = fields[0]
    for name, actual in sorted(versions.items()):
        entry = providers.get(name)
        if entry is None:
            failures.append(f"no CRC provider for {name}")
        elif entry[0].lower() != actual.lower():
            failures.append(f"CRC mismatch {name}: module={actual} provider={entry[0]} ({entry[1]})")

    deps = run("modinfo", "-F", "depends", str(path)).strip()
    return vermagic, deps, cfi_present, len(undefined), len(versions), failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vermagic", required=True)
    parser.add_argument("--symvers", action="append", required=True)
    parser.add_argument("modules", nargs="+", type=pathlib.Path)
    args = parser.parse_args()

    providers, conflicts = read_symvers(args.symvers)
    if conflicts:
        for name, old, new in conflicts:
            print(f"provider CRC conflict {name}: {old} vs {new}", file=sys.stderr)
        return 2

    failed = False
    for module in args.modules:
        vermagic, deps, cfi_present, undef_count, version_count, errors = check_module(
            module, args.vermagic, providers
        )
        cfi = "present" if cfi_present else "missing"
        print(f"{module}: vermagic={vermagic}; depends={deps or '-'}; __cfi_check={cfi}")
        print(f"  undefined={undef_count}; versioned_imports={version_count}; failures={len(errors)}")
        for error in errors:
            print(f"  FAIL: {error}")
        failed |= bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
