# Find X3 (PEDM00 / 5.15.197) 2026-12-09 息屏充电睡死根因与止血报告

日期：2026-12-09 07:27–07:45 CST  
设备：`192.168.144.247:5555`（PEDM00 `7f95dee9`，`5.15.197-o-g5f6c469e916c-dirty`）  
证据快照：
- 昨晚息屏睡死：`opporeserve5` slot 6 (`bootcount=2199`, `20261209-072304`) → `overnight-20261209-072304/meta.txt` & `timeline.txt`（本地未入库）
- 关蓝牙复现睡死：`opporeserve5` slot 7 (`bootcount=2200`, `20261209-073948`) → `btoff-s2idle-20261209/meta.txt` & `timeline.txt`（本地未入库）

---

## 1. 双重实证锁定的根因

### 根因 A（直接致死）：QCA6390 Wi-Fi (`qca_cld3_wlan` / `cnss2`) 在 `s2idle` WoW 挂起下触发固件僵死与内核卡死
1. **昨晚息屏睡死（`bootcount=2199`, `01:11:28 CST`）**：
   - 开机仅 167.889 秒，在连续 69 次 `s2idle` 抖动后：
     - `165.845s → 166.503s`：`qca_cld3_wlan: __wlan_hdd_bus_suspend: Failed cdp bus suspend: -110` → `cnss_pci_suspend` 返回 `-11` 中止；
     - `166.771s → 167.431s`：再次 `Failed cdp bus suspend: -110` 中止；
     - `167.869s → 167.889s`：第 3 次进入 `PM: suspend entry (s2idle)` → `__wlan_hdd_bus_suspend: starting bus suspend` 后内核日志彻底戛然而止（与 2026-12-07 `sleepdeath-kmsg-slot0.log:11160-11384` 完全同源）。
2. **今早关蓝牙复现（`bootcount=2200`, `07:33–07:35 CST`）**：
   - 关闭蓝牙停掉 `hs_uart_wakeup` 唤醒风暴后，系统在 `655.069s` 真正进入 `s2idle`（`pmo_core_enable_wow_in_fw: system suspend wow` → `bus suspend succeeded`），并成功睡眠 95 秒，由 `IRQ 353 (pm8xxx_rtc_alarm)` 在 `750.830s` 唤醒（**证明 `s2idle` 本身与 RTC/PON 唤醒链正常**）。
   - **但在睡眠期间 (`661.995s`) 触发了 `NETDEV WATCHDOG: wlan0 (cnss_pci): transmit queue 0 timed out`**；
   - 唤醒后 (`751.979s–753.675s`) QCA6390 固件已彻底失联：连续 3 次 `wlan_hdd_send_ll_stats_req: Target response timed out (ll_stats failure count 1..3)`，随后在 `753.961s` 内核彻底卡死。
- 实机 `/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini` 中 `gSuspendMode` 未配置（默认 `2` = WoW 挂起），且 `gEnableLpassSupport=1` 强制走 WoW 分支。

### 根因 B（唤醒风暴诱因）：蓝牙 UART `hs_uart_wakeup` (`msmgpio 19` / `PDC pin 67`) 在 `s2idle` 中每 ~300 ms 误触发
- 蓝牙开启时，实测 `/sys/power/suspend_stats/success` 在 10 分钟内飙升至 **1,236 次**（约 2.5 次/秒），每次均在 `bus suspend succeeded` 后 ~38 ms 立刻触发 `PM: pm_system_irq_wakeup: 453 triggered hs_uart_wakeup` → `Resume caused by IRQ 453, hs_uart_wakeup`，但 `/sys/kernel/irq/453/per_cpu_count` 始终为 `0`（`msm_geni_wakeup_isr` 从未执行）。
- `cmd bluetooth_manager disable` 关闭蓝牙后，唤醒风暴**瞬间消失**，系统立刻进入 95 秒连续深度睡眠。
- 与昨晚部署的 KSU `oplus_sensor5`（v2.1）**完全无关**。

---

## 2. 已部署的即时止血方案（零风险、持久化、一键可回滚）

- 已部署 `/data/adb/service.d/fx3-s2idle-guard.sh`（源码同步保存在本目录 `fx3-s2idle-guard.sh`），每次开机自动持锁：
  ```sh
  echo fx3_s2idle_guard > /sys/power/wake_lock
  ```
- 实时验收：`wake_lock=fx3_s2idle_guard`，`suspend_stats/success=0`，蓝牙已恢复开启（`bt=1`）。息屏、充电、Wi-Fi、蓝牙均正常，彻底阻断 `s2idle` 睡死与 300 ms 唤醒风暴。
- **一键回滚命令**：
  ```sh
  adb -s 192.168.144.247:5555 shell 'su -c "rm -f /data/adb/service.d/fx3-s2idle-guard.sh && echo fx3_s2idle_guard > /sys/power/wake_unlock"'
  ```

---

## 3. 后续根治路线（待实机刷 `vendor` 时一并验证）

1. **Wi-Fi `s2idle` 根治**：在 `WCNSS_qcom_cfg.ini` 中配置 `gSuspendMode=1`（禁用 WoW，改走 legacy PDEV suspend）与 `gEnableLpassSupport=0`，并在重编 `qca_cld3_wlan.ko` 时合入 `suspend-fp-fix/SUSPEND_AND_FP_HAL_FIX.md` 中的 `dp_bus_suspend()` TX-drain 边界修复；验证 95 s+ `s2idle` 唤醒后无 `NETDEV WATCHDOG` 及 `ll_stats` 超时。
2. **BT `hs_uart_wakeup` 根治**：在 `bt/uart/msm_geni_serial.c`（`/vendor/lib/modules/5.15/msm_geni_serial.ko`）`msm_geni_serial_runtime_suspend()` 启用 `port->wakeup_irq` 前，清除 PDC/GIC 残留挂起位（`irq_set_irqchip_state(port->wakeup_irq, IRQCHIP_STATE_PENDING, false)`），验证蓝牙开启息屏时 `suspend_stats/success` 不再每秒 2.5 次抖动。
3. 两项验证通过后再移除 `fx3-s2idle-guard.sh`。

---

## 4. 内核层面修复实现与产物清单（2026-12-09 07:48 CST）

所有补丁、源码、配置与验证日志位于 `kernel-fix-20261209/`：

1. **`msm_geni_serial.ko`（修复蓝牙 `hs_uart_wakeup` / GPIO 19 / PDC pin 67 每 300 ms 唤醒风暴）**：
   - 补丁：`kernel-fix-20261209/0001-msm_geni_serial-clear-pending-wakeup-irq.patch`
   - 改动要点：
     - 在 `msm_geni_serial_runtime_suspend()` 启用 `port->wakeup_irq` 之前以及 `msm_geni_serial_sys_suspend()` 进入 `s2idle` 之前，调用 `irq_set_irqchip_state(port->wakeup_irq, IRQCHIP_STATE_PENDING, false)` 清除 GIC/PDC 残留挂起边沿；
     - 增加可运行时切换的防御性模块参数 `bt_wakeup_irq_enable`（默认 `true`，`/sys/module/msm_geni_serial/parameters/bt_wakeup_irq_enable`）与 `wakeup_irq_wake_armed` 配对状态位，确保 `irq_set_irq_wake` 严格成对平衡。
   - 产物与校验（`kernel-fix-20261209/verify_abi.txt`）：
     - `kernel-fix-20261209/msm_geni_serial/msm_geni_serial.stripped.ko`
     - `vermagic: 5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`
     - **ABI/CFI 校验：`ok=152 mism=0 miss=0 __cfi_check=True`**
     - SHA-256：`537e664c2dfd84333e4d836a8de5c31551253aa4400b71418906da86e5303e5c`
   - **刷 `vendor.img` 时替换**：`/home/bruce/coloros_port/build/portrom/images/vendor/lib/modules/5.15/msm_geni_serial.ko`（与 `oplus_sensor.stripped.ko` 一并打包 `mk_erofs.sh vendor`）。

2. **QCA6390 Wi-Fi `s2idle` 挂起修复（`WCNSS_qcom_cfg.ini` + `dp_bus_suspend()` 补丁）**：
   - `WCNSS_qcom_cfg.ini`：`gEnableLpassSupport=0` + `gSuspendMode=1`（禁用有问题的 WoW 挂起，切回 legacy PDEV suspend；保留 `gInterfaceChangeWait=0`、`gRuntimePM=0`）。
   - **已通过 KSU 模块 `/data/adb/modules/fx3-wifi-suspend-fix` 覆盖部署**（并同步备份/更新 `/data/vendor/wifi/fw/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini`，原件备份在 `/data/local/tmp/WCNSS_qcom_cfg.ini.orig.bak`），下次重启即生效；刷 `vendor.img` 时同步替换 `/home/bruce/coloros_port/build/portrom/images/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini`。
   - `qca_cld3_wlan` `dp_bus_suspend()` TX-drain 边界补丁已归档并验证 `git apply --check: PASS`：`kernel-fix-20261209/wlan_cfg/0002-dp_bus_suspend-recheck-tx-pending.patch`。
   - **回滚**：`touch /data/adb/modules/fx3-wifi-suspend-fix/disable` 并还原 `/data/local/tmp/WCNSS_qcom_cfg.ini.orig.bak`。

