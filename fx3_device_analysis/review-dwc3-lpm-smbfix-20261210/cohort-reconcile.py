#!/usr/bin/env python3
"""Reconcile a rebuilt module's imports against the cohort it must load into.

Extracts every .ko from a boot image's ramdisk, builds a symbol/CRC database
from what those modules export, and checks a target module's 182-ish imports
against (kernel Module.symvers + cohort exports + itself). Any import that
cannot be resolved to an exact CRC is a hard failure: that module will be
refused at load time even if it compiles cleanly.

Usage:
  cohort-reconcile.py --boot <boot.img> --module <target.ko>
                      [--kernel-symvers <Module.symvers>]... [--json <out.json>]

Exit code 0 only when every import resolves with an exact CRC match.
"""
import argparse
import collections
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import zlib

MODPROBE = "modprobe"


def die(msg):
    print(f"FAIL {msg}", file=sys.stderr)
    sys.exit(2)


def boot_ramdisk(d):
    if d[:8] != b"ANDROID!":
        die("not an Android boot image")
    ks, ka, rs, ra, ss, sa, tags, pg, hv = struct.unpack_from("<9I", d, 8)
    if hv != 2:
        die(f"header version {hv} unsupported")
    roff = pg + ((ks + pg - 1) // pg) * pg
    o = zlib.decompressobj(31)
    raw = o.decompress(d[roff:roff + rs])
    if not o.eof:
        die("ramdisk member truncated")
    return raw


def cpio_entries(raw):
    out = []
    i = 0
    while True:
        hdr = raw[i:i + 110]
        if hdr[:6] != b"070701":
            die(f"bad cpio magic at {i}")
        f = [int(hdr[6 + 8 * k:14 + 8 * k], 16) for k in range(13)]
        ns, fs = f[11], f[6]
        name = raw[i + 110:i + 110 + ns - 1].decode("utf-8", "replace")
        i += 110 + ns
        i = (i + 3) & ~3
        body = raw[i:i + fs]
        i = (i + fs + 3) & ~3
        if name == "TRAILER!!!":
            return out
        out.append((name, body))


def show(kind, path):
    """kind = exports | modversions -> {name: crc}"""
    flag = "--show-exports" if kind == "exports" else "--show-modversions"
    r = subprocess.run([MODPROBE, flag, path], capture_output=True, text=True)
    db = {}
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("0x"):
            name = parts[1]
            # --show-exports prints "0xCRC<TAB>symbol<TAB>module"; the CRC is
            # always first, the symbol second.
            db.setdefault(name, set()).add(parts[0])
    return db


def kernel_symvers(paths):
    db = collections.defaultdict(set)
    for p in paths:
        with open(p, errors="replace") as fh:
            for line in fh:
                f = line.split("\t")
                if len(f) >= 2:
                    db[f[1]].add(f[0])
    return db


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boot", required=True)
    ap.add_argument("--module", required=True)
    ap.add_argument("--kernel-symvers", action="append", default=[])
    ap.add_argument("--json")
    ap.add_argument("--deployed",
                    help="the module currently in the image; compares its exports and imports "
                         "(a consumer such as redriver breaks if the export CRC moves)")
    args = ap.parse_args()

    if not args.kernel_symvers:
        die("give at least one --kernel-symvers (the O= Module.symvers you build against)")

    data = open(args.boot, "rb").read()
    boot_sha = hashlib.sha256(data).hexdigest()
    entries = cpio_entries(boot_ramdisk(data))
    kos = [(n, b) for n, b in entries if n.endswith(".ko")]
    if not kos:
        die("no modules in ramdisk")

    kdb = kernel_symvers(args.kernel_symvers)

    cohort = collections.defaultdict(set)
    per_module = {}
    with tempfile.TemporaryDirectory() as td:
        for name, body in kos:
            p = os.path.join(td, os.path.basename(name))
            with open(p, "wb") as fh:
                fh.write(body)
            exp = show("exports", p)
            for sym, crcs in exp.items():
                cohort[sym] |= crcs
            per_module[os.path.basename(name)] = {
                "sha256": hashlib.sha256(body).hexdigest(),
                "size": len(body),
                "exports": len(exp),
                "exports_db": {k: sorted(v) for k, v in exp.items()},
            }
        target_imports = show("modversions", args.module)
        target_exports = show("exports", args.module)
        target_sha = hashlib.sha256(open(args.module, "rb").read()).hexdigest()

    deployed = None
    if args.deployed:
        d_exp = show("exports", args.deployed)
        d_imp = show("modversions", args.deployed)
        exp_missing = sorted(set(d_exp) - set(target_exports))
        exp_changed = sorted(k for k in set(d_exp) & set(target_exports)
                             if d_exp[k] != target_exports[k])
        imp_changed = sorted(k for k in set(d_imp) & set(target_imports)
                             if d_imp[k] != target_imports[k])
        deployed = {
            "path": os.path.abspath(args.deployed),
            "sha256": hashlib.sha256(open(args.deployed, "rb").read()).hexdigest(),
            "exports_expected": {k: sorted(v) for k, v in d_exp.items()},
            "exports_missing_in_new": exp_missing,
            "exports_crc_changed": exp_changed,
            "imports_crc_changed": imp_changed,
            "ok": not (exp_missing or exp_changed or imp_changed),
        }
        print(f"deployed {deployed['sha256'][:16]} exports {len(d_exp)} imports {len(d_imp)}")
        for k in exp_missing:
            print(f"  EXPORT MISSING {k} (consumers will fail to load)")
        for k in exp_changed:
            print(f"  EXPORT CRC MOVED {k}: {sorted(d_exp[k])} -> {sorted(target_exports[k])}"
                  f" (consumers will fail to load)")
        for k in imp_changed:
            print(f"  IMPORT CRC MOVED {k}")
        if not deployed["ok"]:
            print("VERDICT FAIL (deployed comparison)")

    rows = []
    unresolved = []
    for sym, crcs in sorted(target_imports.items()):
        want = set(crcs)
        k = want & kdb.get(sym, set())
        c = want & cohort.get(sym, set())
        if k:
            src = "kernel"
        elif c:
            src = "cohort"
        elif sym in target_exports and want & target_exports.get(sym, set()):
            src = "self"
        else:
            src = "UNRESOLVED"
            unresolved.append({"symbol": sym, "crc": sorted(want)})
        rows.append({"symbol": sym, "crc": sorted(want), "resolved_by": src})

    report = {
        "boot": {"path": os.path.abspath(args.boot), "sha256": boot_sha,
                 "modules_in_ramdisk": len(kos)},
        "module": {"path": os.path.abspath(args.module), "sha256": target_sha,
                   "size": os.path.getsize(args.module),
                   "imports": len(target_imports),
                   "exports": sorted(target_exports)},
        "cohort": {"symbols": len(cohort),
                   "modules": {k: {kk: vv for kk, vv in v.items() if kk != "exports_db"}
                               for k, v in per_module.items()}},
        "kernel_symvers": [os.path.abspath(p) for p in args.kernel_symvers],
        "resolved": len(rows) - len(unresolved),
        "unresolved": unresolved,
        "rows": rows,
        "deployed_comparison": deployed,
        "verdict": "PASS" if (not unresolved and (deployed is None or deployed["ok"])) else "FAIL",
    }

    if args.json:
        with open(args.json, "w") as fh:
            json.dump(report, fh, indent=2)

    by_src = collections.Counter(r["resolved_by"] for r in rows)
    print(f"boot {boot_sha[:16]} ramdisk modules {len(kos)} cohort symbols {len(cohort)}")
    print(f"target {target_sha[:16]} imports {len(rows)} exports {len(target_exports)}")
    print("resolved by: " + ", ".join(f"{k}={v}" for k, v in sorted(by_src.items())))
    for u in unresolved:
        print(f"  UNRESOLVED {u['symbol']} {u['crc']}")
    print("VERDICT " + report["verdict"])
    if report["verdict"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
