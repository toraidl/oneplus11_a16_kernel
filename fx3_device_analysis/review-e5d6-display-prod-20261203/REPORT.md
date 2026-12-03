# E5D6 display production-fix candidate (UBWC DT + APRIV removal on E5D0)

E5D6 derives from the verified E5D0 image `E5D0-kona-kgsl-full.img`
(SHA-256 re-read from `review-e5d0-kgsl-full-20261203/SHA256SUMS` at pack
time). The packed image is 80564224 bytes with SHA-256 `55225f7d72d97991b5313001d8d0b7cb30058d28da6dabf2e66747bf308d648f`.
TWO payloads change vs E5D0 and nothing else: the E5D5 DTB cell plus
`msm_kgsl.ko` rebuilt with `ADRENO_APRIV` removed from
`adreno_gpu_core_a650v2` ONLY. `perfcounter` stays default 0 — this is
the REAL config and the run must pass without the workaround. The
candidate has not been booted.
[Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/E5D6-kona-display-prod.img)

## Exact diff 1: DT cell (same as E5D5, re-derived)

- Node: `/soc/qcom,mdss_mdp@ae00000`
- Property: `qcom,sde-ubwc-version`
- Old: `<0x400>` (bytes `00 00 04 00`, big-endian u32 `0x00000400`)
- New: `<0x40000000>` (bytes `40 00 00 00`, big-endian u32 `0x40000000`)
- Method: same-length 4-byte cell patched in place at the FDT struct
  value offset re-derived at pack time from the E5D0 DTB (no blob
  copied); totalsize, string table and every other struct offset
  unchanged. No DTS recompile, so no ordering/padding noise is
  possible. Full node/property-set comparison shows exactly this one
  value differing; raw DTB byte delta exactly the 2 cell bytes.
  [dtb-diff.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/dtb-diff.txt)

```dts
/soc/qcom,mdss_mdp@ae00000 {
-       qcom,sde-ubwc-version = <0x400>;
+       qcom,sde-ubwc-version = <0x40000000>;
};
```

## Exact diff 2: KGSL source (1 token)

```diff
--- a/adreno-gpulist.h
+++ b/adreno-gpulist.h
@@ -1340,7 +1340,7 @@
 		DEFINE_ADRENO_REV(ADRENO_REV_A650, 6, 5, 0, ANY_ID),
 		.features = ADRENO_IOCOHERENT | ADRENO_CONTENT_PROTECTION |
 			ADRENO_IFPC | ADRENO_PREEMPTION | ADRENO_ACD |
-			ADRENO_LM | ADRENO_APRIV | ADRENO_L3_VOTE,
+			ADRENO_LM | ADRENO_L3_VOTE,
 		.gpudev = &adreno_a6xx_gmu_gpudev.base,
```

- File: `adreno-gpulist.h`, `adreno_gpu_core_a650v2` (SM8250 Kona
  A650v2) `.features` only. No other GPU source line changes.
- Compiled `fx3_kgsl_stop_stage=0`, `fx3_kgsl_wdt_sec=0` unchanged
  (`.modinfo` byte-identical to E5D0; the 0006 parm desc string stays
  `E5D0 staged probe` deliberately — cosmetic rename refused to keep
  the source delta to exactly this token).
- [APRIV patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/patches/0007-kgsl-e5d6-apriv-removal.patch) · [stop0 patch (inherited)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/patches/0006-kgsl-e5d0-stop0.patch)

Sol root cause (read-only): `ADRENO_APRIV` makes
`a6xx_ringbuffer_addcmds` strip `F_NOTPROTECTED`, omitting
`CP_SET_PROTECTED_MODE(0)`; the first T4 WRITE to `0x50e` is blocked
by HW (`CP_PROTECT_REG+3`), `0x50f` never set, `CP_WAIT_REG_MEM`
deadlocks. Without APRIV the ringbuffer emits the protected-mode
bracketing, T4 writes `0x50e`/`0x50f` directly, and the run-5
`perfcounter=1` bypass becomes unnecessary.

## Byte-diff vs E5D0 (expect DTB + msm_kgsl.ko only)

| Region | E5D0 | E5D6 | Verdict |
| --- | --- | --- | --- |
| Boot header (4096 B) | `e9207919…` image | identical except the ramdisk-size u32 (bytes 16:20), which tracks the rebuilt KO; cmdline[512]+extra[1024] identical | PASS expected delta |
| Kernel Image (41875968 B) | `94c4cc16…` | identical | PASS byte-identical |
| DTB (575725 B) | `b38ae4b5…` | one property `<0x400>` -> `<0x40000000>`; raw delta exactly 2 bytes at the re-derived struct offset (`00`->`40`, `04`->`00`) | PASS only delta |
| Ramdisk CPIO | E5D0 bytes | identical entry order/metadata; exactly one member differs: `lib/modules/5.15/msm_kgsl.ko` | PASS only delta |
| Other 70 `lib/modules/5.15/*.ko` | E5D0 bytes | identical | PASS byte-identical |
| KGSL ELF | E5D0 build | `.text/.init.text/.exit.text/__versions/.modinfo/.data/.ref.data` identical; a650v2 features u64 `0x29ce`->`0x21ce` at the unique struct-head anchor (BIT(11) clear, `.rodata` growth fully explained by path embeds); vermagic `5.15.197` unchanged | PASS 1-token removal |
| Helper `fx3-drm-test`, `fstab.qcom`, `oplus.fstab`, `fx3-early-adb`, `modules.load/dep/options` | E5D0 bytes | identical | PASS byte-identical |
| Bootconfig footer (52 B, `0x00001170`) | `/vendor/firmware` | identical | PASS byte-identical |
| Cmdline primary[512] + extra[1024] | identical | identical | PASS read back |

[Packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/pack.py) · [Verifier](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/verify.py)

## Offline gates (Sol GATE1-6)

Packed readback proves EXACTLY the two payload deltas and nothing
else: FDT parse both sides (identical node/property set, single value
change at the same struct offset, raw 2-byte cell delta) plus CPIO
record comparison (identical order/metadata, single member delta
`msm_kgsl.ko`). 71-module ABI + load-order gate PASS: 71 ramdisk
modules / 71 `modules.load` entries; 4,918 module `__versions`
entries, 0 mismatches, 0 unresolved; 13,717 vmlinux `__crc` entries; 0
unresolved undefined, 0 missing-closure, 0 load-order errors.
vermagic/CRC match 5.15.197. `CP_APRIV_CNTL == 0` on boot and zero
protect/hang/snapshot dmesg are stated as expected live markers, not
build gates.
[Payload readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/payload-readback.txt) · [Offline gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/offline-gate.txt) · [Checksums](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/SHA256SUMS)

## One run

The one-run capture sequence is in
[RUN-ONE-SHOT.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/RUN-ONE-SHOT.md).
Run only after the operator reviews
[ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/ALLOW_RUN)
and any active stop gate:

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d6-display-prod-20261203/E5D6-kona-display-prod.img

## Decision markers (verbatim)

M1: clean logo + flat faultcount + preempt pairs with perfcounter=0 => production direction confirmed (UBWC + APRIV removal).
M2: fault recurs => preserve first snapshot; distinguish ringbuffer T4 stall (sec_rptr at context-switch packet) from postamble CP_REG_RMW (scratch 0xef86f320) before any patch revision.
M3: garble returns without fault => pixel-data path reopened (metadata/stride), DT fix insufficient alone.

## Risks and blockers

- Postamble `0x50e` risk (Sol known secondary): the KMD preemption
  postamble `CP_REG_RMW 0x50e` + `WAIT 0x50f`
  (`adreno_a6xx_preempt.c:738-756`, scratch `0xef86f320`) is NOT
  wrapped in `PROTECTED_MODE` — it may fault after APRIV removal.
  The run distinguishes RB-T4 stall vs postamble RMW via the first
  snapshot; M2 carries the exact split (sec_rptr at
  context-switch packet vs scratch `0xef86f320`).
- RPTR shadowing: APRIV removal switches RPTR shadowing to
  `CP_WHERE_AM_I`; the runbook verifies rptr advances and no
  `-ENOSPC` appears.
- First real user-IB exposure: with protected mode bracketing
  restored, user IBs execute un-bypassed for the first time on this
  5.15 bring-up; any new fault must be preserved via the first
  snapshot before any patch revision (M2).
- The first run must be preserved before any reboot to stock; no
  second boot is authorized by this package.
- No device boot, reboot, flash, fastboot command, commit or push was
  run during this build.
