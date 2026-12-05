# QCA6390 WiFi-7 offline candidate

## Result

Candidate image SHA-256: `c437b54585449c3966cd2c4007586da794245a7f12345bf051fecada7ab53e42` (88,682,496 bytes). The image is byte-identical to WiFi-6 because the PCI-MSM fix is shipped as the first `/data` late-load module; the image retains the required KSU+KGSL kernel, WiFi-3 DT overlay and provider/audio ramdisk.

Updated PCI host module:

- `wifi-modules/00-pci-msm-drv.ko`, SHA-256 `93b8218b6ea99a772e6462ba34690ed7675a387df6fc291383cd097a4e23449f`.
- Vermagic: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- All 190 imports resolve against the final kernel and shipped runtime module cohort, with zero CRC mismatches. `module_layout` CRC is `0x0222dd63`.

The nine WiFi modules and their ordering remain unchanged from WiFi-6. Full validation covers 135 active and late-load modules: zero unresolved imports, CRC mismatches, ambiguous resolutions, export collisions or duplicate internal names.

No device was accessed. No adb/fastboot command, push, partition write, service change or git commit was performed.

## WiFi-6 runtime failure and offline diagnosis

The coordinator's WiFi-6 capture ([findings](/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-6-runtime-20261205/FINDINGS.md)) reports that the module loaded but neither `1c00000.qcom,pcie` nor `1c10000.qcom,pcie` bound, and `/sys/bus/pci/devices` stayed empty. The current boot had no `msm_pcie_probe` log lines. Thus WiFi-6 did not reach the clock fallback; the prior boot's `11 != -22` message is from WiFi-5 and is not evidence that the new fallback ran.

Offline source and package checks found:

- No PCI-MSM host driver exists in the candidate's ramdisk module set.
- The working kernel's built-in `pcie-qcom` driver matches `qcom,pcie-sm8250`, not the DT's `qcom,pci-msm`.
- The vendor PCI-MSM source has the correct OF match and `pci-msm` platform driver name. The previous module did not export an OF modalias for this table and did not add platform ID aliases for the two already-created root-device names.
- The previous module exit unregistered its platform driver, but omitted `pci_unregister_driver()` and `unregister_rpmsg_driver()`. This matches the reported `rmmod` followed by reinsert `EBUSY` failure mode and could leave stale driver registrations.

WiFi-7 adds `MODULE_DEVICE_TABLE` aliases for the OF and platform ID tables, explicit platform IDs for both exact root names, and a targeted `device_attach()` retry after successful platform-driver registration when either root is not yet bound. Module exit and init-error paths now unregister the platform, PCI and RPMSG drivers and destroy the workqueue in a balanced order. This is the offline repair candidate; runtime binding and probe success remain unverified.

## Clock fallback retained

The WiFi-6 clock fix remains in the rebuilt module:

- If `clock-frequency` is absent, read `max-clock-frequency-hz` and require its number of entries to equal the clock count.
- If `clock-suppressible` is absent, use the zero-initialized array, treating every clock as not suppressible.
- If either property exists, retain its original count/read validation.

The supplied live-DT inventory says both roots have 11 clock names and 11 `max-clock-frequency-hz` entries, but neither fallback has run yet. The coordinator must see both roots enter `msm_pcie_probe`, log the fallback selection, and continue past clock setup before treating this part as verified.

## Required KSU and KGSL components

- KernelSU: original upstream `tiann/KernelSU` v3.2.2, commit `45910a5dff1ecf275d7f1f3d5bf774af073d915b`, `CONFIG_KSU=y`; Image SHA-256 `6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5`. KSU user-space records are preserved from the verified base. The upstream base previously returned `uid=0 context=u:r:ksu:s0`; recheck on WiFi-7.
- KGSL: `lib/modules/5.15/msm_kgsl.ko` SHA-256 `a688a05500fd431da5f3591917ac2cdc2e6fcbb6166a3d37f716e1afc476bf1b`. All 475 imports resolve with zero CRC mismatches against the final kernel and active shipped cohort.
- Final kernel `Module.symvers` SHA-256: `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`; paired `vmlinux.symvers` SHA-256: `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`.

The `qcom,wlan` property remains on `/soc/qcom,cnss-qca6390@b0000000`; the stock DTBO merge preserves it. The vendor firmware partition is unchanged.

## Firmware status

`m3.bin` is reported present at `/vendor/firmware_mnt/image/qca6390/m3.bin` (266,684 bytes). `aux_ucode.elf` is reported absent from `/vendor/firmware_mnt/image/qca6390` and `/vendor/firmware`. Firmware may fail after PCIe enumeration until `aux_ucode.elf` is sourced. Confirm `amss20.bin`, selected BDF and auxiliary firmware results in the same boot.

## Coordinator boot command

```sh
fastboot boot /home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-7/boot-stage13-wifi-7.img
```

Temporary boot only; do not flash.

## Same-boot runtime success checklist

Preserve the first kmsg and module return-code capture before retries.

1. Load `00-pci-msm-drv.ko`; require `rc=0`. Confirm `/sys/bus/platform/drivers/pci-msm` and driver symlinks on both `1c00000.qcom,pcie` and `1c10000.qcom,pcie`.
2. Confirm both RCs log `msm_pcie_probe`, select the `max-clock-frequency-hz` fallback, and complete clock setup without the prior count error.
3. Confirm `/sys/bus/pci/devices` contains the QCA endpoint; then require `rc=0` for all nine WiFi modules, including `90-qca_cld3_wlan.ko`, with no PLD registration failure.
4. Confirm firmware requests/results, especially the missing `aux_ucode.elf`; then confirm `wlan0`, scan results, association and DHCP address. Check wireless ADB if configured.
5. Confirm KSU root, KGSL/display and UI readiness, touch and native audio.

WiFi-7 is offline validated only. Root binding, clock fallback, PCI enumeration, QCA load, `wlan0`, scan and DHCP await the coordinator's runtime boot.
