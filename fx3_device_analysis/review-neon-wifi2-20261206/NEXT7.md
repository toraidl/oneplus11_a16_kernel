# `impl-msifix6` 交付与上机判据（SM8250 / QCA6390）

## 1. 变更与基线
- **根因**：`wifi-8/work/pci-msm/drivers/pci/controller/pci-msm.c:4314-4326` 的 `msm_pcie_get_clk()` 在 `i >= 8` 只认裸名 `tbu_clk`/`phy_refgen_clk`/`ddrss_sf_tbu_clk`，而 stock 4.19 DT 写的是 `pcie_tbu_clk`/`pcie_phy_refgen_clk`/`pcie_ddrss_sf_tbu_clk`，致 RC0 probe `-EINVAL`、`drv_ready=false`、`cnss2` 枚举返回 `-517`。
- **修复**：`i < 8` 严格检查不变；`i >= 8` 同时接受裸名和 `pcie_` 前缀名（失败时打印实际时钟名）；保留 `msm_msi_domain_prepare()` 对 `PCI_EXP_TYPE_ROOT_PORT` 返回 `-ENODEV` 与日志，以及 `-ENOSPC` bitmap/holder 日志。
- **产物（`fx3_device_analysis/review-integrated-20261206/impl-msifix6/`，`all_gates_pass: true`）**：
  - `00-pci-msm-drv.ko`：SHA-256 `a623bdaabc5de3ae9a27dcc136ed699a713b56fe2b0ee6d3152521a272e9f7dc`（基线 `wifi-8/work/pci-msm/`，`194/194` 导入、`16/16` 导出全匹配）。
  - `60-cnss2.ko`：SHA-256 `90130a15fe80fe3ef7f0f8ba76e9fd43c77fca2bda939955cd3df52458e22afb`（字节级复用 `impl-msifix5`，未改动，无 `msm_pcie_pm_control` 强制重训）。

## 2. 上机判据（`17-wifidt`，boot_completed 后加载）

1. **`00-pci-msm-drv` 平台 probe 通过**：
   - **成功**：`dmesg` 出现 `RC0 will be enumerated by client or endpoint`（无 `legacy clock ... has unexpected name`、无 `probe of 1c00000.qcom,pcie failed with error -22`）。
   - **失败**：若仍报 `-EINVAL`，直接提取新的 `RC0 legacy clock <i > has unexpected name '<actual>' ...` 或 `legacy frequency vector` 原文。
2. **RC0 枚举 + Root Port MSI 拦截**：
   - **成功**：见 `CNSS2: QCA6390 RC0 enumeration handoff returned 0`（不再 `-517`）；`MSI: prepare dev=0000:00:00.0 ... pcie_type=4` → `MSI: blocking root port 0000:00:00.0`（或若无此行且 `pcieport` 仍报 IRQ 485，则证实 485 为 INTx）。
3. **CNSS2 MSI/MSI-X 诊断与 probe 越过 MSI**：
   - **必见**：`CNSS2: pre-MSI msi_vec=... msix_vec=... msi_cap=... msix_cap=... msi_flags=0x... msi_dom=...` 以及 `CNSS2: alloc(32, ...)` / `CNSS2: fallback one-MSI/MSI-X ret=...`。
   - **通过**：见 `CNSS2: cnss_pci_probe succeeded for 0x1101 (one_msi=0/1)` + `Platform driver probed successfully.`，无 `-22`/断链；随后 `90-qca_cld3_wlan.ko` 返回 `rc=0`。
