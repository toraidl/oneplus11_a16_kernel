# E5BO run 1: compiled stop_stage=9 still hard-hangs

Image `793acc92b30158190a6b1f5fef7f30e6c3b826e6143a5c8e025b1623facdb3fa`.
Booted once from stock #155 (`7a88fc78...`) with a single
`fastboot boot`. No ADB at 20 s or 40 s; fastboot was absent. The
phone needs a physical reset. No partition was written.

## What was deterministic this time

- `msm_kgsl.ko` was rebuilt with compiled defaults
  `fx3_kgsl_stop_stage=9` and `fx3_kgsl_wdt_sec=0`; the ELF readback
  confirmed `stop_stage=9` in `.data` and `wdt_sec=0` in `.bss`.
- The early `fx3-drm-test` `/data` KGSL override was removed entirely;
  no helper writes the sysfs parameter. The stop should apply at module
  load, before SurfaceFlinger's first open.
- Only `msm_kgsl.ko` and `fx3-drm-test` differ from E5BM; all other
  modules, `msm_drm.ko`, DTB and Image are byte-identical.

## Result

The phone still hard-hangs at the first KGSL open. This is the same
observable as E5BM's racy `/data` stop_stage=9. Therefore one of:

1. the hang is in stages 1-8, before `zap_mdt_load`; or
2. the compiled parameter did not reach the module/GPU path (less
   likely: the ELF readback and ABI gate passed); or
3. the boot failed earlier than ADB (not observed directly; no ADB at
   20/40 s).

The `panic=5` cmdline did not reboot the phone, so this is a hard wedge
rather than a kernel panic. No dmesg/pstore was captured. A pstore
capture is armed for the next stock boot; the E5BM pstore was empty, so
do not assume retention.

## Next

1. Reset to stock #155 and capture `/sys/fs/pstore` immediately.
2. If pstore is empty, bisect lower: build with compiled
   `fx3_kgsl_stop_stage=5` (stop before GMU HFI start). If ADB survives
   and `done_stage=4`, the hang is in stages 5-8; if it still hangs,
   bisect `stop_stage=2` or `1`.
3. Do not run a full/zap image until a stop stage keeps ADB alive and
   `fx3_kgsl_done_stage` is readable.
4. The audio E5BQ work is independent and continues offline.

## Preserved

Package: `review-e5bo-kgsl-zapstop-20261203/` (commit `023887c28`).
The pstore capture target is
`review-e5bo-kgsl-zapstop-20261203/pstore-run1/`.
