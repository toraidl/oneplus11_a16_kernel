# E5D7 display production-fix candidate (UBWC DT + APRIV removal + postamble protect wrap)

E5D7 derives from the verified E5D0 image `E5D0-kona-kgsl-full.img`
(SHA-256 re-read from `review-e5d0-kgsl-full-20261203/SHA256SUMS` at pack
time). The packed image is 80568320 bytes with SHA-256 `b2d9bd75a7b78a37aefa5e7f11db45afb3bac2be304f851840110038a2783125`.
THREE payload-affecting source changes vs E5D0 and nothing else: the E5D5
DTB cell plus `msm_kgsl.ko` rebuilt with `ADRENO_APRIV` removed from
`adreno_gpu_core_a650v2` (E5D6) AND the KMD preemption postamble wrapped
in `CP_SET_PROTECTED_MODE(0/1)` (E5D7 NEW). `perfcounter` stays default
0 — this is the REAL config and the run must pass without the
workaround. The candidate has not been booted.
[Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/E5D7-kona-display-prod2.img)

## Exact diff 1: DT cell (same as E5D5/E5D6, re-derived)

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
  [dtb-diff.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/dtb-diff.txt)

```dts
/soc/qcom,mdss_mdp@ae00000 {
-       qcom,sde-ubwc-version = <0x400>;
+       qcom,sde-ubwc-version = <0x40000000>;
};
```

## Exact diff 2: KGSL source (1 token, inherited from E5D6)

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
  the source delta minimal).
- [APRIV patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/patches/0007-kgsl-e5d6-apriv-removal.patch) · [stop0 patch (inherited)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/patches/0006-kgsl-e5d0-stop0.patch)

## Exact diff 3: KGSL source (E5D7 NEW — postamble protected-mode wrap)

```diff
--- a/adreno_a6xx_preempt.c
+++ b/adreno_a6xx_preempt.c
@@ -731,7 +731,7 @@

 	/*
 	 * First 28 dwords of the device scratch buffer are used to store shadow rb data.
-	 * Reserve 11 dwords in the device scratch buffer from SCRATCH_POSTAMBLE_OFFSET for
+	 * Reserve 15 dwords in the device scratch buffer from SCRATCH_POSTAMBLE_OFFSET for
 	 * KMD postamble pm4 packets. This should be in *device->scratch* so that userspace
 	 * cannot access it.
 	 */
@@ -739,6 +739,15 @@
 		u32 *postamble = device->scratch->hostptr + SCRATCH_POSTAMBLE_OFFSET;
 		u32 count = 0;

+		/*
+		 * The RMW/WAIT pair below targets protected RBBM registers
+		 * (0x50e/0x50f); bracket it in protected-mode-off/on exactly
+		 * like a6xx_rb_context_switch() so the CP accepts it now that
+		 * APRIV no longer bypasses protection.
+		 */
+		postamble[count++] = cp_type7_packet(CP_SET_PROTECTED_MODE, 1);
+		postamble[count++] = 0x0;
+
 		postamble[count++] = cp_type7_packet(CP_REG_RMW, 3);
 		postamble[count++] = A6XX_RBBM_PERFCTR_SRAM_INIT_CMD;
 		postamble[count++] = 0x0;
@@ -752,6 +761,9 @@
 		postamble[count++] = 0x1;
 		postamble[count++] = 0x0;

+		postamble[count++] = cp_type7_packet(CP_SET_PROTECTED_MODE, 1);
+		postamble[count++] = 0x1;
+
 		preempt->postamble_len = count;
 	}
```

- File: `adreno_a6xx_preempt.c`, `a6xx_preemption_init()` scratch
  postamble only (11 dwords -> 15 dwords; `postamble_len` follows
  `count`, no other behavioral change).
- Why: E5D6 run1 M2 proved the E5D6 postamble (`CP_REG_RMW 0x50e` +
  `CP_WAIT_REG_MEM 0x50f`, scratch `0xef86f320`) is NOT wrapped in
  `CP_SET_PROTECTED_MODE`; with APRIV=0 it faulted (`GPU PAGE FAULT
  addr=EF9A9000`, write permission, faulting block CP,
  `gfx3d_user`) right after `preemption_init ret=0`. The wrap mirrors
  `a6xx_rb_context_switch()` (`CP_SET_PROTECTED_MODE(0)` before /
  `(1)` after via `F_NOTPROTECTED`) and the A5XX/A6XX preemption-init
  bracketing precedent.
- [Postamble patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/patches/0008-kgsl-e5d7-postamble-protect.patch)

## Byte-diff vs E5D0 (expect DTB + msm_kgsl.ko only)

| Region | E5D0 | E5D7 | Verdict |
| --- | --- | --- | --- |
| Boot header (4096 B) | `e9207919…` image | identical except the ramdisk-size u32 (bytes 16:20), which tracks the rebuilt KO; cmdline[512]+extra[1024] identical | PASS expected delta |
| Kernel Image (41875968 B) | `94c4c16…` | identical | PASS byte-identical |
| DTB (575725 B) | `b38ae4b5…` | one property `<0x400>` -> `<0x40000000>`; raw delta exactly 2 bytes at the re-derived struct offset (`00`->`40`, `04`->`00`) | PASS only delta |
| Ramdisk CPIO | E5D0 bytes | identical entry order/metadata; exactly one member differs: `lib/modules/5.15/msm_kgsl.ko` | PASS only delta |
| Other 70 `lib/modules/5.15/*.ko` | E5D0 bytes | identical | PASS byte-identical |
| KGSL ELF | E5D0 build | `.text` grows only by the postamble wrap (protected-mode bracketing in `a6xx_preemption_init`); `.init.text/.exit.text/__versions/.modinfo/.data/.ref.data` identical; a650v2 features u64 `0x29ce`->`0x21ce` at the unique struct-head anchor (BIT(11) clear, `.rodata` growth fully explained by path embeds); vermagic `5.15.197` unchanged | PASS 1-token removal + wrap |
| Helper `fx3-drm-test`, `fstab.qcom`, `oplus.fstab`, `fx3-early-adb`, `modules.load/dep/options` | E5D0 bytes | identical | PASS byte-identical |
| Bootconfig footer (52 B, `0x00001170`) | `/vendor/firmware` | identical | PASS byte-identical |
| Cmdline primary[512] + extra[1024] | identical | identical | PASS read back |

[Packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/pack.py) · [Verifier](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/verify.py)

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
build gates. KGSL source gate: the `work/graphics-kernel` tree the KO
was built from carries 0006 + 0007 + 0008 with the postamble wrap
present verbatim.
[Payload readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/payload-readback.txt) · [Offline gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/offline-gate.txt) · [Checksums](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/SHA256SUMS)

## One run

The one-run capture sequence is in
[RUN-ONE-SHOT.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/RUN-ONE-SHOT.md).
Run only after the operator reviews
[ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/ALLOW_RUN)
and any active stop gate:

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d7-display-prod2-20261203/E5D7-kona-display-prod2.img

## Decision markers (verbatim)

M1: clean logo + flat faultcount + preempt pairs with perfcounter=0 => production direction confirmed (UBWC + APRIV removal + postamble wrap).
M2: fault recurs => preserve first snapshot; distinguish ringbuffer T4 stall (sec_rptr at context-switch packet) from postamble RMW (scratch 0xef86f320) before any patch revision.
M3: garble returns without fault => pixel-data path reopened (metadata/stride), DT fix insufficient alone.

## Risks and blockers

- Postamble-wrap coverage: the wrap brackets the KMD scratch
  postamble `CP_REG_RMW 0x50e` + `WAIT 0x50f`; the ringbuffer
  context-switch path already brackets via `F_NOTPROTECTED`. If a
  fault recurs, M2 carries the exact split (sec_rptr at
  context-switch packet vs scratch `0xef86f320`).
- RPTR shadowing: APRIV removal switches RPTR shadowing to
  `CP_WHERE_AM_I`; the runbook verifies rptr advances and no
  `-ENOSPC` appears.
- First real user-IB exposure: with protected mode bracketing
  restored, user IBs execute un-bypassed; any new fault must be
  preserved via the first snapshot before any patch revision (M2).
- The first run must be preserved before any reboot to stock; no
  second boot is authorized by this package.
- No device boot, reboot, flash, fastboot command, commit or push was
  run during this build.
