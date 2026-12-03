# v2.1 bounded first-boot checklist

Offline package only. This checklist is for the separately authorized device run; no phone was accessed while building v2.1. Keep one image run and preserve every first capture.

## Before boot

- Confirm device serial, model PEDM00, boot slot, and stock build. Use a unique host output directory and start continuous captures before the W0 pull.
- Remove any stale trigger before boot so this is a true start-OFF baseline: `adb -s "$SERIAL" shell 'rm -f /data/local/tmp/fx3_adsp_start'`. Confirm the path is absent. The helper only accepts the exact regular-file contents `start` followed by one newline (`start\n`).
- Start `/dev/kmsg` capture as the first successful ADB action and leave it running through W3: `adb -s "$SERIAL" shell cat /dev/kmsg > "$OUT/kmsg-stream.txt" 2>&1`. Preserve this raw stream; do not truncate or replace it.

## W0 and W1: start remains OFF

- **W0, first ADB around T+7–10s:** capture identity, `cat /proc/uptime`, `cat /proc/sys/kernel/random/boot_id`, `dmesg | head -60`, full `dmesg`, `getprop sys.boot_completed`, remoteproc name/state/firmware, PAS and q6v5 trace attributes, and `cat /dev/fx3-e5bq-diag.txt`. Save raw command output.
- **W1, T+20s, before the trigger:** repeat uptime, boot ID, remoteproc/PAS/q6v5, firmware path, audio card/PCM, APR/rpmsg/audio platform device, display state/KGSL fault count, boot-completed, and helper diag captures. Copy the current diag file to the host. Confirm the W0/W1 captures show `start_result=not_sent` and no `start_write_enter` marker.
- Only after the W1 files are closed and hashed, create the one-shot trigger: `adb -s "$SERIAL" shell "printf 'start\\n' > /data/local/tmp/fx3_adsp_start"`. The helper consumes and unlinks this file before attempting the write. Do not recreate it. The trigger poll runs every 100 ms and closes at T+44s; missing or unmounted `/data` produces a safe-baseline timeout with no start attempt.

## W2 and W3: observe the single attempt

- **W2, T+85s:** capture uptime, boot ID, `boot_completed`, helper diag file, remoteproc state and firmware, PAS/q6v5 traces, audio cards/PCM, display state/fault count, relevant processes (`system_server`, `audioserver`, SoundTrigger, `pd-mapper`, `adsprpcd`, `bootanim`), audio/SoundTrigger HAL listing, full logcat, and a dmesg snapshot. Copy every snapshot to a new host file; retain the continuous kmsg stream.
- **W3, T+165s:** repeat W2 and copy the final helper diag file. This remains 15 seconds before the 180-second watchdog deadline. A responsive-shell reboot may be performed only under the run's authorization; otherwise preserve the run and wait for the watchdog. USB enumeration alone is not proof that shell is responsive.
- Before any reboot or recovery action, capture the final available `kmsg-stream.txt`, logcat, dmesg, and helper diag. Hash the host copies and preserve the original first-run files unchanged.

## After recovery: pstore and reserve evidence

- Record post-recovery device identity and build before interpreting logs. Copy every available `/sys/fs/pstore/*` entry individually to the host; preserve names and raw bytes, then hash them.
- Capture the reserve partition device mapping before reading: `adb -s "$SERIAL" shell 'ls -l /dev/block/by-name/oplusreserve2 /dev/block/by-name/oplusreserve5 /dev/block/bootdevice/by-name/oplusreserve2 /dev/block/bootdevice/by-name/oplusreserve5 2>&1'`.
- With the device's authorized root shell, read `oplusreserve2` and `oplusreserve5` to unique `/data/local/tmp` files, compute on-device SHA-256, then `adb pull` each raw file to the host and verify the hashes. Never overwrite an earlier dump. Record exact partition path, byte count, host hash, and boot identity.
- Validate reserve5 geometry, boot-count chronology, slot/release, and active-record boundary before searching strings. Correlate `FX3SEL E5D9V21`, watchdog, `start_trigger`, `start_write_enter`, `start_write_rc`, `q6v5_pas`, `adsp.mdt`, MBA/PAS, APR/populate, lockup, panic, Oops, BUG, and call-trace markers. A stale slot or missing panic text is not evidence that the current boot did not hang.
