# v2.9 first-boot capture checklist — both triggers pre-planted (instrumentation only, no fix)

Offline plan only. The image has not been booted. One temporary boot is
planned; no flashing, slot change, vbmeta/verity change, data wipe, or second
attempt. Preserve every first capture in a new run directory and never
overwrite it.

Candidate: `boot.img`, SHA-256
`69adcddd8957a3dd215187dd1823ba212598b75ae0cf7d809c8175c3a2790596`
(95,899,648 bytes). v2.8 parent image (`e6dfad6d…`), v2.8 run1 evidence, and run4
evidence remain preserved. v2.9 has NO device-population fix; expect the wedge
to reproduce. The purpose of this boot is the marker that names the stall.

## Before touching the device

1. Run `./verify.sh` in this directory and record its final PASS and output
   hash. Confirm the image hash above. Confirm
   `kprobe-config-proof.txt` and `module-delta.txt` match this package.
2. Prepare a new host capture directory. Record UTC time, host fastboot/ADB
   versions, expected device serial `7f95dee9`, PEDM00 / SM8250, stock build
   #155, active slot, and the stock recovery path. Reconfirm serial/model/build
   on the connected phone before proceeding.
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
5. Confirm exactly one temporary boot is planned and the tested recovery
   path remains available. Keep the candidate file hash in the capture
   directory.

## One temporary boot and host capture

Boot the exact file once from the bootloader with `fastboot boot`; do not
flash it. Start host-side ADB readiness monitoring and dense `dmesg` snapshots
immediately, without waiting for another device interaction:

```sh
for i in $(seq -w 1 60); do
  adb -s 7f95dee9 exec-out dmesg \
    > "RUN_DIR/dmesg-$i.txt" 2> "RUN_DIR/dmesg-$i.err"
  sleep 0.25
done
```

Use the actual newly created run-directory path in place of `RUN_DIR`. Save
and hash every snapshot, including empty/error outputs. Do not stop at the
first ADB error; preserve later reconnects and the original timestamp order.

The start and populate triggers are both already present. Run4 showed that
start can be consumed immediately and the populate walk can wedge shortly
after the first ADB connection, so do not depend on post-boot trigger writes.
Capture the first visible log as soon as the device returns ADB. Require
`FX3E5D8 observer_ready` before treating absence of kprobe markers as evidence.
The observer is first in `modules.load`; the readiness line `probes=4 filter=pinctrl`
confirms all four kretprobes (of_device_alloc, pinctrl_bind_pins, really_probe,
device_add) registered successfully.
Also record the candidate's reserve partition path if readable; on this 5.15
candidate it may appear as `opporeserve5`.

## Branch A — candidate remains responsive

Save a fresh identity/uptime/boot-ID snapshot and collect:

```sh
adb -s 7f95dee9 shell su -c 'cat /proc/asound/cards; cat /proc/asound/pcm'
adb -s 7f95dee9 shell su -c 'ls -l /sys/bus/apr/devices'
adb -s 7f95dee9 shell su -c 'for d in /sys/bus/apr/devices/*; do
  [ -e "$d" ] || continue
  echo "--- $d"
  cat "$d/uevent" 2>/dev/null || true
  readlink "$d/driver" 2>/dev/null || true
done'
adb -s 7f95dee9 shell su -c 'dmesg | grep -E "FX3E5D8|FX3E5D9|apr|q6|sound|pcm"'
```

Save `/proc/asound/cards`, `/proc/asound/pcm`, the APR bus listing/uevents/
driver links, complete `dmesg`, and the matching log excerpt. Hash all files.
Record whether each of the 11 q6core children reached its matching exit and
whether `q6core_nested_populate_return` appeared. Do not run an audio test or
make further system changes under this checklist.

## Branch B — candidate wedges or ADB does not return

1. Preserve the last host `dmesg` snapshot and all ADB errors unchanged. Record
   the last `FX3E5D8`/`FX3E5D9` tag, timestamp, candidate USB enumeration, and
   whether `observer_ready` had appeared. Do not retry the trigger or boot
   v2.9 again.
2. Power-cycle once to the known stock #155 recovery path. Confirm stock
   identity before reading storage. On stock, pull the 2 MiB tail from the
   partition named `oplusreserve5` (64 MiB total; v2.7/v2.8 logger tail at
   offset 62 MiB):

   ```sh
   adb -s 7f95dee9 exec-out su -c \
     'dd if=/dev/block/by-name/oplusreserve5 bs=1048576 skip=62 count=2 2>/dev/null' \
     > RUN_DIR/oplusreserve5-stock-tail.bin
   sha256sum RUN_DIR/oplusreserve5-stock-tail.bin
   python3 tools/parse_reserve5_v26.py RUN_DIR/oplusreserve5-stock-tail.bin \
     --outdir RUN_DIR/parsed --stem v29-first-run
   ```

   Preserve the raw pull, hash, parser JSON/log/records, and the full first-run
   host logs. Do not relabel the stock partition as `opporeserve5`; record
   both names distinctly if the candidate log or sysfs showed that alias.
3. Match the parsed terminal sequence against the marker table in
   `V2.9-REPORT.md`. A terminal enter without its paired exit brackets the
   function that did not return (see the v2.9 marker table: of_device_alloc
   enter/exit are new in v2.9); it does not by itself prove a specific
   instruction or hardware cause. Preserve a `STOP` marker until the cause is
   reviewed from the raw capture.
