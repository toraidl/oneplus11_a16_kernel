#!/usr/bin/env python3
"""Build a tiny QEMU-virt initramfs containing the exact wrapper and fixtures."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

def align4(n):
    return (n + 3) & ~3

def entry(name, mode, data=b"", ino=1, nlink=1, uid=0, gid=0,
          rdevmajor=0, rdevminor=0):
    nb = name.encode() + b"\0"
    f = [ino, mode, uid, gid, nlink, 0, len(data), 0, 0, 0, 0,
         len(nb), 0]
    # newc fields 7 and 8 are device major/minor; 9 and 10 are rdev.
    f[7] = 0
    f[8] = 0
    f[9] = rdevmajor
    f[10] = rdevminor
    out = bytearray(b"070701" + b"".join(f"{v & 0xffffffff:08x}".encode() for v in f))
    out.extend(nb)
    out.extend(b"\0" * (align4(len(out)) - len(out)))
    out.extend(data)
    out.extend(b"\0" * (align4(len(out)) - len(out)))
    return bytes(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wrapper", required=True, type=Path)
    ap.add_argument("--fake-stock", required=True, type=Path)
    ap.add_argument("--boot-init", required=True, type=Path)
    ap.add_argument("--fd-mode", choices=("open", "closed", "partial"), required=True)
    ap.add_argument("--kmsg", choices=("regular", "absent", "unopenable"), required=True)
    ap.add_argument("--null", choices=("real", "unopenable"), default="real")
    ap.add_argument("--ack-mode", choices=("none", "delay", "drop", "hold-fcntl", "eintr", "dup3", "clock-hold"), default="none")
    ap.add_argument("--output", required=True, type=Path)
    a = ap.parse_args()

    files = [
        ("init", 0o100755, a.boot_init.read_bytes(), 1, 1, 0, 0),
        ("init.wrapper", 0o100755, a.wrapper.read_bytes(), 2, 1, 0, 0),
        ("init.stock", 0o100755, a.fake_stock.read_bytes(), 3, 1, 0, 0),
        ("dev", 0o040755, b"", 4, 2, 0, 0),
        ("proc", 0o040755, b"", 5, 2, 0, 0),
        ("gate", 0o040755, b"", 6, 2, 0, 0),
        ("gate/fd-mode", 0o100644, a.fd_mode.encode() + b"\n", 7, 1, 0, 0),
        ("gate/start-ns", 0o100644, b"", 8, 1, 0, 0),
        ("gate/ack-mode", 0o100644,
         {"dup3": "u"}.get(a.ack_mode, a.ack_mode).encode() + b"\n", 12, 1, 0, 0),
        ("dev/console", 0o100644, b"", 9, 1, 0, 0),
        ("dev/null", 0o020666, b"", 10, 1, 1, 3),
        ("dev/ttyAMA0", 0o020600, b"", 11, 1, 204, 64),
    ]
    archive = bytearray()
    for ino, (name, mode, data, nlink, _unused, rdevmajor, rdevminor) in enumerate(files, 1):
        if name == "dev/null" and a.null == "unopenable":
            continue
        archive.extend(entry(name, mode, data, ino=ino, nlink=nlink,
                             rdevmajor=rdevmajor, rdevminor=rdevminor))
    if a.null == "unopenable":
        archive.extend(entry("dev/null", 0o120777, b"/no-such-null", ino=20))
    if a.kmsg == "regular":
        archive.extend(entry("dev/kmsg", 0o100666, b"", ino=13))
    elif a.kmsg == "unopenable":
        archive.extend(entry("dev/kmsg", 0o120777, b"/no-such-kmsg", ino=13))
    archive.extend(entry("TRAILER!!!", 0, b"", ino=len(files) + 13))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    packed = gzip.compress(bytes(archive), compresslevel=9, mtime=0)
    a.output.write_bytes(packed)
    summary = {
        "output": str(a.output), "fd_mode": a.fd_mode, "kmsg": a.kmsg, "ack_mode": a.ack_mode,
        "cpio_bytes": len(archive), "gzip_bytes": len(packed),
        "wrapper_sha256": hashlib.sha256(a.wrapper.read_bytes()).hexdigest(),
        "fake_stock_sha256": hashlib.sha256(a.fake_stock.read_bytes()).hexdigest(),
        "boot_init_sha256": hashlib.sha256(a.boot_init.read_bytes()).hexdigest(),
        "dev_null": "character device 1:3" if a.null == "real" else "dangling symlink",
        "dev_kmsg": {"regular": "regular file", "absent": "omitted; wrapper mknodat will create a guest device node", "unopenable": "dangling symlink"}[a.kmsg],
        "dev_console": "regular file",
        "host_block_devices_passed": False,
    }
    Path(str(a.output) + ".json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
