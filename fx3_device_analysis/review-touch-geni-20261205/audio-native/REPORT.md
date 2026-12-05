# Native Kernel Audio Port — Offline Delivery

**Build-only offline delivery. No device access, adb/fastboot, boot, or git commit was performed.**

## Summary

Replaced the userspace `/data/local/tmp/fx3_*` one-shot gates (and rejected auto-plant stopgap) with native kernel-side bring-up across the three owning 5.15 audio DLKMs, keeping stock ColorOS userspace HAL untouched. Full gap analysis is in [GAP-ANALYSIS.md](GAP-ANALYSIS.md).

### Kernel Module Changes (Rebuilt Against Pinned `vmlinux` `e301aa12...` with `-Werror`)

1. **`adsp_loader_dlkm.ko`** ([patches/01-adsp-loader-native-rproc.patch](patches/01-adsp-loader-native-rproc.patch))
   - Wired `adsp_load_fw()` (triggered when stock ColorOS `init` writes `1` to `/sys/kernel/boot_adsp/boot`) to mainline `remoteproc`: resolves `qcom,kona-adsp-pas` (`17300000.qcom,lpass`) via `of_find_compatible_node` + `of_find_device_by_node` + `device_find_child` (`remoteproc` class) and calls `rproc_boot(rproc)` with bounded delayed-work retries (1 s × 45) until `/vendor/firmware_mnt/image` is ready. Balanced `rproc_shutdown` + `rproc_put` on unload/remove.
2. **`q6_dlkm.ko`** ([patches/02-q6-apr-populator-no-gate.patch](patches/02-q6-apr-populator-no-gate.patch))
   - Removed `fx3_populate_gate` and the 150 s closed-fallback timeout from `dsp/q6-apr-compat.c`. `q6_audio_apr_populate_work()` polls `q6core_is_adsp_ready()` every 500 ms and calls `of_platform_populate(soc:qcom,msm-audio-apr)` immediately once ADSP APR core is ready.
3. **`bolero_cdc_dlkm.ko`** ([patches/03-bolero-native-child-work.patch](patches/03-bolero-native-child-work.patch))
   - Removed `fx3-phase.o`, the `of_platform_populate` kretprobe, and `fx3_bolero_gate`. Restored stock vendor 4.19 `bolero-cdc.c:1405` behavior: `schedule_work(&priv->bolero_add_child_devices_work)` directly in `bolero_probe()` and `cancel_work_sync()` in `bolero_remove()`.

## Validation Results (`validation.json`, `logs/native-audio-modules-build.log`, `logs/pack-validate.log`)

- **Strict build:** `-Werror`, zero warnings/errors; all 3 modules match exact vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- **ABI / `Module.symvers`:** 535/535 exported symbols preserved, `missing: []`, `crc_changed: []`.
- **Gate & stopgap audit:** `fx3_populate_gate` and `fx3_bolero_gate` absent from `modinfo`; `.fx3_audio_triggers_planted` absent from `/fx3-stage4-probe`.
- **Boot header & CPIO readback:** Android boot header v2, page size 4096, only `ramdisk_size` (offset 16) changed; kernel, DTB (`8f5378f8`), and 140-byte bootconfig footer (`87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`) byte-identical to base; CPIO delta strictly the 3 `.ko` modules.

| Image | Size (B) | SHA-256 | Kernel | DTB | Ramdisk (B) |
|---|---:|---|---|---|---|
| `boot-stage13-95c83605-audio-native.img` | 96,976,896 | `e684d1012f08350ecba8e44e5c430d249b723c9190f55a9068019a8bed8b8847` | `95c83605` (41,875,968 B) | `8f5378f8` (576,290 B) | 54,514,540 |
| `boot-stage6-94c4cc16-audio-native.img` | 96,841,728 | `84fccf62dd322e8dfa456b314b965f4634bbdd046d90269c52b36775312263b3` | `94c4cc16` (41,875,968 B) | `8f5378f8` (576,290 B) | 54,381,336 |

## Coordinator Boot & Verification Commands

Verify `/data/local/tmp/fx3_*` are **absent** on stock 4.19 (no manual triggers), then boot:
```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/audio-native/boot-stage13-95c83605-audio-native.img
# Stage6 control:
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/audio-native/boot-stage6-94c4cc16-audio-native.img
```

Verify native kernel bring-up:
```sh
getprop sys.boot_completed
getprop init.svc.bootanim
cat /proc/asound/cards
dmesg | grep -E 'FX3_NATIVE_AUDIO|FX3E5D9|kona-mtp-snd-card' | head -n 40
logcat -d -s SoundTriggerModule sound_trigger_hw | head -n 40
```
Expected: `FX3_NATIVE_AUDIO adsp_boot_store` → `adsp_loader rproc_boot ok` → `FX3E5D9 populate_enter adsp_up=1` → `FX3_NATIVE_AUDIO bolero_probe queued child devices` → `kona-mtp-snd-card` in `/proc/asound/cards`, `SoundTriggerModule` without `-19`, and `sys.boot_completed=1`.
