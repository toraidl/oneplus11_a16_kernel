# E5D5 UBWC-version DTB isolation run (one property on E5D0)

E5D5 derives from the verified E5D0 image `E5D0-kona-kgsl-full.img`
(SHA-256 re-read from `review-e5d0-kgsl-full-20261203/SHA256SUMS` at pack
time). The packed image is 80568320 bytes with SHA-256 `b38d2255207f18e4c1196309d478592b377b98d8643884df82848e05481051f1`.
Exactly one device-tree property changes; the kernel Image, ramdisk (all
71 modules, helper, fstab set, bootconfig), boot header and command line
are byte-identical to E5D0. The candidate has not been booted.
[Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/E5D5-kona-display-ubwc.img)

## Exact DT edit

- Node: `/soc/qcom,mdss_mdp@ae00000`
- Property: `qcom,sde-ubwc-version`
- Old: `<0x400>` (bytes `00 00 04 00`, big-endian u32 `0x00000400`)
- New: `<0x40000000>` (bytes `40 00 00 00`, big-endian u32 `0x40000000`)
- Method: same-length 4-byte cell patched in place at the FDT struct
  value offset (`330612`, `0x50b74`); totalsize, string table and every
  other struct offset unchanged. No DTS recompile, so no
  ordering/padding noise is possible.
- Decompile diff (FDT struct parse; full node/property-set comparison
  shows exactly this one value differing):
  [dtb-diff.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/dtb-diff.txt)

```dts
/soc/qcom,mdss_mdp@ae00000 {
-       qcom,sde-ubwc-version = <0x400>;
+       qcom,sde-ubwc-version = <0x40000000>;
};
```

Rationale (Sol spec, read-only): the packed E5D0 DTB carries the stock
4.19 encoding for SDE UBWC 4.0 while the 5.15 parser stores the value
verbatim and tests the major version in bits 31:28, so `0x400` reads as
major zero (default input mode, `UBWC_CTRL_2=0`,
`PREDICTION_MODE=0`). With `<0x40000000>` the driver writes 2 and 1 plus
the RGB UBWC pipe bit 30. That encoding mismatch is the leading garble
explanation; ranked after are stride/tiling/bank (bank-bit 15 vs the SDE
default 2 — a poor first test), wrong/stale composition buffer and SMMU
import. APRIV removal stays a candidate for the KGSL stall ONLY (needs
separate preemption qualification); the run-5 `perfcounter=1` control
already qualified rendering with both counter-clear sequences bypassed.

## Byte-diff vs E5D0 (expect DTB-only)

| Region | E5D0 | E5D5 | Verdict |
| --- | --- | --- | --- |
| Boot header (4096 B) | `e9207919…` image | identical bytes | PASS byte-identical |
| Kernel Image (41875968 B) | `94c4cc16…` | identical | PASS byte-identical |
| DTB (575725 B) | `b38ae4b5…` | one property `<0x400>` -> `<0x40000000>`; raw delta exactly 2 bytes at struct offsets 330612/330614 (`00`->`40`, `04`->`00`) | PASS only delta |
| Ramdisk (38107312 B) | `92538ea9…` | identical | PASS byte-identical |
| gzip CPIO | `7b466213…` | identical | PASS byte-identical |
| All 71 `lib/modules/5.15/*.ko` | identical | identical | PASS byte-identical |
| Helper `fx3-drm-test`, `fstab.qcom`, `oplus.fstab`, `fx3-early-adb`, `modules.load/dep/options` | identical | identical | PASS byte-identical |
| Bootconfig footer (52 B, `0x00001170`) | `/vendor/firmware` | identical | PASS byte-identical |
| Cmdline primary[512] + extra[1024] | identical | identical | PASS read back |

[Packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/pack.py) · [Verifier](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/verify.py)

## Offline gates

Packed readback proves EXACTLY ONE DT property delta (FDT parse both
sides: identical node/property set, single value change at the same
struct offset; raw DTB byte diff exactly the 2 cell bytes). 71-module ABI
+ load-order gate PASS: 71 ramdisk modules / 71 `modules.load` entries;
4,918 module `__versions` entries, 0 mismatches, 0 unresolved; 13,717
vmlinux `__crc` entries; 0 unresolved undefined, 0 missing-closure, 0
load-order errors. Image/ramdisk/modules/helper/fstab/cmdline
byte-identical; boot header cmdline[512] + bootconfig unchanged (read
back). [Payload readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/payload-readback.txt) · [Offline gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/offline-gate.txt) · [Checksums](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/SHA256SUMS)

## One run

The one-run capture sequence is in
[RUN-ONE-SHOT.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/RUN-ONE-SHOT.md).
Run only after the operator reviews
[ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/ALLOW_RUN)
and any active stop gate:

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d5-display-ubwc-20261203/E5D5-kona-display-ubwc.img

## Decision markers

M1: clean moving logo on verified compressed plane + expected reg values => SDE decode config implicated, independent of APRIV.
M2: continued noise with correct regs + healthy counters => metadata addresses/strides, then dma-buf/fence checks.
M3: linear logo-bearing plane, missing reg transition, or new GPU fault => inconclusive; preserve first capture.

## Risks and blockers

- Wrong-property risk: a bad DTB edit can break display init (blank
  panel). The verifier pins the node path, property name, old value,
  same-length edit and single-delta proof before packing; recovery is the
  stock reboot already required by the runbook (return to stock #155).
- The runbook requires the `perfcounter=1` control first: without the
  run-5 fault-free baseline repeated on E5D5, a GPU stall cannot be
  separated from the UBWC question.
- Unbooted candidate: all evidence is offline (FDT parse + packed-image
  readback); live mode/reg/marker behaviour is unverified until the
  operator runs the one-shot.
- The first run must be preserved before any reboot to stock; no second
  boot is authorized by this package.
- No device boot, reboot, flash, fastboot command, commit or push was run
  during this build.
