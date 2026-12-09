# Find X3 (PEDM00) “信号 0 / 无服务 / 无数据”只读定位报告

- 日期：2026-12-09（设备墙钟 CST）
- 设备：7f95dee9，PEDM00 / SM8250，内核 `5.15.197-o-g5f6c469e916c-dirty`
- 连接方式：USB `adb -s 7f95dee9` 在线；WiFi adb `192.168.144.247:5555` 仍 `No route to host`；8T OTG `192.168.144.228:5555` 不可达
- 方法：只读抓取（getprop / dumpsys / logcat / ip / ps / `su -c` 只读 dmesg）。未重启、未改 APN/设置/固件、未刷机
- 快照窗口：设备开机约 09:19，证据覆盖 09:20:41–09:41 本地时间；09:34:28 后 WiFi 被接通（非本 Agent 操作），下文标注

## 1. 当前状态（09:41 复核，与 09:33 快照一致）

```
gsm.sim.state        = LOADED,ABSENT
gsm.operator.alpha   = CHN-CT,            numeric=46011
gsm.network.type     = NR_SA,Unknown
gsm.version.baseband = Q_V1_P14,Q_V1_P14
ro.boot.bootreason   = reboot             ← 本次启动类型为 reboot（非 cold/shutdown）
Phone0: IN_SERVICE (voice LTE / data NR_SA, HOME, CHN-CT)
        LTE: rssi=-51 rsrp=-75 rsrq=-8 level=4
        NR : ssRsrp=ssRsrq=ssSinr=csiRsrp=2147483647(INT_MAX,无效) level=0
        primary=CellSignalStrengthLte
        mDataConnectionState=0            ← 框架侧蜂窝数据未连接
Phone1: OUT_OF_SERVICE / NOT_REG_SEARCHING, mDataConnectionState=-1（无卡，正常）
Active default network: 113 = WiFi（09:34:28 起，192.168.2.169）
蜂窝 rmnet_data2: 内核仍挂 10.81.73.236/29（残留地址），无默认路由；
  09:33（WiFi 接管前）ping 223.5.5.5 → Network is unreachable
IMS rmnet_data1: IPv6 CONNECTED/VALIDATED（network 101，09:20:54 建立，至今存活）
模块/进程: mhi_dev_uci / mhi_pci_generic / fx3_mhi_net / fx3_rmnet_ctl / rmnet /
  qrtr_mhi / qcom_esoc 均已加载；qcrild(6016) / qcrild2(6018) 在跑；
  /dev/subsys_esoc0、/sys/bus/mhi/devices/mhi1_* 齐全；
  remoteproc: lpass / ssc(SLPI) / turing(CDSP) / esoc0 全部 running；
  PCI 0002:01:00.0 [17cb:0306] SDX55M 在位
```

结论先行：**基带没有死**——SIM、注册、LTE 信号、IMS、NAS_QMI 全都活着；
坏掉的是两件事：(A) NR 测量无效导致界面按 NR 取图标时显示 0 格；
(B) ctnet 数据承载在一次 teardown 后把 QMI WDS 卡死，此后每次建链都超时。

## 2. 时间线（dumpsys telephony.registry 历史 + radio logcat，本地时间）

```
09:20:15  WiFi 关闭 (wifiEnabled=false)，屏幕开
09:20:41  phone0 POWER_OFF (subId=-1)     ┐
09:20:43  phone1 POWER_OFF (subId=-1)     │ 开机初始化序列，不是事后 radio power cycle；
09:20:44  phone0 OUT_OF_SERVICE           │ 其后无第二个 POWER_OFF 事件
09:20:47  phone0 IN_SERVICE NR_SA CHN-CT  ┘
09:20:54  CTNET(id0,netId100) CONNECTING; IMS(id1,netId101) CONNECTING
09:20:55  IMS CONNECTED; CTNET CONNECTED (NR)
          rmnet_data2: 10.81.73.236/29 + IPv6, DNS 218.6.200.139/61.139.2.69,
          0.0.0.0/0 -> 10.81.73.237 rmnet_data2   ← 同一 APN 配置此刻完全可用
09:21:26  CTNET DISCONNECTING             ← 触发原因：存活日志里无直接记录（见 §5）
09:22:36  CTNET DISCONNECTED, LOST_CONNECTION(0x10004)   ← DISCONNECTING 挂了整整 70.0s
09:22:36–47 netId 102–106 重试：CONNECTING→DISCONNECTED 均在 ~20ms 内以
          OEM_DCFAILCAUSE_1(0x1001) 被拒。qcril 原文：
          [CallSM_0] Processing SetupDataCall in DisconnectingState
          [DisconnectingState] Setupdatacall with the same parameters is requested
          371< setupDataCallResponse respErr=0 cid=0{4097,-1,...}
09:22:43  RAT switched NR_SA -> LTE (voice, cell 131714356, earfcn 1850, band3)
          OplusNetworkManagerImpl: dataNetworkType: NR, displayNetworkType: NONE
09:22:56  [DisconnectingState] Timer expired for DeactivateDataCall
          [CallSM_0] Going to DisconnectedState; deactivateDataCallCompleted = 0
          （定时器 = persist.vendor.radio.shutdown_deactivate_timer = 90s，
           即 teardown 是被 90s 定时器强行掐断的，modem 侧从未确认完成）
09:22:57  netId107 CONNECTING → qcril 09:23:06 才处理（先销毁 WDS endpoint）
09:23:46  [WDSModemEndPoint] QMI_WDS_SET_DEFAULT_PROFILE_NUM_V01
          qmi_client_send_msg_sync returns : -3     ← QMI 超时，无任何响应
09:24:06  setupDataCallResponse respErr=5 cid=-1{65535,...} → ERROR_UNSPECIFIED(0xffff)
09:24:22–09:33:30  netId 108–112 同样模式：每次 CONNECTING 约 60s 后 respErr=5
          （间隔含框架退避 15s/20s/40s/60s/120s…，09:33:30 失败后下次重试排到 09:37:30）
09:34:28  WiFi CONNECTED (netId113, 192.168.2.169) 成为默认网络 ← 他方/用户操作，
          本 Agent 未动任何设置；此后蜂窝失败被 WiFi 掩盖，
          截至 09:41 registry 无新的蜂窝 CONNECTING 事件
09:37:53  RIL[1] NAS: qmi_client_send_msg_sync returns : 0   ← NAS 仍秒回（对照组）
09:41     复核：LTE rsrp=-75 level4、NR 全 INT_MAX level0、mDataConnectionState=0 不变
```

## 3. 根因判定

### 3.1 数据面（主根因，与 12-08 已定性问题完全同型复发）

**ctnet teardown 经 `fx3_rmnet_ctl`（drop-logging stub，无完整 RMNET_CTL QMAP flow ACK）+
`fx3_mhi_net` 时挂死 → qcril `CallStateMachine` 卡在 DisconnectingState →
90s 定时器强行进入 Disconnected → 此后每次 QMI WDS 同步请求（建链、
SET_DEFAULT_PROFILE_NUM 等）全部 `rc=-3`（QMI_TIMEOUT_ERR）→ `respErr=5`。**

证据链（每条均有上行日志原文，见 §2）：70.0s 的 DISCONNECTING（12-08 正常冷启动为
248ms）、DisconnectingState 内秒拒新连接（OEM_DCFAILCAUSE_1=4097）、
`deactivateDataCallCompleted = 0`、其后 WDS rc=-3 ×6 次计数、以及内核侧
`rmnet_data2` 孤儿 IP（框架已 DISCONNECTED、主路由表无默认路由，但接口地址不回收）。
选择性卡死：同一 modem 上 NAS（node 3:58）秒回、IMS PDN（cid0，teardown 前建立）
保持 CONNECTED/VALIDATED —— 卡死的是 WDS/DSD 数据面任务，不是整个基带，
与 12-08 `data-20261208/ANALYSIS.md` 第 1–2 节的判定逐字对应
（当时：22:27:28 teardown 挂 70s → 其后 WDS/DSD 全 rc=-3、respErr=5）。

### 3.2 “信号 0 格”（次生，与 NR 测量无效同类、但表现形式不同）

- LTE 服务小区有效且持续更新：radio 日志 09:22–09:34 多次
  `qcril_cell_location_to_ril_cell_info_v12: Serving cell rsrp: -75x … output signal Strength: 31`，
  registry LTE rsrp=-75/rsrq=-7~-8、level=4、band3、PLMN 46011。
- NR 测量全无效：`ssRsrp/ssRsrq/ssSinr/csi*=2147483647, level=0`；
  `CellInfoNr{mRegistered=YES, mBands=[], mMcc/mMnc=null, mNrArfcn 掩码}`（身份为空）；
  `mPhysicalChannelConfigs` 报 PrimaryServing=NR 但全部字段为 0；
  OPLUS 网络管理日志：`Original dataNetworkType: NR, displayNetworkType: NONE`。
- 但 NR 并非未注册：PS 域 NR `HOME`、availableServices=[DATA,MMS]；
  NAS 日志 `nr5g_srv_status_info val 1`、`NR5G arfcn found`（09:22:48 起多次）。
  即 modem 侧判 NR 已服务，AP 侧拿不到 NR 测量值，界面按 NR 图标取数 → 0 格。

与历史的异同（问题 3）：
- **同类**：12-08 已定性“异常 hang/强断电或反复热重启后 SDX55M NR 测量退化
  （`RSRP -32768`→框架 `ssRsrp=-140 level=0`），真冷启动恢复 `ssRsrp=-81 level=2`”
  （`data-20261208/DEVICE-RUN.md`、`ANALYSIS.md §3`、仓库 PROGRESS boot47 条目）。
  本次 `ro.boot.bootreason=reboot`，属热重启类，与该退化条件吻合。
- **不同**：12-08 那次 qcril 报 `RSRP: -32768` 并叠加了“熄屏→信号指示被关”的解释；
  本次屏幕常亮（`mWakefulness=Awake`、`DeviceStateMonitor: shouldEnableSignalStrengthReports … mIsScreenOn:true`，09:34:29），
  且 NR 字段是 `INT_MAX`（CellInfoNr 路径），LTE 测量却完好。
  所以本次不是熄屏指示抑制，是 NR 测量本身无效；机制细节（NAS NR sig-info
  valid 位路径）与 12-08 同源，但证据形式不同，不应混为同一行日志。

### 3.3 subsystem_ramdump 循环 —— 证伪：不是子系统崩溃循环（问题 2 前半）

独立核实的事实：

- 每 ~5s 拉起的是 init 服务 `vendor.ss_ramdump`（日志时间戳 09:34:35/40/45/50…）：
  定义于 `/vendor/etc/init/hw/init.qcom.rc:507` 与 `init.wlan.qcom.rc:477`
  （两处重复定义，`disabled`、`class main`、**无 oneshot**）；
  由 `on property:persist.vendor.ssr.enable_ramdumps=1`（两 rc 文件 541/510 行）
  触发 `start`。
- 二进制每次以 255 退出：
  `E/subsystem_ramdump: Unable to open /sys/module/subsystem_restart/parameters/enable_ramdumps`
  —— 该 sysfs 路径在本移植内核上**不存在**
  （`ls /sys/module/subsystem*` 无结果，`/proc/modules` 无 subsystem_restart）。
  init 对非 oneshot 服务自动重启 ⇒ 5s 循环。`KernelSU: unmark … exec` 只是执行标记，
  与崩溃无关。
- 无崩溃证据：`/data/vendor/ramdump_ssr/` 为空（0 个文件）；
  remoteproc 四个（lpass/ssc/turing/esoc0）全 `running`；
  `com.oplus.subsys(3605)` 主日志只有周期性 `OPLUS_LOG_LOAD`，
  无 exception/crash 行（仅 prop `sys.oplus.radio.subsys.exception=true` 存在，
  其写入者与时刻在存活日志中不可见，标记为未解释项，不作归因）。
- 保留意见：dmesg 环形缓冲已回绕（缓冲头时间戳 ≈1051s，约 09:37），
  故“无 SSR 日志”只覆盖存活窗口；开机早期是否出现过 SSR 不能靠现存 dmesg 排除。
  但 09:20:47 起注册连续、09:41 remoteproc/NAS 正常、ramdump 目录为空，
  没有任何正证据支持“ADSP/CDSP/SLPI 崩溃循环”，更不支持它与 NR 无效测量相关。

### 3.4 qrtr_data_ingress node9 msg 0x22 —— 与基带无关的可能性高，身份未定（问题 2 后半）

存活 dmesg 窗口内（uptime ~896s 起）：每 2.0s 一条
`src=9:11 dst=1:16574 len=401 qmi_type=4 txn=<递增> msg=0x22`（指示类），
窗口最前几条 len=3495/3529，约 uptime 910s 后稳定为 401；每条在日志里出现两次
（两层各记一次）。`qrtr-lookup` 显示 node 9 port 11 = service 400 v1（`<unknown>`），
而 SDX55M 的 NAS/WDS/DSD 在 node 3（port 58/63/71）。即：
消息源不是基带 node 3，目的地是 AP 侧动态端口 16574 的某个客户端，
同期 NAS（node3:58）对 LTE/NR 注册与信号轮询持续秒回。
`/proc/net/qrtr` 不存在、`ss` 不显示 AF_QRTR 套接字，
16574 的属主进程本次未能定位，故该服务身份**未验证**；
仅凭“每 2s、非 node3、与 NAS 正常并存”可排除其为 NR 测量失效的直接原因，
不能排除它本身是某个 non-modem 子系统的正常周期指示。

## 4. 与冷启动正常态对比

| | 12-08 冷启动正常（DEVICE-RUN） | 12-08 故障热启动（ANALYSIS） | 本次 09:19 bootreason=reboot |
|---|---|---|---|
| ctnet 建链 | CONNECTED，10.25.36.237/30 | 先 CONNECTED（22:27:01 双栈） | 先 CONNECTED（09:20:55 双栈） |
| teardown | 248ms 完成 | 挂 ~70s | 挂 70.0s，90s 定时器强掐 |
| 之后 WDS | WiFi 开关不再挂 | 全 rc=-3，respErr=5 | 全 rc=-3，respErr=5（≥6 次） |
| NR 信号 | ssRsrp=-81 level=2 | -140 level=0（RSRP -32768，熄屏叠加） | INT_MAX level=0（屏幕亮，LTE -75 level4） |
| 孤儿接口 | 无 | rmnet_data3 残留 IP | rmnet_data2 残留 IP |

即：本次是 12-08“故障态”的完整复发；冷启动快速 teardown 只说明该
teardown 挂死是间歇触发（12-08 文档亦记“残余风险仍在”），不是热重启独有。

## 5. 已排除假设 / 未验证项

已排除（有证据）：
- APN/鉴权/NR slice/URSP：同一 `_id=4713 ctnet` 于 09:20:55 在 NR 上双栈成功，
  `sliceInfo=null`；失败形态是超时（rc=-3/respErr=5），非网络拒绝码。
- SIM/注册/基带枚举：LOADED、IN_SERVICE、NAS 秒回（09:37:53 RIL[1] returns:0）、
  PCI/MHI/QRTR node3 服务齐全、baseband 版本正常。
- WiFi 接管触发本次 teardown：09:20:15 `wifiEnabled=false`，
  WiFi 直到 09:34:28 才连上（故障之后 13 分钟）。
- 熄屏关信号指示：屏幕 Awake、`shouldEnableSignalStrengthReports=true`。
- ADSP/CDSP/SLPI 崩溃循环：见 §3.3（ramdump 循环是 init 服务与不存在的
  sysfs 参数不匹配；remoteproc 全 running；ramdump 目录为空）。

未验证（存活日志已回绕丢失）：
- 09:21:26 DISCONNECTING 的直接触发者：radio/main 缓冲在抓取时已回绕
  （radio 缓冲现仅存 09:22:48 起）；registry 该时刻无 ServiceState 变化，
  WiFi 已排除。候选（框架 DataNetwork 评估/OPLUS 策略）无存活证据，不归因。
- node9 service400 的身份与 16574 属主（见 §3.4）。
- 开机早期（dmesg 回绕前）是否有过 SSR：无证据正无、亦无证据有。
- `sys.oplus.radio.subsys.exception=true` 与 `persist.vendor.ssr.enable_ramdumps=1`
  的置位时机/写入者。

另注噪音项（与本次故障无因果证据，但解释了日志为何易回绕）：
`flags_health_check UPDATABLE_CRASHING` 以约 0.5–2s 间隔被 init 反复 exec
（dmesg 可见 exec 650、651…725+），加 verbose RILQ，radio/dmesg 缓冲仅存数分钟。

## 6. 最小下一步（全部只读优先；不重启、不改设置除非协调者批准）

1. **修复方向（实现项，非本次执行）**：按 12-08 残余风险清单，
   把 `fx3_rmnet_ctl` 的 drop-stub 换成真实 RMNET_CTL（chan 109）QMAP
   control/flow-ACK，并审计 `fx3_mhi_net` 的 teardown 路径
   （IP_HW0 描述符/control 完成信号）。这是数据面的承重修复；
   动 APN/鉴权/slice 不会改变结果（已证伪）。
2. **下次正常启动（经批准的冷启动）时尽早落盘**：在 IN_SERVICE 后 ~2 分钟内
   抢存 `logcat -b radio -d` 与 `dmesg` 全量，捕获 teardown 触发瞬间与
   开机早期 SSR 有无（现缓冲数分钟即回绕，本次已丢失 09:21 触发段）。
3. **定位 node9:11 service400 属主**：用 AF_QRTR socket 诊断或内核 qrtr
   debug 接口把 dst port 16574 对应到进程，确认其为正常周期指示后关闭此线。
4. **可选降噪（需批准后改 prop）**：`vendor.ss_ramdump` 服务与不存在的
   `enable_ramdumps` 参数不匹配导致 5s 重启循环；给服务加 `oneshot`
   或处理该 persist prop 可消除日志噪音——与信号/数据故障无因果，仅卫生项。
5. NR 测量无效的已知恢复手段仍是真断电冷启动（12-08 已验证），
   但那需要协调者批准并与显示/sensor/s2idle 线错峰；本次未执行。

## 7. 关键证据摘录索引

完整 dumpsys telephony.registry 原始文本见同目录 `telephony.registry-20261209.txt`
（09:34 抓取，含 09:20–09:33 全量 notifyDataConnection 历史）。
逐条命令与输出摘录见同目录 `EVIDENCE.txt`。
