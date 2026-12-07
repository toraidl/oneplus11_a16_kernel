# S7a — Stopped on Anomaly: Device Offline Before `qmi_ipa_probe` Ran

**Timestamp:** 2026-12-07 ~18:05 CST

## What happened
1. Compiled minimal userspace QRTR `QMI_IPA` probe (`s7a-qmi-ipa-probe.c`, targeting `QMI_IPA_INDICATION_REGISTER_REQ_V01 = 0x0020` and `QMI_IPA_INIT_MODEM_DRIVER_REQ_V01 = 0x0021` on Node 3 Port 17) with NDK `aarch64-linux-android30-clang` — compiled cleanly with zero warnings.
2. Attempted `adb -s 7f95dee9 push /tmp/qmi_ipa_probe /data/local/tmp/mdm/qmi_ipa_probe` — failed immediately with:
   `adb: error: failed to get feature set: device '7f95dee9' not found`
   **The probe was never pushed and never executed on the device.**
3. Host connectivity checks:
   - `adb devices -l`: `7f95dee9` absent; `192.168.2.169:5555 offline`.
   - `lsusb | grep -iE 'qualcomm|oppo|oneplus|google|android|05c6|22d9|18d1'`: empty (no ADB, fastboot, or EDL USB device).
   - `ping -c 1 -W 2 192.168.2.169`: 100% packet loss.
   - `fastboot devices`: empty.

## Interpretation
The device went offline during the idle window after `s6p` (all S6 commands were strictly read-only) and **before** any S7 action touched the device. Possible causes:
- Physical USB disconnect / power-off, OR
- An unprovoked hang/panic/suspend failure ~15–20 minutes into the live AMSS session (e.g. system suspend with `mhi_pci_generic` `mhi_pci_suspend()` / `mhi_pm_suspend()` while `mhi1` was in AMSS, or modem/PMIC watchdog).

## Action taken
Stopped immediately per hard rules (no blind retries). Preserved compiled probe source at `s7a-qmi-ipa-probe.c`.

## Next step once device is recovered
1. Check/confirm physical USB connection or reboot the phone; if it hung/panicked, dump `/dev/block/sdf17` (`opporeserve5`) immediately after boot to see whether `mhi_pci_suspend()` (triggered on idle screen-off suspend!) or something else caused the drop.
2. Bring up AMSS cleanly (S1 → S2 → S3, keeping screen awake / `svc power stayon true`) and run `s7a-qmi-ipa-probe` against Node 3 Port 17 (`service=49`).
