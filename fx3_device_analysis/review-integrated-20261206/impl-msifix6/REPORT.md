# `impl-msifix6`: `00-pci-msm-drv.ko` Legacy Clock 8..10 兼容 + Root Port MSI 拦截

**Status: offline build and full static ABI/CRC validation complete (`all_gates_pass: true`).**
未执行设备写入、刷写或 `git commit`。**不含任何 `msm_pcie_pm_control` 强制重训代码**（`has_msm_pcie_pm_control: false`）。

## 1. 源码基线与版本溯源
- **`00-pci-msm-drv.ko` 源码基线**：`/home/bruce/kernel_build/fx3_device_analysis/review-wifi-20261205/wifi-8/work/pci-msm/`（包含 `legacy_contract` 逻辑的 `wifi-8` 归档工作树，外置目录未纳入独立 git 仓；本次补丁在 `/tmp/opencode/msifix6/pci-msm/` 隔离构建，完整 diff 见 `pci-msm-msifix6.patch`）。
- **`60-cnss2.ko` 复用声明**：直接字节级复用 `impl-msifix5/60-cnss2.ko`（SHA-256 `90130a15fe80fe3ef7f0f8ba76e9fd43c77fca2bda939955cd3df52458e22afb`，基线 `wifi-8b/work/wlan-src/platform/cnss2/`，未改动）。
- **内核树与工具链**：`wifi-8b/work/kernel-src`（`5.15.197-o-g5f6c469e916c-dirty`），`clang-r450784e`（`ARCH=arm64 LLVM=1 LLVM_IAS=1`），`llvm-strip --strip-debug`。

## 2. 变更摘要（`pci-msm-msifix6.patch`）
1. **`drivers/pci/controller/pci-msm.c` (`msm_pcie_get_clk`, L4314-4326)**：
   - `i < 8` 保持严格匹配 `pcie_<rc>_<suffix>` 不放宽；
   - `i >= 8` 同时接受裸名（`tbu_clk`、`phy_refgen_clk`、`ddrss_sf_tbu_clk`）和 stock 4.19 DT 的 `pcie_` 前缀名（`pcie_tbu_clk`、`pcie_phy_refgen_clk`、`pcie_ddrss_sf_tbu_clk`）；不匹配时打印实际时钟名与期望名并返回 `-EINVAL`。
2. **`drivers/pci/controller/pci-msm-msi.c`**：
   - 完整保留 `impl-msifix5` 的 `msm_msi_domain_prepare()` 打印请求者 `dev/devfn/pcie_type/nvec` 并对 `PCI_EXP_TYPE_ROOT_PORT` 返回 `-ENODEV`；
   - 保留 `msm_msi_irq_domain_alloc()` `-ENOSPC` 分支 `bitmap` + `holder` 打印。

## 3. 产物与校验（`validation.json` / `SHA256SUMS`）
- `00-pci-msm-drv.ko`：SHA-256 `a623bdaabc5de3ae9a27dcc136ed699a713b56fe2b0ee6d3152521a272e9f7dc`（`vermagic` 匹配，`module_layout=0x0222dd63`，`194/194` 导入全匹配，`16/16` 导出与 `wifi-8` 一致）。
- `60-cnss2.ko`：SHA-256 `90130a15fe80fe3ef7f0f8ba76e9fd43c77fca2bda939955cd3df52458e22afb`（未改动复用，`327/327` 导入全匹配，`has_msm_pcie_pm_control: false`）。
