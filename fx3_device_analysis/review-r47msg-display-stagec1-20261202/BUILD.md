# E5d build

Offline only. E5c's DT patch plus one MDP clock mapping correction; the
Stage B 69-module initramfs, r47m kernel and msm_drm.ko are reused.

## Inputs

- `phase2-ufs-qos-20261130/candidate/dtb-v3e-qos.dtb` `f7686af1…`
- `dtbo/dtbo.0` `568bfdda…` (stock overlay, applied by the bootloader)
- `review-r47msg-display-stageb-20261202/initramfs-e5c.cpio.gz` `aff94d92…`
- `review-r47m-qseecomd-20261202/Image-r47m` `e1b813fd…`
- `msm_drm.ko` `0a608d6c…` (same E5c rebuild)
- `patches/0001-base-dtb-display-gpu-bindings.dts.patch` (E5c)
- `patches/0002-mdp-gcc-clock-revert.patch` (this delta)
- `review-dwc3-iommu-sol-20261201/r38-build/cmdline.txt` `7c6b20a4…`

## Commands

```sh
cd fx3_device_analysis/review-r47msg-display-stagec1-20261202
bash package.sh
```

`package.sh` runs `tools/build-dtb.sh` (decompile the base, verify the
byte-identical round trip, apply 0001 then 0002, compile, merge the
stock DTBO), rebuilds the initramfs with `msm_drm.ko` only, packs the
v2 boot image, then runs:

- `tools/verify-boot.py` → `payload-readback.txt`
- `tools/ramdisk-readback.py` → `work/rd/` for the DT gate
- `review-r47-qseecom-module-20261201/tools/offline-gate.py` →
  `logs/offline-gate.log`
- `tools/dt-gate.py` → `logs/dt-gate.log`

## Gates

`logs/dt-gate.log`: `RESULT PASS` (19 edits, D4 all MDP GCC clocks
resolve to registered clocks). `logs/offline-gate.log`: `RESULT PASS`
(69 modules, 4766 versions). `payload-readback.txt`: kernel, ramdisk
and DTB byte-identical, total `b23741e6…`.

## Run (pending)

`run-e5d-8t.sh` is the E5c runner with the E5d image name/hash and
`run-e5d-…` directory. It leaves `vendor.display.enable_null_display`
unset and captures `/proc/cmdline`, the dsi_display0 parameter,
`devices_deferred`, the display dmesg and composer/SF state. Not
executed yet: the 8T host was unreachable at push time.
