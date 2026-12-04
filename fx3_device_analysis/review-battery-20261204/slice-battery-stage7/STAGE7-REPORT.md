# Stage 7 — BakaSU/KSU kernel + proven stage6 ramdisk

**Verdict: PASS for the offline packing and byte-preservation gate.**
No device boot has been performed for stage7; runtime KSU validation is still required.

## Artifacts

| Item | Size / identity | SHA-256 |
|---|---:|---|
| Stage6 base `boot.img` | 96,907,264 B | `4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748` |
| Input `Image-ksu` | 42,007,040 B; release `5.15.197-o-g5f6c469e916c-dirty` | `882e50e5873932b4f6a5416ef3d7060dfc25282595a1666c1e8a3399c7a538b4` |
| **Stage7 `boot.img`** | **97,038,336 B** | **`1cf47edb43b58759a593b37de059e3bee6b0a2710ebd785dcb9d658c77a64703`** |
| Stage7 kernel section | byte-equal to `Image-ksu` | `882e50e5873932b4f6a5416ef3d7060dfc25282595a1666c1e8a3399c7a538b4` |
| Stage7 ramdisk section | 54,446,540 B; byte-equal to stage6 | `b6077afad21b856f7cf63ec17c12d8f1ede64980e1790e3ff9d3cf35e8d2cfa0` |
| Stage7 DTB section | 576,290 B; byte-equal to stage6 | `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae` |
| Bootconfig/footer | 140 B; byte-equal to stage6 | `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` |

The canonical verification output is `VERIFY-TRANSCRIPT.txt`; the ordered per-module
evidence file is `work/module-records.tsv`.

## Construction

`pack-battery-stage7.py` is adapted from the stage6 packer and retains its newc-CPIO
record/parser and bootconfig helpers. Unlike stage6, it performs **no ramdisk edit and
no recompression**: the complete stage6 ramdisk section is copied byte-for-byte. The only
section replacement is the kernel.

The image is Android boot header v2 with a 4,096-byte page. Section order and offsets in
the stage7 image are:

| Section | Offset | Size | Padded size |
|---|---:|---:|---:|
| header | 0 | 4,096 | 4,096 |
| kernel | 4,096 | 42,007,040 | 42,008,576 |
| ramdisk | 42,012,672 | 54,446,540 | 54,448,128 |
| DTB | 96,460,800 | 576,290 | 577,536 |
| total | 0 | 97,038,336 | 97,038,336 |

The stage6 control kernel was 41,875,968 B. `Image-ksu` is 131,072 B larger, exactly
32 pages, so the ramdisk and DTB move forward by that amount. Their contents do not change.

The boot header comparison found exactly one differing byte, offset 10, inside the
little-endian `kernel_size` field at bytes 8–11: the encoded size changes from
`0x027efa00` to `0x0280fa00`. `ramdisk_size`, `dtb_size`, command line, bootconfig,
OS/version fields, addresses, and every other header byte are unchanged.

## Verification result

`./pack-battery-stage7.py --verify` completed with `VERIFY PASS`. It proves all of the
following:

1. The stage6 input still has SHA-256
   `4ca8cc64082d37b366cacbbcc98291de276d29a27ccd534e29484d1bf0156748`.
2. The `Image-ksu` input still has SHA-256
   `882e50e5873932b4f6a5416ef3d7060dfc25282595a1666c1e8a3399c7a538b4` and contains the
   exact NUL-terminated release string `5.15.197-o-g5f6c469e916c-dirty`.
3. The stage7 kernel section is byte-identical to `Image-ksu`.
4. The stage7 ramdisk section is byte-identical to the stage6 ramdisk section.
5. The stage7 DTB is byte-identical to the stage6 DTB and remains pinned to
   `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae`.
6. The only boot-header byte difference is inside `kernel_size`; all other header bytes
   are unchanged.
7. The gzip CPIO archive bytes are identical to stage6:
   54,446,400 B, SHA-256 `a07b14d0dec7326a823627f2f728e7c6e5485dec86e1a57a91545b0f6e48b31e`.
8. The bootconfig/footer bytes are identical to stage6:
   140 B, SHA-256 `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`.
   Its checksum was validated by the parser.
9. The decompressed CPIO is identical to stage6:
   202,162,112 B, SHA-256 `a59e9e53efb65daeb55e0ead14edce17001423a2fbfa0b4e7e173855b18999c2`.
10. Both CPIO archives contain 152 entries in the same order.
11. Both ramdisks contain exactly 125 `.ko` module records. Every one of those 125 raw
    CPIO records — metadata, file contents, alignment padding, and position — is
    byte-identical to stage6. The ordered aggregate of the per-record SHA-256 values is
    `df751bb226eb947bf6882e86f48c3ce2525d61cba84e38360bac6f16d795df12`.
12. The final image length exactly matches the v2 aligned section layout and all section
    padding is zero-filled.

## Vermagic compatibility assessment

The kernel-release part of the compatibility argument is sound: `Image-ksu` keeps release
`5.15.197-o-g5f6c469e916c-dirty`, identical to the stage6 control kernel. The KSU build's
`config.diff` adds only KernelSU options, leaving the module-affecting configuration bits
that produce the `SMP preempt mod_unload modversions aarch64` vermagic suffix unchanged.
Therefore stage7 introduces **no new kernel-side vermagic drift** relative to the ramdisk
that already booted Android in stage6.

The precise module-side evidence is narrower than the shorthand claim that all staged
modules match:

| Module vermagic in the byte-identical stage6/stage7 ramdisk | Count |
|---|---:|
| `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` | 48 |
| `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64` | 77 |

Thus the 48 modules carrying the `o-g5f6c469e916c` release still match the KSU kernel.
The other 77 were already mismatched with the same release/flags in stage6 and remain
byte-identically unchanged; stage7 neither fixes nor worsens that pre-existing mismatch.
It is not accurate to claim that all 125 staged modules match the kernel. The correct
packaging claim is that module compatibility is **unchanged from the proven stage6 boot**
because both the module bytes and the kernel release/vermagic-relevant configuration are
unchanged.

A device boot is still required to prove that BakaSU/KSU initializes, that its tracepoint
hooks and manager channel operate under the real SELinux/init environment, and that the
module-loading behavior is at least equivalent to stage6.

## Required first-boot KSU checks

The exact command sequence and capture plan are in `FIRST-BOOT-CHECKLIST.md`. The minimum
runtime acceptance checks are:

1. `uname -r` returns exactly `5.15.197-o-g5f6c469e916c-dirty` and Android reaches
   `sys.boot_completed=1`.
2. `/data/adb/ksu` exists (record `/data/adb/ksud` as well when readable).
3. The BakaSU manager package is detected after installing the manager APK; the default
   upstream package name in the pinned tree is `com.resukisu.resukisu` unless a custom
   `KSU_PACKAGE_NAME` was used.
4. The manager UI reports that KernelSU/BakaSU is working with the booted kernel.
5. `adb shell 'su -c id'` returns a root identity (`uid=0`) after the manager is installed
   and the shell client is authorized if a policy prompt appears.
6. Kernel logs contain KSU initialization evidence and no earlier panic/hung-task cutoff
   than the stage6 baseline.

## Scope and constraints observed

- No device operation, flash, boot, or ADB operation was performed for this stage.
- No git commit or push was made.
- `slice-battery-stage6` and `review-ksu-20261204` were read-only inputs; neither was modified.
- No kernel rebuild was performed.
- No delegation or paid billing was used.

## Reproduction

From this directory:

```bash
./pack-battery-stage7.py --build
./pack-battery-stage7.py --verify
sha256sum -c SHA256SUMS
```

The build is deterministic as long as the two pinned inputs remain unchanged.
