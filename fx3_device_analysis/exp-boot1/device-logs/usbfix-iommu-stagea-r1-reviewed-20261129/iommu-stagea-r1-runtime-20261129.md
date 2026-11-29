# IOMMU/CMA Stage-A R1 runtime report — 2026-11-29

Tag: `usbfix-iommu-stagea-r1-reviewed-20261129`. Root authorized exactly one reviewed boot; the command was executed once and no retry/second boot/manual fastboot/flash/manual recovery was performed:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/iommu-cma-provider-stage-a-r1-20261129/builder/reviewed_run.py iommu-cma-stagea-r1 --boot
```

Runner return code: **0**. Candidate image SHA-256: `cce40a7a1df7e7d6a50431fa8bc522aab329ce6a12a5ec3e6dd0409f29e516e1`. Capture SHA-256: `a3e3ea785290c828d889708971710edea5d396d37f01120a908d5ecdee11c3b7` (4194304 bytes, raw `ramoops_dbgc_raw`). STOP was absent before execution and is absent after recovery.

## Verdict

| Area | Result | Evidence |
|---|---|---|
| Capture / 5.15 banner | PASS | raw capture valid; banner `Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026` |
| Stage-A pregate | PASS | `cma=PASS tbu=PASS gcc_gdsc=PASS ssphy_keyprops=PASS ssphy_13reg_144pairs=PASS result=PASS` |
| Module loads | PASS as load rc only | `iommu-logger.ko` rc `0`; `qcom_iommu_util.ko` rc `0` |
| `soc:dma_dev` binding | BOUND | `driver_registered=1`, `dma_dev_driver_symlink=BOUND`; this is binding evidence only |
| Stage-A boundary | PASS | `arm_smmu` absent, apps-SMMU unbound, `msm-dwc3` absent, UDC absent (logged before and after module loads) |
| Baseline chain | PASS | diagnostic chain verified; 173 TLMM reads, PDC/SPMI/PMIC GPIO/RTC/ADC5/HSPHY/SMB5/USBPD/PDPHY evidence present |
| SSPHY | packaged, not loaded | `SSPHY-LOAD skipped=1 reason=stagea_iommu_cma_scope` |
| kexec/reader handoff | observed | `kexec_file_load_rc=0`, FunctionFS reader appeared and capture validator passed |
| Stock recovery | PASS | `4.19.325-perf+` `#155`, `boot_completed=1`, final mode normal, runner rc 0 |

**Overall reviewed execution: PASS for the authorized Stage-A evidence experiment.** This means the static-image candidate booted, the pregate passed, both modules loaded with rc 0, `soc:dma_dev` bound to `qcom_dma_iommu`, the expected boundary remained intact, the baseline chain was preserved, and stock recovery completed. **It does not mean translated DMA works, does not establish SMMU readiness, and does not establish UDC readiness.**

## 5.15 banner (verbatim)

- `Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`

## Severe kernel diagnostic lines in the 5.15 capture

Strictly searched for word-boundary `oops`/`panic`, exact `WARNING:`/`BUG:`, `Internal error`, `SError`, and `smmu fault` through `Bye!`: **0 lines**. None

## Every `FX3DIAG: IOMMU-*` line (verbatim)

- `FX3DIAG: IOMMU-STAGEA-BOUNDARY arm_smmu_module=absent-expected arm_smmu_driver=absent-expected apps_smmu_match=1 apps_smmu_driver=<unbound> msm_dwc3_registered=0-expected udc=absent-expected classification=expected_stage_boundary_not_hardware_failure`
- `FX3DIAG: IOMMU-CMA-DT-GATE dma_compatible_exact=required memory_region_scalar=required cma_size_mib=32 alignment_mib=4 reusable=required cma_default=required no_dma_coherent=required no_new_reg_address=required cma_phandle=1796 dma_memory_region=1796 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=anoc_1_tbu@15185000 sid=0 width=36 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=anoc_2_tbu@15189000 sid=1024 width=36 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=mnoc_hf_0_tbu@1518d000 sid=2048 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=mnoc_hf_1_tbu@15191000 sid=3072 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=compute_dsp_1_tbu@15195000 sid=4096 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=compute_dsp_0_tbu@15199000 sid=5120 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=adsp_tbu@1519d000 sid=6144 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=anoc_1_pcie_tbu@151a1000 sid=7168 width=36 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=mnoc_sf_0_tbu@151a5000 sid=8192 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT node=mnoc_sf_1_tbu@151a9000 sid=9216 width=32 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-TBU-DT-SUMMARY expected_tbus=10 pcie_clock_gcc_index=4 width_36bit=anoc1_anoc2_pcie width_32bit=other7 supply_errors=0 result=PASS`
- `FX3DIAG: IOMMU-GDSC-REGULATOR object=regulator.8 name=hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc of_node_read=OK parent_device_read=OK`
- `FX3DIAG: IOMMU-GDSC-GATE addr=1560656 regulator_name=hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc dt_read=required driver_symlink=required regulator_object_count=1 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-GDSC-REGULATOR object=regulator.9 name=hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc of_node_read=OK parent_device_read=OK`
- `FX3DIAG: IOMMU-GDSC-GATE addr=1560664 regulator_name=hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc dt_read=required driver_symlink=required regulator_object_count=1 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-GDSC-REGULATOR object=regulator.10 name=hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc of_node_read=OK parent_device_read=OK`
- `FX3DIAG: IOMMU-GDSC-GATE addr=1560660 regulator_name=hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc dt_read=required driver_symlink=required regulator_object_count=1 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-GDSC-REGULATOR object=regulator.11 name=hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc of_node_read=OK parent_device_read=OK`
- `FX3DIAG: IOMMU-GDSC-GATE addr=1560684 regulator_name=hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc dt_read=required driver_symlink=required regulator_object_count=1 error_mask=0 result=PASS`
- `FX3DIAG: IOMMU-GCC-GDSC-SUMMARY gcc_driver=gcc-sm8250 gdsc_driver=gdsc raw_gdscr_read=0 regulator_enable=0 result=PASS`
- `FX3DIAG: IOMMU-CMA-STAGEA-PREGATE cma=PASS tbu=PASS gcc_gdsc=PASS ssphy_keyprops=PASS ssphy_13reg_144pairs=PASS result=PASS`
- `FX3DIAG: IOMMU-CMA-PROBE driver_registered=1 dma_dev_driver_symlink=BOUND ready_bool_inference=probe_code_plus_driver_symlink_only no_unreviewed_helper=1 wait_limit_s=8 result=BOUND`
- `FX3DIAG: IOMMU-STAGEA-BOUNDARY arm_smmu_module=absent-expected arm_smmu_driver=absent-expected apps_smmu_match=1 apps_smmu_driver=<unbound> msm_dwc3_registered=0-expected udc=absent-expected classification=expected_stage_boundary_not_hardware_failure`

## IOMMU module load records (verbatim fragments)

`iommu-logger.ko` reconstructed load result: `FX3DIAG: load /modules/iommu-logger.ko rc=0`.

- line 1814: `FX3DIAG: load `
- line 1815: `/modules/iommu-logger.ko`
- line 1816: ` rc=`
- line 1817: `0`
- line 1818: ``

`qcom_iommu_util.ko` reconstructed load result: `FX3DIAG: load /modules/qcom_iommu_util.ko rc=0`.

- line 1821: `FX3DIAG: load `
- line 1822: `/modules/qcom_iommu_util.ko`
- line 1823: ` rc=`
- line 1824: `0`
- line 1825: ``

## Non-FX3 kernel/raw-kmsg lines mentioning qcom_dma_iommu, dma_dev, iommu, cma, atomic allocation pools, arm-smmu/arm_smmu, secure_buffer, or hyp_assign (verbatim)

- `Reserved memory: created CMA memory pool at 0x00000000fe000000, size 28 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000fdc00000, size 4 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000f3800000, size 164 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000f2800000, size 16 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000f1400000, size 20 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000eec00000, size 40 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000ee400000, size 8 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000ed400000, size 16 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000ec400000, size 16 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000eb800000, size 12 MiB`
- `Reserved memory: created CMA memory pool at 0x00000000e9800000, size 32 MiB`
- `OF: reserved mem: initialized node linux,cma, compatible id shared-dma-pool`
- `OF: reserved mem: 0x00000000e9800000..0x00000000eb7fffff (32768 KiB) map reusable linux,cma`
- `CHP     0     0 I swapper         : cont_pte_cma_reserve:3080 device does not support cont_pte_huge_page`
- `Memory: 7271004K/8317952K available (18880K kernel code, 2302K rwdata, 18100K rodata, 1472K init, 1654K bss, 682404K reserved, 364544K cma-reserved)`
- `DMA: preallocated 1024 KiB GFP_KERNEL pool for atomic allocations`
- `DMA: preallocated 1024 KiB GFP_KERNEL|GFP_DMA32 pool for atomic allocations`
- `iommu: Default domain type: Translated `
- `iommu: DMA domain TLB invalidation policy: strict mode `
- `/modules/secure_buffer.ko`
- `/modules/iommu-logger.ko`
- `qcom_dma_iommu soc:dma_dev: assigned reserved memory node linux,cma`
- `DMA preallocated 1024 KiB GFP_KERNEL pool for atomic allocations`
- `/modules/qcom_iommu_util.ko`

Literal absences in the 5.15 capture: `hyp_assign` count 0, literal `arm-smmu` count 0, exact phrase `atomic pool` count 0. The three atomic lines above say `pool for atomic allocations`; the third has the exact captured spelling `DMA preallocated` without a colon.

## `/sys` deferred-list output (verbatim)

- `FX3DIAG: deferred-list status=DATA`
- `soc:regulator-dbb1	platform: supplier c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000 not ready`

## Baseline evidence

- TLMM: 173 unique paired real-direction reads; `force_input=1` count 0; actual/returned mismatch count 0; missing GPIOs from 0–180: `[28, 29, 30, 31, 40, 41, 42, 43]` (reserved windows 28–31 and 40–43). GPIO173 line: `kona-pinctrl f000000.pinctrl: FX3TLMM: stage=get_direction_after gpio=173 name=gpio173 ctl_value=0x00000801 actual=in returned=in force_input=0`. `kona-pinctrl f000000.pinctrl: FX3TLMM: stage=gpiochip_add_return rc=0 has_valid_mask=1 gpio180_valid=1`.
- PDC: `qcom-pdc.ko` finit rc `0`; lines: ['FX3DIAG: pdc-BOUND', 'FX3ISO: pdc_after bound=1']
- SPMI: total including bus 11; bound 10; peripheral devices 10/10 BOUND; `spmi-0` remains not-bound as expected.
- PMIC GPIO core lines:
- `FX3DIAG: PMIC-GPIO-LIVE name=pm8150@0 compatible=qcom,spmi-gpio reg_hex=0000c00000000a00 driver=bound modalias=of:NpinctrlT(null)Cqcom,spmi-gpio`
- `FX3DIAG: PMIC-GPIO-LIVE name=pm8150b@2 compatible=qcom,spmi-gpio reg_hex=0000c00000000c00 driver=bound modalias=of:NpinctrlT(null)Cqcom,spmi-gpio`
- `FX3DIAG: PMIC-GPIO-LIVE name=pm8150l@4 compatible=qcom,spmi-gpio reg_hex=0000c00000000c00 driver=bound modalias=of:NpinctrlT(null)Cqcom,spmi-gpio`
- `FX3DIAG: PMIC-GPIO-LIVE name=pm8009@a compatible=qcom,spmi-gpio reg_hex=0000c00000000400 driver=unbound modalias=of:NpinctrlT(null)Cqcom,spmi-gpio`
- RTC: `FX3DIAG: RTC-LIVE rtc0_present=1 name=rtc-pm8xxx c440000.qcom,spmi:qcom,pm8150@0:qcom,pm8150_rtc compatible=qcom,pm8941-rtc driver_bound=1 modalias=of:Nqcom,pm8150_rtcT(null)Cqcom,pm8941-rtc wakeup=enabled alarmtimer_driver_bound=1 alarmtimer_selected_device=/sys/bus/platform/devices/alarmtimer.0.auto`
- ADC5 live: `FX3DIAG: ADC5-LIVE provider_iio_bound=1 smb5_io_channel_names=mid_voltage|usb_in_current|sbux_res|vph_voltage|chg_temp|usb_temp_adc|usb_supplementary_temp_adc required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp iio_name=c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100 provider_device=/sys/bus/iio/devices/iio:device1 provider_compatible=qcom,spmi-adc5 provider_driver_bound=1 adc_attributes=in_temp_usb_temp_adc_input|in_voltage_board_id_vdata_input|in_temp_conn_therm_input|in_voltage_ref_gnd_input|in_voltage_vref_1p25_input|in_voltage_usb_in_i_uv_input|in_voltage_vph_pwr_input|in_temp_usb_supplementary_temp_adc_input|in_temp_pm8150b_therm1_input|in_voltage_usb_in_v_div_16_input|in_temp_die_temp_input|in_temp_chg_temp_input|in_temp_smb1390_therm_input|in_temp_pm8150b_therm2_input|in_temp_bat_id_input|in_temp_smb1355_therm_input|in_voltage_chg_sbux_input|in_voltage_chg_mid_input`
- HSPHY: `FX3DIAG: HSPHY-WAIT result=BOUND wait_limit_s=12`; DPDM: `FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=regulator.78 name=hsphy@88e3000 name_read=OK of_node=../../../../../../firmware/devicetree/base/soc/hsphy@88e3000 of_node_read=OK parent_device=../../../88e3000.hsphy parent_read=OK parent_driver_bound=1`
- SMB5: `FX3DIAG: SMB5-WAIT result=BOUND wait_limit_s=12`; `FX3DIAG: SMB5 BOUND`
- USBPD lines:
- `FX3DIAG: USBPD-CLASS-CORE result=REGISTERED wait_limit_s=4`
- `FX3DIAG: USBPD-CORE module_loaded=1 class_registered=`
- `FX3DIAG: USBPD-CLASS-DEVICE name=usbpd0 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 parent_read=OK`
- PDPHY wait/binding: `FX3DIAG: PDPHY-WAIT result=BOUND wait_limit_s=12`; `FX3DIAG: PDPHY-DEVICE-LIVE device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 compatible=qcom,qpnp-pdphy modalias=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy uevent=DRIVER=qpnp-pdphy OF_NAME=qcom,usb-pdphy OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700 OF_COMPATIBLE_0=qcom,qpnp-pdphy OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy driver_bound=1 driver_registered=1`
- IIO: `FX3DIAG: SMB5-IIO-PROVIDER-LIVE phandle_hex=000007ad cells_hex=00000001`; `FX3DIAG: PDPHY-IIO-GATE result=PASS code=0 expected_channels=14`; channel line count 14.

## Final PDPHY IRQ rows

| IRQ | action | controller | hwirq | CPU counts | handler count |
|---:|---|---|---:|---|---:|
| 365 | `sig-tx` | `pmic_arb` | 560988197 | `1,0,0,0,0,0,0,0` | 1 |
| 366 | `sig-rx` | `pmic_arb` | 561053733 | `0,0,0,0,0,0,0,0` | 1 |
| 367 | `msg-tx` | `pmic_arb` | 561119269 | `3,0,0,0,0,0,0,0` | 1 |
| 368 | `msg-rx` | `pmic_arb` | 561184805 | `5,0,0,0,0,0,0,0` | 1 |
| 369 | `msg-tx-failed` | `pmic_arb` | 561250341 | `0,0,0,0,0,0,0,0` | 1 |
| 370 | `msg-tx-discarded` | `pmic_arb` | 561315877 | `0,0,0,0,0,0,0,0` | 1 |
| 371 | `msg-rx-discarded` | `pmic_arb` | 561381413 | `0,0,0,0,0,0,0,0` | 1 |

Interpretation line: `FX3DIAG: PDPHY-IRQ-INTERPRETATION bind_is_not_irq_success; require seven exact action tokens and no Unable_to_get/request errors`

## SSPHY skip line (verbatim)

- `FX3DIAG: SSPHY-LOAD skipped=1 reason=stagea_iommu_cma_scope`

## kexec and shutdown tail through `Bye!` (verbatim)

- line 2528: `FX3ISO: kexec_file_load_inputs kernel_fd_open=1 initrd_fd_open=1 cmdline_len_pending=1`
- line 2529: `FX3ISO: kexec_file_load_before kernel_fd=0 initrd_fd=1 cmdline_bytes=499`
- line 2530: `FX3ISO: kexec_file_load_rc=0`
- line 2531: `kexec_core: Starting new kernel`
- line 2532: `psci: CPU1 killed (polled 0 ms)`
- line 2533: `psci: CPU2 killed (polled 0 ms)`
- line 2534: `psci: CPU3 killed (polled 0 ms)`
- line 2535: `psci: CPU4 killed (polled 0 ms)`
- line 2536: `psci: CPU5 killed (polled 4 ms)`
- line 2537: `psci: CPU6 killed (polled 0 ms)`
- line 2538: `psci: CPU7 killed (polled 0 ms)`
- line 2539: `Bye!`

FunctionFS reader mode was detected by the runner, one PyUSB attempt returned 4194304 bytes, validator rc 0, and the capture was accepted. Reader capture validity: `capture_valid=True`, `diagnostic_chain_verified=True`. Post identity: kernel `4.19.325-perf+` / version `#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`, boot_completed `1`, model/device/SoC `PEDM00/OP4E5D/kona`, build `C.3601857-f47121-f4775e`, battery 100, serial `7f95dee9`. Final mode: `normal`. Runner rc `0`.

## reserve5 analysis

Changed slots: `[1, 2]`; byte-identical slots: `[0, 3, 4, 5, 6, 7]`. Slot bootcounts changed from pre 1513/1514 in slots 1/2 to post 1521/1522; slot 1 changed by 284956 bytes first at `0x603c48`, slot 2 by 470728 bytes first at `0x8037d8`. Post slot 2 (bootcount 1522) has the same-boot `/proc/boot_dmesg` writer bound `[0x801000, 0x88f000)` with completed-full-blocks end `0x88e000`; post slot 1 (bootcount 1521) has no uniquely bound writer end. See `reserve5-analysis/report.md` and `.json` for exact geometry and caveats. No 5.15 writeback is inferred beyond the parsed evidence.

Post-reserve5 SPMI apid31 counts: `cleanup_irq apid=31` count **8**; `spurious spmi irq` count **2**. Per-slot counts: slot 0 cleanup=0 spurious=0, slot 1 cleanup=2 spurious=1, slot 2 cleanup=0 spurious=0, slot 3 cleanup=2 spurious=0, slot 4 cleanup=0 spurious=0, slot 5 cleanup=2 spurious=0, slot 6 cleanup=0 spurious=0, slot 7 cleanup=2 spurious=1.

`cleanup_irq apid=31` lines:
- offset `0x60941b` slot `1`: `<3>[    0.344760]  (0)[8:kworker/u24:0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=5`
- offset `0x62e0d3` slot `1`: `<3>[    1.420751]  (0)[0:swapper/0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=4`
- offset `0xa0c260` slot `3`: `<3>[    0.469069]  (0)[0:swapper/0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=5`
- offset `0xa2cd58` slot `3`: `<3>[    1.438461]  (0)[0:swapper/0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=4`
- offset `0xe0c1aa` slot `5`: `<3>[    0.429812]  (0)[0:swapper/0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=5`
- offset `0xe2cca0` slot `5`: `<3>[    1.395085]  (0)[0:swapper/0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=4`
- offset `0x120946d` slot `7`: `<3>[    0.345458]  (0)[8:kworker/u24:0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=5`
- offset `0x122e0f5` slot `7`: `<3>[    1.445190]  (0)[0:swapper/0]spmi spmi-0: cleanup_irq apid=31 sid=0x2 per=0x11 irq=4`

`spurious spmi irq` lines:
- offset `0x606c56` slot `1`: `<4>[    0.260643]  (0)[8:kworker/u24:0]spurious spmi irq received for apid=31`
- offset `0x1206c55` slot `7`: `<4>[    0.260203]  (0)[8:kworker/u24:0]spurious spmi irq received for apid=31`

## Nonfatal noise and unexpected events

No oops, panic, kernel `WARNING:`, `BUG:`, internal error, SError, SMMU fault, or missing capture was found in the outer 5.15 extracted runtime text. Nonfatal baseline noise preserved in the JSON/raw extract includes unsigned module verification, `Warning: unable to open an initial console`, rpmh probe error -22, auxiliary pm8009 GPIO transaction/probe error -5, SMB5 battery/channel `rc=-19` lines, and the recurring mdss GDSC shutdown disable `-EIO` lines. In the post reserve5, one `spurious spmi irq` line is in changed slot 1 (bootcount 1521 reader record) and one remains in stale unchanged slot 7; eight `cleanup_irq apid=31` lines are distributed across slots 1/3/5/7. This matches the already-known pre-existing pm8150b DCDC latch/irq hygiene issue; it is not evidence of a 5.15 IOMMU fault.
