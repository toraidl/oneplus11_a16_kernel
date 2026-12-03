# E5D8 display no-preemption isolation (A650v2 PREEMPTION off, on top of E5D6)

E5D8 derives from the verified E5D6 production-fix image `E5D6-kona-display-prod.img`
(SHA-256 re-read from `review-e5d6-display-prod-20261203/SHA256SUMS` at pack
time). The packed image is 80568320 bytes with SHA-256 `f0aae634cd8090cc5a209b49c73cfe7dd9f9b9b0035f0c796601b695dffbeced`.
ONE payload changes vs E5D6 and nothing else: `msm_kgsl.ko` rebuilt with
`ADRENO_PREEMPTION` removed from `adreno_gpu_core_a650v2` ONLY (E5D6's DTB
edit and APRIV removal carried verbatim). `perfcounter` stays default 0 —
this is the REAL config and the run must pass without the workaround. The
candidate has not been booted.
[Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/E5D8-kona-display-no-preempt.img)

## Exact diff 1: DTB carried from E5D6 (no new edit)

- Node: `/soc/qcom,mdss_mdp@ae00000`
- Property: `qcom,sde-ubwc-version` = `<0x40000000>` (bytes `40 00 00 00`,
  big-endian u32 `0x40000000`), identical to E5D6.
- Method: DTB copied verbatim from the E5D6 payload (no re-parse, no
  re-patch); `verify.py` additionally re-parses the packed DTB and
  requires the UBWC value to read `0x40000000` at the same node.
  Raw DTB byte delta vs E5D6: 0 bytes.
  [dtb-diff.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/dtb-diff.txt)

```dts
/soc/qcom,mdss_mdp@ae00000 {
        qcom,sde-ubwc-version = <0x40000000>;  /* carried from E5D5/E5D6, unchanged */
};
```

## Exact diff 2: KGSL source (1 token NEW on top of E5D6)

E5D6 state (base): `adreno_gpu_core_a650v2 .features` = `0x21ce`
(APRIV already removed, PREEMPTION still present).

```diff
--- a/adreno-gpulist.h
+++ b/adreno-gpulist.h
@@ -1340,7 +1340,7 @@
 		DEFINE_ADRENO_REV(ADRENO_REV_A650, 6, 5, 0, ANY_ID),
 		.features = ADRENO_IOCOHERENT | ADRENO_CONTENT_PROTECTION |
-			ADRENO_IFPC | ADRENO_PREEMPTION | ADRENO_ACD |
+			ADRENO_IFPC | ADRENO_ACD |
 			ADRENO_LM | ADRENO_L3_VOTE,
 		.gpudev = &adreno_a6xx_gmu_gpudev.base,
```

- File: `adreno-gpulist.h`, `adreno_gpu_core_a650v2` (SM8250 Kona
  A650v2) `.features` only. No other GPU source line changes.
- Mask: `0x21ce` -> `0x21ca` at the unique struct-head anchor
  (`ADRENO_PREEMPTION` = BIT(2) clear; APRIV BIT(11) stays clear from
  E5D6; IFPC/ACD/LM/L3_VOTE/IOCOHERENT/CONTENT_PROTECTION unchanged).
- Compiled `fx3_kgsl_stop_stage=0`, `fx3_kgsl_wdt_sec=0` unchanged
  (`.modinfo` byte-identical to E5D6; the 0006 parm desc string stays
  `E5D0 staged probe` deliberately — cosmetic rename refused to keep
  the source delta minimal).
- [APRIV patch (carried)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/patches/0007-kgsl-e5d6-apriv-removal.patch) · [PREEMPTION patch (NEW)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/patches/0008-kgsl-e5d8-preempt-removal.patch) · [stop0 patch (inherited)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/patches/0006-kgsl-e5d0-stop0.patch)

Sol spec (read-only): E5D7 M2 reproduced a CP-originated SMMU
write-permission fault (E5D6 fault: addr EF9A9000, faulting block CP,
TTBR0=0x128f67000, right after `preemption_init ret=0`); the postamble
wrap did not prevent it (exact writer + firmware handling of wrap
unresolved; fault in global VA window, no IB sections). Rank-1
isolation: drop `ADRENO_PREEMPTION` (single-RB operation removes
preemption startup/save-restore/amble path). If a CP write fault
recurs during ME init, the shared RPTR path (`device->scratch+0`,
`CP_WHERE_AM_I`) goes first.

## Byte-diff vs E5D6 (expect msm_kgsl.ko only)

| Region | E5D6 | E5D8 | Verdict |
| --- | --- | --- | --- |
| Boot header (4096 B) | `55225f7d…` image | identical except the ramdisk-size u32 (bytes 16:20), which tracks the rebuilt KO; cmdline[512]+extra[1024] identical | PASS expected delta |
| Kernel Image (41875968 B) | `94c4cc16…` | identical | PASS byte-identical |
| DTB (575725 B) | `75cf7557…` (UBWC `0x40000000`) | byte-identical to E5D6 (UBWC carried, 0-byte delta) | PASS only delta is KO |
| Ramdisk CPIO | E5D6 bytes | identical entry order/metadata; exactly one member differs: `lib/modules/5.15/msm_kgsl.ko` | PASS only delta |
| Other 70 `lib/modules/5.15/*.ko` | E5D6 bytes | identical | PASS byte-identical |
| KGSL ELF | E5D6 build (`0x21ce`) | `.text/.init.text/.exit.text/__versions/.modinfo/.data/.ref.data` identical; a650v2 features u64 `0x21ce`->`0x21ca` at the unique struct-head anchor (PREEMPTION BIT(2) clear, APRIV BIT(11) stays clear; `.rodata` growth fully explained by +6 dirname embeds x 48 occurrences); vermagic `5.15.197` unchanged | PASS 1-token removal |
| Helper `fx3-drm-test`, `fstab.qcom`, `oplus.fstab`, `fx3-early-adb`, `modules.load/dep/options` | E5D6 bytes | identical | PASS byte-identical |
| Bootconfig footer (52 B, `0x00001170`) | `/vendor/firmware` | identical | PASS byte-identical |
| Cmdline primary[512] + extra[1024] | identical | identical | PASS read back |

[Packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/pack.py) · [Verifier](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/verify.py)

## Offline gates (Sol GATE1-6, vs E5D6)

Packed readback proves EXACTLY one payload delta vs E5D6 (DTB
byte-identical incl UBWC edit; CPIO record comparison: identical
order/metadata, single member delta `msm_kgsl.ko`). 71-module ABI +
load-order gate PASS: 71 ramdisk modules / 71 `modules.load` entries;
4,918 module `__versions` entries, 0 mismatches, 0 unresolved; 13,717
vmlinux `__crc` entries; 0 unresolved undefined, 0 missing-closure, 0
load-order errors. vermagic/CRC match 5.15.197. `stop_stage=0`
`wdt_sec=0` read back (`.modinfo` byte-identical to E5D6).
`CP_APRIV_CNTL == 0` on boot and zero protect/hang/snapshot dmesg are
stated as expected live markers, not build gates.
[Payload readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/payload-readback.txt) · [Offline gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/offline-gate.txt) · [Checksums](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/SHA256SUMS)

## One run

The one-run capture sequence is in
[RUN-ONE-SHOT.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/RUN-ONE-SHOT.md).
Run only after the operator reviews
[ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/ALLOW_RUN)
and any active stop gate:

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d8-display-no-preempt-20261203/E5D8-kona-display-no-preempt.img

## Decision markers (verbatim)

M1 (pass): flat faultcount + sustained bootanim + presents + zero preempt pairs => E5D6 failure depends on removed preemption path.
M2 (fail): CP write fault recurs during ME init => shared RPTR path (scratch+0, CP_WHERE_AM_I) goes first; capture packet on failure.
M3: garble without fault => pixel path reopened.

## Risks and blockers

- Single-RB `CP_WHERE_AM_I` behavior: with PREEMPTION off the RB no
  longer switches RPTR shadowing through the preemption save/restore
  path; RPTR shadows via `CP_WHERE_AM_I` (`device->scratch+0`). The
  runbook verifies RPTR advances and no `-ENOSPC` appears; if a CP
  write fault recurs during ME init, this shared RPTR path goes first
  (capture the packet on failure).
- First real user-IB exposure: with the preemption amble path removed,
  user IBs execute without preemption startup/save-restore; any new
  fault must be preserved via the first snapshot before any patch
  revision (M2). Fault is expected in the global VA window with no IB
  sections if the RPTR path is the writer.
- Postamble-wrap precedent (E5D7) is NOT carried: E5D8 isolates by
  removing the preemption path entirely rather than wrapping it; do
  not re-add the wrap without a new isolation decision.
- The first run must be preserved before any reboot to stock; no
  second boot is authorized by this package.
- No device boot, reboot, flash, fastboot command, commit or push was
  run during this build.
