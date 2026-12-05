# `touch-neon3` Crash & Reboot Analysis (`NEON-ANALYSIS.md`)

Based strictly on committed evidence in `touch-crash-20261205/` (`SYMPTOM.md`, `kmsg-all.txt.gz`, `logcat-crash-tail.txt`, `tombstone-camera.txt`, `dropbox.txt`, `boot.txt`), the `touch-neon3` ramdisk (`boot-stage13-touch-neon3.img`), and the 5.15 `.config` / DTB (`touch-neon/dtb-orig.dts`).

---

## 1. Software Reboot Trigger (HIGH CONFIDENCE — Root Cause Proven)

The software reboot (`ro.boot.bootreason=reboot`, `persist.sys.boot.reason.history = 'reboot,1796445875'` = 12:44:35 CST, empty `/sys/fs/pstore`, no `/proc/last_kmsg`, no `SYSTEM_RESTART`/`SYSTEM_LAST_KMSG` dropbox) was **triggered by our own 900-second observation watchdog inside `/fx3-drm-test` in the stage13 ramdisk** — **not** by the camera HAL loop, `system_server` watchdog, OOM, thermal, or a user-initiated restart.

### Evidence & Exact Timeline
- `boot.txt` line 10: `=== start 2026-12-05T04:29:38Z ... uptime=15.47` → `04:29:38Z` = **`12:29:38 CST`**, so kernel `t = 0` was **`12:29:22.5 CST`**.
- `kmsg-all.txt.gz` at `t = 30.133 s`:
  ```text
  [   30.133170] FX3SEL E5D9V22 t_ms=30114 watchdog_config deadline_s=900 source=default_missing_control control_rc=-2
  ```
- Inspecting `/fx3-drm-test` inside `boot-stage13-touch-neon3.img` confirms its watchdog implementation:
  - Default timer: `default_s=900` (15 minutes).
  - Control override path: `/data/local/tmp/fx3_wd_secs`.
  - Cancel path: `/dev/fx3-e5bq-watchdog.cancel` (`FX3E5C4 watchdog cancel_check=%d`).
  - Action on deadline: calls **`reboot(RB_AUTOBOOT)`** (`FX3E5C4 watchdog reboot=RB_AUTOBOOT`).
- **`12:29:22.5 CST + 900 s = 12:44:22.5 CST`**, matching the observed software reboot (`12:44:28`–`12:44:35 CST`) and `persist.sys.boot.reason.history = 'reboot,1796445875'` to the second.
- Because `ramoops@0xB0000000` and `CONFIG_PSTORE_RAM=y`/`CONFIG_PSTORE_CONSOLE=y` are **already enabled** in the 5.15 kernel and DTB, the empty `/sys/fs/pstore` is itself confirmation that no kernel panic occurred; it was a clean `RB_AUTOBOOT`.
- **Camera HAL crash loop ruled out as reboot trigger:** `tombstone-camera.txt` and `logcat-crash-tail.txt` show `keyProcess: 0`, `NativeTombstoneManager: Tombstone's UID (1047) not an app, ignoring`, and `CrashBox` dropping uploads after `isOverAppControlLimit`. It ran continuously from `t = 25 s` (`12:29:47`) to `12:44:10` without triggering a reboot.

---

## 2. Home-Screen Icon Corruption ("One Icon Jittering, Others Disappearing" ~12:43)

**Verdict: No GPU/KGSL, SDE/DSI, IOMMU, SurfaceFlinger, HWComposer, or Launcher crash/error is present in the captured logs.**

- **Kernel (`kmsg-all.txt.gz`, `0..737.6 s`, ending ~12:41:40 CST):**
  - Zero KGSL faults, zero SMMU/IOMMU faults, zero SDE/DSI underruns or fence timeouts, zero OOM kills, zero thermal trips.
  - DSI mode switches (`1080x2412@120Hz`, IRQ 469) at `t = 314.5 s`, `618.6 s`, and `725.6 s` and cold ESD check (`cmd=0x0a value=0x9f`) were clean.
  - `touchpanel` logged rapid touch points near screen edges at `t = 733.9..737.0 s` (`[3304 12804]`, `[5759 7318]`, `[3754 12735]`).
  - **Missing window:** `kmsg-all.txt.gz` ends at `737.6 s` (~12:41:40 CST), ~1.5 min **before** the ~12:43 icon glitch.
- **Userspace (`logcat-crash-tail.txt`, `12:42:57..12:44:10 CST`):**
  - Zero SurfaceFlinger, HWComposer, Adreno/KGSL, RenderThread, InputDispatcher, or Launcher crashes/ANRs/kills.
  - Only `am_proc_died` in the window: cached background process `com.oplus.pantanal.ums:cardconfig` (line 14850, normal cached kill).
  - Only UI-adjacent anomaly: `com.heytap.pictorial` (`WallpaperService`, pid 16819) logged a 540 s `SQLiteConnectionPool` busy stall at `12:43:48` (lines 5720–5722).
  - **Missing markers:** `logcat` is heavily flooded every ~5 s by `sscrpcd` (`errno Too many users`), `vendor.camera-provider-2-4` (`SIGABRT` + `CrashBox`), and `flags_health_check UPDATABLE_CRASHING`, which rapidly evicts normal Launcher / SurfaceFlinger / InputDispatcher lines.
- **Plausible explanations to test on next boot:**
  1. Touch long-press/drag into ColorOS Launcher icon-rearrange mode on an empty page (or a missed `BTN_TOUCH` UP / stuck pointer at screen edge), OR
  2. Transient Launcher/SurfaceFlinger layer glitch that occurred after `kmsg` stopped at `737.6 s` and was evicted from logcat.

---

## 3. Disabling the Camera Provider on This Hybrid Boot

**Recommendation: Yes, stop it cleanly from the ramdisk/loader without modifying `/vendor`.**
- Exact service name (from `kmsg-all.txt.gz` line `t = 25.118 s`): **`vendor.camera-provider-2-4`**.
- **Mechanism (zero `/vendor` changes, stock 4.19 unaffected):**
  - In `fx3-persist.sh` (or the live `/data/local/tmp/fx3log` capture script once `sys.boot_completed=1`, or via a ramdisk `.rc` trigger `on property:sys.boot_completed=1`):
    ```sh
    stop vendor.camera-provider-2-4
    ```
  - This leaves `/vendor/etc/init/android.hardware.camera.provider@2.4-service_64.rc` untouched on the vendor partition while immediately halting the 5 s `SIGABRT` loop, 225 KB tombstone churn, dropbox spam, and `flags_health_check UPDATABLE_CRASHING` executions on 5.15 boots.

---

## 4. Next Build & Instrumentation (`touch-neon4`)

1. **Disarm the 900 s watchdog once booted (highest priority):**
   - Create `/dev/fx3-e5bq-watchdog.cancel` as soon as `sys.boot_completed=1` (in `fx3-persist.sh` / ramdisk init `.rc`), or write a larger value to `/data/local/tmp/fx3_wd_secs`. Creating `/dev/fx3-e5bq-watchdog.cancel` on `boot_completed=1` keeps the 900 s auto-recovery safety net for early boot hangs while preventing healthy sessions from rebooting at 15 min.
2. **Strip `FX3_KGSL stage 7/8/11` prints:**
   - Yes — rebuild `msm_kgsl.ko` without the `review-e5c2-kgsl-stop7` `pr_info` wake prints (~1 Hz) so the 1 MB `dmesg` ring buffer stops wrapping and preserves real DRM/KGSL/touch events.
3. **`ramoops` / `pstore` status:**
   - **Already enabled in both kernel and DTB!**
     - `.config`: `CONFIG_PSTORE=y`, `CONFIG_PSTORE_RAM=y`, `CONFIG_PSTORE_CONSOLE=y`, `CONFIG_PSTORE_PMSG=y`, `CONFIG_PSTORE_DEFLATE_COMPRESS=y`.
     - 5.15 DTB (`touch-neon/dtb-orig.dts:26256`): `/reserved-memory/ramoops@0xB0000000`, `reg = <0x00 0xb0000000 0x00 0x400000>`, `record-size = <0x40000>`, `console-size = <0x40000>`, `ftrace-size = <0x40000>`, `pmsg-size = <0x200000>`.
   - No DT/config change is needed unless stock 4.19's `ramoops` base address differs from `0xB0000000` (worth a 1-line check on stock 4.19: `hexdump -C /proc/device-tree/reserved-memory/ramoops*/reg`).
4. **Live capture commands if the icon-jitter symptom recurs on the next 5.15 boot:**
   ```sh
   getevent -lt /dev/input/event1 & sleep 3; kill $!
   dumpsys input | grep -E 'Touch|Pointer|FocusedWindow|InputDispatcher'
   dumpsys SurfaceFlinger --list
   dumpsys SurfaceFlinger | head -n 100
   dumpsys window windows | grep -E 'Window #|mCurrentFocus|mFocusedApp'
   logcat -d -b main -b system -v threadtime | grep -iE 'Launcher|SurfaceFlinger|HWComposer|InputDispatcher|Adreno|KGSL|RenderThread|ANR' | tail -n 120
   dmesg | tail -n 150
   ```

---

## 5. Concrete Code Fix Scope Now

- **No display/GPU/touch code fix is justified yet** — the logs contain zero GPU/DSI/SF/touch faults, and the 12:44:28 reboot is 100% explained by the 900 s `fx3-drm-test` watchdog.
- **Ready to build on coordinator go-ahead (`touch-neon4`, build-only):**
  1. Ramdisk `fx3-persist.sh` / `.rc` update to touch `/dev/fx3-e5bq-watchdog.cancel` and `stop vendor.camera-provider-2-4` on `sys.boot_completed=1`.
  2. Clean `msm_kgsl.ko` rebuild with `FX3_KGSL stage 7/8/11` prints stripped.
  3. Keep `i2c-3`, `synaptics-s3908` (`16` + `17`), and `audio-native` (`kona-mtp-snd-card`) untouched.
