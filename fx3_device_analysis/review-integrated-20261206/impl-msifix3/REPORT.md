# `impl-msifix3`: `60-cnss2.ko` One-MSI 回退 + `00-pci-msm-drv.ko` MSI Bitmap 观测

**Status: offline build and full static ABI/CRC validation complete (`all_gates_pass: true`).**
**绝对不含任何强制 `msm_pcie_pm_control` 重训代码**（`has_msm_pcie_pm_control: false`）。未执行设备写入、刷写或 `git commit`。

## 1. 变更摘要

### `60-cnss2.ko`（`cnss2-msifix3.patch`，基线 `wifi-8b/work/wlan-src/platform/cnss2/`）
- **`pci_platform.h` (`!CONFIG_PCI_MSM`)**：
  - 保留 QCA6390 32-vector `cnss_qca6390_msi_cfg`（`MHI=3@0, CE=10@3, WAKE=1@13, DP=18@14`）。
  - 补齐 One-MSI 回退全套实现（与 `pci_qcom.c:18-35,478-515` 一致）：
    - `cnss_qca6390_one_msi_cfg`（`total_vectors=1`, `MHI/CE/WAKE/DP` 均 `num_vectors=1, base_vector=0`）
    - `cnss_pci_get_one_msi_assignment()`、`cnss_pci_fallback_one_msi()`、`cnss_pci_is_one_msi()`、`cnss_pci_get_one_msi_mhi_irq_array_size()`（返回 `3`）
  - `_cnss_pci_enumerate()` **与 `wifi-8b` 保持完全一致**，无任何 `msm_pcie_pm_control` 强制重训。
- **`pci.c` (`cnss_pci_probe`)**：
  - 保留 `if (IS_ENABLED(CONFIG_PCI_MSM)) cnss_pci_suspend_pwroff(pci_dev);`。
  - 在 `enable_bus` / `enable_msi` / `register_mhi` 失败及 `probe_done` 增加简洁 `pr_info` 里程碑日志。
- **构建参数**：追加 `CONFIG_ONE_MSI_VECTOR=y`（`platform/Kbuild:13` 已支持该开关，且 `!CONFIG_PCI_MSM` 下由 `pci_platform.h` 承载）。

### `00-pci-msm-drv.ko`（`pci-msm-obs.patch`，基线 `wifi-8/work/pci-msm/`）
- **`drivers/pci/controller/pci-msm-msi.c` (`msm_msi_irq_domain_alloc`, L382 `-ENOSPC` 分支)**：
  - 分配失败时打印 `MSI: ENOSPC dev=<dev> req=<nr_irqs> nr_virqs=<nr_virqs> bitmap=0x<hex>`，并遍历 `msi->clients` 打印所有已占向量的 `holder dev=<dev> nr_irqs=<n>`，用于实机 100% 证实 `pcieport 0000:00:00.0` 占用 bit 0。

## 2. 产物与校验（`validation.json` / `SHA256SUMS`）
- `60-cnss2.ko`: SHA-256 `df23156e696a474a4cd3df07c459c33db8d2e9cacadea8f68bf7c4ec1058b10a`
  - `vermagic`: `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
  - `module_layout`: `0x0222dd63`；导入 `325/325` 全匹配，0 未解析，0 CRC 冲突；导出与 `wifi-8b` 100% 一致；`has_msm_pcie_pm_control: false`。
- `00-pci-msm-drv.ko`: SHA-256 `22bac1f3278645a6bf1b011b657ec84336be73f93c9554bb9708a4bf2884d4ff`
  - `vermagic` / `module_layout` 同上；导入 `193/193` 全匹配；16/16 导出符号与 `wifi-8` 100% 一致。

## 3. 上机验证判据（`17-wifidt`，boot_completed 后按序加载）
1. `00-pci-msm-drv.ko` 观测输出：`MSI: ENOSPC dev=0000:01:00.0 req=32 nr_virqs=32 bitmap=0x00000001` 与 `MSI: holder dev=0000:00:00.0 nr_irqs=1`。
2. `60-cnss2.ko` 回退成功：`CNSS2: fallback to one MSI vector succeeded (num_vectors=1)`、`CNSS2: cnss_pci_probe succeeded for 0x1101 (one_msi=1)`、`Platform driver probed successfully.`，不再报 `-22` 与 `link is down`。
3. 随后加载 `90-qca_cld3_wlan.ko` 返回 `rc=0`（若进入固件下载阶段则看 MHI/QMI 日志）。
