# REPORT: adbd exit(1) in r44 (offline review)

Reviewer: Claude Opus 5.5 (research sub-agent), 2026-12-01. Offline only. I ran no device or fastboot
commands. Nothing was flashed, pushed or merged, and no subagents were used.

## 1. Verdict

**Root cause, high confidence:** r44 exec'd adbd **too early**. At exec time apexd-bootstrap was still
running, and init had not yet generated the APEX linker configuration. The bionic dynamic linker therefore
had no `/linkerconfig/com.android.adbd/ld.config.txt`. It fell back to the early-init placeholder
`/linkerconfig/ld.config.txt`, which contains only `#`, and then to the unisolated "no-config" default
namespace (`/system/lib64:/odm/lib64:/vendor/lib64`). adbd could not be linked there. When linking fails,
bionic prints `CANNOT LINK EXECUTABLE …` to stderr and calls `_exit(EXIT_FAILURE)`. That is exactly
`wait_status=0x100`. The helper's stdio is `/dev/null` and logd was not running yet, so the message was
lost.

- **Proven from logs and source:**
  - adbd was exec'd after the APEX mount set was snapshotted and before the linker config existed.
  - Every *other* reachable fatal path in adbd ends in `abort()`, which is SIGABRT and not status 1. The
    two remaining `exit 1` sources inside adbd are ruled out by r44's argv and properties.
- **Not proven offline:** which library or symbol failed. The adbd APEX binary is not on the host. r45
  relays adbd's stderr into kmsg so the linker message will be visible directly.

**The leading hypothesis is refuted.** It claimed libminijail is built with `USE_EXIT_ON_DIE`. It is not:
- `USE_EXIT_ON_DIE` is not set for `libminijail`, either in the copied android12 `Android.bp`
  ([Android.bp:69-85](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-adb/Android.bp:69))
  or in AOSP main
  ([external_minijail__Android.bp](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/external_minijail__Android.bp)).
- Without that flag, `do_fatal_log()` calls `abort()`
  ([util.c:87-91](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-adb/util.c:87)).
- Even if an OEM had enabled the flag, none of the `minijail_enter()` steps can fail here. The helper runs
  as uid 0 with full capabilities, `/proc/sys/kernel/cap_last_cap` is readable, and SELinux is permissive.

**Correction to the brief:**
- The userspace is **not Android 12**. The build fingerprint is
  `OnePlus/PEDM00/OP4E5D:17/CP2A.260605.016/C.3601857-f47121-f4775e`
  ([r44-reserve5-log.txt:3988](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/evidence/r44-reserve5-log.txt:3988)),
  on an R vendor (`com.android.vndk.v30`, line 3670). The APEX list includes crashrecovery, profiling,
  uprobestats and telephonycore, which are Android 15+ modules.
- So `aosp-adb/` is the wrong branch. I re-checked every claim against AOSP **main** and saved the files in
  [aosp-main/](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/SHA256SUMS).
- Modern adbd adds one new `_exit(1)` path, trade-in mode (§3, H2).

## 2. Evidence chain (r44 reserve5 kmsg, monotonic µs)

Line numbers below refer to [r44-reserve5-log.txt](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/evidence/r44-reserve5-log.txt).

| t (s) | line | event |
|---|---|---|
| 2.448779 | 3722 | helper: `/linkerconfig/ld.config.txt` appears. This is init.rc's placeholder: `write /linkerconfig/bootstrap/ld.config.txt \#` plus `mount none /linkerconfig/bootstrap /linkerconfig bind rec` ([init.rc:63-71](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/system_core__rootdir_init.rc:63)) |
| 2.369803 | 3600 | init `exec_start apexd-bootstrap` |
| 3.051177 | 3767 | helper: `linker64` visible (runtime APEX mounted) |
| 3.152 | 3814 | helper: `/apex/com.android.adbd/bin/adbd` visible, so the helper gate passes |
| **3.153100** | 3817 | helper `unshare(CLONE_NEWNS)` + `MS_PRIVATE`. **The APEX mount set is frozen for adbd from here** |
| 3.154171 / 3.155096 | 3829 / 3837 | apexd still mounting (loop37, loop38 erofs). These mounts never reach the private namespace |
| 3.156188 | 3846 | `apexd-bootstrap: Activated 39 packages` |
| **3.164123** | 3893 | **`adbd_exec_begin`** |
| 3.188373 | 3904 | `apexd-bootstrap: OnBootstrap done` |
| 3.193178 | 3905 | init: apexd-bootstrap exited, so `perform_apex_config --bootstrap` starts |
| 3.205782 | 3918 | init parses `/apex/com.android.adbd/etc/init.rc` |
| 3.237438 | 3936 | `linkerconfig` (T312) is running and writing `/linkerconfig/*` |
| **≤3.257594** | 3937 | **`adbd_exit wait_status=0x100`** (the helper polls every 100 ms, so the real exit is anywhere in 3.164–3.257) |
| 3.291284 | 3940 | init: `linkerconfig generated /linkerconfig with mounted APEX modules info` |
| 3.291337 | 3941 | `perform_apex_config … took 96ms` |

adbd was exec'd 29 ms before apexd-bootstrap exited. It was also exec'd before `perform_apex_config` even
started, so the per-APEX linker configuration could not exist yet. The helper's readiness gate
([early-adb-r44.c:259-268](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/evidence/early-adb-r44.c:259))
checked only `/linkerconfig/ld.config.txt`, and that file is the `#` placeholder from 2.45 s onward.

**Linker behaviour (bionic main):**
1. For `/apex/<name>/bin/*`, the linker first looks for `/linkerconfig/<name>/ld.config.txt`. It was absent
   ([linker.cpp:3535-3546](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/bionic__linker_linker.cpp:3535)).
2. It then uses `/linkerconfig/ld.config.txt`, which here is `#`
   ([linker.cpp:3576-3614](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/bionic__linker_linker.cpp:3576)).
3. A file with no `dir.` section hits `kEndOfFile` and returns false
   ([linker_config.cpp:210](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/bionic__linker_linker_config.cpp:210)).
   The linker then calls `init_default_namespace_no_config()`, which searches only `/system/lib64`,
   `/odm/lib64` and `/vendor/lib64`
   ([linker.cpp:3510-3530, 3658](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/bionic__linker_linker.cpp:3658)).
4. adbd's APEX-private libraries in `/apex/com.android.adbd/lib64` are not reachable from that namespace.
   This applies to `libadb_pairing_*`, `libadbconnection_*`, and the module's own
   `libbase`/`libc++`/`libcrypto`, which may be version-skewed against the OEM `/system/lib64` copies.
   Per-APEX `libadbd` lists them as shared deps
   ([adb Android.bp](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/packages_modules_adb__Android.bp)
   around lines 750-770 and 850-866). The result is "library not found" or "cannot locate symbol".
5. `__linker_cannot_link()` leads to `__linker_error()`, which writes to `STDERR_FILENO` and the logd
   socket and then calls **`_exit(EXIT_FAILURE)`**
   ([linker_debug.cpp:80-105](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/bionic__linker_linker_debug.cpp:98)).
   It is not `_exit(127)` and not a signal.

**Why nothing was logged:**
- kmsg fd 17 is `FD_CLOEXEC`
  ([r44:504](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/evidence/early-adb-r44.c:504)).
- fds 0–2 are the wrapper's `/dev/null`.
- logd does not start until after early-init.

## 3. Every path to clean exit status 1, ranked

The helper itself is excluded: an `execve` failure ends in `_exit(127)`, i.e. `0x7f00`, and is logged
([r44:483-485](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/evidence/early-adb-r44.c:483)).
`0x100` therefore came from the new process image.

| # | Path | exit code | Verdict in r44 |
|---|---|---|---|
| **H1** | bionic linker `__linker_error` → `_exit(1)`, from a missing APEX linker config and/or the frozen private mount set | 1 | **Root cause.** Timeline proves the precondition; every other `1` source is excluded |
| H2 | `enter_tradeinmode()`: `selinux_android_setcon(NULL)` fails → `_exit(1)` ([tradeinmode.cpp:41-61](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/packages_modules_adb__daemon_tradeinmode.cpp:41)). The helper passes no `--tim_seclabel` | 1 | Requires `persist.adb.tradeinmode=1` *and* the aconfig flag. Persist properties are not loaded at early-init, so ~nil. r45 logs the value |
| H3 | getopt default `return 1` ([main.cpp:361](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/packages_modules_adb__daemon_main.cpp:361)) | 1 | Refuted: `--device_banner=device` is a valid `required_argument`. r45's stderr relay would show getopt's message |
| H4 | minijail `die()`/`pdie()` with `USE_EXIT_ON_DIE` | 1 | Refuted: the flag is not in AOSP builds, the default is `abort()`, and no `minijail_enter` step can fail as root/permissive |
| — | libbase `LOG(FATAL)`/`PLOG(FATAL)`/`CHECK` (drop_privileges cap_*, watchdog, usb, adbd_auth epoll/listen, `close_stdin`, trace) | SIGABRT `0x6`/`0x86` | Wrong status |
| — | `adb_utils error_exit()` | 1 | No caller on the daemon start path in main. `setup_adb`/`init_transport_socket_server` runs only without USB or with TCP props; `network_gate` rejects TCP props and ep0 exists |
| — | libcutils `android_get_control_socket` / SEQPACKET | none | Not fatal (`PLOG(ERROR)`). SEQPACKET is the *correct* type: stock `socket adbd seqpacket 660 system system` ([adbd.rc](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/packages_modules_adb__apex_adbd.rc)). libadbd_auth re-`listen()`s it ([adbd_auth.cpp:101-115](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/frameworks_native__libs_adbd_auth_adbd_auth.cpp:101)); failure there would be `abort` |
| — | Detached auth thread | SIGABRT | `LOG(FATAL) "auth thread terminated"` |
| — | `usb_init` | none / SIGABRT | Retries; fatal paths abort |

**Q2, TCP fallback:** If `access(ep0)` failed after setuid, adbd would call `setup_adb({tcp:5555, vsock:5555})`.
Listener failures in the unshared netns are logged, not `exit(1)`. The question is moot anyway: ep0 is
reachable (Q3).

**Q3, FunctionFS on 5.15:**
- `rmode` is masked with `0555`, so `rmode=0770` gives root `S_IFDIR|0550`.
- `fmode` is masked with `0666`, so ep0 is `0660`.
- Both are owned by uid 2000
  ([f_fs.c:1539-1547, 1488-1498](/home/bruce/kernel_build/fx3_device_analysis/review-dwc3-iommu-sol-20261201/r38-build/kernel/drivers/usb/gadget/function/f_fs.c:1539)).
- The `/dev/usb-ffs` tmpfs is `0755`.
- So uid 2000 can traverse the directory and open ep0 read-write, and `access(F_OK)` succeeds.

Note that gid 1000 is AID_SYSTEM, not AID_ADB (1011). This is harmless because owner uid 2000 suffices.

**Q4, keys:** libadbd_auth only `access(R_OK)`s each key file and then calls `ReadFileToString`
(`O_NOFOLLOW` for `/data/misc/adb/adb_keys`). It needs no particular owner or label and never writes
([adbd_auth.cpp:407-427](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/frameworks_native__libs_adbd_auth_adbd_auth.cpp:407)).
A `0644` root-owned file is readable by uid 2000 through `0755` directories. A failure would only produce
an "unauthorized" state at connect time, never an exit.

## 4. r45 patch (minimal, buildable, built)

- Patch: [r45/early-adb-r45.patch](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/r45/early-adb-r45.patch),
  a unified diff against `evidence/early-adb-r44.c`.
- Full source: [r45/early-adb-r45.c](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/r45/early-adb-r45.c).

Changes:

1. **Fix (the root cause):** two entries are added to `readiness[]`
   ([r45:301-310](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/r45/early-adb-r45.c:301)):
   `/linkerconfig/com.android.adbd/ld.config.txt` and `/linkerconfig/apex.libraries.config.txt`.
   - linkerconfig writes `apex.libraries.config.txt` last, after the base and all per-APEX configs
     ([linkerconfig main.cc:441-443](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/system_linkerconfig__main.cc:441)).
   - linkerconfig runs only after apexd-bootstrap exits.
   - The gate is evaluated in the bootstrap namespace *before* the private `unshare`, and re-verified
     afterwards as `private_path`. So the snapshot now contains every APEX mount and a complete adbd
     linker config.
   - In r44 this would have passed at about 3.29 s, well within the existing 20 s deadline. If it never
     passes, the helper stops with `android_wait_timeout` and the final paths. That outcome is safe and
     informative.
2. **Diagnostics:**
   - A pipe relays adbd's fd 1/2 into kmsg as `FX3ADB ev=adbd_stderr`. Lines are sanitized, capped at 64
     lines total, and the pipe is `O_NONBLOCK`, so adbd can never block on a full pipe.
   - `adbd_exit` now decodes `exited/code/signal`.
3. **Preflight:** before any gadget, key or `/data` change, the helper forks
   `adbd --version` in the same chroot and namespace, with the same exec context and stdout/stderr relay
   (`preflight_out`). It is bounded to 3 s and SIGKILLed on timeout.
   - Linking happens before `main`, and `--version` returns before privilege drop, USB or sockets. So this
     proves or disproves H1 at no risk.
   - Any non-zero exit or signal stops the helper (`preflight_failed`) before the real adbd or UDC.
4. **H2 evidence:** the helper logs `persist.adb.tradeinmode` (`tradeinmode_prop`).

Unchanged:
- The gates: SELinux permissive, `ro.adb.secure=1`/`ro.secure=1`/`ro.debuggable=0`, network, USB owner,
  stale FFS, UDC.
- Auth: `adb_keys` and the SEQPACKET auth socket.
- The 85 s window and cleanup.
- There is still no attached mount before switch_root, and no retries.

**Build:** done offline in this directory. I staged byte-identical copies of the Sol
`build-offline.sh`/`edit-ramdisk.py`/`wrapper-addition.c`, plus `early-adb.c` = r45 source, and ran:

```bash
cd /home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201
bash build-offline.sh /home/bruce/.android/adbkey.pub
```

All pinned hashes verified: NDK clang, r39 image/kernel/cmdline, r36 wrapper/CPIO, DTB, packer. The
output was renamed to [r45-offline/](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/r45-offline/SHA256SUMS):

| artifact | sha256 |
|---|---|
| `r40.img` (the r45 candidate; the script hardcodes the name) | `5a068c910ee74643901ce33a04c42dacfdf8b1936c8e10f3239dcf5701553140` |
| `fx3-early-adb` (static, no INTERP/NEEDED) | `52caed6b3fd0f665eef59c592ce985b1122d1470c1b78a25e09c62fc0850c513` |
| `init` (wrapper, identical to r44) | `d7864c99503e1c1896175b564aace4acfa37a300bdd5ab53b771c887a9f6e739` |
| `initramfs-r40.cpio.gz` | `0a5159f386c779d9b6139b867e3e1a6c3a4bed98ce8525f539bd412ed9a0dd6a` |
| host public key (same as r44) | `72a77f185bf79b8fad505f1baf02dd7c1e774a26ba8f39001d1a0bc55107b1a1` |
| `r45/early-adb-r45.c` (= staged `early-adb.c`) | `9606be97df3a39c70a8a80bdcf7b29ab6345867fee6646444957af88d6c596c7` |
| `r45/early-adb-r45.patch` | `f4349d7614a16d35206a51dc9b96107dff5470bef2ba8b73130fd20bbae5857c` |

Kernel, DTB and cmdline are unchanged from r39/r44. Only the helper binary inside the ramdisk changed.

Git: `.gitignore` covers `*.img` and `*.cpio.gz`, but **not** `r45-offline/init` or
`r45-offline/fx3-early-adb`. Exclude those two ELF binaries when committing, and keep them hash-pinned via
`SHA256SUMS`.

## 5. Expected r45 FX3ADB sequence and discriminators

**Success:**

1. `start` through `pid1_chdir`, as in r44.
2. `android_path errno=2` for both new linkerconfig paths, then `errno=0` at about 3.29 s.
3. `bootstrap_ns`, `diagnostic_namespace` ×2, `private_path` ×7 (all 0), `property_init`, `android_ready`.
4. `property_gate` ×3, `tradeinmode_prop (unset)`.
5. `preflight_pipe`, `preflight_begin`, `preflight_out detail=Android Debug Bridge Daemon version 1.0.41 …`,
   then `preflight_status … exited=1 code=0 signal=0`. Here `exited` is the `WIFEXITED` flag, not the
   exit code.
6. `private_data` … `ep0`, `adbd_pipe`, `adbd_fork`, `daemon_auth_socket`, `adbd_exec_begin`.
7. `ffs_ready`, `ffs_link`, `udc_function`, `udc_bind_begin`, `attribute …/UDC`, `udc_readback`,
   `udc_function`, `udc_bound`.
8. `udc_state` (e.g. `configured` once the host enumerates).
9. `window_end` 85 s after bind.

| Observation | Meaning |
|---|---|
| `android_path_final errno=2 …/com.android.adbd/ld.config.txt` + `android_wait_timeout` | linkerconfig never produced the adbd APEX config on this build. Then gate on `apex.libraries.config.txt` only, or exec through the APEX-aware path (§7) |
| `preflight_out CANNOT LINK EXECUTABLE …` + `preflight_failed code=1` | **H1 confirmed despite the gate.** The named library/symbol is the next fix |
| `preflight_status code=0`, then real adbd `adbd_exit code=1` with `adbd_stderr` empty | Points to H2 (check `tradeinmode_prop`) or another in-process `_exit(1)` |
| `adbd_stderr adbd: unrecognized option …` | H3 (argv) |
| `adbd_exit … signal=6` | A `LOG(FATAL)`/`CHECK`/minijail abort. The message is in logd only. Next step: run with logd up, or read the tombstone |
| `ffs_ready_timeout` with adbd alive | adbd linked and running but did not write FFS descriptors. Investigate the usb.cpp ep0 open as uid 2000 (Q3 says it should work) |
| `usb_owner`/`usb_handoff` | Stock USB HAL/init claimed the gadget. Existing gate behaviour; cleanup runs |
| `preflight_timeout` | adbd hung before `main` (unexpected). It was killed; boot continues |

## 6. One-run plan for tonight (second PEDM00 over USB)

Standing approval comes from
[DEVICE_AUTHORIZATION.md](/home/bruce/kernel_build/fx3_device_analysis/DEVICE_AUTHORIZATION.md).
The rules are: one run, the same `fastboot boot` path as r44 (`e4f-r44-run-20261201T100939Z/logs/fastboot-boot.txt`),
no flash, and no slot or vbmeta changes.

1. **Pre-checks (stock 4.19, rooted adb):**
   - Record `adb devices -l`. The serial **will differ from `7f95dee9`**, so pass the new serial
     explicitly everywhere and refuse to run if more than one USB device is attached.
   - Record `getprop ro.boot.verifiedbootstate` (must be `orange`) and `uname -r`
     (`4.19.325-perf+`).
   - Record the build fingerprint. It must be `…OP4E5D:17/CP2A.260605.016/C.3601857…`. If it differs, the
     source analysis still holds but the hashes do not.
   - Capture reserve5 pre-image and identity exactly as for r44 (`raw/oplusreserve5-pre.img`, sha256).
   - Verify the `r40.img` sha256 = `5a068c91…553140`.
2. **Host captures, started before boot:**
   - `dmesg -w` on the host, filtered for `22d9:2767` / `Find X3 early ADB` (enumeration proof).
   - `adb track-devices -l` with UTC timestamps.
   - `lsusb` sampled each second.
3. **Boot:** `fastboot -s <serial> boot r45-offline/r40.img`, once.
4. **Probe loop:** start polling as soon as fastboot returns. Poll `adb -s <serial> get-state` every
   0.5 s, bounded to 120 s total. The device's own window is about 3.5 s to 89 s after kernel start. The
   first time the state is `device`, run once each and save the output:
   - `adb -s <serial> devices -l` → `device`, not `unauthorized`
   - `adb -s <serial> shell id` → `uid=2000(shell) gid=2000(shell) groups=…1011(adb)…`
   - `adb -s <serial> shell uname -r` → `5.15.*`
   - `adb -s <serial> shell cat /proc/cmdline | tr ' ' '\n' | grep fx3` (proves this kernel)
   - Do nothing else: no push, no root, no reboot command.
   - If the state is `unauthorized`, record it and stop. Do not change keys.
5. **After return to stock:** the device returned to 4.19 in about 98 s in r44 (`r44-run.log`). Capture
   reserve5 post-image and tail with the same tooling (`read-reserve5.sh` / recovery-automation), then
   extract `FX3ADB` lines. If the device does not return, follow the existing manual recovery to stock
   #155. Never retry the image.
6. **Classify** using the §5 table. Success means all three adb outputs above plus `udc_bound` in kmsg.

## 7. Risks, uncertainties, rollback

**Uncertain:**
- The exact unresolved library or symbol. r45 shows it in `preflight_out` if the gate is insufficient.
- Whether this OEM A17 linkerconfig emits `/linkerconfig/com.android.adbd/` in the bootstrap pass. AOSP
  main does, for any APEX with `bin/`
  ([main.cc GenerateApexConfiguration](/home/bruce/kernel_build/fx3_device_analysis/review-adbd-exit-opus-20261201/aosp-main/system_linkerconfig__main.cc:322)).
  If it does not, the run fails safely with `android_wait_timeout` at about 21 s, with the paths logged.

**Residual run risks:**
- A vendor `init.*usb*.rc` may react to `sys.usb.ffs.ready=1`. The existing `usb_taken()` gate stops the
  helper and cleans up.
- The helper now waits for early-init to finish. This adds about 0.13 s.
- The preflight leaves no persistent state.

**Boot safety is unchanged from r44:**
- The helper is a side process of PID1. Every exit path is `stop()`, which runs `atexit` cleanup
  (unbind, kill, rmdir).
- No partitions or slots are written, and the image is `fastboot boot` only.
- **Rollback** is to reboot to stock #155 (automatic in r44) or use the documented recovery path.

**Not changed:** auth stays strict. `ro.adb.secure=1` and auth required, with pre-provisioned key only.
There is no `--root_seclabel` and no TCP.

**If H1 recurs after the gate:** the next minimal step is to exec through
`/apex/com.android.runtime/bin/linker64 /apex/com.android.adbd/bin/adbd`, which uses the same config
lookup. Better, delay until `/linkerconfig/com.android.adbd/ld.config.txt` exists and use the library
named in `preflight_out`. Do not add `LD_LIBRARY_PATH` hacks before seeing the message.

Files written by this review, all inside this directory:
- `REPORT.md`
- `r45/`
- `r45-offline/`
- `aosp-main/` (fetched AOSP main sources, hash-listed)
- staged build inputs: `build-offline.sh`, `edit-ramdisk.py`, `wrapper-addition.c` (byte-identical to the
  Sol copies), and `early-adb.c` (= r45 source)
