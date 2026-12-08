# Boot-28 GENI and effective device tree gate

## Packaged and active providers

- **SOURCE_VERIFIED** — Cold-read boot-integrated-28-enforcing.img SHA-256 802db247a7b23a16d6d40e386b0aad2a139d076d7ba402e0514ef45619b3857d. Its kernel payload is 6f1c834c48037d43175b3632437ddc2bf80ec042d2c0438ba2fa2c5cad2247f5 and embeds CONFIG_I2C_QCOM_GENI=y (config b845bd3f76719b789027cbc75c4044914adc1ed0c684841c66c52982823f6d01). Both dist-kernel.config and e5d9-v8-kernel-out/.config line 2889 have GENI unset. The matching build input is E/review-ksu-20261205/build-v3.2.2/out-ksu. Its Image and .config compare equal, while its Module.symvers SHA-256 is 88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3, distinct from e5d9-v8's b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f. Use the exact output for Phase 4.1. The shared vermagic string alone does not identify the build. [Readback and command outputs](evidence/boot28-geni.json)
- **SOURCE_VERIFIED** — Ramdisk contains an inactive i2c-qcom-geni.ko. Direct CPIO inspection finds it absent from both modules.load and modules.dep. The ELF bytes match the archived E/review-hans-20261205/build/cohort copy, SHA-256 572b4019195a6355a3a2ddd9f5d8e2df9778b06e157a6cdc0346f4e7de7c67e0. Vermagic is 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64. Module scmversion is gba63b6b70c31-dirty. Its DWARF points to E/review-input-20261204/work/i2c-geni/i2c-qcom-geni.c. The historical work directory is unavailable. **UNVERIFIED** full source bytes/build flags of that archived external object. The later followup-r1 object is a different hash, f9bb43e2… (E/review-input-20261204/followup-r1/logs/pack-verify.log:90). Keep the dormant object out of the provider plan. [ELF and CPIO readback](evidence/boot28-geni.json)
- **SOURCE_VERIFIED** — The kernel build source for the built-in driver is the KSU build's private e5-src copy, drivers/i2c/busses/i2c-qcom-geni.c. Its bytes match T's same path. The driver resolves the wrapper (533–572), acquires the serial-engine clock (581–585), obtains the IRQ (619–639), enables runtime PM (691–700) and manages clocks/IRQ on runtime transitions (726–759). Transfer code includes controller-local DMA and FIFO (392–448). Presence of these paths cannot prove which one a targeted transaction used. [Exact source provenance](/home/bruce/kernel_build/fx3_device_analysis/review-ksu-20261205/impl/REPORT.md:27)

## DTB + stock DTBO entry 0 reconstruction

**SOURCE_VERIFIED** — Both controllers are disabled and the charging clients are absent in the packaged **base** DTB (381a36484e2ae5d435de75f08efc0cf8aaf83c04d9b52c235139ae90efd5e17e). Applying the hash-pinned stock overlay entry 0 produces effective DTB 1075c7d9934664cdb0b391bd504752a3797247ffc26a1591439d34b24a94312a. It enables both controllers and instantiates the same charging clients as the archived #155 effective DT. Resource differences below are expected for the 5.15 port. [Parsed phandles and original cells](evidence/boot28-geni.json)

| Bus | Reconstructed device layout | Resource comparison |
| --- | --- | --- |
| 888000, QUP SE16 | RK826 0x0a, BQ27541-compatible BQ28Z610 0x55, DA9313 0x68 | Wrapper at 8c0000, existing SE16 pinctrl and GIC DT cells 0/0x248/4. #155 clock IDs 124/136/137 translate to 123/135/136 in target GCC. GPI TX/RX route at 800000 exists on stock and is absent on target. |
| 994000, QUP SE5 | MP2650 0x5c, generic pump 0x19 disabled | Wrapper at 9c0000, existing SE5 pinctrl and GIC DT cells 0/0x25e/4. #155 clock IDs 98/132/133 translate to 97/131/132. GPI TX/RX route at 900000 exists on stock and is absent on target. |

Clock-name evidence is maintained 4.19 include/dt-bindings/clock/qcom,gcc-kona.h:110,136–149 and exact 5.15 include/dt-bindings/clock/qcom,gcc-sm8250.h:107,133–146. The absence of GPI properties describes removal of those suppliers. It does not show that a runtime transfer completed or that the driver used only FIFO.

**DEVICE_VERIFIED** — The boot-28 readback capture ties the image hash to an Enforcing boot. Boot-19 uses byte-identical kernel Image and its archive shows 994000 bound to geni_i2c. Boot-18 archive shows a real BMS supply under 888000.i2c/3-0055. A later fastchg report identifies its baseline as boot-28 and the later raw log contains IC probes on both buses after I²C drivers were activated. That log carries no separate boot-image hash or boot ID and is not the clean boot-28 readiness capture. [Boot-28 identity](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot28/live-boot28-verify.txt:1) · [Boot-19 binding](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot19/live-verify-boot19b.txt:68) · [Boot-18 BMS](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/chg/live-chg-recon.txt:6) · [Later probe log](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/fastchg-fix/live-fastchg-test.txt:1)

**UNVERIFIED — IC activation gate stays closed.** Require an approved read-only same-boot capture with boot/vendor/DTBO identity, both controller driver symlinks and adapter aliases, exact live child OF paths/client drivers, the active transfer mode and clock/pinctrl/IRQ verification (including IRQ progress during already-authorized telemetry), runtime PM transitions and recent provider/deferred/error logs. Compare live DT to the reconstruction. Confirm one GENI provider for each address and no conflicting late-load copy. Keep all device actions outside Phase 4.1.

## Result — executed same-boot capture, run 20261208T1120Z

**DEVICE_VERIFIED** — The gate was executed read-only on the live device
(serial `7f95dee9`, PEDM00, `aonly`, Enforcing, boot ID
`3238efde-3f2f-4ad1-9b94-38e40b3e8e54`), both arms on the same boot:
`i2c-3` on 888000 and `i2c-6` on 994000 are registered by `geni_i2c`, the live
OF children are instantiated (3-000a, 3-0055, 3-0068, 6-005c), `3-0055` is
bound to `fx3-bq28z610-bms`, the other three have no driver and are absent from
the root-visible deferred list, 888000 IRQ 116 advanced 257,564 → 263,054
during passive sampling, and 994000 stayed idle with no bound client.
`i2c-qcom-geni` is built in, so these live in the kernel payload.

**SOURCE_VERIFIED** — The running image is boot-45: the boot partition prefix
matches `boot-integrated-45-res-guard-refresh.img` byte-for-byte (unique match
among 71 candidate images) and its 42,023,424-byte kernel payload is
`6f1c834c…`, identical to boot-28. The dtbo partition hashes to
`6bee2bd7…`, equal to the pinned reconstruction. Only the ramdisk differs.
The collector's pinned-boot-28 attestation therefore stays open, and
`vendor.img` identity was not measured.

**UNVERIFIED — still open after this run.** GENI transfer mode on both buses;
kernel boot-start ordering (4 MB dmesg ring already rotated); the bind reason
for 000a/0068/005c beyond "no driver present"; 994000 runtime activity;
vendor identity; and any load record tying the partition bytes to a flash
command. The 0x55 single-owner conflict with `fx3-bq28z610-bms` is now a named
Phase 4.2 blocker rather than an unknown.

[Run report](../fx3_device_analysis/geni-sameboot-capture-20261208/runs/20261208T1120Z/REPORT-RUN.md) · [Attribution](../fx3_device_analysis/geni-sameboot-capture-20261208/runs/20261208T1120Z/ATTRIBUTION.md) · [Review JSON](../fx3_device_analysis/geni-sameboot-capture-20261208/runs/20261208T1120Z/review.json)
