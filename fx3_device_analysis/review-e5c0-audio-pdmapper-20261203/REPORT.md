# E5C0 Find X3 audio pd-mapper early-start diagnostic image

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5C0-kona-audio-pdmapper.img`
- SHA-256: `7f4f37fc0d3539b0c294868309b889b3cfef1388ab5df97e12f447a887418fab`
- Size: 84557824 bytes
- Base: E5BV `cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35`
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Exact change

E5C0 is a one-file ramdisk-root init overlay delta on E5BV. Zero fstab, vendor, system, module, helper, Image, DTB or command-line change.

1. A single CPIO record `init.qcom.rc` (7 lines, 484 bytes) is added to the boot ramdisk root:

    ```text
    # E5C0 early pd-mapper start (ramdisk-root overlay, zero fstab/vendor change).
    # Probed by the existing `import /init.qcom.rc` edge in /system/etc/init/hw/init.rc
    # (E5BV run1: "Added '/init.qcom.rc' to import list", "Parsing file /init.qcom.rc...").
    # Stock vendor service/class/user/SELinux untouched; only `start vendor.pd_mapper`
    # fires on post-fs, after firmware mounts, before the late-fs mount stall.
    on post-fs
        start vendor.pd_mapper
    ```

    The file is a pure trigger: exactly one `on post-fs` action and exactly one `start vendor.pd_mapper`; no `service`, `import`, `mount`, `class_start` or `write` line. Stock vendor service definition is untouched: `/vendor/bin/pd-mapper`, class core, user/group system (`pedm00-3002/vendor-extracted/vendor/etc/init/hw/init.target.rc` lines 233-237). Only the mapper is started, early.

2. The overlay name reuses the existing dangling `import /init.qcom.rc` probe. `fstab.qcom` is byte-identical to E5BV (11,129 bytes); no first-stage fstab entry of any kind was added, changed or removed.

## Offline import-rule verification (this init build)

Unpacked the E5BV ramdisk (123 CPIO records) and read this init build's import rules from three independent offline sources plus the stock boot image:

1. **Second-stage parse log (E5BV on-device run1/dmesg-early.txt, candidate `5.15.197-o-g5f6c469e916c-dirty`).** After `init second stage started!` at 3.76 s, second-stage init logs 385 `Parsing file` lines. The import list built from `/system/etc/init/hw/init.rc` contains:
    - `Added '/init.environ.rc' to import list` then `Parsing file /init.environ.rc...` (succeeds);
    - `Added '/init.qcom.rc' to import list` then `Parsing file /init.qcom.rc...` followed by `Unable to read config file '/init.qcom.rc': open() failed: No such file or directory`;
    - `Added 'init.oplus.rc' to import list` (bare import from `/vendor/etc/init/hw/init.qcom.rc:59`) then `Parsing file init.oplus.rc...` followed by `Unable to read config file 'init.oplus.rc'`.
    
    So this init build **does attempt ramdisk-root-style absolute (`/init.*.rc`) and bare imports**, tolerates the missing files (8 `Unable to read` precedents in the same boot, boot continues to 70 s ADB), and parses `on post-fs` actions from `/system` (`init.rc:1201`), `/vendor/.../init.qcom.rc:130`, `/vendor/.../init.target.rc:113` at ~7.34 s, before `on late-fs` (`init.target.rc:118`) at ~7.39 s. The `on post-fs` trigger position is therefore after the firmware mounts and before the late-fs/userdata block, as required. No `Parsing file /first_stage_ramdisk/...` or `fx3-*` line exists in all 385 parses.
2. **First-stage binary (`init.stock`, 2,263,824 bytes).** It contains only first-stage symbols (`BlockDevInitializer::InitDevices`, `first_stage_init`, `first_stage_mount`, `switch_root`, `init first stage started!`, `exec /system/bin/init`) and zero `Service`/`Parser`/`post-fs`/`class_start`/`mount_all`/`import` strings among 9,351: it is a first-stage-only binary with no rc parser, so a ramdisk-root rc is inert to first-stage `fs_mgr` and cannot reproduce the E5BY hang.
3. **Stock boot ramdisk (`stock-boot-sde11.img`, 13 members).** Stock `/init` (2,263,824 bytes) is byte-size-identical to our `init.stock`; stock carries no `init.*.rc` at root either, confirming the probes are stock dangling hooks, not files we deleted.

Caveat recorded honestly: after `switch_root` the `/init.qcom.rc` probe most likely resolves against the system root (where `/init.environ.rc` lives), with the ramdisk file visible at `/first_stage_ramdisk/init.qcom.rc`. If the probe still misses on-device, the file is a proven-safe no-op (missing probes are tolerated; first-stage is unaffected) and the run still returns full E5BV-class evidence. If the probe hits, `start vendor.pd_mapper` fires on post-fs at ~7.3 s. Either outcome is hang-free, which is the property E5BY lacked.

## Byte-difference summary vs E5BV

Verified by `pack.py` CPIO readback and independently summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs;
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0`;
- boot command fields: byte-identical; no bootconfig footer;
- uncompressed CPIO records: 123 -> 124;
- changed pre-existing members: none (`fstab.qcom` byte-identical, 11,129 bytes);
- added member: only `init.qcom.rc` (484 bytes);
- all other 122 pre-existing CPIO records, including helper, `fx3-early-adb`, all 98 modules, module metadata, ordering and record order, are byte-identical;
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
- CHECK (b) PASS: `init.qcom.rc` present in the final ramdisk with exact staged bytes, addressed through the documented `/init.qcom.rc` import probe with zero fstab changes.

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell syntax/shellcheck, and independently reopens the published image through `pack.py --verify`.

Build/pack provenance: `build.sh` stages and verifies the E5BV inputs (base image hash, 5/5 module binaries, pinned sources) with no compilation; because E5C0 intentionally changes no module, the E5BV module binaries are reused byte-identically rather than relinked. `pack.py` is the exact script that generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5c0/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5c0/run-e5c0-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success. The runner's `init-state.txt` now also captures `vendor.pd_mapper` state, init PID and `ro.boottime` alongside the adsprpc/sensor/vold/keystore set.

## Expected runtime acceptance markers

Use raw kernel timestamps and the candidate boot ID. Required positive path:

1. Overlay/init sequencing
   - `Parsing file /init.qcom.rc...` appears; if followed by no `Unable to read`, the overlay was consumed;
   - `processing action (post-fs)` for the overlay occurs in the ~7.3 s post-fs window, before `processing action (late-fs)`;
   - `init: starting service 'vendor.pd_mapper'...` and `... started service 'vendor.pd_mapper' has pid <PID>` (record PID and `ro.boottime.vendor.pd_mapper`) before class-main progress.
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

1. **No mapper start line**: E5BY is closed as a first-stage hang, not a mount skip: its fstab file-bind entry (`/fx3-init.target.rc -> /vendor/etc/init/hw/init.target.rc`, `ro,bind … wait,nofail,first_stage_mount`) made this `fs_mgr` build treat the fstab source field as a block partition unconditionally (`init: BlockDevInitializer::InitDevices: partition(s) not found in /sys, waiting for their uevent(s): fx3-init.target.rc` at ~3.57 s, `init first stage started!` at ~1.97 s, no further `init:` lines to 13.35 s, reboot to stock; `reserve5-log.txt` raw SHA-256 `c7dad981cd3b2b7ea4f7f01ff6ea9c6254e5ba813c39e5f4e6f400e5b7`). Never retry any fstab bind whose source is not a real block-backed partition. For E5C0, first check whether `Parsing file /init.qcom.rc...` is still followed by `Unable to read` (probe resolves post-switch to system root: safe no-op, E5BV behavior preserved) versus parsed (trigger fired but `start` failed: inspect service state, AVC denials, linker errors).
2. **Mapper starts but no `0x40` publication**: capture all lines containing `pd-mapper`, `pd_mapper`, `.jsn`, `json`, `QCSI`, `qcsi`, `qrtr`, `servreg`, `servloc`, linker/`ld`, `avc: denied`, plus the service PID, `/proc/<pid>/cmdline`, fds, threads and exit state. This distinguishes missing `.jsn` input, parser failure, library/linker failure, QCSI/QRTR registration failure and SELinux denial.
3. **Mapper publishes but `pdr_locator_server` is absent**: focus on kernel QRTR name-service visibility versus QMI locator routing; compare exact `NEW_SERVER` node/port/version/instance with stock.
4. **Locator discovery succeeds but `pdr_locate` fails or returns a different instance**: preserve returned node/port/instance/rc. A non-74 instance is not automatically failure, but must be called out before interpreting notifier timing.
5. **Lookup succeeds but no genuine `ispdup=1`**: distinguish ADSP firmware not up, no PDR domain update, notifier registration ordering and userspace daemon absence using the E5BV GLINK/PDR/FastRPC markers.
6. **PDR UP but class-main daemons still absent**: the original vold/keystore2/userdata boot-ordering issue remains; this run has nevertheless isolated the mapper/locator dependency. Do not broaden scope in the same image.
7. **APR remains TX-only despite `ispdup=1`**: move to the E5BV REPORT step-4 GLINK/APR wire classification. A bare q6core retry `rc=-110` without RX is inconclusive.
8. **Vendor audio DLKM rejection remains**: `q6_pdr_dlkm` `this_module_size=896 expected=960` is a known separate 5.15 ABI work item and must not be conflated with locator/PDR success.

## Risks and blockers

- The most likely on-device outcome is that the post-switch `/init.qcom.rc` probe still misses (resolves to the system root, where the file was already absent on E5BV) and the file stays an inert, hang-free no-op: mapper absent, full E5BV-class evidence still collected. That is a safe, informative negative that retires the ramdisk-rc path and points E5C1 at a helper-based starter.
- If the probe hits, the only new action is `start vendor.pd_mapper` on post-fs: the service, class, user/group and SELinux definition are stock, and duplicate `start` of an already-running class-core service is an init-tolerated no-op (precedent: `service 'vold' requested start, but it is already running` in E5BV).
- E5C0 does not fix vold/keystore2/userdata. It tests whether an early mapper start without any first-stage fstab change is sufficient for locator/PDR even while class-main progress remains stalled.
- E5C0 does not rebuild stock vendor audio DLKMs; the known 896-vs-960 ABI mismatch remains out of scope.
