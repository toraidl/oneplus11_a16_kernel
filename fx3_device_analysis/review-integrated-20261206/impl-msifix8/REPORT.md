# `impl-msifix8`: `60-cnss2.ko` 合成局部管理 MAC 并下发固件

**Status: offline build and full static ABI/CRC validation complete (`all_gates_pass: true`).**
未执行设备写入、刷写或 `git commit`。**不含任何 `msm_pcie_pm_control` 强制重训代码**（`has_msm_pcie_pm_control: false`）。

## 1. 源码基线与变更
- **基线**：`/tmp/opencode/msifix7/wlan-src/platform/cnss2/`（同 `impl-msifix5` `90130a15` 与 `impl-msifix7` `56f37624` 源码链，上游 `wifi-8b/work/wlan-src/platform/cnss2/`）。
- **唯一变更（`cnss2-msifix8-delta.patch`，仅 `main.c`）**：
  - 引入 `<linux/random.h>`。
  - `cnss_setup_dms_mac()`：保留 4 次 DMS 重试（~200 ms）；当 DMS 不支持或 4 次重试仍 `!plat_priv->dms.mac_valid` 时，用 `get_random_bytes()` 合成局部管理单播 MAC（首字节强制 `0x02`，后 5 字节随机），置 `plat_priv->dms.mac_valid = 1`，打印 `DMS MAC unavailable, synthesized local MAC %pM`，随后照常执行 `cnss_wlfw_wlan_mac_req_send_sync()` 并 `return 0`。
- **其余一字未改**：`pci_platform.h` 与 `pci.c` 完整保留 MSI 诊断、fallback-one-MSI、跳过 `cnss_pci_suspend_pwroff`，无 `msm_pcie_pm_control`。

## 2. 产物与校验（`validation.json` / `SHA256SUMS`）
- `60-cnss2.ko`：SHA-256 `f7e0bc181dd8eb2d11fd45a19000b3ce9a03f7f5ce25d3c1aac2a79fb7ce111b`
- `vermagic`：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
- `module_layout`：`0x0222dd63`；导入 `328/328` 全匹配（新增 `get_random_bytes`），0 未解析，0 CRC 冲突；导出与 `wifi-8b` 100% 一致；`has_msm_pcie_pm_control: false`。
- 配套 `00-pci-msm-drv.ko`：继续使用 `impl-msifix6/00-pci-msm-drv.ko`（`a623bdaa`）。
