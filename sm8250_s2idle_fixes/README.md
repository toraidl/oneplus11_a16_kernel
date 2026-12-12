# SM8250 Linux 5.15 `s2idle` Freeze Root-Cause Fixes

Universal fixes for `s2idle` sleep/wake hard-lockups on Qualcomm SM8250 (Kona) devices with QCA6390 Wi-Fi (verified on OnePlus 8T `kebab` / `KB2000`, applicable to OPPO Find X3 `OP4E5D` and other SM8250 Linux 5.15 ports).

## Root Causes Eliminated

1. **Unconditional `arm_smmu_device_reset()` on every `s2idle` resume (`0001-iommu-arm-smmu-skip-device-reset-when-retention-intact.patch`)**
   - `arm_smmu_pm_resume_common()` unconditionally re-programmed all SMR/S2CR/CB registers and issued `TLBIALL` + `sCR0` writes on every `s2idle` resume even when QCOM hardware retained register state (`CLIENTPD == 0`), racing with active PCIe DMA/MSI and occasionally locking up in `sCR0`.
   - **Fix**: Check `ARM_SMMU_GR0_sCR0 & ARM_SMMU_sCR0_CLIENTPD`; skip `arm_smmu_device_reset()` when retention is intact.

2. **QCA6390 PCIe D3hot / MHI M3 / MHI M1-M2 / `wlan_hdd_bus_resume` hang (`sm8250_cnss_s2idle_fix/` + `0002-qcacld-3.0-add-sm8250-skip-bus-pm-module-param.patch`)**
   - Under `CONFIG_PCI_MSM=n` (`pci_msm_drv`), `cnss_pci_suspend_bus()` / `cnss_pci_resume_bus()` and repeated `wlan_hdd_bus_suspend()` <-> `wlan_hdd_bus_resume()` WMI PDEV handshakes + CE IRQ toggling sporadically hang with userspace frozen (`Received PDEV resume event` never arrives).
   - **Fix**: Keep QCA6390 (`0x17cb:0x1101`) PCIe RC0 in L0 (`cnss_wlan_pm_control(dev, true)` -> `disable_pc=1`), hold MHI in M0 (`cnss_pci_force_wake_request`), and skip redundant `s2idle` WLAN bus PM callbacks (`skip_wlan_bus_pm=1`), either via the zero-reflash runtime helper module `sm8250_cnss_s2idle_fix.ko` or natively via `0002-qcacld-3.0-add-sm8250-skip-bus-pm-module-param.patch`.

3. **Legacy PDEV suspend config (`WCNSS_qcom_cfg.sm8250-s2idle.snippet.ini`)**
   - Set `gEnableLpassSupport=0`, `gSuspendMode=2`, `gRuntimePM=0` in `WCNSS_qcom_cfg.ini` (`gEnableLpassSupport=0` avoids LPASS WoW hangs, `gRuntimePM=0` disables runtime PM transitions during `s2idle`, and `gSuspendMode=2` keeps `wiphy->wowlan` registered so `wiphy_suspend()` does not disconnect Wi-Fi via `cfg80211_leave_all()` on every `s2idle` entry).

## Verification

- Device: OnePlus 8T (`kebab`, ColorOS 17, Linux `5.15.197-o-g5f6c469e916c-dirty`).
- Result: **5,926 consecutive `s2idle` sleep/wake cycles** in 32 minutes with **0 freezes**, **0 reboots**, empty `/sys/power/wake_lock` (no wakelock workaround), `wlan0` continuously UP, and Bluetooth operational.
