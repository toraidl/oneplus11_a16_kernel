# SSPHY register-contract runtime report — 2026-11-29

Tag: `usbfix-ssphy-reg-contract-repair-reviewed-20261129`. Authorized command executed exactly once:

```sh
python3 /home/bruce/kernel_build/fx3_device_analysis/ssphy-reg-contract-repair-20261129/builder/reviewed_run.py ssphy-reg-repair --boot
```

Runner return code: **0**. Candidate image SHA-256: `7216c140777dc936578ae273212bfad5446f17611a01990081eeaf2134084db9`. Capture SHA-256: `3be04cb2f01bb6a2e42a773058945e2b040ab823f02131d5cb63371cff6965f4` (4194304 bytes, raw `DBGC`, 4 MiB). STOP was absent before execution and is absent after recovery. No retry or second boot was run.

## Verdict

| Area | Result | Evidence |
|---|---|---|
| Capture / 5.15 banner | PASS | raw DBGC 4194304 bytes; banner `Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026` |
| Baseline providers/TLMM | PASS | 173/173 paired TLMM reads, force_input=0; PDC/SPMI/PMIC GPIO/RTC/ADC5/HS-DPDM/SMB5/PDPHY gates pass |
| SSPHY clock/reset DT gate | PASS | `FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=qcom,usb-ssphy-qmp-dp-combo status=<unavailable> reg_hex=088e800000003000 extcon_hex=0000070b clock_names=aux_clk|pipe_clk|pipe_clk_mux|pipe_clk_ext_src|ref_clk_src|com_aux_clk clocks_hex=00000016000000b900000016000000bc00000016000000bd00000703000000150000000000000016000000bb reset_names=global_phy_reset|phy_reset resets_hex=00000016000000240000001600000026 validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS` |
| SSPHY register contract | PASS | exact 13-entry table; 144 init pairs; no sentinel; no override; `init_firstdiff=-1` |
| SSPHY module load | rc=0 | this is the `finit_module` return, not probe success |
| SSPHY probe outcome | FAIL-TO-BIND / error -22 | first fatal message `register extcon USB SDP failed.`; `probe of 88e8000.ssphy failed with error -22`; final wait `NOT-BOUND` |
| Stock recovery | PASS | `4.19.325-perf+` `#155`, `boot_completed=1`, runner rc 0, STOP absent |

**Overall reviewed execution: PASS.** This PASS is limited to the authorized evidence/gate experiment. It is not a claim that the SSPHY bound, initialized the PHY, trained a link, negotiated PD, or provided UDC/data function. The measured probe outcome is a real probe failure with `-22` after module load returned `0`.

## Fragment reconstruction note

The one-shot FFS stream was read once (`pyusb_rc=0`, 4194304 bytes) and was not reread or retried. `raw-diagnostic-extract.txt` preserves the ordered raw fragments with line numbers/offsets. The JSON report reconstructs adjacent fragments for module loads, SPMI rows, and PDPHY IRQ rows/counts. In particular `FX3DIAG: load `, `/modules/...`, ` rc=`, and the numeric return are separate kmsg records; likewise each `PDPHY-IRQ-ACTION` header is followed by the full `/proc/interrupts` row. No conclusion in this report relies on the validator's visually empty fragment lines.

## Baseline evidence

- TLMM: 173 unique paired before/after real reads; GPIOs absent from the read set are exactly `[28, 29, 30, 31, 40, 41, 42, 43]` (the reserved ranges 28–31 and 40–43). `force_input=1` count is 0; `actual != returned` count is 0. GPIO173: ctl `0x1ad000`, phys `0xf1ad000`, ctl_value `0x00000801`, actual/returned `in`, force_input 0. TLMM driver override is `(null)` and Kona pinctrl is bound.
- PDC: `qcom-pdc.ko` finit rc `0`, `pdc-BOUND`.
- SPMI: total devices including bus 11; bound count 10; peripheral devices 10/10 BOUND (`spmi-0` itself not-bound as expected).
- Core PMIC GPIO: pm8150@0 0xa00/10 bound; pm8150b@2 0xc00/12 bound; pm8150l@4 0xc00/12 bound. Auxiliary pm8009@a remains unbound with probe error -5 and is outside the core gate.
- RTC/alarmtimer: `FX3DIAG: RTC-LIVE rtc0_present=1 name=rtc-pm8xxx c440000.qcom,spmi:qcom,pm8150@0:qcom,pm8150_rtc compatible=qcom,pm8941-rtc driver_bound=1 modalias=of:Nqcom,pm8150_rtcT(null)Cqcom,pm8941-rtc wakeup=enabled alarmtimer_driver_bound=1 alarmtimer_selected_device=/sys/bus/platform/devices/alarmtimer.0.auto`.
- SID2 ADC5: target PM8150B (`pm8150b@2`, SID 2) `vadc@3100`; provider `/sys/bus/iio/devices/iio:device1`, bound `1`, driver bound `1`. Five required attributes present: `in_voltage_chg_mid_input`, `in_voltage_usb_in_i_uv_input`, `in_voltage_chg_sbux_input`, `in_voltage_vph_pwr_input`, `in_temp_chg_temp_input`. No ADC values were sampled.
- HS/DPDM: HSPHY wait BOUND; `FX3DIAG: HSPHY-DPDM-REG class_scan=OK object=regulator.78 name=hsphy@88e3000 name_read=OK of_node=../../../../../../firmware/devicetree/base/soc/hsphy@88e3000 of_node_read=OK parent_device=../../../88e3000.hsphy parent_read=OK parent_driver_bound=1`.
- SMB5: bound and `QPNP SMB5 probed successfully`; `FX3DIAG: SMB5-LIVE dt_compatible=qcom,qpnp-smb5 dt_status=ok dt_reg_hex=<unavailable> parent_compatible=qcom,spmi-pmic modalias=of:Nqcom,qpnp-smb5T(null)Cqcom,qpnp-smb5 driver_override=(null) device_driver=bound driver_registered=1 uevent=DRIVER=qcom,qpnp-smb5 OF_NAME=qcom,qpnp-smb5 OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,qpnp-smb5 OF_COMPATIBLE_0=qcom,qpnp-smb5 OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom,qpnp-smb5T(null)Cqcom,qpnp-smb5`.

## PDPHY/IIO/IRQ evidence

- PDPHY is bound: `FX3DIAG: PDPHY-DEVICE-LIVE device=c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700 compatible=qcom,qpnp-pdphy modalias=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy uevent=DRIVER=qpnp-pdphy OF_NAME=qcom,usb-pdphy OF_FULLNAME=/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700 OF_COMPATIBLE_0=qcom,qpnp-pdphy OF_COMPATIBLE_N=1 MODALIAS=of:Nqcom,usb-pdphyT(null)Cqcom,qpnp-pdphy driver_bound=1 driver_registered=1`.
- USBPD class core registered; `usbpd0` parent is the PDPHY device.
- IIO gate: `FX3DIAG: PDPHY-IIO-GATE result=PASS code=0 expected_channels=14`; SMB5 provider phandle `0x000007ac` / decimal 1964. Reconstructed references/channels: `pd_active`#4, `typec_cc_orientation`#3, `connector_type`#13, `typec_power_role`#2, `pd_usb_suspend_supported`#31, `typec_src_rp`#29, `pd_in_hard_reset`#30, `pr_current_max`#0, `pr_swap`#32, `pd_voltage_min`#12, `pd_voltage_max`#11, `real_type`#10, `typec_mode`#1, `pe_start`#7. All 14 are verified against phandle 1964.
- Final seven IRQ rows are complete and all use controller `pmic_arb`; handler counts are exactly one each for `sig-tx`, `sig-rx`, `msg-tx`, `msg-rx`, `msg-tx-failed`, `msg-tx-discarded`, and `msg-rx-discarded`. No `Unable to get`, `request_irq`, or IRQ request error line appears. The raw rows and counts are in the JSON.

| IRQ | action | controller | hwirq | CPU counts | handler count |
|---:|---|---|---:|---|---:|
| 365 | `sig-tx` | `pmic_arb` | 560988197 | `1,0,0,0,0,0,0,0` | 1 |
| 366 | `sig-rx` | `pmic_arb` | 561053733 | `0,0,0,0,0,0,0,0` | 1 |
| 367 | `msg-tx` | `pmic_arb` | 561119269 | `3,0,0,0,0,0,0,0` | 1 |
| 368 | `msg-rx` | `pmic_arb` | 561184805 | `5,0,0,0,0,0,0,0` | 1 |
| 369 | `msg-tx-failed` | `pmic_arb` | 561250341 | `0,0,0,0,0,0,0,0` | 1 |
| 370 | `msg-tx-discarded` | `pmic_arb` | 561315877 | `0,0,0,0,0,0,0,0` | 1 |
| 371 | `msg-rx-discarded` | `pmic_arb` | 561381413 | `0,0,0,0,0,0,0,0` | 1 |


## SSPHY evidence

- DT/clock gate: `FX3DIAG: SSPHY-DT-LIVE path=/soc/ssphy@88e8000 compatible=qcom,usb-ssphy-qmp-dp-combo status=<unavailable> reg_hex=088e800000003000 extcon_hex=0000070b clock_names=aux_clk|pipe_clk|pipe_clk_mux|pipe_clk_ext_src|ref_clk_src|com_aux_clk clocks_hex=00000016000000b900000016000000bc00000016000000bd00000703000000150000000000000016000000bb reset_names=global_phy_reset|phy_reset resets_hex=00000016000000240000001600000026 validation_basic=0 provider_metadata=1 clock_code=0 reset_code=0 gcc_input_code=0 ssphy1_disabled=1 result=PASS`.
- Parsed clocks: `aux_clk` kind1 phandle22 nargs1 arg185, `pipe_clk` kind1 phandle22 nargs1 arg188, `pipe_clk_mux` kind1 phandle22 nargs1 arg189, `pipe_clk_ext_src` kind3 phandle1795 nargs0 arg-, `ref_clk_src` kind2 phandle21 nargs1 arg0, `com_aux_clk` kind1 phandle22 nargs1 arg187.
- Register contract runtime line: `FX3DIAG: SSPHY-REGCONTRACT path=/soc/ssphy@88e8000 reg_len=52 reg_code=0 reg_raw_hex=00001c1400001f0800001f1400001c4000001c0000001c440000ffff00000008000000040000001c000000000000001000001c8c init_len=1152 init_pairs=144 init_code=0 init_fnv32=251507904 init_firstdiff=-1 override_present=0 override_len=0 override_code=0 result=PASS`.
- Decoded table: 0:0x00001c14, 1:0x00001f08, 2:0x00001f14, 3:0x00001c40, 4:0x00001c00, 5:0x00001c44, 6:0x0000ffff, 7:0x00000008, 8:0x00000004, 9:0x0000001c, 10:0x00000000, 11:0x00000010, 12:0x00001c8c. This exactly matches the reviewed 13-entry 5.15 table. Host cross-check of the exact expected init blob: 1152 bytes, FNV32 251507904, SHA-256 `bffa50c4ee7f9c74a0234fcbf65a805d6eefb90170af9e529588d2d1ef9564cd`. Runtime reported `init_len=1152`, `init_pairs=144`, `init_firstdiff=-1`, `override_present=0`, `result=PASS`. Table index 6 `0xffff` is the exact positional placeholder in the reviewed 5.15 table, not an init sentinel; the init sequence itself has no all-ones sentinel pair.
- Unique OF primary association: `FX3DIAG: SSPHY-PLATFORM fullpath=/soc/ssphy@88e8000 match_result=1 device=88e8000.ssphy driver=<unbound>`. There are 14 platform observations, all device `88e8000.ssphy`, final driver `<unbound>`.
- Probe sequence, verbatim stripped lines:

```
msm-usb-ssphy-qmp 88e8000.ssphy: supply usb3_dp_phy_gdsc not found, using dummy regulator
msm-usb-ssphy-qmp 88e8000.ssphy: No separate ID extcon device
msm-usb-ssphy-qmp 88e8000.ssphy: register extcon USB SDP failed.
msm-usb-ssphy-qmp: probe of 88e8000.ssphy failed with error -22
```
- `phy-msm-ssusb-qmp.ko` `finit_module` rc `0` is recorded separately from probe. The driver probe was entered and failed with error `-22`; no SSPHY probe deferral (`-517`/`EPROBE`) was seen. Final wait: `FX3DIAG: SSPHY-WAIT result=NOT-BOUND wait_limit_s=12`.

## Reserve5 and recovery attribution

- Pre reserve5 SHA `0ea49b1956fc730e32b74965f4c7691f7572a5514d5f8748c036747f618db713`, pre `/proc/boot_dmesg` SHA `7fec8c578898ad2265767e0fdd157b577ba5d447bf5e2536ed1969d28b17124c`, bound physical slot 0 / bootcount 1512 in the pre sidecar.
- Post reserve5 SHA `4d81e87c463043928718f8c821c4e2fb27086728ca7263e089a530b3139e3261`, post `/proc/boot_dmesg` SHA `693a486e91b1936f755d02dc96ef03efd36959ab7f31ce91361ce8b1c6b0e0c9`, bound physical slot 2 / bootcount 1514 in the post sidecar.
- Pre/post comparison changed slots [1,2], left slots [0,3,4,5,6,7] byte-identical. The two new post records are bootcounts 1513 and 1514, both classified by the analyzer as `target_stock_4.19` (`4.19.325-perf+`); the active post record is bootcount 1514. Reserve5 is therefore attributed to stock boot chronology, not treated as a 5.15 writer. Full analyzer output: `reserve5-analysis/report.md` and `reserve5-analysis/run-manifest.json`.
- Final state:

```
---uname
Linux localhost 4.19.325-perf+ #155 SMP PREEMPT Tue Nov 10 11:31:45 CST 2026 aarch64 Toybox
---bc
1
```
- Post identity boot_id `d0330d9d-ae81-470e-9dd4-7e9b343ba567`, serial `7f95dee9`, build `C.3601857-f47121-f4775e`, battery 100. STOP absent after completion.

## Other observed non-fatal errors / non-claims

- Existing non-target probe errors: `rpmh: probe of af20000.rsc failed with error -22` and auxiliary `pm8009@a` GPIO error -5. They do not replace the core PDC/SPMI/core-PMIC-GPIO gates.
- Raw deferred-list data: `soc:regulator-dbb1	platform: supplier c440000.qcom,spmi:qcom,pm8009@a:pinctrl@c000 not ready`. This is associated with auxiliary pm8009 GPIO/supplier state, not an SSPHY `-EPROBE_DEFER`.
- `a600000.dwc3` and `a600000.ssusb` remained not-bound; `msm-dwc3` not registered; UDC absent. No EUD/DWC3/redriver/IOMMU/UFS stage and no `usb_phy_init` were loaded or invoked by this image. No physical PHY init, link training, PD negotiation, SCM/EUD readiness, SMMU readiness, or USB data functionality is claimed.

## Artifacts

- Structured evidence: `ssphy-reg-contract-runtime-20261129.json`.
- Raw ordered diagnostic fragments: `raw-diagnostic-extract.txt`.
- Input/capture/snapshot hash manifest: `input-image-capture-snapshots-sha256.json` and `input-image-capture-snapshots-sha256.txt`.
- Original runner/capture/snapshot files are unchanged in this tag.
