# `impl-msifix7`: `60-cnss2.ko` DMS MAC 非致命容错补丁

**Status: offline build and full static ABI/CRC validation complete (`all_gates_pass: true`).**
未执行设备写入、刷写或 `git commit`。**不含任何 `msm_pcie_pm_control` 强制重训代码**（`has_msm_pcie_pm_control: false`）。

## 1. 源码基线与版本溯源
- **直接基线**：`/tmp/opencode/msifix5/wlan-src/platform/cnss2/`（即产出 `impl-msifix5/60-cnss2.ko` SHA-256 `90130a15fe80fe3ef7f0f8ba76e9fd43c77fca2bda939955cd3df52458e22afb` 的同一源码树，原始上游为 `fx3_device_analysis/review-wifi-20261205/wifi-8b/work/wlan-src/platform/cnss2/`）。
- **`pci_platform.h` 与 `pci.c` 一字未改**：完整保留 `impl-msifix5` 的全部 `CNSS2: pre-MSI` 诊断、自适应 MSI/MSI-X、fallback-one-MSI 及 `!CONFIG_PCI_MSM` 跳过 `cnss_pci_suspend_pwroff`。
- **工具链与内核树**：`wifi-8b/work/kernel-src`（`5.15.197-o-g5f6c469e916c-dirty`），`clang-r450784e`（`ARCH=arm64 LLVM=1 LLVM_IAS=1`），`CONFIG_ONE_MSI_VECTOR=y`，`llvm-strip --strip-debug`。

## 2. 唯一变更（`cnss2-msifix7-delta.patch`，`main.c`）
1. `main.c:85`：`CNSS_DMS_QMI_CONNECTION_WAIT_RETRY` 从 `200`（~10 s）降至 `4`（~200 ms）。
2. `main.c:1004-1026`（`cnss_setup_dms_mac()`）：
   - 当 `cfg && !cfg->dms_mac_addr_supported` 或 4 次重试后 `!plat_priv->dms.mac_valid` 时，打印 `DMS MAC unavailable, continuing without MAC` 并直接 `return 0`（移除 `CNSS_ASSERT(0)` 与 `return -EINVAL`），自动跳过 `cnss_wlfw_wlan_mac_req_send_sync`，让固件使用默认 MAC。

## 3. 产物与校验（`validation.json` / `SHA256SUMS`）
- `60-cnss2.ko`：SHA-256 `56f37624b96dc617ee58c4153106c7eab26ccaa29aff48e37eedecedc7023c0d`
- `vermagic`：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- `module_layout`：`0x0222dd63`；导入 `327/327` 全匹配，0 未解析，0 CRC 冲突；导出与 `wifi-8b` 100% 一致；`has_msm_pcie_pm_control: false`。
- 配套 `00-pci-msm-drv.ko`：继续使用 `impl-msifix6/00-pci-msm-drv.ko`（`a623bdaa`）。
