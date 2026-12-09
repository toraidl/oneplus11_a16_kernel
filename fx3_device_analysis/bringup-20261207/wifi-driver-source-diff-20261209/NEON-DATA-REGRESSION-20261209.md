# Find X3 (PEDM00) Stub 镜像数据面停摆与拆除后无法重建根因分析及回归防控方案

- **日期**: 2026-12-09 (CST)
- **目标设备**: OPPO Find X3 `PEDM00`（`adb serial 7f95dee9`），SM8250 + 外挂 SDX55M（`Q_V1_P14`）+ QCA6390，Linux `5.15.197-o-g5f6c469e916c-dirty`，SELinux `Enforcing`（`fx3sel.permissive=0`）。
- **测试镜像**: `vendor-stub-test.img`（`6cf8044f504b14d18677c4f494f393fdf1b22e18cd53a7235cf5eb82cff58d51`）= `vroot2` 基底 + factory `qca_cld3_wlan.ko`（`b6adc329`）+ stock `WCNSS_qcom_cfg.ini`（`202fbf62`）+ **discard-stub** `fx3_rmnet_ctl.ko`（`b2c35591`）+ ioctl `fx3_mhi_net.ko`（`81dc25d6`）+ `rmnet.ko`（`c61a261b`）。冷启动时间 `13:45:02`（`boot_completed` ~`13:45:54`）。
- **操作边界**: **100% 实机只读诊断**（未刷机、未重启、未 `svc data`、未 `stop qcrild/per_mgr`、未活体 `rmmod/insmod`、未修改任何已有证据文件、未 commit/push）。
- **宿主临时抓包目录（未入库）**: `/home/bruce/.t3/userdata/providers/antigravity/ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32/antigravity-acp/brain/cfe5f8f1-8722-45f1-89c3-1030b28c01c9/scratch/capture-1353/`

---

## 0. 核心结论（TL;DR）

本次实机只读取证完整打通了 **"首连即卡死 → 框架拆链 → WDS 永久超时 `0xffff` → 10 分钟后升级为 modem 死亡"** 的全链路证据，发现并证实了 **三个决定性事实**：

1. **13:47:04 拆链的真实触发者不是 Oplus 省电策略，而是 `mhi1_IP_HW0` UL 硬件环 512 TREs 彻底堵死引发的 `DATA_STALL`**：
   - `rmnet_data2`（`ctnet`）于 `13:46:32.548` 建链成功，但物理口 `rmnet_mhi0` 在完成 **46 个 UL 包（3,441 B）** 后再无任何 UL 完成回调；
   - `tc -s qdisc show dev rmnet_mhi0` 与 `ip -s -d link` 给出精确到单包的算术闭环：qdisc 共向 `mhi_ndo_xmit` 提交 **558 包**（`558 - 46 = 512` = `mhi1_IP_HW0` UL 环深度），512 个 TRE 全部滞留未消费 → `mhi_ndo_xmit`（`mhi_net.c:89-90`）调用 `netif_stop_queue(rmnet_mhi0)` 且永不唤醒 → `rmnet_mhi0` qdisc 积压 `backlog 1001p`（`qlen=1000` 满）、`dropped 1576`；`rmnet_data2` 共发 `3,105` 包仅收 `3` 包（`288 B`）；
   - 26 秒后（`13:46:59.131`）`NetworkMonitor` 判 `INVALID` → `DSRM-0`（`DataStallRecoveryManager`）启动恢复 → 5 秒后（`13:47:04.273`）`DNC-0: onDataStallReestablishInternet` → `DN-100-C: onTearDown: reason=DATA_STALL` → 发出 `DEACTIVATE_DATA_CALL cid=0 reason=1 (NORMAL)`。
2. **拆链后无法重建（`0xffff / cid=-1`）的直接机制是 modem 侧 `QMI_WDS` 服务独占性死锁（`rc=-3`），而 `QMI_NAS` 仍完全正常**：
   - `qcrild` `CallSM_0` 的 `DeactivateDataCall` 定时器是 **90,000 ms（90 s）**（`persist.vendor.radio.shutdown_deactivate_timer = 90`，此前记录写 "9 s" 为笔误；`13:47:04.292 → 13:48:34.292` 实为 90.000 s）；
   - `13:47:04.302–350` modem 收到 `WDS_STOP_NETWORK_INTERFACE` 并回了 `ExtendedIpConfigIndication` + `QOS_STATUS_IND`，但随后卡死，**从未发回 `DSI_EVT_NET_NO_NET`**；
   - Android 侧 70 s 先超时（`13:48:14.275`）立即重试 → 撞上仍在 `DisconnectingState` 的 `CallSM_0` → 返回 `OEM_DCFAILCAUSE_1(0x1001)`；
   - 90 s 到期（`13:48:34.292`）`qcrild` 强行完成 teardown 并释放句柄，但 `rmnet_data2` 残留旧 IP `10.74.28.227/29`，且 modem 侧 **`QMI_WDS` 服务已彻底无响应**：同一时间 `QMI_NAS` 仅 **6–9 ms** 返回 `0`，而所有 `QMI_WDS` 调用（`dsiRelDataSrvcHndl` 10 s、`CallSetupProfile::lookup` 40 s、`QMI_WDS_SET_DEFAULT_PROFILE_NUM_V01` **`rc=-3`**、`dsiStartDataCall` 10 s）全部超时 → 返回 `Invalid apn configuration` / `respErr=5 cid=-1 {65535}`（`ERROR_UNSPECIFIED`）。
3. **本 boot 全程 0 次自发 `mdm_errfatal`（强力支持 H1），但 `13:57:17`（uptime `738.375 s`）实况复现了 Incident B**：
   - 持续 `0xffff` 重试最终触发 `pm-service`（`Binder:1006_2`）主动 `esoc0: power-up vote dropped` → 3 ms 后重投 → 撞上 5.15 坏掉的 warm-SSR（`mhi-pci-generic: Recovery failed: -25`）→ MHI `32 → 5`、`remoteproc3 (esoc0): offline`、`rmnet_mhi0` 消失。
   - **当前设备状态提醒**：因上述 `13:57:17` 自动升级，设备当前 modem 已 offline（`MHI=5`），**需要用户执行一次物理冷启动**才能恢复 modem/MHI，切勿使用 `adb reboot`（存在熄屏/关机卡死风险）。

---

## 1. 实机只读证据时间线（2026-12-09 CST，bootcount `2228` / `opporeserve5` slot 4）

> 证据来源：现场拉取的 `/data/local/tmp/radio-wifioff-1348.log`（4.0 MB）、`/data/local/tmp/dmesg-wifioff-1348.log`（2.2 MB）、`dumpsys activity service TelephonyDebugService`（492 KB）、`ip -s -d link`、`tc -s qdisc`、`/proc/net/dev`、`dmesg_1357.log`、`radio_1357.log`、以及 `opporeserve5` 头（`0x08b4 = 2228`）与实时槽 4（`slot_live_bc2228_slot4.txt`）。

| 时间 (CST) | Uptime (s) | 层级 | 精确证据（日志/计数器原文） | 机制意义 |
|---|---:|---|---|---|
| `13:45:02–54` | `0–52` | Boot / ESOC | 冷启动完成；`vendor-stub-test.img` `6cf8044f`；`fx3_rmnet_ctl.ko` = `b2c35591`（stub）、`fx3_mhi_net.ko` = `81dc25d6`、`rmnet.ko` = `c61a261b`、`qca_cld3_wlan.ko` = `b6adc329`；MHI = **32**、`remoteproc3 (esoc0) = running` | 基线健康，WiFi 全程 disabled |
| `13:46:32.548–33.051` | `~90` | RIL / WDS | `WDSCallv4ModemEndPoint_0`: `eptype=3, epid=4, muxid=3` 绑定成功；`setupDataCallResponse respErr=0 cid=0` `rmnet_data2` `10.74.28.227/29` + IPv6 `240e:476:c3:64a:...`；`13:46:33.223–372` 连续 12 次 `QMI_WDS_MODIFY_PROFILE_SETTINGS_REQ_V01` 均在 **6–10 ms** 返回 `0` | **建链初期 `QMI_WDS` 完全正常** |
| `13:46:33–59` | `90–116` | Kernel / MHI | `rmnet_mhi0` TX 仅完成 **46 包（3,441 B）**；`tc -s qdisc show dev rmnet_mhi0`：`Sent 558 pkt (dropped 1576), backlog 90362b 1001p`；`rmnet_data2` TX **3,105 包**、RX **3 包（288 B）** | **`mhi1_IP_HW0` UL 环 512 TREs 填满停摆**，`netif_stop_queue(rmnet_mhi0)` 永久置位 |
| `13:46:59.131` | `~116` | Framework | `D/DNC-0: onDataNetworkValidationStatusChanged: [DN-100-C, ctnet, ConnectedState], validation status=INVALID`；`D/DSRM-0: data stall: start time = 13:46:59.131` | 建链 26 s 后因数据面不通被判 `INVALID`，触发 `DATA_STALL` |
| `13:47:04.273–292` | `~121` | Framework / RIL | `D/DNC-0: onDataStallReestablishInternet: Tear down data networks that support internet.` → `DN-100-C: onTearDown: reason=DATA_STALL` → `RILQ: [CallSM_0]: Processing DeactivateDataCall ... Serial=[300] cid=[0] reason=[1]` → `dsiStopDataCall` → `[DisconnectingState]: Timer started for DeactivateDataCall for 90000ms` | **证实拆链原因 = `DATA_STALL`**；qcrild 启动 **90 s** 定时器（非 9 s） |
| `13:47:04.302–350` | `~121` | Modem / WDS | `WdsUnsolicitedIndHdlr ENTRY = 140`（`ExtendedIpConfigIndication mask 8192`）+ `dsi net evt = 6 (QOS_STATUS_IND)`；此后无任何 `DSI_EVT_NET_NO_NET` | **modem 已收到停止请求并开始拆 QoS，但 teardown 卡死在 modem 侧** |
| `13:48:14.275` | `~191` | Framework | `DN-100-C: DisconnectingState: RIL did not send data call list changed event after deactivate data call request within 70 seconds.` → 强转 `DisconnectedState` 并立即重试 `DN-102..105` | Android 70 s 先超时；`13:48:14–25` 重试撞上 `CallSM_0 DisconnectingState` → **`OEM_DCFAILCAUSE_1(0x1001)`** |
| `13:48:34.292–44.295` | `~211–221` | RIL / DSI | `DataCallTimerExpiredMessage cid=0 type=DeactivateDataCall`（恰好 **90.000 s**）→ 强回 `300< deactivateDataCallResponse resp=0 cid=0` → `dsiRelDataSrvcHndl` **阻塞 10.001 s**（`13:48:34.294 → 13:48:44.295`） | 90 s 兜底拆除仅清理了 qcrild 状态机；`rmnet_data2` 残留 IP；`QMI_WDS` 已无响应 |
| `13:48:44.299–49:44.805` | `~221–281` | RIL / WDS | `SetupDataCall Serial=[338]`：`CallSetupProfile::lookup()` 阻塞 **40.001 s** → `QMI_WDS_SET_DEFAULT_PROFILE_NUM_V01 (msgId=74)` 返回 **`qmi_client_send_msg_sync returns : -3`** → 再阻塞 10 s → `dsiStartDataCall` 阻塞 **10.001 s** → `Invalid apn configuration` → **`respErr=5 cid=-1 {65535}`**；同期 `13:49:02.254→261` `QMI_NAS` 仅 **7 ms** 返回 `0` | **决定性对照：`QMI_WDS` 100% `rc=-3` 死锁，`QMI_NAS` 正常** |
| `13:50:40 / 52:00 / 53:41` | `~337–518` | RIL / WDS | 每轮重试完全复现 `WDSModemEndPointModule: qmi_client_send_msg_sync returns : -3` + `0xffff`；`13:53:33` 采集 `netmgrd` 全部 53 线程处于 `poll/select/futex`（非内核死锁） | 排除 `netmgrd` 内核死锁，确认卡死点在 modem `QMI_WDS` 服务 |
| `13:57:17` | `738.375` | `pm-service` / ESOC | `msm_subsys subsys0: esoc0: power-up vote dropped by Binder:1006_2` → `738.902` `stopped remote processor esoc0` → `738.905` `power-up vote from Binder:1006_2` → `739.026` `Device died` → `739.075` `errfatal irq when in pwroff` → `743.336` **`mhi-pci-generic: Recovery failed: -25`** | **0 次自发 `mdm_errfatal`**；复现 Incident B（`pm-service` 主动断电重启撞上坏掉的 5.15 warm-SSR），MHI `32 → 5`、`esoc0 offline` |

---

## 2. 机制级根因分析

### 2.1 数据面算术闭环：`mhi1_IP_HW0` UL 环 512 TREs 彻底停摆（事实）

在 `13:53:33`（modem 仍活着、MHI=32、`rmnet_mhi0` UP）采集到的内核接口与 qdisc 计数器如下：

```text
# /proc/net/dev & ip -s -d link (13:53:33 CST)
rmnet_mhi0 : RX   24 pkts (3784 B) | TX   46 pkts (  3441 B)  dropped=0
rmnet_data0: RX   15 pkts (2846 B) | TX   18 pkts (  1225 B)
rmnet_data1: RX    6 pkts ( 452 B) | TX   11 pkts (   840 B)
rmnet_data2: RX    3 pkts ( 288 B) | TX 3105 pkts (271242 B)

# tc -s qdisc show dev rmnet_mhi0 (13:55 CST)
qdisc pfifo_fast 0: root refcnt 2 bands 3 ...
 Sent 47745 bytes 558 pkt (dropped 1576, overlimits 0 requeues 1)
 backlog 90362b 1001p requeues 1
```

精确核对：
- **下行（RX）**：`15 (data0) + 6 (data1) + 3 (data2) = 24` 包，与 `rmnet_mhi0` RX = `24` 包 **100% 吻合**。
- **上行（TX）**：`rmnet_data0 (18) + rmnet_data1 (11) + rmnet_data2 (3,105) + 1 (requeue) = 3,135` 包，与 `rmnet_mhi0` qdisc `Sent 558 + backlog 1001 + dropped 1576 = 3,135` 包 **100% 吻合**。
- **物理环滞留**：`fx3_mhi_net`（`mhi_net.c:75-100`）仅在 `mhi_net_ul_callback`（MHI 硬件消费完成）时累加 `stats.tx_packets`；qdisc 送进 `mhi_ndo_xmit` 的 `558` 包中，仅 `46` 包完成了 MHI UL 回调，剩余 **`558 - 46 = 512` 包恰好填满 `mhi1_IP_HW0` UL 环（512 TREs）**！
- 当第 512 个未完成 TRE 入环时，`mhi_ndo_xmit` 执行 `if (mhi_queue_is_full(mdev, DMA_TO_DEVICE)) netif_stop_queue(ndev);`（`mhi_net.c:89-90`）。此后因 modem 再未消费该环上的任何 TRE，`mhi_net_ul_callback` 永不触发 `netif_wake_queue(ndev)`，导致 **`rmnet_mhi0` 及其上方所有 rmnet 接口（包括 `ctnet` 和 `IMS`）上行永久卡死**。

### 2.2 控制面死锁链路：为什么拆链卡死且后续全部 `0xffff`（事实 + 机制）

1. **拆链触发**：`rmnet_mhi0` 上行堵死 → `rmnet_data2` 只收到 3 包 → `NetworkMonitor` 连通性探测超时 → `13:46:59.131` 报 `INVALID` → `DSRM-0` 5 秒后下发 `onDataStallReestablishInternet` → `DN-100-C` 以 `reason=DATA_STALL` 发出 `DEACTIVATE_DATA_CALL cid=0 reason=NORMAL`。
2. **modem 侧 DS/WDS teardown 死锁**：
   - `13:47:04.291` `qcrild` 调 `dsiStopDataCall` 发 `QMI_WDS_STOP_NETWORK_INTERFACE`；
   - `13:47:04.302–350` modem 发回 `ExtendedIpConfigIndication (mask 8192)` 和 `QOS_STATUS_IND`，证明 QMI 请求已到达 modem 且进入拆链流程；
   - 但在 SDX55M 固件内部，拆 PDN 会同步排空该 bearer 对应的 IPA/MHI UL/DL 管道并等待 DFC/QMAP 握手（或 UL 环排空）。由于主机侧 `IP_HW0` UL 环正塞着 512 个未完成包且 stub（`b2c35591`）丢弃了所有 `DFC_IND`（0 ACK），**modem 侧 DS/WDS 服务任务在 teardown 排空阶段永久阻塞**；
   - 这直接解释了最关键的对照证据：**`QMI_NAS` 仍在 6–7 ms 内正常响应，而 `QMI_WDS` 所有同步请求（`GET_PROFILE_LIST`、`SET_DEFAULT_PROFILE_NUM`、`START_NETWORK_INTERFACE`、`STOP_NETWORK_INTERFACE`）100% 返回 `rc = -3`（`QMI_TIMEOUT_ERR`）**！
3. **90 s 定时器强制完成后的残留状态**：
   - `qcrild` 在 90 s 到期（`13:48:34.292`）仅在 AP 侧强行结束了 `CallSM_0` 状态机并向上游伪报 `resp=0`，**并未解除 modem 侧 WDS 死锁**；
   - `netmgrd` 因从未收到 `DSI_EVT_NET_NO_NET`，未清理 `rmnet_data2` 的 IPv4 地址（`10.74.28.227/29` 仍留存在接口上，但 `ConnectivityService` 已移除默认路由，`Active default network: none`）；
   - 随后每次 `SetupDataCall` 在 `qcrild` 中经历 `qdp` profile 查询（40 s 超时 → `profile=-1`）→ `WDS_SET_DEFAULT_PROFILE_NUM`（`rc=-3`）→ `dsiStartDataCall`（10 s 超时）→ 返回 `Invalid apn configuration` / `respErr=5 cid=-1 {65535}`（`ERROR_UNSPECIFIED`）。
4. **最终升级为 Incident B**：持续 ~10 分钟的 `0xffff` 失败后，`DSRM-0`/telephony 触发 `pm-service` 断电重启 `esoc0`（`uptime 738.375 s`），撞上 5.15 尚未修复的 `mhi-pci-generic` warm-SSR `-25 (-ENOTTY)` 缺陷，modem 永久离线。

---

## 3. 假设排序与证伪方法

| 排序 | 假设 | 解释范围 | 置信度 | 关键证据与证伪/验证方法 |
|---:|---|---|---|---|
| **H2a** | **SDX55M 缺少带内 `DFC_IND` ACK（stub 丢弃）+ 无 DFC 流控 → modem 暂停消费 `mhi1_IP_HW0` UL 环（512 TREs 填满）→ 触发 `DATA_STALL` → `WDS_STOP_NETWORK_INTERFACE` 在 modem DS/WDS 任务内等待 UL/DFC 排空而永久阻塞 → 所有后续 `QMI_WDS` 返回 `rc=-3`（`0xffff`）** | 完整解释：(1) 46 包后 512 TREs 堵死；(2) `13:47:04` `DATA_STALL`；(3) `WDS` 独占死锁而 `NAS` 正常；(4) `13:40` stage1 冷启动（`rx_dfc_ind=106, tx_ack=106`）下 `ctnet` 能 ping 通 2/2 | **高（主因）** | **证伪/验证**：刷入**加固版 Stage1b**（带内 `DFC_IND`/`END_MARKER` ACK，去 ctl fallback，4 处代码 + 2 计数器）。观察：(a) `ctnet` 跑 10 MB 流量后 `rmnet_mhi0` qdisc `backlog==0, dropped==0`；(b) 主动切 WiFi ON 触发 `ctnet` teardown 时长是否 `< 2 s`；(c) 读 `/sys/kernel/debug/fx3_rmnet_ctl/stats` 中的 `tx_inband_ack` / `rx_ind_tx_down` / `rx_ind_grant_bytes`。若加固 Stage1b 下 UL 仍 512 TREs 堵死或 teardown 仍 `> 5 s`，则推进 H2b / Stage 2a-3。 |
| **H2b** | **即使带内 ACK 到位，仍因缺失 `QMAP_DFC_CONFIG`（`dfc_qmi` 未绑定）或 `fx3_mhi_net` 缺失 `tx_down` 队列门控 / `RMNET_IOCTL_SET_SLEEP_STATE` no-op，导致特定流量/拆链时 `IP_HW0` UL 停滞或 WDS teardown 超时** | 解释若加固 Stage1b 仍出现 70–90 s teardown 或 UL 积压的残留场景 | **中高（共因/备选）** | **证伪/验证**：直接由加固 Stage1b 的 debugfs 计数器判定：(1) 若 `rx_ind_tx_down > 0` → 实施 Stage 2a（`netif_stop_queue`/`wake_queue` 门控）；(2) 若 `rx_ind_tx_down == 0` 且 `rx_ind_grant_bytes == 0` 且 teardown 仍 70–90 s → 评估 Stage 3（`dfc_qmi` 发 `QMAP_DFC_CONFIG`）与 `fx3_mhi_net` MHI LPM 投票。 |
| **H1** | **Stage1（`7f3b1923`）越规走 `RMNET_CTL` UL 回 `DFC_IND` ACK 触发 12:22 自发 `mdm_errfatal`（Incident A）** | 解释 12:22 自发 `mdm_errfatal` | **高（获强支持，仍缺一次 WiFi on→off 最终定案）** | 本 boot（stub）经历完整"建链 → UL 堵死 → 拆链超时 → 10 分钟 `0xffff` 重试 → `pm-service` 断电"，**全程 0 次自发 `mdm_errfatal`**，强烈支持 H1。注：因本 boot 全程 WiFi disabled，严格来说仍需一次受控 WiFi on→off（在加固 Stage1b 上一并验证）。 |
| **H_Oplus** | **Oplus 息屏/省电数据策略在 13:47:04 主动拆除 `ctnet`** | 原猜想（`STUB-DATA-TEARDOWN-1347.txt:33`） | **已证伪（0%）** | `TelephonyDebugService` 第 564 行与 `radio-wifioff-1348.log` 第 6208–6337 行实锤证明触发链为 `NetworkMonitor INVALID` → `DSRM-0` → `DNC-0: onDataStallReestablishInternet` → `onTearDown: reason=DATA_STALL`。 |
| **H_Netmgrd** | **`netmgrd` 在内核 ioctl/netlink 路径死锁导致 `dsi_*` 阻塞 10 s** | 备选猜想 | **已证伪（0%）** | `13:56:02` 实时采集 `netmgrd`（PID 1532）全部 53 个线程内核栈均正常停在 `do_sys_poll`/`do_select`/`futex_wait`/`unix_accept`，无任何 D-state 或内核锁阻塞；真正超时的是 `qcrild` 直发 modem 的 `WDSModemEndPointModule` `qmi_client_send_msg_sync returns : -3`。 |

---

## 4. 与历史修复不变量对照审计（`PROGRESS.md`）

| # | 历史修复与出处 | 核心不变量 | 当前镜像 (`6cf8044f`) 是否满足 | 脆弱度与易破坏路径 |
|---:|---|---|---|---|
| **I1** | **qcrild 延后至 `sys.boot_completed=1` 启动**（`PROGRESS.md:14975-14984`） | 冷启动后 `vendor.radio.qcril_pre_init_lock_held=0`、`gsm.version.baseband=Q_V1_P14,Q_V1_P14`、`gsm.sim.state=LOADED,ABSENT` | **满足**（冷启动正常；13:57 变回 `1`/`UNKNOWN` 属 modem 断电后次生结果） | **中**：改 `vendor/etc/init/` 启动脚本或 `class_main` 容易重新引入竞态 |
| **I2** | **数据 PDN + IMS 模块栈**（`PROGRESS.md:15106-15112`） | `rmnet.ko`（`c61a261b`）+ ioctl 版 `fx3_mhi_net.ko`（`81dc25d6`）随 `vendor_modprobe` 自动加载，`rmnet_mhi0` UP（MTU 16384），`rmnet_data1` IMS + `rmnet_data2` ctnet | **部分退化**：模块加载与建链满足，但 stub 下 `mhi1_IP_HW0` UL 512 TREs 堵死导致 ctnet 无法维持且拆链后 WDS 死锁 | **极高**：任何改动 `fx3_rmnet_ctl` / `fx3_mhi_net` / `rmnet` 都直接影响 UL 环与 WDS teardown |
| **I3** | **vendor SELinux 标签与 `vroot2` 打包规程**（`PROGRESS.md:14951-14965`） | 源镜像必须命名为 `vendor.img` 解包（禁止 `sed` 改路径）；`same_process_hal_file=147`、`vendor_qti_init_shell_exec=14`、`vendor_firmware_file=61`；Enforcing 下无 `EACCES` | **满足**（`WCNSS_qcom_cfg.ini` = `vendor_firmware_file`、`/dev/wlan` = `vendor_wlan_device`、系统正常开机） | **高**：重打包 `vendor.img` 时若改目录名或漏 `file_contexts` 会直接变砖（120 s 进 bootloader） |
| **I4** | **相机 6 模块 `modules.dep` 与 `boot_completed` 加载**（`PROGRESS.md:15052-15064`） | `modules.dep` 6 条齐全、`modules.load` 不含相机条目、`fx3_camera_modules` 在 `boot_completed=1` 加载 | **满足**（`lsmod` 含 `camera`/`camcc_sm8250`/`pm8008_*`/`qcom_i2c_pmic`/`leds_qpnp_flash_v2`） | **高**：每次在 `vendor/lib/modules/5.15/` 增删模块若手工改 `modules.load` 漏改 `modules.dep`，会破坏 `modprobe` |
| **I5** | **ESOC / MHI 32 通道冷启动基线**（`COLD-BOOT-BASELINE-1339.txt`） | `remoteproc3 (esoc0)=running`、MHI 设备 **32** 个（含 `mhi1_IP_HW0`/`mhi1_RMNET_CTL`）、`fx3_modem_stage=amss_ready` | **冷启动满足；warm-SSR 仍坏**（任何 `esoc0` vote drop 仍触发 `mhi-pci-generic -25` 永久离线） | **高**：`DSRM-0` 重试升级、`stop qcrild`、`svc data` 都会触发 vote drop |
| **I6** | **WiFi 出厂模块 + stock ini + `/dev/wlan` shim**（`PROGRESS.md:14173-14290`, `RESTORE-DECISION.txt`） | factory `qca_cld3_wlan.ko`（`b6adc329`）+ stock `WCNSS_qcom_cfg.ini`（`202fbf62`，`gInterfaceChangeWait=0` 与 `gRuntimePM=0` 均在 `END` 之前，标签 `vendor_firmware_file`）+ `/dev/wlan -> /dev/null` | **满足**（现场 `tail -n 6` 与 `ls -lZ` + `sha256sum` 全部核验一致） | **高**：(1) 切回重编译 `qca_cld3_wlan` 会卡 logo；(2) KSU bind-mount 改 ini 会丢 SELinux 标签 `-13`；(3) 参数写到 `END` 后不生效 |
| **I7** | **QMAP ACK 协议边界**（`NEON-ERRFATAL-ANALYSIS-20261209.md`, `NEON-REVIEW-COORD-20261209.md`） | `DFC_IND` ACK/短帧 INVALID 与合法 `END_MARKER` cnf **仅走带内 `rmnet_mhi0`**，禁止走 `RMNET_CTL` UL；短帧 `END_MARKER` 保持 ctl | **未部署**（当前为 stub `b2c35591`，无 ACK 导致 UL 堵死与 WDS 死锁） | **极高**：若误用 stage1（`7f3b1923`）或未加固的 stage1b（带 ctl fallback），可能复现自发 `mdm_errfatal` |
| **I8** | **崩溃日志与操作禁区**（`CRASH_LOG_DESIGN.md`, `AGENTS.md`） | `opporeserve5`（`oplus_kmsg_wb`）+ `fx3-boot-snapshot.sh` 自动落盘；禁止 `stop qcrild`/`svc data`/活体 `rmmod`；重启前先抓槽位 | **满足**（`bc=2228` 实时写入 slot 4，`/data/local/tmp/fx3_crash/` 保留 10 份快照） | **中**：若误用 `adb reboot`（熄屏/AOD 态）易黑屏卡死无转储 |

---

## 5. 修复选项与决策路径

1. **首选主线（P0）— 构建并验证“加固版 Stage1b” `fx3_rmnet_ctl.ko` + `fx3_mhi_net` 只读遥测**：
   - 按 `NEON-REVIEW-COORD-20261209.md §4.1` 落盘 **4 处代码 + 2 个计数器**（`DFC_IND` ACK、短帧 INVALID、合法 `END_MARKER` cnf 仅走带内 `rmnet_mhi0`，失败丢弃记 `tx_inband_err++`，**零 `RMNET_CTL` UL fallback**；短帧 `END_MARKER` 保持 ctl；区分 `tx_inband_ack` 与 `tx_inband_invalid`）；
   - **关键增量（强烈建议同批或次批加入，~15 LOC）**：在 `fx3_mhi_net`（`mhi_net.c`）增加 `tx_ring_full` / `tx_queue_stopped` / `ul_cb_cnt` debugfs 或 `ethtool -S` 计数，因为今天已实证 `mhi_ndo_xmit` 的 512-TRE 堵死完全不会出现在 `dmesg` 或 `ip -s link` 的 `dropped` 字段里（只能靠 `tc -s qdisc` 倒推）；
   - 基于 `vroot2` + factory `qca_cld3_wlan`（`b6adc329`）+ stock ini（`202fbf62`）重打包 `vendor.img`，经 G0 离线门禁核验后在用户批准下刷入，执行下方 §6 回归矩阵。
2. **数据驱动分级后续（仅当加固 Stage1b 实测数据证明需要时）**：
   - 若加固 Stage1b 下 `rmnet_mhi0` UL 不再堵死、teardown `< 2 s`、0 `mdm_errfatal` → **问题收口**；
   - 若 `rx_ind_tx_down > 0` 且 teardown 仍 `> 5 s` → 实施 **Stage 2a**（收到 `tx_info_valid && !tx_info` 时 `netif_stop_queue(rmnet_mhi0)`，恢复时 `netif_wake_queue`）；
   - 若 `rx_ind_tx_down == 0` 且 `rx_ind_grant_bytes == 0` 且 512-TRE 停摆或 WDS 70–90 s 超时仍复现 → 实施 **Stage 3**（`dfc_qmi` 绑定 `DFC_SERVICE_ID_V01` 下发 `QMAP_DFC_CONFIG`，同步审查 `mhi_pci_generic` `IP_HW0` UL doorbell/LPM 行为）。
3. **并行 P1 根治项 — 修复 5.15 warm-SSR（`mhi_pci_generic` `-25` / `esoc0` `-5`）**：
   - 不阻塞数据面验证，但只要 warm-SSR 不修，任何偶发 `pm-service` vote drop 仍会把 modem 永久打离线直至物理冷启动。

---

## 6. 回归防控方案（核心交付）

### 6.1 固定验收矩阵（G0–G6）

> **硬约束**：所有测试严格禁止 `svc data disable/enable`、`stop vendor.qcrild`、`stop per_mgr`、活体 `rmmod/insmod`、`CNSS dev_boot powerup`。每次刷机最多执行 **2 个 boot 周期**，任何门禁 FAIL 立即停手抓 `opporeserve5` 槽位与 `radio`/`dmesg` 报告，不循环重试。

| 门禁 | 场景 | 执行方式 | 通过判据（PASS） | 失败判据（FAIL） | 精确命令 |
|---|---|---|---|---|---|
| **G0** | **刷前离线门禁**（宿主机） | 打包 `vendor.img` 后、刷机前必跑 | (1) `fx3_rmnet_ctl.ko`/`fx3_mhi_net.ko`/`rmnet.ko`/`qca_cld3_wlan.ko` sha256 与目标一致；(2) `modules.dep` 覆盖 `modules.load` 及延迟加载全部 `.ko`；(3) `file_contexts` 标签分布与 `vroot2` 基线一致（`same_process_hal_file=147`, `vendor_qti_init_shell_exec=14`, `vendor_firmware_file=61`）；(4) `WCNSS_qcom_cfg.ini` 的 `gInterfaceChangeWait=0`、`gRuntimePM=0` 均在 `END` 行之前 | 任一项不符（**一票否决，禁止刷入**） | `sha256sum <staged_ko>`; `grep -nE "gInterfaceChangeWait|gRuntimePM|^END$" WCNSS_qcom_cfg.ini`; 对比 `vroot2` 标签统计脚本 |
| **G1** | **冷启动基线**（uptime `90–120 s`） | 物理冷启动进桌面后只读检查 | `sys.boot_completed=1`；`getenforce=Enforcing`；`remoteproc3 (esoc0)=running`；MHI 设备数 **≥ 28**（含 `mhi1_IP_HW0`、`mhi1_RMNET_CTL`）；`vendor.radio.qcril_pre_init_lock_held=0`；`gsm.version.baseband=Q_V1_P14,Q_V1_P14`；`gsm.sim.state=LOADED,ABSENT`（或 `READY,ABSENT`）；`rmnet_mhi0` UP（MTU 16384）；`wlan0` UP；模块 sha256 全部回读一致 | MHI `< 25`、`esoc0 != running`、`pre_init_lock_held=1`、SIM `UNKNOWN`、`rmnet_mhi0` 缺失、hash 不符 | 见 §6.2 `fx3-health-check.sh`（自动覆盖 G1 全部项） |
| **G2** | **蜂窝数据面与 UL 环健康**（WiFi OFF，持续 60 s） | WiFi 关闭态下验证 `ctnet` 连通性与流量压力（防 512-TRE 隐性堵死） | `ip route get 223.5.5.5` 走 `rmnet_data*`；`ping -c5 -W3 223.5.5.5` **5/5**；DNS 解析 `ping -c3 -W3 alidns.com` **3/3**；连续发 ~200+ 包（如 `ping -c100 -i0.1 -s512 223.5.5.5`）后 **`tc -s qdisc show dev rmnet_mhi0` 的 `backlog 0p`、`dropped 0`**，且 `rmnet_mhi0` TX 包数增长 ≥ 100 | `ping` 丢包、DNS 失败、`rmnet_mhi0` qdisc `backlog > 0` 持续不降或 `dropped > 0`、`rmnet_data2` TX≫`rmnet_mhi0` TX | `ip route get 223.5.5.5`; `ping -c5 -W3 223.5.5.5`; `ping -c100 -i0.1 -s512 223.5.5.5`; `tc -s qdisc show dev rmnet_mhi0`; `grep rmnet /proc/net/dev` |
| **G3** | **WiFi ON → OFF 蜂窝提升切换**（受控 1–2 次，每次驻留 60 s） | 在 UI 或 `cmd wifi set-wifi-enabled disabled` 关 WiFi（仅切 WiFi，绝不碰 `svc data`） | WiFi 干净断开（`psoc idle timer is disabled`，0 `qdf_wait` 卡死）；`ctnet` 在 `< 10 s` 内成为默认路由且 `ping -c5 223.5.5.5` 5/5；**0 次 `mdm_errfatal`**；**0 次 `esoc0: power-up vote dropped`**；MHI 数不变；`rmnet_mhi0` `backlog 0p` | 任何 `mdm_errfatal`、USB/ADB 掉线、MHI 掉数、`ctnet` 报 `0xffff`/`0x1001`、UL 环积压 | 切前后各跑一次 `fx3-health-check.sh` + `dmesg \| grep -E "mdm_errfatal\|power-up vote\|Recovery failed\|qdf_wait"` |
| **G4** | **`ctnet` 建链 → 拆除 → 重建循环**（受控 **N = 2 次**，靠 WiFi ON→OFF 自然触发，禁用 `svc data`） | Cycle 1: WiFi OFF 验通（G2）→ WiFi ON（触发 `ctnet` 拆除，等 ≥ 15 s）→ WiFi OFF（触发 `ctnet` 重建，等 ≥ 30 s 验通）；Cycle 2 重复一次 | (1) 每次 WiFi ON 触发 `ctnet` teardown：`DISCONNECTING → DISCONNECTED` 耗时 **`< 2.0 s`**（Stage1b+；stub 仅记录基线）；(2) 0 次 `RIL did not send data call list changed event ... 70 seconds`；(3) 0 次 `DataCallTimerExpiredMessage`；(4) 0 次 `qmi_client_send_msg_sync returns : -3`；(5) 0 次 `0x1001` / `0xffff`；(6) 重建后 `rmnet_data*` 新 IP + 默认路由正常、`ping` 5/5、`rmnet_mhi0` `backlog 0p`；(7) IMS `rmnet_data1` 全程保持 `CONNECTED` | teardown `> 5 s`、出现 `rc=-3` / `0x1001` / `0xffff` / `DATA_STALL` / `PENDING_TEAR_DOWN_ALL`、重建失败、IMS 掉落 | `dumpsys telephony.registry \| grep notifyDataConnectionForSubscriber \| tail -20`; `logcat -b radio -d -v threadtime \| grep -E "onTearDown\|DataCallTimerExpired\|returns : -3\|respErr=5\|0x1001\|PENDING_TEAR_DOWN" \| tail -30` |
| **G5** | **QMAP 计数器完整性**（Stage1b+ 适用） | G4 两轮循环完成后读取 debugfs | `rx_invalid==0`, `rx_err==0`, `tx_err==0`, `in_reset==0`；**`tx_ctl_fallback==0`**（加固版铁律）；`tx_inband_ack == rx_dfc_ind + rx_end_marker`；`tx_inband_invalid == rx_dfc_ind_short`；记录 `rx_ind_tx_down` / `rx_ind_grant_bytes` / `rx_end_marker` 供 Stage 2 决策 | `tx_ctl_fallback > 0`、`in_reset > 0`、`tx_err > 0`、恒等式不成立 | `cat /sys/kernel/debug/fx3_rmnet_ctl/stats` |
| **G6** | **Errfatal / Vote-drop 静置观察窗**（10 min） | 完成 G1–G5 后保持设备在线静置 10 min（WiFi ON 或 OFF 均可，不息屏重启） | 10 min 后 `adb` 响应正常；MHI 数不变（≥ 28）；`esoc0=running`；0 `mdm_errfatal`；0 `power-up vote dropped`；0 `DATA_STALL`；`rmnet_mhi0` `backlog 0p` | 任何 modem 掉线、`esoc0 offline`、USB 失联、数据停摆 | `fx3-health-check.sh` + `cat /proc/uptime` |

---

### 6.2 只读自检脚本设计（`fx3-health-check.sh`）

#### 放置与运行建议
1. **仓库留档（单一事实源）**：`fx3_device_analysis/bringup-20261207/tools/fx3-health-check.sh`（后续由协调方入库）。
2. **设备端按需只读调用（推荐日常使用）**：放于 `/data/local/tmp/fx3-health-check.sh`（`chmod 0755`），每次验收前后由协调方执行 `adb -s 7f95dee9 shell "su -c 'sh /data/local/tmp/fx3-health-check.sh'"`。
3. **开机自动运行（可选持久化）**：在 `/data/adb/service.d/fx3-boot-healthcheck.sh` 中后台 `sleep 95` 后调用上述脚本（等待 `boot_completed=1` + `qcrild` + `ctnet`/`IMS` 就绪），将摘要写入 `/data/local/tmp/fx3_health/<ts>.txt`（保留最近 10 份，避免占满空间）。
4. **安全属性**：**100% 纯只读**，不执行任何 `setprop`/`svc`/`stop`/`insmod`/`rmmod`/`iptables`/`ip route` 写操作，不会触发任何已知禁区。

#### 完整脚本内容

```sh
#!/system/bin/sh
# fx3-health-check.sh — Find X3 (PEDM00) 5.15 Modem/RMNET/WiFi Read-Only Health Check
# Strictly read-only: NO svc data, NO stop/start, NO module ops, NO sysctl writes.

TS=$(date +%Y%m%d-%H%M%S 2>/dev/null || echo "unknown")
OUT_DIR="/data/local/tmp/fx3_health"
mkdir -p "$OUT_DIR" 2>/dev/null
OUT_FILE="$OUT_DIR/health-$TS.txt"

FAIL=0
WARN=0

log() { echo "$1" | tee -a "$OUT_FILE"; }
pass() { log "[PASS] $1"; }
warn() { WARN=$((WARN + 1)); log "[WARN] $1"; }
fail() { FAIL=$((FAIL + 1)); log "[FAIL] $1"; }

log "=== FX3 READ-ONLY HEALTH CHECK @ $TS (uptime: $(cat /proc/uptime 2>/dev/null)) ==="

# 1. Basic OS & SELinux
BOOT=$(getprop sys.boot_completed)
ENF=$(getenforce 2>/dev/null)
[ "$BOOT" = "1" ] && pass "boot_completed=1" || fail "boot_completed=$BOOT"
[ "$ENF" = "Enforcing" ] && pass "SELinux=Enforcing" || warn "SELinux=$ENF"

# 2. ESOC & MHI
RPROC3=$(cat /sys/class/remoteproc/remoteproc3/state 2>/dev/null)
MHI_CNT=$(ls /sys/bus/mhi/devices/ 2>/dev/null | wc -l | tr -d ' ')
[ "$RPROC3" = "running" ] && pass "remoteproc3(esoc0)=running" || fail "remoteproc3(esoc0)=$RPROC3"
if [ "${MHI_CNT:-0}" -ge 28 ] && [ -e /sys/bus/mhi/devices/mhi1_IP_HW0 ] && [ -e /sys/bus/mhi/devices/mhi1_RMNET_CTL ]; then
    pass "MHI_devices=$MHI_CNT (IP_HW0 + RMNET_CTL present)"
else
    fail "MHI_devices=$MHI_CNT (missing IP_HW0 or RMNET_CTL)"
fi

# 3. Baseband / SIM / qcrild init lock
BB=$(getprop gsm.version.baseband)
SIM=$(getprop gsm.sim.state)
LOCK=$(getprop vendor.radio.qcril_pre_init_lock_held)
[ "$LOCK" = "0" ] && pass "qcril_pre_init_lock_held=0" || fail "qcril_pre_init_lock_held=$LOCK"
echo "$BB" | grep -q "Q_V1_P14" && pass "baseband=$BB" || fail "baseband=$BB"
echo "$SIM" | grep -qE "LOADED|READY" && pass "sim.state=$SIM" || fail "sim.state=$SIM"

# 4. RMNET & MHI UL ring backlog check (catches 512-TRE silent stall!)
if ip link show rmnet_mhi0 >/dev/null 2>&1; then
    QDISC=$(tc -s qdisc show dev rmnet_mhi0 2>/dev/null | tr '\n' ' ')
    BACKLOG=$(echo "$QDISC" | sed -n 's/.*backlog [0-9]*b \([0-9]*\)p.*/\1/p')
    DROPPED=$(echo "$QDISC" | sed -n 's/.*dropped \([0-9]*\).*/\1/p')
    RM_TX=$(awk '/rmnet_mhi0:/{print $11}' /proc/net/dev)
    D2_TX=$(awk '/rmnet_data2:/{print $11}' /proc/net/dev)
    D2_RX=$(awk '/rmnet_data2:/{print $3}' /proc/net/dev)
    if [ "${BACKLOG:-0}" -eq 0 ] && [ "${DROPPED:-0}" -eq 0 ]; then
        pass "rmnet_mhi0 qdisc healthy (backlog=0p dropped=0 mhi_tx=${RM_TX:-0} data2_tx=${D2_TX:-0} data2_rx=${D2_RX:-0})"
    else
        fail "rmnet_mhi0 UL STALL/DROP (backlog=${BACKLOG:-?}p dropped=${DROPPED:-?} mhi_tx=${RM_TX:-0} data2_tx=${D2_TX:-0} data2_rx=${D2_RX:-0})"
    fi
else
    fail "rmnet_mhi0 missing"
fi

# 5. QMAP debugfs stats (Stage1b+ only; stub has no debugfs)
if [ -r /sys/kernel/debug/fx3_rmnet_ctl/stats ]; then
    STATS=$(cat /sys/kernel/debug/fx3_rmnet_ctl/stats | tr '\n' ' ')
    log "[INFO] fx3_rmnet_ctl/stats: $STATS"
    FB=$(echo "$STATS" | sed -n 's/.*tx_ctl_fallback[=: ]*\([0-9]*\).*/\1/p')
    RST=$(echo "$STATS" | sed -n 's/.*in_reset[=: ]*\([0-9]*\).*/\1/p')
    [ "${FB:-0}" -eq 0 ] && pass "qmap tx_ctl_fallback=0" || fail "qmap tx_ctl_fallback=$FB"
    [ "${RST:-0}" -eq 0 ] && pass "qmap in_reset=0" || fail "qmap in_reset=$RST"
else
    warn "fx3_rmnet_ctl/stats absent (stub module or debugfs unmounted)"
fi

# 6. Radio log fatal markers (WDS rc=-3 / 0xffff / DATA_STALL / 90s timer)
RADIO_ERR=$(logcat -b radio -d 2>/dev/null | grep -cE "qmi_client_send_msg_sync returns : -3|DataCallTimerExpiredMessage|reason=DATA_STALL|PENDING_TEAR_DOWN_ALL|respErr=5 cid=-1")
[ "${RADIO_ERR:-0}" -eq 0 ] && pass "radio_fatal_markers=0" || fail "radio_fatal_markers=$RADIO_ERR (check WDS rc=-3 / DATA_STALL / 0xffff)"

# 7. dmesg fatal markers (mdm_errfatal / vote drop / warm-SSR -25)
DMESG_ERR=$(dmesg 2>/dev/null | grep -cE "mdm sent errfatal interrupt|esoc0: power-up vote dropped|Recovery failed: -25|rproc_boot failed: -5")
[ "${DMESG_ERR:-0}" -eq 0 ] && pass "dmesg_modem_fatal=0" || fail "dmesg_modem_fatal=$DMESG_ERR"

# 8. WiFi invariants (factory b6adc329 + stock ini SELinux + END order + /dev/wlan)
QCA_SHA=$(sha256sum /vendor/lib/modules/5.15/qca_cld3_wlan.ko 2>/dev/null | awk '{print $1}')
INI="/vendor/firmware/wlan/qca_cld/qca_cld3_wlan/WCNSS_qcom_cfg.ini"
INI_CTX=$(ls -Z "$INI" 2>/dev/null | awk '{print $1}')
echo "$QCA_SHA" | grep -q "^b6adc329" && pass "qca_cld3_wlan=factory(b6adc329)" || warn "qca_cld3_wlan_sha=$QCA_SHA"
echo "$INI_CTX" | grep -q "vendor_firmware_file" && pass "WCNSS_ini_ctx=$INI_CTX" || fail "WCNSS_ini_ctx=$INI_CTX"
[ -L /dev/wlan ] && pass "/dev/wlan symlink present" || fail "/dev/wlan missing"

# 9. Module identity summary
log "[INFO] module_hashes:"
sha256sum /vendor/lib/modules/5.15/fx3_rmnet_ctl.ko /vendor/lib/modules/5.15/fx3_mhi_net.ko /vendor/lib/modules/5.15/rmnet.ko 2>/dev/null | while read -r line; do
    log "  $line"
done

# Prune old logs (keep latest 10)
ls -1t "$OUT_DIR"/health-*.txt 2>/dev/null | tail -n +11 | xargs rm -f 2>/dev/null

if [ "$FAIL" -eq 0 ]; then
    log "=== SUMMARY: PASS (FAIL=0, WARN=$WARN) -> $OUT_FILE ==="
    exit 0
else
    log "=== SUMMARY: FAIL (FAIL=$FAIL, WARN=$WARN) -> $OUT_FILE ==="
    exit 1
fi
```

---

### 6.3 改动类型 → 必跑验收用例映射表

| 改动类型 | 必跑门禁 | 原因 |
|---|---|---|
| 改动 `fx3_rmnet_ctl.ko`（stub / stage1b / Stage 2/3） | **G0 + G1 + G2 + G3 + G4 + G5 + G6**（全套） | 直接触及 `DFC_IND` ACK 通道、UL 环消费、WDS teardown 时长与 `mdm_errfatal` 风险 |
| 改动 `fx3_mhi_net.ko` 或 `rmnet.ko` | **G0 + G1 + G2 + G4 + G6** | 直接触及 `mhi1_IP_HW0` UL 环、`netif_stop_queue`、QMAP 封装与 ioctl |
| 改动 `qca_cld3_wlan.ko` / `WCNSS_qcom_cfg.ini` / `cnss2.ko` | **G0 + G1 + G3 + G6**（另加 WiFi 自身连网与吞吐） | 易引入 logo 卡死、SELinux `-13` 或 `gInterfaceChangeWait` 失效导致 `qdf_wait` 卡死 |
| 改动 `qcom_esoc.ko` / `mhi_pci_generic.ko` / `init.*modem*.rc` | **G0 + G1 + G2 + G3 + G6**（若修 warm-SSR 需专测 1 次受控 SSR） | 直接触及 MHI 通道数、`qcril_pre_init_lock_held` 与 `esoc0` 恢复 |
| 仅重打包 `vendor.img`（含新增相机/传感器等非基带 `.ko`） | **G0 + G1 + G2** | 防止 `vroot2` SELinux 标签退化、`modules.dep` 漏条目或误覆盖基带/WiFi 模块 |
| 改动 `boot.img`（`msm_drm.ko` / 音频 / ramdisk） | **G1 + G2**（基带快检） | 确认核心 MHI/QRTR/IPC 未受 boot ramdisk 回归影响 |

---

## 7. 风险与下一步建议

1. **当前设备需物理冷启动恢复**：
   - 如 §1 所示，在只读取证期间（`13:57:17 CST`，`uptime 738.375 s`），设备因持续 `0xffff` 自动触发了 `pm-service` `esoc0` vote drop，撞上 5.15 warm-SSR `-25` 缺陷，当前 `remoteproc3 (esoc0) = offline`、`MHI = 5`、`rmnet_mhi0` 消失。
   - **全部现场证据（包括 `bc=2228` slot 4、`radio-wifioff-1348.log`、`dmesg_1357.log`、`radio_1357.log`）均已完整拉回宿主**。待协调方复核本报告后，可请用户执行一次物理冷启动（或直接进 `fastbootd` 刷加固 Stage1b），**避免在熄屏/AOD 态用 `adb reboot`**。
2. **下一步执行顺序（待协调方与用户批准）**：
   - **Step 1**：离线构建**加固版 Stage1b `fx3_rmnet_ctl.ko`**（4 处代码 + 2 计数器，零 `RMNET_CTL` UL fallback）+ 可选 `fx3_mhi_net.ko` UL ring-full 遥测；通过 ABI/CRC/CFI 门禁与 **G0** 打包门禁后，生成新 `vendor.img`（回滚镜像：`vroot2` `f5112a3b` 或 `vendor-stub-test.img` `6cf8044f`）。
   - **Step 2**：刷入后冷启动，将 `fx3-health-check.sh` 推至 `/data/local/tmp/`，严格按 **G1 → G2（100 包 UL 环体检）→ G3 → G4（N=2）→ G5 → G6** 顺序验收。
   - **Step 3**：根据 G4 teardown 时长与 G5 计数器决定是直接收口，还是进入 Stage 2a（`tx_down` 队列门控）/ Stage 3（`dfc_qmi` `DFC_CONFIG`）；同步推进 P1 warm-SSR 修复。

---

## 附录：实机只读取证命令清单（2026-12-09 13:53–13:58 CST）

所有命令均为严格只读，未修改设备任何分区、属性、服务或内核模块：
- `13:53:xx CST`: `dmesg`、`logcat -b radio -d -v threadtime`、`logcat -b main,system -d -v threadtime`、`adb pull /data/local/tmp/dmesg-wifioff-1348.log`、`exec-out cat /data/local/tmp/radio-wifioff-1348.log`；
- `13:53:33 CST`: `ip -br addr`、`ip route show table all`、`ip rule show`、`/proc/net/dev`、`lsmod`、`sha256sum /vendor/lib/modules/5.15/{fx3_rmnet_ctl,fx3_mhi_net,rmnet,qca_cld3_wlan}.ko`、`dumpsys telephony.registry`、`dumpsys connectivity`、`dumpsys phone`、`dumpsys activity service TelephonyDebugService`；
- `13:54:xx CST`: `dd if=/dev/block/sdf17 bs=4096 skip=1024 count=1`（核对 `bc=2228`）与 `skip=3073 count=512`（slot 4）并通过 `fx3_slot_timeline.py` 解析；
- `13:55:xx CST`: `ip -s -d link show rmnet_mhi0 / rmnet_data0..2`、`tc -s qdisc show dev rmnet_mhi0 / rmnet_data2`；
- `13:56:02 CST`: `ps -ef`、`netmgrd`（PID 1532）全部 53 线程 `/proc/1532/task/*/stack`；
- `13:57:xx CST`: 实况捕获 `pm-service` `esoc0` vote drop 后的 `dmesg_1357.log`、`radio_1357.log`、`WCNSS_qcom_cfg.ini` SELinux 上下文与尾部、`qrtr-lookup`、`MHI` 数量（`5`）及 `remoteproc3`（`offline`）。
