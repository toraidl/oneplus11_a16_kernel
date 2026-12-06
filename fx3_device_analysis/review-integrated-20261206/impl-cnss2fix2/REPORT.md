# `60-cnss2.ko` RC Link Recovery + One-MSI Fallback + Probe Diagnostics (`impl-cnss2fix2`)

**Status: offline build and static ABI/CRC validation complete (`all_gates_pass: true`).**
No device write, module replacement, `boot.img` packing, or `git commit` was performed.

## Motivation (from `impl-cnss2fix/run-20261206`)
- `config-probe.txt` confirmed RC (`0000:00:00.0`) returned `ffffffff ffffffff 060400ff ffffffff` — the exact fingerprint of `msm_pcie_rd_conf` + `msm_pcie_oper_conf` (`pci-msm.c:3498/3515`) short-circuiting all config reads because `dev->cfg_access == false` or `dev->link_status != MSM_PCIE_LINK_ENABLED`.
- `boot18-gates.txt` showed `insmod 60-cnss2.ko` took 6 s (`09:31:21Z` → `09:31:27Z`), matching 4x `POWER_ON_RETRY_MAX_TIMES` (5.0 s sleep) after attempt #1 of `cnss_pci_probe()` failed and `cnss_power_off_device()` killed the link.

## Changes (`cnss2fix2.patch`, baseline `wifi-8b/work/wlan-src/platform/cnss2/`)
1. **`pci_platform.h` (`_cnss_pci_enumerate`)**:
   - Declared `extern int msm_pcie_pm_control(unsigned int pm_opt, u32 busnr, void *user, void *data, u32 options);` (matches `00-pci-msm-drv.ko` export CRC `0x632971a3`).
   - When `bus = pci_find_bus(rc_num, 0)` already exists (retry or manual `bind`), probes `PCI_VENDOR_ID` on `pci_get_slot(bus, 0)`. If `0xffff` (RC config gate locked), calls `msm_pcie_pm_control(SUSPEND, rc_num, rc_dev, NULL, LINKDOWN | FORCE_SUSP)` followed by `msm_pcie_pm_control(RESUME, rc_num, rc_dev, NULL, 0)` to retrain the link and restore `cfg_access=true` + `link_status=ENABLED`, logging `CNSS2: RC0 config locked (vid=0xffff); pm_control susp=%d res=%d`.
2. **`pci_platform.h` (MSI & One-MSI Fallback)**:
   - Kept QCA6390 32-vector `cnss_qca6390_msi_cfg` (`MHI=3, CE=10, WAKE=1, DP=18`).
   - Implemented `cnss_pci_get_one_msi_assignment()`, `cnss_pci_fallback_one_msi()`, `cnss_pci_is_one_msi()`, and `cnss_pci_get_one_msi_mhi_irq_array_size()` (matching `pci_qcom.c`) so 32-vector allocation failure cleanly falls back to 1-vector MSI instead of aborting `cnss_pci_probe()`.
3. **`pci.c` (`cnss_pci_probe`)**:
   - Kept `if (IS_ENABLED(CONFIG_PCI_MSM)) cnss_pci_suspend_pwroff(pci_dev);`.
   - Added concise `pr_info` milestones on failure of `cnss_pci_enable_bus`, `cnss_pci_enable_msi`, `cnss_pci_register_mhi`, and on `probe_done` (`CNSS2: cnss_pci_probe succeeded for 0x%x`).

## Artifact & Static Validation
- **Artifact**: `60-cnss2.ko` — SHA-256 `943f16cf6ac9a51810bf72c4f9d286659ac6debc431cd0a9125bab5cdc14524e`.
- **Patch**: `cnss2fix2.patch` — SHA-256 `d0f1e2fa09530d7e23f092d95353bee587368f71500222aafb89317e06f7e31b`.
- **Vermagic**: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`.
- **Key CRCs**: `module_layout` `0x0222dd63`, `msm_pcie_enumerate` `0x83a5a53a`, `msm_pcie_pm_control` `0x632971a3`, `pci_get_slot` `0x692ffb11`.
- **Full modversions check (`validation.json`)**: `328/328` imports resolved, `0` unresolved, `0` CRC mismatches (`all_gates_pass: true`).

## On-Device Verification Gates
1. Cold boot with `17-wifidt` + this `60-cnss2.ko` (or replace `/data/local/tmp/fx3mods/60-cnss2.ko` and reboot).
2. **Pass**: `dmesg` shows `CNSS2: cnss_pci_probe succeeded for 0x1101` + `Platform driver probed successfully.`; `b0000000.qcom,cnss-qca6390/driver -> cnss2`, `0000:01:00.0/driver -> cnss_pci`; `90-qca_cld3_wlan.ko` loads with `rc=0`.
3. **Diagnostic fallback**: If `cnss_pci_probe` still fails, `dmesg` will immediately print `CNSS2: cnss_pci_<step> failed ret=<err>` plus `pm_control susp=<r1> res=<r2>` on retry.
