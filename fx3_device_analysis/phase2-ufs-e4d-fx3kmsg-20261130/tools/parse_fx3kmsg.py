#!/usr/bin/env python3
"""Parse a 4 MiB reader-only 0xB0000000 capture for fx3kmsg dumps.

Usage: parse_fx3kmsg.py <capture.bin> [outdir]
Searches all 16-byte-aligned offsets for the FX3KMSG1 magic and prints/keeps
the declared payload.  Never modifies the input.
"""
import struct
import sys
from pathlib import Path

MAGIC = b"FX3KMSG1"
MAX = 2 * 1024 * 1024


def main():
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.parent
    out.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    hits = []
    start = 0
    while True:
        i = data.find(MAGIC, start)
        if i < 0:
            break
        if i + 16 <= len(data):
            length = struct.unpack_from("<I", data, i + 8)[0]
            length = min(length, MAX, len(data) - i - 16)
            payload = data[i + 16:i + 16 + length]
            hits.append((i, length, payload))
        start = i + 1
    summary = [f"capture={src}", f"bytes={len(data)}", f"hits={len(hits)}"]
    for n, (off, length, payload) in enumerate(hits):
        (out / f"fx3kmsg-{n}.bin").write_bytes(payload)
        text = payload.decode("utf8", "replace")
        (out / f"fx3kmsg-{n}.txt").write_text(text)
        summary.append(f"hit{n} offset=0x{off:x} len={length}")
        for needle in ("Linux version 5.15", "Kernel panic", "init: ",
                       "qcom-scm", "ufs_qcom", "FX3UFS", "Loading module"):
            if needle in text:
                summary.append(f"  contains {needle!r}")
    (out / "fx3kmsg-summary.txt").write_text("\n".join(summary) + "\n")
    print("\n".join(summary))
    return 0 if hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
