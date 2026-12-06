# `boot33` 1ms `-EPERM` 根因定论与优先级行动清单（SM8250 / QCA6390）

## 1. `hdd_soc_probe → __hdd_soc_probe → hdd_wlan_startup` 前 5 个必经失败点

调用链：`hdd_soc_probe()`（`qcacld-3.0/core/hdd/src/wlan_hdd_driver_ops.c:774`）→ `__hdd_soc_probe()`（`L678`）：

| 顺序 | 文件:函数:行号 | 依赖项 | 失败表现与是否转 `-EPERM (-1)` |
|---|---|---|---|
| 1 | `wlan_hdd_driver_ops.c:__hdd_soc_probe:694` (`hdd_init_qdf_ctx`) | `dev`/`bdev`/QDF 上下文 | 返回 `-ENOMEM`/`-EINVAL` |
| 2 | `wlan_hdd_driver_ops.c:__hdd_soc_probe:698` (`hdd_init_dma_mask`) | PCI DMA mask | `QDF_STATUS_E_FAILURE` → `-EPERM` |
| 3 | **`wlan_hdd_driver_ops.c:__hdd_soc_probe:702` → `wlan_hdd_main.c:hdd_context_create:13324` (`cfg_parse(WLAN_INI_FILE)`)** | **`WCNSS_qcom_cfg.ini` 精确相对路径** | **头号真凶！实测 `strings 90-qca_cld3_wlan.ko` 确认 `WLAN_INI_FILE` 硬编码为 `wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini`！** 找不到文件 → `cfg_parse()` 返回 `QDF_STATUS_E_FAILURE` → `qdf_status_to_os_return()` default 映射为 **`-EPERM (-1)`**，耗时 < 1 ms |
| 4 | `wlan_hdd_driver_ops.c:__hdd_soc_probe:708` (`ucfg_dp_prealloc_init`) | `prealloc_disabled` / DP 内存池 | `QDF_STATUS_E_FAILURE` → `-EPERM` |
| 5 | `wlan_hdd_driver_ops.c:__hdd_soc_probe:716` → `wlan_hdd_main.c:hdd_wlan_startup:15904` (`hdd_wlan_start_modules` → `hif_open`/`cds_open`/`wma_open` → `hdd_wiphy_init:15919` → `hdd_initialize_mac_address:15925`) | `cnss_get_platform_cap`、MSI 分配、`force_wake`、`fwpath`/BDF/MAC | 任一子模块返 `QDF_STATUS_E_FAILURE` → `-EPERM` |

- **为何 `qdf_log_dump_at_kernel_enable=Y` 仍无 `hdd_err` 进 `dmesg`**：`qdf_trace.c:3827-3840` 中 `print_to_console()` 受 `#ifdef QDF_TRACE_PRINT_ENABLE` 宏保护；若编 `90-qca_cld3_wlan.ko` 时未开该宏，`print_to_console()` 为**编译期空宏**，日志只进 netlink (`wlan_log_to_user`)，`qdf_log_flush_timer_period` 单位为 **毫秒（ms）**（`qdf_trace.c:4653`，仅控制 netlink 刷出周期，不能让关闭 `QDF_TRACE_PRINT_ENABLE` 的模块输出到 `dmesg`）。

## 2. MHI 是否已进入 Mission Mode 及 `Failed to request force wake` 归因

- **结论：MHI 已经成功进入 Mission Mode！**
  - 铁证 1：`cnss: QMI WLFW service connected, state: 0x4c00011` — QMI WLFW 服务**只在 AMSS / Mission Mode 启动**，PBL/SBL 阶段绝不会上线。
  - 铁证 2：固件写出了 `/data/vendor/wifi/wlfw_cal_01.bin`（875 KB），证明主固件与校准已跑通、Linux 默认 `iommu-map` DMA 已工作。
  - 5.15 `drivers/bus/mhi/host/mhi_pm.c` 在未开 `dynamic_debug` 时不打印 `Device entered Mission mode`（只打 `Wait for device to enter SBL or Mission mode`）。
  - `142.883 Failed to request force wake` 出现在 `Failed to probe host driver, err = -1` **同一毫秒之后**，是 `cnss2` 收到 host probe 失败后进入 teardown/power-down 清理路径时的伴随报错，**不是原因**。
- **5.15 MHI 状态只读判别点**（`drivers/bus/mhi/host/debugfs.c:383-395`）：
  - `/sys/kernel/debug/mhi0/states`（含 `PM state`、`MHI state`、`EE` 字段）、`events`、`channels`、`devices`、`regdump`、`device_wake`、`timeout_ms`。
  - **判据**：`cat /sys/kernel/debug/mhi0/states` 见 `EE: MISSION MODE` + `MHI state: M0`（或 `M2`）即确认进入 Mission Mode；若为 `SBL`/`PBL`/`SYS_ERR` 则未进。

## 3. `Failed to send WLAN MAC ... err = 7` 定论（实际上是成功！）

- **不是错误码！** `cnss2/qmi.c:1466` 调用 `ret = qmi_txn_wait(&txn, QMI_WLFW_TIMEOUT_JF)`；在 5.15 `drivers/soc/qcom/qmi_interface.c:502-506` 中，`qmi_decode_message()` 返回**成功解码的字节数 `+7`**（`qmi_response_type_v01` 固定 7 字节）并赋给 `txn->result`。
- `qmi.c:1467` 仅判 `if (ret < 0)`，L1474 仅判 `if (resp.resp.result != QMI_RESULT_SUCCESS_V01)`（未触发，证明固件返回 `QMI_RESULT_SUCCESS_V01`！），随后 L1480 直接 `return ret`（即 **`+7`**）。
- `main.c` 中 `if (ret)` 把正数 `7` 误当错误打印。**合成 MAC 已成功下发给固件**，无需因此怀疑 MAC 路径（后续只需在 `qmi.c:1478` 成功分支加 `else ret = 0;` 消噪）。

## 4. 按优先级排序的解决方案清单

| 优先级 | 方案 | 改什么 | 预期现象 | 证伪判据 | 风险 |
|---|---|---|---|---|---|
| **P0（零重编，立即可试）** | **补齐 `WLAN_INI_FILE` 精确软链路径** | 在 `/odm/firmware` tmpfs 下建目录 `mkdir -p /odm/firmware/wlan/qca_cld/qca_cld3_wlan` 并软链 `WCNSS_qcom_cfg.ini`（以及 `wlan_mac.bin`）到 `/odm/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini`；加载 `90` 时同时传 `fwpath=/odm/firmware qdf_log_dump_at_kernel_enable=1 qdf_log_flush_timer_period=100` | `cfg_parse()` 立即通过，越过 1ms `-1`，进入 `hdd_wlan_start_modules` 并创建 `wlan0` | 若仍 1ms 返回 `-1` 且 `states` 正常，则排除 INI 缺失，进入 P1 | 极低（纯用户态软链） |
| **P1（若 P0 后仍 `-1`）** | **打开 `90-qca_cld3_wlan.ko` 内核直出日志或抓 netlink 日志** | 运行 `cnss_diag` / 读 netlink，或在重编 `90` 时加 `-DQDF_TRACE_PRINT_ENABLE` 让 `hdd_err` 直出 `dmesg` | `dmesg` 精确打出失败函数名与 `QDF_STATUS` | 无 | 低（仅诊断） |
| **P2（若进 `hif_open` 后报 DMA/IOVA 错）** | **在 `!CONFIG_PCI_MSM` 下补 `cnss_pci_init_smmu()`** | 移植 `cnss2/pci_qcom.c:577-616` 到 `pci_platform.h`（仅用通用内核 API：`of_parse_phandle`、`iommu_get_domain_for_dev`、`of_property_read_string`/`u32_array`，设 `pci_priv->iommu_domain`、`smmu_s1_enable=true`、`smmu_iova_start=0xa0000000`、`smmu_iova_len=0x10000000`） | `cnss_get_iommu_domain()` 返回有效域，`mhi_ctrl->iova_start/stop` 对齐 `0xa0000000..0xb0000000` | 若 `hif_open`/CE ring DMA 出现 SMMU fault 则此项必填 | 中（需验证 5.15 `iommu_set_fault_handler` 与 `fastmap` 兼容，先不挂 fault irq） |
| **P3（低，清理）** | **修 `qmi.c:1474-1480` 正数返回值** | `resp.resp.result == QMI_RESULT_SUCCESS_V01` 时置 `ret = 0` | 消除 `Failed to send WLAN MAC ... err = 7` 误报 | 无 | 极低 |
