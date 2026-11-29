# SS PHY clock-contract runtime result — 2026-11-29

Tag: `usbfix-ssphy-clock-contract-repair-reviewed-20261129`  
Device-log directory: `/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-ssphy-clock-contract-repair-reviewed-20261129`

## Verdict

The single authorized temporary boot completed and preserved the reviewed baseline, but the SS PHY acceptance target was **not met**: the runtime DT gate passed, `phy-msm-ssusb-qmp.ko` returned 0 from `finit_module`, the driver attempted to probe the unique `/soc/ssphy@88e8000` platform device, and probe then failed with `-22` after `invalid reg offset count`. The device remained unbound in all later observations.

This is therefore a successful diagnostic runtime experiment, not a successful SS PHY provider bind. It is not evidence of PHY initialization, link training, UDC registration, USB data transfer, or a DWC3 consumer.

| item | result |
|---|---|
| 4 MiB DBGC capture with 5.15 banner | PASS |
| 173-entry TLMM baseline exact / no force / no skip / actual=returned | PASS |
| baseline PDC/SPMI/PMIC-GPIO/RTC/ADC/HS-DPDM/SMB5 chain | PASS |
| 14-channel PDPHY IIO gate and provider phandle 1964 | PASS |
| seven PDPHY IRQ action rows and no lookup/request errors | PASS |
| SSPHY live runtime DT gate | PASS |
| `phy-msm-ssusb-qmp.ko` module load return 0 | PASS |
| actual `msm-usb-ssphy-qmp` bind | FAIL |
| stock `4.19.325-perf+ #155`, `boot_completed=1` restored | PASS |
| STOP absent after run | PASS |

## Execution boundary

Exactly one wrapper invocation was performed:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/builder/reviewed_run.py ssphy-clock-repair --boot
```

The wrapper's recorded runner command was:

```text
timeout 330s bash /home/bruce/kernel_build/fx3_device_analysis/exp-boot1/run-safe-ffs-test.sh /home/bruce/kernel_build/fx3_device_analysis/ssphy-clock-contract-repair-20261129/candidate/usb-cascade-repair.img usbfix-ssphy-clock-contract-repair-reviewed-20261129 300
```

The pinned image SHA-256 matched authorization:

`3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49`

Prechecks before boot found no `STOP_ALL_TESTS`, no existing tag directory/execution evidence, exactly one ADB USB device `7f95dee9` (`PEDM00`/`OP4E5D`/`kona`), incremental `C.3601857-f47121-f4775e`, stock `4.19.325-perf+ #155`, `boot_completed=1`, battery 100%. The wrapper collected fresh pre snapshots in the same stock boot (`boot_id=2efe5617-983f-485d-8393-8dd47224e3e3`) before rebooting to fastboot. No partition was flashed; the runner used temporary `fastboot boot` only. No manual reboot, ADB restart, extra module load, raw MMIO access, manual clock/reset/regulator/PHY/PD control, or second boot was performed.

The runner returned `0`. It detected the FunctionFS capture reader at t=55s and completed stock recovery at t=195s. `STOP_ALL_TESTS` was absent after completion; no post-collection error file exists.

## Capture identity

| item | value |
|---|---|
| capture | `ffs-capture.bin` / attempt 1 |
| size | 4194304 bytes |
| SHA-256 | `b59789e7562ca5e35b89fcd24d6b424482a2cabcab8be112b8a13e8ba23c6d4e` |
| format | `ramoops_dbgc_raw` |
| validator result | capture_valid=True |
| validator JSON SHA-256 | `736e40b40c0ecd8de5da4d349928e92f45a1ba1335608cea8887c633ccb3998b` |
| banner | `Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026` |

The host saw the bounded capture reader as `22d9:2767` (`sysfs=/sys/bus/usb/devices/5-1`, `bcdDevice=0419`). That enumeration only proves that the 4.19 reader/capture path supplied the ramoops stream to the host; it is not evidence of 5.15 USB device function.

## 1. Baseline preservation

### TLMM 173-entry direction trace

The capture contains exactly 173 `get_direction_before` callbacks and exactly 173 `get_direction_after` callbacks. Both sets are unique and exactly equal to offsets `0–27, 32–39, 44–180` (173 total), with no missing, extra, or duplicate offsets. All 173 after rows have `actual=<same>` and `returned=<same>`; there are zero mismatches. All 173 rows have `force_input=0`; there are no per-GPIO skip events. The runtime probe lines report `skip_direction=-1`. GPIO chip add, manual pin range, GPIO init, MSM GPIO init, probe, and Kona probe return lines are all `rc=0`.

The live reserved-ranges line is:

`FX3DIAG: TLMM-RESERVED-RANGES-LIVE source=sysfs gpio-reserved-ranges_hex=0000001c000000040000002800000004`

The final TLMM live line reports `device_driver=bound`, `driver_registered=1`, compatible `qcom,kona-pinctrl`.

### PDC / SPMI / PMIC GPIO / RTC / ADC / HS / SMB5

- All 32 logged module `finit_module` returns parsed by the validator are `0`; this is module-load status only, not bind status.
- PDC: `qcom-pdc.ko` rc=0 and `FX3DIAG: pdc-BOUND` is present.
- SPMI: total 11 including `spmi-0`; peripheral devices bound 10/10 (0-03, 0-0a, 0-01, 0-08, 0-04, 0-0b, 0-02, 0-00, 0-09, 0-05).
- Core PMIC GPIO providers are bound with expected windows: `pm8150@0` 0xa00, `pm8150b@2` 0xc00, `pm8150l@4` 0xc00. Auxiliary `pm8009@a` remains unbound, as in prior baseline evidence.
- RTC line: `FX3DIAG: RTC-LIVE rtc0_present=1 name=rtc-pm8xxx c440000.qcom,spmi:qcom,pm8150@0:qcom,pm8150_rtc compatible=qcom,pm8941-rtc driver_bound=1 modalias=of:Nqcom,pm8150_rtcT(null)Cqcom,pm8941-rtc wakeup=enabled alarmtimer_driver_bound=1 alarmtimer_selected_device=/sys/bus/platform/devices/alarmtimer.0.auto`
- ADC5 live provider is `c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100` at `/sys/bus/iio/devices/iio:device1`, driver bound. The exact five required attributes are present: in_temp_chg_temp_input=present, in_voltage_chg_mid_input=present, in_voltage_chg_sbux_input=present, in_voltage_usb_in_i_uv_input=present, in_voltage_vph_pwr_input=present. No ADC values were sampled by this analysis.
- HS PHY: `phy-msm-snps-hs.ko` rc=0 and `FX3DIAG: HSPHY-WAIT result=BOUND wait_limit_s=12`. DPDM regulator evidence: `FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=regulator.78 name=hsphy@88e3000 name_read=OK of_node=../../../../../../firmware/devicetree/base/soc/hsphy@88e3000 of_node_read=OK parent_device=../../../88e3000.hsphy parent_read=OK parent_driver_bound=1`
- SMB5: `qpnp-smb5-main.ko` rc=0, `FX3DIAG: SMB5-WAIT result=BOUND wait_limit_s=12`, kernel line `QPNP SMB5 probed successfully`, and final `FX3DIAG: SMB5 BOUND` / live `device_driver=bound`.

Known auxiliary/nonfatal messages remain visible: `rpmh: probe of af20000.rsc failed with error -22`, `pm8009@a` GPIO probe error `-5`, several SMB5 optional-channel `-19` messages, and charger property `-19` messages. They do not invalidate the reviewed core baseline gates above.

## 2. PDPHY IIO, binding, USBPD class, extcon, and IRQ evidence

### Live IIO contract

`FX3DIAG: PDPHY-IIO-GATE result=PASS code=0 expected_channels=14`

The provider line is:

`FX3DIAG: SMB5-IIO-PROVIDER-LIVE phandle_hex=000007ac cells_hex=00000001`

`0x7ac` is decimal 1964. All 14 parsed channels verify against that live provider:

| channel | id | provider phandle | verified |
|---|---:|---:|---|
| pd_active | 4 | 1964 | yes |
| typec_cc_orientation | 3 | 1964 | yes |
| connector_type | 13 | 1964 | yes |
| typec_power_role | 2 | 1964 | yes |
| pd_usb_suspend_supported | 31 | 1964 | yes |
| typec_src_rp | 29 | 1964 | yes |
| pd_in_hard_reset | 30 | 1964 | yes |
| pr_current_max | 0 | 1964 | yes |
| pr_swap | 32 | 1964 | yes |
| pd_voltage_min | 12 | 1964 | yes |
| pd_voltage_max | 11 | 1964 | yes |
| real_type | 10 | 1964 | yes |
| typec_mode | 1 | 1964 | yes |
| pe_start | 7 | 1964 | yes |

### PDPHY binding and class/parent associations

- `FX3DIAG: PDPHY-WAIT result=BOUND wait_limit_s=12`
- `FX3DIAG: PDPHY-PLATFORM match_result=1 device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 driver=../../../../../../../bus/platform/drivers/qpnp-pdphy bound=1`
- `FX3DIAG: PDPHY-DEVICE-LIVE device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 compatible=qcom,qpnp-pdphy modalias=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy uevent=DRIVER=qpnp-pdphy OF_NAME=qcom,usb-pdphy OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700 OF_COMPATIBLE_0=qcom,qpnp-pdphy OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy driver_bound=1 driver_registered=1`
- `FX3DIAG: USBPD-CLASS-CORE result=REGISTERED wait_limit_s=4`
- `FX3DIAG: USBPD-CORE module_loaded=1 class_registered=1`
- `FX3DIAG: USBPD-CLASS-DEVICE name=usbpd0 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 parent_read=OK`
- `FX3DIAG: PDPHY-EXTCON name=extcon0 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,qpnp-smb5 parent_read=OK`
- `FX3DIAG: PDPHY-EXTCON name=extcon1 parent=../../../c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 parent_read=OK`

`PDPHY-PLATFORM match_result=1` is the read-only unique OF association: compatible `qcom,qpnp-pdphy`, full path `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700`, and register window `0000170000000100`. The USBPD class object `usbpd0` has the PDPHY device as parent. `extcon0` is parented to SMB5 and `extcon1` to PDPHY.

### Seven IRQ actions

The first observer pass contains the seven exact action rows in the required order, all through controller `pmic_arb`:

```text
    365:          0          0          0          0          0          0          0          0  pmic_arb 560988197 Edge      sig-tx
    366:          0          0          0          0          0          0          0          0  pmic_arb 561053733 Edge      sig-rx
    367:          0          0          0          0          0          0          0          0  pmic_arb 561119269 Edge      msg-tx
    368:          0          0          0          0          0          0          0          0  pmic_arb 561184805 Edge      msg-rx
    369:          0          0          0          0          0          0          0          0  pmic_arb 561250341 Edge      msg-tx-failed
    370:          0          0          0          0          0          0          0          0  pmic_arb 561315877 Edge      msg-tx-discarded
    371:          0          0          0          0          0          0          0          0  pmic_arb 561381413 Edge      msg-rx-discarded
```

Fragmented count lines reconstruct from raw kmsg as: sig-tx=1, sig-rx=1, msg-tx=1, msg-rx=1, msg-tx-failed=1, msg-tx-discarded=1, msg-rx-discarded=1. No actual `Unable to get` or IRQ request error line exists; the only `Unable_to_get` string is the observer's own interpretation reminder. A later observer pass repeated the same seven rows; CPU0 interrupt counters then showed sig-tx cpu0=1, sig-rx cpu0=0, msg-tx cpu0=3, msg-rx cpu0=5, msg-tx-failed cpu0=0, msg-tx-discarded cpu0=0, msg-rx-discarded cpu0=0. Per the observer's own warning, these rows are evidence of registration/presence, not proof of successful IRQ-driven PD behavior.

## 3. SSPHY runtime DT gate

The complete live gate line is:

`FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=qcom,usb-ssphy-qmp-dp-combo status=<unavailable> reg_hex=088e800000003000 extcon_hex=0000070b clock_names=aux_clk|pipe_clk|pipe_clk_mux|pipe_clk_ext_src|ref_clk_src|com_aux_clk clocks_hex=00000016000000b900000016000000bc00000016000000bd00000703000000150000000000000016000000bb reset_names=global_phy_reset|phy_reset resets_hex=00000016000000240000001600000026 validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS`

Required fields are exactly `validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS`. The six parsed clock tuples are metadata-only and consistent with the reviewed contract:

| clock | provider kind | live phandle | nargs | arg0 |
|---|---:|---:|---:|---:|
| aux_clk | kind1 | 22 | 1 | 185 |
| pipe_clk | kind1 | 22 | 1 | 188 |
| pipe_clk_mux | kind1 | 22 | 1 | 189 |
| pipe_clk_ext_src | kind3 | 1795 | 0 |  |
| ref_clk_src | kind2 | 21 | 1 | 0 |
| com_aux_clk | kind1 | 22 | 1 | 187 |

Interpretation: provider kind1 is GCC (live phandle 22), kind2 is RPMh (live phandle 21), and kind3 is the fixed pipe clock (live phandle 1795). `pipe_clk_ext_src` is a zero-argument fixed-clock reference. The reset blob is GCC 36 then GCC 38. `/soc/ssphy@88eb000` is disabled by the live gate; there are zero runtime capture mentions of `88eb000`, no secondary probe line, and no secondary bind.

## 4. SSPHY module load versus probe/bind

The validator reconstructs `/modules/phy-msm-ssusb-qmp.ko` `rc=0`. This only means `finit_module` returned 0.

The read-only OF matcher uniquely associated the intended target before load:

`FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`

This is the correct dynamic primary device `88e8000.ssphy`, not the old secondary `88eb000` assumption. The first actual probe diagnostics are preserved exactly:

```text
msm-usb-ssphy-qmp 88e8000.ssphy: invalid reg offset count
msm-usb-ssphy-qmp: probe of 88e8000.ssphy failed with error -22
```

After the 12-second retry window:

`FX3DIAG: SSPHY-WAIT result=NOT-BOUND wait_limit_s=12`

The final diagnostic still reports:

`FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`

No SSPHY entry appears in the live deferred list. The only deferred entry is the pre-existing auxiliary unrelated regulator chain:

`soc:regulator-dbb1	platform: supplier c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000 not ready`

Static corroboration for the observed `-22` is present in the reviewed artifacts: the effective DT has 15 cells in `qcom,qmp-phy-reg-offset`, while the unchanged driver enum limit `USB3_PHY_REG_MAX` is 14. This explains the driver-reported invalid count. No repair or second boot was attempted.

## 5. Controller / PHY non-claims

The phase marker explicitly records `usb_phy_init=0` and no EUD/DWC3/redriver/generic-PHY/IOMMU/UFS loads. Runtime evidence also shows:

- `FX3DIAG: a600000.dwc3 not-bound`
- `FX3DIAG: a600000.ssusb not-bound`
- `FX3DIAG: ssusb unbound`
- `FX3DIAG: driver msm-dwc3 NOT-registered`
- `FX3DIAG: UDC absent`

Although the base `dwc3` driver name is registered in the kernel, no target DWC3/SSUSB consumer bound. There was no `usb_phy_init`, no proven PHY initialization, no link training, no UDC, no USB data-path test, and no structured PD-contract test.

## 6. Stock restoration and reserve5 provenance

Post identity is `PEDM00` / `OP4E5D` / `kona`, build `C.3601857-f47121-f4775e`, kernel `4.19.325-perf+` `#155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026`, `boot_completed=1`, battery 100%. The post boot id is `d6414c2e-0cf7-457f-9cf8-4ce51541a462`, distinct from the pre boot id as expected after the temporary experiment and stock restoration.

Snapshot hashes:

| artifact | SHA-256 |
|---|---|
| pre reserve5 | `2c21760b7960abe83fb2c42cb918453a4c654bdf2de7cdc0fb372952ba8c0999` |
| post reserve5 | `0ea49b1956fc730e32b74965f4c7691f7572a5514d5f8748c036747f618db713` |
| pre `/proc/boot_dmesg` | `0ff87218f7a3bab35b1a105f55cfaac26fabcaf03949b7bdc2b57701f95f9e61` |
| post `/proc/boot_dmesg` | `2a5547384e27ffac218222a810f8112c6f3431aa62ebd80ef0800c12e3a69783` |

The paired reserve5 parser completed. It reports changed slots `[0, 7]`; the post sidecar binds to physical slot 0, bootcount 1512, kernel `4.19.325-perf+`, with same-boot writer extent `[0x490000, 0x491000)`. Thus reserve5 chronology is attributed to the stock 4.19 writer/recovered boot, not to the 5.15 experimental image.

Final state file:

```text
---uname
Linux localhost 4.19.325-perf+ #155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026 aarch64 Toybox
---bc
1
```

## Artifact integrity

Key hashes:

| artifact | SHA-256 |
|---|---|
| candidate image | `3ff6adc85c7c3d86b0e09b71e4d7f8033f6e2f3cdc35f0805ea1530e7123ec49` |
| raw capture | `b59789e7562ca5e35b89fcd24d6b424482a2cabcab8be112b8a13e8ba23c6d4e` |
| validator JSON | `736e40b40c0ecd8de5da4d349928e92f45a1ba1335608cea8887c633ccb3998b` |
| runtime-analysis JSON | `a90d1552f0992d523c4b0080303f0b4ebff7d0775b6c397b07dab70469c09fc6` |
| pre identity | `5ffcee5722d17b53ed22dd4742611b0af05bebf1cc965a61a8c3dbd3a23bec94` |
| pre snapshot manifest | `be3bd769ea98aa4609887c01f45931452c38cef3508306c1cc2b07c913b3ca9c` |
| post identity | `823ce92c2dd5664f7d585cb740092cb2ac70cf68028235c7532de339ebda612e` |
| post snapshot manifest | `5d90d96212fd8f6a45e375aee456388e404d0dead810de9902195357a6b98c80` |
| reserve5 report JSON | `0f0fbd5cd7f0772927cf4975b6e4fecc745b4c0805f8172dd0374f058c12b095` |
| reserve5 report Markdown | `3de0766f51b9119ae15cc6f5ac02063d17812ba6975d9de53d160eeaa1a3b14e` |

A complete runtime SHA manifest is stored separately as `runtime-sha256-manifest.json` and `SHA256SUMS.runtime.txt` in this tag directory. Raw captures, validator output, pre/post snapshots, parser output, `test.log`, and the original wrapper files are preserved unmodified. No STOP file existed to archive or clear.

## Final assessment

PASS: capture validity, baseline preservation, PDC/SPMI/PMIC/RTC/ADC/HS/SMB5 chain, PDPHY/IIO/USBPD/extcon evidence, seven IRQ row presence, SSPHY live DT gate, correct primary target selection, secondary exclusion, single module-load return 0, and stock recovery.

FAIL/negative result: actual `msm-usb-ssphy-qmp` binding did not occur because probe failed with `-22` after `invalid reg offset count`.

UNVERIFIED: physical SS PHY initialization, clock rate acceptance/propagation or hardware clock behavior, link training, UDC, USB data transfer, DWC3 functionality, and full PD negotiation. In the unchanged driver source, `msm_ssphy_qmp_get_clks()` invokes `clk_set_rate(aux_clk, clk_round_rate(aux_clk, ULONG_MAX))` before the later register-count failure; because no `failed to get aux_clk` error appears and probe reached that later failure, this normal probe-time request was invoked. The capture does not measure or prove that the clock provider accepted it, propagated it, or produced a hardware clock effect.
