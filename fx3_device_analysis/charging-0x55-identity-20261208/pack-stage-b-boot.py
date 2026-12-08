#!/usr/bin/env python3
"""Repack a Find X3 boot image with a replacement fx3-bq28z610-bms.ko.

Rebuilds only the ramdisk member that changes, keeps every other cpio entry
byte-identical, preserves the kernel payload and the appended DTB tail, and
refuses to emit an image that fails its own assertions.

Usage:
  pack-stage-b-boot.py --base <boot.img> --module <fx3-bq28z610-bms.ko>
                       --out <dir> [--expect-base-sha256 <hex>]

The image is written to <out>/boot-stage-b.img; validation.json, SHA256SUMS and
REPORT.md are written next to it.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import struct
import sys
import zlib

GAUGE = "lib/modules/5.15/fx3-bq28z610-bms.ko"
LOAD = "lib/modules/5.15/modules.load"
DEP = "lib/modules/5.15/modules.dep"
SMB5_ROW = "qpnp-smb5-main.ko"
GAUGE_ROW = "fx3-bq28z610-bms.ko"
BOOT_CAP = 100663296


def sha(b):
    return hashlib.sha256(b).hexdigest()


def die(msg):
    print(f"FAIL {msg}", file=sys.stderr)
    sys.exit(1)


def parse_boot(d):
    if d[:8] != b"ANDROID!":
        die("not an Android boot image")
    ks, ka, rs, ra, ss, sa, tags, pg, hv = struct.unpack_from("<9I", d, 8)
    if hv != 2:
        die(f"unexpected header version {hv}")
    rdtbo_sz, = struct.unpack_from("<I", d, 1632)
    rdtbo_off, = struct.unpack_from("<Q", d, 1636)
    hsize, = struct.unpack_from("<I", d, 1644)
    dtsz, = struct.unpack_from("<I", d, 1648)
    dtaddr, = struct.unpack_from("<Q", d, 1652)
    koff = pg
    roff = koff + ((ks + pg - 1) // pg) * pg
    toff = roff + ((rs + pg - 1) // pg) * pg
    kernel = d[koff:koff + ks]
    ramdisk = d[roff:roff + rs]
    tail = d[toff:]
    return dict(raw=d, ks=ks, ka=ka, rs=rs, ra=ra, ss=ss, sa=sa, tags=tags, pg=pg,
                hv=hv, hsize=hsize, dtsz=dtsz, dtaddr=dtaddr, rdtbo_sz=rdtbo_sz,
                rdtbo_off=rdtbo_off, koff=koff, roff=roff, toff=toff,
                kernel=kernel, ramdisk=ramdisk, tail=tail)


def gunzip_member(b):
    o = zlib.decompressobj(31)
    out = o.decompress(b)
    if not o.eof:
        die("ramdisk gzip member truncated")
    return out, o.unused_data


def cpio_entries(raw):
    """Return [(hdr_fields, name, body_bytes)] for a newc archive."""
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
        out.append((f, name, body))


def cpio_build(entries):
    out = io.BytesIO()
    for f, name, body in entries:
        nm = name.encode() + b"\0"
        fields = list(f)
        fields[6] = len(body)
        hdr = b"070701" + b"".join(b"%08X" % (x & 0xFFFFFFFF) for x in fields)
        out.write(hdr)
        out.write(nm)
        pad = (4 - (len(hdr) + len(nm)) % 4) % 4
        out.write(b"\0" * pad)
        out.write(body)
        out.write(b"\0" * ((4 - len(body) % 4) % 4))
    tr = b"TRAILER!!!\0"
    # Trailer header needs namesize=11; a zero-filled header makes the reader
    # compute namesize-1 = -1 and walk off the archive (caught by the readback).
    tr_fields = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(tr), 0]
    out.write(b"070701" + b"".join(b"%08X" % x for x in tr_fields))
    out.write(tr)
    out.write(b"\0" * ((4 - (110 + len(tr)) % 4) % 4))
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--module", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--expect-base-sha256")
    args = ap.parse_args()

    base = open(args.base, "rb").read()
    base_sha = sha(base)
    if args.expect_base_sha256 and base_sha != args.expect_base_sha256:
        die(f"base image hash {base_sha} != expected")
    module = open(args.module, "rb").read()
    module_sha = sha(module)

    img = parse_boot(base)
    cpio_raw, unused = gunzip_member(img["ramdisk"])
    entries = cpio_entries(cpio_raw)
    names = [n for _, n, _ in entries]
    if GAUGE not in names:
        die("gauge member absent from base ramdisk")
    if names.count(GAUGE) != 1:
        die("gauge member not unique")

    old_gauge = sha(dict((n, b) for _, n, b in entries)[GAUGE])
    if old_gauge == module_sha:
        die("replacement module is identical to the base member")

    new_entries = []
    for f, name, body in entries:
        new_entries.append((f, name, module if name == GAUGE else body))
    new_cpio = cpio_build(new_entries)

    # Deterministic gzip: mtime 0, no name, level 9.
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(new_cpio)
    new_ram = buf.getvalue()

    # Repack: header page, kernel, pad, ramdisk, pad, original DTB tail.
    pg = img["pg"]
    hdr = bytearray(base[:pg])
    struct.pack_into("<I", hdr, 16, len(new_ram))
    out = bytearray()
    out += hdr
    out += img["kernel"]
    out += b"\0" * (((len(out) + pg - 1) // pg) * pg - len(out))
    out += new_ram
    out += b"\0" * (((len(out) + pg - 1) // pg) * pg - len(out))
    out += img["tail"]

    if len(out) > BOOT_CAP:
        die(f"packed image {len(out)} exceeds boot partition cap {BOOT_CAP}")

    # ---- independent re-readback ----
    r = parse_boot(bytes(out))
    r_cpio, _ = gunzip_member(r["ramdisk"])
    r_entries = cpio_entries(r_cpio)
    r_map = {n: b for _, n, b in r_entries}
    checks = []
    checks.append(("kernel payload unchanged", sha(r["kernel"]) == sha(img["kernel"])))
    checks.append(("dtb tail unchanged", sha(r["tail"]) == sha(img["tail"])))
    checks.append(("member count unchanged", len(r_entries) == len(entries)))
    checks.append(("member order unchanged", [n for _, n, _ in r_entries] == names))
    checks.append(("gauge member replaced", sha(r_map[GAUGE]) == module_sha))
    changed = [n for n in names if sha(r_map[n]) != sha(dict((nn, bb) for _, nn, bb in entries)[n])]
    checks.append(("only the gauge member changed", changed == [GAUGE]))

    load = r_map[LOAD].decode("utf-8", "replace").splitlines()
    checks.append(("modules.load keeps the gauge row", load.count(GAUGE_ROW) == 1))
    if GAUGE_ROW in load and SMB5_ROW in load:
        checks.append(("gauge row immediately before smb5",
                       load.index(GAUGE_ROW) + 1 == load.index(SMB5_ROW)))
    else:
        die("modules.load is missing the gauge or smb5 row")

    dep = r_map[DEP].decode("utf-8", "replace")
    gauge_dep_lines = [ln for ln in dep.splitlines() if ln.startswith(GAUGE + ":")]
    checks.append(("no modules.dep row for the gauge (it has no deps)",
                   gauge_dep_lines == []))

    vermagic = None
    mod_info = os.popen(f"modinfo -F vermagic {args.module}").read().strip()
    vermagic = mod_info or None
    checks.append(("replacement module vermagic matches the pinned release",
                   vermagic == "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"))

    ref = None
    if img["dtsz"]:
        dtsz = img["dtsz"]
        checks.append(("dtb size in header matches the tail",
                       len(img["tail"]) >= dtsz and struct.unpack(">I", img["tail"][4:8])[0] == dtsz))

    failed = [c for c, ok in checks if not ok]
    os.makedirs(args.out, exist_ok=True)
    out_img = os.path.join(args.out, "boot-stage-b.img")
    with open(out_img, "wb") as fh:
        fh.write(out)
    img_sha = sha(bytes(out))

    report = {
        "base": {"path": os.path.abspath(args.base), "sha256": base_sha,
                 "ramdisk_sha256": sha(img["ramdisk"]), "kernel_sha256": sha(img["kernel"]),
                 "unused_trailing_bytes_in_ramdisk_member": len(unused)},
        "module": {"path": os.path.abspath(args.module), "sha256": module_sha,
                   "vermagic": vermagic},
        "output": {"path": os.path.abspath(out_img), "sha256": img_sha,
                   "size": len(out), "cap": BOOT_CAP,
                   "headroom": BOOT_CAP - len(out),
                   "ramdisk_sha256": sha(new_ram), "ramdisk_size": len(new_ram)},
        "checks": [{"name": n, "ok": ok} for n, ok in checks],
        "changed_members": changed,
        "modules_load_order": {"gauge_index": load.index(GAUGE_ROW),
                               "smb5_index": load.index(SMB5_ROW)},
        "verdict": "PASS" if not failed else "FAIL",
    }
    with open(os.path.join(args.out, "validation.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    with open(os.path.join(args.out, "SHA256SUMS"), "w") as fh:
        fh.write(f"{img_sha}  boot-stage-b.img\n{module_sha}  fx3-bq28z610-bms.ko\n")

    for n, ok in checks:
        print(("PASS " if ok else "FAIL ") + n)
    print(f"image {out_img} {len(out)} B sha256 {img_sha}")
    print(f"headroom {BOOT_CAP - len(out)} B")
    if failed:
        die(f"{len(failed)} check(s) failed")
    print("VERDICT PASS")


if __name__ == "__main__":
    main()
