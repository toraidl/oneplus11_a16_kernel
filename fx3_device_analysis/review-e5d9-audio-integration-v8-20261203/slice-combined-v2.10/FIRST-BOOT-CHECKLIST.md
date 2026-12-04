# v2.10 first-boot capture checklist: sysctl arming + head-keep (diagnostic only)

Offline plan only. The image has not been booted. One temporary boot is planned;
no flashing, slot change, vbmeta/verity change, data wipe, or second attempt.
Preserve every first capture in a new run directory and never overwrite it.

Candidate: `boot.img`, SHA-256
`0c220fd4a9d41b1f0ca32a1847c338b0f50189543032455c15dcd69bad29a004`
(95,895,552 bytes). Only the ramdisk `/init` differs from v2.9
(`69adcddd…`), which stays in `../slice-combined-v2.9/`. v2.10 has NO
populate fix. It arms kernel stall reporters and keeps kmsg after populate.
Expect the wedge to reproduce; the purpose of this boot is the stack dump.

## Before touching the device

1. Run `./verify.sh` in this directory and record its final PASS and the
   output hash. Confirm the image hash above.
2. Prepare a new host capture directory. Record UTC time, host fastboot/ADB
   versions, expected device serial `7f95dee9`, PEDM00 / SM8250, stock build
   #155, active slot, and the stock recovery path. Reconfirm serial, model and
   build on the connected phone before proceeding.
3. On the stock #155 boot, confirm `/data` is writable and remove any stale
   trigger files. Pre-plant **both** triggers with atomic renames, matching the
   successful run4 method:

   ```sh
   adb -s 7f95dee9 shell su -c 'set -e
     rm -f /data/local/tmp/fx3_adsp_start /data/local/tmp/fx3_populate_start
     printf "start\n" > /data/local/tmp/.fx3_adsp_start.tmp
     mv /data/local/tmp/.fx3_adsp_start.tmp /data/local/tmp/fx3_adsp_start
     printf "populate\n" > /data/local/tmp/.fx3_populate_start.tmp
     mv /data/local/tmp/.fx3_populate_start.tmp /data/local/tmp/fx3_populate_start
     wc -c /data/local/tmp/fx3_adsp_start /data/local/tmp/fx3_populate_start
     od -An -tx1 /data/local/tmp/fx3_adsp_start
     od -An -tx1 /data/local/tmp/fx3_populate_start'
   ```

   Require `6` bytes (`start\n`, hex `73 74 61 72 74 0a`) and `9` bytes
   (`populate\n`, hex `70 6f 70 75 6c 61 74 65 0a`). Save the output and hash
   it. Do not recreate either file after boot starts.
4. Record stock `boot_completed=1`, boot ID, `/proc/uptime`, full `dmesg`,
   `logcat -b kernel`, firmware and ADSP state, `/proc/asound/cards`, APR
   sysfs, and a read-only listing of `/dev/block/by-name/*reserve5`. The stock
   partition is named `oplusreserve5`; record any candidate-side alias too.
5. Confirm exactly one temporary boot is planned and the tested recovery path
   remains available. Keep the candidate file hash in the capture directory.

## One temporary boot and host capture

Boot the exact file once from the bootloader with `fastboot boot`; do not
flash it. Start host-side dense `dmesg` snapshots immediately:

```sh
for i in $(seq -w 1 120); do
  adb -s 7f95dee9 exec-out dmesg \
    > "RUN_DIR/dmesg-$i.txt" 2> "RUN_DIR/dmesg-$i.err"
  sleep 0.25
done
```

Use the real new run-directory path in place of `RUN_DIR`. Save and hash every
snapshot, including empty or error outputs. Do not stop at the first ADB error.
The snapshot count is 120 (about 30 s) to cover the 20 s softlockup window
after the stall. Extend the loop if the device is still reachable after it ends.

## What to expect, in order

Look for these in `dmesg` (the kmsg text includes `[ seconds.micro]`
timestamps). Check the order first, then the content.

| Order | Line or event | Meaning |
|---|---|---|
| 1 | `FX3E5D10 sysctl_confirm proc_wait_ms=N proc=mounted hung_task_timeout_secs=10 w=0 rb=10 hung_task_all_cpu_backtrace=1 w=0 rb=1 softlockup_all_cpu_backtrace=1 w=0 rb=1 hung_task_panic=ro w=- rb=0` | Arming succeeded. Its timestamp must be **earlier** than step 2. |
| 2 | `FX3E5D9 populate_enter` | Latch opens. Kmsg after this line feeds the checkpoint ring and head file. |
| 3 | per-child `q6core_child_enter` / `_exit` lines | Populate walk, as in v2.9. The last enter without an exit names the stalled child. |
| 4 | `INFO: task <name>:<pid> blocked for more than 10 seconds.` | khungtaskd found a D-state task. It checks every 10 s, so this appears 10 to 20 s after the task blocked. |
| 5 | `Tainted:` line, `task:<name> state:D stack:` and `Call trace:` | Stack of the blocked task. |
| 6 | `Sending NMI from CPU …` and `NMI backtrace for cpu N` (repeated) | All-CPU backtrace, from `hung_task_all_cpu_backtrace=1`. |
| 7 | `watchdog: BUG: soft lockup - CPU#N stuck for ~22s!` plus per-CPU backtraces | A CPU stayed in the kernel for about 20 s with IRQs enabled (`softlockup_all_cpu_backtrace=1`). |
| 8 | `kmsg_head_full` line | The 512 KiB head file is full. Records after it exist only in dmesg. |

Outcomes:

- **Stack lines appear (steps 4 to 7).** Preserve all snapshots. Save the first
  `INFO: task` line, the full stack, and every `NMI backtrace` block. Name the
  blocked task and the CPU that was not scheduling.
- **Nothing after step 3.** The stall is probably an IRQ-disabled spin, which
  no reporter here covers (`CONFIG_HARDLOCKUP_DETECTOR` is off). Keep the device
  powered for at least 60 s after the last line before the power cycle, so the
  softlockup window passes. Record this as a negative result.
- **`proc=unmounted`, or the confirm line after step 2.** Arming did not take
  effect in time. The run is unarmed and says nothing about stacks. Record the
  first-stage ordering evidence, and do not re-run.
- **`w=<negative>` on a knob.** Only that knob failed. Record the errno and the
  missing knob name.

## Branch A: candidate remains responsive

Save a fresh identity, uptime and boot-ID snapshot and collect:

```sh
adb -s 7f95dee9 shell su -c 'cat /proc/asound/cards; cat /proc/asound/pcm'
adb -s 7f95dee9 shell su -c 'ls -l /sys/bus/apr/devices'
adb -s 7f95dee9 shell su -c 'for d in /sys/bus/apr/devices/*; do
  [ -e "$d" ] || continue
  echo "--- $d"
  cat "$d/uevent" 2>/dev/null || true
  readlink "$d/driver" 2>/dev/null || true
done'
adb -s 7f95dee9 shell su -c 'dmesg | grep -E "FX3E5D10|FX3E5D9|hung|blocked|NMI backtrace|soft lockup|apr|q6|sound"'
adb -s 7f95dee9 shell su -c 'cat /proc/sys/kernel/hung_task_timeout_secs /proc/sys/kernel/hung_task_all_cpu_backtrace /proc/sys/kernel/softlockup_all_cpu_backtrace /proc/sys/kernel/hung_task_panic'
```

Save `/proc/asound/cards`, `/proc/asound/pcm`, the APR bus listing and uevents,
complete `dmesg`, and the matching excerpt. Hash all files. Record whether each
of the 11 q6core children reached its exit. Do not run an audio test or make
further system changes under this checklist.

## Branch B: candidate wedges or ADB does not return

1. Preserve the last host `dmesg` snapshot and all ADB errors unchanged. Record
   the last `FX3E5D10`, `FX3E5D9`, `INFO: task` and `NMI backtrace` line with its
   timestamp, candidate USB enumeration, and whether `sysctl_confirm` appeared.
   Do not retry the trigger or boot v2.10 again.
2. Keep the device powered and watched at least 60 s after the last line, then
   power-cycle once to the known stock #155 recovery path. Confirm stock
   identity before reading storage. On stock, pull the 2 MiB tail from
   `oplusreserve5` (64 MiB total; logger tail at offset 62 MiB):

   ```sh
   adb -s 7f95dee9 exec-out su -c \
     'dd if=/dev/block/by-name/oplusreserve5 bs=1048576 skip=62 count=2 2>/dev/null' \
     > RUN_DIR/oplusreserve5-stock-tail.bin
   sha256sum RUN_DIR/oplusreserve5-stock-tail.bin
   python3 tools/parse_reserve5_v26.py RUN_DIR/oplusreserve5-stock-tail.bin \
     --outdir RUN_DIR/parsed --stem v210-first-run
   ```

   Preserve the raw pull, hash, parser JSON, log and records, and the full host
   logs. Record the stock partition name `oplusreserve5` as is. Do not relabel it
   `opporeserve5`.
3. Read the checkpoint ring for what it kept. It holds the newest 64 admitted
   lines, so after a long hung dump it holds the end of the dump, not the
   start. The head file (`/fx3-kmsg-after-populate.log`) is in RAM and is
   **not** on the stock partition, so it is lost with the power cycle. The
   first stacks (expectation-table steps 4 to 7) reach the stock partition only
   if the ring kept them. The host `dmesg` snapshots are the primary evidence.
4. Preserve a `STOP` marker until the cause is reviewed from the raw capture.
   Any next image needs a new review.

## Stop conditions

- Any command that writes to a partition other than the run's own capture
  directory.
- Any unlock, relock, flash, slot change, userdata wipe, or vbmeta/verity change.
- Any second boot of this image without a new review.
