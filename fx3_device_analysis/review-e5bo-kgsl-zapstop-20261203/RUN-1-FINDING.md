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

## pstore is not usable; reserve5 is

`/sys/fs/pstore` was empty again. The SM8250 OPlus reserve5 partition is
the working persistent log. A read-only dump of the 64 MiB
`/dev/block/by-name/oplusreserve5` was parsed with
`phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py`:
9426 valid records, 510 current blocks, no gaps. It contains the E5BO
5.15 boot:

```
FX3SEL E5BO t_ms=3155 kgsl_override_removed compiled_stop_stage=9 compiled_wdt_sec=0
kgsl-iommu 3da0000.qcom,kgsl-iommu:gfx3d_user: Adding to iommu group 2
kgsl-iommu 3da0000.qcom,kgsl-iommu:gfx3d_secure: Adding to iommu group 3
kgsl-3d 3d00000.qcom,kgsl-3d0: bound 3da0000.qcom,kgsl-iommu ...
kgsl-3d 3d00000.qcom,kgsl-3d0: bound 3d6a000.qcom,gmu ...
init: Loaded kernel module /lib/modules/5.15/msm_kgsl.ko
FX3SEL E5BO t_ms=8158 kgsl_params_readonly stop_stage=9 ... last_stage=0 done_stage=0 override=removed
```

The GPU/kgsl probe and IOMMU/GMU bind succeed. The log tail is at
about 13.28 s, just before the ~14 s SurfaceFlinger first open; the
reserve5 writer's last 500 ms poll did not flush the hard-hang tail. So
the stage markers after the open are missing because the phone wedges,
not because the probe failed.

## Sysfs is not a usable stop mechanism

`echo 2 > /sys/module/msm_kgsl/parameters/fx3_kgsl_stop_stage` as the
shell user fails (`Permission denied`); the E5BO early image has no
`su` (`su: inaccessible or not found`, write_rc=127). The compiled
default 9 remains and the phone hangs. Runtime sysfs/`/data` control is
rejected. The stop stage must be compiled into `msm_kgsl.ko`.

## Next

1. Build **E5BS with compiled `fx3_kgsl_stop_stage=2`** (not stop5):
   stage 1 runs, then returns -EIO before stage 2; ADB and the reserve5
   writer stay alive, and `fx3_kgsl_done_stage` should read 1.
2. If stop2 survives, step 3/4/5 with compiled images until the hang;
   if stop2 hangs, stage 1 is implicated.
3. Use reserve5 as the persistent record; do not rely on pstore.
4. The audio E5BQ work is independent and continues offline.

## Preserved

Package: `review-e5bo-kgsl-zapstop-20261203/` (commit `023887c28`).
Reserve5 dump/parse: `reserve5-stock/` (64 MiB partition image and
parsed records). The pstore-run1 directory is empty and no longer
relevant.
