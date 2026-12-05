# SoundTrigger / ADSP One-Shot Trigger Fix — Offline Delivery

**Build-only offline delivery. No device access, adb/fastboot, boot, or git commit was performed.**

## Mechanism & Design Choice

Instead of deleting the kernel/ramdisk bring-up safety latches (`fx3_populate_gate` in `q6_dlkm.ko`, `fx3_adsp_start`/`fx3_populate_start` in `fx3-drm-test`, `fx3_bolero_release` in `init`), we re-plant the three one-shot trigger files automatically **once per boot** from `/fx3-stage4-probe` (`plant_audio_triggers()`, called right after `guard_capacity()` in `sample()`).

Why `/fx3-stage4-probe` instead of `fx3-persist.sh`:
- In stage13, `stage4-probe.c:529` execs `/data/local/tmp/fx3log/capture.sh` (a `/data`-resident file), not `/fx3-persist.sh` from the ramdisk.
- `/fx3-stage4-probe` is a self-contained static AArch64 binary inside the ramdisk on **both** stage13 and stage6, already runs as root inside PID 1's live mount namespace every **5 s** (`PROGRESS_INTERVAL_MS=5000`), and requires no pre-existing files on `/data`.

### Timing & Race Safety
- `/data/local/tmp` is mounted by ~10 s (`reserve6-report.json` shows `fx3_bolero_release` consumed at t=10.17 s).
- On the first 5 s tick after `/data/local/tmp` is available (~10–15 s), `plant_audio_triggers()` atomically writes `.tmp` + `rename()` for any missing trigger file:
  - `/data/local/tmp/fx3_adsp_start` = `start\n` (6 B; `fx3-drm-test` poll deadline **44 s** → ~30 s margin)
  - `/data/local/tmp/fx3_populate_start` = `populate\n` (9 B; `fx3-drm-test` poll deadline **~134 s** → ~120 s margin)
  - `/data/local/tmp/fx3_bolero_release` = `release\n` (8 B; `init`'s `bolero_release_child` polls indefinitely every 100 ms until `fx3_bolero_gate` reads `armed`)
- A RAM-only tmpfs sentinel `/dev/.fx3_audio_triggers_planted` (cleared automatically on every reboot) guarantees planting runs **at most once per boot**, so the downstream consumers still unlink all three files cleanly and they do not get recreated later in the same boot.
- Progress telemetry emits `audio_trig=no_data` (pre-mount), `audio_trig=planted_3` (planted), `audio_trig=done` (subsequent ticks), or `audio_trig=errno_<N>` (retries on next tick without setting the sentinel).

## Deliverables & Validation

All three images passed readback validation (`validation.json`, `build.log`) and `sha256sum -c SHA256SUMS`:
- Android boot header v2, page size 4096, `second_size=0`, header byte-identical to base except `ramdisk_size` (offset 16).
- Kernel, DTB, and 140-byte bootconfig footer (`87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c`) are byte-identical to their bases.
- CPIO delta is strictly `changed: ["fx3-stage4-probe"]`, `added: []`, `removed: []`, member order preserved.

| Image | Size (B) | SHA-256 | Kernel | DTB | Ramdisk (B) |
|---|---:|---|---|---|---|
| `boot-stage13-95c83605-soundtrigger-fix.img` | 97,042,432 | `2ff4167b3a7719764401193dbb77264e5a048771b656851b78bb08ecbc0a02f4` | `95c83605` (41,875,968 B) | `8f5378f8` orig (576,290 B) | 54,582,132 |
| `boot-bisect-A-soundtrigger-fix.img` | 97,042,432 | `7cc32db7e61ed2847506ff1565a120137db18d7aa0cdfb9d8aa558f9609da7a9` | `95c83605` (41,875,968 B) | `df2c98dc` luna2 (574,690 B) | 54,582,132 |
| `boot-stage6-94c4cc16-soundtrigger-fix.img` | 96,907,264 | `2d83b75000339a1413b901e7a68a71b6d612b75c71ef0788547e1a0974706faa` | `94c4cc16` (41,875,968 B) | `8f5378f8` orig (576,290 B) | 54,447,808 |

### Files Saved in This Directory
- `stage4-probe-stage13.patch`, `stage4-probe-stage6.patch` — unified diffs against stage13/stage6 baselines
- `src/stage4-probe-stage13.c`, `src/stage4-probe-stage6.c`, `src/fx3-stage4-probe-stage13`, `src/fx3-stage4-probe-stage6`
- `build-and-validate.py`, `build.log`, `validation.json`, `SHA256SUMS`

## Coordinator Boot & Verification Commands

Before booting, confirm `/data/local/tmp/fx3_*` are **absent** (do not plant manually):
```sh
ls -la /data/local/tmp/fx3_adsp_start /data/local/tmp/fx3_populate_start /data/local/tmp/fx3_bolero_release
```

Boot the stage13 touch baseline (or stage6 control / bisect-A):
```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/soundtrigger-fix/boot-stage13-95c83605-soundtrigger-fix.img
# Control (stage6):
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/soundtrigger-fix/boot-stage6-94c4cc16-soundtrigger-fix.img
# Bisect-A (kernel 95c83605 + luna2 DTB):
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-touch-geni-20261205/soundtrigger-fix/boot-bisect-A-soundtrigger-fix.img
```

Post-boot verification checks:
```sh
getprop sys.boot_completed
getprop init.svc.bootanim
cat /proc/asound/cards
ls -la /dev/.fx3_audio_triggers_planted /data/local/tmp/fx3_*
dmesg | grep -E 'E5D9V22|FX3E5D9|FX3V211|kona-mtp-snd-card' | head -n 40
logcat -d -s SoundTriggerModule sound_trigger_hw | head -n 40
```
Expected: `sys.boot_completed=1`, `init.svc.bootanim=stopped`, `kona-mtp-snd-card` in `/proc/asound/cards`, `/dev/.fx3_audio_triggers_planted` present, all three `/data/local/tmp/fx3_*` triggers consumed/unlinked, and no `getProperties_2_3` `-19` error in `SoundTriggerModule`.
