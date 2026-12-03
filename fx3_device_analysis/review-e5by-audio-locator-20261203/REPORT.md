# E5BY Find X3 audio locator / pd-mapper diagnostic image

Offline delivery only. No phone boot, reboot, flash, fastboot, partition write, commit or push was performed for this package.

## Deliverable

- Image: `E5BY-kona-audio-pdmapper.img`
- SHA-256: `ac577a2997095e9e7d185ef4af4e27e07047311c1e99c787816fe1f98f51b5cd`
- Size: 84,561,920 bytes (exactly one 4,096-byte boot page larger than E5BV)
- Base: E5BV `cda6e6028f1f520d92b3cd0f2864275f346b86bf38cdd0054c143adb0ea60e35`
- Authorization: `ALLOW_RUN` pins the image hash for one reviewed temporary boot of PEDM00/OP4E5D on USB `7f95dee9`.

## Exact change

E5BY is a semantic two-file ramdisk overlay delta on E5BV.

1. One first-stage fstab record is inserted immediately after the two vendor `first_stage_mount` entries in the ramdisk copy of `fstab.qcom`:

   ```text
   /fx3-init.target.rc       /vendor/etc/init/hw/init.target.rc       none    ro,bind                                                wait,nofail,first_stage_mount
   ```

   This uses the existing first-stage fstab/bind-mount layering model: before second-stage init parses vendor rc files, the ramdisk-carried copy is bound over the stock read-only vendor path. Vendor remains unmodified.

2. `fx3-init.target.rc` is byte-identical to stock #155 `/vendor/etc/init/hw/init.target.rc` except for this one line in the existing `on post-fs` action:

   ```diff
   on post-fs
       # set RLIMIT_MEMLOCK to 64MB
       setrlimit 8 67108864 67108864
       write /dev/ipa 1
   +    start vendor.pd_mapper

   on late-fs
   ```

   The line is after the `on fs` `mount_all /vendor/etc/fstab.qcom --early` firmware/persist mount block and before the `on late-fs` userdata/latemount block. It starts only the mapper. The stock service definition is unchanged: `/vendor/bin/pd-mapper`, `class core`, `user system`, `group system`. No other service, class, SELinux definition, vendor binary or vendor rc file is changed.

## Byte-difference summary vs E5BV

Verified by `pack.py` CPIO readback and independently summarized in `payload-readback.txt`:

- boot-v2 header: only the ramdisk-size field differs (two populated bytes at offsets 16-17; the other two size bytes remain zero);
- kernel Image: byte-identical, SHA-256 `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`;
- DTB: byte-identical, SHA-256 `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0`;
- boot command fields: byte-identical;
- uncompressed CPIO records: 123 -> 124;
- changed pre-existing member: only `fstab.qcom` (11,129 -> 11,289 bytes);
- added member: only `fx3-init.target.rc` (11,542 bytes);
- all other 122 pre-existing CPIO records, including helper, `fx3-early-adb`, all 98 modules, module metadata, ordering and record order, are byte-identical;
- module payload byte map is unchanged 98/98; represented modversion CRC entries = 6,348; `modules.load`, `modules.dep`, `modules.alias` and `modules.options` are unchanged;
- compressed ramdisk size changes 42,095,569 -> 42,099,945 bytes as expected because the changed and added CPIO records are recompressed.

## Offline gates

`python3 pack.py` completed and `offline-gate.txt` reports `RESULT PASS`:

- vmlinux exports 8,638; CRC entries 13,717;
- ramdisk modules 98; `modules.load` entries 98;
- export collisions: 0;
- built-in/module-name collisions: 0;
- `this_module` size or vermagic mismatch: 0;
- `__versions`: 6,348 entries, `crc_mismatch=0`, `unresolved=0`;
- unresolved undefined symbols, missing dependency closure providers and load-order errors: 0;
- unknown module options: 0.

`verify.sh` additionally checks the manifest, `ALLOW_RUN` hash, shell syntax/shellcheck, and independently reopens the published image through `pack.py --verify`.

Build/pack provenance: `build.sh` is copied byte-identically from E5BV and documents/reproduces the unchanged module build inputs; because E5BY intentionally changes no module, the five E5BV module binaries and their E5BV build logs are reused byte-identically rather than relinked. `pack.py` is the exact script that generated this image. `verify.sh` is the exact verifier.

## One-run command

Review `ALLOW_RUN`, stock #155 recovery and `STOP_ALL_TESTS` first. Stage the image and script on the rooted OnePlus 8T host at `/data/local/tmp/fx3-e5by/` with the same names, then execute:

```sh
sh /data/local/tmp/fx3-e5by/run-e5by-8t.sh
```

The runner refuses a second attempt for the same image hash. It performs the stock identity check, one `fastboot boot`, timed captures and stock recovery. `result.code=0` certifies only the harness live-and-return checks, not audio success.

## Expected runtime acceptance markers

Use raw kernel timestamps and the candidate boot ID. Required positive path:

1. Overlay/init sequencing
   - first-stage bind mount does not appear as a mount failure;
   - second-stage still logs `Parsing file /vendor/etc/init/hw/init.target.rc...`;
   - `processing action (post-fs) from (/vendor/etc/init/hw/init.target.rc:113)` occurs before `processing action (late-fs)`;
   - `init: starting service 'vendor.pd_mapper'...` and `... started service 'vendor.pd_mapper' has pid <PID>` occur in the post-fs window, materially before class-main progress.
2. Mapper/locator
   - QRTR service-locator publication equivalent to `NEW_SERVER` for service `0x40`, version 1, instance 1 (capture any exact `qrtr`/`servloc` spelling present in the kernel or userspace log);
   - stock-shaped userspace locator evidence around 6.6 s rather than absence through 70 s;
   - `service_locator_new_server: Connection established with the Service locator` and `init_service_locator: Service locator initialized`.
3. PDR lookup and notifier
   - `pdr_locator_server node=… port=…`;
   - `pdr_locate service=avs/audio path=msm/adsp/audio_pd instance=74 rc=0` (instance 74 is the stock #155 value; report any differing returned instance explicitly);
   - `pdr_notifier_lookup … rc=0` and `pdr_listener … rc=0`;
   - genuine firmware notifier: `FX3E5BV pdr_state cid=0 path=msm/adsp/audio_pd lookup=audio_pdr_adsprpc state=UP ispdup=1`, and stock-shaped `fastrpc_pdr_notifier_cb: msm/adsp/audio_pd (audio_pdr_adsprpc) is up on adsp`.
4. Downstream positive evidence
   - audiopd gate `pdr_gate … ispdup=1 rc=0` if class-main daemons start;
   - paired FastRPC `pg_tx`/`pg_rx`, `pg_wait_done … interrupted=0 ctx_is_work_done=1`, `static_init_done proc=audiopd invoke_rc=0 rc=0`;
   - APR RX progression (`glink_rx_done`, `glink_rx_data`, `glink_rx_handoff`, `apr_rx`, `q6core_rx`) rather than TX-only symmetry.

## Decision tree if the run is not positive

1. **No mapper start line**: determine whether the fstab bind was mounted. If `/vendor/etc/init/hw/init.target.rc` parses but no start occurs, preserve first-stage mount logs and inspect whether the first-stage fstab entry was skipped, whether file bind mounts are rejected, or whether the mount was lost across `switch_root`. Do not treat this as a pd-mapper failure.
2. **Mapper starts but no `0x40` publication**: capture all lines containing `pd-mapper`, `pd_mapper`, `.jsn`, `json`, `QCSI`, `qcsi`, `qrtr`, `servreg`, `servloc`, linker/`ld`, `avc: denied`, plus the service PID, `/proc/<pid>/cmdline`, fds, threads and exit state. This distinguishes missing `.jsn` input, parser failure, library/linker failure, QCSI/QRTR registration failure and SELinux denial.
3. **Mapper publishes but `pdr_locator_server` is absent**: focus on kernel QRTR name-service visibility versus QMI locator routing; compare exact `NEW_SERVER` node/port/version/instance with stock.
4. **Locator discovery succeeds but `pdr_locate` fails or returns a different instance**: preserve returned node/port/instance/rc. A non-74 instance is not automatically failure, but must be called out before interpreting notifier timing.
5. **Lookup succeeds but no genuine `ispdup=1`**: distinguish ADSP firmware not up, no PDR domain update, notifier registration ordering and userspace daemon absence using the E5BV GLINK/PDR/FastRPC markers.
6. **PDR UP but class-main daemons still absent**: the original vold/keystore2 boot-ordering issue remains; this run has nevertheless isolated the mapper/locator dependency. Do not broaden scope in the same image.
7. **APR remains TX-only despite `ispdup=1`**: move to the existing REPORT.md step-4 GLINK/APR wire classification. A bare q6core retry `rc=-110` without RX is inconclusive.
8. **Vendor audio DLKM rejection remains**: `q6_pdr_dlkm` `this_module_size=896 expected=960` is a known separate 5.15 ABI work item and must not be conflated with locator/PDR success.

## Risks and blockers

- The first-stage file-bind mechanism is statically exact but has not yet been device-proven in this package. If file binds are rejected by this fs_mgr build, the image should fail safe as “no mapper start”, with no partition mutation.
- The bind mount depends on the first-stage mount namespace preserving the `/vendor` child bind across `switch_root`; this is expected for Android mount movement but is a runtime acceptance check.
- The overlaid rc file's SELinux label is inherited through the ramdisk/bind path. Init parses before normal vendor-service confinement is relevant, and the candidate is permissive/instrumented, but any AVC must be captured.
- E5BY does not fix vold/keystore2/userdata. It tests whether early mapper start is sufficient for locator/PDR even while class-main progress remains stalled.
- E5BY does not rebuild stock vendor audio DLKMs; the known 896-vs-960 ABI mismatch remains out of scope.
