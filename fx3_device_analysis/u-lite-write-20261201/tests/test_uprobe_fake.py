from __future__ import annotations

from dataclasses import replace
import hashlib
from pathlib import Path
import sys
import unittest

TASK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TASK / "host"))
from u_probe_fake import (  # noqa: E402
    PAGE, OFFSET, PREIMAGE_SHA, FakeBlock, Identity, Faults,
    page_prefix_matches, preimage_binding_ok,
)


OLD = (TASK / "candidate/old_page.bin").read_bytes()
NEW = (TASK / "candidate/new_page.bin").read_bytes()


class UprobeFakeTests(unittest.TestCase):
    def test_correct_case_one_write_one_reboot(self):
        block = FakeBlock(OLD)
        result = block.run(Identity(), OLD, NEW)
        self.assertEqual(result, "UPROBE_OK")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 1)
        self.assertEqual(block.ro_reopens, 1)
        self.assertEqual(block.reboot_calls, 1)
        self.assertEqual(bytes(block.page), NEW)

    def test_identity_mismatches_are_zero_write(self):
        bad = (
            replace(Identity(), partname="other"),
            replace(Identity(), partn=16),
            replace(Identity(), start=586247),
            replace(Identity(), size=131071),
            replace(Identity(), child_dev=(259, 31)),
            replace(Identity(), node_rdev=(259, 31)),
            replace(Identity(), parent_dev=(8, 81)),
            replace(Identity(), parent_name="sde"),
        )
        for identity in bad:
            with self.subTest(identity=identity):
                block = FakeBlock(OLD)
                self.assertTrue(block.run(identity, OLD, NEW).startswith("UPROBE_FAIL"))
                self.assertEqual(block.pwrite_calls, [])
                self.assertEqual(block.reboot_calls, 1)

    def test_alternate_oplusreserve5_alias_is_accepted(self):
        block = FakeBlock(OLD)
        result = block.run(replace(Identity(), partname="oplusreserve5"), OLD, NEW)
        self.assertEqual(result, "UPROBE_OK")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])

    def test_stale_old_page_aborts_before_write(self):
        block = FakeBlock(bytes([OLD[0] ^ 1]) + OLD[1:])
        self.assertEqual(block.run(Identity(), OLD, NEW),
                         "UPROBE_FAIL reason=UPROBE_STALE")
        self.assertEqual(block.pwrite_calls, [])
        self.assertEqual(block.reboot_calls, 1)

    def test_preimage_binding_mismatch_fails_before_write(self):
        block = FakeBlock(OLD)
        wrong = "00" * 32
        self.assertFalse(preimage_binding_ok(PREIMAGE_SHA, wrong))
        self.assertFalse(page_prefix_matches(NEW, wrong))
        self.assertEqual(block.run(Identity(), OLD, NEW, PREIMAGE_SHA, wrong),
                         "UPROBE_FAIL reason=preimage_mismatch")
        self.assertEqual(block.pwrite_calls, [])

    def test_short_write_is_single_attempt(self):
        block = FakeBlock(OLD, Faults(pwrite_result=PAGE - 1))
        self.assertEqual(block.run(Identity(), OLD, NEW), "UPROBE_FAIL reason=pwrite")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 0)
        self.assertEqual(block.reboot_calls, 1)

    def test_eio_is_single_attempt(self):
        block = FakeBlock(OLD, Faults(pwrite_result="EIO"))
        self.assertEqual(block.run(Identity(), OLD, NEW), "UPROBE_FAIL reason=pwrite")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 0)

    def test_fsync_failure_does_not_retry(self):
        block = FakeBlock(OLD, Faults(fsync_error=True))
        self.assertEqual(block.run(Identity(), OLD, NEW), "UPROBE_FAIL reason=fsync")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 1)
        self.assertEqual(block.ro_reopens, 0)

    def test_readback_mismatch_does_not_retry(self):
        wrong = bytes([NEW[0] ^ 1]) + NEW[1:]
        block = FakeBlock(OLD, Faults(readback=wrong))
        self.assertEqual(block.run(Identity(), OLD, NEW),
                         "UPROBE_FAIL reason=readback_mismatch")
        self.assertEqual(block.pwrite_calls, [(OFFSET, PAGE)])
        self.assertEqual(block.fsync_calls, 1)
        self.assertEqual(block.ro_reopens, 1)

    def test_static_code_has_one_pwrite_and_direct_response_then_reboot(self):
        source = (TASK / "candidate/init_kexecfull.c").read_text()
        block = source.split("/* U-lite one-page probe.", 1)[1].split(
            "static int adb_dev_exec", 1)[0]
        self.assertEqual(block.count("sc4(UPROBE_SYS_pwrite64,"), 1)
        self.assertIn("UPROBE_PAGE_SIZE, UPROBE_OFFSET", block)
        self.assertIn("LINUX_REBOOT_CMD_RESTART", source)
        adb_run = source.split("static void adb_run(", 1)[1].split(
            "static void adb_interactive_input", 1)[0]
        self.assertLess(adb_run.index("adb_send(c, ADB_WRTE"),
                        adb_run.index("phase2_direct_reboot();"))
        self.assertIn('adb_tok_is(cmd, clen, "phase2-reboot")', source)
        self.assertIn('adb_tok_is(cmd, clen, "uprobe")', source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
