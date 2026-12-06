# `impl-msifix5`: CNSS2 MSI/MSI-X 诊断+自适应分配 + `pci-msm` Root Port MSI 拦截

**Status: offline build and static ABI/CRC validation complete (`all_gates_pass: true`).**
**绝对不含任何 `msm_pcie_pm_control` 强制重训代码**（`has_msm_pcie_pm_control: false`）。未执行设备写入、刷写或 `git commit`。

## 1. 变更摘要

### `60-cnss2.ko`（`cnss2-msifix5.patch`，基线 `wifi-8b/work/wlan-src/platform/cnss2/`）
1. **调用 `pci_alloc_irq_vectors` 前全量诊断日志（`pci.c` `cnss_pci_enable_msi`）**：
   - 读原始 16-bit `PCI_MSI_FLAGS`，用 `CNSS2:` 前缀打印：`msi_vec`（`pci_msi_vec_count`）、`msix_vec`（`pci_msix_vec_count`）、`msi_cap`、`msix_cap`、`no_msi`、`msi_en`、`msix_en`、`pm_state`、`msi_flags=0x%04x`、`msi_dom=yes/no`。
2. **自适应分配策略（覆盖 a/b/c 三种情况）**：
   - 若 `msix_vec >= 32`：仅传 `PCI_IRQ_MSIX` 申请 32 向量；
   - 若 `msi_vec >= 32`：仅传 `PCI_IRQ_MSI` 申请 32 向量；
   - 否则传 `PCI_IRQ_MSI | PCI_IRQ_MSIX`，并打印 `CNSS2: alloc(32, flags=0x%x) ret=%d`。
   - 若 32 向量失败（含 `msi_vec < 32` 场景）：走 `cnss_pci_fallback_one_msi()`（`pci_platform.h`），调用 `pci_alloc_irq_vectors(pci_dev, 1, 1, PCI_IRQ_MSI | PCI_IRQ_MSIX)` 并强制 `pr_info("CNSS2: fallback one-MSI/MSI-X ret=%d\n", *num_vectors)`。
3. **保留跳过 `cnss_pci_suspend_pwroff`（`!CONFIG_PCI_MSM`）+ `enable_bus`/`enable_msi`/`register_mhi`/`probe_done` 日志**；无 `msm_pcie_pm_control`。

### `00-pci-msm-drv.ko`（`pci-msm-msifix5.patch`，基线 `wifi-8/work/pci-msm/`）
1. **`drivers/pci/controller/pci-msm-msi.c` (`msm_msi_domain_prepare`)**：
   - 对每个请求者打印 `MSI: prepare dev=<dev> devfn=0x<hex> pcie_type=<n> nvec=<n>`。
   - 若 `pci_pcie_type(pdev) == PCI_EXP_TYPE_ROOT_PORT`（`4`）：打印 `MSI: blocking root port <dev> (devfn=0x<hex>) from msm_msi pool` 并直接返回 **`-ENODEV`**（让 `pcieport` 退回 INTx，不占 32 向量池）。
2. **`msm_msi_irq_domain_alloc` (`-ENOSPC` 分支)**：保留 `MSI: ENOSPC` 打印 `bitmap` 与所有 `holder`。

## 2. 产物与校验（`validation.json` / `SHA256SUMS`）
- `60-cnss2.ko`：SHA-256 `90130a15fe80fe3ef7f0f8ba76e9fd43c77fca2bda939955cd3df52458e22afb`（`327/327` 导入全匹配，`module_layout=0x0222dd63`，导出与 `wifi-8b` 一致，`has_msm_pcie_pm_control: false`）。
- `00-pci-msm-drv.ko`：SHA-256 `edf00afc5b9a7f2a842f91f99cd59095d9997dbe75440cf7d2724441def7495c`（`194/194` 导入、`16/16` 导出全匹配，`module_layout=0x0222dd63`）。
