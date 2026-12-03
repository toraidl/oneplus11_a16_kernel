# E5BM run 1: stop_stage=9 still hard-hangs before ADB

Image `01714aba2c37c525603d0aafb33fcc799d9b4c65f1502cc994072212b46f6f09`.
On stock #155, `/data/local/tmp/fx3_kgsl_stage` was set to `9` and read
back as `9`, then the image was booted with a single `fastboot boot`.
No ADB appeared at 22 s, 30 s or 75 s; fastboot was also absent. The
E5BM `+60 s` `emergency_restart()` watchdog did not return the phone.
The phone requires a physical force reset. No partition was written.

## What this means

`stop_stage=9` is supposed to return `-EIO` cleanly before
`zap_mdt_load`, keeping ADB alive. The fact that the phone still
hard-wedged means one of:

1. the helper did not apply `/data/local/tmp/fx3_kgsl_stage=9` before
   SurfaceFlinger's first KGSL open at about 14 s (a `/data` mount race),
   so the full run reached the zap/SCM stage; or
2. the hang occurs before stage 9, i.e. in stages 1-8 (GMU GDSC/clks,
   firmware load, GMU device start, PDC/RSC, HFI, MMU/OOB, or
   `a6xx_start`/RB/CP init); or
3. the watchdog could not run because the CPU was wedged with IRQs
   disabled, or it armed after the hang.

The pstore/ramoops console should contain the `pr_emerg` markers
(`FX3_KGSL: stage N ENTER/EXIT/STOP`, `FX3_KGSL: first_boot ENTER`) and
the last one identifies the stage. The phone was not reset before the
5-minute capture window expired, so pstore is still pending.

## Next

- Physical reset to stock #155, then capture `/sys/fs/pstore` before it
  is overwritten.
- Do not run another GPU image until the last `FX3_KGSL` stage is known.
- If the last marker is `first_boot ENTER` with no stage, the helper did
  not apply stop_stage or the hang is in stage 1; if it is stage 8, the
  hang is GPU start/RB/CP init (NOC/MMIO), not the zap SMC; if it is
  stage 9/10, the zap/SCM path is confirmed.
- The audio E5BN (FastRPC 0x20c/audio PD) is the higher-value next
  device run; the GPU path is paused.

## Preserved

Package: `review-e5bm-display-kgsl-stage-20261203/` (commit `a8df0ac63`).
The stage file remains `9` on `/data/local/tmp`; reset it to `0` before
any future full-GPU run. No runner was used; the manual boot consumed no
attempt marker.
