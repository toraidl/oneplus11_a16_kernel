# Stage 4 offline delivery

**Package and replay verified. The Stage 4 first boot is pending.**

| Artifact | SHA-256 |
|---|---|
| Stage 1 boot image | `2cd5d845c04c2f745e58acf642b8a2824445ef185b27541f8148ef8ac6663032` |
| Stage 4 boot image, 96,907,264 bytes | `2d59ad5fe2e60a7d96c8adbe91edd43a722bf418df268a1c1398e34da9092ae1` |
| Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae` |
| Bootconfig footer, 140 bytes | `87929f6a915f38953e0bccf23099acbce703c95e6d8981e7c6d7d7d2fa02a22c` |

[Image](boot.img) · [SHA256SUMS](SHA256SUMS) · [Build transcript](logs/build.log) · [Packed-image verification](logs/pack-verify.log) · [First-boot checklist](FIRST-BOOT-CHECKLIST.md)

## Stage 3 evidence

The raw 2 MiB reserve5 tail decodes with boot magic `0x46583345b9c1da98` and 365 valid main blocks. At 214.669487 s, logd recorded `system_server` PID 2004. At 214.670555 s it recorded `com.android.systemui` PID 3499. This establishes activity in the Android UI stack. An interactive display and `sys.boot_completed` are unverified. The last committed kernel record is binder I/O metrics at 215.146243 s. The outer logger heartbeat was at 214.602 s with 1,333 written blocks, `disk_frozen=0`, `ram_evicted=0`, and a loss counter of 23,776. The main header subsequently reached 1,346 writes. The last-known page committed at 214.772 s. The surviving tail contains no terminal panic, oops, lockup, SWT or BatteryService shutdown checkpoint. The operator observed a hard freeze and reset the device. The final disk record bounds the persisted prefix. The freeze mechanism and its exact instruction remain unknown. [Decoded records](../slice-battery-stage3/run1/reserve5-stage3-log.txt) · [CRC and channel report](../slice-battery-stage3/run1/reserve5-stage3-report.json)

The Stage 3 probes repeatedly reported `root_error=2`, missing proc/sysfs paths, and command `error_127`. The USB log shows stock transport 52 before the gap and stock transport 53 after it, with no candidate enumeration in the intervening samples. The host logcat and timeline therefore provide stock or host-side transport evidence. Stage 1 kept SMB5 and supported a longer ADB capture. The first Stage 4 boot will test whether keeping SMB5 restores observability with the shim removed. [OTG USB polling](../slice-battery-stage3/run1/usb.txt) · [Host timeline](../slice-battery-stage3/run1/timeline.txt) · [Stock logcat](../slice-battery-stage3/run1/logcat.txt) · [Stage 1 incident review](../SOL-VERDICT-PART2.md)

## Ramdisk delta from Stage 1

```text
added    fx3-stage4-probe
changed  init
changed  lib/modules/5.15/modules.dep
changed  lib/modules/5.15/modules.load
removed  lib/modules/5.15/fx3_battery_bringup.ko
```

`modules.load` and `modules.dep` each lose exactly the shim row. `qpnp-smb5-main.ko` stays on line 44 of the load list. Raw CPIO records for all 125 surviving modules, their relative order and every other unmodified member match Stage 1. The boot header delta is confined to the ramdisk size field. The image has no `camera.ko`, and the build uses the pinned kernel, DTB and bootconfig with the original vendor camera provider configuration. [Exact CPIO delta](CPIO-DELTA.txt) · [Verifier](pack-battery-stage4.py)

The port retains the upstream FastRPC storm filter, five-second progress lane, first-occurrence and checkpoint lanes, and logger heartbeat. The separate `last_known` timer targets two seconds and alternates CRC- and boot-ID-bound pages after successful writes. Each frame keeps the last three admitted kmsg messages in order, with their original microsecond timestamps and the first 80 bytes of each message. Early frames declare how many lines are available. The latest five-second probe sample carries its own timestamps. One main-ring page was reassigned to the `lockup_config` event. The 2 MiB region still holds the two alternating pages, 64 checkpoint pages, heartbeat and marker. [Init and admission path](tools/init-stage4.c) · [Progress and context](tools/stage4-progress.inc) · [Decoder](tools/parse_reserve5_stage4.py)

The wrapper opens its mount namespace handle before handing PID 1 to `/init.stock`. A probe fork uses that handle to refresh its root and working directory from the live mount tree after Android moves the system mount to `/`. This probe avoids lookup through the obsolete ramdisk `/proc/1/root`. It invokes `/system/bin/getprop`, `/system/bin/lshal` and `/system/bin/service` by absolute path. The process sampler reads `/proc/<pid>/task/<pid>` directly for identity and timing. The command child delivers `execv` errno over a close-on-exec pipe. Output distinguishes `errno_2`, `errno_13`, timeouts, and a command that actually exits 127. Namespace errors are recorded as `view_errno`. The inherited legacy emitter still exists and its pre-handoff property messages carry the old format. Use `FX3ST4 boot_progress` for this probe's result. [Probe source](tools/stage4-probe.c)

## Lockup controls

PID 1 uses a temporary procfs mount to attempt each write before the stock handoff. It then detaches that mount and removes the directory. The logger queues the signed result for each knob in the durable `lockup_config` event. A result of `0` means the whole value was written and a negative result is a Linux errno. The wrapper also emits the record to kmsg when available. The page is flushed when the reserve area opens. The prior delayed writer that set the hung task timeout to 10 seconds was replaced, so it cannot overwrite the requested 60 seconds.

| Kernel sysctl | Requested value | Static evidence from pinned Image |
|---|---:|---|
| `panic_on_oops` | 1 | Present |
| `panic` | 20 | Present |
| `hung_task_timeout_secs` | 60 | Present, `CONFIG_DETECT_HUNG_TASK=y` |
| `hung_task_panic` | 1 | Present, `CONFIG_DETECT_HUNG_TASK=y` |
| `softlockup_panic` | 1 | Present, `CONFIG_SOFTLOCKUP_DETECTOR=y` |
| `hardlockup_panic` | 1 if present | Absent from IKCONFIG and the Image's sysctl name strings for the hard-lockup detector |
| `panic_on_rcu_stall` | 1 if present | Present, `CONFIG_TREE_RCU=y` |
| `panic_on_warn` | 0 | Present |

The two Stage 1 all-CPU backtrace knobs are also attempted with value 1. Static presence is based on embedded IKCONFIG and exact name strings. Use the runtime event to confirm writes and compare live values if a later init action changes them. The expected hard-lockup result is `-2` (`ENOENT`) if procfs mounted successfully. [Pinned-image inspection](logs/pinned-lockup-sysctls.log) · [Pre-handoff writer](tools/lockup-config.inc)

## Verification and remaining limits

- `--build` and `--verify` passed. Packed `init` and `fx3-stage4-probe` are static little-endian AArch64 ELFs and match the compiled inputs. `sha256sum -c SHA256SUMS` passed. [Verification transcript](logs/pack-verify.log) · [Checksum check](logs/sha256-check.log)
- The host replay consumed 8,759 committed Stage 3 kmsg rows through 215.146243 s, then stretched 19 recorded Stage 2 retry samples into 26,771 additional retry inputs. Twelve were newly admitted in that stress phase. It reached 568 s with 1,773 main-block writes, `ram_evicted=0` and `disk_frozen=0`. The decoded alternating pages were at 566 and 568 s with the exact three expected clipped lines in the newest frame. A torn 570 s write preserved the 568 s frame. Forty-eight progress checkpoints, a separately decoded `lockup_config`, and foreign-boot filtering also passed. [C replay transcript](logs/replay.log) · [Readback transcript](logs/replay-readback.log)
- Host probe tests distinguished `ENOENT`, `EACCES` and a real child exit of 127. They also exercised PID and command parsing and timeout cleanup. Runtime root visibility, Android SELinux, USB enumeration and ADB authorization remain to be checked on PEDM00. The SMB5 battery and Type-C path still need physical validation. [Probe test](logs/probe-test.log)
- NMI watchdog detection, where available, and soft-lockup detection depend on a CPU being able to take the relevant interrupt. This image lacks the generic hard-lockup panic knob. A fully wedged SoC may stay silent. If the configured controls apply and host, UI and durable records all stop without a panic, that favors failure beyond the enabled detectors' visibility. Simultaneous loss of log persistence or power can produce a similar cutoff. Two seconds is the intended capture interval while the logger is scheduled and reserve writes complete. Printk overruns and incomplete final writeback can still widen that interval.

There is no offline package blocker. Device behavior and the source of the Stage 3 freeze remain open.
