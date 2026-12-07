# boot-34 (kgsl devfreq ceil-match) — report

**Date:** 2026-12-07
**Device:** Find X3 `PEDM00` / `7f95dee9` (LAN `192.168.2.169:5555`), kernel `5.15.197-o-g5f6c469e916c-dirty`
**Base:** `boot-33-enforcing` (`39e1407b…`)
**Image:** `boot-integrated-34-kgsl-enforcing.img` — `3aa16c3cf1b546e1de79e1b73a833f35ec4e1abdb17a5e295c9e38a61b9db965`, 90,669,056 B (cap 100,663,296 B, headroom 9,994,240 B)

Delta from boot-33: exactly one ramdisk entry replaced,
`lib/modules/5.15/msm_kgsl.ko`: `a688a055…` → `9a76ee408701edc9147c17e84a2928dadcb598c30de592449470eff264d33603`.

## Why

120 Hz UI stutter was traced (by the delegated diagnosis) to the GPU being
effectively pinned at 150 MHz:

- userspace writes `/sys/class/kgsl/kgsl-3d0/devfreq/min_freq = 305000000`;
- `devfreq_set_target()` clamps the governor's 205 MHz step-up request to 305 MHz;
- `kgsl_devfreq_target()` matched power levels with strict equality
  (`rec_freq == pwr->pwrlevels[i].gpu_freq`), 305 MHz is not in the OPP table
  (587/510/400/330/205/150), no level matched, `kgsl_pwrctrl_pwrlevel_change()`
  was never called, and the request was silently dropped.

Fix (`kgsl-devfreq-fix/patches/0013-kgsl-devfreq-target-ceil-match.patch`): pick
the lowest power level with `gpu_freq >= rec_freq` (305 → 330 MHz), which also
keeps exact matches and clamps out-of-range values safely at both ends.

## Offline gates (all true, `validation.json`)

- baseline SHA, kernel SHA and DTB identical to boot-33
- bootconfig footer byte-identical
- only `lib/modules/5.15/msm_kgsl.ko` differs (175 CPIO entries)
- candidate module readback SHA-256 and vermagic
- `fx3sel.permissive=0` / `fx3sel.lazy_label=1` intact
- image under the boot partition cap

Module ABI (see `kgsl-devfreq-fix/REPORT.md` and `SHA256SUMS`): exact vermagic,
`__cfi_check` present, 0 unresolved / 0 CRC failures, `depends` 8/8 identical to
the shipping build, `nm -u` set identical to the shipping build (0 only-in-shipping,
0 only-in-new), and `kgsl_devfreq_target` disassembly changed from
`e6ace16f…` (stock) to `01b33c31…`.

## Live verification

`flash-boot34.log`, `live-boot34-verify.txt`, `before-flash-kgsl-state.txt`,
`live-boot34-ui-test.txt`, `sf-missed-before.txt`, `sf-missed-after.txt`.

| Check | Before (boot-33) | After (boot-34) |
|---|---|---|
| boot partition SHA-256 readback | — | `3aa16c3c…` PASS |
| `devfreq/min_freq` (written by userspace) | `305000000` | `305000000` |
| `devfreq/cur_freq` | `150000000` (stuck) | `330000000` |
| `trans_stat` time at 150 MHz | 2,495,992 ms | 55,092 ms (pre-fix history only) |
| `trans_stat` transitions 330→400→510→587 | 0 (205 slot never used) | 13/8/6 transitions, 587 MHz 8.2 s, 510 MHz 2.7 s, 400 MHz 2.8 s |
| GPU missed frames during 20 launcher swipes | 4,752 of 5,103 total (earlier diag) | **+0** (total/HWC +259) |
| kgsl / SMMU / IOMMU errors in dmesg | — | none |

The GPU now tracks load across 330–587 MHz with the offending
`min_freq=305000000` still in place, which is exactly the failure mode the patch
removes. Remaining frame misses are HWC/composition-side (`GPU missed +0`), not
GPU throughput.

## Notes / residuals

- `dumpsys gfxinfo … reset` on this ColorOS build leaves the HWUI counters at 0
  for the rest of the process lifetime, and `dumpsys SurfaceFlinger --latency`
  returns only the refresh-period header for the launcher layer, so the
  before/after jank numbers in this report come from the cumulative
  `dumpsys SurfaceFlinger` missed-frame counters and `trans_stat`, not from
  per-frame latency histograms.
- `dumpsys gfxinfo com.android.launcher` cumulative sample after the flash and
  swipes: 2,764 frames, 17.04% janky, p50 12 ms, p90 42 ms (previous session
  before the fix: 34.18% janky, p50 32 ms, p90 48 ms, p50 GPU 21 ms). Not a
  controlled A/B — recorded here only as supporting context.
- 60 Hz cross-TE garbling is **not** addressed by this image; that is the
  parallel Plan B work (OPlus ADFR in `msm_drm.ko`).
