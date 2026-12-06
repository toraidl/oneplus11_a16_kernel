# `90-qca_cld3_wlan.ko` 静默死锁分析与诊断加载方案（SM8250 / QCA6390）

## 1. `201.447 cnss: PCI link is already resumed` 之后的 5 个阻塞/死锁点

调用链：`hdd_module_init()` (`wlan_hdd_main.c:18859`) → `wlan_hdd_register_driver()` (`L18415`) → `pld_init()` (`L18495`) → `cnss_wlan_register_driver()` (`cnss2/pci.c:3541`) → `cnss_driver_event_post(REGISTER_DRIVER, CNSS_EVENT_SYNC_UNKILLABLE)` (`pci.c:3640`) → `event_wq` 执行 `cnss_pci_register_driver_hdlr()` (`pci.c:3699`) → `cnss_qca6290_powerup()` (`pci.c:3134`) → `cnss_resume_pci_link()` (`pci.c:3163` → `L1458` 打印 `PCI link is already resumed`)。

| 顺序 | 文件:函数:行号 | 行为 | 是否无超时 / 死锁风险 |
|---|---|---|---|
| 1 | `cnss2/pci.c:cnss_qca6290_powerup:3197` → `cnss_pci_set_wlaon_pwr_ctrl:2457` → `cnss_pci_reg_read:1026` | 首次对 BAR0 做窗口切换 + `readl_relaxed(WLAON_QFPROM_PWR_CTRL_REG)` | **高危（硬件挂死）**：DT 开启了 `qcom,set-wlaon-pwr-ctrl`，若 BAR0 outbound iATU 未就绪或写窗触发 NOC 挂起，整机静默死锁（无 Call trace） |
| 2 | `cnss2/pci.c:cnss_pci_start_mhi:2349` → `cnss_pci_set_mhi_state:2041` (`mhi_prepare_for_power_up`) | 分配 MHI ring DMA 缓冲、准备 MHI 控制器 | 中危：若 SMMU/DMA 映射异常可报错或挂起 |
| 3 | `cnss2/pci.c:cnss_pci_start_mhi:2361` (`cnss_pci_store_qrtr_node_id`) | 单卡分支 (`L2323`) 直接 `return 0` | 无风险 |
| 4 | `cnss2/pci.c:cnss_pci_start_mhi:2373` → `cnss_pci_set_mhi_state:2048` (`mhi_sync_power_up`) | 同步加载 `amss20.bin` 并写 MHI doorbell 等进入 M0（`timeout_ms *= 6`，最长 60 s） | **高危（硬件挂死/长阻塞）**：`!CONFIG_PCI_MSM` 下 `cnss_pci_init_smmu` 为空 stub，端点 DMA 访问未映射物理地址可致 SMMU/NOC 挂死 |
| 5 | `cnss2/main.c:cnss_driver_event_post:1284-1285` | `wait_for_completion(&event->complete)`（`CNSS_EVENT_SYNC_UNKILLABLE`） | **无超时、不可 Ctrl-C**：只要 `event_wq` 不返回，`insmod` 永久 `D` 态（但本身不会让其他 shell 死锁） |

## 2. 最可能根因与可证伪判据

- **最可能**：**#1（`cnss_pci_set_wlaon_pwr_ctrl` 首次 BAR0 窗口 MMIO 读触发 PCIe/NOC 总线挂死）或 #4（`mhi_sync_power_up` 写 MHI 寄存器/DMA 触发 NOC 挂死）**。因为单纯的软件 `wait_for_completion` 只会阻塞 `insmod` 所在进程，不会导致整机所有 shell 均无响应且无 Call trace。
- **可证伪判据（下次上机，开 `dynamic_debug` 后用 `insmod ... &` 后台加载）**：
  - 停在 `PCI link is already resumed` 后**连 `Setting MHI state: INIT` 都没出现**且整机死锁 → **定死 #1（`cnss_pci_set_wlaon_pwr_ctrl` BAR0 访问）**。
  - 出现 `Setting MHI state: INIT` / `POWER_ON` 后整机死锁 → **定死 #4（`mhi_sync_power_up` 寄存器/DMA）**。
  - `insmod` 卡住但**新开 adb shell 仍有响应**，且 `/proc/<pid>/wchan` 为 `wait_for_completion` → **定死软件阻塞**，直接读 `kworker`（`cnss_driver_event`）的 `/proc/<tid>/stack`。

## 3. 能产出详细日志的加载方式与参数

- **`60-cnss2.ko`**：无 `module_param`（`modinfo -p` 为空），日志走 **`dynamic_debug`** 与 **`debugfs`**（`/sys/kernel/debug/cnss/`）：
  ```sh
  # 1) 打开 cnss2 + mhi 的全部 dynamic_debug 输出到 kmsg
  echo 'module cnss2 +p' > /sys/kernel/debug/dynamic_debug/control
  echo 'module mhi +p'   > /sys/kernel/debug/dynamic_debug/control
  echo 8 > /proc/sys/kernel/printk
  # 2) （可选）加载 90 前先单测读 1 次 BAR0 或看 quirks：
  cat /sys/kernel/debug/cnss/control_params 2>/dev/null
  # 3) 后台加载 qcacld，打开内核态日志直出（90-qca_cld3_wlan.ko 实际支持的 module_param）：
  insmod /data/local/tmp/fx3mods/90-qca_cld3_wlan.ko qdf_log_dump_at_kernel_enable=1 &
  ```
- **`90-qca_cld3_wlan.ko` 实测可用 `modinfo -p` 参数**：`qdf_log_dump_at_kernel_enable=1`（bool，日志直出 dmesg）、`qdf_log_flush_timer_period`、`prealloc_disabled`、`country_code`、`enable_11d`、`enable_dfs_chan_scan`（无 `con_mode` 参数）。
- **加载顺序**：`00-pci-msm-drv` → `05-cfg80211` → `10-qrtr-mhi` → `20-cnss_prealloc` → `30-cnss_utils` → `40-cnss_plat_ipc_qmi_svc` → `45-wlan_firmware_service` → `50-cnss_nl` → `60-cnss2` →（开启 `dynamic_debug` 后）`90-qca_cld3_wlan.ko qdf_log_dump_at_kernel_enable=1`。

## 4. QCA6390 必备固件文件与本机核对目录

- **CNSS2 / MHI / QMI 阶段（`cnss2/pci.c:48-55`, `qmi.c:23-39`）**：
  - `amss20.bin`（QCA6390 v2 主固件，MHI PBL/SBL 阶段首需；fallback `amss.bin`）
  - `m3.bin`（PHY M3 固件）
  - `bdwlan.elf` / `bdwlan.e*` 或 `bdwlan.bin` / `bdwlan.b*`（Board Data File）
  - `regdb.bin`（Regulatory DB）
  - `aux_ucode.elf`（辅助微码，可选门禁）
- **qcacld-3.0 阶段**：`WCNSS_qcom_cfg.ini`、`wlan_mac.bin`、`Data.msc`（若启用）。
- **本机一键核对命令**：
  ```sh
  ls -la /vendor/firmware_mnt/image/qca6390/ /vendor/firmware/wlan/qca_cld/qca6390/ /vendor/firmware/wlan/qca_cld/ /vendor/firmware/amss20.bin /vendor/firmware/m3.bin /vendor/firmware/bdwlan* /vendor/firmware/regdb.bin 2>&1
  ```
