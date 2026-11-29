# USB PHY core controlled pair Arm B runtime report — 2026-11-29

Tag `usbfix-phy-core-arm-b-patched-reviewed-20261129`. Exactly one root-authorized boot was executed; no retry, no Arm A rerun, no manual fastboot/flash/recovery.

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-controlled-pair-20261129/builder/reviewed_run.py arm-b-patched --boot
```

Runner rc `0`. Image `6cc524666d854359427c93290a09586338dfa5f3afbd2ab66a19f0e242cad2cb`. Capture `a010fb41ff03bf3c3835c4e40da38e311eb3a0a3c7358b263d36b9d5ea005353` (4194304 bytes), valid `True`, diagnostic chain `True`. STOP absent after recovery.

## Banner

`Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`

The UTS release, `#4`, and timestamp exactly match the frozen/7216 banner string.

## Fatal events

No oops, panic, kernel `WARNING:`, or `BUG:` diagnostic line was found. Generic nonfatal noise such as `Warning: unable to open an initial console.` is preserved in raw extract but is not a kernel WARN/oops/panic.

## Baseline summary

- TLMM: `173` unique paired reads, missing `[28, 29, 30, 31, 40, 41, 42, 43]`, force-input `0`, mismatch `0`; GPIO173 `kona-pinctrl f000000.pinctrl: FX3TLMM: stage=get_direction_after gpio=173 name=gpio173 ctl_value=0x00000801 actual=in returned=in force_input=0`.
- PDC: `['FX3DIAG: pdc-BOUND']`.
- SPMI peripherals: `10/10`; device total including bus `11`.
- PMIC GPIO/RTC/ADC5/HSPHY/SMB5/USBPD/PDPHY lines are in the JSON; HSPHY `FX3DIAG: HSPHY-WAIT result=BOUND wait_limit_s=12`, SMB5 `FX3DIAG: SMB5-WAIT result=BOUND wait_limit_s=12`, PDPHY `FX3DIAG: PDPHY-WAIT result=BOUND wait_limit_s=12`, IIO `FX3DIAG: PDPHY-IIO-GATE result=PASS code=0 expected_channels=14`.
- Final seven PDPHY IRQ rows are present and complete (`365`–`371`); see JSON/raw extract.

## SSPHY section

### Every `msm-usb-ssphy-qmp` / `88e8000.ssphy:` kernel-driver line in order

- `msm-usb-ssphy-qmp 88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator`
- `msm-usb-ssphy-qmp 88e8000.ssphy: No separate ID extcon device`
- `msm-usb-ssphy-qmp 88e8000.ssphy: extcon device c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 supports no USB charger cables; charger type tracking disabled`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp`

### SSPHY platform/binding lines in order

- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp`

### Extcon/USB-PHY lines in order

- `FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=qcom,usb-ssphy-qmp-dp-combo status=<unavailable> reg_hex=088e800000003000 extcon_hex=0000070b clock_names=aux_clk|pipe_clk|pipe_clk_mux|pipe_clk_ext_src|ref_clk_src|com_aux_clk clocks_hex=00000016000000b900000016000000bc00000016000000bd00000703000000150000000000000016000000bb reset_names=global_phy_reset|phy_reset resets_hex=00000016000000240000001600000026 validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS`
- `msm-usb-ssphy-qmp 88e8000.ssphy: No separate ID extcon device`
- `msm-usb-ssphy-qmp 88e8000.ssphy: extcon device c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 supports no USB charger cables; charger type tracking disabled`
- `FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation; pdphy_iio_gate_preserved=1 eud_dwc3_redriver_generic_phy_iommu_ufs_loads=0 usb_phy_init=0`
- `FX3DIAG: PDPHY-EXTCON name=extcon0 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5 parent_read=OK`
- `FX3DIAG: PDPHY-EXTCON name=extcon1 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 parent_read=OK`

### Other SSPHY gate lines

- `FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=qcom,usb-ssphy-qmp-dp-combo status=<unavailable> reg_hex=088e800000003000 extcon_hex=0000070b clock_names=aux_clk|pipe_clk|pipe_clk_mux|pipe_clk_ext_src|ref_clk_src|com_aux_clk clocks_hex=00000016000000b900000016000000bc00000016000000bd00000703000000150000000000000016000000bb reset_names=global_phy_reset|phy_reset resets_hex=00000016000000240000001600000026 validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS`
- `FX3DIAG: SSPHY-CLOCK-PARSED name=aux_clk provider_kind=1 phandle=22 nargs=1 arg0=185 metadata_only=1`
- `FX3DIAG: SSPHY-CLOCK-PARSED name=pipe_clk provider_kind=1 phandle=22 nargs=1 arg0=188 metadata_only=1`
- `FX3DIAG: SSPHY-CLOCK-PARSED name=pipe_clk_mux provider_kind=1 phandle=22 nargs=1 arg0=189 metadata_only=1`
- `FX3DIAG: SSPHY-CLOCK-PARSED name=pipe_clk_ext_src provider_kind=3 phandle=1795 nargs=0 metadata_only=1`
- `FX3DIAG: SSPHY-CLOCK-PARSED name=ref_clk_src provider_kind=2 phandle=21 nargs=1 arg0=0 metadata_only=1`
- `FX3DIAG: SSPHY-CLOCK-PARSED name=com_aux_clk provider_kind=1 phandle=22 nargs=1 arg0=187 metadata_only=1`
- `FX3DIAG: SSPHY-REGCONTRACT path=/soc/ssphy@88e8000 reg_len=52 reg_code=0 reg_raw_hex=00001c1400001f0800001f1400001c4000001c0000001c440000ffff00000008000000040000001c000000000000001000001c8c init_len=1152 init_pairs=144 init_code=0 init_fnv32=251507904 init_firstdiff=-1 override_present=0 override_len=0 override_code=0 result=PASS`
- `FX3DIAG: SSPHY-INIT-RAW first32=00001010000000010000101c00000031000010200000000100001024000000de last32=00001ddc0000004b00001dec0000001000001f18000000f800001f3800000007 shape=offset_value_pairs_u32be sentinel_free_required=1 mmio_limit=0x3000`
- `FX3DIAG: SSPHY-WAIT result=BOUND wait_limit_s=12`

Measured facts: finit rc `0`; SDP-failure line present `False`; charger-tracking-disabled line present `True`; probe `-22` present `False`; final `FX3DIAG: SSPHY-WAIT result=BOUND wait_limit_s=12`. The platform line after load reports driver path `../../../../bus/platform/drivers/msm-usb-ssphy-qmp` and the wait result is BOUND.

### Deferral and regulator/clock/init lines

Deferred-list evidence:

- `FX3DIAG: deferred-list status=DATA`
- `soc:regulator-dbb1	platform: supplier c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000 not ready`

No SSPHY/88e8000 entry appears in the deferred list. Regulator/clock/PHY-init search lines:

- `msm-usb-ssphy-qmp 88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator`
- `FX3ISO: phase=ssphy-reg-contract-repaired-after-pdphy-irq-observation; pdphy_iio_gate_preserved=1 eud_dwc3_redriver_generic_phy_iommu_ufs_loads=0 usb_phy_init=0`
- `usb30_prim_gdsc: disabling`

No clock-enable, regulator-enable, or PHY-init completion line was found. The only `usb30_prim_gdsc` line is a kexec/shutdown-time disable line, also present in the baseline diagnostic ordering.

## kexec, capture, recovery

- `FX3ISO: kexec_file_load_inputs kernel_fd_open=1 initrd_fd_open=1 cmdline_len_pending=1`
- `FX3ISO: kexec_file_load_before kernel_fd=0 initrd_fd=1 cmdline_bytes=499`
- `FX3ISO: kexec_file_load_rc=0`

Orderly shutdown tail after `kexec_file_load_rc=0` includes `kexec_core: Starting new kernel`, CPU1–CPU7 killed, and `Bye!`; the FunctionFS reader capture was valid. No hang or missing capture occurred. Stock recovery: `4.19.325-perf+` / `#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`, boot_completed `1`.

## reserve5

Changed slots `[0, 7]`, unchanged `[1, 2, 3, 4, 5, 6]`. Slot0 pre/post bootcounts 1512/1520, 527235 bytes changed; slot7 1511/1519, 276373 bytes changed. Post slot0 active end is same-boot writer-bound `[0x491000, 0x492000)`; post slot7 has no uniquely bound block-count sidecar. Slot7 also contains a `call_trace` marker location classified only as unknown-without-final-writer-bound/stale-tail evidence by the analyzer, not as a causal result. See `reserve5-analysis/report.md` for exact rows and caveats.

## Ordered diagnostic comparison vs Arm A

Definition: ordered stripped `FX3DIAG`/`FX3ISO`/`FX3TLMM`/`msm-usb-ssphy-qmp` lines and continuation fragments. Counts: Arm A `556`, Arm B `544`; exactly equal `False`. Full unified diff: `arm-a-vs-arm-b-diagnostic.diff`.

### replace ArmA[467:469] -> ArmB[467:468]

Arm A removed/replaced lines:
- `msm-usb-ssphy-qmp 88e8000.ssphy: register extcon USB SDP failed.`
- `msm-usb-ssphy-qmp: probe of 88e8000.ssphy failed with error -22`

Arm B added/replacement lines:
- `msm-usb-ssphy-qmp 88e8000.ssphy: extcon device c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 supports no USB charger cables; charger type tracking disabled`
### replace ArmA[470:483] -> ArmB[469:471]

Arm A removed/replaced lines:
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`
- `FX3DIAG: SSPHY-WAIT result=NOT-BOUND wait_limit_s=12`

Arm B added/replacement lines:
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp`
- `FX3DIAG: SSPHY-WAIT result=BOUND wait_limit_s=12`
### replace ArmA[487:488] -> ArmB[475:476]

Arm A removed/replaced lines:
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`

Arm B added/replacement lines:
- `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=../../../../bus/platform/drivers/msm-usb-ssphy-qmp`
### replace ArmA[510:511] -> ArmB[498:499]

Arm A removed/replaced lines:
- `FX3DIAG: ADC5-LIVE provider_iio_bound=1 smb5_io_channel_names=mid_voltage|usb_in_current|sbux_res|vph_voltage|chg_temp|usb_temp_adc|usb_supplementary_temp_adc required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp iio_name=c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100 provider_device=/sys/bus/iio/devices/iio:device1 provider_compatible=qcom,spmi-adc5 provider_driver_bound=1 adc_attributes=in_temp_usb_temp_adc_input|in_voltage_board_id_vdata_input|in_temp_conn_therm_input|in_voltage_ref_gnd_input|in_voltage_vref_1p25_input|in_voltage_usb_in_i_uv_input|in_voltage_vph_pwr_input|in_temp_usb_supplementary_temp_adc_input|in_temp_pm8150b_therm1_input|in_voltage_usb_in_v_div_16_input|in_temp_die_temp_input|in_temp_chg_temp_input|in_temp_smb1390_therm_input|in_temp_pm8150b_therm2_input|in_temp_bat_id_input|in_temp_smb1355_therm_input|in_voltage_chg_sbux_input|in_voltage_chg_mid_input`

Arm B added/replacement lines:
- `FX3DIAG: ADC5-LIVE provider_iio_bound=1 smb5_io_channel_names=mid_voltage|usb_in_current|sbux_res|vph_voltage|chg_temp|usb_temp_adc|usb_supplementary_temp_adc required_channels_reference=mid_voltage,usb_in_current,sbux_res,vph_voltage,chg_temp iio_name=c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100 provider_device=/sys/bus/iio/devices/iio:device2 provider_compatible=qcom,spmi-adc5 provider_driver_bound=1 adc_attributes=in_temp_usb_temp_adc_input|in_voltage_board_id_vdata_input|in_temp_conn_therm_input|in_voltage_ref_gnd_input|in_voltage_vref_1p25_input|in_voltage_usb_in_i_uv_input|in_voltage_vph_pwr_input|in_temp_usb_supplementary_temp_adc_input|in_temp_pm8150b_therm1_input|in_voltage_usb_in_v_div_16_input|in_temp_die_temp_input|in_temp_chg_temp_input|in_temp_smb1390_therm_input|in_temp_pm8150b_therm2_input|in_temp_bat_id_input|in_temp_smb1355_therm_input|in_voltage_chg_sbux_input|in_voltage_chg_mid_input`

Interpretation boundary: binding/probe success is evidence for the measured driver binding path only; it is not proof of correct PHY initialization, link, UDC, or data-path operation.
