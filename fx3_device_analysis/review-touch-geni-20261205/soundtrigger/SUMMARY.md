# SoundTrigger boot stall — investigation state

Date: 2026-12-05 ~10:30 local

## Symptom

5.15 candidate boots the kernel but Android stalls at bootanim;
`sys.boot_completed` stays empty. system_server:
`SoundTriggerModule: Failed to init SoundTriggerHal`,
`HalException: getProperties_2_3 (code -19)`, at
`SoundTriggerMiddlewareService$Lifecycle.onStart` /
`SystemServer.startOtherServices`. `lshal` shows the vendor
soundtrigger 2.0/2.1/2.2/2.3 services (no 3.0). No
`audio_extn_sound_trigger` / `soundtrigger:` audio-HAL lines in the
failing boots.

## What was tried / observed

- **Stage6 image** (kernel 94c4cc16, stage6 ramdisk 54,446,540 B, original
  DTB 8f5378f8; sha 4ca8cc64): reached `boot_completed=1` and full ColorOS
  UI yesterday (`slice-battery-stage6/run1/`; its logcat shows working
  `audio_extn_sound_trigger` updates). The **same image today** stalls with
  the same `getProperties_2_3 -19` failure.
- **Cold boot**: user fully powered off, entered bootloader, coordinator
  `fastboot boot` the stage6 image. Still `boot_completed` empty and the
  same SoundTrigger failure. Warm-boot/ADSP cold-state is not sufficient.
- **/data/vendor/audio** had 0-byte `acdbdata/delta/*.acdbdelta` (mtime
  1970) and a 1-byte `spk_mute_state.bin`. Backed up to
  `/data/local/tmp/audio-backup-20261205`, cleared; the HAL recreated the
  empty deltas at 10:21; no change.
- `/data/misc/audio` does not exist. The only `/data/adb/modules` entry is
  `cos17_boot_adbd_5555` (adb, not audio).
- **Stock 4.19 control** (phone currently booted): `logcat -d -s
  SoundTriggerModule` is empty (no failure), `lshal` shows 2.0-2.3,
  `boot_completed=1`. The vendor HAL succeeds on stock 4.19.
- Bisect A (95c83605 + luna2 DTB + stage13 ramdisk) boots 5.15 and stalls
  the same way; i2c absent (expected). Bisect B (luna3 kernel + original
  DTB) was pushed but the fastboot wait did not complete; it is still
  pending. luna2/luna3 themselves are a separate kernel-crash issue
  (XBL minidump ~48-49 s).

## Leading hypothesis

The 5.15 kernel's ADSP/soundtrigger interface (`adsp_loader`/`q6`/`apr`/
`msm_soundtrigger`/subsys; vendor 4.19 modules loaded with the module
bypass) is not bringing up the vendor HAL soundtrigger, so `getProperties`
returns -19 and system_server stalls in `startOtherServices`. The stage6
success yesterday may reflect a different ADSP firmware/loader state; the
same image now fails even cold. `/data` audio calibration is not the cause.

## Delegated analysis

- Antigravity Gemini 4 Neon (`thought_level=medium`), task
  `node:delegated-task:...2265ca21...`, desk-only:
  [Find X3 SoundTrigger boot stall analysis (Neon 4 Medium)](t3-thread://v2/5345ece3-e892-4acd-ba14-3da70988e589/thread:delegated-task:command%3Amcp%3A9794299a-0fa8-4505-bb5a-495accb78c8d%3Adelegate-task%3A2265ca21-a26c-41b3-9dcb-b4fc1433bab5)
- Asked: rank causes (ADSP/soundtrigger interface vs /data vs framework/HAL
  mismatch vs red herring), explain the stage6 yesterday-vs-today
  contradiction, give the single discriminating test and the fix direction.

## Operational state

- Phone: stock 4.19, `boot_completed=1` (safe recovery path).
- 8T bridge: ~38%, not charging; 3-minute screen-wake automation
  `aut_243cca7640019PC3mTpRA3Pasw` is active.
- Touch bisect B and the i2c/touch work wait for the SoundTrigger analysis.
