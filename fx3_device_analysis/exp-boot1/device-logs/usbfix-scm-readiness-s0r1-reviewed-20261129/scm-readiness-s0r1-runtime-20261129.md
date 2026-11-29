# SCM readiness S0 r1 runtime report — 2026-11-29

Tag: `usbfix-scm-readiness-s0r1-reviewed-20261129`. Root authorized exactly one reviewed boot; the command was executed once and no retry/second boot/manual recovery was performed:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/scm-readiness-candidate-r1-20261129/builder/reviewed_run.py scm-readiness-s0r1 --boot
```

Runner return code: **0**. Candidate image SHA-256: `960802ec7f8dae67bac0deef09b93cf2f58e01bf84437d751b710baae6a6eb16`. Capture SHA-256: `b483c8597d5ad3c18985808abc5b1a744979e0da1a262d46ac0aed4a71b78a93` (4194304 bytes, raw `ramoops_dbgc_raw`). STOP was absent before execution and is absent after recovery.

## Verdict

| Area | Result | Evidence |
|---|---|---|
| Capture / 5.15 banner | PASS | raw capture valid; banner `Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026` |
| SCM DT gate | PASS | exact compatible-only `/firmware/qcom_scm`, no IRQ/clock/reg/dload properties |
| SCM module parameters | PASS | `download_mode=<absent:perm0>` accepted with explicit inference basis; both diagnostic booleans `Y` |
| SCM postload binding | PASS | exactly one platform device, bound to `qcom_scm`, driver directory present |
| Baseline chain | PASS | diagnostic chain verified; 173 TLMM reads, PDC/SPMI/PMIC GPIO/RTC/ADC5/HSPHY/SMB5/USBPD/PDPHY evidence present |
| SSPHY | packaged, not loaded | `SSPHY-LOAD skipped=1 reason=scm_s0_provider_only_excluded packaged_not_loaded=1` |
| kexec/reader handoff | observed | `kexec_file_load_rc=0`, FunctionFS reader appeared and capture validator passed |
| Stock recovery | PASS | `4.19.325-perf+` `#155`, `boot_completed=1`, final mode normal, runner rc 0 |

**Overall reviewed execution: PASS for the authorized S0 evidence experiment.** This means the exact-generic SCM provider probe/binding gate passed and the reader handoff/capture occurred. It is not SMC/PMIC health proof, does not solve or exclude WAITQ/EL3 hangs, and does not imply USB PHY/controller functionality.

## FX3SCM lines (verbatim)

- `FX3SCM: SCM-DT-GATE result=PASS code=0 of_path=/firmware/qcom_scm exact_generic=1 status=absent-or-okay irq_props=0 clock_props=0 reg_props=0 dload_props=0 firmware_any_scm=1 exact_generic_scm=1 v1_1_nodes=0 tee_bridge_nodes=0 no_v1_1_irq_dload_clocks=1`
- `FX3SCM: SCM-MODULE-LOAD result=RET path=/modules/qcom-scm.ko params=download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1 rc=0 rc0_not_probe_proof=1`
- `FX3SCM: SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y download_mode_false_basis=probe_rejects_skip_query_with_download_mode accepted_bool_encoding=Y/N/1/0/true/false`
- `FX3SCM: SCM-POSTLOAD-GATE result=PASS wait_limit_s=12 platform_match=1 device=firmware:qcom_scm driver=../../../bus/platform/drivers/qcom_scm bound=1 params_ok=1 unique_of_binding_required=1`
- `FX3SCM: SCM-LIVE phase=postload of_path=/firmware/qcom_scm compatible=qcom,scm status=<unavailable> irq_props=0 platform_match=1 device=firmware:qcom_scm driver=../../../bus/platform/drivers/qcom_scm bound=1 driver_registered=1 convention=unknown convention_source=no_sysfs_visible_value no_private_struct_offsets=1 no_extra_smc=1`
- `FX3SCM: SCM-PLATFORM-UEVENT DRIVER=qcom_scm OF_NAME=qcom_scm OF_FULLNAME=/firmware/qcom_scm OF_COMPATIBLE_0=qcom,scm OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom_scmT(null)Cqcom,scm`
- `FX3SCM: SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y download_mode_false_basis=probe_rejects_skip_query_with_download_mode accepted_bool_encoding=Y/N/1/0/true/false`
- `FX3SCM: phase=capture_and_handoff reader_handoff_not_smc_health_proof=1`
- `FX3SCM: SCM-LIVE phase=final_diag of_path=/firmware/qcom_scm compatible=qcom,scm status=<unavailable> irq_props=0 platform_match=1 device=firmware:qcom_scm driver=../../../bus/platform/drivers/qcom_scm bound=1 driver_registered=1 convention=unknown convention_source=no_sysfs_visible_value no_private_struct_offsets=1 no_extra_smc=1`
- `FX3SCM: SCM-PLATFORM-UEVENT DRIVER=qcom_scm OF_NAME=qcom_scm OF_FULLNAME=/firmware/qcom_scm OF_COMPATIBLE_0=qcom,scm OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom_scmT(null)Cqcom,scm`
- `FX3SCM: SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y download_mode_false_basis=probe_rejects_skip_query_with_download_mode accepted_bool_encoding=Y/N/1/0/true/false`
- `FX3SCM: SCM-LIVE phase=pre_kexec of_path=/firmware/qcom_scm compatible=qcom,scm status=<unavailable> irq_props=0 platform_match=1 device=firmware:qcom_scm driver=../../../bus/platform/drivers/qcom_scm bound=1 driver_registered=1 convention=unknown convention_source=no_sysfs_visible_value no_private_struct_offsets=1 no_extra_smc=1`
- `FX3SCM: SCM-PLATFORM-UEVENT DRIVER=qcom_scm OF_NAME=qcom_scm OF_FULLNAME=/firmware/qcom_scm OF_COMPATIBLE_0=qcom,scm OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom_scmT(null)Cqcom,scm`
- `FX3SCM: SCM-MODULE-PARAMS result=PASS download_mode=<absent:perm0> diag_skip_dload_query=Y diag_skip_kexec_poweroff_actions=Y download_mode_false_basis=probe_rejects_skip_query_with_download_mode accepted_bool_encoding=Y/N/1/0/true/false`

## qcom-scm/SCM kernel lines (verbatim)

- `qcom-scm: __get_convention: qcom_scm: convention: smc arm 64`
- `qcom_scm firmware:qcom_scm: diagnostic: skipping SDI and SPMI halt for kexec shutdown`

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
- ADC5 live: `FX3DIAG: ADC5-LIVE provider_iio_bound=1 smb5_io_channel_names=mid_voltage|usb_in_current|sbux_res|vph_voltage|chg_temp|usb_temp_adc|usb_supplementary_temp_adc required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp iio_name=c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100 provider_device=/sys/bus/iio/devices/iio:device2 provider_compatible=qcom,spmi-adc5 provider_driver_bound=1 adc_attributes=in_temp_usb_temp_adc_input|in_voltage_board_id_vdata_input|in_temp_conn_therm_input|in_voltage_ref_gnd_input|in_voltage_vref_1p25_input|in_voltage_usb_in_i_uv_input|in_voltage_vph_pwr_input|in_temp_usb_supplementary_temp_adc_input|in_temp_pm8150b_therm1_input|in_voltage_usb_in_v_div_16_input|in_temp_die_temp_input|in_temp_chg_temp_input|in_temp_smb1390_therm_input|in_temp_pm8150b_therm2_input|in_temp_bat_id_input|in_temp_smb1355_therm_input|in_voltage_chg_sbux_input|in_voltage_chg_mid_input`
- HSPHY: `FX3DIAG: HSPHY-WAIT result=BOUND wait_limit_s=12`; DPDM: `FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=regulator.78 name=hsphy@88e3000 name_read=OK of_node=../../../../../../firmware/devicetree/base/soc/hsphy@88e3000 of_node_read=OK parent_device=../../../88e3000.hsphy parent_read=OK parent_driver_bound=1`
- SMB5: `FX3DIAG: SMB5-WAIT result=BOUND wait_limit_s=12`; `FX3DIAG: SMB5 BOUND`
- USBPD lines:
- `FX3DIAG: USBPD-CLASS-CORE result=REGISTERED wait_limit_s=4`
- `FX3DIAG: USBPD-CORE module_loaded=1 class_registered=`
- `FX3DIAG: USBPD-CLASS-DEVICE name=usbpd0 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 parent_read=OK`
- PDPHY wait/binding: `FX3DIAG: PDPHY-WAIT result=BOUND wait_limit_s=12`; `FX3DIAG: PDPHY-DEVICE-LIVE device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 compatible=qcom,qpnp-pdphy modalias=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy uevent=DRIVER=qpnp-pdphy OF_NAME=qcom,usb-pdphy OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700 OF_COMPATIBLE_0=qcom,qpnp-pdphy OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy driver_bound=1 driver_registered=1`
- IIO: `FX3DIAG: SMB5-IIO-PROVIDER-LIVE phandle_hex=000007ac cells_hex=00000001`; `FX3DIAG: PDPHY-IIO-GATE result=PASS code=0 expected_channels=14`.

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

## kexec, handoff and recovery

kexec lines:
- `FX3ISO: kexec_file_load_inputs kernel_fd_open=1 initrd_fd_open=1 cmdline_len_pending=1`
- `FX3ISO: kexec_file_load_before kernel_fd=0 initrd_fd=1 cmdline_bytes=499`
- `FX3ISO: kexec_file_load_rc=0`

Capture/handoff line: `FX3SCM: phase=capture_and_handoff reader_handoff_not_smc_health_proof=1`. FunctionFS reader mode was detected by the runner, one PyUSB attempt returned 4194304 bytes, validator rc 0, and the capture was accepted. Post identity: kernel `4.19.325-perf+` / version `#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`, boot_completed `1`, model/device/SoC `PEDM00/OP4E5D/kona`, battery 100. Final mode: `normal`.

## reserve5 analysis

Changed slots: `[3, 4]`; byte-identical slots: `[0, 1, 2, 5, 6, 7]`. Slot bootcounts changed from pre 1507/1508 in slots 3/4 to post 1515/1516; slot 4 has the same-boot `/proc/boot_dmesg` writer bound `[0xc95000, 0xc96000)`. See `reserve5-analysis/report.md` and `.json` for exact geometry and caveats. No 5.15 writeback is inferred beyond the parsed evidence.

## Nonfatal noise and unexpected events

No oops, panic, WARN, BUG, hang, or missing capture was found in the extracted runtime text. Nonfatal baseline noise present: rpmh probe error -22, auxiliary pm8009 GPIO probe error -5, SMB5 battery/channel `rc=-19` lines, and `Warning: unable to open an initial console`; these are preserved in the JSON/raw extract and are not attributed to SCM. The diagnostic skip line `qcom_scm firmware:qcom_scm: diagnostic: skipping SDI and SPMI halt for kexec shutdown` is present immediately before the capture stream ends.
