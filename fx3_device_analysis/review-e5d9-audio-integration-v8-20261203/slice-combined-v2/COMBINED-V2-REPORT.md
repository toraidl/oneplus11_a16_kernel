# E5D9 combined audio and display package v2

**Offline candidate built and verified.** No phone, boot, flash, commit, or push action was taken. v1 remains untouched.

| Artifact | Value |
| --- | --- |
| Candidate | `boot.img` |
| SHA-256 | `c534b5256e468c4f186b6b7ea089d7b1e55d0a575136849d456f703b568b1798` |
| Size | 95,698,944 B; 4,964,352 B headroom under the 96 MiB partition minus the 64 KiB AVB footer reserve |
| v1 image | `9ffdf18c57146bdf2f51c400d03c1898915d3da6fa85cd30ac991a18b7804714` |
| Kernel Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53`, byte-identical to v1 and the prescribed E5D9/M2 image |
| DTB | `8f5378f8da963857d58a7c5ddf65acfb29fcc399015355915b617d354b45dfae` |
| Modules | 21 v5 transport modules + 29 rebuilt audio modules + 3 providers; early `q6core.ko` omitted; 124 modules in `modules.load` |

## Changes from v1

### Fix 1 — firmware search path, ADSP start, and log buffer

- Bootconfig now sets `kernel.firmware_class.path = "/vendor/firmware,/vendor/firmware_mnt/image"`, `kernel.log_buf_len = "4M"`, and `kernel.audit = 0`. Packed-image readback confirms all three values. The header `log_buf_len=16M` to `1M` token remains unchanged from v1; the bootconfig supplies the 4 MiB override while the kernel Image remains identical.
- `/fx3-drm-test` now performs the E5C4-proven `remoteproc0/state` start, observes the PAS trace, and starts `/vendor/bin/pd-mapper`. Firmware paths are parsed as comma-separated entries and normalized with `/vendor/firmware` first; existing unrelated entries are retained.
- The existing E5D9 display helper is carried byte-identically as executable mode `0755` at `/fx3-drm-test-e5d9-display` and spawned as a child by the new helper, preserving its display probe behavior. The helper watchdog is 180 seconds, past the requested T+165s observation. Root can cancel it by creating `/dev/fx3-e5bq-watchdog.cancel`.

### Fix 2 — populate audio subtree after ADSP-UP and resolve APR core ownership

- `q6_dlkm` registers a `platform_driver` for `qcom,msm-audio-apr`. Its delayed work polls `q6core_is_adsp_ready()` and calls `of_platform_populate()` only after ADSP-UP; the DT node is not changed to `simple-bus`.
- `q6core_is_adsp_ready()` is restored inside `q6_dlkm`; the early `q6core.ko` is omitted from the package and load list so the APR core service has one owner. The `q6_dlkm` module dependency list no longer names early `q6core.ko`.
- Added `dev_info` records report APR `svc_id`, the `q6core_probe` AVS result, and populater probe/population status.

### Fix 3 — APR service coverage for SoundTrigger and voice

- The raw and DTBO-merged `qcom,apr_tal_rpmsg` tree now includes `apr-service@9/@a/@b` for MVM/CVS/CVP, `@c` for USM, and `@d` for LSM.
- `q6_apr_ids[]` now claims MVM, CVS, and CVP in addition to the existing CORE/AFE/ASM/ADM/USM/LSM IDs.
- Raw-tree and stock-overlay validation passed. All unrelated decoded nodes, including display nodes, are unchanged, and `/soc/qcom,mdss_mdp@ae00000` retains UBWC `0x40000000`.

The source diff is in `q6-apr-fixes.patch`; the exact `vmlinux` pin is recorded in `logs/vmlinux-pin.txt`. The audio cohort rebuilt against the pinned E5 tree with `-Werror` and strict MODPOST. `q6_dlkm.ko` has the expected E5 vermagic and no dependency on early `q6core.ko`.

## Offline gates

- **GATE4:** 8,254 `__versions` entries; 0 CRC mismatches; 0 unresolved CRCs.
- **GATE5:** 0 unresolved undefined symbols; 0 providers outside dependency closure; 0 load-order errors.
- **Result:** `RESULT PASS` from the offline ramdisk gate; packed-image readback and `verify.sh` are recorded in the logs.
- Image identity proof: `Image-identity.txt` compares the extracted v1 and v2 Image bytes directly and records the common SHA-256.

## First-boot capture plan (W0–W3)

This is a checklist for the authorized next device run; no device run is included in this offline package.

- **Before/at first ADB:** start a continuous `/dev/kmsg` capture (`adb shell 'cat /dev/kmsg' > kmsg-stream.txt &`). Preserve the raw capture.
- **W0, first ADB around T+7–10s:** record `uname -r`, boot ID, `dmesg | head -60`, and full `dmesg`. Confirm `log_buf_len=4M`, `audit=0`, and the vendor-first firmware path in the kernel command-line/bootconfig evidence.
- **W1, T+20s:** capture remoteproc state and PAS start/probe traces; firmware search path; rpmsg, APR bus, audio platform and SoundWire device lists; cards/PCM; display state and KGSL fault count; plus a dmesg snapshot.
- **W2, T+85s:** record uptime/date, `boot_completed`, audio cards, display state, relevant processes (`system_server`, `audioserver`, SoundTrigger, `pd-mapper`, `adsprpcd`, `bootanim`), audio/SoundTrigger HAL listing, full logcat, and dmesg.
- **W3, T+165s:** repeat W2 after the ~146s SoundTrigger watchdog window. Keep the same-boot capture and confirm display remains fault-free while checking whether audio and boot completion settled.

The result is an offline package PASS only. Runtime ADSP boot, audio-card creation, SoundTrigger behavior, display stability, and user-visible playback still require this bounded first boot.
