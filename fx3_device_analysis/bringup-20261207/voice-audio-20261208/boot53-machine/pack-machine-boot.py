#!/usr/bin/env python3
"""Repack the Find X3 boot image with a replacement q6_dlkm.ko.

Same approach as pack-stage-b-boot.py: rebuild only the one ramdisk member,
keep the kernel payload and the appended DTB tail byte-identical, fix the
header ramdisk_size, and refuse to emit an image that fails its own readback.

Usage: pack-q6-boot.py --base <boot.img> --module <q6_dlkm.ko> --out <dir>
"""
import argparse, gzip, hashlib, io, json, os, struct, sys, zlib

TARGET = "lib/modules/5.15/machine_dlkm.ko"
BOOT_CAP = 100663296
VERMAGIC = "5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64"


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
    dtsz, = struct.unpack_from("<I", d, 1648)
    koff = pg
    roff = koff + ((ks + pg - 1) // pg) * pg
    toff = roff + ((rs + pg - 1) // pg) * pg
    return dict(raw=d, ks=ks, rs=rs, pg=pg, hv=hv, dtsz=dtsz,
                kernel=d[koff:koff + ks], ramdisk=d[roff:roff + rs], tail=d[toff:])


def gunzip_member(b):
    o = zlib.decompressobj(31)
    out = o.decompress(b)
    if not o.eof:
        die("ramdisk gzip member truncated")
    return out, o.unused_data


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
        out.write(b"\0" * ((4 - (len(hdr) + len(nm)) % 4) % 4))
        out.write(body)
        out.write(b"\0" * ((4 - len(body) % 4) % 4))
    tr = b"TRAILER!!!\0"
    tf = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(tr), 0]
    out.write(b"070701" + b"".join(b"%08X" % x for x in tf))
    out.write(tr)
    out.write(b"\0" * ((4 - (110 + len(tr)) % 4) % 4))
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--module", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    base = open(a.base, "rb").read()
    module = open(a.module, "rb").read()
    img = parse_boot(base)
    cpio_raw, footer = gunzip_member(img["ramdisk"])
    if b"#BOOTCONFIG" not in footer:
        die("base ramdisk has no #BOOTCONFIG footer; refusing to drop it")
    entries = cpio_entries(cpio_raw)
    names = [n for _, n, _ in entries]
    if names.count(TARGET) != 1:
        die("target module member absent or not unique")
    old = dict((n, b) for _, n, b in entries)[TARGET]
    if sha(old) == sha(module):
        die("replacement module identical to base member")

    new_entries = [(f, n, module if n == TARGET else b) for f, n, b in entries]
    new_cpio = cpio_build(new_entries)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(new_cpio)
    new_ram = buf.getvalue() + footer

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
        die(f"packed image {len(out)} exceeds boot cap {BOOT_CAP}")

    r = parse_boot(bytes(out))
    r_cpio, r_footer = gunzip_member(r["ramdisk"])
    r_entries = cpio_entries(r_cpio)
    r_map = {n: b for _, n, b in r_entries}
    orig_map = dict((nn, bb) for _, nn, bb in entries)
    changed = [n for n in names if sha(r_map[n]) != sha(orig_map[n])]
    checks = [
        ("kernel payload unchanged", sha(r["kernel"]) == sha(img["kernel"])),
        ("dtb tail unchanged", sha(r["tail"]) == sha(img["tail"])),
        ("bootconfig footer unchanged", r_footer == footer and b"#BOOTCONFIG" in r_footer),
        ("member count unchanged", len(r_entries) == len(entries)),
        ("member order unchanged", [n for _, n, _ in r_entries] == names),
        ("only q6_dlkm.ko changed", changed == [TARGET]),
        ("replacement module in image", sha(r_map[TARGET]) == sha(module)),
        ("DMIC route rewire compiled", b"reverse_supply_rewire" in module),
    ]
    vm = os.popen(f"modinfo -F vermagic {a.module}").read().strip()
    checks.append(("vermagic matches", vm == VERMAGIC))
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    if not all(ok for _, ok in checks):
        die("validation failed")

    outp = os.path.join(a.out, "boot-dmic-fix.img")
    open(outp, "wb").write(bytes(out))
    dig = sha(bytes(out))
    assert sha(open(outp, "rb").read()) == dig
    rep = {"pass": True, "base": a.base, "base_sha256": sha(base),
           "image": outp, "image_sha256": dig, "image_bytes": len(out),
           "module_sha256": sha(module), "footer_bytes": len(r_footer),
           "footer_sha256": sha(r_footer), "changed": changed}
    open(os.path.join(a.out, "validation.json"), "w").write(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
