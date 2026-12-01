#!/usr/bin/env python3
"""Build the exact 4096-byte UFS probe page and its expected-image descriptor."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
import zlib
from pathlib import Path

PAGE_SIZE = 4096
IMAGE_SIZE = 64 * 1024 * 1024
PAGE_OFFSET = 0x03FFF000
PAGE_END = PAGE_OFFSET + PAGE_SIZE
MAGIC = b"FX3UFSU1"
VERSION = 1
# magic, version, header_size, nonce[16], sha256_prefix[16], counter, offset, crc32
HEADER = struct.Struct("<8sII16s16sQQI")
CRC_OFFSET = HEADER.size - 4


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_post_sha256(preimage: Path, page: bytes) -> str:
    h = hashlib.sha256()
    with preimage.open("rb") as f:
        left = PAGE_OFFSET
        while left:
            chunk = f.read(min(left, 1024 * 1024))
            if not chunk:
                raise ValueError("preimage ended before target page")
            h.update(chunk)
            left -= len(chunk)
        h.update(page)
        f.seek(PAGE_END)
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def build_page(nonce_hex: str, counter: int, preimage_sha256: str) -> bytes:
    if len(nonce_hex) != 32:
        raise ValueError("nonce must be exactly 32 hexadecimal characters (16 bytes)")
    try:
        nonce = bytes.fromhex(nonce_hex)
        pre_hash = bytes.fromhex(preimage_sha256)
    except ValueError as exc:
        raise ValueError(f"invalid hexadecimal input: {exc}") from exc
    if len(pre_hash) != 32:
        raise ValueError("preimage SHA-256 must be 64 hexadecimal characters")
    if not 1 <= counter <= 0xFFFFFFFFFFFFFFFF:
        raise ValueError("counter must be a nonzero unsigned 64-bit integer")
    page = bytearray(PAGE_SIZE)
    HEADER.pack_into(page, 0, MAGIC, VERSION, HEADER.size, nonce,
                     pre_hash[:16], counter, PAGE_OFFSET, 0)
    crc = zlib.crc32(page) & 0xFFFFFFFF
    struct.pack_into("<I", page, CRC_OFFSET, crc)
    return bytes(page)


def load_nonce(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("status") != "pre_registered":
        raise ValueError("nonce registration status must be pre_registered")
    nonce = data.get("nonce_hex", "")
    if len(nonce) != 32:
        raise ValueError("nonce_hex must contain 32 hexadecimal characters")
    bytes.fromhex(nonce)
    counter = data.get("monotonic_counter")
    if not isinstance(counter, int) or isinstance(counter, bool) or counter < 1:
        raise ValueError("monotonic_counter must be a positive integer")
    return data


def write_new(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preimage", required=True, type=Path)
    ap.add_argument("--nonce-file", required=True, type=Path)
    ap.add_argument("--page-out", required=True, type=Path)
    ap.add_argument("--descriptor-out", required=True, type=Path)
    args = ap.parse_args(argv)

    try:
        size = args.preimage.stat().st_size
        if size != IMAGE_SIZE:
            raise ValueError(f"preimage size is {size}; expected exactly {IMAGE_SIZE}")
        nonce = load_nonce(args.nonce_file)
        pre_hash = sha256_file(args.preimage)
        page = build_page(nonce["nonce_hex"], nonce["monotonic_counter"], pre_hash)
        page_hash = hashlib.sha256(page).hexdigest()
        post_hash = expected_post_sha256(args.preimage, page)
        descriptor = {
            "format": "FX3UFS-SINGLE-PAGE-DIFF-v1",
            "claim_status": "host-generated expected bytes; not device evidence",
            "geometry": {"image_size_bytes": IMAGE_SIZE, "page_size_bytes": PAGE_SIZE},
            "write": {
                "absolute_offset_hex": hex(PAGE_OFFSET),
                "absolute_end_exclusive_hex": hex(PAGE_END),
                "pwrite_calls_authorized": 1,
                "pwrite_length_bytes": PAGE_SIZE,
                "fsync_return_required": 0,
                "readback": "close then reopen; compare all 4096 bytes",
            },
            "nonce_registration": {
                "file": str(args.nonce_file),
                "sha256": sha256_file(args.nonce_file),
                "nonce_hex": nonce["nonce_hex"],
                "monotonic_counter": nonce["monotonic_counter"],
            },
            "preimage": {"file": str(args.preimage), "size_bytes": size,
                          "sha256": pre_hash},
            "page": {"file": str(args.page_out), "size_bytes": len(page),
                     "sha256": page_hash, "magic_ascii": MAGIC.decode("ascii"),
                     "version": VERSION, "header_bytes": HEADER.size,
                     "preimage_sha256_prefix_hex": pre_hash[:32],
                     "crc32_le_hex": f"{struct.unpack_from('<I', page, CRC_OFFSET)[0]:08x}",
                     "padding_zero": not any(page[HEADER.size:])},
            "expected_postimage": {"size_bytes": IMAGE_SIZE, "sha256": post_hash},
            "only_permitted_diff_range": {
                "start_hex": hex(PAGE_OFFSET), "end_exclusive_hex": hex(PAGE_END),
                "length_bytes": PAGE_SIZE,
            },
        }
        write_new(args.page_out, page)
        write_new(args.descriptor_out,
                  (json.dumps(descriptor, indent=2, sort_keys=True) + "\n").encode())
        print(json.dumps({"page": str(args.page_out), "page_sha256": page_hash,
                          "descriptor": str(args.descriptor_out),
                          "expected_post_sha256": post_hash}, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"make_probe_page: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
