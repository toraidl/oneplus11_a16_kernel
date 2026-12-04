# v2.16 watchdog control boot

This is a single temporary boot on PEDM00, serial `7f95dee9`. Keep the ADSP start,
audio population and Bolero release gates closed for the entire run. Apply the
existing per-run authorization and STOP rules. Preserve the first capture.

## Prepare on stock #155

1. Verify `sha256sum --strict -c SHA256SUMS` in this directory. Record the
   candidate hash, stock serial, model, build, slot, boot ID and
   `sys.boot_completed`.
2. Record and clear any pre-planted requests at
   `/data/local/tmp/fx3_adsp_start`,
   `/data/local/tmp/fx3_populate_start` and
   `/data/local/tmp/fx3_bolero_release`. Keep these paths absent throughout.
3. From stock, create and read back the proof setting. Pre-plant it so the
   early-boot control reader can find it before device uptime 30 s.

   ```sh
   adb -s 7f95dee9 shell 'printf "60\n" > /data/local/tmp/fx3_wd_control_secs'
   adb -s 7f95dee9 shell 'cat /data/local/tmp/fx3_wd_control_secs'
   ```

4. Start a timestamped host USB and ADB transport capture before the authorized
   `fastboot boot`. Keep USB add/remove events, elapsed host time and UTC.
   Record the exact time the boot command was issued. Do not send another
   boot command during this run.

## Observe the control deadline

1. As soon as candidate ADB is usable, capture uptime, the candidate boot ID,
   and `FX3WD state=ARMED` from dmesg. Require `mode=control deadline_s=60`,
   the matching boot UUID in `run_token`, and `pid=pgid=sid` with `ppid=1`.
   Capture the `ARMED` commit result if visible. Record the last pre-deadline
   candidate uptime and the corresponding host timestamp. If the control arm
   is missing or reports the default, record a setup failure and retain the
   observation. A fallback reset at 180 s cannot pass the 60 s control.
2. From that last pre-deadline observation through the reset window, issue
   **no reboot command and take no physical action**. Do not touch the cable,
   device controls or a reset fixture. Observe the USB disconnect against
   the projected **device uptime 60 s**. Record any disconnect/re-enumeration
   and the first ADB reply. USB enumeration alone is insufficient.
3. Require a timed disconnect, stock `4.19.325-perf+ #155`, a boot ID
   different from the candidate, and `sys.boot_completed=1`. Preserve
   timestamps in the original trace. If the terminal behavior does not match,
   preserve the capture and record the actual observation before any recovery
   action.

## Read back and attribute

1. Before another experimental boot, use the stock read path to save and
   hash the raw `oplusreserve5` image and capture the raw bootloader/PON reason
   (for example, stock `/proc/boot_dmesg` plus the stock PON dmesg lines).
   Capture `ro.boot.bootreason` and `sys.boot.reason` alongside them.
2. Run the read-only parser against the captured image. Match `watchdog_events`
   by the candidate's `run_token` and boot magic, and check slots `64`,
   `66` and `67` for `ARMED`, `DEADLINE` and `RESET_REQUEST`. Slot
   `68` records a returned reset request and therefore a failure. The
   emergency restart can precede a terminal event's flush. Use only pages
   with valid CRCs, and retain the raw record of any missing or torn page.

   ```sh
   python3 tools/parse_reserve5_v26.py /path/to/oplusreserve5.raw --outdir /path/to/parsed
   ```

3. Record **watchdog reset** when the matching records, bounded deadline,
   USB transition and fresh stock boot agree, the host recorded no outside
   action, and the raw reset reason is consistent. Record **operator reset**
   or **fixture reset** when the observed intervention caused the restart,
   with the action and timestamp. A request record proves an attempt.
   `PS_HOLD` alone cannot distinguish initiators. If the terminal evidence
   is missing or causes overlap, record **autonomous reset observed,
   attribution ambiguous**, or **no reset observed**, as applicable. Include
   the specific missing evidence and retain the first capture.
4. After evidence is secured on stock, remove the control file so later
   authorized runs use the normal 180 s deadline.
