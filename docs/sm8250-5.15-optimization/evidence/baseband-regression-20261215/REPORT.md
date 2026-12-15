# Find X3 2026-12-15 基带/数据卡死现场日志分析（含 Codex Astra 6.3 独立复核修正）

- **原始日志**: `KernelSU_bugreport_2026-12-15_18_16.tar.gz`（用户通过 KSU 保存于 `/sdcard/`，本地副本 `raw/KernelSU_bugreport_2026-12-15_18_16.tar.gz`）
- **设备**: OPPO Find X3 `PEDM00` (`7f95dee9` / WiFi ADB `192.168.144.247:5555`)
- **内核/基线**: `5.15.197-o-g5f6c469e916c-dirty`，SELinux `Enforcing`，vendor SHA256 `a557580a...`（新 Stage 1–6 基线）
- **PHOENIX 上一启动槽位**: `raw/slots/20261215-182208.slot.bin`（`bootcount=2430`，`previous_slot=5`）
- **复核**: 经子代理 Codex Astra 6.3 medium 只读复核，**部分属实**；本报告已据此修正原报告中的过强/错误表述。
- **结论等级**: 故障现象/关键日志时间线 `VERIFIED`；根因 `HYPOTHESIS`（SDX55M/MHI/QRTR 静默停摆 与 QCRIL NAS 锁路径阻塞的组合）；“新 vendor 引入回归”既未证实也未排除（缺少同场景单变量 A/B）。

## 1. 结论（修正版）

**VERIFIED：**
- Find X3 在 Stage 1–6 vendor 基线上出现跨 RIL 实例（RIL0/RIL1）的 NAS/OEM QMI 同步请求连续超时（`qmi_client_send_msg_sync returns : -3`）。
- QCRIL NAS 锁路径存在长时间停顿：`HwBinder:5534_1 (TID 5695)` 于 `18:13:46.403` 打印 `LOCK NAS_CACHE_LOCK`，直到 `18:16:15.892` 才打印 `UNLOCK NAS_CACHE_LOCK`（约 **149.489 s**）。
- Framework 于 `18:14:40.446` 下发 `[0515] DEACTIVATE_DATA_CALL`，但 QCRIL `CallSM_0` 到 `18:16:15.919` 才在 `ConnectedState` 中处理该 serial（延迟 **95.473 s**，远超 Framework 70s 超时）；随后进入 `DisconnectingState` 并启动 90s 定时器。
- `ctnet` 于 `18:15:50.446` 报 70s 拆链超时，`18:15:50.493` `LOST_CONNECTION(0x10004)` / `DATA_STALL`；后续 `SetupDataCall` 返回 `4097 / OEM_DCFAILCAUSE_1`，飞行模式 `RIL_REQUEST_RADIO_POWER` 出现 `SingleDispatchRestriction` 排队/阻止。
- `dmesg.txt` 仅保留 `403.07–420.55 s` 约 17.47 s 窗口，其中只有 SLPI（`src=9:12`）QRTR，无 MPSS（`src=3:*`），未见 MHI/ESOC 错误或 panic/ hung_task；**但该窗口不能证明整个运行期 MPSS QRTR 已失联**。
- 启动日志 `bootlog/` 属于本次失败启动（18:05:13 启动，qcrild PID 5534/5536 与故障现场一致）；启动时 Stage 5A 已通过，MHI mission/IPCR/IP_HW0/CTL/EFS/net 就绪。
- 强制重启后恢复正常（当前 `192.168.144.247:5555`：`radio_ready`、`NR_SA`、`rmnet_data2` 有地址、ping 通）。

**HYPOTHESIS：**
- SDX55M 固件/MHI/QRTR 静默停摆，或主机调度/QCRIL NAS 锁竞争，或二者组合，均可形成此次故障；历史 12-10 MHI UL stall 与 12-09 WDS teardown 现场支持“静默停摆/数据面失联”方向，但本次缺少同刻 MHI ring、MSI、QRTR 进度现场，不能确认完全同根因，也不能混同两种历史现场。

**REJECTED / 修正项：**
- **REJECTED**：所有 NR 测量均无效、level 必为 0。`logcat.txt:10431-10433` 明确同时记录 `signalStrength 99, rsrp/rsrq/rsnnr=2147483647`（LTE/CS 为哨兵值）以及 **`ssRsrp 102, ssRsrq 11, ssSinr 108`（有效 NR SS 值）**，只有 `csiRsrp/csiRsrq/csiSinr=2147483647`。DSRM 的 `skip data stall recovery as in poor signal condition` 两次记录属实，但触发等级/原因仍需结合 `Signal strength:1` 和测量时效分析。
- **REJECTED**：将飞行模式 `RIL_REQUEST_RADIO_POWER` 阻塞直接全部归因于挂起的 serial 515。RIL1 在 `18:16:00.404` 曾允许 dispatch，后于 `18:16:11.546` 才限制；RIL0 在 `18:16:15.934` 曾允许，随后限制。更合理的假设是前一个 Radio Power 未完成 + 全局 NAS/HAL 阻塞形成请求排队；serial 515 只是同时挂起的因素之一。
- **REJECTED**：“全程无 AVC”。启动/关机日志确有 AVC（例如显示服务、bootanim、Bluetooth 拒绝），但未找到直接阻断 qcrild/MHI/ESOC/QRTR/netmgr 的拒绝；准确说法是“未发现与本次基带停摆直接相关的 SELinux 拒绝”。
- **REJECTED**：单纯断言“新 vendor 未引入回归”。镜像和 r7 模块哈希与打包一致，刷后回读属于重启后启动；但缺少同 SIM/同地点/弱信号场景下 Stage 2/3/4 的单变量 A/B，不能完全排除新调度/IRQ/加载时序影响。
- 关机槽位中的 `mhi-pci-generic ... power_off hook (flags=0x1 crashed=1)` 不能简单视为正常关机固定输出：`esoc_client.h` 定义 `CRASH=0x1`、`DOWN=0x2`，ESOC 可能处于 CRASH/异常清理路径，需要与健康关机槽位对照。槽位二进制还存在多段时间倒退/历史残留，不能整体按时间排序当作单次启动；但 `734.599` 门控执行、`745–751` 关机过程和 qcrild PID 5534 与失败启动匹配。

## 2. 关键时间线（Find X3 失败启动）

| 时间 | 原始证据 | 说明 |
|---|---|---|
| `18:13:45.822` | `logcat.txt:10428-10433` | NR SS 有效（`ssRsrp 102/ssRsrq 11/ssSinr 108`）；LTE/NR CSI 字段为 `2147483647` |
| `18:13:45.883–.884` | `logcat.txt:11767,11793-11796` | NAS QMI 返回 0；TID 21443 同步发送 NAS msgId 67 |
| `18:13:46.403` | `logcat.txt:11842-11846` | HwBinder TID 5695 进入 `LOCK NAS_CACHE_LOCK` 路径（直到 18:16:15.892 才解锁） |
| **`18:14:15.884`** | `logcat.txt:12287-12289` | 同一 TID 21443 返回 **`-3`**（恰好 30s 超时）；用户关闭数据是在 18:14:40.384，故 QMI 超时早于用户操作 |
| `18:14:40.384–.446` | `logcat.txt:12750,12797-12814` | SystemUI 关闭移动数据；ctnet `onTearDown reason=DATA_DISABLED`；Framework 发出 `DEACTIVATE_DATA_CALL cid=0 serial=515` |
| `18:14:44.332` | `logcat.txt:12890` | 用户重新打开数据；ctnet 仍在 `DisconnectingState` |
| `18:14:45.886` 等 | `logcat.txt` | 持续 `NasModemEndPointModule -3`；18:15:15 两个 RIL 均 -3；18:15:28 `OemModemEndPointModule -3` |
| `18:14:49.262` | `logcat.txt:13272-13287` | `INVALID`，DSRM start，`skip data stall recovery as in poor signal condition`（`Signal strength:1`） |
| `18:15:19.253` | `logcat.txt:13777` | `onDataStallReestablishInternet: Tear down data networks that support internet.` |
| `18:15:27.337` | `logcat.txt:15163` | IMS 拨号进入 `DIALING`；18:15:50.295 已有 `OFFHOOK`，即首次拨号早于首次飞行模式 |
| **`18:15:50.446–.493`** | `logcat.txt:17494,17517` | Framework 拆链等待 70s 超时；`cause=LOST_CONNECTION(0x10004)`，`tearDownReason=DATA_STALL` |
| `18:15:50.396` → `18:16:04.573` | `logcat.txt` | 飞行模式 ON→OFF→ON→OFF；setRadioPower 有下发，但 `RIL_REQUEST_RADIO_POWER` 出现先允许后限制/排队（不能全归因 serial 515） |
| `18:16:15.892` | `logcat.txt:22575-22587` | 注册线程释放 `NAS_CACHE_LOCK`，HwBinder TID 5695 同刻解锁恢复 |
| `18:16:15.919–.939` | `logcat.txt:23296-23403` | DataModule 才在 `ConnectedState` 处理 serial 515，随后进入 `DisconnectingState` + 90s timer；SetupDataCall 返回 4097；Radio Power 被 `SingleDispatchRestriction` 阻止 |
| 约 `utime 734.599` | `slots/20261215-182208.slot.bin` | 用户重启；Stage 6 关机门控执行：`init.fx3-5.15.rc:112` → `exec 120 (... state1 disable ...)`，`SVC_EXEC ... vendor_qti_init_shell:s0`，`exited with status 0`；`745.385` ESOC vote dropped / `crashed=1`、MHI reset timeout；`751.330 end umount action` |

## 3. 内核/模块/槽位侧证据

- `dmesg.txt` 仅覆盖 `403.071666–420.546559`（17.47s），其中 1044 条 `src=9:12`，0 条 `src=3:*`，无明确 MHI/ESOC 错误/panic。bootlog 与 kernel 时间存在休眠/时钟域差异，缺少同刻 `CLOCK_BOOTTIME/MONOTONIC` 与墙钟锚点，不能把 17s 窗口直接映射到 18:14 故障时刻。
- 失败启动的 `bootlog/dmesg.log` 有 MPSS `src=3:58` QMI 返回记录（`kernel_boot.log:12975` 约 71.4s），说明启动时 modem QRTR 正常；故障为运行期发生。
- `slots/20261215-182208.slot.bin` 有 `734.599` 门控执行、`745.385` `esoc0: power-up vote dropped by pm-service`、`mhi-pci-generic ... power_off hook (flags=0x1 crashed=1)`、`mhi_uci mhi1_EFS Failed to receive RESET channel command completion` / `mhi1_DUN still resetting`、`PCIe RC2 suspended cleanly`、`end umount action`。槽位存在时间倒退/历史残留，需和健康关机槽位对照 `crashed=1`；门控执行本身已验证。
- 当前重启后模块哈希与打包一致：`fx3_mhi_pci 4dc37423`、`fx3_mhi_net ed0fd46a`、`fx3_rmnet_ctl 48148595`、`rmnet 22f5d4f3`、`rq_stats 0a3c9d48`；`remoteproc3=running`，MHI 32。
- 新 `fx3_mhi_net` 默认 `fx3_tx_trace_enabled=false`（仅关闭 trace，基础计数也应保留/恢复），当前 debugfs `xmit_trace` 全 0；下次复现需故障瞬间抓 MHI ring/MSI/QRTR/qdisc/Binder 现场。

## 4. 与历史现场和代码缺陷的对应（复核修正）

1. **历史同型但不可合并为单一根因**
   - 12-10 `mhi-ul-stall-20261210/REPORT.md`：`IP_HW0` UL ring `pending=511`（512 满环）、MSI 2s 增量 0、event ring 冻结、EE=MISSION MODE/BHI_ERRCODE=0；DFC 对账 327 次。
   - 12-09 `baseband-signal0-muse-20261209/REPORT.md`：WDS 数据面停摆、其他业务仍在线、teardown 70s 后 WDS `-3`/respErr=5；与“整个 modem QMI 全失联”不同。
   - 本次缺少同刻 MHI ring/MSI/QRTR 现场，故根因只列为 HYPOTHESIS；两条历史线都要排查。
2. **`fx3_mhi_pci` r7 存活检测盲区（VERIFIED）**
   - `pci_generic.c:1112-1124` `mhi_pci_is_alive()` 只读 `PCI_VENDOR_ID`（0/0xffff）；`health_check()`（`:1314-1344`）主要靠它判断恢复。谓词在 EP 配置空间可访问但 AMSS 不再消费 TRE、MSI 不推进时会返回 true，绕过恢复。
   - 需要说明：`fx3_link_recover_work()`（`:1653-1683`）不只由 `health_check` 触发，`fx3_sys_resume()` 失败分支也可调度；原报告“只在 `!is_alive()` 时运行”不准确。该 work 失败后只打印日志，预算耗尽直接返回。
3. **MHI r8 / ESOC 恢复链未闭合（VERIFIED）**
   - `mhi_pci_esoc_power_on()`（`pci_generic.c:1558-1609`）对 `msm_pcie_pm_control(MSM_PCIE_RESUME)` 失败直接返回，无 RC2 退避重试；`fx3_sys_resume()`（`:2233-2254`）有 3 次重试；`fx3_mhi_pci_audit()`（`:1441-1490`）已有 EP/MEM/MASTER/bridge/BAR 审计，r8 应复用/加强而非重写。
   - 历史 `Recovery failed: -25` 有归档；本轮未独立锁定原始 179ms 训练间隔。
   - **关键遗漏**：`qcom_esoc.ko`（`db550ad5...`）自身关闭了两层自动恢复：`esoc-mdm-drv.c:63-64,209-221` 默认 `fx3_skip_ssr_on_crash=true`（crash 后跳过 Warm SSR）；`esoc_bus.c:233-237` 设置 `rproc->recovery_disabled=true`；`esoc-mdm-drv.c:224-235` 调用 `esoc_client_link_power_on()` 不处理返回值（power_on hook 错误被吞）。`esoc_bus.c:278-287` 已有 `esoc_clink_request_ssr()` 和 `rproc_report_crash()`。仅从 MHI 加一次 `rproc_report_crash()` 不能形成自动重灌闭环，反而可能让 remoteproc 停在 CRASHED 或继续等 Sahara。
4. **QCRIL NAS 锁路径是本次最靠前、证据最强的放大路径（VERIFIED 停顿；HYPOTHESIS 机理）**
   - `HwBinder:5534_1` `18:13:46.403 LOCK NAS_CACHE_LOCK` → `18:16:15.892 UNLOCK`，持续 149.489s；`DedicatedThread:21444` 在 `logcat.txt:12319` 进入 NAS 锁路径，期间多次同步 QMI 超时，最终 `22575-22576` 连续释放两次锁。
   - 尚未取得线程栈/锁源码，不能把日志中的 `LOCK` 精确解释为已取得互斥锁，也不能确认唯一锁持有者；但数据表明“注册查询跨同步 QMI 持有缓存锁导致 Radio HAL 请求头阻塞”是强假设，且早于 DataCall 状态机。
5. **QCRIL 状态机/飞行模式细节（修正）**
   - Framework 70s 超时与 QCRIL `CallSM_0` 在 `ConnectedState` 中直到 18:16:15.919 才处理 serial 515 是两条不同时间线；`persist.vendor.radio.shutdown_deactivate_timer` 90s 定时器在 Framework 超时后才启动，仅调该定时器不能解决最早阻塞。
   - 飞行模式 `RIL_REQUEST_RADIO_POWER` 阻塞不能全部归因 serial 515（RIL1/0 均有先允许后阻止记录），更可能是 Radio Power 请求排队 + NAS/HAL 全局阻塞。
6. **DSRM / NR 测量（修正）**
   - `DSRM` 两次 `skip data stall recovery as in poor signal condition` VERIFIED；但 NR SS 字段有效（`ssRsrp 102/ssRsrq 11/ssSinr 108`），不是全部 INT_MAX。触发低等级/弱信号判断原因（测量陈旧、框架映射、厂商策略、实际弱覆盖）仍为 HYPOTHESIS；不建议据此删 DSRM 保护或改 modem 固件。
7. **Stage 5A 8T `qcril_lock_timeout`（VERIFIED 路径；HYPOTHESIS 触发）**
   - `sm8250-modem-bringup.sh:285-345` 顺序：`qcril_starting` → `modem_start=1` → 等 AMSS ≤90s → 等 `rmnet_mhi0` ≤10s → 等 `qcrild running 且 lock=0` ≤30s → 成功或 `qcril_lock_timeout`。30s 是最后检查阶段预算；该状态也可由 qcrild 未运行、属性为空/读取失败、进程反复退出等导致，不是双卡抢锁专属。
   - `init.class_main.sh` 已有 defer；rc 同时保留 legacy 与统一属性触发路径（FX3 启动日志已记录重复 start 请求，init 在约 200ms 后因进程已运行忽略第二次启动），重复触发构成时序风险但本身不足以证明启动故障。8T 仍缺原始 boot/radio 日志，不能归因于 qcrild2 抢锁。
   - 脚本超时后保持 `modem_ready` 未置位符合设计；应细分 `qcrild_not_running/qcrild_restarting/qcril_lock_missing/qcril_lock_held/qcril_lock_read_error/qcril_lock_timeout` 并记录 PID/AMSS/ESOC vote/IPCR/netdev/baseband/SIM。

## 5. 新 vendor 合并关系与 A/B

- 本地复核：新 FX3 vendor `a557580a...`、旧 FX3 vendor `89cfc34d...`、当前 r7 `fx3_mhi_pci.ko 4dc37423...` 均与打包 JSON/清单一致；本轮未独立重解包两份 EROFS 逐项校验全部基带文件，也未取得故障启动时已加载模块读回，核心文件完全相同的结论部分依赖归档打包/读回记录。
- 故障启动时 `rq_stats` 已加载、`msm_irqbalance` 运行（`proc_modules.txt:32`、`props.txt:548`）；Stage 3 改了 core_ctl/WALT/sched_boost（`init.kernel.post_boot-kona.sh:133-156`）；Stage 4 改了驱动加载顺序与诊断开关（`init.fx3-5.15.rc:11-38`）。可能影响 MHI MSI 延迟、QCRIL/QRTR/Binder 调度、ESOC hook 注册/首次 PON 时序、现场可观测性。关机专用 cpuidle 门控在故障后才执行，直接触发运行期故障可能性低。以上均需单变量 A/B，当前既不能确认也不能排除。
- 8T 独立于 FX3 故障线：8T 早前 `qcril_lock_timeout`/`lock=1`/空 baseband 属新 vendor Stage 5A 启动竞争，需抓 8T 日志单独定位，不能与 FX3 运行期故障合并。

## 6. 具体修复方案（Astra 复核建议）

### P0 — 立即缓解与现场保全
1. **MHI 基础诊断计数器默认常驻**（`mhi_net.c:104-164/261/516-545`）：基础计数与详细 trace 分离，常驻 `tx_submit_ok/tx_complete_ok/tx_complete_err`、`last_submit/last_complete_ns`、`queue_stop/wake_count`、`last_free_desc/full_since/net_generation`；详细 trace 默认关闭，异常时冻结最近记录。首次 QMI 超时或 TX 停顿时同步保全：MHI 每通道 free desc/状态/事件环进度、MSI 计数与 affinity、QRTR node3 收发 progress、DFC/QMAP/qdisc/rmnet 分层计数、双 qcrild 线程栈/wchan/Binder 队列/NAS 锁日志、boot ID/墙钟/BOOTTIME/MONOTONIC 同刻锚点。先取证，禁止自动 SSR/自动重启 qcrild。
2. **QCRIL 请求分段 watchdog**（可维护的 Telephony/HAL 监测层）：按 `phoneId+serial+request+generation` 对账 `framework_request → HAL_received → QCRIL_dispatch → DataModule_handle → QMI_submit/complete → HAL_response/indication`；10s 无 HAL/DataModule 进展抓 Binder 现场，首次 30s QMI 超时抓完整控制面状态，连续跨服务无进展进入故障确认；Radio Power 只保留最终期望状态避免堆积。
3. **8T Stage 5A 先诊断不自动重启**：细分第 323-346 行超时状态（见 §4.7），记录状态变化时间、PID、AMSS channels、ESOC vote、IPCR、netdev、baseband、SIM 属性；超时后保持 `modem_ready` 未置位，可做一次只观察的迟到检查，区分初始化慢与永久卡死。

### P1 — 根治恢复链
4. **MHI r8 RC2 resume + EP readiness**（`pci_generic.c:1558/2219` 提取共享恢复辅助）：
   - 有界退避 50/100/200/300/500ms 重试 `msm_pcie_pm_control(MSM_PCIE_RESUME)`；RC2 已恢复但 EP 未就绪时仅等待配置空间就绪，避免重复恢复已开启 RC；检查 PCI config read 返回与 `17cb:0306`，校验 bridge/BAR/MEM/MASTER，审计通过前保护 BAR0；把 `fx3_esoc_crashed` 清零移到前提确认之后；失败按实际硬件状态回滚 STARTED/PREPARED/REGISTERED/LINK_SUSPENDED；保留 s2idle 快速路径/M3。
5. **ESOC 标准 SSR 恢复闭环**（`esoc_bus.c`/`esoc-mdm-drv.c`）：
   - 由 `qcom_esoc` 统一拥有 SSR 请求/恢复状态，MHI 只报告故障；复用 `esoc_clink_request_ssr()` 增加实例引用、状态检查、重复合并与预算；保持 `allow_panic=0`；为经过验证的 r8 实验单独启用恢复能力，处理 `fx3_skip_ssr_on_crash` 与 `recovery_disabled`，禁止直接全局解除保护；让 `esoc_client_link_power_on()` 传播 hook 返回值；静默停摆时 modem status 引脚不下降也要有界退出，不能无限等 `mdm_wait_for_status_low()`；在 ESOC 工作上下文发起 crash report，避免持 MHI `pm_mutex`/ESOC `poff_lock` 反向调用；自动恢复失败一次后进入 `FAILED_LATCHED`，保留 AP/ADB 证据，禁止循环重灌；使用受控 ESOC 故障原因，不能伪造硬件 errfatal。
6. **防误触发 MHI deadman**（`health_check:1314`/`fx3_link_recover_work:1653` 附近）：
   - `HEALTHY → SUSPECT → CONFIRMED → (LINK_RECOVERY | ESOC_SSR | FAILED_LATCHED)`。
   - `eligible = system_running && started && mission_mode && M0 && !suspend_in_progress && !link_suspended && !esoc_transition && !removing`；
   - `tx_suspect = eligible && real_tx_demand && ul_free_desc==0 && no_ul_completion_progress && no_relevant_event_progress`。
   - 初值每 2s 采样，连续 3 次无进展进 SUSPECT，持续 15–30s 且有独立证据再 CONFIRMED；按实际 UL ring 容量计算（不硬编码 511），区分 controller 全局 pending 与 IP_HW0 UL outstanding，MSI/event ring 看差值；DFC 限流/无上行/弱覆盖/M2/M3 不触发；控制面单独冻结需 QMI watchdog 独立入口；只使用当前 vendor 模块可访问接口，禁止读未验证 MMIO；与 `mhi_net` PM notifier（`mhi_net.c:595-616`）协同，suspend prepare 停检测/清基准、resume 重建基线；所有 link recovery/ESOC SSR/suspend/remove/shutdown 共享互斥恢复所有权与 generation，取消 work 不得锁反转。
7. **QCRIL/Framework 防护（闭源限制）**：无法直接改 `qcril_qmi_nas.cpp`/`SingleDispatchRestriction`/DataModule 时，首选若能取源码则：NAS_CACHE_LOCK 内不做 30s 同步 QMI（锁内快照、锁外请求、generation 校验提交）、消除连续超时串行放大、所有超时/取消/SSR 分支释放 dispatch restriction、DataCall 超时预算从进入 HAL 计时、迟到响应按 generation 丢弃。闭源条件下由 Framework 监控端到端进度，先判断 MHI/QRTR 是否活跃再允许单次受控 qcrild 重启；ESOC vote 依赖 qcrild 时重启前确认不会触发未修复 Warm-SSR；通话中/紧急呼叫/SIM 初始化/SSR 中禁止自动重启 RIL；不伪造成功响应或强清 Framework 状态。
8. **8T 启动时序收敛**：保留 class_main 5.15 defer；选唯一 qcrild 启动属性入口（legacy 仅做兼容输出）；保证 `waiting_boot_completed` 的 stop 完成后才进入启动；主 qcrild 必须先启动提供 ESOC vote，不能等 AMSS 完成后再启主进程；先实验比较“双进程同时启动 vs 主进程启动后再放行 qcrild2”，注意确认主实例是否依赖副实例；仅在证据证明 qcrild 自身挂起、MHI/QRTR 健康且 ESOC vote 安全时允许一次有预算恢复；8T 实验不套用 FX3。

### P2 — DSRM 与 A/B/长期验证
9. **DSRM/信号分开处理**：分别判断 NR SS/CSI/LTE 字段有效性，记录最后有效测量时间/来源；保留弱信号 DSRM 保护；连续跨服务 QMI 超时增加独立控制面诊断，不依赖信号等级；重抓 SignalStrength HAL 原始值/Framework 转换/DSRM decision/NR 注册/QRTR 进度后再改配置。
10. **Stage 2/3/4 单变量 A/B**（同 boot/同 SIM/同地点/接近信号）：A=当前 Stage 1–6；B=仅恢复 Stage 2 前 IRQ 策略；C=仅恢复 Stage 3 前调度策略；D=保持 r7 相同隔离 Stage 4 加载时序/mhi_net；E=通过验证后加 r8（deadman 先仅记录）。每组记录 MSI affinity/每 CPU 中断增量/QCRIL 调度延迟/MHI completion/QRTR/数据拆链时间。
11. **验证矩阵**：FX3/8T 冷启、热重启+关机门控（3×adb reboot + 1×framework）、弱信号/失覆盖恢复、数据开关/飞行模式、持续上下行超多个 UL ring 周期、s2idle、Warm SSR G-S6（FX3 连续 3 次 30s 内联网、零 panic/AXI）、数小时长稳；执行前按 `REGRESSION_MATRIX.md:27-35`/`NEXT_STEPS_RUNBOOK.md:277` 核对，注意旧矩阵 I2 模块哈希可能过期。
12. **回滚边界**：只做 vendor 侧变更，保持当前 boot；保留当前与旧 vendor 镜像；注意旧 vendor 曾依赖 KSU r7，而当前 boot 带 `module_blacklist=mhi_pci_generic` 且 KSU overlay 已移除，**不能假设单刷旧 vendor 就能恢复基带**，需先验证模块加载组合；不改 vbmeta/verity/userdata/slot；不 live rmmod、不读未验证物理地址；恢复异常保留首次现场/STOP 标志；G-S6 三次测试需独立审查授权。

## 7. 仍需补抓

1. **8T**：`/data/adb` 侧 boot log、`logcat -b radio -d`、dmesg、`props.txt` 中 Stage 5A 状态/PID/lock/AMSS/ESOC vote；确认 qcrild/qcrild2 启动时序。
2. **下次 FX3 复现前**：启用 `fx3_tx_trace_enabled=1`（推荐恢复基础常驻计数），失败瞬间抓 `/sys/kernel/debug/fx3_mhi_net/xmit_trace`、`/sys/kernel/debug/fx3_rmnet_ctl/stats`、`/sys/kernel/debug/mhi1/{states,events,channels}`、`/proc/interrupts` MHI MSI 计数、qdisc、`logcat -b radio -d`、双 qcrild 栈/wchan、Binder 状态；取得同刻墙钟/BOOTTIME/MONOTONIC 锚点。
3. 对照健康关机槽位检查 `power_off flags=0x1 crashed=1` 来源，并区分槽位历史残留数据。

原始证据哈希见 `raw/SHA256SUMS`。独立复核详见本报告修正记录与协调者复核结果（Astra task: `node:delegated-task:command%3Amcp%3A2c9a1d06-d579-42ac-bc46-ef6c94cef1b0%3Adelegate-task%3A0d889585-34de-4395-8ae8-b71b4ddee9b3`）。
