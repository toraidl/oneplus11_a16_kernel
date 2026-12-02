# E5ay FastRPC/ADSP Repair Design

Root cause and concrete single-image plan for restoring the stock-compatible `/dev/adsprpc-smd` FastRPC path, ADSP remoteproc/GLINK transport, and evidence needed to determine whether SoundTrigger can leave its `-ENODEV` retry loop.

## Root cause

The failing userspace path is the legacy Qualcomm ADSPRPC interface, not upstream FastRPC:

- Stock 4.19 has `/dev/adsprpc-smd` (char dynamic major 467, minor 0, `system:system`, mode `0660` in the captured `ls` output) and `/dev/adsprpc-smd-secure` (minor 1, mode `0440`); stock has **no** `/dev/fastrpc*`. Reference: `/home/bruce/kernel_build/fx3_device_analysis/review-e5ax-qcom-heap-20261202/STOCK-AUDIO-DSP-PROBE.txt`.
- The vendor `libadsprpc.so` embeds exactly `/dev/adsprpc-smd`, `/dev/adsprpc-smd-secure`, `/dev/cdsprpc-smd`, `/dev/mdsprpc-smd`, `/dev/sdsprpc-smd` and subsystem nodes. Therefore the run-3 `open_device_node failed for domain ID 0, sess ID 0 (errno 2)` is the missing `/dev/adsprpc-smd`, domain `ADSP_DOMAIN_ID=0`.
- The correct 5.15 implementation is the vendor driver in `/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/char/adsprpc.c`, built as `frpc-adsprpc.ko` (`CONFIG_MSM_ADSPRPC`), not `drivers/misc/fastrpc.c` (`CONFIG_QCOM_FASTRPC`). The latter is upstream-style and creates `fastrpc-adsp`/`fastrpc-cdsp`; enabling it would not satisfy the vendor userspace.
- `adsprpc_shared.h` defines `DEVICE_NAME "adsprpc-smd"`, `DEVICE_NAME_SECURE "adsprpc-smd-secure"`, the legacy Qualcomm ioctl family `'R'` numbers 1-27, and `FASTRPC_GLINK_GUID "fastrpcglink-apps-dsp"`. `fastrpc_device_init()` creates exactly the two stock-compatible device nodes at module init. This is the 4.19 vendor ABI lineage and is the only plausible ABI-compatible 5.15 implementation. ABI risk after the first open remains to be proven on device, but the node names, domain numbering, ioctl family, and userspace symbols all match the vendor interface.
- `frpc-adsprpc.ko` has already been built successfully against the same `5.15.197-g8b939bbf6d30-dirty` kernel in `/home/bruce/kernel_build/fx3_device_analysis/review-e5s-sol-splash-20261202/work/vendor-out/drivers/char/frpc-adsprpc.ko`; `modinfo` reports dependencies `rproc_qcom_common,pdr_interface,socinfo,minidump,mem_buf_dev,qcom_ramdump,secure_buffer` and the same vermagic as the other vendor modules.

## Transport and remoteproc chain

Creating the char node is only the first half. A successful `FASTRPC_INIT_ATTACH` requires the ADSP remoteproc, GLINK, and rpmsg endpoint:

1. `frpc-adsprpc.ko` registers an rpmsg driver for GUID `fastrpcglink-apps-dsp` and OF compatible `qcom,msm-fastrpc-rpmsg` in `adsprpc_rpmsg.c`.
2. The stock DT already contains `/soc/qcom,glink/adsp/qcom,msm_fastrpc_rpmsg` with compatible `qcom,msm-fastrpc-rpmsg` and channel `fastrpcglink-apps-dsp`.
3. The stock DT already contains `/soc/qcom,msm_fastrpc` compatible `qcom,msm-fastrpc-compute`, with compute CB children. CB10-12 are labelled `adsprpc-smd`; CB1-9 `cdsprpc-smd`; CB13-15 `sdsprpc-smd`. Thus the FastRPC platform/RPmsg DT shape is already suitable; do **not** convert it to upstream `qcom,fastrpc`.
4. The missing piece is the remoteproc/boot transport. Stock DT remoteproc nodes use compatible `qcom,pil-tz-generic` for:
   - `/soc/qcom,lpass@17300000` (`qcom,firmware-name = "adsp"`)
   - `/soc/qcom,turing@8300000` (`"cdsp"`)
   - `/soc/qcom,ssc@5c00000` (`"slpi"`)
   The 5.15 `qcom_q6v5_pas.c` does **not** match `qcom,pil-tz-generic`; it matches specific compatibles including `qcom,kona-adsp-pas`, `qcom,kona-cdsp-pas`, `qcom,kona-slpi-pas` (and `qcom,sm8250-*-pas`). Without a DTB compatible patch or a driver shim, ADSP never boots, no GLINK rpmsg endpoint appears, and the adsprpc attach cannot succeed.
5. `qcom_q6v5_pas.c` has explicit Kona resources: ADSP `adsp.mdt`, PAS id 1, SSR `lpass`, sysmon `adsp`, auto-boot true; CDSP `cdsp.mdt`, PAS id 18, SSR `cdsp`, auto-boot true; SLPI `slpi.mdt`, PAS id 12, SSR `dsps`, auto-boot false.

## Concrete E5ay image design

### Modules to include

Use the already-built vendor modules from `/home/bruce/kernel_build/fx3_device_analysis/review-e5s-sol-splash-20261202/work/vendor-out/` (or rebuild the same closure from `msm-kernel` exactly as qseecom/qcom_dma_heaps were built). The recursive closure for `frpc-adsprpc.ko + qcom_q6v5_pas.ko + qcom_glink_smem.ko` is 24 modules. Eight are already in the E5ax load list: `qcom_ipc_logging`, `smem`, `qcom-scm`, `secure_buffer`, `minidump`, `socinfo`, `mem_buf_dev`, `mdt_loader`.

Add these 16 missing modules:

```
qcom_aoss.ko
qcom_smd.ko
qcom_glink.ko
qcom_glink_smem.ko
rproc_qcom_common.ko
qmi_helpers.ko
qcom_sysmon.ko
qcom_pil_info.ko
qcom_ramdump.ko
oplus_mdmrst.ko
qcom_q6v5.ko
qcom_q6v5_pas.ko
pdr_interface.ko
frpc-adsprpc.ko
```

The paths in the existing build output are under `drivers/soc/qcom/`, `drivers/rpmsg/`, `drivers/remoteproc/`, `drivers/soc/oplus/mdmrst/`, and `drivers/char/` as listed by the dependency-closure analysis.

### Load order

Keep the existing E5ax order through `mdt_loader.ko` (currently position 62). Insert the new closure immediately after `mdt_loader.ko` and before `refgen.ko`/display/CPU modules:

```
qcom_aoss.ko          # after qcom_ipc_logging; no hard dependency on display
qcom_smd.ko           # after smem
qcom_glink.ko         # after qcom_ipc_logging
qcom_glink_smem.ko    # after qcom_glink + smem
rproc_qcom_common.ko  # after qcom_smd/glink/glink_smem/smem/qcom_aoss
qmi_helpers.ko
qcom_sysmon.ko        # after rproc_qcom_common + qmi_helpers
qcom_pil_info.ko
qcom_ramdump.ko
oplus_mdmrst.ko
qcom_q6v5.ko          # after rproc_qcom_common/oplus_mdmrst/smem/qcom_sysmon
qcom_q6v5_pas.ko      # after qcom_q6v5/mdt_loader/qcom_pil_info/qcom_ramdump/qcom_aoss
pdr_interface.ko      # after qmi_helpers
frpc-adsprpc.ko       # last, after rproc_qcom_common/pdr/socinfo/minidump/mem_buf/qcom_ramdump/secure_buffer
```

`frpc-adsprpc.ko` can be loaded earlier just to create nodes, but placing it last gives the best chance that the first daemon attach sees the rpmsg endpoint rather than blocking/failing transiently. Regenerate `modules.dep`; do not hand-write only `modules.load`.

### DTB change

Preferred minimal DTB patch, keeping every other stock property unchanged:

- `/soc/qcom,lpass@17300000`: replace or supplement `qcom,pil-tz-generic` with `qcom,kona-adsp-pas`.
- `/soc/qcom,turing@8300000`: replace or supplement with `qcom,kona-cdsp-pas`.
- `/soc/qcom,ssc@5c00000`: replace or supplement with `qcom,kona-slpi-pas`.

Use the Kona resources rather than generic `sm8250` initially because this msm-kernel has explicit Kona data matching the stock firmware names/SSR names. If the driver rejects stock vendor properties or power/clock sequencing, the fallback is a small source patch to `qcom_q6v5_pas.c` adding a `qcom,pil-tz-generic` match and selecting the resource by `qcom,firmware-name` (`adsp`/`cdsp`/`slpi`) or `qcom,pas-id`; that is more code but avoids DTB semantic edits.

Do not change the `qcom,msm_fastrpc` or `qcom,glink` nodes in the first E5ay image. They already match the vendor 5.15 adsprpc driver.

### Expected first-open success

Successful E5ay evidence should show:

- kernel log: `qcom_q6v5_pas` probe for lpass/turing, firmware `adsp.mdt`/`cdsp.mdt` loaded or a precise firmware/SCM error;
- GLINK log/thread for adsp and `fastrpcglink-apps-dsp` rpmsg endpoint;
- `adsprpc: opened rpmsg channel for lpass`;
- `/dev/adsprpc-smd` and `/dev/adsprpc-smd-secure` exist;
- `adsprpcd` no longer prints `open_device_node ... errno 2` and does not enter the 25 ms restart loop;
- first meaningful milestone: `remote_handle_open` for `adsp_default_listener` either succeeds or fails with a new, precise ioctl/rpmsg/PD error. A new error is still progress and must be captured, not retried blindly.

## SoundTrigger requirements

FastRPC is necessary but not sufficient for SoundTrigger. The stock SoundTrigger implementation `sound_trigger.primary.kona.so` does not link `libadsprpc` directly; it links `libtinyalsa`, `libaudioroute`, `libexpat`, ACDB loader components and opens the sound-card mixer. Strings show failure paths such as `Unable to open the mixer`, `platform init failed`, `No Listen device present`, and `Listen %d Audio Service`.

Therefore `getProperties_2_3()` can stop returning `-ENODEV` only when all of these are true:

1. ADSP boots and stays up; FastRPC listener/audio PD is available.
2. APR/q6 audio service path is up (`qcom,msm-audio-apr`, q6core/q6afe/q6asm/q6adm and the vendor Listen/LSM implementation or an ABI-compatible replacement).
3. A sound card exists at `/dev/snd/controlC0`, with the Listen capture PCMs/compressed devices expected by the vendor HAL.
4. The mixer controls and ACDB/backend names expected by `sound_trigger_platform_info.xml`/`sound_trigger_mixer_paths.xml` exist.
5. The passthrough audio service can load `sound_trigger.primary.kona.so` and `platform_stdev_init()` succeeds.

Minimal proof is not merely “SoundTrigger service retries disappeared”. Capture: `/proc/asound/cards`, `/proc/asound/pcm`, `/dev/snd` listing, `lshal` soundtrigger line, first audio HAL/soundtrigger open logs, and the exact return of `getProperties_2_3()` or downstream progress past `SoundTriggerMiddlewareService`/`DisplayManagerService`/`sys.boot_completed`.

Important scope warning: the 5.15 tree has upstream-style qdsp6/sm8250 audio support, but stock DT uses `qcom,kona-asoc-snd` and a large vendor Listen/LSM/audio machine stack. That is a separate, much larger port than FastRPC. E5ay should not claim full SoundTrigger repair unless those modules are already available and included.

## Single-boot E5ay evidence plan

Before boot, offline-gate the image: vermagic match, all `__versions` CRCs, no unresolved symbols, dependency closure, load-order closure, exact ramdisk member hashes.

During the one reviewed boot, capture early and at 15/30/60/90 s:

```
ls -l /dev/adsprpc* /dev/fastrpc* /dev/subsys_* /dev/snd 2>&1
cat /proc/asound/cards /proc/asound/pcm 2>&1
lsmod / cat /proc/modules
getprop | grep -E 'init.svc.*(adsprpc|audio|subsys)|sys.boot_completed'
lshal | grep -i soundtrigger
dumpsys media.audio_policy 2>&1 | head
logcat -b all -d | grep -Ei 'adsprpc|fastrpc|q6v5|glink|rpmsg|remoteproc|soundtrigger|audio|q6|apr|subsys'
dmesg | grep -Ei 'adsprpc|fastrpc|q6v5|glink|rpmsg|remoteproc|adsp|cdsp|slpi|apr|q6|pil|pas'
```

Success ladder:

1. **E5ay minimum success:** `frpc-adsprpc.ko` loads, both adsprpc nodes exist with expected minor 0/1, no `open_device_node ENOENT`, and adsprpcd reaches a later error or successful listener attach.
2. **Transport success:** ADSP remoteproc boot plus `opened rpmsg channel for lpass`; no q6v5 SCM/firmware fatal; `adsp_default_listener` opens successfully.
3. **SoundTrigger prerequisite success:** `/proc/asound` card0 plus Listen 1-7 capture devices and `/dev/snd/controlC0` exist; soundtrigger HAL appears in `lshal` hosted by the audio service.
4. **Android boot success:** no system_server main-thread SoundTrigger retry, display service/SystemUI progress, `sys.boot_completed=1`.

## Ranked risks and alternatives

1. **Remoteproc DT/driver mismatch (highest):** stock `qcom,pil-tz-generic` properties are vendor 4.19-style; 5.15 `qcom_q6v5_pas` expects different compatibles/property semantics. Mitigation: minimal compatible patch first; if probe fails, inspect exact error and use a compatibility shim rather than broad rewrites.
2. **Firmware/SCM boot failure:** `adsp.mdt` authentication or memory-region/power/clock setup may fail. This can crash or restart ADSP; only one reviewed boot and preserve first-run evidence.
3. **GLINK version/transport mismatch:** the rpmsg GUID matches, but the vendor 4.19 GLINK feature negotiation may differ. Evidence: no `opened rpmsg channel for lpass` despite ADSP boot.
4. **FastRPC ABI drift after node creation:** first open can succeed while `INIT_ATTACH`, mmap, or static create fails due to struct/layout differences. Evidence: exact ioctl error after ENOENT disappears; do not hide it by restarting.
5. **SMMU/context-bank/IOMMU mismatch:** adsprpc CB nodes have stock IOMMU properties; the vendor 5.15 driver expects them, but the E5aw SMMU state is custom. Watch for context faults at first map/init.
6. **subsys_daemon independent crash:** even correct remoteproc may not fix the vendor `subsys_daemon` SIGSEGV loop. Do not treat that as proof FastRPC failed unless q6v5/rpmsg evidence is absent.
7. **SoundTrigger still ENODEV after FastRPC success:** most likely missing APR/audio machine/LSM stack. That is a separate E5az+ port, not a reason to keep changing FastRPC blindly.

## Smallest possible FastRPC/ADSP change

The smallest diagnostic image is `frpc-adsprpc.ko` plus its mandatory dependency closure, even without full audio. It creates `/dev/adsprpc-smd` and eliminates the current ENOENT/restart loop if the ABI is compatible. However, without ADSP remoteproc + GLINK it is only a node-presence test: `INIT_ATTACH` will wait/fail at `verify_transport_device`/rpmsg. Therefore the recommended smallest *useful* E5ay is the 16-module closure plus the three remoteproc compatible updates above. What remains after that is the separate APR/q6/audio-machine/Listen/LSM repair needed for SoundTrigger and full audio.
