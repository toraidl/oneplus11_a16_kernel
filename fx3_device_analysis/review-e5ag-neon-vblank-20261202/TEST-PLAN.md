# E5ag single temporary boot plan

**Review status** · Offline sources and ELFs only. Review the packaged image and final command before one temporary boot. Use the Find X3 stock 4.19.325-perf+ #155 recovery path.

## Payload and offline preflight

- Start from E5af SHA-256 `9736e0cb87989d88dc46162461d3e7fc16b1c4b9ffd2f17a1bd35463aa48549c`. In its gzip/newc ramdisk replace just `init` and `fx3-drm-test` with the compiled files in `work/`. Retain member modes, owners, order and all other bytes at the decoded member level, including `init.stock`, early ADB, the existing collector, module options and module load order.
- Read back the packed image. Compare boot-v2 metadata and cmdline to E5af, accounting for normal ramdisk size/offset and packer ID updates. Require 4096-byte page alignment, expected segment layout and padding, kernel `e1b813fd902f1cde815ce3f2371e150c5e46968bb15d09c3718194d7764dec56`, and DTB `8a3ff3f664879d1ae295af34782131ef33ad005ff90dc8b1d9e934ea19728d66`. The cmdline hash is `737a83ca75a1599df0fe4fe19705448ded1c117a4b9453fd01993d9bb8872c7f`, including `printk.devkmsg=on`. Confirm all module bytes retained, including vendor `msm_drm.ko` `cda298eef83b537fe06a02d6b10853bd06c7051e08a7830eccdd236850c9ba7c`. Apply the existing E5af ABI/closure gate to the rebuilt image and record its exact SHA-256 and arm the reviewed run for that hash. [E5af readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5af-drm-vblank-20261202/payload-readback.txt) · [Ramdisk editor](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/tools/edit-initramfs.py) · [ABI and closure gate](/home/bruce/kernel_build/fx3_device_analysis/review-r47-qseecom-module-20261201/tools/offline-gate.py)
- Review the cleanup and capture logic against the actual payload. The init child opens the global `/card0` and pins its FD, kmsg and existing procfs before paths disappear during SwitchRoot. The supervisor drops its copy of the DRM FD immediately after forking. Preserve any `STOP_ALL_TESTS`; a present guard prevents the run. [Device authorization](/home/bruce/kernel_build/fx3_device_analysis/DEVICE_AUTHORIZATION.md)
- On the approved workstation use the existing single ADB server, confirm the exact USB serial `<device-serial>` and exclude unexpected transport or a second eligible target. Record PEDM00, OP4E5D, kona/SM8250, stock `uname -a` with #155, build fingerprint/incremental, stock slot suffix, unlocked bootloader state, `sys.boot_completed=1`, battery and boot ID. Capture stock pre-run pstore and same-boot reserve5 before any prep write. Verify unique by-name `oplusreserve5`, correct PARTNAME/resolved path and size 67,108,864 bytes. The existing candidate writer only owns the last 2 MiB. If a reviewed capture setup requires tail initialization, preserve the original first and restrict that operation to the approved tail, then save the exact preboot image separately. Prefer the existing read-only stock acquisition and parser. [Historical runner](/home/bruce/kernel_build/fx3_device_analysis/review-e5af-drm-vblank-20261202/run-e5af-workstation.sh)

## Capture during the one boot

Start a continuous external camera recording before entering the bootloader. Frame the entire panel and keep orientation fixed. If feasible include a host timer or log display in-frame. Record through at least 15 s of candidate kernel uptime. A presents vertical color bars, with red at the left and black at the right. B presents horizontal bars in reverse color order, with black at top and red at bottom. This distinguishes both from the boot logo and permits frame-by-frame comparison after the run. The A-to-B gap is about 2.5 s from A readback. The B hold is about 3.6 s. Timings and error paths are specified in the report. [Probe markers](/home/bruce/kernel_build/fx3_device_analysis/review-e5ag-neon-vblank-20261202/REPORT.md)

Bind the known ADB and confirmed fastboot serial and revalidate the reviewed image hash immediately before execution. These commands describe the future reviewed run. `CAP` is an exclusive capture directory. `ADB` and `FB` are the approved tool paths, and `IMG` is the reviewed image path.

```bash
# Stock preflight identity. Keep the complete transcript locally.
timeout 5s "$ADB" devices -l
timeout 8s "$ADB" -s "$SER" shell '
  uname -a
  for p in ro.product.model ro.product.device ro.board.platform ro.soc.model            ro.build.fingerprint ro.build.version.incremental ro.boot.slot_suffix            ro.boot.vbmeta.device_state sys.boot_completed; do
    printf "%s=" "$p"; getprop "$p"
  done
  cat /proc/sys/kernel/random/boot_id
  dumpsys battery
' > "$CAP/stock-pre-identity.txt" 2>&1
# After recording the stock pre-image and accepting the preflight.
timeout 8s "$ADB" -s "$SER" reboot bootloader
timeout 5s "$FB" devices -l
timeout 5s "$FB" -s "$FS" getvar current-slot
timeout 60s "$FB" -s "$FS" boot "$IMG" > "$CAP/fastboot-boot.txt" 2>&1
```

Record the fastboot return. A transport interruption, timeout or uncertain result consumes the single attempt, so check for stock/candidate and preserve evidence. On first authorized candidate ADB, verify a new boot ID and expected full 5.15 banner. Start concurrent collectors before lengthy dumps. Stop them after capturing through 55 s candidate uptime or when recovery is required. Do not change device log settings.

```bash
timeout 65s "$ADB" -s "$SER" exec-out dmesg -w > "$CAP/live-kmsg-stream.txt" 2>&1 &
kmsg_job=$!
timeout 65s "$ADB" -s "$SER" exec-out logcat -b all -v monotonic > "$CAP/live-logcat.txt" 2>&1 &
logcat_job=$!

# Start immediately, then repeat about every two seconds through uptime 55 s.
# Use a fresh numbered file for each poll.
timeout 4s "$ADB" -s "$SER" shell '
  cat /proc/uptime /proc/sys/kernel/random/boot_id
  printf "boot_completed="; getprop sys.boot_completed
  ps -A -o pid,ppid,pgid,sid,stat,comm || ps -A
  cat /sys/class/drm/card0-DSI-1/status
  cat /proc/interrupts
  dmesg | tail -n 80
' > "$CAP/poll-$N.txt" 2>&1
```

If `dmesg -w` is unavailable or exits early, retain that error and save repeated full dmesg snapshots. Use parsed reserve5 for early gaps. After the initial identity markers expose the numeric PIDs, include `/proc/<pid>/status`, `stat`, `cgroup`, `wchan` and `stack` for both processes where readable, especially between 35 and 52 s. Preserve any permission errors. A host runner should save the complete PS output before filtering by numeric PID or marker. A matching `State: D` and stable driver wchan requires comparison with the last start marker. Read `/proc/interrupts` deltas with their names and interpret only identified IRQs. A shared MDSS/DSI count can include non-frame IRQs. If stock has already made debugfs/tracefs available and access permits, read the relevant SDE frame and RDPTR evidence or existing signal trace. Use no mount, trigger, debugfs write, or trace configuration. SDE's FPS status read can reset its statistics, so preserve the first read and treat it as a sample.

If the current boot is healthy, record final dmesg, collector completion when present, and full live identity before the normal reboot into stock. Wait for the exact stock model/slot/build, #155, boot complete, and a new boot ID. Acquire the full post-run reserve5 and pstore, preserving sizes, SHA-256, parser output/exit and any permission failures. Keep raw first captures separate from derived selections. Validate reserve5 geometry, generation/banner and same-boot binding before drawing conclusions. Use the stock recovery procedure already reviewed for this phone if candidate ADB is unavailable. [Reserve5 parser](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py)

## Results and stop criteria

| Evidence | Interpretation |
| --- | --- |
| A then B on external video, matching two FBs and B event before close | Pass for visible command-mode updates and KMS event route. Flat DRM vblank is a separate timing defect or idle behavior to investigate with the recorded IRQ context. |
| Both patterns visible, B event absent or late | Physical update proven, userspace completion route incomplete. Record as partial. |
| Correct FB states and B event, without both patterns | KMS state/event route proven. If a mapped hardware PP/CTL completion also advances, record engine progress. Physical reception remains unverified. |
| Advancing vblank only | Timing path advanced. A watchdog source remains possible. |
| Neither pattern visible, or A only, with underflow, missing RDPTR, DMA error, WARN or `PANEL_DEAD` | Record failing stage and timestamps relative to A, B and the ESD work. A valid GETCRTC is compatible with this failure. |
| Cleanup by 32–35 s, worker in sleep across 40–45 s, clean reap at 50–52 s | Lifetime window passed for a worker with the DRM FD already closed. This run does not reproduce E5af's tenth in-flight wait. |

Stop on an identity/hash/guard mismatch, missing first capture, lost expected recovery path, panel/link wedge, repeated hardware faults, panic/Oops, or an unreaped/blocked worker. Preserve pre/post and live evidence before stock recovery when possible. Missing physical footage prevents visible-scanout acceptance. Recurrent RCG and `PANEL_DEAD` signatures keep display bring-up open even if an earlier A/B pair was visible. The run budget is one candidate boot. Leave the STOP decision and evidence for review before any subsequent image.
