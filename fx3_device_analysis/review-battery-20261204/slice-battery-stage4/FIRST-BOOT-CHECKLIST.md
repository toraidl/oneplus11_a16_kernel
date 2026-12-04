# Stage 4 first boot

## Before the reviewed temporary boot

1. Run `sha256sum -c SHA256SUMS` and `./verify.sh` from this slice. The one-shot candidate is `2d59ad5fe2e60a7d96c8adbe91edd43a722bf418df268a1c1398e34da9092ae1`. Check the current run approval, the existing STOP state and the return path to stock #155. Create a fresh host capture directory.
2. Identify the USB target by serial `7f95dee9`, model `PEDM00`, project `OP4E5D`, and SoC `kona`. Record stock build, slot, kernel, boot ID, UTC and the 8T outer transport. Verify the 8T endpoint and the inner serial with the outer and inner `adb devices -l`. Record the pre-boot reserve5 tail and verify the partition's 64 MiB geometry while on stock.
3. Plant these controls together in the verified PEDM00 stock root shell.

   ```sh
   cd /data/local/tmp || exit 1
   printf 'start\n' > fx3_adsp_start
   printf 'populate\n' > fx3_populate_start
   printf 'release\n' > fx3_bolero_release
   wc -c fx3_adsp_start fx3_populate_start fx3_bolero_release
   ```

   The byte counts must be **6 / 9 / 8** in that order. Record any pre-existing watchdog override or the expected 900-second default.
4. Start the outer USB and ADB sampling before the transition. Verify the serial at the fastboot hop, then run the single approved `fastboot -s 7f95dee9 boot boot.img` from the hop that owns the USB connection, using the verified image at that hop. Record command output, exit status and UTC. Keep the OTG wiring and 8T capture endpoint fixed during the observation.

## Capture through the OnePlus 8T

Set `OUTER` to the verified 8T ADB serial or endpoint and `CAPTURE` to the fresh host directory. The inner ADB path below is the recorded 8T layout. Verify it during the preflight.

```bash
A=/home/bruce/android-sdk/platform-tools/adb
B=/data/adb/modules/adb-ndk/system/bin/adb
S=7f95dee9
hop() { "$A" -s "$OUTER" shell -T "su -c '$B -s $S $*'"; }

# Run this from the host before the fastboot transition.
(
  for ((i=0; i<200; i++)); do
    start=$SECONDS
    date -u +%FT%TZ
    timeout 4 "$A" -s "$OUTER" shell -T "su -c 'lsusb; $B devices -l'"
    printf 'poll_rc=%s\n' "$?"
    delay=$((5 - (SECONDS - start)))
    if ((delay > 0)); then sleep "$delay"; fi
  done
) >"$CAPTURE/otg-usb-adb.txt" 2>&1 &
```

Start the streams as soon as candidate transport appears after the fastboot transition. Record the first responding boot ID, `uname -r`, uptime and UTC to anchor them to the same candidate. Explicitly close the captures on stock recovery so stock output stays distinguishable. Verify read permissions and the `dmesg -w` capability first and preserve any command denial.

```bash
(
  hop logcat -b all -v epoch
  printf 'logcat_rc=%s\n' "$?" >&2
) >"$CAPTURE/candidate-logcat.txt" 2>"$CAPTURE/candidate-logcat.err" &
(
  hop shell dmesg -w
  printf 'dmesg_rc=%s\n' "$?" >&2
) >"$CAPTURE/candidate-kmsg.txt" 2>"$CAPTURE/candidate-kmsg.err" &
```

- While ADB responds, snapshot `sys.boot_completed`, `init.svc.adbd`, `init.svc.bootanim`, `sys.usb.config`, `sys.usb.state`, UDC and role, battery capacity/status, and `/proc/asound/cards`. Capture the first camera tombstone if the provider fails. Save detector values and `FX3ST4 lockup_config` if readable.
- Around 215 s, align the 8T poll, candidate uptime, screen response, `system_server` and SystemUI, and log or property progression. USB enumeration with no ADB focuses attention on gadget functions, adbd or transport. Continued same-boot progress after de-enumeration establishes that the system kept running. A common cutoff across physical response, both higher-level streams and reserve evidence supports a broader stall.
- If the screen freezes or the connection drops, record the last visible frame, UTC, one short power-button observation if authorized, and any automatic reboot. When possible, preserve evidence across the 60-second hung-task threshold and the configured 20-second panic reboot delay. Watch for the first panic, hung task, soft lockup, RCU stall or SWT banner. Preserve the first attempt and use the established stock #155 recovery procedure.

## Harvest on stock

Once the device returns to the verified stock #155, confirm identity again and save the tail and any retained pstore before another candidate boot. Keep stdout binary and archive stderr and the command status. The read covers exactly the last 2 MiB of the confirmed 64 MiB partition.

```bash
"$A" -s "$OUTER" exec-out \
  "su -c \"$B -s $S exec-out su -c 'dd if=/dev/block/by-name/oplusreserve5 bs=4096 skip=15872 count=512'\"" \
  >"$CAPTURE/reserve5.tail.bin" 2>"$CAPTURE/reserve5.err"
read_rc=$?
printf 'reserve_read_rc=%s\n' "$read_rc" >>"$CAPTURE/reserve5.err"
test "$read_rc" -eq 0 || exit 1
test "$(stat -c %s "$CAPTURE/reserve5.tail.bin")" -eq 2097152 || exit 1
sha256sum "$CAPTURE/reserve5.tail.bin" >"$CAPTURE/reserve5.tail.sha256"
python3 -B tools/parse_reserve5_stage4.py "$CAPTURE/reserve5.tail.bin" --outdir "$CAPTURE/decoded"
```

Validate boot magic, CRC and sequence before correlating `lockup_config`, outer heartbeat `t_ms`, main-ring cutoff, progress checkpoints and both `last_known` pages. The newest frame's own timestamp is distinct from the three kmsg timestamps and the older property sample. If the main header tore, independently establish the boot identity before trusting a recovered page. Report any pending capture gaps and attach the untouched first-run logs.
