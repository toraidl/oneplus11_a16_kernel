# 60-cnss2.ko MSI & Probe-Poweroff Fix (`impl-cnss2fix`)

**Status: offline build and static ABI/symbol validation complete (`all_gates_pass: true`).**
No device operations, `boot.img` packing, or `git commit` were performed.

## Source Baseline & Build Environment
- **Baseline source**: `/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-8b/work/wlan-src/platform/cnss2/` (copied to `/tmp/opencode/cnss2fix/wlan-src/` for isolated out-of-repo build).
- **Baseline module**: `/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-8b/wifi-modules/60-cnss2.ko` (SHA-256 `cd158ade4ade4cb49804722d638e5adf8d2a814d744a56fdaf0f91e060ad7323`).
- **Kernel source**: `/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-8b/work/kernel-src` (`5.15.197-o-g5f6c469e916c-dirty`).
- **Toolchain**: `clang-r450784e` (`ARCH=arm64 LLVM=1`), `llvm-strip --strip-debug`.
- **Extra symvers**: `wifi-8/work/pci-msm/Module.symvers`, `wifi-8b/work/routeB-peer-providers.Module.symvers`.

## Changes (Strictly 2 Places)
See `cnss2fix.patch`:
1. `pci_platform.h` (`!CONFIG_PCI_MSM` branch, `cnss_pci_get_msi_assignment()`):
   - Added `static struct cnss_msi_config cnss_qca6390_msi_cfg __maybe_unused` with QCA6390's 32-vector table (`MHI=3@0`, `CE=10@3`, `WAKE=1@13`, `DP=18@14`, matching `pci_qcom.c`) and assigned `pci_priv->msi_config = &cnss_qca6390_msi_cfg;`, keeping signature and `return 0;` intact.
2. `pci.c` (`cnss_pci_probe()`, L7343):
   - Guarded `cnss_pci_suspend_pwroff(pci_dev);` with `if (IS_ENABLED(CONFIG_PCI_MSM))` so `!CONFIG_PCI_MSM` skips powering off the endpoint at the end of `cnss_pci_probe()`.

## Output & Static Validation
- **Artifact**: `60-cnss2.ko` (`1072128` bytes, SHA-256 `0e02d300ca2e45b1039bba3a96afe1e75a56649506aa636100ccf3dddae0723e`).
- **Vermagic**: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` (PASS).
- **`module_layout` CRC**: `0x0222dd63` (PASS).
- **Imports**: `323` -> `323` (`removed: 0`, `added: 0`, `crc_changed: 0`, `unresolved_modversions: 0`, `crc_mismatches: 0`).
- **Exports**: `66` -> `66` (`removed: 0`, `added: 0`, `crc_changed: 0`).
- **Undefined symbols (`nm -u`)**: `und_added: 0`, `und_removed: 0`.
- **Symbol table**: saved in `60-cnss2.readelf-s.txt`.

## Device Verification Criteria (for next runtime test)
1. `dmesg` shows `CNSS2: QCA6390 RC0 enumeration handoff returned 0` (no `msi_config is NULL!`, no `rc=134` / `0xffff`).
2. `dmesg` shows `Platform driver probed successfully.` and `/sys/bus/pci/devices/0000:01:00.0/driver` -> `cnss_pci`.
3. Loading `90-qca_cld3_wlan.ko` returns `rc=0`.
