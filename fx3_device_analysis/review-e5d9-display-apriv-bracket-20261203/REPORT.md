# E5D9 display APRIV bracket (A650v2 APRIV restore + 0x50e protected bracket + telemetry, on top of E5D8)

E5D9 derives from the verified E5D8 no-preemption image `E5D8-kona-display-no-preempt.img`
(SHA-256 re-read from `review-e5d8-display-no-preempt-20261203/SHA256SUMS` at pack
time). The packed image is 80572416 bytes with SHA-256 `1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e`.
ONE payload changes vs E5D8: `msm_kgsl.ko` rebuilt with (1) `ADRENO_APRIV`
restored in `adreno_gpu_core_a650v2` (0x21ca -> 0x29ca, PREEMPTION stays
clear), (2) the `A6XX_RBBM_PERFCTR_SRAM_INIT_CMD` (0x50e) counter-clear
write bracketed by `cp_protected_mode(...,0/1)` scoped to chip
0x06050002 APRIV-enabled, (3) bounded first-boot telemetry (stage-8
APRIV/RPTR log + AFIRST gfx3d_user fault log). Kernel Image + DTB carried
byte-for-byte from E5D8 (UBWC 0x40000000, bootconfig, stage/watchdog 0).
`perfcounter` stays default 0 — this is the REAL config and the run must
pass without the workaround. The E5D7 postamble wrap is left OUT. The
candidate has not been booted.
[Image](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/E5D9-kona-display-apriv-bracket.img)

## Exact diff 1: kernel Image + DTB carried from E5D8 (no new edit)

- Kernel Image: byte-identical to E5D8 (0-byte delta).
- DTB node `/soc/qcom,mdss_mdp@ae00000`, property
  `qcom,sde-ubwc-version` = `<0x40000000>` (bytes `40 00 00 00`,
  big-endian u32 `0x40000000`), identical to E5D8.
- Method: Image + DTB copied verbatim from the E5D8 payload (no
  re-parse, no re-patch); `verify.py` additionally re-parses the packed
  DTB and requires the UBWC value to read `0x40000000` at the same node.
  Raw Image delta vs E5D8: 0 bytes. Raw DTB byte delta vs E5D8: 0 bytes.
  [dtb-diff.txt](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/dtb-diff.txt)

```dts
/soc/qcom,mdss_mdp@ae00000 {
        qcom,sde-ubwc-version = <0x40000000>;  /* carried from E5D8, unchanged */
};
```

## Exact diff 2: KGSL source (3 hunks NEW on top of E5D8)

E5D8 state (base): `adreno_gpu_core_a650v2 .features` = `0x21ca`
(APRIV + PREEMPTION both clear).

### Hunk 1 — APRIV restore (rank b)

```diff
--- a/adreno-gpulist.h
+++ b/adreno-gpulist.h
@@ adreno_gpu_core_a650v2 @@
  		.features = ADRENO_IOCOHERENT | ADRENO_CONTENT_PROTECTION |
  			ADRENO_IFPC | ADRENO_ACD |
-			ADRENO_LM | ADRENO_L3_VOTE,
+			ADRENO_LM | ADRENO_APRIV | ADRENO_L3_VOTE,
```

- Mask: `0x21ca` -> `0x29ca` (APRIV BIT(11) set; PREEMPTION BIT(2)
  stays clear — single-ring is kept).
- Mechanism (Sol VERIFIED from run2 `snap2.bin`): RB0 VA `0xEEC38000`,
  `CP_WHERE_AM_I` dst `0xEF05C000` equals scratch base `0xEF05C000`
  size `0x1000`, equals CP fault FAR `EF05C000` write-permission TTBR0
  `0x12ba39000`, `pos=E/E` wptr=14 rptr=0: scratch is
  `KGSL_MEMDESC_PRIVILEGED` + ring `GPUREADONLY` without APRIV, so the
  unprivileged CP store to the privileged-only leaf faults. Restoring
  APRIV makes ring fetches + `RBPRIVLEVEL` PM4 accesses privileged
  again (`A6XX_CP_APRIV_CNTL = A6XX_APRIV_DEFAULT` is programmed in
  `a6xx_start`), so the init writeback path regains write permission.

### Hunk 2 — 0x50e protected-mode bracket (rank b)

In `a6xx_rb_context_switch()`, inside the existing `!perfcounter`
block, the existing 2-dword T4 write to
`A6XX_RBBM_PERFCTR_SRAM_INIT_CMD` (0x50e) is bracketed:

```diff
 		/* Clear performance counters during context switches */
 		if (!adreno_dev->perfcounter) {
+			/* E5D9: Kona A650v2 0x50e is a protected register ... */
+			if (adreno_dev->chipid == 0x06050002 &&
+			    ADRENO_FEATURE(adreno_dev, ADRENO_APRIV))
+				count += cp_protected_mode(adreno_dev,
+					&cmds[count], 0);
 			cmds[count++] = cp_type4_packet(A6XX_RBBM_PERFCTR_SRAM_INIT_CMD, 1);
 			cmds[count++] = 0x1;
+			if (adreno_dev->chipid == 0x06050002 &&
+			    ADRENO_FEATURE(adreno_dev, ADRENO_APRIV))
+				count += cp_protected_mode(adreno_dev,
+					&cmds[count], 1);
 		}
```

- `0x50e` carries protect flag 1 in `a620_protected_regs`
  (`{ 0x50e, 0x50e, 1 }`); the bracket follows the upstream
  `a6xx_gpu.c` counter-clear sequence.
- Scope: pair emitted only for chip `0x06050002` (Kona A650v2) with
  APRIV enabled; all other chips/paths keep E5D8 behavior.
- Page-table switch, `0x50f` poll, `F_NOTPROTECTED` handling positions
  unchanged. `cmds[41]` has room for the +4 dwords (APRIV path worst
  case 6+10+7+12 = 35 dwords incl. bracket; 6 spare).
- [bracket patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0010-kgsl-e5d9-protected-bracket.patch)

### Hunk 3 — bounded first-boot telemetry

- Stage-8 log (in `a6xx_gpu_boot`, after `a6xx_rb_start` succeeds,
  once per boot via function-static flag): `A6XX_CP_APRIV_CNTL`,
  scratch RPTR VA (`SCRATCH_RB_GPU_ADDR`), scratch shadow word,
  `A6XX_CP_RB_WPTR` reg + `rb->wptr`, RB id. Tag `E5D9_STAGE8`.
- AFIRST log (at `kgsl_iommu_fault_handler` entry, first
  `gfx3d_user` fault only, once): FAR (`addr`), TTBR0, FSR, FSYNR0,
  FSYNR1, flags. Tag `AFIRST`. Scoped by `ctx == &mmu->iommu.user_context`
  so no new string import is needed.
- [telemetry patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0011-kgsl-e5d9-telemetry.patch)

### Patch stack (all hunks explicit)

- [0006 stop0 (carried; hunk-count header corrected 5,5->4,4, identical hunks)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0006-kgsl-e5d0-stop0.patch) · [0007 APRIV removal (carried, byte-identical)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0007-kgsl-e5d6-apriv-removal.patch) · [0008 PREEMPTION removal (carried, byte-identical)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0008-kgsl-e5d8-preempt-removal.patch) · [0009 APRIV restore (NEW)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0009-kgsl-e5d9-apriv-restore.patch) · [0010 bracket (NEW)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0010-kgsl-e5d9-protected-bracket.patch) · [0011 telemetry (NEW)](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/patches/0011-kgsl-e5d9-telemetry.patch)
- Compiled `fx3_kgsl_stop_stage=0`, `fx3_kgsl_wdt_sec=0` unchanged
  (`.modinfo` byte-identical to E5D8; the 0006 parm desc string stays
  `E5D0 staged probe` deliberately).
- E5D7 postamble wrap is NOT carried: E5D9 keeps the preemption path
  removed and does not re-add any wrap.

Sol spec (read-only): E5D8 run2 (`perfcounter=1` ineffective, 20
identical CP write-permission faults at `EF05C000`, `pos=E/E`, RPTR
shadow never written) proves the fault is the init writeback (scratch
PRIV after APRIV removal), not the counter-clear/postamble. Rank-b
fix: restore APRIV (rank b) + bracket the 0x50e write (rank b), keep
single-ring, add first-boot telemetry to confirm.

## Byte-diff vs E5D8 (expect msm_kgsl.ko only)

| Region | E5D8 | E5D9 | Verdict |
| --- | --- | --- | --- |
| Boot header (4096 B) | E5D8 bytes | identical except the ramdisk-size u32 (bytes 16:20), which tracks the rebuilt KO; cmdline[512]+extra[1024] identical | PASS expected delta |
| Kernel Image | E5D8 bytes | identical | PASS byte-identical |
| DTB | E5D8 bytes (UBWC `0x40000000`) | byte-identical to E5D8 (UBWC carried, 0-byte delta) | PASS only delta is KO |
| Ramdisk CPIO | E5D8 bytes | identical entry order/metadata; exactly one member differs: `lib/modules/5.15/msm_kgsl.ko` | PASS only delta |
| Other 70 `lib/modules/5.15/*.ko` | E5D8 bytes | identical | PASS byte-identical |
| KGSL ELF | E5D8 build (`0x21ca`) | a650v2 features u64 `0x21ca`->`0x29ca` at the unique struct-head anchor (APRIV BIT(11) set, PREEMPTION BIT(2) stays clear); `.text` +904 B = `a6xx_gpu_boot` +152 (stage-8) + `a6xx_drawctxt_switch` +356 (inlined `a6xx_rb_context_switch` bracket; LTO inlines it in both builds, no standalone symbol) + `kgsl_iommu_fault_handler` +396 (AFIRST); 5 byte-identical LTO renames (salt only); all other 4785 `.text` instances byte-identical; `.init.text/.exit.text/__versions/.modinfo/.ref.data` identical; `.data` same size with five +22 CFI call-site line words (indirect-call metadata downstream of the two 22-line inserts, verified line-for-line); `.rodata` +352 B (dirname embeds + telemetry strings); vermagic `5.15.197` unchanged | PASS APRIV restore + bracket + telemetry |
| Helper `fx3-drm-test`, `fstab.qcom`, `oplus.fstab`, `fx3-early-adb`, `modules.load/dep/options` | E5D8 bytes | identical | PASS byte-identical |
| Bootconfig footer | `/vendor/firmware` | identical | PASS byte-identical |
| Cmdline primary[512] + extra[1024] | identical | identical | PASS read back |

[Packer](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/pack.py) · [Verifier](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/verify.py)

## Offline gates (Sol GATE1-6, vs E5D8)

Packed readback proves EXACTLY one payload delta vs E5D8 (Image +
DTB byte-identical incl UBWC edit; CPIO record comparison: identical
order/metadata, single member delta `msm_kgsl.ko`). 71-module ABI +
load-order gate PASS: 71 ramdisk modules / 71 `modules.load` entries;
4,918 module `__versions` entries, 0 mismatches, 0 unresolved; 13,717
vmlinux `__crc` entries; 0 unresolved undefined, 0 missing-closure, 0
load-order errors. vermagic/CRC match 5.15.197. `stop_stage=0`
`wdt_sec=0` read back (`.modinfo` byte-identical to E5D8).
`E5D9_STAGE8` (CP_APRIV_CNTL/RPTR VA/shadow/WPTR) and AFIRST
(FAR/TTBR0/FSR/FSYNR0/1) are expected live dmesg markers, not build
gates.
[Payload readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/payload-readback.txt) · [Offline gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/offline-gate.txt) · [Checksums](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/SHA256SUMS)

## Build environment notes (deviations forced by the environment)

- The environment's GNU `patch` 2.8 rejects even exact hunks with
  `--fuzz=0` (proven with a trivial exact patch); E5BT legacy patches
  carry `diff -ruN` headers that `git apply` rejects. So `build-modules.sh`
  applies E5BT 0001-0004 with GNU `patch` (default fuzz — same result as the
  E5D8-proven application) and the E5D9 stack (0006-0011, plain `---`/`+++`
  headers) with strict `git apply` (exact-match, no fuzz). `verify.py` pins
  the result, not the tool: it forward-applies 0009-0011 to a copy of the
  E5D8 work tree and byte-compares all 4 touched files with the built tree.
- `review-r47-qseecom-module-20261201/work/peer-only.Module.symvers` was
  reclaimed by disk cleanup after E5D8; `build-modules.sh` copies E5D8's
  derived `provider-peers.symvers` (byte-identical output of the same
  filter on unchanged inputs) instead of regenerating it.
- 0006's hunk-count header was objectively wrong (`5,5` for a 4/4 body;
  GNU tolerated it, `git apply` strictly rejects) and is corrected to
  `4,4` with identical hunks; 0006 also gained 2 trailing context lines
  because this environment's `git apply` requires trailing context.
  E5D8's own patch file is untouched.

## Artifacts (hashes)

- Image: `E5D9-kona-display-apriv-bracket.img`, SHA-256
  `1a22b9068dd7371d50b73aa4295ec99e4d9c92a1f8a62924980db72ef8de4d8e`,
  80572416 bytes.
- Module: `work/msm_kgsl.ko`, SHA-256
  `d6a9bd8f1d2e596a3a5d16329d7ab47cf63512fd47cb19a1b0`,
  39902016 bytes, `a650v2` features `0x29ca` at the unique anchor.

## One run

The one-run capture sequence is in
[RUN-ONE-SHOT.md](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/RUN-ONE-SHOT.md).
Run only after the operator reviews
[ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/ALLOW_RUN)
and any active stop gate:

    /home/bruce/platform-tools/fastboot -s 7f95dee9 boot /home/bruce/kernel_build/fx3_device_analysis/review-e5d9-display-apriv-bracket-20261203/E5D9-kona-display-apriv-bracket.img

## Decision markers (verbatim)

M1 (pass): flat faultcount + sustained bootanim + presents + `E5D9_STAGE8` shows `APRIV_CNTL!=0` with RPTR shadow advancing + zero preempt pairs => APRIV restore + bracket fix the E5D8 init-writeback fault.
M2 (fail): `AFIRST` gfx3d_user fault recurs (FAR/TTBR0/FSR/FSYNR0/1 in dmesg) => capture first snapshot before any reboot; bracket/privilege hypothesis falsified at the writeback path.
M3: garble without fault => pixel path reopened.

## Risks and blockers

- APRIV restore re-privileges ring fetches and PM4 accesses; the
  `a6xx_rb_pagetable_switch` legacy `CP_MISC_CNTL` toggles stay
  compiled out on this target (APRIV path), and `CP_RB_CNTL` BIT(27)
  stays clear — read back `E5D9_STAGE8` `APRIV_CNTL` to confirm the
  expected `A6XX_APRIV_DEFAULT` value on the live target.
- The 0x50e bracket emits `CP_SET_PROTECTED_MODE` packets only on
  chip `0x06050002` with APRIV; any other target keeps E5D8 bytes on
  the wire. Worst case 33 dwords < 41.
- `AFIRST` reads FSR/FSYNR at handler entry before the stall path
  clears them; bounded to the first `gfx3d_user` fault (static flag).
- The first run must be preserved before any reboot to stock; no
  second boot is authorized by this package.
- No device boot, reboot, flash, fastboot command, commit or push was
  run during this build.
