# Audio + vibration runtime findings (2026-12-05, PEDM00 5.15)

## AMP-BUS AUDIO

- The amp-bus DTB fix works: both NXP amps bind on i2c bus 2:
  - `/sys/bus/i2c/devices/2-0034` `name=tfa98xx` `driver=tfa98xx`
  - `/sys/bus/i2c/devices/2-0035` `name=tfa98xx` `driver=tfa98xx`
- `tfa98xx_v6_dlkm` is loaded; the sound card is `kona-mtp-snd-card`;
  `tinyplay /data/local/tmp/aw8697/test-1k.wav` opens the PCM, plays and
  returns rc=0.
- No audible output. Relevant state: `/sys/module/tfa98xx_v6_dlkm/parameters/fw_name`
  is `tfa98xx.cnt`; the driver requests this firmware in `tfa98xx_v6.c:130`
  and `request_firmware_nowait()` at ~4346. The firmware file exists at
  `/odm/firmware/tfa98xx.cnt`, but no copy exists under `/vendor/firmware`
  or `/vendor/firmware_mnt/image`.
- Mixer route used for the test: `MI2S_RX Audio Mixer MultiMedia1 On Off`,
  `TERT_MI2S_RX_DL_HL Switch On`, `TERT_MI2S_RX Audio Mixer MultiMedia1 On Off`.
  `oplus,speaker-i2s-id` in DT is 2 (TERT_MI2S).
- No TFA98xx codec/mixer controls are visible in `tinymix`; the amp DAI is
  not linked into the card path or the firmware load failed. Need to confirm
  the firmware search path and the machine-driver DAI link.

## AW8697 VIBRATION

- Loading the packaged `aw8697.ko` fails:
  `aw8697: Unknown symbol shmem_aops (err -2)`
- `haptic_feedback.ko` loads (rc=0), but `aw8697.ko` cannot.
- A clean rebuild of the same source against the target 5.15 kernel fails at
  modpost with the same unresolved symbol:
  `ERROR: modpost: "shmem_aops" [haptic.ko] undefined!`
  `ERROR: modpost: "shmem_aops" [aw8697.ko] undefined!`
- The 5.15 kernel source has `EXPORT_SYMBOL(shmem_aops)` in `mm/shmem.c`, but
  the running KSU Image and its `Module.symvers` do not expose it; the packaged
  AW8697 module was built against a different symbol set.
- Therefore this is not a hardware/DT issue. It needs either:
  1. a kernel Image rebuild that actually exports `shmem_aops` (then rebuild
     the haptic modules against that kernel), or
  2. a haptic-source patch that removes the `shmem_aops` dependency.
- `haptic.ko` is deliberately not packaged (it shares the
  `awinic,aw8697_haptic` compatible and can win probe ordering).

## Evidence files

- `tfa-kmsg.txt`, `tfa-state.txt`
- `aw8697-rebuild.log`, `aw8697.usyms`
