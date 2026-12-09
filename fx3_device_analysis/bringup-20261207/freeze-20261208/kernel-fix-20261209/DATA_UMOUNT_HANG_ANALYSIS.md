# `adb reboot` hang: `/data` umount EBUSY analysis (Find X3 PEDM00, 5.15.197, KSU)

Date: 2026-12-09. Read-only analysis. No device writes, kills, reboots or flashes were done.

Inputs:
- `reboot-hang-check/timeline.txt`: opporeserve5 slot 0, boot 2200. `meta.txt` says `bootcount=2201 previous_slot=0`.
- Comparison reboot: `bringup-20261207/voice-nr5g-20261208/modem-crash-20261208-1714/timeline.txt`. This was an explicit `reboot,shell` that completed.
- Live device `7f95dee9`, current boot. I read `/proc/*/mountinfo`, `/proc/*/fd`, the namespaces, the loop backing files, `/data/adb/service.d/*`, `/data/adb/modules/*` and the KSU logs.
- Sources: `kmsg-wb/oplus_kmsg_wb.c`, `review-hans-20261205/src/hans_help.c`, `hans.h`, the on-device `hybrid_mount/vfs/src/hybridmount.c`, and AOSP `system/core/init/reboot.cpp` (main).

## TL;DR

1. **The `/data` EBUSY loop did not hang forever. Init's 6 s shutdown timeout stopped it.** The shutdown clock starts at 5185.754/5185.769 (`Clean shutdown timeout: 6000 ms`). The deadline is therefore about 5191.77 s. The last persisted line, `Cannot umount /dev/block/dm-13:/data` at **5191.698**, is the last 100 ms retry before that deadline. The voice-nr5g reboot shows the same pattern and it rebooted normally: `/data/user/0` and `/data` EBUSY, then the log ends about 5.95 s after the timeout line. **The EBUSY is a recurring ~3 s cost on every reboot. It is not what hung.**
2. **The real stall comes after the last persisted line, and the capture cannot see it.** `oplus_kmsg_wb` only flushes on a 500 ms poll (`PER_LOOP_MSEC 500`). It has **no reboot notifier**, and its panic flush cannot run after `smp_send_stop()`. AOSP's next lines (`umount timeout, last resort, kill all and try`, sysrq `i`, forced umount, `F2FS_IOC_SHUTDOWN`, `RebootSystem()`) never reached the partition. So the writer could no longer write by about 5192.2 s. The most consistent explanation is that init reached `RebootSystem()`, `kernel_restart()`/`device_shutdown()` quiesced UFS, and the kernel then stalled.
3. **Time gap.** The WLAN wall-clock stamps (UTC, PMIC RTC) put the last line at about 01:06:07.6 UTC. The next kernel (boot 2201) was at t=0 around 01:07:53.1 UTC, cross-checked against bootstat 09:08:04 CST and the snapshot at 09:08:05 CST. That is **about 105 s from the last line to the next kernel start**. A clean reboot plus bootloader takes about 10 s. The remaining ~95 s fits a task blocked in D state in the restart path: `hung_task_timeout_secs=60` plus up to 60 s detection, then `hung_task_panic=1`, then `panic=20` auto-reboot, about 80–140 s in total. It would equally fit a driver `.shutdown` timeout or watchdog. **This is inferred, not proven.**
4. **What held `/data` busy (for completeness):**
   - **`fx3-guard-loop.sh` (pid 1876) is the only non-zombie userspace holder.** It is an untracked KSU `nohup` daemon. It has fd 10 open on `/data/local/tmp/fx3-guard-loop.sh`. It survives init's service SIGTERM/SIGKILL phases and is only signalled by sysrq `e` at 5188.846. Its "exit on shutdown" logic is **dead code**: the `$(getprop ...)` expansions were lost when the file was written. It almost certainly exits on that sysrq `e`, so it **does not explain** EBUSY that lasts until 5191.7.
   - Zombie `com.phoenix.read` (pid 19067, uid 10066, frozen app) and the HANS netlink `-111` lines are noise. HANS only reports; it does not block signals. This zombie is absent in the voice-nr5g reboot, which hit the same EBUSY.
   - **Ruled out on the live device:** hybrid_mount (its mount failed and rolled back; `vfs_modules=0`, so `hybridmount.ko` holds no `r_path`), loop devices backed by `/data` (none; all apex/opex), swapfiles (zram only), bind mounts from `/data/adb/modules` (none in init's namespace), and hidden init namespaces (init's fds 13 and 14 are both `mnt:[4026531841]`).
   - **The holder that survives sysrq `e` is not identified.** No userspace process other than init is left alive after it, so the reference is either kernel-side or comes from a task that is still dying. Diagnostic D1 below captures it.

## 1. Shutdown timeline (boot 2200, `timeline.txt`)

```
L16062 5185.754 init: [SHUTDOWN_SPEED]:Got shutdown_command 'reboot,shell' Calling HandlePowerctlMessage()
L16078 5185.769 init: Clean shutdown timeout: 6000 ms
L16097 5185.778 init: Stopping 805 services by sending SIGTERM
L17819 5187.386 init: Stopping 805 services by sending SIGKILL
L17820 5187.396 init: Stopping untracked process group 785 by sending SIGKILL      (zygote64 group)
L17824 5187.406 init: [SHUTDOWN_SPEED]:start umount action  -> vdc abort_fuse / volume shutdown (OK, 5187.50)
L17866 5187.775 init: sync() before umount...
L17869 5187.795 init: Ready to unmount apexes. So far shutdown sequence took 2040ms
            ... apexd --unmount-all, 39 apexes, ends 5188.826 ...
L17976 5188.833 init: Shutdown service: tombstoned   (UmountPartitions: Terminate() shutdown-critical)
        5188.835 init: Remaining userspace processes except init:
L18015 5188.844 init: pid: 1876 name: (fx3-guard-loop.) ppid: 1 pgrp: 0 state: S
L18016 5188.845 init: pid: 3045 name: (sleep) ppid: 1876 pgrp: 0 state: S
L18017 5188.845 init: pid: 19067 name: (om.phoenix.read) ppid: 1 pgrp: 785 state: Z
        (others listed are all Z: ueventd, servicemanager x3, sscrpcd, light-qti; 124/125/136 = init subcontexts)
L18018 5188.846 sysrq: Terminate All Tasks                                          (sysrq 'e', SIGTERM to all but init)
L18020 5188.846 HANS: report signal-freeze failed, sig = 15, caller = 1, target_uid = 10066
L18047 5188.852 init: Cannot umount /dev/block/dm-13:/data/user/0 ...
        5188.852-.856  /data_mirror/* x8, /data/cache, modemdump, persist, metadata -> Umounted OK
        5188.856 init: Cannot umount /dev/block/dm-13:/data ...   (first)
        ... the same pair every ~100 ms, 29 "Cannot umount .../data opts" lines in total ...
L18126 5191.698 init: Unmounting /dev/block/dm-13:/data ...
L18127 5191.698 init: Cannot umount /dev/block/dm-13:/data ...     <-- LAST LINE IN SLOT
```

Observations:
- The service-stop SIGTERM/SIGKILL phases took 1.6 s. They do not reach `fx3-guard-loop.sh` because it is untracked (KSU `nohup`, `pgrp 0`). Only the sysrq `e` reaches it.
- `/data/user/0` (bind of `/data/data`, mount 241, a child of `/data`) fails once. Every later pass retries only `/data`. A child mount that is still mounted is enough on its own to make `umount("/data")` return EBUSY.
- The retry loop matches AOSP `UmountPartitions()`: 100 ms sleep, `timeout = shutdown_timeout - elapsed`. `ro.build.shutdown_timeout` is empty, so it defaults to 6 s. After the timeout, AOSP does `umount timeout, last resort...`, then sysrq `i`, then `UmountPartitions(0ms)` with `MNT_FORCE`, then `sync`, a 100 ms sleep, `F2FS_IOC_SHUTDOWN(FULLSYNC)`, and finally `RebootSystem()`. **None of those lines is in the slot.**
- The voice-nr5g reboot (2085.428 to 2091.392, last line) shows the same `/data/user/0` + `/data` EBUSY with **no** phoenix zombie. Its only extra live process was `fx3-guard-loop.` (pid 1841, state R). That reboot completed normally.

## 2. Live-device holders (current boot, read-only)

| Item | Evidence | Holds `/data` at shutdown? |
|---|---|---|
| `fx3-guard-loop.sh`, pid 1847 (`u:r:ksu:s0`, ppid 1, pgid 0, init mnt ns) | `fd 10 -> /data/local/tmp/fx3-guard-loop.sh`, cwd `/`; `SigCgt` includes SIGTERM (mksh `trapsig`, no user trap, so it exits on TERM) | **Yes**, until sysrq `e` (about 3 s into shutdown). Not after. |
| Its source on the device | `case "" in reboot*...`, `[ "running" = "stopping" ]`, `[ "" != "1" ]`: the `$(getprop sys.powerctl)`-style expansions were expanded away at write time | The shutdown-exit logic can never fire |
| `/data/adb/service.d/fx3-guard.sh` | `nohup /data/local/tmp/fx3-guard-loop.sh >/dev/null 2>&1 &` | Launcher |
| Other service.d scripts (`fx3-boot-snapshot`, `fx3-crash-capture`, `fx3-s2idle-guard`, `fx3-satellite`) | One-shot; nothing resident (`ps`) | No |
| KSU modules: `cos17_boot_adbd_5555`, `fx3-sensor-num3`, `fx3-wifi-suspend-fix`, `hybrid_mount` | No resident processes. `fx3-wifi-suspend-fix` `mount --bind` is **not present** in init's mountinfo | No |
| hybrid_mount (metamodule, `hybridmount.ko` loaded, refcnt 0) | KSU logcat: `plan: ... vfs_modules=0`; ext4 `modules.img` on loop46 staged, then `mount execution failed ... copy overlay layer SELinux context /vendor/firmware`, followed by `rollback ... storage teardown complete` | No: no overlay, no loop, no VFS `kern_path` refs |
| Loop devices | loop0–45 all back `/system*/apex`, `/system_ext/opex`, `/my_stock/opex`; none on `/data` | No (apex loops are unmounted by apexd before the umount loop) |
| Swap | `/dev/block/zram0` only; init logs `No zram backing device configured` | No |
| Mount namespaces | 593 tasks in `mnt:[4026531841]` (init ns). All other namespaces belong to zygote, system_server or apps (listed). init fds 13 and 14 both point to `mnt:[4026531841]` | All are killed before the umount loop |
| `com.phoenix.read` (uid 10066) | Today it is cgroup-v2 frozen (`cgroup.freeze=1`, all 245 threads in `do_freezer_trap`), with many fds under `/data/data/com.phoenix.read/...`. Its `/data/user/0` is `master:60` (a slave of init's peer group) | Only while alive. SIGKILL breaks the cgroup-v2 freezer. HANS `send_signal_handler()` only calls `hans_report()` and prints `report signal-freeze failed` because system_server/athena is gone (`-111`). It does not drop the signal. `is_frozen_tg()` also tests `group_leader`, so a frozen **zombie** leader re-triggers the message on every signal |

Conclusion for §2: the guard loop is the only confirmed userspace holder, and it is gone after sysrq `e`. Nothing visible from userspace explains EBUSY from 5188.9 to 5191.7 s.

## 3. Why the capture stops at 5191.698 (writer mechanics)

From `kmsg-wb/oplus_kmsg_wb.c`:
- `reserve_log_main` drains kmsg and does a synchronous `write_bdev_sync()` (O_DSYNC + `blkdev_issue_flush`). It then sleeps `wait_event_interruptible_timeout(..., PER_LOOP_MSEC=500)`.
- It only registers on `panic_notifier_list`. There is **no reboot notifier**. In `panic()`, `smp_send_stop()` runs before the notifiers, so neither the `op_kernel_log` nor the `panic_flush` kthread can run. Lines emitted at or after panic, and anything in the last <500 ms window before UFS stops, are lost.
- sysrq `i` (`send_sig_all(SIGKILL)`) skips `PF_KTHREAD`, so it does not stop the writer.

So: if the kernel had still been alive with UFS writable at the next poll (≤ ~5192.2 s), the `umount timeout, last resort` line (~5191.8 s) would have been persisted. It was not. Therefore by about 5192.2 s either `kernel_restart()`/`device_shutdown()` had quiesced or broken UFS writes, or the machine stalled hard. Combined with the ~105 s gap before the next kernel's t=0, the most likely failure point is **inside the kernel restart path after init's `RebootSystem()`**. A long D-state stall there would be recovered by hung-task panic plus `panic=20` (both are armed by `fx3-crash-capture.sh` and the guard). This is a hypothesis to confirm with D2.

Wall-clock mapping: boot 2200 `5184.052 ↔ 01:06:00` UTC (consistent with `4809.079 ↔ 00:59:45`). Boot 2201 `9.071 ↔ 01:08:02` and `69.080 ↔ 01:09:02`. Bootstat history has `reboot,shell,1796778484` = 09:08:04 CST, and the snapshot dir is `20261209-090805`. Later WLAN stamps in boot 2201 jump (`421 s ↔ 15:39`), but the early-boot stamps used here are self-consistent.

## 4. Root cause statement

- **Symptom:** repeated `init: Cannot umount /dev/block/dm-13:/data ... Device or resource busy`.
- **What the evidence supports:** the umount loop was bounded by init's 6 s clean-shutdown timeout, and it is not the hang. The confirmed userspace contributor is the KSU-launched, untracked `fx3-guard-loop.sh`. It runs from `/data/local/tmp` and keeps fd 10 open, it is only killed by sysrq `e`, and its exit-on-shutdown code is broken. A second, persistent holder, after sysrq `e` and not visible from userspace, keeps `/data/user/0` and therefore `/data` busy on **every** reboot, including ones that complete. It is unidentified.
- **What the hang most likely is:** a stall **after** init gives up on `/data` and calls `RebootSystem()`. The stall is in `kernel_restart` / `device_shutdown` / `machine_restart` (candidates: a driver `.shutdown` such as esoc/MHI/CNSS/UFS, or `fx3_reboot_mode`). The writer cannot see it because it has no reboot hook and a 500 ms poll. Recovery took about 95 s beyond a normal reboot, consistent with hung-task panic plus `panic=20`.

## 5. Minimal, reversible fix and diagnostic plan

Order: cheapest and safest first. Each step is one reviewed run. Nothing here touches `adfr_config`, the sensor/SSC module or `fx3-s2idle-guard.sh`.

**F1. Fix the guard loop so it never holds `/data` (userspace, reversible).**
- Run it from tmpfs, not `/data`. In `fx3-guard.sh`: `cp /data/local/tmp/fx3-guard-loop.sh /dev/fx3-guard-loop.sh && nohup sh /dev/fx3-guard-loop.sh >/dev/null 2>&1 &`. Keep `cd /`.
- Regenerate the loop with the expansions quoted, so the file really contains `case "$(getprop sys.powerctl)" in ?*) exit 0;; esac`, `[ "$(getprop init.svc.vold)" = stopping ] && exit 0`, and `trap 'exit 0' TERM HUP`.
- Rollback: restore the previous two files (keep `.bak` copies). Expected effect: removes the only confirmed userspace `/data` holder. It will **not**, on its own, remove the remaining EBUSY or the post-timeout stall.

**D1. Identify the persistent `/data/user/0` holder (diagnostic only, reversible).**
- Add a one-shot KSU `service.d` helper that is copied to and run from `/dev` (tmpfs). It uses `trap '' TERM` so it survives sysrq `e` (sysrq `i` at the timeout kills it). It waits for `sys.powerctl` to become non-empty, then for `init.svc.vold != running`, and writes the following to `/dev/kmsg`:
  - for each remaining pid: `Threads`/`State` from `/proc/$p/status`, `ls -l /proc/$p/fd /proc/$p/cwd`, and the `dm-13` lines of `/proc/$p/mountinfo`;
  - then `echo w > /proc/sysrq-trigger` to list blocked (D-state) tasks.
- It must keep no fd on `/data`. `sysrq=1` is already set. Remove it after one capture.
- Optionally, arm `r:fx3umnt do_umount ret=$retval` / `propagate_mount_busy` kprobes. Note that tracefs output does not go to kmsg, so this needs a manual pull, which is only possible if the device survives.

**D2. Make the post-timeout stall visible (kernel module, reversible by reverting the .ko).**
- In `oplus_kmsg_wb.c`, add a `register_reboot_notifier()` with high priority. It sets `force_flush_req`, wakes `wb_wq` and waits up to ~200 ms for a flush. While `system_state != SYSTEM_RUNNING`, it drops `PER_LOOP_MSEC` to ~50 ms.
- Before the test reboot, enable `echo Y > /sys/module/kernel/parameters/initcall_debug` (runtime and non-persistent). `device_shutdown()` will then log `dev_info(dev, "shutdown\n")` per device, and the last persisted device names the hanging `.shutdown`.
- UFS shuts down late in reverse-registration order, so most driver lines will land.
- Rollback: reflash the previous `oplus_kmsg_wb.ko`, using the existing boot image path.

**F2 (only after D1/D2 name the culprit).** Fix the specific holder or driver `.shutdown`. If the remaining EBUSY turns out to be harmless kernel-side pinning, leave it: init already uses `F2FS_IOC_SHUTDOWN(FULLSYNC)` when `/data` stays mounted, so data integrity is preserved.

## 6. Risks and caveats

- The ~105 s gap depends on the WLAN UTC stamps and the PMIC RTC. Early-boot stamps are consistent across both boots, but bootloader time is not measured here.
- I did not observe the hung-task panic itself; it would not be persisted by design (§3). User confirmation (2026-12-09 follow-up): during the hang the screen was **black and the keys gave no response at all**; the host also saw no USB enumeration (not fastboot/9008, no ramdump display). This is consistent with a kernel-level stall (device_shutdown/machine_restart hang, or hung-task panic with a blank panic display and `panic=20`), and rules out a userspace-only freeze with a lit screen, but by itself it does **not** discriminate panic from a driver `.shutdown` hang. The ~105 s log-to-next-kernel gap remains the timing evidence.
- The voice-nr5g "completed" reboot has the same EBUSY pattern, so EBUSY is necessary context but not sufficient to hang. The hang may be intermittent and depend on which drivers or esoc are active at shutdown.
- D1's helper deliberately survives sysrq `e`. It must live on tmpfs and hold nothing on `/data`, otherwise it becomes a holder itself.
- `initcall_debug` adds kmsg volume during shutdown only.
- Not done (forbidden or unneeded): no reboot, kill, setenforce or file change on the device.

## 7. Side findings (out of scope, for the owners)

- `fx3-wifi-suspend-fix` is **not effective** this boot. `/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini` reads `gEnableLpassSupport=1` (stock). hybrid_mount's overlay attempt failed on SELinux context copy and rolled back, and the module's own `mount --bind` is not present in init's namespace.
- Boot 2201 (`fx3_crash/20261209-091930`, slot 1) ends in `printk: Suspending console(s)` / `hdd_suspend_wlan` at 631.84 s. That is an s2idle sleep-death and a separate issue.
