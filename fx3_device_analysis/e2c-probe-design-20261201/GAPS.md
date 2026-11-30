# Gaps before PLAN rung U

- **[PROVEN] Image gap:** E2c image `48ea0ccb…d5be156f` implements read-only UFS header probes and a command-only ADB. No write-page staging, block `pwrite`, `fsync`, or post-write block readback exists.
- **[PROVEN] Capture gap:** Current custom ADB `cat` caps output at 3,000 bytes and has no `sync`/push service. It cannot deliver a full 64 MiB same-boot pre/post image or stage a 4,096-byte page. A verified streaming extension is required.
- **[UNKNOWN] Identity gap:** E2c raw FFS proves the kernel enumerated an approximately 420 MiB `sdf` with `sdf1..sdf18`; it does not show `PARTNAME`, start sector, exact partition size, parent `DISKSEQ`, or sysfs path. E1's separate report says 8 MB unpartitioned `sdf`. The device must be reidentified in the future boot using the full live tuple.
- **[PROVEN] Tail ownership gap:** Probe offset `0x03fff000` is E4f data block index 510. Existing E4f format uses all 511 blocks. A combined logger must reserve that page and update its header count, writer and parser before reuse.
- **[UNKNOWN] Concurrent writer gap:** This design requires same-boot full pre/post equality outside the page. No current evidence proves that every possible writer to reserve5 is quiescent during a future UFS probe.
- **[UNKNOWN] Return-across-boot gap:** Stock return may write its own reserve5 header/slot. Page survival after the return and a strict one-page diff across a reboot are separate claims; no-writer ownership would be needed to assert the latter.
- **[PROVEN] Authorization gap:** Current PLAN says STOP. This offline design does not remove STOP or authorize a candidate hash, device boot, or write.
- **[PROVEN] Evidence gap:** The requested E2c `summary.json` was not present in the referenced run directory. Raw capture and individual runner/validation records are hashed in `manifest.json` instead.
- **[UNKNOWN] Runtime gap:** The future streaming/state-machine delta has not been built, run in a fake transport harness, or tested on a device. No UFS write or persistence behavior is established by this delivery.

## Host test status (2026-12-01)

- **[PROVEN]** `tests/test_probe_tools.py` now runs 10/10 on the host.
  The first run exposed a fixture bug, not a validator bug: the "correct"
  case wrote a sentinel at `PAGE_END == IMAGE_SIZE`, extending the fake
  image to 67,108,865 B and making the validator correctly reject it.
  The out-of-image sentinel was removed; the page is the last page, so
  only a left-side sentinel is possible.
- **[PROVEN]** All negative cases still fail as intended: wrong offset,
  wrong size, other-page change, short write, EIO, torn write and no
  write.
- **[ASSUMED]** Passing fake-disk tests proves host tool behavior only.
  The device writer/streaming path, identity tuple, same-boot capture and
  persistence across a stock return remain unbuilt and unverified.
