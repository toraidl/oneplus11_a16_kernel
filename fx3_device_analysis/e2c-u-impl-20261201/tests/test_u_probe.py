#!/usr/bin/env python3
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
from u_probe import (  # noqa: E402
    SIZE, OFFSET, PAGE, FakeBlock, Faults, GPTEvidence, StopError,
    FRAME_DATA, FRAME_END, decode_frame, encode_frame, identify,
    iter_stream, one_shot_write, receive_stream, stream_bytes, verify_same_identity,
)

BOOT = "b17b1234-0000-4000-8000-123456789abc"
STREAM_ID = bytes.fromhex("00112233445566778899aabbccddeeff")


def make_sysfs(root: Path, *, names=("oplusreserve5",), sizes=None,
               starts=None, parents=None):
    """Create a minimal realistic /sys/class/block symlink hierarchy."""
    devices = root / "sys/devices/platform/ufs/block"
    cls = root / "sys/class/block"
    cls.mkdir(parents=True)
    nodes = {}
    parent_names = parents or ["sda"] * len(names)
    sizes = sizes or [131072] * len(names)
    starts = starts or [4096] * len(names)
    for index, partname in enumerate(names):
        parent_name = parent_names[index]
        pdir = devices / parent_name
        cdir = pdir / f"{parent_name}{index + 1}"
        (pdir / "queue").mkdir(parents=True, exist_ok=True)
        cdir.mkdir(parents=True, exist_ok=True)
        (pdir / "uevent").write_text(f"DEVTYPE=disk\nDEVNAME={parent_name}\n", encoding="ascii")
        (pdir / "dev").write_text(f"259:{index * 20}\n", encoding="ascii")
        (pdir / "size").write_text("860160\n", encoding="ascii")
        (pdir / "diskseq").write_text(f"{100 + index}\n", encoding="ascii")
        (pdir / "queue/logical_block_size").write_text("4096\n", encoding="ascii")
        (cdir / "dev").write_text(f"259:{index * 20 + 1}\n", encoding="ascii")
        (cdir / "partition").write_text(f"{index + 1}\n", encoding="ascii")
        (cdir / "start").write_text(f"{starts[index]}\n", encoding="ascii")
        (cdir / "size").write_text(f"{sizes[index]}\n", encoding="ascii")
        (cdir / "uevent").write_text(
            f"MAJOR=259\nMINOR={index * 20 + 1}\nDEVNAME={parent_name}{index + 1}\n"
            f"DEVTYPE=partition\nPARTN={index + 1}\nPARTNAME={partname}\n",
            encoding="ascii")
        (cls / parent_name).symlink_to(pdir)
        (cls / f"{parent_name}{index + 1}").symlink_to(cdir)
        if partname in ("oplusreserve5", "opporeserve5"):
            nodes[f"{parent_name}{index + 1}"] = (259, index * 20 + 1)
    return root / "sys", nodes


def identity_for(tmp: Path):
    sysroot, nodes = make_sysfs(tmp)
    return identify(sysroot, BOOT, nodes, gpt_for(sysroot))


def gpt_for(sysroot: Path, part="sda1", **changes):
    parent = str((sysroot / "class/block" / part).resolve(strict=True).parent)
    values = dict(primary_crc_ok=True, backup_crc_ok=True, entry_copies_match=True,
                  name_utf16="oplusreserve5",
                  disk_guid="a7f4e7a1-74a7-4aa1-966f-102030405060",
                  partition_type_guid="193d1ea4-b3ca-11e4-b075-10604b889dcf",
                  partition_guid="b7f4e7a1-74a7-4aa1-966f-102030405061",
                  start_lba=512, size_lba=16384, parent_path=parent)
    values.update(changes)
    return GPTEvidence(**values)


def image():
    return bytes([0xA5]) * SIZE


def expected_page(pre: bytes):
    page = bytearray(PAGE)
    page[:8] = b"FX3UFSU1"
    page[8:16] = hashlib.sha256(pre).digest()[:8]
    page[16:24] = b"U-IMPL-1"
    return bytes(page)


class IdentityTests(unittest.TestCase):
    def test_unique_match_and_bound_fields(self):
        with tempfile.TemporaryDirectory() as td:
            sysroot, nodes = make_sysfs(Path(td))
            got = identify(sysroot, BOOT, nodes, gpt_for(sysroot))
            self.assertEqual(got.partname, "oplusreserve5")
            self.assertEqual(got.size_512 * 512, SIZE)
            self.assertEqual(got.start_512, 4096)
            self.assertEqual(got.parent_dev, (259, 0))
            self.assertEqual(got.child_dev, (259, 1))
            self.assertEqual(got.logical_block_size, 4096)
            self.assertEqual(got.boot_id, BOOT)
            self.assertTrue(got.parent_path.endswith("/sda"))

    def test_oppo_kernel_partname_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            sysroot, nodes = make_sysfs(Path(td), names=("opporeserve5",))
            got = identify(sysroot, BOOT, nodes,
                           gpt_for(sysroot, name_utf16="opporeserve5"))
            self.assertEqual(got.partname, "opporeserve5")
            self.assertEqual(got.size_512 * 512, SIZE)

    def test_oppo_gpt_name_alias_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            sysroot, nodes = make_sysfs(Path(td))
            got = identify(sysroot, BOOT, nodes,
                           gpt_for(sysroot, name_utf16="opporeserve5"))
            self.assertEqual(got.partname, "oplusreserve5")
            self.assertEqual(got.size_512 * 512, SIZE)

    def test_zero_match_and_wrong_partname(self):
        for name in ((), ("reserve5",)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as td:
                sysroot, nodes = make_sysfs(Path(td), names=name)
                with self.assertRaises(StopError):
                    identify(sysroot, BOOT, nodes)

    def test_two_matches_abort(self):
        with tempfile.TemporaryDirectory() as td:
            sysroot, nodes = make_sysfs(Path(td), names=("oplusreserve5", "oplusreserve5"),
                                        parents=("sda", "sdb"))
            with self.assertRaises(StopError):
                identify(sysroot, BOOT, nodes)

    def test_gpt_missing_or_bad_crc_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            sysroot, nodes = make_sysfs(Path(td))
            with self.assertRaises(StopError):
                identify(sysroot, BOOT, nodes)
            with self.assertRaises(StopError):
                identify(sysroot, BOOT, nodes, gpt_for(sysroot, primary_crc_ok=False))
            with self.assertRaises(StopError):
                identify(sysroot, BOOT, nodes, gpt_for(sysroot, entry_copies_match=False))
            with self.assertRaises(StopError):
                identify(sysroot, BOOT, nodes, gpt_for(sysroot, name_utf16="reserve5"))

    def test_wrong_sizes_16_32_and_exact_64_mib(self):
        for sectors, should_pass in ((32768, False), (65536, False), (131072, True)):
            with self.subTest(sectors=sectors), tempfile.TemporaryDirectory() as td:
                sysroot, nodes = make_sysfs(Path(td), sizes=(sectors,))
                if should_pass:
                    self.assertEqual(identify(sysroot, BOOT, nodes, gpt_for(sysroot)).size_512, 131072)
                else:
                    with self.assertRaises(StopError):
                        identify(sysroot, BOOT, nodes)

    def test_child_node_major_minor_mismatch_aborts(self):
        with tempfile.TemporaryDirectory() as td:
            sysroot, nodes = make_sysfs(Path(td))
            nodes["sda1"] = (8, 17)
            with self.assertRaises(StopError):
                identify(sysroot, BOOT, nodes, gpt_for(sysroot))

    def test_wrong_start_or_parent_change_aborts(self):
        with tempfile.TemporaryDirectory() as td:
            before = identity_for(Path(td) / "a")
            sysroot, nodes = make_sysfs(Path(td) / "b", starts=(8192,))
            after = identify(sysroot, BOOT, nodes, gpt_for(sysroot, start_lba=1024))
            with self.assertRaises(StopError):
                verify_same_identity(before, after, BOOT)
            sysroot, nodes = make_sysfs(Path(td) / "c", parents=("sdb",))
            after_parent = identify(sysroot, BOOT, nodes, gpt_for(sysroot, "sdb1"))
            with self.assertRaises(StopError):
                verify_same_identity(before, after_parent, BOOT)

    def test_boot_id_change_aborts(self):
        with tempfile.TemporaryDirectory() as td:
            before = identity_for(Path(td) / "a")
            after = before.__class__(**{**before.__dict__, "boot_id": "changed-boot"})
            with self.assertRaises(StopError):
                verify_same_identity(before, after, "changed-boot")


class TransportTests(unittest.TestCase):
    def test_exact_stream_length_offset_eof_and_hash(self):
        payload = bytes((i * 31) & 0xFF for i in range(9000))
        frames = stream_bytes(payload, STREAM_ID)
        self.assertEqual(receive_stream(frames, len(payload), hashlib.sha256(payload).hexdigest()), payload)

    def test_expected_page_host_to_device_upload_round_trip(self):
        page = bytes((i * 13) & 0xFF for i in range(PAGE))
        got = receive_stream(stream_bytes(page, STREAM_ID, "host-to-device"), PAGE,
                             hashlib.sha256(page).hexdigest())
        self.assertEqual(got, page)

    def test_full_64mib_export_round_trip_is_bounded_and_exact(self):
        payload = bytes([0x3C]) * SIZE
        got = receive_stream(iter_stream(payload, STREAM_ID), SIZE,
                             hashlib.sha256(payload).hexdigest())
        self.assertEqual(len(got), SIZE)
        self.assertEqual(got, payload)

    def test_transport_rejects_bad_checksum_missing_eof_and_gap(self):
        payload = b"abcdef" * 1000
        frames = stream_bytes(payload, STREAM_ID)
        corrupted = list(frames)
        corrupted[1] = corrupted[1][:-1] + bytes([corrupted[1][-1] ^ 1])
        with self.assertRaises(StopError):
            receive_stream(corrupted, len(payload), hashlib.sha256(payload).hexdigest())
        with self.assertRaises(StopError):
            receive_stream(frames[:-1], len(payload), hashlib.sha256(payload).hexdigest())
        kind, stream, off, total, data = decode_frame(frames[1])
        self.assertEqual(kind, FRAME_DATA)
        gap = list(frames)
        gap[1] = encode_frame(FRAME_DATA, stream, off + 1, total, data)
        with self.assertRaises(StopError):
            receive_stream(gap, len(payload), hashlib.sha256(payload).hexdigest())


class WriterTests(unittest.TestCase):
    def setUp(self):
        self.pre = image()
        self.pre_sha = hashlib.sha256(self.pre).hexdigest()
        self.page = expected_page(self.pre)
        self.page_sha = hashlib.sha256(self.page).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            self.identity = identity_for(Path(td))

    def run_write(self, faults=None, **kwargs):
        block = FakeBlock(self.pre, faults)
        result = one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                                self.identity, self.identity, BOOT, **kwargs)
        return block, result

    def test_correct_case_is_one_page_and_exactly_one_write(self):
        block, result = self.run_write()
        self.assertEqual(result["result"], "PASS")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 1)
        self.assertEqual(block.write_fd_closes, 1)
        self.assertEqual(block.readonly_reopens, 1)
        self.assertEqual(block.readonly_fd_closes, 1)
        self.assertEqual(bytes(block.data[:OFFSET]), self.pre[:OFFSET])
        self.assertEqual(bytes(block.data[OFFSET:OFFSET + PAGE]), self.page)
        self.assertEqual(bytes(block.data[OFFSET + PAGE:]), self.pre[OFFSET + PAGE:])
        self.assertEqual(result["changed_min"], OFFSET)
        self.assertEqual(result["changed_max_exclusive"], OFFSET + PAGE)
        self.assertEqual(result["changed_bytes"], PAGE)

    def test_preimage_mismatch_is_zero_write(self):
        block = FakeBlock(self.pre)
        block.data[0] ^= 1
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, BOOT)
        self.assertEqual(block.pwrite_calls, [])
        self.assertTrue(block.stop_latched)

    def test_boot_id_change_is_zero_write(self):
        block = FakeBlock(self.pre)
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, "different-boot")
        self.assertEqual(block.pwrite_calls, [])
        self.assertTrue(block.stop_latched)

    def test_short_write_is_single_call_and_stop(self):
        block = FakeBlock(self.pre, Faults(pwrite_result=PAGE - 1))
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, BOOT)
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 0)
        self.assertEqual(block.write_fd_closes, 1)
        self.assertTrue(block.stop_latched)

    def test_eio_is_single_attempt_and_stop(self):
        block = FakeBlock(self.pre, Faults(pwrite_result="EIO"))
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, BOOT)
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 0)
        self.assertEqual(block.write_fd_closes, 1)
        self.assertTrue(block.stop_latched)

    def test_fsync_error_latches_stop_without_retry(self):
        block = FakeBlock(self.pre, Faults(fsync_error=True))
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, BOOT)
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 1)
        self.assertEqual(block.write_fd_closes, 1)
        self.assertTrue(block.stop_latched)

    def test_torn_readback_latches_stop(self):
        def tear(page):
            changed = bytearray(page)
            changed[-1] ^= 0x80
            return bytes(changed)
        block = FakeBlock(self.pre, Faults(readback_transform=tear))
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, BOOT)
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.write_fd_closes, 1)
        self.assertEqual(block.readonly_fd_closes, 1)
        self.assertTrue(block.stop_latched)

    def test_close_or_readback_io_error_latches_stop(self):
        for faults in (Faults(close_write_error=True), Faults(readback_error=True),
                       Faults(close_readonly_error=True)):
            with self.subTest(faults=faults):
                block = FakeBlock(self.pre, faults)
                with self.assertRaises(StopError):
                    one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                                   self.identity, self.identity, BOOT)
                self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
                self.assertTrue(block.stop_latched)

    def test_no_write_case_fails_closed(self):
        block = FakeBlock(self.pre)
        with self.assertRaises(StopError):
            one_shot_write(block, self.page, self.page_sha, self.pre_sha,
                           self.identity, self.identity, BOOT, do_write=False)
        self.assertEqual(block.pwrite_calls, [])
        self.assertEqual(bytes(block.data), self.pre)
        self.assertTrue(block.stop_latched)


if __name__ == "__main__":
    unittest.main(verbosity=2)
