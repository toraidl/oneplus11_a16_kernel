# E5BN Find X3 FastRPC audio-PD diagnostic

E5BN corrects the FastRPC allocation limit's zero initialization and instruments the next step. It is prepared for one reviewed temporary boot on PEDM00 / OP4E5D, serial 7f95dee9. The audio-PD and Q6 responses await live verification.

## Why E5BK rejected 524 bytes

E5BK had lpass GLINK and APR on the same boot. CORE and LSM still returned `-110` in the immediate attempt and at probe-relative +37 s. At device +25.750959 s, 24 µs after the lpass FastRPC RPMSG open log, PID 527 began repeatedly failing the positive-size check for `0x20c`. Its daemon identity remains unresolved. USB/ADB dropped around device +69 s, and the existing +130 s watchdog returned stock #155. [E5BK run finding](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/RUN-1-FINDING.md) · [Captured dmesg](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/device-run/snap-92/dmesg.txt:9923)

1. The exact E5BK FastRPC module matches E5BA's built binary. Its driver zeros the shared `gfa` object at module initialization. The only subsequent assignment to `max_size_limit` is in `fastrpc_cb_probe()`, after parsing the context bank. The bound is global, so a file can have a usable reserved-memory device with the limit still zero. With no registered ADSP context-bank session, `fastrpc_session_alloc_locked()` uses the existing ADSP reserved-memory device as its fallback. E5BK logged that device's reserved-memory assignment before either allocation failure. [E5BK FastRPC source](/home/bruce/kernel_build/fx3_device_analysis/review-e5ba-fastrpc-20261203/work/mod-build/adsprpc.c:5566)
2. The FastRPC parent calls the audio PDR setup before `of_platform_populate()`. At +2.758522 s it returned `-517` and skipped child population. The frozen kernel has `CONFIG_QRTR` disabled and the E5BK ramdisk contains no QRTR module. In this QMI implementation, `-EAFNOSUPPORT` while creating the QRTR socket becomes `-EPROBE_DEFER`. The retry then returned `-17` because the first probe had left `fastrpc_cdsp_status` in sysfs. The limit was already suppressing the separate `0x32000` CMA request during module init. This establishes why the global bound did not acquire a value before the ADSP traffic. [Early E5BK dmesg](/home/bruce/kernel_build/fx3_device_analysis/review-e5bk-q6-retry-20261203/device-run/snap-92/dmesg.txt:1589) · [Frozen kernel configuration](/home/bruce/kernel_build/fx3_device_analysis/review-e5aw-dmaheap-20261202/kernel/.config:1459) · [QMI socket error path](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/soc/qcom/qmi_interface.c:675)
3. All three DTBs in the stock boot image, archived live stock DT, E5BK's packed DTB and its stock-DTBO-merged form agree. `/soc/qcom,msm_fastrpc/qcom,msm_fastrpc_compute_cb10`, `cb11` and `cb12` have label `adsprpc-smd` and `qcom,iommu-dma-addr-pool = <0x80000000 0x78000000>`. All 15 FastRPC context-bank size cells are `0x78000000`. The published Find X3 4.19 source warns on a service-locator failure and proceeds to child population. Its context-bank probe installs the same limit value. [DT comparison](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/dt-evidence.txt) · [OPPO 4.19 FastRPC probe](/home/bruce/oplus_kernel_sm8250/android_kernel_oppo_sm8250-oppo-sm8250_u_14.0.0_oppo_find_x3/drivers/char/adsprpc.c:5190)

## Packed changes

- `fastrpc_init()` initializes the global limit to the driver's existing fallback, `0x78000000`. The positive-size check and exclusive upper bound still apply. A context-bank probe can supply its own nonzero limit as before. The packed DTB matches E5BK and PDR setup retains its existing error handling. This fixes the false zero-bound rejection while retaining visibility into the QRTR/PDR dependency. The same initialization also lets the early `0x32000` CMA request reach its existing DMA allocator. [FastRPC patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/src/adsprpc.patch)
- `FX3E5BN fastrpc_init` records the initial limit. `parent_probe` captures the probe return and ADSP session count. `cb_populate` and `cb_pool` report the child population return code and the per-node DT read result, raw cells, and limit when the context-bank parser is reached. The allocation guard logs failures with the observed limit, domain, device, context-bank index, session count, PD/type, kernel caller, command and PID/TGID. It rate-limits failures and emits a one-time `buf_limit_pass` for the first admitted ADSP `0x20c` request. `buf_alloc_ok` records the first new allocation on that path after DMA and any existing assignment checks. Cache hits can satisfy a request without emitting that new-allocation marker.
- Q6 keeps the bounded E5BK worker and its `FX3E5BK` correlation markers. Attempts are scheduled immediately and at probe-relative +10, +20, +30, +45, +55 and +80 s. State and LSM are queried on each attempt until ready state and LSM rc 0 coincide. The published Q6 exports and the +89 s last-start bound remain the same. [Q6 schedule patch](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/src/q6core.patch)
- The 8T runner derives the device clock offset from first-live `/proc/uptime`. At device uptime +30, +45 and +60 s it captures the full `ps -A`, init service and PID properties, and a short raw and filtered logcat. Each `daemon-*` sample preserves before/after boot IDs and command status. It retains the first-live and host +38/+65/+92/+116 s audio snapshots and continuous kernel marker capture. The +126 s capture cap, stock recovery window and +130 s helper watchdog are unchanged from E5BK. [Runner](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/work/run-e5bn-8t.sh) · [Runner checks](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/runner-checks.txt)

## Offline verification

Run in this review directory.

```sh
./build.sh
python3 pack.py
./verify.sh
```

The build uses the prepared E5BA/E5BH Kona ThinLTO configuration and symbol ABI, Android Clang r450784e, the exact prior FastRPC staged sources including the lpass RPMSG alias, and the existing APR peer exports. Both modules keep vermagic `5.15.197-g8b939bbf6d30-dirty SMP preempt mod_unload modversions aarch64`, export CRCs, and existing import CRCs. FastRPC adds the two logging imports `___ratelimit` CRC `0x1d24c881` and `_dev_info` CRC `0x6aefebc3`, raising 166 version entries to 168. Q6 retains all 22 entries and its seven retry offsets were verified in the built module's `.rodata`. Both new modules carry the build checkout's SCM metadata. [Build](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/build.sh) · [Pack](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/pack.py) · [Verify](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/verify.sh) · [ABI output](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/module-abi.txt)

Packed readback verifies the boot-v2 header aside from ramdisk size, kernel Image, DTB, both command fields, and all 121 ordered CPIO records and metadata against E5BK. The only changed payloads are `frpc-adsprpc.ko` and `q6core.ko`. The other 94 modules, ADSP helper and watchdog are byte-identical. All 6,173 version CRC checks pass with zero mismatches, unresolved symbols, dependency/load-order errors or unknown module options. [Readback](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/payload-readback.txt) · [Gate](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/offline-gate.txt)

| Artifact | SHA-256 |
|---|---|
| E5BN-kona-fastrpc-pd.img, 83,968,000 bytes | `c9310cc759d13a26b3cbc3a2713b81e3e3943599746f5b0530150de3ca772a7e` |
| E5BK input image | `d30146f0f63b1cf67448f9beb711b7fcdf04e48b1bc61dddbe3df6d95b46d6aa` |
| Kernel Image | `94c4cc162a5891b9a116fdfd3e1af230874e5a6faccf829ff9a9ba0c6143ef53` |
| DTB | `8292b299af0fc5a8460f2b665080213cda40636b8bbab1199785518cef41b3d0` |
| Ramdisk | `674990c84a67834204a64154ba4860bce17d8714fe377fbb9a1ad0483f92249a` |
| frpc-adsprpc.ko | `c46acba170ffc42628b18e9688631b1f3fa1854dd2c9eb0702b5bef471571a69` |
| q6core.ko | `12045dcff39db0800d83b4fdf140fdad6567f307b93e57652b40fb8cfeb7a330` |
| ADSP helper with watchdog | `133c8e5436033612bcf390b2e0cd1f302534d2352d11ab7b8c56fa28427a929a` |
| run-e5bn-8t.sh | `9e311b39f701e9ce7b5a61c9138b54e9074b2242adc3a264acd630d19cb7f6f1` |

The image hash matches [SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/SHA256SUMS) and [ALLOW_RUN](/home/bruce/kernel_build/fx3_device_analysis/review-e5bn-fastrpc-pd-20261203/ALLOW_RUN).

## Interpret the one-run evidence

| Observation | Interpretation |
|---|---|
| `buf_limit_pass size=0x20c limit=0x78000000` | The original guard no longer rejects this request. Use `buf_alloc_ok`, any DMA or assignment errors, and daemon state to evaluate the next stage. |
| `parent_probe rc=-517` then rc `-17`, `adsp_sessions=0`, and no `cb_pool` | The existing QRTR/PDR and deferred-probe failure still blocks real context-bank setup. The allocation log identifies whether the reserved-memory fallback handled this request. |
| `0x20c` sizes still rejected | Read the runtime limit, then correlate any `cb_pool pool_rc` and binary/boot identity to locate the writer or confirm the candidate loaded. |
| Q6 state or LSM rc 0 | A matching DSP reply proves the round trip. Match the attempt timing against the audio-PD and FastRPC evidence before attributing the recovery. |
| `0x20c` passes and Q6 still returns `-110` | Check audio-PD registration and FastRPC DMA/invoke results, followed by APR TX intents/tokens and RX completion. QRTR/PDR remains an independent dependency. |
| USB disappears after early snapshots | Preserve the last same-boot markers and keep later Q6 outcomes open. At the E5BK +25.75 s probe time, the +10/+20/+30 s attempts should precede device +69 s; +45/+55/+80 s can fall after the previous loss boundary. |

## Stage one reviewed run

1. Run `./verify.sh`, review the existing STOP disposition, and verify completed stock #155 and the known recovery path for USB serial 7f95dee9.
2. Stage `E5BN-kona-fastrpc-pd.img`, `ALLOW_RUN` and `work/run-e5bn-8t.sh` in `/data/local/tmp/fx3-e5bn/` on the rooted OnePlus 8T OTG host. Invoke once in its root shell.

   ```sh
   /system/bin/sh /data/local/tmp/fx3-e5bn/run-e5bn-8t.sh
   ```

3. Preserve the `run-*/` directory, especially `daemon-*`, `audio-*`, `dmesg-follow.txt`, timestamps, status/boot-ID files, `result.code` and post-stock identity. The normal recovery window is 60 s. If the reboot is unacknowledged, the runner allows the existing watchdog's stock window before reporting failure.
