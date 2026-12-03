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

## Root cause (from reserve5, 20261203)

Stock #155 has KernelSU (`/system/bin/su` works), so the 64 MB
`oplusreserve5` was dumped post-reset and parsed
(`run1/oplusreserve5-post-e5by.img`, `run1/parsed-reserve5/`,
2125 records). It contains the E5BY candidate boot:

- `Linux version 5.15.197-o-g5f6c469e916c-dirty`, `init first stage
  started!` at ~1.97 s.
- At ~3.57 s: `init: BlockDevInitializer::InitDevices:
  partition(s) not found in /sys, waiting for their uevent(s):
  fx3-init.target.rc` — this fs_mgr build treats the fstab *source
  field* as a block-device partition, so the file bind entry makes
  first-stage init wait forever for a uevent that can never arrive.
- No further `init:` lines through 13.35 s (kernel FX3SEL heartbeats
  continue); no panic in the log. The phone then rebooted to stock on
  its own.
- Side notes for the rebuild: init's comm is `init.stock`; two
  nonfatal WARN dumps (dma_heap `-EEXIST`, iommu alloc path) are
  unrelated to the hang.

Fix direction: drop the first-stage fstab bind entirely; use a
mechanism that adds no first-stage fstab entry (e.g. a ramdisk-root
overlay rc imported without a vendor bind, if this init build
supports it).

## Next (superseded by root cause above: drop the fstab bind, rebuild as E5C0)

Hand back to the image builder with this finding: verify the packed
ramdisk's first-stage correctness (fs_mgr parsing/order of the new
fstab line vs the vendor mount, whether this fs_mgr build supports a
file bind with `first_stage_mount`, switch_root behavior), then either
fix the bind or switch to a mechanism that does not touch first-stage
mount (e.g. a ramdisk-root overlay rc imported without a vendor bind,
if this init build supports it). Rebuild under a new name (E5C0;
E5BZ is taken by the GPU stop5 build) and re-gate. Do not retry
this image; the builder must verify first-stage ramdisk correctness
and rebuild under a new name (E5C0; E5BZ is the GPU stop5 build).

## Preserved

`run1/identity-pre.txt`, `run1/image.sha256`,
`run1/fastboot-boot.txt`, `run1/identity-candidate.txt`,
`run1/oplusreserve5-post-e5by.img` (64 MB, stock has KernelSU so `su`
works; git-ignored large binary, SHA-256
`c7dad981cd3b2b7ea4f7f01ff6ea9c6254e5ba813c39e5c38a6f44ecee387eb5`) and `run1/parsed-reserve5/` (2125 records, the candidate boot
with the first-stage hang).
