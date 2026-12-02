# One reviewed replacement boot

## Offline inputs and application

Use isolated build copies. The original reference paths and raw-file hashes are in [BASE-SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5q-sol-teardown-20261202/patches/BASE-SHA256SUMS). The display-input checkpoint after the first three display patches is in [E5R-SHA256SUMS](/home/bruce/kernel_build/fx3_device_analysis/review-e5q-sol-teardown-20261202/patches/E5R-SHA256SUMS).

| Target | Base and apply order |
|---|---|
| Vendor S2 `arm_smmu.ko` | `arm_smmu-breadcrumb-20261129/kernel`, source SHA-256 `4d2862af5acbf2d255d250291b56e9ba7e75951c59a12679b01093a099351d5c`. Apply `0001 → 0009a`. |
| Vendor `msm_drm.ko` | Clean `review-e5m-mdp-only-20261202/src/display-drivers`. Apply `0002 → 0003 → 0004 → 0006 → 0007 → 0008 → 0009b`. |
| Boot DTB | `review-r47msg-display-stagec1-20261202/dt/dtb-e5d-display.dtb`, SHA-256 `4477aa2e3845611be581ccb42041b3873edbd74ef51e37e97615858dcbefcb10`. Apply `0009c` to its decompiled DTS or use the equivalent property edit below. |
| Kernel, initramfs, bootargs and remaining DT | Carry forward the [E5r packaging inputs](/home/bruce/kernel_build/fx3_device_analysis/review-e5r-neon-plane-20261202/scripts/package.sh), with the two replaced modules and updated boot DTB. |

Use `patch --batch --forward --fuzz=0 -p1` in each build copy. The checked DTS path is `boot.dts`, obtained with the existing local `smmu-readonly-log-20261130/build/kernel/scripts/dtc/dtc -q -q -q -I dtb -O dts -o boot.dts <original-dtb>`. Base DTS SHA-256 `a3b1535a30506370d54cb0161458b31fa51a4f715df6b2b93d25f45d80fdf6f7`. Patched DTS SHA-256 `0847e51ea342cef8a19e69f1197e28f65a694a5a3194050252b7524825e69dfa`. If `fdtput` is available, an equivalent binary edit on the copied boot DTB is:

```sh
fdtput -t x "$CANDIDATE_DTB" /soc/qcom,mdss_mdp@ae00000/qcom,smmu_sde_unsec_cb qcom,mdp-only-splash-memory 638
```

Complete the build/KMI/CRC and module-load order gates, read back the packaged kernel, cmdline, modules and DTB, and verify their hashes. Apply the actual DTBO offline and verify the sole intended effective DT delta is `qcom,mdp-only-splash-memory = <0x638>` on the unsecure child. Resolve that phandle back to the 35 MiB reserved range. Verify stock SID/mask, early-map, non-fatal policy, and MDP-only connector stubs. Check that the exact kernel/provider combination can create `IOMMU_RESV_DIRECT` mappings and exclude the range from the DMA allocator. Confirm 0004 restores four DMA SSPPs' valid formats with the effective legacy DGM child topology. Arm only the new reviewed image hash. Existing E5q/E5r gates do not cover it.

## Boot and expected evidence

1. The coordinator records one exact authorized USB serial, PEDM00/OP4E5D, kona, slot, healthy 4.19.325 #155 stock build and boot ID. Enforce the reviewed STOP gate and verify the 64 MiB reserve5 geometry. Save the pre-image and hashes. Any permitted clear/write is limited to the last 2 MiB. Use a fresh timestamped capture path.
2. Run exactly one `timeout 60 "$FASTBOOT" -s "$FASTBOOT_SERIAL" boot "$REVIEWED_IMAGE"` after confirming fastboot identity. Record the full transfer result. Watch for the same device to reach 5.15 ADB or for stock watchdog recovery within the reviewed 120 s window. Ambiguous transfer consumes the attempt.
3. Expect imported SME6/CB5 with SID 0x820/mask 0x402 and display handoff count, one unsecure child bound and grouped, then `FX3SEL MDP-only splash identity mapping verified` with `0x9c000000–0x9e2fffff`, then `FX3SEL MDP-only S1 enabled`. These markers come from the verified-map and successful-enable paths. Omit 0005a/b and their delays. A third diagnostic overlay is unnecessary for this boot because the new gate logs before and after enable and fails before enable on a missing map.
4. On live 5.15, collect dmesg immediately and after the collector completes, modules, boot ID, unsecure child driver/link and group, group `reserved_regions` if present, deferred devices, `/dev/dri`, `/sys/class/drm`, and DRM debugfs card name where available. Expect SDE rev `0x60000000`, modeset object initialization leading to registered msm DRM `/dev/dri/card0`, no connector for that card, and a quiet unsecure fault handler. Capture the old failure signatures explicitly. Basic DRM registration is the goal here.
5. Preserve the first raw capture and hashes, then return to the same stock slot/build through the reviewed reboot or watchdog path. After recovery, capture the reserve5 post-image and tail, pstore if readable, stock identity and new boot ID, and compare reserve5 outside the permitted tail between snapshots. Retain record sequence gaps and the latest durable marker when parsing.

Pass requires positive same-boot mapping and registration evidence, no repeated unsecure translation fault, no GEM/DRM-MM warning, no component block, no watchdog, and confirmed stock return. An explicit map-check failure before S1 with a clean unwind is useful failure evidence. Missing positive evidence, ambiguous transport, watchdog, old failure signatures, or any bad identity fail the trial. Preserve STOP and raw evidence. No second temporary boot follows. Use only the established stock #155 recovery path, within the device authorization.
