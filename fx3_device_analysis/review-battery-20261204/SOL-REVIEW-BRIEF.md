# SOL-REVIEW-BRIEF: Find X3 SM8250 5.15 candidate — stuck animation + stage2 freeze
# Role: you are an independent senior Linux kernel/Android bring-up reviewer.
# Task: verify or falsify the coordinator's causal claims below against the
# evidence files. Be adversarial: every claim needs a file:line or it fails.
# Reply with: VERIFIED / FALSIFIED / UNPROVEN per claim, the exact evidence,
# the most probable mechanism for each death, and a minimal stage3 prescription.
# No commits, no device operations, no delegation. Read-only analysis.

## Context (neutral)
- Device: OnePlus Find X3 PEDM00 (SM8250/Kona), 5.15.197 candidate kernel.
- Access is via OnePlus 8T OTG: `adb connect 192.168.144.228:5555`, phone = 7f95dee9.
- Recipe: pre-plant triggers in /data/local/tmp on stock, then `fastboot boot`
  (temporary, never flash). Stock 4.19 #155 is recovery.
- Images: stage1 `2cd5d845c04c2f745e58acf642b8a2824445ef185b27541f8148ef8ac6663032`
  (v2.21 + battery shim appended, smb5 present); stage2
  `c22bfd9747b4d78d17b00e6841b8f95cb9a938e89554244dd2693eab57c90713`
  (stage1 minus `qpnp-smb5-main.ko` from modules.load so the shim owns `battery`).
- Shim source: fx3_device_analysis/review-battery-20261204/stage1/src/fx3_battery_bringup.c
  (registers power_supply named "battery", capacity 80, status follows USB or Discharging).

## Evidence files (absolute paths, read them yourself)
1. STAGE1 STUCK BOOT (800 s+, 7 system_server lives, bootanim never exits):
   - /tmp/opencode/fx3live/logcat-stuck.txt (5.9 MB, ~41k lines, `logcat -b all -d`)
   - /tmp/opencode/fx3live/dmesg-stuck.txt
   - /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run0-stock/reserve5-v26-report.json
   - /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run0-stock/reserve5-v26-log.txt
2. STAGE2 RUN (~363 s, frozen screen + dead USB, force-rebooted):
   - /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-report.json
   - /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/reserve5-v26-log.txt
   - /home/bruce/kernel_build/fx3_device_analysis/review-battery-20261204/slice-battery-stage2/run1/dmesg-early.txt
3. History: /home/bruce/kernel_build/fx3_device_analysis/PROGRESS.md (entries
   E4F_DEATH_CAUSE_BATTERY, E4F_BATT_STAGE2, E4F_RSV5_STUCKBOOT, E4F_STAGE2_RUN1).
   Shutdown checkpoints: fx3_device_analysis/.../slice-combined-v2.21/run2/oplus-shutdown-checkpoint*.txt
   (21:05:49 / 21:12:32 BatteryService.startShutdownActivity on earlier runs).

## Claims to adjudicate (coordinator's, distrust by default)
C1. STAGE1 died 6+ times by system_server watchdog kill, not kernel fault:
    `Watchdog: *** WATCHDOG KILLING SYSTEM PROCESS: Blocked in handler on main
    thread (main) for 69s` for pids 2971, 5295, 6896, 8593, 10286, 11946
    (logcat-stuck.txt). 7th life 13636 born 22:02:05 still in PMS scan.
C2. Trigger is the vendor camera HAL: `/vendor/bin/hw/android.hardware.camera.provider@2.4-service_64`
    SIGABRT loop (1629 crash lines, `CamX::HwEnvironment::GetInstance()` in
    backtrace) because no camera kernel driver exists (`/dev/video*` absent);
    CameraService blocks the main thread retrying -> 69 s SWT. Check the SWT
    "Subject:" lines and tombstone abort messages to confirm or refute.
C3. Stage1 battery shim never loaded: full `lsmod` (125/126) has
    `qpnp_smb5_main` + `fx3e5d8_observer` but no `fx3_battery_bringup`, because
    both smb5 and the shim register power_supply named "battery" (sources:
    msm-kernel drivers/power/supply/qcom/qpnp-smb5.c `batt_psy_desc` vs shim
    `fx3_battery_desc`). Until BatteryService started, level-0 reads
    (`battery_status [3,2,1,0,Li-ion]`) did not kill the box.
C4. Stage2 fixed battery AND audio: reserve shows
    `fx3_battery_bringup: INTERIM fixed-capacity provider registered; capacity=80`
    and `phase_kona_register_card_ok` + `phase_kona_probe_ok` at t~11.3 s.
C5. Stage2 froze ~363 s (heartbeat block t_ms=362855, checkpoint pages all at
    t~362970, all storm; main ring lost 16134/ram-evicted 13793). Screen frozen,
    USB dead (8T lsusb empty, no adb/fastboot). Cause UNKNOWN — ring eaten by
    the fastrpc/sscrpcd storm (main-ring blind spot, heartbeat last useful at ~41 s).
C6. `sys.boot_completed=1` seen on stage1 is a stale leftover from a dead
    system_server life (prop survives runtime restart); current life never finished
    (`service.bootanim.exit=0`, no systemui/launcher process, `mFocusedApp=null`).
C7. USB death on stage2 is attributed to smb5 removal (type-C/role-switch/VBUS
    path). Alternative: USB died as a consequence of the kernel freeze, not its cause.

## Deliverable
1. Per-claim verdict (VERIFIED / FALSIFIED / UNPROVEN) with exact citations.
2. Ranked death mechanisms for both runs (stage1 SWT loop, stage2 ~363 s freeze).
3. HOW TO FIX: minimal ramdisk-only stage3 prescription (Image/DTB
   `94c4cc16`/`8f5378f8` pinned): what to add/remove/reorder in modules.load
   and /init, how to keep USB debuggability if smb5 stays out, how to stop the
   camera-HAL abort storm (disable provider service vs stage camera.ko), and
   what single observation would falsify your top hypothesis.
4. HOW TO CAPTURE LOGS: given the main ring is eaten by the fastrpc storm in
   ~40 s and USB can die with the freeze, prescribe a concrete capture design
   that survives both: what to filter/rate-limit in-kernel, what durable
   reserve records to add (with sizes), what host-side streaming to run over
   the 8T OTG chain while USB is alive, and what optical/physical observations
   to take when USB is dead. Include exact commands and file paths.
Keep it under 80 lines plus citations.
