# E5BK Find X3 Q6 CORE retry

**Offline gate PASS.** Prepared for one reviewed temporary boot on Find X3 PEDM00 / OP4E5D, USB serial 7f95dee9. Q6 replies and watchdog recovery await device verification.

E5BI brought up the legacy lpass GLINK SMEM edge at device uptime +25.697 s. The ADSP opened `apr_audio_svc`, the host sent its OPEN successfully, and APR bound domain 4 and enumerated CORE, AFE, ASM and ADM. CORE state returned `-110` at +28.675 s and both service-version opcodes timed out by +29.188 s. The last captured dmesg extends to +84.427 s and shows repeated FastRPC `0x20c` allocation failures. ADB later became unavailable, the harness returned 6 and a force reset restored stock #155. The cause of the ADB loss remains open. [E5BI run finding](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/RUN-1-FINDING.md)

## Q6 schedule and recovery watchdog

- The E5BK copy of the patched E5BH `q6core.c` replaces the 4 × 125 ms startup loop with one immediate attempt and delayed work at +35, +55 and +80 s **after CORE probe**. Each attempt sends one AVCS state query and requests a fresh service table for LSM, retaining the existing framework-to-legacy opcode fallback. Fresh queries let a later table list services that were absent in an earlier reply. The public service API still uses its cache. The work stops when the same attempt returns nonzero state and LSM rc 0, or after four attempts. Starts at or after +89 s are skipped to leave time for the three 250 ms reply waits inside the +90 s window. Removal unpublishes the endpoint and synchronously cancels the delayed work. [Q6 source](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/src/q6core.c)
- The original helper rebuild matched the E5BI CPIO payload byte for byte. The E5BK helper adds one child when its existing diagnostic sink opens. The child sleeps until device uptime +130 s using absolute `CLOCK_BOOTTIME`, checks the current PID 1 root for `/dev/fx3-e5bk-watchdog.cancel`, calls `sync()`, checks again, then dispatches `reboot(RB_AUTOBOOT)` if the file is absent. Its status appears in the existing helper log or dmesg as `FX3E5BK watchdog`. The normal runner recovery leaves it armed so it remains available if the ADB reboot fails. This fallback requires the child to run, sync to complete and the kernel restart path to work. A force reset remains the recovery path if neither reboot succeeds. [Helper source](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/src/fx3-e5bk-start.c) · [Watchdog mock checks](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/watchdog-checks.txt)
- The runner keeps the first-live and host +38/+65/+92 s snapshots. Each includes RPMSG and APR bus entries, `remoteproc0/state`, ALSA cards, `ps -A` and labeled init state and PID properties for the FastRPC daemons. It saves separate `dmesg-q6-retry.txt` markers and avoids Toybox word-boundary escapes. E5BI's host clock was about 8 s ahead of device uptime and CORE probed around device +26 s. The probe-relative +80 s attempt is therefore around host +114 s. A host +116 s snapshot and a +126 s capture cap allow that result to be collected if ADB survives. Normal recovery dispatch follows the final capture and preserves the 60 s stock window. An unacknowledged reboot leaves one full stock window after the estimated watchdog deadline, using the candidate uptime sampled at first-live. [Runner](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/work/run-e5bk-8t.sh) · [Runner mock checks](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/runner-checks.txt)

## Build and verification

Run in this directory.

```sh
./build.sh
python3 pack.py
sha256sum -c SHA256SUMS
```

The build copies the prepared E5BH vendor output and its ThinLTO configuration and uses Android Clang r450784e. External Kbuild targets only `q6core.ko`, with the APR symbol CRCs from the unchanged E5BH provider. The helper uses NDK 28.2 Android API 35, static AArch64, `-O2 -Wall -Wextra -Werror`, as in E5BF. E5BH's source and build inputs were preserved. [Build script](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/build.sh) · [Module build log](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/logs/module-build.log)

The unpacked image preserves the E5BI kernel, DTB, both boot command fields including `audit=0 log_buf_len=8M`, CPIO order and metadata, and the other 95 modules, including both GLINK modules. Only the `q6core.ko` and `fx3-drm-test` CPIO payloads differ. Q6 vermagic is `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`. Both Q6 exports and their CRCs match E5BI. The delayed-work import change raises Q6's import CRC count from 19 to 22. The rebuild carries its own source revision in `scmversion`. The full 96-module gate checked **6,171** version CRCs with zero CRC mismatches, unresolved symbols, dependency or load-order errors, and unknown module options. [Readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/payload-readback.txt) · [Q6 module ABI](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/module-abi.txt) · [Full gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/offline-gate.txt)

| Artifact | SHA-256 |
|---|---|
| E5BK-kona-q6-retry.img, 83,968,000 bytes | `d30146f0f63b1cf67448f9beb711b7fcdf04e48b1bc61dddbe3df6d95b46d6aa` |
| E5BI input | `914491849e78c664ee9af71ab221ac35e0bc5c4471d4293be9405a5bc9106e87` |
| Kernel Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0` |
| Ramdisk | `9a531f117e05d829a2a446d7d4216a788c1495f973dff9f45baeeaccc9cb28eb` |
| q6core.ko | `5236e0c6ddc210c7f1a1408cc342e9298d5e93a024071f74bed6f7059e4f5c2c` |
| ADSP helper with watchdog | `133c8e5436033612bcf390b2e0cd1f302534d2352d11ab7b8c56fa28427a929a` |
| run-e5bk-8t.sh | `1b002e49215fd4a43bcb1bd8f8af53b4d4cdfbd8acda26933b56ba0a36cdba1c` |

The image hash is the same in [ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/ALLOW_RUN) and [SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/SHA256SUMS).

## Runtime decision tree

Require the candidate boot ID, PAS READY and the existing `FX3E5BI` lpass start, `apr_audio_svc` OPEN and APR bind markers first. The immediate attempt preserves both `FX3E5BH` Q6 markers. Each attempted probe-relative offset 0, 35, 55 or 80 s emits the matching pair below. `t_ms` records elapsed time at each result and can exceed the nominal offset by the query duration.

```text
FX3E5BK q6core_retry attempt=<0..3> t_ms=<elapsed> rc=<rc> state=<n>
FX3E5BK LSM_retry attempt=<0..3> t_ms=<elapsed> rc=<rc> api=<hex> branch=<hex>
```

| Same-boot evidence | Interpretation and next action |
|---|---|
| State rc 0 with nonzero state and LSM rc 0 | CORE and LSM enumeration responded. A delayed success after the immediate timeout establishes that the service became responsive later in the boot. Record the first passing attempt. |
| State rc 0 with state 0, or LSM rc 0 alone | A matching DSP reply proves the round trip. Use later evidence to decide whether CORE reached ready state. |
| CORE replies and LSM returns `-ENODATA` | The firmware responded with a service list that omitted LSM. Compare later lists and the audio-PD startup state. |
| APR remains bound and every observed retry through +80 s returns `-110` | Inspect APR TX intent availability and submitted opcode/token, RX completion and response token matching, then `adsprpcd_audiopd` and ADSP audio-PD state. Retain the FastRPC allocation errors as correlated evidence. |
| ADB or capture disappears before the final attempt marker | Record the last verified attempt. Use recovery evidence and keep the later Q6 result open. |

## One reviewed run

1. Verify `sha256sum -c SHA256SUMS` and the exact image hash line in `ALLOW_RUN`. Review the existing STOP disposition and verify the target is PEDM00 / OP4E5D on completed stock #155 with the known force-reset recovery path.
2. Stage the image, `ALLOW_RUN` and `work/run-e5bk-8t.sh` in `/data/local/tmp/fx3-e5bk/` on the rooted OnePlus 8T OTG host. Run once in its root shell.

   ```sh
   /system/bin/sh /data/local/tmp/fx3-e5bk/run-e5bk-8t.sh
   ```

3. Preserve the whole `run-*/` capture, including `result.code`, `run.log`, boot IDs, `diag-*`, `dmesg-follow.txt`, the audio snapshots and post-stock identity. The runner waits for stock #155 `boot_completed=1` and a fresh boot ID. If the fallback window expires without verified stock, use the reviewed manual recovery and preserve its separate boot identity evidence.
