# AW8697 haptic bus + module fix — combined offline candidate (2026-12-06)

## Result

**PASS (offline only).** A single candidate now carries the already-booted
audio stack (KSU v3.2.2 + KGSL ABI fix + amp-bus DTB + TFA firmware path), the
validated AW8697/haptic_feedback modules, and the `i2c@a8c000` DMA-property
removal that unblocks the haptic bus.

- Candidate:
  `/home/bruce/kernel_build/fx3_device_analysis/review-audio-20261205/haptic-bus-fix-20261206/boot-stage13-touch-neon4-ksu-v3.2.2-kgsl-abi-fix-ampbus-tfa-hapticbus.img`
- Size: `99217408` bytes (`1445888` bytes below the `100663296` cap)
- SHA-256: `758be13e9daadb0493966bc32c0dd12fd14af03f84113bd5257229d77518f56d`
- Base: audio candidate `694e954164bcbef32529470646e50b410693167898c5c6ce9c507a713b7a4d2d`
  (`98811904` bytes)
- Device access: **none**. Nothing was booted, flashed, pushed or written to a
  device.

## Why the haptic device never appeared

The modules are fine: on the audio candidate both `insmod` calls returned 0 and
the driver logged `[haptic_hv]start` / `aw8697 driver version v1.3.6`. The I2C
bus itself never probed:

```text
/sys/kernel/debug/devices_deferred:
  a8c000.i2c  platform: supplier a00000.qcom,gpi-dma not ready
```

- The raw DTB node `/soc/i2c@a8c000` carries:

  ```dts
  dmas = <0x2a8 0x00 0x03 0x03 0x40 0x00 0x2a8 0x01 0x03 0x03 0x40 0x00>;
  dma-names = "tx\0rx";
  ```

  `0x2a8` is `/soc/qcom,gpi-dma@a00000` (`gpi_dma1`), exactly the supplier in
  the deferred message.
- `CONFIG_QCOM_GPI_DMA` is **unset** in the target kernel
  (`.kernel-sources/e5-src/.config: # CONFIG_QCOM_GPI_DMA is not set`), so the
  supplier never probes and the GENI I2C driver waits forever.
- This is the same failure class the amp-bus candidate fixed for
  `i2c@884000` by deleting the same two properties.

## Fix

Only the two DMA properties were removed from `/soc/i2c@a8c000` in the raw
DTB; every other property and node is preserved. The stock DTBO is still
applied unchanged at boot: it enables `i2c@a8c000` (`status = "ok"`) and adds
the `aw8697_haptic@5A` client, and it does not re-add `dmas`/`dma-names`.

- Audio base DTB: `711e4c2aa3a3de8d9ece60ae0740a384f3b2185e3e9eff1af0521375a360189e`
- Candidate DTB: `891934a4a4a84839a5e0d9efd011654290de606cdc7b864e9c18e6c331fe0ccb`
  (`576050` bytes, 80 bytes smaller)
- Raw and DTBO-applied diffs are exactly the two deleted lines
  (`work/hapticbus-dtb.diff`, `work/hapticbus-effective.diff`).
- Effective tree validation: `/soc/i2c@a8c000` has `status = "ok"`, no direct
  DMA properties, all clocks/pinctrl/wrapper properties intact, and the
  `aw8697_haptic@5A` child with `compatible = "awinic,aw8697_haptic"`,
  `reg = <0x5a>`, `irq-gpio`, `reset-gpio`, `qcom,device_id = <0x341>` and
  `status = "ok"`.
- The amp-bus fix on `i2c@884000` remains present in both raw and effective
  trees (no direct DMA properties).

## Modules

The already-validated modules are added unchanged, order
`haptic_feedback.ko` then `aw8697.ko`; `haptic.ko` is deliberately absent
(same `awinic,aw8697_haptic` compatible, probe-order risk).

| Module | Size | SHA-256 | Undefined | Resolved | Unresolved | CRC mis. | `shmem` | Vermagic |
|---|---:|---|---:|---:|---:|---:|---:|---|
| `haptic_feedback.ko` | 336632 | `b7dca6895369078b5fa1efa9b9e0f5912fcfc2acb48b8f79785e5711d0b0bb83` | 41 | 42 | 0 | 0 | none | exact |
| `aw8697.ko` | 1477096 | `155c9111be2a4a40f0c0bfe439c0acba5f5a1d6392926a48706f79b22856d8b4` | 88 | 89 | 0 | 0 | none | exact |

`lib/modules/5.15/modules.load` gains `haptic_feedback.ko` then `aw8697.ko`;
`modules.dep` gains the matching two empty-dependency rows. Target vermagic:
`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`;
target `Module.symvers` is the running KSU set
`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`, and every
CRC matches.

## Preserved from the audio candidate

Validated by readback, not assumed:

- kernel/Image `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`
- `msm_kgsl.ko` `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`
- `tfa98xx-v6_dlkm.ko` `284c4b44831f04fb503818237649774b4903a90a411b2ab2f637e0ee585b8739`
- `/vendor/firmware/tfa98xx.cnt` `3fef1668c1c2e4f8b4b7068379c4395a64a4c43c5360ef2ba884dc66d9abc349`
  (3979 bytes)
- bootconfig firmware path
  `/vendor/firmware,/vendor/firmware_mnt/image,/odm/firmware` (payload
  byte-identical)
- second and recovery_dtbo sections empty

The base ramdisk CPIO has 160 records; the candidate has 162. Only
`modules.load`, `modules.dep` and the two new modules differ; all other CPIO
records are raw-byte-identical. The only boot-header differences are the
ramdisk-size and DTB-size fields.

## Runtime gate

Use `RUNTIME-CHECKLIST.md`. Expected on success:

1. `a8c000.i2c` is **not** in `/sys/kernel/debug/devices_deferred`;
2. an I2C adapter exists for `/soc/i2c@a8c000` (find it by OF path, the number
   is dynamic) and `5-005a` (`awinic,aw8697_haptic`, driver `aw8697`) probes;
3. `/dev/awinic_haptic` exists;
4. `/sys/class/leds/vibrator` exists and `device_id` is `833` (`0x341`);
5. a physical 200–300 ms vibration is felt via
   `cmd vibrator_manager synced 250` or `duration=240` + `activate=1`;
6. the amp-bus audio state and the camera service are unchanged (do not stop or
   restart camera).

## Unverified (offline)

- the `a8c000.i2c` adapter actually probes without the DMA supplier;
- the `aw8697` I2C client binds at `0x5a`, GPIO/IRQ and firmware load succeed;
- physical vibration and the 200–300 ms timing;
- absence of runtime regressions in touch, KSU, audio, camera, display.

## Constraints honored

No adb/fastboot/device access; no flashing or partition writes; no service
changes; no git push; one candidate only; the camera service is untouched.
