# 14 · Dual-Device Vendor Rollout: Oplus Phase 3 + 4 + 5A Scheduling, Game & Sync Stack (2026-12-18)

Source: `kernel_sm8250_5.15@72159871a` (`5.15.197-o-g8d7cf4db3a07`, shared core KMI unchanged, `out/core/SHA256SUMS` verified)

## Kernel Commits (`kernel_sm8250_5.15`, `main`, `a363634d2..72159871a`)

### Phase 3: Scheduler Base + 6 Review Hardening Fixes
1. `7956b27ab` `oplus: sched_assist: add Oplus UX scheduler assist base module`
2. `5b949f120` `oplus: sched_info: add Oplus CPU jank/healthinfo module (fix 2176B stack frame)`
3. `2664d04d7` `oplus: task_load: add /proc/task_info/task_load_info monitor module`
4. `7a9dbf725` `boards, oplus: wire Phase 3 scheduler base (sched_assist, sched_info, task_load)`
5. `c75dfb74d` `oplus: sched_assist: split rollbackable init from permanent hook registration`
6. `af1d0ebfd` `oplus: sched_info: unwind only owned jank_info subtree on init failure`
7. `0a4adbfc4` `oplus: sched_info: keep restricted IRQ and preempt hooks resident`
8. `538f7ea29` `oplus: task_load: unwind proc entries and drain trace callbacks on init failure`
9. `2ccddc0fb` `oplus: task_load: bound proc indices and restrict writes to root and system`
10. `61b7d02a4` `oplus: task_load: classify camera tasks from rename events and live leaders`

### Phase 4: Frame Boost, UA IOCTL, Task Overload & 16-Node Game Opt
11. `27b5cb426` `oplus: frame_boost: add V1 frame boost scheduler module`
12. `c9531d6ec` `oplus: ua_cpu_ioctl: add V1 /proc/oplus_frame_boost/sys_ctrl ioctl driver`
13. `841318e2d` `oplus: task_overload: add /proc/task_overload monitor module`
14. `ca7b6bc74` `oplus: game_opt: add 16-node ColorOS 17 game_opt with 5.15 dstate_dump`
15. `7bba1bf8d` `boards, oplus: wire Phase 4 frame_boost, ua_cpu_ioctl, task_overload & game_opt`

### Phase 5A: Binder, Locking, Task Sched & Chained QoS Sched
16. `24ab80abe` `oplus: sched_assist: export qos_wake_up_new_task_callback for qos_sched chaining`
17. `eda4ad365` `oplus: binder_strategy: add Oplus Binder UX priority inheritance module`
18. `53ad3935b` `oplus: locking_strategy: add Oplus mutex/rwsem/futex UX strategy module`
19. `e6258041f` `oplus: task_sched: add /proc/task_info/task_sched_info module with safety fixes`
20. `22380e909` `oplus: qos_sched: add Oplus QoS sched module chained via sched_assist`
21. `72159871a` `boards, oplus: wire Phase 5A binder, locking, task_sched & qos_sched modules`

## Flashed Release Images (`out/release-20261218-72159871a/`)

Both `boot` partitions remained unchanged from the verified DRV + `sync_state` + `mhi` M3_FAST baseline (`13-dual-sync-p1p2-20261218.md`). Only `vendor` / `vendor_a` were incrementally rebuilt and flashed via `fastbootd -S 128M`:

| Device | Partition | Image | Size (B) | SHA-256 | ABI & EROFS Gates |
|---|---|---|---:|---|---|
| **Find X3 (`7f95dee9`)** | `boot` (unchanged) | `out/release-20261218-a363634d2/boot-findx3-5.15.197-a363634d2-drv-ksulkm.img` | `49,876,992` | `7f8beec0457a9ca6a347f515f5535d2df66b32a92b40ad92b0e70e5f8c85865c` | Paired DRV + `icc-rpmh` + `mhi` M3_FAST |
| **Find X3 (`7f95dee9`)** | `vendor` | `vendor-findx3-5.15.197-72159871a-p3p4p5a.img` | `409,530,368` | `e85ee3222c270ebf42738941ecbd7d7f4b58eec44271b0a0c631d89e487398b8` | `137 + 68 = 205` `.ko` (`+11` added, `2` changed), `0` missing / `0` CRC mismatch, `fs`/`fc` regressions `0` |
| **OnePlus 8T (`50a390b0`)** | `boot_a` (unchanged) | `out/release-20261217-icc-syncstate-fix/boot-kebab-5.15.197-icc-syncstate-fix-sm8250-ksulkm-drv.img` | `50,335,744` | `6f7de33e0b1553123f06a83dae36e693022c8174fc30f567e5e6cf9680da9269` | Paired DRV + `icc-rpmh` + `mhi` M3_FAST |
| **OnePlus 8T (`50a390b0`)** | `vendor_a` | `vendor-kebab-5.15.197-72159871a-p3p4p5a.img` | `904,986,624` | `fe819fed5ebf93c6db2709e90b5a336c854e072f8608ff6dd0c931a780ea16c2` | `138 + 71 = 209` `.ko` (`+11` added, `2` changed), `0` missing / `0` CRC mismatch, `fs`/`fc` regressions `0` |

## Dual-Device Live Verification (`VERIFIED`, 2026-12-18)

Both devices flashed cleanly via `fastbootd` (`vendor` 12.9s on Find X3; `vendor_a` 30.7s on OnePlus 8T) and booted to `sys.boot_completed=1` under `SELinux Enforcing`:

| Check | OnePlus 8T (`50a390b0`, `KB2000`) | OPPO Find X3 (`7f95dee9`, `PEDM00`) |
|---|---|---|
| **Kernel / SELinux / Boot** | `5.15.197-o-g8d7cf4db3a07`, `Enforcing`, `boot_completed=1` | `5.15.197-o-g8d7cf4db3a07`, `Enforcing`, `boot_completed=1` |
| **23 Default Modules + `oplus_nfc` + `sm8250_sleep_stats`** | **`25/25` loaded (`MISSING:[]`)** | **`25/25` loaded (`MISSING:[]`)** |
| **`oplus_bsp_qos_sched.ko` (first live boot)** | ✅ Loaded (`40,960 B`), chained to `sched_assist` (`usecnt=5`), `0` `-EBUSY`, 5 `/proc/oplus_qos_sched/*` nodes OK | ✅ Loaded (`40,960 B`), chained to `sched_assist` (`usecnt=5`), `0` `-EBUSY`, 5 `/proc/oplus_qos_sched/*` nodes OK |
| **`oplus_bsp_sched_assist` + `ormsHalService` / Launcher** | `enabled=1`, 29 cgroups in `tg_map`, `sched_impt_task=top(4135 1)` | `enabled=1`, 29 cgroups in `tg_map`, `sched_impt_task=top(3243 1)` |
| **`frame_boost` + `ua_cpu_ioctl` live interaction** | `/proc/oplus_frame_boost/info` populated with `DEFAULT FRAME GROUP` (`ndroid.launcher` + `RenderThread`) & `SF COMPOSITION GROUP` (`surfaceflinger` + `RenderEngine`), `sys_ctrl` `system:system 0770` | `/proc/oplus_frame_boost/info` populated with `DEFAULT FRAME GROUP` (`ndroid.launcher` + `RenderThread`) & `SF COMPOSITION GROUP` (`surfaceflinger` + `RenderEngine`), `sys_ctrl` `system:system 0770` |
| **`game_opt` + `gameopt-service` live interaction** | `16/16` nodes ready, `gameopt-service` actively holds open FDs to `cpu_max_freq` & `cpu_min_freq`, `cpu_load` live | `16/16` nodes ready, `gameopt-service` actively holds open FDs to `cpu_max_freq` & `cpu_min_freq`, `cpu_load` live |
| **`schedinfo` + `PerformanceService` + `osvelte`** | `cpu_info=1804800 2419200 2841600`, `performance-V1` holds `/dev/osvelte`, `cpu_loading`/`sched_assist` logcat errors = **`0`** | `cpu_info=1804800 2419200 3187200`, `performance-V1` holds `/dev/osvelte`, `cpu_loading`/`sched_assist` logcat errors = **`0`** |
| **`binder` / `locking` / `task_sched` / `task_load` / `task_overload`** | `async_ux_enable=1` (9 nodes), `thread_info_ctrl=0`, `task_sched_info` v2 (10 nodes), `task_load_info` (7 nodes), `task_overload` (2 nodes, `system:system`) | `async_ux_enable=1` (9 nodes), `thread_info_ctrl=0`, `task_sched_info` v2 (10 nodes), `task_load_info` (7 nodes), `task_overload` (2 nodes, `system:system`) |
| **Phase 1/2 & Core HW Regression** | `horae` ENOENT=`0` (`31900`), `midasd` `/dev/midas_dev`, `msm_irqbalance` continuous, Wi-Fi DRV `l1ss=Y` (`192.168.2.140/24`, `0` fw_err), `pdc_wakeup` + `sleep_stats` OK, `16` Camera HALs, FP/NFC `SN100T` OK | `horae` ENOENT=`0` (`34300`), `midasd` `/dev/midas_dev`, `msm_irqbalance` continuous, Wi-Fi DRV `l1ss=Y` (`192.168.2.169/24`, `0` fw_err), `pdc_wakeup` + `sleep_stats` OK, `NR_SA` SIM `LOADED` (`rmnet_data1` IPv6 UP), `16` Camera HALs, FP/NFC `SN100T` OK |
| **Kernel Errors / New Module AVC** | **`0` BUG / `0` WARNING / `0` CFI / `0` AVC** | **`0` BUG / `0` CFI / `0` AVC**; **1 non-fatal donor SLUB `WARNING` caught** (see below) |

## Live Finding Logged for Follow-up Fix

1. **`oplus_schedinfo` (`oplus/sched_info/osi_hotthread.c`) SLUB `WARN_ON_ONCE` on overload (`VERIFIED` on Find X3)**:
   - Captured at `[245.043634]`: `WARNING: CPU: 6 PID: 16370 at source/mm/slub.c:1998 ___slab_alloc+0x228/0x4d8` via `insert_hot_thread+0x9c/0x20c [oplus_schedinfo]` (`jank_hotthread_update_tick` -> `android_vh_irqtime_account_process_tick_handler`).
   - **Root cause**: `osi_hotthread_proc_init()` creates `hot_thread_struct_cachep` with a zeroing `ctor` (`init_hot_thread_struct`) and `SLAB_PANIC|SLAB_ACCOUNT`, while `insert_hot_thread()` allocates with `kmem_cache_zalloc(..., GFP_ATOMIC)` (`__GFP_ZERO`). Linux 5.15 `mm/slub.c:1998` triggers `WARN_ON_ONCE(s->ctor && (flags & __GFP_ZERO))` on first slab allocation under `g_over_load`.
   - **Fix queued**: pass `NULL` as `ctor` (and drop `SLAB_PANIC`) in `osi_hotthread.c:353` since `kmem_cache_zalloc()` already zeroes every allocation.

## Archived Evidence (`evidence-14-dual-vendor-p3p4p5a/`)

- `manifest.json`: Full dual-device image, `modules.dep` dependency closure, and per-module SHA-256 manifest from `out/release-20261218-72159871a/`.
- `pack_dual_vendor_p3p4p5a.py`: Reproducible dual-device Phase 3+4+5A vendor packer and ABI/EROFS verification script.
