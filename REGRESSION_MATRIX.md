# Find X3 (PEDM00) Regression Matrix & Quality Gates (G0–G6)

> Distilled from verified incident evidence ([NEON-DATA-REGRESSION-20261209.md](fx3_device_analysis/bringup-20261207/wifi-driver-source-diff-20261209/NEON-DATA-REGRESSION-20261209.md)).
> **Hard Prohibitions on Device**: Never run `svc data disable/enable`, `stop vendor.qcrild`, `stop per_mgr`, live `rmmod`/`insmod`, or `adb reboot` from AOD/screen-off. Always use **physical cold reboot** or **recovery → fastbootd**. Max **2 boot cycles** per flashed image; on any FAIL, pull `opporeserve5` slot + `dmesg`/`radio` and stop.

---

## 1. Protected Historical Invariants (I1–I8)

| ID | Invariant | Check |
|---|---|---|
| **I1** | `qcrild` starts after `sys.boot_completed=1` | `vendor.radio.qcril_pre_init_lock_held=0`, `gsm.version.baseband=Q_V1_P14,Q_V1_P14`, `gsm.sim.state=LOADED,...` |
| **I2** | Data PDN + IMS module stack | `rmnet.ko` (`c61a261b`) + `fx3_mhi_net.ko` (`81dc25d6`) loaded; `rmnet_mhi0` UP (MTU 16384); `rmnet_mhi0` qdisc `backlog=0p, dropped=0` |
| **I3** | `vroot2` vendor SELinux labels & packing | Unpack source named `vendor.img` (no `sed` path hacks); `same_process_hal_file=147`, `vendor_qti_init_shell_exec=14`, `vendor_firmware_file=61` |
| **I4** | Camera / SYNX / CVP 9 DLKMs in `modules.dep` | All 9 camera-stack modules (`camera`, `camcc-sm8250`, `pm8008_*`, `qcom-i2c-pmic`, `leds-qpnp-flash-v2`, `synx-driver`, `videocc-sm8250`, `msm-cvp`) in `modules.dep` (`camera` & `msm-cvp` depend on `synx-driver`), NOT in `modules.load`, loaded at `boot_completed=1`; `/dev/synx_device`, `/dev/cvp`, `/proc/qcom_flash` ready, `switch_0/max_current=3750`, `msm_cvp` `enable_hw_pc=1` & `fence_stage=4`, 0 `SOF freeze` on C-PHY `IMX766` |
| **I5** | ESOC / MHI cold-boot baseline | `remoteproc3 (esoc0)=running`, MHI devices ≥ 28 (incl. `mhi1_IP_HW0`, `mhi1_RMNET_CTL`) |
| **I6** | Wi-Fi factory module + stock ini | `qca_cld3_wlan.ko` = `b6adc329`, `WCNSS_qcom_cfg.ini` = `202fbf62` (`gInterfaceChangeWait=0` & `gRuntimePM=0` before `END`, label `vendor_firmware_file`), `/dev/wlan -> /dev/null` |
| **I7** | QMAP ACK protocol boundary | `DFC_IND` ACK / short INVALID and valid `END_MARKER` cnf are **in-band only** (`tx_ctl_fallback=0`); short `END_MARKER` & CONFIG/QUERY stay ctl |
| **I8** | Crash capture armed | `opporeserve5` (`oplus_kmsg_wb`) + `fx3-boot-snapshot.sh` active; snapshots pulled to host before flashing |

---

## 2. Quality Gates (G0–G6)

| Gate | Scope | Pass Criteria (ALL required) | Fail = Stop |
|---|---|---|---|
| **G0** | **Pre-flash offline gate** (host) | Exact `.ko` & ini SHA256 match [IMAGE_MANIFEST.md](IMAGE_MANIFEST.md); `modules.dep` complete; `vroot2` SELinux label counts match; `gInterfaceChangeWait=0` & `gRuntimePM=0` before `END` | Any mismatch (**veto flash**) |
| **G1** | **Cold-boot baseline** (uptime 90–120 s) | Run [fx3-health-check.sh](fx3_device_analysis/bringup-20261207/tools/fx3-health-check.sh): `boot_completed=1`, `Enforcing`, `esoc0=running`, MHI ≥ 28, `pre_init_lock_held=0`, `Q_V1_P14`, `SIM=LOADED`, `rmnet_mhi0` UP, hashes match | Any `[FAIL]` |
| **G2** | **Cellular data & UL ring health** (Wi-Fi OFF) | `ip route get 223.5.5.5` via `rmnet_data*`; `ping -c5 223.5.5.5` 5/5; DNS `alidns.com` 3/3; **100+ pkt burst (`ping -c100 -i0.1 -s512`) + 2–3 min real traffic/video** leaves `tc -s qdisc show dev rmnet_mhi0` at **`backlog 0p`, `dropped 0`** | Any drop, DNS fail, or persistent `backlog > 0` |
| **G3** | **Wi-Fi ON → OFF cellular promotion** (1–2×) | Clean Wi-Fi disconnect (0 `qdf_wait` hang); `ctnet` becomes default route `< 10 s` & `ping` 5/5; 0 `mdm_errfatal`; 0 `power-up vote dropped`; MHI count unchanged | Any errfatal, vote drop, MHI drop, `0xffff`/`0x1001` |
| **G4** | **`ctnet` setup → teardown → rebuild** (N=2 via Wi-Fi toggle) | Teardown `< 2.0 s`; 0× 70 s RIL timeout; 0× 90 s `DataCallTimerExpiredMessage`; 0× `WDS rc=-3` / `0xffff` / `0x1001` / `DATA_STALL`; rebuild `ping` 5/5 & `backlog 0p`; IMS stays `CONNECTED` | Teardown `> 5 s` or any WDS timeout/rebuild fail |
| **G5** | **QMAP counter integrity** (Stage1b+) | `cat /sys/kernel/debug/fx3_rmnet_ctl/stats`: `tx_ctl_fallback==0`, `in_reset==0`, `rx_err==0`, `tx_err==0`, `tx_inband_ack == rx_dfc_ind + rx_end_marker`, `tx_inband_invalid == rx_dfc_ind_short` | Any `tx_ctl_fallback > 0` or broken identity |
| **G6** | **10-min stability soak** | After G1–G5, stay online 10 min (no reboot): `adb` responsive, MHI ≥ 28, `esoc0=running`, 0 errfatal/vote-drop/DATA_STALL, `rmnet_mhi0` `backlog 0p` | Modem offline, USB drop, or UL stall |

> **Anti-false-positive rule**: A 2-packet ping right after cold boot is **never** sufficient to declare G2 PASS (the 512-TRE UL ring only stalls after ~512 unconsumed UL packets).

---

## 3. Change Type → Mandatory Gates

| Change Area | Mandatory Gates |
|---|---|
| `fx3_rmnet_ctl.ko` | **G0 + G1 + G2 + G3 + G4 + G5 + G6** (full suite) |
| `fx3_mhi_net.ko` / `rmnet.ko` | **G0 + G1 + G2 + G4 + G6** |
| `qca_cld3_wlan.ko` / `WCNSS_qcom_cfg.ini` / `cnss2.ko` | **G0 + G1 + G3 + G6** (+ Wi-Fi connect/throughput) |
| `qcom_esoc.ko` / `mhi_pci_generic.ko` / `init.*modem*.rc` | **G0 + G1 + G2 + G3 + G6** (+ 1 controlled SSR if fixing warm-SSR) |
| Repacking `vendor.img` (camera/sensors/other non-modem `.ko`) | **G0 + G1 + G2** |
| `boot.img` (`msm_drm.ko` / audio / ramdisk) | **G1 + G2** (+ target subsystem test) |

---

## 4. Read-Only Device Health Check Script

Source of truth: [fx3-health-check.sh](fx3_device_analysis/bringup-20261207/tools/fx3-health-check.sh)
Run on device (100% read-only):

```sh
adb -s 7f95dee9 push fx3_device_analysis/bringup-20261207/tools/fx3-health-check.sh /data/local/tmp/
adb -s 7f95dee9 shell "chmod 0755 /data/local/tmp/fx3-health-check.sh && su -c 'sh /data/local/tmp/fx3-health-check.sh'"
```
