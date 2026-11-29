# USBPD/PDPHY live-IIO runtime report

Date: 2026-11-29 (Asia/Shanghai)  
Scope: one reviewed, temporary `fastboot boot` of the pinned IIO-live image. No partition was flashed and no additional device action or retry was performed.

## Identity, image, and capture

- Target: USB ADB serial `7f95dee9`, PEDM00 / OP4E5D, SoC `kona`; stock build `C.3601857-f47121-f4775e`, kernel `4.19.325-perf+ #155` before and after; battery 100%; `boot_completed=1`.
- Pre boot ID: `8f5b20f4-cdd6-43d7-b1ec-dc12c68dd241`. Restored stock boot ID: `2efe5617-983f-485d-8393-8dd47224e3e3`.
- Image SHA-256: `49a2b1f4a5d7a650cfe7975209da6f6863aef2e33f7cd662c576c8b31199c5af`; it matched the reviewed digest. The image audit records 31 byte-identical modules and only `init` changed versus the reviewed mapping candidate.
- The pinned wrapper was invoked once. `fastboot boot` returned 0; the FunctionFS reader `22d9:2767` appeared at runner t=42 s; its only capture read returned 4,194,304 bytes. The validator accepted the raw `DBGC` ramoops format and confirmed the 5.15.197 banner and diagnostic chain. No second read or boot was made.
- Raw capture SHA-256: `4bbfc4b2b333b6a0d81a9cee575565adb4c6bc0b0ea70acf04ab69c7ba71f094` (`ffs-capture.bin`, also retained as `ffs-capture-attempt-1.bin`). It begins `DBGC` plus eight NUL bytes. This is the 5.15 evidence used below; stock `/proc/boot_dmesg-post.raw` was used only for post-restore/writer-bound analysis.

## Live IIO gate and USBPD/PDPHY association

The raw 5.15 trace reports `PDPHY-IIO-GATE result=PASS code=0 expected_channels=14`. Runtime refs all resolve to SMB5 provider phandle `1963` (`0x7ab`); provider `#io-channel-cells=1`, and SMB5 was already bound before USBPD/PDPHY load. Every channel record is verified:

| Channel | ID | Channel | ID |
|---|---:|---|---:|
| `pd_active` | 4 | `typec_cc_orientation` | 3 |
| `connector_type` | 13 | `typec_power_role` | 2 |
| `pd_usb_suspend_supported` | 31 | `typec_src_rp` | 29 |
| `pd_in_hard_reset` | 30 | `pr_current_max` | 0 |
| `pr_swap` | 32 | `pd_voltage_min` | 12 |
| `pd_voltage_max` | 11 | `real_type` | 10 |
| `typec_mode` | 1 | `pe_start` | 7 |

`usbpd` loaded and `/sys/class/usbpd` registered. `usbpd0` resolves to the live PDPHY device `c440000.qcom,spmi:qcom,pm8150b@2:qcom,usb-pdphy@1700`. PDPHY's live platform device is bound to `qpnp-pdphy`. Extcon association is explicit: `extcon0` parent is the bound SMB5 device; `extcon1` parent is the bound PDPHY device. The observed USBPD/IIO/PDPHY binding chain passes these runtime gates.

## Baseline providers and GPIO direction trace

- TLMM reserved ranges were read live as `0000001c000000040000002800000004` (GPIO ranges 28–31 and 40–43). Both `get_direction_before` and `get_direction_after` contain exactly the same 173 GPIO offsets: `0–27, 32–39, 44–180`. GPIO 173 was read as input before and after (`ctl_value=0x00000801`, `actual=in`, `returned=in`, `force_input=0`). Across all 173 after records, actual equals returned; there are zero `force_input=1` records and zero per-pin skip records. No GPIO direction writes are reported.
- PDC module load returned 0 and PDC bound. The SPMI arbiter bound; all 10 real SPMI peripherals bound (10/10; the separate `spmi-0` entry is the unbound pseudo-node). All 31 packaged modules report load rc=0. The three core PMIC GPIO providers bound: PM8150 SID 0 (10 GPIOs), PM8150B SID 2 (12), and PM8150L SID 4 (12). Auxiliary PM8009's 4-GPIO provider remained unbound as in the recorded auxiliary window; it is not counted as a core provider.
- RTC `rtc0` (`rtc-pm8xxx`) is driver-bound with wakeup enabled; alarmtimer is bound and selected.
- ADC5 SID 2 is specifically PM8150B `reg=0x3100`, with the expected full OF path and `qcom-spmi-adc5` driver. Its live IIO device is `/sys/bus/iio/devices/iio:device1`, driver-bound. The five SMB5-required channels are present by attribute: `mid_voltage` → `in_voltage_chg_mid_input`; `usb_in_current` → `in_voltage_usb_in_i_uv_input`; `sbux_res` → `in_voltage_chg_sbux_input`; `vph_voltage` → `in_voltage_vph_pwr_input`; `chg_temp` → `in_temp_chg_temp_input`. These are presence/metadata checks; no ADC values were sampled.
- HS PHY wait completed bound. `regulator.78` identifies `hsphy@88e3000` and its parent device `88e3000.hsphy` is driver-bound. SMB5 is actually bound at its PM8150B SPMI device. PDPHY reports bound at its PM8150B SPMI device. These checks are from the 5.15 capture.

## PDPHY IRQ evidence

The capture reads `/proc/interrupts` after PDPHY binding and retains one original controller row for each required action. The exact row text and per-CPU counts are:

```text
365:          1          0          0          0          0          0          0          0  pmic_arb 560988197 Edge      sig-tx
366:          0          0          0          0          0          0          0          0  pmic_arb 561053733 Edge      sig-rx
367:          3          0          0          0          0          0          0          0  pmic_arb 561119269 Edge      msg-tx
368:          5          0          0          0          0          0          0          0  pmic_arb 561184805 Edge      msg-rx
369:          0          0          0          0          0          0          0          0  pmic_arb 561250341 Edge      msg-tx-failed
370:          0          0          0          0          0          0          0          0  pmic_arb 561315877 Edge      msg-tx-discarded
371:          0          0          0          0          0          0          0          0  pmic_arb 561381413 Edge      msg-rx-discarded
```

All seven exact action tokens are present once as `/proc/interrupts` rows. The counters above are the captured per-CPU IRQ totals; the helper's separate `PDPHY-IRQ-COUNT ... count=1` means one matching row per action, not one interrupt event. The init observer writes the diagnostic label, action row, and count fields through separate `/dev/kmsg` writes. Reassembling adjacent timestamped records from the raw capture recovers the complete rows and counts; the label-only records in `ffs-validation.json` are a parser presentation limitation, not missing raw capture bytes. A raw-capture scan found no PDPHY IRQ “Unable to get”/request error. This meets the requested IRQ-action evidence despite PDPHY bind alone being insufficient.

## Unloaded USB stages and acceptance boundary

EUD, SS-PHY (`88eb000.ssphy`), and the `a600000.dwc3`/SSUSB controller stages were not loaded/bound in this image. The capture reports `UDC absent`; no UDC, gadget, USB data-path, or PD negotiation success is claimed.

## Stock restoration, snapshots, and STOP

The unchanged runner returned `final=normal`, `capture_ok=1`, and stock `4.19.325-perf+ #155`; it waited until `boot_completed=1` (t=182 s). Wrapper return code was 0. The post identity and both post snapshots were collected on the restored stock boot, and reserve5 pre/post parsing completed. Reserve5 changed slots 5 and 6; slot 6/bootcount 1510 is identified as stock 4.19 and has a same-boot `/proc/boot_dmesg` `Finish! write_block_cnt` bound `[0x1094000, 0x1095000)`. The parser leaves unrelated older tails un-attributed.

`STOP_ALL_TESTS` was absent before execution and remains absent. No manual reboot, partition flash, STOP modification, or additional module load was performed. No second arm, retry, or follow-up boot is authorized by this run.

All retained run artifacts are listed in `SHA256SUMS-runtime.txt`; that manifest excludes itself to avoid a self-referential digest. The original pre snapshots, raw FFS capture, runner files, and post snapshots remain in this directory.
