# boot-37 — ADFR `msm_drm.ko` with correct load order

## Role

You are packaging the already-built OPLUS-ADFR `msm_drm.ko` into a boot image so
the Find X3 can boot with ADFR enabled and be tested for the 120<->60 Hz garble.

## Verified facts

- Base image: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot36/boot-integrated-36-usb-pdphy-runtime-phandle.img`
  sha256 `e6036ad54c70cde784e83e9815535e0690bd650c171fcda9cfdff98e90052c00`,
  kernel `6f1c834c…`, 90,669,056 B, cap 100,663,296 B.
- Candidate module: `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/adfr-oplus-fix/out/msm_drm.ko`
  sha256 `0b0c6de8ce6ee7d888ad263c866ab8190fff995f7007b7ee6656e86bab8833c8`,
  stripped 5,899,008 B, vermagic exact,
  `depends: qcom_iommu_util,mem_buf_dev,pinctrl-msm,qcom-scm,device_info,boot_mode`.
- In the current ramdisk `lib/modules/5.15/modules.load`: `device_info.ko` is line
  26, **`msm_drm.ko` line 76**, **`boot_mode.ko` line 100** — so the new module
  would fail with unresolved `get_boot_mode` unless the order changes and
  `modules.dep` is updated.
- Ramdisk also carries `lib/modules/5.15/modules.dep`, `modules.alias`,
  `modules.softdep`; the packer helpers used by earlier boots are in
  `fx3_device_analysis/review-integrated-20261206/impl-probefix3/pack-integrated-probefix3.py`
  (`boot_parts`, `parse_cpio`, `cpio_record`, `split_footer`).
- Garble trigger captured live: Gallery GIF playback makes the framework switch
  `modeId 13` (timing@oplus_fhd_60, OA/TE0) <-> `modeId 0` (timing@sdc_fhd_120,
  SDC/TE1). Evidence in `bringup-20261207/display-garble-20261207/`.

## Task

1. Build `boot-37` from the boot-36 image, changing only:
   - replace `lib/modules/5.15/msm_drm.ko` with the candidate;
   - move `boot_mode.ko` before `msm_drm.ko` in `modules.load` (keep every other
     entry and order otherwise identical);
   - update `modules.dep` so `msm_drm.ko` lists
     `device_info.ko` and `boot_mode.ko` (plus its existing deps), and
     `boot_mode.ko` keeps its own deps; regenerate with depmod if feasible,
     otherwise hand-edit minimally and show the diff.
2. Keep kernel, DTB, cmdline, bootconfig footer and all other cpio entries
   byte-identical; validate that only the intended entries changed.
3. Offline gates: image < cap, boot SHA readback plan, `modinfo` of the packaged
   module from the ramdisk (vermagic/depends), `modules.load` order assertion,
   `modules.dep` contains the two deps, and a documented rollback to boot-36
   (`3aa16c3c…` is boot-34; the rollback image is boot-36 `e6036ad5…`).
4. Do **not** change DT/DTBO. ADFR may still resolve the TE switch as TP because
   the panel node lacks `h-sync-skew`/min-fps tables — that is expected and is
   measured on device, not fixed here.
5. Report the risk plainly: if `msm_drm.ko` fails to load there is no display.
   State exactly which gate proves the dependency order and what the on-device
   first boot check should be (`lsmod | grep msm_drm`, `dmesg | grep -i adfr`,
   `/sys/kernel/oplus_display`).

## Hard rules

- No device access, no flashing, no reboot, no `adb`; do not touch the live
  device.
- Do not modify `vendor`, `dtbo`, the kernel image, or any shared build tree.
- All new files under `fx3_device_analysis/bringup-20261207/boot37-adfr/`;
  never overwrite `boot33/`, `boot34/`, `boot35/`, `boot36/`.

## Deliverables

`bringup-20261207/boot37-adfr/`: `REPORT.md`, packer script, `validation.json`,
`SHA256SUMS`, `boot-integrated-37-adfr.img`, plus the `modules.load`/`modules.dep`
diffs and the offline validation log.
