# E5C4 Find X3 audio pd-mapper helper-spawn diagnostic image

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5C4-kona-audio-pdmapper.img`
- SHA-256: `2671e3f16237bf8614b52eaa9c73f4335d0e52204c16c1822ada1b111d5a4632`
- Size: 84557824 bytes
- Base: E5BV `cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35`
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Exact change

E5C4 is a one-record ramdisk helper delta on E5BV. Zero fstab, vendor, system, module, DTB, Image, command-line or rc-overlay change:

1. `fx3-drm-test` (2,177,992 bytes in E5BV) is replaced with the E5C4 build
   (`src/fx3-e5c4-start.c`): identical E5BQ ADSP logic — 6 s `START_FLOOR`,
   8 s observe, 4/5.5/6/7/10/18/24 s checkpoints, firmware-path/MDT readback,
   `start` write + state poll, `start_trace`/`probe_trace` snapshots, 8 MiB
   log buffer assumption, token-zero CORE/q6core instrumentation untouched,
   +130 s watchdog — plus one addition: after a successful ADSP start the
   helper forks a mapper child that (i) setsid-detaches, (ii) adopts PID 1's
   post-switch root via `/proc/1/root` + `fchdir`/`chroot` (the proven
   FX3ADB `pid1_chroot` path), (iii) stats `/vendor/bin/pd-mapper`,
   (iv) drops to `system:system` (UID/GID 1000, the stock
   `vendor.pd_mapper` user/group in
   `pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc`), and
   (v) `execl`s the stock binary with no arguments. All spawn steps are
   traced to `/dev/fx3-e5bq-diag.txt` (path unchanged for runner
   compatibility) and to kmsg under the `FX3E5C4` tag.
2. The E5C0 `init.qcom.rc` ramdisk overlay is RETIRED (not carried forward):
   E5C0 run 1 proved it misses post-switch (`Unable to read config file
   '/init.qcom.rc'` at 3.898 s, mapper never starts, E5BV-equivalent run).
   Carrying a proven-miss probe would only re-add a tolerated-miss import
   with no benefit. CPIO record count is therefore identical to E5BV (123).
3. `fstab.qcom` is byte-identical to E5BV (11,129 bytes); no first-stage
   fstab entry of any kind was added, changed or removed.

## Offline probe verdict (why the helper path is the only zero-fstab survivor)

Candidates were evaluated in the task order, offline, against this init
build's own sources and the E5BV/E5C0 on-device logs:

- **(a) `/first_stage_ramdisk/...` absolute import — REJECTED.** AOSP
  `first_stage_init.cpp:350-358` creates and bind-mounts
  `/first_stage_ramdisk` ONLY under `ForceNormalBoot` before
  `SwitchRoot("/first_stage_ramdisk")`. The normal SAR path on this device
  is `TrySwitchSystemAsRoot()` → `SwitchRoot("/system")`
  (`first_stage_init.cpp:508-535`, `switch_root.cpp:72-96`), confirmed
  on-device by `FX3ADB ev=switch_root … type=erofs` at ~3.50 s followed by
  `init second stage started!`. All 385 second-stage `Parsing file` lines in
  E5BV `run1/dmesg-early.txt` contain zero `/first_stage_ramdisk` hits, so
  the path is not merely unproven — the directory does not exist on this
  boot path. An `import /first_stage_ramdisk/init.qcom.rc` line would be a
  second tolerated miss.
- **(b) Fixed import path supplied by the candidate ramdisk — REJECTED.**
  After `SwitchRoot("/system")`, `FreeRamdisk()` unlinks the old ramdisk
  contents (`first_stage_init.cpp:370-372`); only moved mounts (system,
  vendor, odm, tmpfs mounts such as `/second_stage_resources`, `/mnt`)
  survive, and the candidate ramdisk cannot pre-populate those (mounts hide
  ramdisk contents; first-stage only copies the ramdisk-props, not arbitrary
  rc files). Exhausting the 385-line import list: every absolute import that
  succeeds resolves into stock `/system`, `/vendor`, `/odm`, `/product`
  partitions the candidate does not control; the two ramdisk-root probes
  (`/init.qcom.rc`, bare `init.oplus.rc` from
  `/vendor/etc/init/hw/init.qcom.rc:59`) both miss post-switch in E5BV and
  E5C0; `/init.environ.rc` parses successfully even on the UNMODIFIED E5BV
  base (123 records, no ramdisk rc at root), proving it is init-generated,
  not ramdisk-supplied, and therefore not a usable probe. No fixed import
  path exists that both (i) second-stage init reads and (ii) the candidate
  ramdisk controls without a fstab/system/vendor change.
- **(c) Helper-spawned stock binary — CHOSEN, with positive post-switch
  proof.** The helper does not rely on any init import. It follows PID 1
  across `switch_root` via `/proc/1/root` (`pid1_root()` in
  `pid1-diag-helper.h`), the same descriptor the FX3ADB helper uses to log
  `init_path 1/root/system/bin/init`, `pid1_chroot … pinned EROFS root`,
  and post-switch `/apex`/linkerconfig visibility. The E5BQ helper already
  operates on post-switch `/vendor` (firmware-path readback
  `/vendor/firmware_mnt/image`, `start_write_rc=0 state=running`) with the
  6 s floor, i.e. after the ~3.9 s vendor mount. The E5C4 mapper child
  repeats the proven `fchdir`+`chroot` adoption before `stat`+`exec`, so
  path resolution is inherited from precedent, not from a probe that might
  miss. Gate (b) (`pack.py --verify`) asserts the spawn markers and prints
  this evidence chain; there is deliberately no `Parsing file` dependency.

**SELinux / service-manager assessment of exec'ing outside init.**
Stock definition (`vendor/etc/init/hw/init.target.rc`): `service
vendor.pd_mapper /vendor/bin/pd-mapper`, `class core`, `user system`,
`group system`, no `disabled`, no special capabilities. The E5C4 child runs
with the helper's pre-policy root context under the permissive boot
(`fx3sel.permissive=1`, `audit=0` on the cmdline), then `setgid`/`setuid`
to 1000/1000, matching the stock user/group; no `.jsn` input exists in the
vendor extraction (binary scans firmware paths; `wlanpdr.jsn` is an
opt-out string), and no `system/bin/linker64` issue is expected
(post-switch `/system` is the switched root itself). Consequences, by
design: (i) NO `init.svc.vendor.pd_mapper` / `init.svc_debug_pid` /
`ro.boottime.vendor.pd_mapper` properties — their absence is EXPECTED and
must not be scored as mapper absence; the authoritative evidence is the
helper `FX3E5C4 pd_mapper spawn pid=` line plus `ps` showing
`/vendor/bin/pd-mapper` parented to init and QRTR/PDR markers below.
(ii) No init supervision: no automatic restart on crash, no class ordering
(`class core` never `class_start`s the stock entry in the E5BV/E5C0 capture
window — no `starting service 'vendor.pd_mapper'` line exists — so a
duplicate-bind race is unlikely; if init ever does start its own instance,
the second binder of QRTR service `0x40` fails gracefully while the first
keeps the name). (iii) AVC denials are permissive-logged, not fatal;
capture `avc: denied` + `linker`/`CANNOT LINK EXECUTABLE` lines per the
runbook to confirm.

## Byte-difference summary vs E5BV

Verified by `pack.py` CPIO readback and independently summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 123;
- changed pre-existing members: exactly `fx3-drm-test` (E5BV 2,177,992 bytes -> E5C4 2,179,304 bytes, static NDK build from `src/fx3-e5c4-start.c`);
- added/removed members: none (`fstab.qcom` byte-identical, 11,129 bytes; E5C0 overlay retired);
- all other 122 pre-existing CPIO records, including `fx3-early-adb`, `init`, `init.stock`, all 98 modules, module metadata, ordering and record order, are byte-identical;
- module payload byte map is unchanged 98/98; represented modversion CRC entries = 6,348; `modules.load`, `modules.dep`, `modules.alias` and `modules.options` are unchanged.

## Offline gates

`python3 pack.py` completed and `offline-gate.txt` reports `RESULT PASS` plus the two image self-checks:

- vmlinux exports 8,638; CRC entries 13,717;
- ramdisk modules 98; `modules.load` entries 98;
- export collisions: 0;
- built-in/module-name collisions: 0;
- `this_module` size or vermagic mismatch: 0;
- `__versions`: 6,348 entries, `crc_mismatch=0`, `unresolved=0`;
- unresolved undefined symbols, missing dependency closure providers and load-order errors: 0;
- unknown module options: 0.
- CHECK (a) PASS: `fstab.qcom` byte-identical to E5BV; zero entries whose source is not a real block partition carry `first_stage_mount`; the E5BY `*.rc`-source bind pattern is absent.
- CHECK (b) PASS: helper replaced with the E5C4 spawn build (all 7 markers present, exact staged bytes); post-switch resolution proven by the PID-1-following precedent chain (switch_root → pid1_chroot → 1/root/system/bin/init → helper vendor/ADSP operation), with the (a)/(b) rc probes explicitly rejected as tolerated misses, not relied upon.

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell syntax/shellcheck, and independently reopens the published image through `pack.py --verify`.

Build/pack provenance: `build.sh` stages and verifies the E5BV inputs (base image hash, 5/5 module binaries, pinned sources) and compiles ONLY the helper with the pinned NDK (`aarch64-linux-android35-clang -static -O2 -Wall -Wextra -Werror`); because E5C4 intentionally changes no module, the E5BV module binaries are reused byte-identically rather than relinked. `pack.py` is the exact script that generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5c4/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5c4/run-e5c4-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success. The runner's `init-state.txt` captures `vendor.pd_mapper` state (expected empty by design), init PID and `ro.boottime` alongside the adsprpc/sensor/vold/keystore set; the helper diag sink carries the spawn evidence.

## Expected runtime acceptance markers

Use raw kernel timestamps and the candidate boot ID. Required positive path:

1. Helper/spawn sequencing
   - `FX3SEL E5C4 … helper_start` then ADSP `start_write_rc=0 state=running` at/after the 6 s floor (E5BQ behavior kept);
   - `FX3E5C4 pd_mapper spawn pid=<PID>` in both kmsg and `/dev/fx3-e5bq-diag.txt`, followed by `pd_mapper stat rc=0` and `pd_mapper exec_enter path=/vendor/bin/pd-mapper` with no `exec_rc` failure line;
   - `ps -A` shows `/vendor/bin/pd-mapper` (comm `pd-mapper`) parented to init (PPID 1), running as `system`;
   - `init.svc.vendor.pd_mapper` stays EMPTY — expected (outside init supervision), not a failure signal.
2. Mapper/locator
   - QRTR service-locator publication equivalent to `NEW_SERVER` for service `0x40`, version 1, instance 1;
   - `pdr_locator_server node=… port=…`;
   - `pdr_locate service=avs/audio path=msm/adsp/audio_pd instance=74 rc=0` (instance 74 is the stock #155 value: locator discovered at 6.644 s, notifier instance 74 at 6.650 s, `msm/adsp/audio_pd` UP at 6.651 s; report any differing returned instance explicitly).
3. PDR lookup and notifier
   - `pdr_notifier_lookup … rc=0` and `pdr_listener … rc=0`;
   - genuine firmware notifier: `FX3E5BV pdr_state cid=0 path=msm/adsp/audio_pd lookup=audio_pdr_adsprpc state=UP ispdup=1`.
4. Downstream positive evidence
   - audiopd gate `pdr_gate … ispdup=1 rc=0` if class-main daemons start;
   - paired FastRPC `pg_tx`/`pg_rx`, `pg_wait_done … interrupted=0 ctx_is_work_done=1`;
   - APR RX progression (`glink_rx_done`, `glink_rx_data`, `glink_rx_handoff`, `apr_rx`, `q6core_rx`) rather than TX-only symmetry.

## Decision tree if the run is not positive

1. **No spawn/exec lines**: E5BY is closed as a first-stage hang, not a mount skip: its fstab file-bind entry (`/fx3-init.target.rc -> /vendor/etc/init/hw/init.target.rc`, `ro,bind … wait,nofail,first_stage_mount`) made this `fs_mgr` build treat the fstab source field as a block partition unconditionally (`init: BlockDevInitializer::InitDevices: partition(s) not found in /sys, waiting for their uevent(s): fx3-init.target.rc` at ~3.57 s, `init first stage started!` at ~1.97 s, no further `init:` lines to 13.35 s, reboot to stock; `reserve5-log.txt` raw SHA-256 `c7dad981c3b3b7f1f5f6c49e5f4b3d5a4e6f400e7f`). Never retry any fstab bind whose source is not a real block-backed partition. E5C0 is closed as a post-switch dangling probe: `Unable to read config file '/init.qcom.rc': open() failed: No such file or directory` at ~3.9 s is the SAFE NO-OP signature of a ramdisk file resolving against the switched system root (E5BV-equivalent evidence preserved, hang-free) — NOT a hang, NOT a mount failure, NOT a parser failure. For E5C4, first check the helper sink: `pd_mapper stat rc!=0` means `/vendor` not yet mounted at spawn (ordering), `exec_rc` means linker/SELinux/permissions, absent spawn lines mean ADSP never reached running (see E5BQ decision tree).
2. **Mapper starts but no `0x40` publication**: capture all lines containing `pd-mapper`, `pd_mapper`, `.jsn`, `json`, `QCSI`, `qcsi`, `qrtr`, `servreg`, linker/`ld`, `avc: denied`, plus the service PID, `/proc/<pid>/cmdline`, fds, threads and exit state. This distinguishes missing input scan, parser failure, library/linker failure, QCSI/QRTR registration failure and SELinux denial.
3. **Mapper publishes but `pdr_locator_server` is absent**: focus on kernel QRTR name-service visibility versus QMI locator routing; compare exact `NEW_SERVER` node/port/version/instance with stock.
4. **Locator discovery succeeds but `pdr_locate` fails or returns a different instance**: preserve returned node/port/instance/rc. A non-74 instance is not automatically failure, but must be called out before interpreting notifier timing.
5. **Lookup succeeds but no genuine `ispdup=1`**: distinguish ADSP firmware not up, no PDR domain update, notifier registration ordering and userspace daemon absence using the E5BV GLINK/PDR/FastRPC markers.
6. **PDR UP but class-main daemons still absent**: the original vold/keystore2/userdata boot-ordering issue remains; this run has nevertheless isolated the mapper/locator dependency. Do not broaden scope in the same image.
7. **APR remains TX-only despite `ispdup=1`**: move to the E5BV REPORT step-4 GLINK/APR wire classification. A bare q6core retry `rc=-110` without RX is inconclusive.
8. **Vendor audio DLKM rejection remains**: `q6_pdr_dlkm` `this_module_size=896 expected=960` is a known separate 5.15 ABI work item and must not be conflated with locator/PDR success.

## Risks and blockers

- The mapper runs outside init supervision by design: no `init.svc` state, no `ro.boottime`, no auto-restart, no class ordering. If the mapper crashes, only the helper diag + kmsg `exec_rc`/exit traces record it; init will not restart it. The runbook treats QRTR/PDR evidence, not init properties, as authoritative.
- If init ever `class_start`s its own `vendor.pd_mapper` instance in a future boot configuration, the second binder of QRTR `0x40` fails gracefully; the helper-spawned first instance keeps the name. No boot hang path is introduced (no fstab/import/class change).
- SELinux is permissive on this diagnostic boot (`fx3sel.permissive=1`); a future enforcing boot would need a policy transition for the helper-spawned domain, out of scope here. Preserve all `avc: denied` lines regardless.
- E5C4 does not fix vold/keystore2/userdata. It tests whether an early helper-spawned mapper without any first-stage fstab change is sufficient for locator/PDR even while class-main progress remains stalled.
- E5C4 does not rebuild stock vendor audio DLKMs; the known 896-vs-960 ABI mismatch remains out of scope.
