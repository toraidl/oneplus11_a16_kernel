# Android first-stage audit input freeze (2026-11-30)

Read-only freeze taken from stock `7f95dee9` while the device was idle.
The large input tree stays local and is ignored by git:
`fx3_device_analysis/android-firststage-inputs-20261130/`.
Hashes are pinned in `input-sha256.txt`; device/build provenance is in
`provenance.json`.

## Frozen inputs

| item | path | files | bytes |
|---|---|---:|---:|
| vendor modules | `vendor/lib/modules` | 45 | 34,717,268 |
| vendor SELinux | `vendor/etc/selinux` | 13 | 4,928,661 |
| system SELinux | `system/etc/selinux` | 29 | 4,881,863 |
| configs | `configs/stock-config.gz`, `configs/dist-kernel.config` | 2 | 231,190 |
| meta | `meta/` (vendor_meta rc/fstab/build.prop + getprop) | 9 | 264,774 |

Device: PEDM00/OP4E5D, Android 17, build
`C.3601857-f47121-f4775e`, fingerprint
`OnePlus/PEDM00/OP4E5D:17/CP2A.260605.016/C.3601857-f47121-f4775e:user/release-keys`,
SELinux Enforcing, kernel `4.19.325-perf+ #155`.

## Not frozen

- super/system/vendor/product logical images (multi-GB; not needed for the
  four text lines)
- vendor_boot/first-stage ramdisk binary (init binary behavior remains
  UNKNOWN; rc/fstab text is available)
- full stock boot dmesg (not needed for the text audit)

## Boundaries

- vendor modules are stock 4.19; vermagic/module_layout will not match 5.15.
- SELinux CIL is stock userspace policy, not a 5.15 kernel policy.
- The audit produces a gap matrix, not a boot candidate.
