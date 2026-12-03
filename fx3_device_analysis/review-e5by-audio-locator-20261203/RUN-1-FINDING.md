# E5BY run 1: candidate never booted (first-stage bind suspect)

Image `ac577a2997095e9e7d185ef4af4e27e07047311c1e99c787816fe1f98f51b5cd`.
`fastboot boot` reported OKAY, but the candidate kernel never appeared
on ADB: 35 polls over ~40 s showed no `5.15.197`; when ADB came back it
was already stock #155 (`4.19.325-perf+`, boot_id `071530f1…`,
boot_completed=1). The phone rebooted from the RAM-booted candidate
back to stock on its own — consistent with an early (pre-ADB,
first-stage) boot failure, not with a late init/userspace problem.
No partition was written; the phone is healthy on stock.

## Evidence

- `run1/identity-pre.txt`: stock #155 `814c1186…`, boot_completed=1.
- `run1/fastboot-boot.txt`: `Sending 'boot.img' (82580 KB) OKAY`,
  `Booting OKAY`.
- `run1/identity-candidate.txt`: captured only `4.19.325-perf+`
  (stock) — the candidate never exposed ADB.
- `run1/image.sha256`: matches ALLOW_RUN.
- The overlay under test was a first-stage fstab file bind
  (`/fx3-init.target.rc -> /vendor/etc/init/hw/init.target.rc`,
  `ro,bind ... wait,nofail,first_stage_mount`, fstab.qcom line 46)
  plus the one-line `start vendor.pd_mapper` addition. The
  "no mapper start" degraded mode predicted in the package never got a
  chance: the whole image failed before ADB.

## Next

Hand back to the image builder with this finding: verify the packed
ramdisk's first-stage correctness (fs_mgr parsing/order of the new
fstab line vs the vendor mount, whether this fs_mgr build supports a
file bind with `first_stage_mount`, switch_root behavior), then either
fix the bind or switch to a mechanism that does not touch first-stage
mount (e.g. a ramdisk-root overlay rc imported without a vendor bind,
if this init build supports it). Rebuild under a new name (E5C0;
E5BZ is taken by the GPU stop5 build) and re-gate. Do not retry this
exact image on the device.

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`.
