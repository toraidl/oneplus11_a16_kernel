# Combined same-boot evidence schema, version 1

Every claim follows its raw source. Absent or unreadable data stay UNVERIFIED in both arms even when a host baseline contains the expected value. All JSON and capture files are host-side.

| Record | Shape |
| --- | --- |
| baseline.json | SOURCE_VERIFIED host pins, file paths, image hashes, expected boot indices, live topology contract. Reference only. |
| S/attempt.json, P/attempt.json | Timestamp and arm. S is the combined run anchor. P is a second arm timestamp. Device uptime samples bracket the reads; dmesg keeps the original kernel-relative timestamps. |
| S/receipt.json, P/receipt.json | Arm, serial/slot/boot ID and other bookend identity, ADB transport ID, argv/timeouts/script SHA-256, first outcome, issues, binary hashes and hash inventory of raw files. The S receipt hash is an input to P. |
| capture.out, capture.err | Preserved streams. Wire markers are FX3_GENI_V1 plus tab-delimited VALUE/key/value, BEGIN/key and END/key/exit. Raw command output and diagnostic errors remain between block markers. An empty successful block and an unavailable block are distinct. |
| P/binary-fdt.out and .err | Live FDT bytes plus identity markers at both boundaries. Magic and totalsize checked. Its actual hash is separate from the base DTB and archived stock DTBO digest. |
| P/binary-reserve5.out and .err | Optional approved 64 MiB snapshot and identity markers. Diagnostic preservation only, outside the GENI gate. It contains potentially stale entries and is not parsed here. |
| review.json | Same-boot checks, live indices, topology, image attribution metadata, per-controller provider/client/IRQ/PM/resource observations, explicit gaps and required human checks. STOP_UNVERIFIED blocks the affected data. MANUAL_REVIEW_REQUIRED describes a complete parser result with final attribution and source review pending. |

## P approval

Fill the following host-side record using the **final** S receipt. Use su-c only for an already existing, independently approved and verified non-writing launcher.

```json
{
  "arm": "P",
  "serial": "7f95dee9",
  "boot_id": "<boot UUID from S>",
  "slot": "<_a or _b>",
  "shell_receipt_sha256": "<SHA-256 of S/receipt.json>",
  "approved_by": "<coordinator>",
  "approved_at": "<UTC timestamp>",
  "root_channel": "existing-root",
  "allow_reserve5": false
}
```

## External image attribution

Record this only when an independently attributable measurement or verified load record already exists. The host preflight's expected hashes are never accepted as active-image evidence. Boot-28's archived readback supplies an image hash without a reusable live boot ID. The collector checks the source file hash and exact identity; the named reviewer must check that the source establishes the claimed active image/partition extents.

```json
{
  "serial": "7f95dee9",
  "boot_id": "<boot UUID from S>",
  "slot": "<_a or _b>",
  "boot_sha256": "<attributed exact boot image>",
  "vendor_sha256": "<attributed exact vendor image>",
  "dtb_sha256": "<base DTB from that boot image>",
  "dtbo_sha256": "<attributed exact raw DTBO partition or authenticated load record>",
  "evidence_path": "</absolute/host/path/to/source-record>",
  "evidence_sha256": "<SHA-256 of the source file>",
  "reviewed_by": "<coordinator>",
  "method": "<how measurement/load record binds to this boot, slot and any measured extents>"
}
```

If the source is unavailable or the boot ID differs, STOP the attribution datum. The live effective FDT cannot reconstruct or authenticate original boot/vendor/DTBO bytes. This delivery never reads those partitions through ADB.
