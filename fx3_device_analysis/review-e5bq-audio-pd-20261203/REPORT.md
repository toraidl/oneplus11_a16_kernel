# E5BQ kona audio-PD/FastRPC diagnostic image

Status: offline image prepared and verified. No phone boot, reboot, flash, fastboot, or device-state-changing command was run for E5BQ. Stock #155 was inspected read-only before it later disappeared from USB.

## Deliverable

Directory: `/home/bruce/kernel_build/fx3_device_analysis/review-e5bq-audio-pd-20261203/`

- Image: `E5BQ-kona-audio-pd.img`
- Image SHA256: `e43dd324e56097664d21287a29952ba2cceb2b2770df96784c64c18b29992502`
- Size: 83,972,096 bytes
- Authorization line: `ALLOW_RUN` contains exactly this image hash for one reviewed temporary boot on PEDM00/OP4E5D USB `7f95dee9`.

Verification completed with `./verify.sh` rc=0:

- `sha256sum -c SHA256SUMS`: PASS
- image hash in `ALLOW_RUN`: PASS
- shellcheck for runner/build/verify scripts: PASS
- `python3 pack.py --verify`: PASS, 121 CPIO records, 96 modules, replacements exactly `frpc-adsprpc.ko` and `fx3-drm-test`
- offline gate: `RESULT PASS`

## Exact delta from E5BP

E5BQ is packed directly from E5BP image `79144d37456659ab85c3ab5f742c40224eb70002b7f7256b6829970f4e19fca7`.

The boot Image, DTB, boot-v2 header fields/command line, `qcom_apr.ko`, `q6core.ko`, and the other 95 ramdisk modules are byte-identical to E5BP. CPIO ordering and metadata are preserved; 119 unchanged CPIO members were verified. Only these two payload members differ:

1. `lib/modules/5.15/frpc-adsprpc.ko`
   - E5BP `1e7d521414e054f85ae8bb16d484891fbee6f9478188a98a3302cb877ac39374`
   - E5BQ `9f9042a2047d2d2823fc965a83d08ee44e252ca0db3459197ecc038e449b8c14`
   - Exports, undefined-import set, and all 169 import CRCs match E5BP exactly.
2. `fx3-drm-test`
   - E5BP `133c8e5436033612bcf390b2e0cd1f302534d2352d11ab7b8c56fa28427a929a`
   - E5BQ `892f6a1b2de87322c7822c9a9179674bc10f7fabe4a769a19208134f78db9b88`

Current payload hashes are in `SHA256SUMS`; payload layout is in `payload-readback.txt`; ABI detail is in `module-abi.txt`.

## Exact ADSP timing change

The helper floor changes from `START_FLOOR 25500` to `START_FLOOR 6000` milliseconds (`src/fx3-e5bq-start.c`). This is not a pre-firmware start:

1. the helper must find remoteproc `17300000.qcom,lpass` with firmware name `adsp.mdt`;
2. `/vendor/firmware_mnt/image/adsp.mdt` must exist and have an ELF magic;
3. `/sys/module/firmware_class/parameters/path` must be writable and must read back `/vendor/firmware_mnt/image`;
4. remoteproc state must still be `offline`;
5. only then does the helper write `start` in a child and bound observation to 8 s.

Thus the floor is 6.0 s, but the effective start is mount-gated. In the E5BP boot timeline `/vendor/firmware_mnt` was mounted successfully at 6.775613 s, so the expected E5BQ first start attempt is approximately 6.8-7.0 s, inside the requested stock-like 6-7 s ordering and never before the MDT is readable. The prior E5BE pre-firmware hang is not reintroduced: firmware existence and path readback are prerequisites, and the E5BF q6v5 pas timeout/step tracing remains in the unchanged kernel/module payload.

The 130 s helper watchdog remains. Helper kernel-log markers now use `FX3SEL E5BQ`; the text diagnostic sink is `/dev/fx3-e5bq-diag.txt`. Helper checkpoints are at 4, 5.5, 6, 7, 10, 18, and 24 s.

No kernel-side speculative INIT retry was added. The timing correction is the functional experiment; the new FastRPC process-group wait/retval markers are intended to prove whether a retry is needed and what kind of failure occurred. Sensors PD is not otherwise altered.

## FastRPC diagnostics added

The E5BQ incremental patch is `src/adsprpc-e5bq.patch`. It preserves all E5BP instrumentation but renames markers to `FX3E5BQ` and adds low-frequency process-group diagnostics:

- `FX3E5BQ channel_open_enter ... flags pd pd_type sharedcb cid session`
- `FX3E5BQ channel_open_done ... rc`
- `FX3E5BQ pg_wait_enter ... handle sc kernel`
- `FX3E5BQ pg_wait_done ... interrupted isworkdone retval rsp_flags`

Existing E5BP fields remain available as `FX3E5BQ` lines:

- `dev_open`: comm/pid/tgid/minor
- `session_alloc`: cid, session, context bank, secure flag, pd_type, sharedcb, sesscount
- `init_enter`: flags, attrs, siglen, filelen, memlen, pd, pd_type, sharedcb
- `attach_done`, `static_init_done`, `dynamic_init_done`: invoke rc and final rc
- `servloc_nonfatal`, `cb_probe`, `cb_populate`, `parent_probe`

`pg_wait_done` is the key new discriminator: it separates a remote completion retval such as `-EPERM` from local interruption, missing work completion, or transport failure.

## Runner captures

`work/run-e5bq-8t.sh` keeps the E5BP safety model, one-attempt image hash gate, stock #155 identity checks, recovery path, and 130 s watchdog grace. It preserves early diagnostic reads and takes daemon snapshots at device-relative +10/+20/+30/+45 s, before the historical ~69 s ADB loss.

Daemon snapshots now include:

- `init.svc.vendor.adsprpcd`, `init.svc.vendor.adsprpcd_audiopd`, `init.svc.adsprpcd_audiopd`, and `init.svc.vendor.sensors` plus debug PIDs;
- SHA256 and presence of the two vendor rc files;
- `/dev/adsprpc*`; `/proc/asound/cards`; full `ps -A`;
- processes with fds referencing `adsprpc`;
- logcat filtered for FastRPC/audio-PD/service-locator evidence;
- dmesg filtered for `FX3E5BQ`, APR/Q6, FastRPC, `audio_pd`, `audio_pdr`, `avs/audio`, service locator, GLINK and remoteproc evidence.

## Stock #155 baseline evidence

`stock-readonly-evidence.txt` records the read-only live capture. Key facts:

- `init.svc.vendor.adsprpcd=running` and `init.svc.vendor.adsprpcd_audiopd=running`.
- `/vendor/etc/init/vendor.qti.adsprpc-service.rc` defines both services as `class main`:
  - `vendor.adsprpcd`: `/vendor/bin/adsprpcd`, user `system`, group `media`
  - `vendor.adsprpcd_audiopd`: `/vendor/bin/adsprpcd audiopd`, user `media`, group `media`
- `vendor.sensors` is `/vendor/bin/sscrpcd sensorspd`, class `early_hal`.
- Stock had healthy poll-waiting `adsprpcd` and `adsprpcd audiopd` processes, `/dev/adsprpc-smd` and `/dev/adsprpc-smd-secure`, and `kona-mtp-snd-card`.
- Stock boot timing established earlier: ADSP up ~5.8 s, FastRPC rpmsg ~5.974 s, `apr_audio_svc` ~5.979 s, `msm/adsp/audio_pd (audio_pdr_adsprpc)` up ~6.876 s, Kona machine ~7.528 s, adsprpc daemons ~9.2 s.

## Diagnosis from E5BP evidence

### 1. Why `sscrpcd` gets EPERM

The strongest current explanation is a remote static-PD readiness race, not a local permission check:

- In E5BP, `sscrpcd` opened `/dev/adsprpc-smd-secure` at 7.383 s and entered `INIT_ATTACH_SENSORS` (`flags=0x3`, `filelen=0`, `memlen=0`) long before the manual ADSP start.
- The manual ADSP start began only at ~25.6 s; remoteproc was up at 25.758 s.
- The same sensors attach completed at 25.768 s with `invoke_rc=-1 rc=-1` and userland `Operation not permitted`.
- The long blocking interval means this was not an immediate local validation failure. The invoke was already waiting for a DSP/transport response when the ADSP booted. A response arriving ~10 ms after remoteproc-up is consistent with the remote root/static-PD path rejecting an attach that reached it before sensorsPD/PDR readiness.
- This is not specifically a TEE/audioPD signing rejection: the failing operation is sensorsPD attach with no file or memory payload. It is also not caused by the missing Kona soundcard; sensorsPD attach does not depend on the audio machine.

TEE/secure-PD rejection or genuinely absent firmware sensorsPD service remain possible only if E5BQ still shows `pg_wait_done ... retval=-1` after the ADSP has had time to settle. E5BQ now records whether `-EPERM` is the remote retval or a local wait/transport result.

### 2. Why `adsprpcd audiopd` was absent in E5BP

E5BP does not show an `adsprpcd` process crash or an INIT failure. The stronger evidence is that Android init never reached the class-main daemon startup in the capture window:

- both adsprpc daemons are `class main` services;
- E5BP init log has no `starting service 'vendor.adsprpcd'` or `starting service 'vendor.adsprpcd_audiopd'` line;
- init reaches `vendor.sensors` at 7.353 s, then invokes `vdc checkpoint needsCheckpoint` and `vdc cryptfs mountFstab` at 7.53/7.56 s;
- no completion for `mountFstab` appears in the 60 s E5BP capture, and normal post-fs/class-main startup evidence is absent.

Therefore the E5BP absence is primarily a boot-ordering/init-progress problem in that run, not proven evidence that the daemon binary or audioPD INIT is impossible. E5BH proves the same userspace daemon can run and repeatedly attempt `createstaticpd:audiopd`; that separate E5BH failure was ION contiguous allocation/`remote_register_buf` error `0x68`, not the E5BP sensorsPD EPERM path.

E5BQ does not speculatively modify vold, userdata, vendor rc files, or service definitions. It captures the service state, rc hashes, fds, logcat, and init evidence needed to determine whether the class-main stall persists after early ADSP start.

### 3. APR/Q6 interpretation

E5BP established that token-zero APR TX is transmitted (`send_rc=0`) but there is no APR/Q6 RX. Since GLINK/rpmsg/APR bindings and FastRPC context banks are present, the missing RX is downstream of ADSP audio-service/PD readiness or firmware behavior. E5BQ tests that ordering directly: ADSP starts before `vendor.sensors` INIT rather than 18 s after it, while the APR token-zero/RX instrumentation remains byte-identical.

## Expected first-run markers

Successful timing path:

```text
FX3SEL E5BQ ... helper_start
fw_path_write rc=0
fw_path_readback rc=0 path=/vendor/firmware_mnt/image
start_write_enter name=17300000.qcom,lpass     # expected around 6.8-7.0 s, mount-gated
start_write_rc=0
state_after_write_rc=0 state=running
remoteproc remoteproc0: Booting fw image adsp.mdt
remote processor 17300000.qcom,lpass is now up
```

FastRPC/PD path:

```text
FX3E5BQ cb_populate rc=0
FX3E5BQ parent_probe rc=0 ... adsp_sessions=3
FX3E5BQ servloc_nonfatal service=audio_pdr rc=...
FX3E5BQ dev_open comm=sscrpcd ... minor=1
FX3E5BQ init_enter comm=sscrpcd ... flags=0x3 filelen=0 memlen=0
FX3E5BQ channel_open_enter/done ...
FX3E5BQ pg_wait_enter ...
FX3E5BQ pg_wait_done ... retval=... interrupted=... isworkdone=...
FX3E5BQ attach_done ...
```

Audio daemon path, if class main is reached:

```text
init: starting service 'vendor.adsprpcd'
init: starting service 'vendor.adsprpcd_audiopd'
FX3E5BQ dev_open comm=adsprpcd ...
FX3E5BQ init_enter comm=adsprpcd ... filelen>0 memlen>0
FX3E5BQ static_init_done comm=adsprpcd proc=audiopd ...
```

Audio service/APR success evidence:

```text
msm/adsp/audio_pd ... audio_pdr_adsprpc ... up
apr_audio_svc
FX3E5BP/FX3E5BQ-compatible apr_rx or q6core_rx evidence
/proc/asound/cards no longer "no soundcards" (if machine registration follows)
```

(The APR/q6core modules are byte-identical to E5BP, so their existing markers intentionally retain their original E5BP names.)

## First-run decision tree

1. **No `start_write_enter` by ~8 s**
   - Inspect `fw_rc`, `param_rc`, remoteproc state, and checkpoints in `/dev/fx3-e5bq-diag.txt`.
   - If `fw_rc` remains negative, firmware mounting is later than expected; do not interpret as an ADSP failure.
   - Next step would be mount-order diagnosis, not a kernel INIT retry.

2. **`start_write_enter` occurs but no `start_write_rc` within the 8 s observation**
   - Use `start_trace_update` to identify whether the stop is prepare, power-domain, clock, SCM, firmware request, MDT, RMB, or READY wait.
   - Preserve evidence; do not retry blindly.

3. **ADSP running but no `msm/adsp/audio_pd`/`audio_pdr_adsprpc`**
   - Inspect `servloc_nonfatal` rc values, rpmsg `apr_audio_svc`, PDR and `avs/audio` lines.
   - This points to firmware PD/PDR/service-locator readiness, upstream of userspace daemons and APR token filtering.

4. **ADSP/audio PD up but no init start lines for `vendor.adsprpcd`**
   - Check `daemon-*/init-state.txt`, `ps.txt`, and whether init is still blocked in `vdc cryptfs mountFstab`/checkpoint.
   - Treat this as Android boot sequencing, not as an audioPD INIT failure. A future image may need a narrowly scoped service-start diagnostic, but E5BQ intentionally does not alter vendor init or userdata behavior.

5. **`sscrpcd` `attach_done rc=0`**
   - The sensors static PD race is fixed or absent. Compare its `pg_wait_done retval/interrupted/isworkdone` and timestamp with helper `start_write` to quantify required settle time.

6. **`sscrpcd` still `rc=-1` and `pg_wait_done retval=-1` after ADSP settle**
   - This is a real remote EPERM/permission/static-PD rejection, not a simple startup race. Investigate firmware sensorsPD availability, secure channel/VM permissions, and remote root-PD policy.

7. **`pg_wait_done` shows `interrupted!=0` or `isworkdone=0` rather than a remote retval**
   - Treat as transport/wait/kernel-state failure, not a proven DSP EPERM response.

8. **`adsprpcd audiopd` starts and `static_init_done proc=audiopd rc=0`**
   - Audio static PD creation succeeded. Next check `/proc/asound/cards`, APR `rx`/`q6core_rx`, and machine registration.
   - If APR RX appears, token filtering can finally be evaluated. If APR RX remains absent despite audioPD success, focus shifts to APR service discovery/firmware audio service rather than FastRPC process creation.

9. **`static_init_done proc=audiopd` fails with ION/allocation evidence or logcat error `0x68`**
   - This is the E5BH contiguous-memory/remote-heap problem, separate from sensorsPD EPERM and separate from APR token filtering.

10. **ADB drops near the historical ~69 s window**
    - Use the +10/+20/+30/+45 s daemon snapshots, early `/dev/fx3-e5bq-diag.txt` reads, `dmesg-follow.txt`, and pstore after stock recovery. Do not infer absence from missing late snapshots alone.

## Build/pack provenance

- `build.sh` SHA256 `5ef1a7f16cfd66cfabd7d189ac379dc887af8d7145d820caa6692f973b7c8358`
- `pack.py` SHA256 `98e9df494009f8109088253680cf4cb1c789dc6bc802353583613de01fab0781`
- `verify.sh` SHA256 `d100b6b0c64232863a8c664b44782013a79da9507e78a6e40e06e559194adafb`
- `src/adsprpc-e5bq.patch` SHA256 `c758a77851e01aa1dab7f22b55f845cb98bd75f2bac2fb7b1378a407189e5fe2`
- `src/fx3-e5bq-start.c` SHA256 `d159576a7f4d7f70997d9b514c78b404d84291987b99aa5a8565bb3b950f44b5`

`qcom_apr.ko` and `q6core.ko` in `modules/` are the frozen byte-identical E5BP payload copies. They are not functional E5BQ changes; their presence documents the exact module set packed in the image.
