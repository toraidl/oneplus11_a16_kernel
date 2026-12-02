# E5BL run 1: boot reaches the GPU-open window, then hangs

Image `db60ae110e512c47f6eaf2f337d86528a630490a7463fd0895d3c5e72c6b4b43`.
Single manual observation boot on `7f95dee9`; kernel
`5.15.197-o-g5f6c469e916c-dirty` was up at 7.7 s uptime. ADB disappeared
before the next query (roughly 16-20 s), and neither ADB nor fastboot
was visible afterwards. The phone is hung and requires a physical
force reset; no partition was written, so a reset returns to stock #155.
Device USB is unavailable to the coordinator until about 09:00 local.

## What was captured before the loss

```
uname -r = 5.15.197-o-g5f6c469e916c-dirty
uptime   = 7.71 s
```

No `/dev/kgsl-3d0`, dmesg, pstore or optical report was captured. The
last successful interaction was the boot-time `adb shell` at 7.7 s;
the next command at about 16 s returned `device not found`.

## Why this run existed

E5BH's BootAnimation frames were all zero because Adreno-GSL logged
`open(/dev/kgsl-3d0) failed: errno 2` and stubbed the GPU
(`gsl_library_open: Device open failed, stub the gpu`). E5at's CPU colour
bars were visible, so the panel/DSI path is sound. E5BL adds:

- the E5BJ DTB GPU nodes: `qcom,iova-width = <49>` on both GPU TBUs,
  no `l3_vote` clock, no GMU AOP mbox, full GPU-node parity with E5e;
- `msm_kgsl.ko` rebuilt with the E5e provider-stub patch (LLCC, DCVS,
  mem_buf, minidump imports removed) so `adreno_probe_llcc` cannot defer
  forever on the stock `qcom,llcc-v2` node;
- `firmware_class.path=/vendor/firmware,/vendor/firmware_mnt/image` in
  `extra_cmdline`, parsed at kernel `t=0` before SurfaceFlinger's first
  kgsl open.

The boot reached the normal 14.4 s display enable and SurfaceFlinger
start window. The hang is therefore after the panel/DSI path and at or
near the first KGSL open/start, not at the earlier DSI enable.

## Leading hypotheses to separate at 09:00

1. **zap shader / TEE / SCM**: the E5e report explicitly warned to verify
   TEE separately; an in-flight SMC hang has already been seen on this
   platform (E5BE). The zap shader load is a prime suspect.
2. **GMU firmware / HFI start**: `a650_gmu.bin` load or GMU boot waiting
   on the removed AOP channel. The E5e candidate removed the GMU AOP
   mailbox; the driver treats it as optional, but the firmware may not.
3. **GPU SMMU/TBU attach**: iova-width 49 and the TBU/IOMMU bind, though
   this would normally fail with an error rather than wedge.
4. **Provider stubs**: LLCC/DCVS/mem_buf/minidump imports removed; a
   stubbed path could spin, but the ABI gate shows only the intended
   providers removed.

## Next at 09:00

1. Force reset, confirm stock #155 and `sys.boot_completed=1`.
2. Pull `/sys/fs/pstore` (ramoops console and any oops/panic) before it
   is overwritten; find the last KGSL/GMU/zap/SCM print.
3. Only then decide between a staged KGSL probe with a boot watchdog and
   a different GPU start strategy. Do not rerun E5BL without a watchdog.

## Preserved

Image and package: `review-e5bl-display-gpu2-20261203/` (committed
`d72ff0535`). The boot used the manual `fastboot boot` path; no runner
and no attempt marker were consumed. E5BK (Q6 retry, watchdog) is ready
for the next device session.
