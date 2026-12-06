# 00-pci-msm-drv.ko Legacy Clock Prefix Fix Report

## 1. Root Cause & Code Change
- **Target source**: `fx3_device_analysis/review-wifi-20261205/wifi-8/work/pci-msm/drivers/pci/controller/pci-msm.c` (copied to `/tmp/opencode/pci-msm` for isolated out-of-tree build; original `wifi-8/work/pci-msm` left untouched).
- **Defect**: In `msm_pcie_get_clk()` (lines 4314-4326), the `i >= 8` branch formatted `legacy_suffixes[i]` (`"tbu_clk"`, `"phy_refgen_clk"`, `"ddrss_sf_tbu_clk"`) with `"%s"` instead of `"pcie_%s"`, causing `strcmp(bulk_clks[i].id, legacy_name)` to fail with `-EINVAL` (`-22`) against DT clock names `"pcie_tbu_clk"`, `"pcie_phy_refgen_clk"`, `"pcie_ddrss_sf_tbu_clk"`.
- **Fix** ([pci-msm-legacy-clk-prefix.patch](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/pci-msm-legacy-clk-prefix.patch)):
  - Line 4319: changed `snprintf(legacy_name, sizeof(legacy_name), "%s", legacy_suffixes[i]);` to `snprintf(legacy_name, sizeof(legacy_name), "pcie_%s", legacy_suffixes[i]);`.
  - Audited the rest of `msm_pcie_get_clk()` loop: no other `snprintf` or missing-prefix pattern exists in the loop.

## 2. Build & Artifact
- **Build command**: `make -C .kernel-sources/e5-src O=fx3_device_analysis/review-wifi-20261205/wifi-5/work/kernel-out M=/tmp/opencode/pci-msm ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- CONFIG_PCI_MSM=m KCFLAGS=-DCONFIG_PCI_MSM_MODULE=1 modules`
- **Output**: [00-pci-msm-drv.ko](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/00-pci-msm-drv.ko)
  - SHA256: `dbca1e475f0094abf7b5d129450cced03c4bc63955c375c757ac9a5ee6bab262`
  - Size: `1448688` bytes
- **Baseline**: `150cdc647ee68b69528837650f0840d6542cc1f04203ae9662f1ae1285891496` (`1449224` bytes)

## 3. Offline Validation Summary
| Gate | Expected | Actual | Result |
|---|---|---|---|
| `vermagic` | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` | Exact match | PASS |
| `module_layout` CRC | `0x0222dd63` | `0x0222dd63` | PASS |
| `msm_pcie_enumerate` export CRC | `0x83a5a53a` | `0x83a5a53a` | PASS |
| Imports diff (`--show-modversions`) | 0 unexpected changes | 0 diff lines vs baseline | PASS |
| Exports diff (`--show-exports`) | 0 unexpected changes | 0 diff lines vs baseline | PASS |
| Unresolved symbols (`readelf -sW`) | 0 missing in symvers | 192 UND, 0 diff vs baseline, 0 missing | PASS |
| Format string in `.ko` | `pcie_%s` present | `pcie_%s`, `pcie_%u_%s` | PASS |

## 4. Evidence Files
- [validation.json](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/validation.json)
- [SHA256SUMS](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/SHA256SUMS)
- [logs/host-build.log](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/logs/host-build.log)
- [logs/readelf-s.txt](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/logs/readelf-s.txt)
- [logs/new-modversions.txt](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/logs/new-modversions.txt)
- [logs/new-exports.txt](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/logs/new-exports.txt)
- [logs/diff-modversions.txt](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/logs/diff-modversions.txt)
- [logs/diff-exports.txt](file:///home/bruce/kernel_build/fx3_device_analysis/review-integrated-20261206/impl-pciefix/logs/diff-exports.txt)
