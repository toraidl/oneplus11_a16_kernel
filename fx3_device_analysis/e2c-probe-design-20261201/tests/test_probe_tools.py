#!/usr/bin/env python3
"""Fake-disk regression tests; no device access or destructive operations."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import make_probe_page as maker  # noqa: E402
import validate_same_boot as validator  # noqa: E402


class FakeDiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="e2c-fake-disk-")
        self.root = Path(self.tmp.name)
        self.pre = self.root / "pre.img"
        self.post = self.root / "post.img"
        self.page_file = self.root / "page.bin"
        self.descriptor_file = self.root / "descriptor.json"
        with self.pre.open("wb") as f:
            f.truncate(maker.IMAGE_SIZE)
        # Sentinels bracket the target, the E4f header/tail, and an unrelated region.
        with self.pre.open("r+b") as f:
            f.seek(maker.PAGE_OFFSET)
            f.write(b"\xa5" * maker.PAGE_SIZE)
            # The target page is the last page, so there is no in-image byte
            # after PAGE_END to use as a sentinel; bracket it on the left only.
            for off, value in ((0x1000, b"BOOT-SENTINEL"),
                               (maker.PAGE_OFFSET - 1, b"L"),
                               (62 * 1024 * 1024, b"E4F-HEADER-SENTINEL"),
                               (maker.IMAGE_SIZE - 1, b"Z")):
                f.seek(off)
                f.write(value)
        self.nonce_hex = "0123456789abcdef0123456789abcdef"
        self.pre_sha = maker.sha256_file(self.pre)
        self.page = maker.build_page(self.nonce_hex, 7, self.pre_sha)
        self.page_file.write_bytes(self.page)
        self.descriptor_file.write_text(json.dumps({
            "format": "FX3UFS-SINGLE-PAGE-DIFF-v1",
            "preimage": {"size_bytes": maker.IMAGE_SIZE, "sha256": self.pre_sha},
            "nonce_registration": {"nonce_hex": self.nonce_hex,
                                  "monotonic_counter": 7},
            "page": {"sha256": hashlib.sha256(self.page).hexdigest(),
                     "magic_ascii": maker.MAGIC.decode("ascii"),
                     "version": maker.VERSION},
            "write": {
                "absolute_offset_hex": hex(maker.PAGE_OFFSET),
                "absolute_end_exclusive_hex": hex(maker.PAGE_END),
                "pwrite_calls_authorized": 1,
                "pwrite_length_bytes": maker.PAGE_SIZE,
            },
            "expected_postimage": {"size_bytes": maker.IMAGE_SIZE,
                                    "sha256": maker.expected_post_sha256(self.pre, self.page)},
        }), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write_fake(self, mode="correct"):
        shutil.copyfile(self.pre, self.post)
        with self.post.open("r+b") as f:
            if mode == "correct":
                f.seek(maker.PAGE_OFFSET)
                f.write(self.page)  # one exact fake pwrite(4096)
            elif mode == "wrong_offset":
                f.seek(maker.PAGE_OFFSET - maker.PAGE_SIZE)
                f.write(self.page)
            elif mode == "wrong_size":
                f.seek(maker.PAGE_OFFSET)
                f.write(self.page + b"X")
            elif mode == "other_page":
                f.seek(0x2000)
                f.write(b"OTHER-PAGE")
            elif mode == "short_write":
                f.seek(maker.PAGE_OFFSET)
                f.write(self.page[:maker.PAGE_SIZE // 2])
            elif mode == "eio":
                pass  # injected EIO: the fake device accepts no bytes
            elif mode == "torn_write":
                f.seek(maker.PAGE_OFFSET)
                f.write(self.page[:1379])
            elif mode == "no_write":
                pass
            else:
                raise AssertionError(mode)
        return validator.validate(self.pre, self.post, self.page_file, self.descriptor_file)

    def test_page_format_crc_padding_and_reserved_fields(self):
        import struct
        import zlib
        magic, version, hdr_size, nonce, prefix, counter, offset, crc = maker.HEADER.unpack_from(self.page)
        self.assertEqual(magic, b"FX3UFSU1")
        self.assertEqual(version, 1)
        self.assertEqual(hdr_size, maker.HEADER.size)
        self.assertEqual(nonce.hex(), self.nonce_hex)
        self.assertEqual(prefix.hex(), self.pre_sha[:32])
        self.assertEqual(counter, 7)
        self.assertEqual(offset, maker.PAGE_OFFSET)
        copy = bytearray(self.page)
        struct.pack_into("<I", copy, maker.CRC_OFFSET, 0)
        self.assertEqual(zlib.crc32(copy) & 0xFFFFFFFF, crc)
        self.assertFalse(any(self.page[maker.HEADER.size:]))

    def test_correct_single_page_write_passes(self):
        result = self.write_fake("correct")
        self.assertTrue(result["valid"], result)
        self.assertEqual(result["changed_bytes_outside_page"], 0)
        self.assertGreater(result["changed_bytes_inside_page"], 0)

    def test_wrong_offset_fails(self):
        self.assertFalse(self.write_fake("wrong_offset")["valid"])

    def test_wrong_size_fails(self):
        # The extra byte is outside the fixed target page and must be rejected.
        self.assertFalse(self.write_fake("wrong_size")["valid"])

    def test_other_page_change_fails(self):
        self.assertFalse(self.write_fake("other_page")["valid"])

    def test_short_write_fails(self):
        self.assertFalse(self.write_fake("short_write")["valid"])

    def test_eio_fails(self):
        self.assertFalse(self.write_fake("eio")["valid"])

    def test_torn_write_fails(self):
        self.assertFalse(self.write_fake("torn_write")["valid"])

    def test_no_write_fails(self):
        self.assertFalse(self.write_fake("no_write")["valid"])

    def test_wrong_image_size_fails(self):
        shutil.copyfile(self.pre, self.post)
        self.post.write_bytes(self.post.read_bytes()[:-1])
        result = validator.validate(self.pre, self.post, self.page_file, self.descriptor_file)
        self.assertFalse(result["valid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
