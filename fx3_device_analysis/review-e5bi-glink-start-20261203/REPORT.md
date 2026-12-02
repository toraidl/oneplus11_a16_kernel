# E5BI Find X3 legacy GLINK SMEM start

**Offline gate PASS.** This image is prepared for one reviewed temporary boot on PEDM00 / OP4E5D, USB serial 7f95dee9. This delivery covers the build, image readback and a locally mocked runner. Device behavior is pending.

E5BH reached ADSP PAS READY and reported `17300000.qcom,lpass` running. APR and Q6 modules were loaded. RPMSG had zero device entries, APR bus was absent, and ALSA exposed only the timer. The legacy `qcom,glink` platform driver was bound, but its SMEM registration path omitted the transport start call. The E5BH dmesg had already wrapped past the start window. [E5BH device evidence](/home/bruce/kernel_build/fx3_device_analysis/review-e5bh-kona-audio-20261203/device-run/transport.txt) · [E5BH report](/home/bruce/kernel_build/fx3_device_analysis/review-e5bh-kona-audio-20261203/REPORT.md)

## Changes

- `glink_probe_ssr_cb()` logs the SSR label and code. `glink_probe_smem_reg()` logs the register result, starts a valid SMEM edge, then logs the start result. A failed start logs its error, unregisters the edge, clears the stored pointer and returns the error. The existing shutdown callback and header declaration cover teardown and the start API. The change applies to legacy SMEM edges with SSR notifications. [glink_probe.c](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/glink_probe.c)
- `qcom_glink_native_start()` logs the edge, requested IRQ, IRQ request result, version-send result and chrdev result. `qcom_glink_rx_open()` logs the edge, channel and remote channel ID. `qcom_glink_create_remote()` logs the host's OPEN send for a remote-initiated endpoint. These additions preserve native control flow. [qcom_glink_native.c](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/rpmsg/qcom_glink_native.c)
- Both boot-v2 fields, `cmdline[512]` and `extra_cmdline[1024]`, contain `audit=0 log_buf_len=8M`. The explicit 8 MiB setting replaces E5BH's 16 MiB request. The first field has room once `fx3.odm_manifest_dsds=1` moves intact into `extra_cmdline`. The audit setting is intended to suppress the AVC flood in the diagnostic boot. [Packed header readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/payload-readback.txt)
- The 8T runner filters for plain, case-insensitive `apr` and keeps a separate `dmesg-glink.txt` per snapshot. It reports both RPMSG and APR bus directory presence and contents, GLINK platform symlinks, children such as `soc:adsp` and GLINK/IPCC IRQ counts. It keeps the first-live and +38/+65/+92 s snapshots, 120 s capture cap and 60 s stock recovery window. The first-live snapshot runs in parallel with the schedule so it can finish without delaying +38 s. The runner reserves the hash before the bootloader transition and uses an exit handler for recovery and `result.code`, including transport errors on the bootloader dispatch. [Runner](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/work/run-e5bi-8t.sh) · [Runner checks](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/runner-checks.txt)

## Rebuild and gate

Run from `/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203` with the two source edits applied.

```sh
./build-modules.sh
python3 pack.py
sha256sum -c SHA256SUMS
```

The builder copies the prepared `oneplus11_a16/kernel_platform/out/kona-thinlto/msm-kernel` tree. It uses Android Clang r450784e / 14.0.7, the original NDK r23 user flag settings, prebuilts pahole 1.23 and GKI split-BTF base, and the original Kona symbol table with the two rebuilt owners regenerated. The `make` invocation passes `ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu-` and a mixed symbol tree, and targets only the two GLINK `.lto.o` prelinks and `.ko` files. Explicit prelinks prevent Kbuild from reusing stale ThinLTO ELF objects. The donor and build copies compare byte-for-byte for `.config`, `auto.conf`, `autoconf.h`, `kernel.release` and `utsrelease.h`. An unrelated source diff hash taken before the build still matches. [Build script](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/build-modules.sh) · [Build log](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/logs/module-build.log) · [Two-file patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/glink-start.patch)

Both modules have `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`, the same module metadata and export CRCs as E5BH, and identical existing import CRCs. `glink_probe.ko` adds exactly one import, `qcom_glink_smem_start`, with CRC `0x0173aa48` from the unchanged packed SMEM provider. Its SMEM import list is:

```text
                 U qcom_glink_smem_register
                 U qcom_glink_smem_start
                 U qcom_glink_smem_unregister
```

The full packed gate uses the exact E5BH kernel `vmlinux` and all 96 packed modules. It reports 6,168 `__versions` entries, zero CRC mismatches, zero unresolved CRCs or undefined symbols, zero dependency/load-order errors and zero unknown module options. The image readback confirms the kernel Image and DTB hashes and compares all 121 CPIO records in order, including metadata. Only the two specified records have new module bytes. The ADSP helper, module load/dependency/option files and the other 94 modules match E5BH byte for byte. The boot header outside the ramdisk size and two command fields matches E5BH. A second build from a fresh copy of the Kona output reproduced both module hashes. [Module ABI](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/module-abi.txt) · [Full gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/offline-gate.txt)

| Artifact | SHA-256 |
|---|---|
| E5BI-kona-glink-start.img, 83,968,000 bytes | `914491849e78c664ee9af71ab221ac35e0bc5c4471d4293be9405a5bc9106e87` |
| E5BH input image | `df36e773de2149499accc23571605f1441825fbe384981efd4f6e27daea3b0a1` |
| Kernel Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0` |
| Packed ramdisk | `f2f1277c9ff3866e94415c48d081ed57939702689d8d7e12c7c77254902e350c` |
| glink_probe.ko | `6f3cc295b9e239f5ca5036acfa2d48a79f97b262990b0411fbb68bb74cb59e98` |
| qcom_glink.ko | `105ff1aaa8b5430973df5015fdec2e89adb4bd4f8a61c05a75a146c317eb556e` |
| run-e5bi-8t.sh | `eeae62b229fdca35511d5f2c101e7b7a2c5da84e597998895dc8739812375b6c` |

The image hash is identical in [SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/SHA256SUMS) and [ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5bi-glink-start-20261203/ALLOW_RUN).

## Expected markers and next diagnosis

The ADSP helper should again show `start_write_rc=0`, `state=running` and `ready_wait_rc=0`. For the same boot ID, expect the following progression. IRQ work can interleave RX markers with the final start messages.

1. `FX3E5BI SSR label=lpass code=1` (AFTER_POWERUP) and `FX3E5BI SMEM register label=lpass rc=0`.
2. `FX3E5BI native_start edge=lpass irq=<n> irq_request_rc=0`, `version_send_rc=0`, `chrdev_rc=0` and `FX3E5BI SMEM start label=lpass rc=0`. A zero version-send result records local TX completion.
3. `FX3E5BI rx_open edge=lpass channel=apr_audio_svc rcid=<n>`, then the host `tx_open` log and the RPMSG/APR binding evidence in sysfs and `FX3E5BH APR channel=apr_audio_svc domain=4 pdr=none`.
4. A matching `FX3E5BH q6core_get_state rc=0 state=<n>` or a successful service-version transaction proves the return path. `FX3E5BH LSM service version rc=0` records LSM in the firmware service table. The ALSA card, Listen endpoints and SoundTrigger remain separate runtime checks.

| Same-boot result | Next diagnosis |
|---|---|
| PAS running and no lpass SSR callback, or register rc nonzero | Check the legacy platform binding, lpass notifier event, and the SMEM descriptor and mailbox acquisition errors. |
| Register rc 0 and start rc nonzero | Use `irq_request_rc` to distinguish IRQ lookup/request from later start stages. If IRQ setup passed, check CPU affinity allocation and the version-send result. A nonzero `chrdev_rc` is logged separately because the native function still returns zero for that case. |
| IRQ request succeeds and version-send marker is missing | Check for missing early logs first. A TX FIFO with no available space can leave the existing version-send loop waiting. |
| Start rc 0 and no `rx_open` for `apr_audio_svc` | Check GLINK IRQ counts and other received channel opens to distinguish no incoming transport traffic from a missing audio channel. Inspect IPCC RX, SMEM RX FIFO and version negotiation before revisiting APR. |
| `rx_open` for `apr_audio_svc` with no Q6 reply | Check local OPEN send/ACK, the RPMSG binding, APR domain and service devices. With binding established, inspect APR TX intents, reply opcode/token and ADSP audio-PD readiness. |

The stock IPCC route, early log retention and the partial-start cleanup need live observation. An IRQ-request failure reaches the existing native teardown before an edge IRQ has been assigned. Check the first captured dmesg for `audit: disabled (until reboot)` and the retained early PAS and GLINK markers.

## One reviewed run

1. On the workstation, run `sha256sum -c SHA256SUMS` in this directory and compare the image hash with the exact two-space hash line in `ALLOW_RUN`. Review any existing STOP disposition and confirm PEDM00 / OP4E5D is on stock #155 with the established USB path back to stock.
2. Stage `E5BI-kona-glink-start.img`, `ALLOW_RUN` and `work/run-e5bi-8t.sh` together in `/data/local/tmp/fx3-e5bi/` on the rooted OnePlus 8T OTG host. Keep any existing `STOP_ALL_TESTS` or `attempt-*` evidence. In the 8T root shell, invoke this command once:

   ```sh
   /system/bin/sh /data/local/tmp/fx3-e5bi/run-e5bi-8t.sh
   ```

3. Preserve `run-*/`, including `result.code`, `run.log`, pre/candidate/post identities, pstore, `diag-*`, `dmesg-follow.txt` and the `audio-*` snapshots with their boot IDs and command statuses. Result 0 requires candidate ADB, a new stock #155 boot ID with `boot_completed=1`, and no captured panic/Oops. Result 6 means a harness criterion failed. Result 2 is an abort. The transport diagnosis comes from the markers and sysfs readback.
