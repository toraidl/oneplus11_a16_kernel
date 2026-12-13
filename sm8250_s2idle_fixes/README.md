# SM8250 Linux 5.15 `s2idle` Freeze & Deep-Sleep Root-Cause Fixes

Universal fixes for `s2idle` sleep/wake hard-lockups and standby wakeup storms on Qualcomm SM8250 (Kona) devices with QCA6390 Wi-Fi (verified live on OnePlus 8T `kebab` / `KB2000`, packaged for direct flash on both OnePlus 8T and OPPO Find X3 `OP4E5D` / `PEDM00`).

## Root Causes Eliminated

1. **Unconditional `arm_smmu_device_reset()` on every `s2idle` resume (`patches/0001-iommu-arm-smmu-skip-device-reset-when-retention-intact.patch`)**
   - `arm_smmu_pm_resume_common()` unconditionally re-programmed all SMR/S2CR/CB registers and issued `TLBIALL` + `sCR0` writes on every `s2idle` resume even when QCOM hardware retained register state (`CLIENTPD == 0`), racing with active PCIe DMA/MSI and occasionally locking up in `sCR0`.
   - **Fix**: Check `ARM_SMMU_GR0_sCR0 & ARM_SMMU_sCR0_CLIENTPD`; skip `arm_smmu_device_reset()` when retention is intact.

2. **QCA6390 PCIe D3hot / MHI M3 / `wlan_hdd_bus_resume` hang (`sm8250_cnss_s2idle_fix/` + `patches/0002-qcacld-3.0-add-sm8250-skip-bus-pm-module-param.patch`)**
   - Under `CONFIG_PCI_MSM=n` (`pci_msm_drv`), `cnss_pci_suspend_bus()` / `cnss_pci_resume_bus()` and repeated `wlan_hdd_bus_suspend()` <-> `wlan_hdd_bus_resume()` WMI PDEV handshakes + CE IRQ toggling sporadically hang with userspace frozen (`Received PDEV resume event` never arrives).
   - **Fix**: Keep QCA6390 (`0x17cb:0x1101`) PCIe RC0 in L0 (`cnss_wlan_pm_control(dev, true)` -> `disable_pc=1`), hold MHI in M0 (`cnss_pci_force_wake_request`), and clear `cnss2` `driver_ops` suspend/resume/noirq callbacks once `qca_cld3_wlan` is ready (`sm8250_cnss_s2idle_fix.ko`).

3. **Wi-Fi suspend config (`WCNSS_qcom_cfg.sm8250-s2idle.snippet.ini`)**
   - Set `gEnableLpassSupport=0`, `gSuspendMode=2`, `gRuntimePM=0` in `WCNSS_qcom_cfg.ini` (`gEnableLpassSupport=0` avoids LPASS WoW hangs, `gRuntimePM=0` disables runtime PM transitions during `s2idle`, and `gSuspendMode=2` keeps `wiphy->wowlan` registered so `wiphy_suspend()` does not disconnect Wi-Fi via `cfg80211_leave_all()` on every `s2idle` entry).

4. **Bluetooth UART wakeup IRQ storm (`sm8250_bt_wakeup_fix/`)**
   - `msm_geni_serial` (`compatible = "qcom,msm-geni-serial-hs"`) arms its BT wakeup IRQ (`IRQ 459` on `kebab`, `IRQ 452` on Find X3) on every `s2idle` entry, firing ~50–100 ms into sleep and waking AP ~2–4 times/sec.
   - **Fix**: Universal DT auto-discovery (`of_irq_get(np, 1)`) + `.suspend_late` / `.resume_early` PM hooks running before `suspend_device_irqs()` to symmetrically suppress/restore `irq_set_irq_wake` and clear pending state without reloading `msm_geni_serial` or disturbing Bluetooth HAL. Reduced `hs_uart_wakeup` to **0**.

5. **Missing SLPI `smp2p_sleepstate` driver (`smp2p_sleepstate/`)**
   - `soc:qcom,smp2p_sleepstate` (`compatible = "qcom,smp2p-sleepstate"`) had `NO_DRIVER_BOUND` on both `kebab` and Find X3, so SLPI never received `AP_SUSPEND` notifications and woke AP every **200 ms** via `glink-native-slpi` / `qrtr_ws`.
   - **Fix**: Built and baked `smp2p_sleepstate.ko` into `/vendor/lib/modules/5.15/` and loaded in `on post-fs`. Reduced SLPI `qrtr_ws` wakeups to **0**.

6. **SDX55M `fx3_mhi_net.ko` PM notifier (`PM_SUSPEND_PREPARE` / `PM_POST_SUSPEND`)**
   - Releases `mhi_device_put()` during system suspend and re-acquires `mhi_device_get()` on resume so `0002:01:00.0` (`mhi-pci-generic`) enters M3 cleanly without `-EBUSY`.

7. **Camera OIS `LC898124` fix (`patches/0003-cam-ois-lc898124-sm8250-fix.patch`)**
   - Baked into `kebab` `vendor` `camera.ko` (preserves Find X3 `camera.ko` untouched in Find X3 `vendor`).

## Live Verification Summary (`kebab`, 2026-12-13)

- **Stability**: **5,926 consecutive `s2idle` cycles** with 0 freezes, 0 reboots, empty `/sys/power/wake_lock`, `wlan0` UP (0% ping loss), Bluetooth operational.
- **Deep Sleep Efficiency** (`smp2p_sleepstate.ko` + `sm8250_bt_wakeup_fix.ko` active): `hs_uart_wakeup = 0`, `glink-native-slpi / qrtr_ws = 0`, `failed_suspend` delta = `0`, wakeup rate dropped **~98.8%** (`~163/min -> ~2/min`), continuous `s2idle` stretches reached **20.2s–26.8s** (waking only on `pm8xxx_rtc_alarm`).

## Dual-Device Direct-Flash Baseline (2026-12-13, Zero KSU Modules Required)

Built and Gate-G0 verified by `pack-baseline-20261213/pack_sm8250_s2idle_baselines.py` (manifest in `pack-baseline-20261213/manifest-20261213.json`):

| Device | Partition | Output Image (`out/sm8250-s2idle-baseline-20261213/`) | SHA256 |
|---|---|---|---|
| OnePlus 8T (`kebab`) | `boot` | `boot-kebab-5.15-s2idle-20261213.img` | `0b163cca83f1f4470f9ed1175a6b10a2916f12dbd9b3c0cd02f63f41e140f879` |
| OnePlus 8T (`kebab`) | `vendor` | `vendor-kebab-5.15-s2idle-20261213.img` | `a873a324dad877f929ade390b3f9ad96ad54051a0215700d3d7e0af0a0c7444a` |
| OPPO Find X3 (`OP4E5D`) | `boot` | `boot-fx3-5.15-s2idle-20261213.img` | `c38a9476ba47fb558c7b89aa1093ff8fedb7f3055cff3f3940d83c4743877cf3` |
| OPPO Find X3 (`OP4E5D`) | `vendor` | `vendor-fx3-5.15-s2idle-20261213.img` | `ce17541ee1990126c918c2cab242bd77c63f82eae35ad760e108c4fee163a7ba` |
