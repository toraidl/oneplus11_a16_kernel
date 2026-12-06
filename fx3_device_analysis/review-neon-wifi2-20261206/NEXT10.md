# `impl-msifix8` 交付与上机判据（SM8250 / QCA6390）

## 1. 交付摘要
- **产物**：`fx3_device_analysis/review-integrated-20261206/impl-msifix8/60-cnss2.ko`
  - SHA-256：`f7e0bc181dd8eb2d11fd45a19000b3ce9a03f7f5ce25d3c1aac2a79fb7ce111b`
  - 变更：仅改 `main.c` `cnss_setup_dms_mac()`——DMS 4 次重试不可用时合成 `02:xx:xx:xx:xx:xx` 局部管理 MAC，置 `mac_valid=1`，打印 `%pM`，照常调用 `cnss_wlfw_wlan_mac_req_send_sync()` 并 `return 0`。
  - 校验：`328/328` 导入全匹配，`module_layout=0x0222dd63`，导出与 `wifi-8b` 一致，`has_msm_pcie_pm_control: false`。

## 2. 上机判据（`17-wifidt` + `impl-msifix6/00-pci-msm-drv.ko` `a623bdaa`）

- **通过判据**：
  1. `dmesg` 出现 `cnss: DMS MAC unavailable, synthesized local MAC 02:xx:xx:xx:xx:xx`，且无 `Failed to send WLAN MAC` 错误。
  2. 不再出现 `Failed to probe host driver, err = -1` 与 `QMI WLFW service disconnected`；`wlan0` 创建成功（`ip link show wlan0` 可见）。
- **若仍报 `Failed to probe host driver, err = -1`（`-EPERM`）的来源与排查点**：
  - `cnss2/pci.c:2793-2797`（`cnss_pci_call_driver_probe()`）直接转发 `ret = pci_priv->driver_ops->probe(pci_dev, pci_device_id)` 的返回值，**`cnss2` 自身不产生 `-1`**。
  - `-1`（`-EPERM`）来自 **`90-qca_cld3_wlan.ko`** 的 `pld_pcie_probe()` → `hdd_soc_probe()`（`qdf_status_to_os_return(QDF_STATUS_E_FAILURE) == -EPERM`）。1 ms 内即返回 `-1` 的常见点：
    1. **INI/CFG 缺失或路径不对**：`WCNSS_qcom_cfg.ini` 未放到 `/vendor/firmware/wlan/qca_cld/qca6390/` 或 `/odm/firmware/wlan/qca_cld/`（`hdd_cfg_get_global_config` / `request_firmware` 失败）。
    2. **CNSS2 平台能力/SMMU/PCI 信息查询失败**：`cnss_get_platform_cap()` / `cnss_get_soc_info()` / `cnss_get_user_msi_assignment()` 返回非 0 或 `msi_ep_base_data` / BAR 映射未满足 `hif_pci_open()`。
    3. **紧随其后的 `Failed to request force wake`**：`cnss_pci_force_wake_get()` 失败（若 `qca_cld3_wlan` 调 `pld_force_wake_request`）。
  - **排查命令**：加载 `90` 时加 `qdf_log_dump_at_kernel_enable=1`，直接抓 `Failed to probe host driver` 前 15 行 `qca_cld3_wlan:` / `wlan:` 报错行即可定死具体子函数。
