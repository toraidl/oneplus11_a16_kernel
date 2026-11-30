#!/usr/bin/env python3
"""Strictly validate one 4096-byte expected change in a 64 MiB image pair."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

PAGE_SIZE = 4096
IMAGE_SIZE = 64 * 1024 * 1024
PAGE_OFFSET = 0x03FFF000
PAGE_END = PAGE_OFFSET + PAGE_SIZE
CHUNK = 1024 * 1024
MAGIC = b"FX3UFSU1"
HEADER = struct.Struct("<8sII16s16sQQI")
CRC_OFFSET = HEADER.size - 4


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def validate(pre_path: Path, post_path: Path, page_path: Path,
             descriptor_path: Path) -> dict:
    errors = []
    descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
    pre_size = pre_path.stat().st_size
    post_size = post_path.stat().st_size
    page_size = page_path.stat().st_size
    if descriptor.get("format") != "FX3UFS-SINGLE-PAGE-DIFF-v1":
        errors.append("unsupported or missing descriptor format")
    if descriptor.get("preimage", {}).get("size_bytes") != IMAGE_SIZE:
        errors.append("descriptor preimage size is not 64 MiB")
    if descriptor.get("expected_postimage", {}).get("size_bytes") != IMAGE_SIZE:
        errors.append("descriptor expected postimage size is not 64 MiB")
    if pre_size != IMAGE_SIZE or post_size != IMAGE_SIZE:
        errors.append(f"image size must be exactly {IMAGE_SIZE}: pre={pre_size}, post={post_size}")
    if page_size != PAGE_SIZE:
        errors.append(f"expected page file must be exactly 4096 bytes; got {page_size}")
    write = descriptor.get("write", {})
    if (write.get("absolute_offset_hex") != hex(PAGE_OFFSET)
            or write.get("absolute_end_exclusive_hex") != hex(PAGE_END)
            or write.get("pwrite_calls_authorized") != 1
            or write.get("pwrite_length_bytes") != PAGE_SIZE):
        errors.append("descriptor does not authorize exactly the fixed single-page write")

    result = {
        "valid": False,
        "errors": errors,
        "pre_size_bytes": pre_size,
        "post_size_bytes": post_size,
        "expected_page_size_bytes": page_size,
        "target_offset_hex": hex(PAGE_OFFSET),
        "target_end_exclusive_hex": hex(PAGE_END),
        "changed_bytes_outside_page": 0,
        "changed_bytes_inside_page": 0,
    }
    if errors:
        return result

    pre_hash = file_hash(pre_path)
    post_hash = file_hash(post_path)
    page_hash = file_hash(page_path)
    if pre_hash != descriptor.get("preimage", {}).get("sha256"):
        errors.append("preimage SHA-256 does not match page descriptor")
    if page_hash != descriptor.get("page", {}).get("sha256"):
        errors.append("expected page SHA-256 does not match descriptor")
    if post_hash != descriptor.get("expected_postimage", {}).get("sha256"):
        errors.append("postimage SHA-256 does not match expected full-image hash")

    with pre_path.open("rb") as pre, post_path.open("rb") as post, page_path.open("rb") as page_file:
        expected_page = page_file.read(PAGE_SIZE)
        if len(expected_page) == PAGE_SIZE:
            try:
                magic, version, header_len, nonce, pre_prefix, counter, offset, stored_crc = HEADER.unpack_from(expected_page)
                crc_image = bytearray(expected_page)
                struct.pack_into("<I", crc_image, CRC_OFFSET, 0)
                if magic != MAGIC or version != 1 or header_len != HEADER.size:
                    errors.append("expected page magic/version/header length is invalid")
                if pre_prefix.hex() != pre_hash[:32]:
                    errors.append("page preimage SHA-256 prefix does not match actual preimage")
                if counter == 0 or offset != PAGE_OFFSET:
                    errors.append("page counter or embedded target offset is invalid")
                if zlib.crc32(crc_image) & 0xFFFFFFFF != stored_crc:
                    errors.append("expected page CRC32 is invalid")
                if any(expected_page[HEADER.size:]):
                    errors.append("expected page padding is not all zero")
                nonce_reg = descriptor.get("nonce_registration", {})
                page_meta = descriptor.get("page", {})
                if nonce_reg.get("nonce_hex") != nonce.hex() or nonce_reg.get("monotonic_counter") != counter:
                    errors.append("page nonce/counter do not match descriptor registration")
                if page_meta.get("magic_ascii") != MAGIC.decode("ascii") or page_meta.get("version") != version:
                    errors.append("page metadata does not match its encoded magic/version")
            except (struct.error, ValueError) as exc:
                errors.append(f"expected page header cannot be decoded: {exc}")
        pre.seek(PAGE_OFFSET)
        pre_page = pre.read(PAGE_SIZE)
        post.seek(PAGE_OFFSET)
        post_page = post.read(PAGE_SIZE)
        if len(expected_page) != PAGE_SIZE or len(pre_page) != PAGE_SIZE or len(post_page) != PAGE_SIZE:
            errors.append("target page is missing or truncated")
        elif post_page != expected_page:
            errors.append("post target page does not equal all 4096 expected bytes (torn/wrong write)")
        elif pre_page == post_page:
            errors.append("target page did not change; write is missing")
        else:
            result["changed_bytes_inside_page"] = sum(a != b for a, b in zip(pre_page, post_page))

        outside_changed = 0
        pos = 0
        while pos < IMAGE_SIZE:
            n = min(CHUNK, IMAGE_SIZE - pos)
            pre.seek(pos)
            post.seek(pos)
            a, b = pre.read(n), post.read(n)
            if len(a) != n or len(b) != n:
                errors.append(f"short full-image read at offset {pos:#x}")
                break
            lo = max(pos, PAGE_OFFSET)
            hi = min(pos + n, PAGE_END)
            if lo >= hi:
                outside_changed += sum(x != y for x, y in zip(a, b))
            else:
                before = lo - pos
                after = hi - pos
                outside_changed += sum(x != y for x, y in zip(a[:before], b[:before]))
                outside_changed += sum(x != y for x, y in zip(a[after:], b[after:]))
                result["changed_bytes_inside_page"] = sum(
                    x != y for x, y in zip(a[before:after], b[before:after]))
            pos += n
        result["changed_bytes_outside_page"] = outside_changed
        if outside_changed:
            errors.append(f"{outside_changed} changed byte(s) found outside the authorized page")

    if result["changed_bytes_inside_page"] == 0:
        errors.append("no byte changed within the target page")
    if post_hash != descriptor.get("expected_postimage", {}).get("sha256"):
        # Retained above too; repeated condition does not duplicate the error.
        pass
    result.update({
        "pre_sha256": pre_hash,
        "post_sha256": post_hash,
        "expected_page_sha256": page_hash,
        "errors": errors,
        "valid": not errors,
        "same_boot_claim": "not established by image bytes; operator sidecar must bind captures to one boot",
    })
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pre", type=Path)
    ap.add_argument("post", type=Path)
    ap.add_argument("page", type=Path, help="4096-byte expected page from make_probe_page.py")
    ap.add_argument("descriptor", type=Path, help="expected full-image diff descriptor")
    ap.add_argument("-o", "--report", type=Path)
    args = ap.parse_args(argv)
    try:
        result = validate(args.pre, args.post, args.page, args.descriptor)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {"valid": False, "errors": [str(exc)]}
    serialized = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.report:
        args.report.write_text(serialized, encoding="utf-8")
    print(serialized, end="")
    return 0 if result.get("valid") else 1


if __name__ == "__main__":
    raise SystemExit(main())
