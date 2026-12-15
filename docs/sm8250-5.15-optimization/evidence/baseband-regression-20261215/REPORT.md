# Find X3 2026-12-15 基带/数据卡死现场日志分析

- **原始日志**: `KernelSU_bugreport_2026-12-15_18_16.tar.gz`（用户通过 KSU 保存于 `/sdcard/`，本地副本 `raw/KernelSU_bugreport_2026-12-15_18_16.tar.gz`）
- **设备**: OPPO Find X3 `PEDM00` (`7f95dee9` / WiFi ADB `192.168.144.247:5555`)
- **内核/基线**: `5.15.197-o-g5f6c469e916c-dirty`，SELinux `Enforcing`，vendor SHA256 `a557580a...`（新 Stage 1–6 基线）
- **PHOENIX 上一启动槽位**: `raw/slots/20261215-182208.slot.bin`（`bootcount=2430`，`previous_slot=5`）
- **结论等级**: 现象/时间线 `VERIFIED`；根因方向 `VERIFIED（与历史 MHI/QMI 静默停摆同型）`；是否为本次 vendor 合并新引入回归 `REJECTED（当前证据）/ 待 8T 日志补全`

## 1. 结论

**本次是 SDX55M 侧/QMI/MHI 链路静默停摆（无内核 panic/MHI 报错），不是单纯 QMAP teardown 或飞行模式状态错误，也不是 cpuidle 关机门控问题。**

- 用户操作前（`18:14:15.884`）已经出现 **`NasModemEndPointModule : qmi_client_send_msg_sync returns : -3`**（QMI 30s 超时）。
- 随后 `qcril` 所有 NAS/OEM QMI 请求持续超时（`18:14:45`、`18:15:15`、`18:15:28`、`18:15:51`、`18:16:03`、`18:16:11`、`18:16:15`），说明 modem 的 QMI 通道已无响应。
- 用户 `18:14:40` 关闭移动数据（`com.android.systemui`，`reason=USER`），`ctnet` 进入 `DisconnectingState`；由于 modem 无响应，`DEACTIVATE_DATA_CALL` 70 秒未完成，`18:15:50.446` 报 `RIL did not send data call list changed event after deactivate data call request within 70 seconds`，`18:15:50.493` `onDataNetworkDisconnected cause=LOST_CONNECTION tearDownReason=DATA_STALL`。
- 用户随后快速切换飞行模式（`18:15:50` ON → `18:15:54` OFF → `18:16:01` ON → `18:16:04` OFF）；`setRadioPower` 下发后，`RIL_REQUEST_RADIO_POWER` 因挂起的 `DeactivateDataCall serial=[515]` 被 `SingleDispatchRestriction` 阻止转发（`Can not forward msg = RIL_REQUEST_RADIO_POWER until restriction is cleared`），新的 `SetupDataCall` 在 `DisconnectingState` 返回 `respErr=0 cid=0{4097,...}`（`OEM_DCFAILCAUSE_1`），所以数据/通话无法恢复。
- `18:16:15` 的 bugreport 中 `qcrild` / `ims_rtp_daemon` 进程仍显示 running，`gsm.network.type=NR_SA`、`gsm.version.baseband=Q_V1_P14` 只是 RIL/NAS 缓存状态；**底层的 modem QMI/QRTR 已失联**。
- 强制重启后恢复正常（当前 `192.168.144.247:5555`：`radio_ready`、`NR_SA`、`rmnet_data2` 有地址、`dmesg` 无相关错误）。

## 2. 关键时间线（Find X3 失败启动）

| 时间 | 证据 | 说明 |
|---|---|---|
| `18:13:45.6–.8` | `logcat.txt` | `qcril` 注册在 NR_SA band n78，`gsm.network.type=NR_SA`；但信号报告 `rsrp/rsrq/rsnnr = 2147483647`（NR 测量无效），已有弱信号/异常前兆 |
| **`18:14:15.884`** | `logcat.txt:12287` | **首次 `NasModemEndPointModule : qmi_client_send_msg_sync returns : -3`**（`mCountOther:1`）——在任何用户数据/飞行模式操作之前 modem 已不回应 NAS QMI |
| `18:14:40.379–.435` | `logcat.txt:12746-12806` | 用户通过 systemui 关闭移动数据；`DN-101-C`（ctnet，`rmnet_data2`）进入 `DisconnectingState`，`onTearDown reason=DATA_DISABLED`，下发 `DEACTIVATE_DATA_CALL cid=0 serial=515` |
| `18:14:44.330–.353` | `logcat.txt:12886-12964` | 用户 4 秒后重新打开移动数据（`DataEnabled:true`），但 ctnet 仍在 `DisconnectingState`，teardown 未完成 |
| `18:14:45.886` 等 | `logcat.txt` | 持续 `NasModemEndPointModule : qmi_client_send_msg_sync returns : -3`（`18:15:15` 两个 RIL 实例均 -3；`18:15:28` `OemModemEndPointModule -3`） |
| `18:14:49.260` | `logcat.txt` | `NetworkMonitor` 验证 `INVALID`，`DSRM-0 data stall start`；`skip data stall recovery as in poor signal condition` |
| `18:15:19.253` | `logcat.txt` | `onDataStallReestablishInternet: Tear down data networks that support internet.` |
| **`18:15:50.446–.493`** | `logcat.txt:17375-17517` | ctnet teardown 70s 超时：`RIL did not send data call list changed event...`；`cause=LOST_CONNECTION(0x10004)`，`tearDownReason=DATA_STALL` |
| `18:15:50.399` → `18:16:04.601` | `logcat.txt:17418-18992` | 飞行模式切换：ON（50.399）→ OFF（54.909）→ ON（01.540）→ OFF（04.601）；`setRadioPower` false/true 有下发，但挂起的数据 call 阻止了 radio power 请求执行 |
| `18:16:15.919–.939` | `logcat.txt:23253-23403` | 再次下发 `DeactivateDataCall` cid0/cid1（90s timer）和 `SetupDataCall`；`CallSM_0` 仍处于 `DisconnectingState`，返回 `4097 / OEM_DCFAILCAUSE_1`；`RIL_REQUEST_RADIO_POWER` 被 `SingleDispatchRestriction` 阻止 |
| `18:16:15.9–20.6` | `logcat.txt` tail | IMS/UI 进程仍在运行，但 modem 无响应；bugreport 于 `18:16:20` 保存 |
| 稍后（约 `utime 734s`） | `slots/20261215-182208.slot.bin` | 用户重启；**Stage 6 关机门控正常执行**：`init.fx3-5.15.6rc:112` / `init.fx3-5.15.rc:112` 触发 `exec 120 (... cpuidle state1 ...)`，`SVC_EXEC ... vendor_qti_init_shell:s0`，`exited with status 0 waiting took 0.016000 seconds`；随后正常 `RebootMonitorThread`、`umount`、`end umount action`（无 panic/hung） |

## 3. 内核/模块侧证据

- `dmesg.txt`（bugreport 末尾窗口 `uptime 403–420s`）中只有 SLPI（`src=9:12`）的 `qrtr_data_ingress/route` 日志，**完全没有 MPSS（node 3）的 QRTR/QMI 流量**；无 `mhi`/`esoc`/`avc: denied`/panic/hung_task。
- `slots/20261215-182208.slot.bin` 失败启动时间线中无 `Device died`、`Recovery failed`、`errfatal`、`power-up vote dropped`（除重启阶段的有序关机），只在 `utime 745.385` 关机时出现：
  - `esoc0: power-up vote dropped by pm-service`（关机正常流程）
  - `mhi-pci-generic ... esoc power_off hook (flags=0x1 crashed=1)`
  - `mhi_uci mhi1_EFS: Failed to receive RESET channel command completion` / `mhi1_DUN ... still resetting`（modem 已失联，关机 reset 超时）
  - `mhi-pci-generic ... PCIe RC2 suspended cleanly`
- 当前机器（重启后）模块哈希与打包一致：`fx3_mhi_pci.ko 4dc37423`、`fx3_mhi_net.ko ed0fd46a`、`fx3_rmnet_ctl.ko 48148595`、`rmnet.ko 22f5d4f3`、`rq_stats.ko 0a3c9d48`；`remoteproc3=running`、MHI 32、`NR_SA`、`rmnet_data2` IPv4 10.15.3.211/29。
- 注意：新 `fx3_mhi_net` 默认 `fx3_tx_trace_enabled=false`，所以当前 `/sys/kernel/debug/fx3_mhi_net/xmit_trace` 显示全 0；如果下次复现，**失败瞬间**打开该参数或抓 `rmnet`/`mhi` debugfs 才能确认是否同样是 `outstanding=511` 的 IP_HW0 UL ring stall。

## 4. 与历史的对应关系

这次失败与以下已归档历史现场**同型**：

- `fx3_device_analysis/mhi-ul-stall-20261210/REPORT.md`：MHI `IP_HW0` UL ring 停在 `pending=511`、MSI 停止、event ring 7/8 留一个未消费事件，但 modem 仍显示 `MISSION MODE`/M0，主机 `mhi_pci_is_alive()` 检测不到；**主机无内核错误**。
- `fx3_device_analysis/mhi-ul-stall-20261210/offload-mhi-investigation/ULDIAG-airplane-stall-150410/FIRST-CONCLUSION.txt`：飞行模式 OFF/ON 后重新附着 CTNET 永远无法 validation，`outstanding=511`；`fx3_rmnet_ctl`/`fx3_mhi_net` 无异常。
- `fx3_device_analysis/bringup-20261207/baseband-signal0-muse-20261209/REPORT.md`：弱/无信号或电梯场景后，ctnet teardown 挂 70s → WDS/NAS QMI `-3`；flight mode 恢复失败；强制冷启动恢复。
- `docs/sm8250-5.15-optimization/NEXT_STEPS_RUNBOOK.md` Stage 6：**Warm-SSR/MHI r8 尚未实现**——当前 r7 `mhi_pci_generic` 只在系统休眠链路恢复时做 RC2 重训（最多 `max_link_recover=5`），没有检测/恢复 QMI/MHI 静默停摆，也不能在 `qcril` 挂起 data call 时重走 `rproc_report_crash`。

### 4.1 代码级缺陷链

1. **SDX55M 固件/MHI 静默停摆（最上游，`VERIFIED` 同型）**
   - 12-10 现场：`mhi1` 的 `IP_HW0` UL ring 停在 `pending=511`（512 slot 满环），MSI 2s 增量为 0，event ring/ch100/ch101 读写指针全部冻结，但 `EE=MISSION MODE`、`BHI_ERRCODE=0`，主机内核无任何错误。
   - 12-15 现场：用户操作前 `18:14:15.884` 已出现 `qmi_client_send_msg_sync returns : -3`（QMI 30s 超时），随后 NAS/OEM/WDS 全部持续 `-3`；`dmesg` 窗口内只有 SLPI（node 9）QRTR，**完全没有 MPSS（node 3）QRTR**；`remoteproc3=running` 与 `gsm.stack=NR_SA` 只是缓存/主机状态，底层 modem QMI/MHI 已失联。
   - 结论：这是 SDX55M 侧静默停摆的再次发生，不是 AP 侧 QMAP/rmnet 格式错误直接导致（12-10 pcap 已逐帧排除 QMAP 格式/聚合/pad/控制帧混用）。
2. **`fx3_mhi_pci` r7 的存活检测看不到静默停摆（`VERIFIED` 代码缺陷）**
   - `sm8250_baseband_s2idle_fix/pci_generic.c:1112` `mhi_pci_is_alive()` 只读 `PCI_VENDOR_ID` 判断是否 `0xffff/0`；只要 PCIe 链路/EP 尚能回配置空间，固件在 AMSS 静默停摆时它仍返回 `true`。
   - `health_check()`（`pci_generic.c:1319`）因此永远不会调度 `link_recover_work`；`fx3_link_recover_work()`（`:1655`）只在 `!mhi_pci_is_alive()` 时运行，且 `max_link_recover=5` 只对 PCIe link 丢失有意义。**缺少对 `IP_HW0` `pending==ring_capacity-1`、MSI/event ring 无进展、QMI 超时或 QMAP DFC 无响应的 deadman 检测。**
3. **Warm-SSR/MHI r8 尚未实现，恢复链断开（`VERIFIED` 代码缺陷/未实现项）**
   - `mhi_pci_esoc_power_on()`（`pci_generic.c:1558`）对 `msm_pcie_pm_control(MSM_PCIE_RESUME, ...)` 失败直接返回，没有 RC2 重试/EP readiness 探测；`fx3_sys_resume()`（`:2233`）有 3 次退避重试，二者能力不对称。
   - 历史动态 Warm-SSR 在 179ms 间隔下命中 `msm_pcie_link_train errno=-1` / `Recovery failed: -25`；`NEXT_STEPS_RUNBOOK.md` Stage 6 要求的 r8（重试 + `rproc_report_crash(..., RPROC_FATAL_ERROR)` 走 `mdm_helper` Sahara 重灌）**仍未实现**，所以静默停摆后没有可用的自动/半自动恢复路径，只能强冷重启。
4. **QCRIL 数据呼叫状态机把一次 QMI 超时放大为不可恢复（`VERIFIED` 行为缺陷）**
   - `CallStateMachine` 在 `DEACTIVATE_DATA_CALL` 无响应时停在 `DisconnectingState`；70s 后框架报 `RIL did not send data call list changed event...`，随后 `LOST_CONNECTION(0x10004)` / `DATA_STALL`。
   - 之后所有 `SetupDataCall` 在 `DisconnectingState` 直接返回 `OEM_DCFAILCAUSE_1`（`4097`）；`RIL_REQUEST_RADIO_POWER` 又被 `SingleDispatchRestriction` 以 `Can not forward msg = RIL_REQUEST_RADIO_POWER until restriction is cleared` 拦截（挂起的 `DeactivateDataCall serial=[515]` 未清），因此用户切换飞行模式也无法触发 modem reset；`DeactivateDataCall` 还使用 90s 定时器（`persist.vendor.radio.shutdown_deactivate_timer`）。
5. **数据停滞恢复被“弱信号”条件跳过（`VERIFIED` 行为缺陷）**
   - `18:14:49.262` / `18:15:50.296` `DSRM-0: skip data stall recovery as in poor signal condition`；同时 `18:13:45` 起 NR 测量就是 `ssRsrp/ssRsrq/ssSinr/csiRsrp=2147483647`（INT_MAX，无效）且 `level=0`，框架认为信号差而主动跳过 data stall recovery，进一步失去软件自愈机会。
6. **Stage 5A bring-up 存在未闭合的 qcril 锁竞态（`VERIFIED` 8T 症状；`HYPOTHESIS` 触发原因）**
   - `sm8250-modem-bringup.sh` 第 8 步只等 30s 让 `vendor.radio.qcril_pre_init_lock_held` 变为 0；超时后设置 `qcril_lock_timeout` 并 `exit 1`，且故意不设置 `modem_ready=1`。
   - 这与 8T 之前在线时观察到的 `vendor.radio.sm8250_modem_state=qcril_lock_timeout`、`qcril_pre_init_lock_held=1`、`gsm.version.baseband` 为空、`vendor.radio.sm8250_modem_deps` 未到 `radio_ready` **完全一致**；说明 8T 的新 vendor 启动在 Stage 5A 超时路径，而非单纯的 modem 二进制变化。脚本注释本身写明 Phase 5A 是为“root-causes early qcrild lock”兜底，说明这个锁竞态尚未解决。8T 当时随即离线，尚缺其 boot log/radio log 判断是 qcrild 启动时序、双卡 qcrild2 抢锁还是时钟/权限问题。
7. **`fx3_rmnet_ctl` 为降级/丢日志 stub（历史风险，非 12-15 主因）**
   - 历史 12-09 数据显示 teardown 曾挂 70s → 后续 WDS `-3`/`respErr=5`；但 12-10 DFC 计数完全对账（`rx_dfc_ind == tx_inband_ack=327`），且 12-15 的 `-3` 在用户关闭数据前已出现，故本次是上游 SDX55M/MHI 停摆的下游表现，不是 `fx3_rmnet_ctl`/QMAP 格式 bug。

## 5. 与本次 Stage 1–6 vendor 合并的关系

对旧基线 `vendor-fx3-5.15-noksu-20261214.img` 与新基线的差异重新核对：

- **未改动的基带代码/二进制**：`fx3_rmnet_ctl.ko`、`rmnet.ko`、`qcom_esoc.ko`、`netmgr_config.xml`、`mhi_dev_uci.ko`、`mhi_dev_satellite.ko`（FX3 原本已有）、`fx3_mhi_pci.ko` 二进制（旧基线 KSU 与新版 native 同为 `4dc37423`，只是加载方式改为 vendor `post-fs`）；**boot 内核/ramdisk 未刷写**，`mhi.ko` 等主机驱动未变。
- **实际新激活项**：`rq_stats.ko` + `msm_irqbalance` 常驻（IRQ 从 CPU0 分散到 0–3）、Stage 3 post_boot（WALT/sched_boost=0/cpuset/core_ctl）、`fx3_mhi_net.ko` 重建（源码差异仅关闭 TX trace 开关）、native `fx3_mhi_pci` 加载路径、Stage 6 关机门控。
- **日志没有显示这些新项报错**：无 `avc: denied`、无 MHI/ESOC 内核错误、无 panic；相反，`qmi_client_send_msg_sync -3` 在用户任何操作前即出现，机制与历史已知 MHI/QMI 静默停摆一致。**不能把这次直接归因于“合并写错”**；但 Stage 2 的 IRQ affinity/Stage 3 调度变更确实没有经过弱信号/电梯场景长测，建议后续用 A/B 排除。

## 6. 仍需补抓的内容

1. **8T 当前状态**：早前 WiFi 查询 8T 时看到 `vendor.radio.sm8250_modem_state=qcril_lock_timeout`、`qcril_pre_init_lock_held=1`、`gsm.version.baseband` 为空（旧基线为 `Q_V1_P14`），后来设备 WiFi ADB 短暂恢复为 `device` 后再次变为 `offline`（`192.168.144.228:5555` ping 不通）。需要 8T 的 boot log / `logcat -b radio` / dmesg 确认 Stage 5A 锁超时的原因（`sm8250-modem-bringup.sh` 第 8 步已定位为该超时路径，但尚未抓取 qcrild 启动时序）。
2. 下次复现前启用 `fx3_tx_trace_enabled=1`，并在失败现场抓：`/sys/kernel/debug/fx3_mhi_net/xmit_trace`、`/sys/kernel/debug/fx3_rmnet_ctl/stats`、`/sys/kernel/debug/mhi1/{states,events,channels}`（若 debugfs 挂载）、`/proc/interrupts` 中 MHI MSI 计数、`tc -s qdisc show dev rmnet_mhi0`、`logcat -b radio -d`。
3. 根因修复方向：按 `NEXT_STEPS_RUNBOOK.md` Stage 6 实现 MHI r8 + deadman/QMI 无响应检测；同时恢复 `fx3_mhi_net` 的诊断计数或在失败前动态开启 trace；如需确认 Stage 2/3 影响，做一次关闭 `rq_stats`/Stage3 的对照启动。
