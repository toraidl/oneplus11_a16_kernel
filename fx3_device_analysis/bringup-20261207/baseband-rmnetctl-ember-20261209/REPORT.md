# fx3_rmnet_ctl 修复方案：RMNET_CTL QMAP 控制面实现（分析 + 代码修改）

- 日期：2026-12-09
- 范围：只读源码分析 + 本地代码修改 + 离线构建验证。**未执行任何 adb/设备操作**
  （自动亮度 thread 占用设备中），未刷机、未重启、未改设置。
  一切 runtime 验证命令只列清单（§5），待设备协调后执行。
- 代码变更：`modem-r5/work/rmnet-ctl/fx3_rmnet_ctl.c`（原 discard stub →
  传输 + QMAP ctl ACK 处理器）；补丁见同目录
  `0001-fx3-rmnet-ctl-qmap-ack.patch`，构建证据见 `BUILD-EVIDENCE.txt`，
  修改后源码副本在 `work/fx3_rmnet_ctl/`（含 `.orig`、Kbuild、peer-mhi.symvers；
  .ko 构建产物已删除不入 git，sha256 记录在 BUILD-EVIDENCE.txt）。

## 1. 当前 stub 到底丢了什么；正确协议是什么

### 1.1 stub 的实际行为（原 fx3_rmnet_ctl.c，111 行）

- probe：`mhi_prepare_for_transfer` + 以 `mhi_get_free_desc_count` 为上限投递
  256B DL 缓冲（`mhi_queue_buf`，upstream ABI）。
- DL 回调：仅 `dev_info("RMNET_CTL rx %zu bytes")` 打长度，内容不解析，
  缓冲复用还给 MHI。**没有任何发送路径**（`DMA_TO_DEVICE` 零调用，
  UL 回调只 `kfree`）。即 modem 在 RMNET_CTL 通道（chan 109 DL）发来的
  每一帧都被静默丢弃，从不回复。
- 历史捕获里该日志共 497 条，**全部 32 字节**，且成串出现在 PDN 建链/活动窗口
  （如 overnight timeline uptime 79s、101s 附近，与 WDS QMI 流量交织）。
  32 字节与 Qualcomm `qmap_dfc_ind` 结构体大小精确吻合（hdr 12 +  payload 20），
  但 stub 没留内容，`cmd_name` 未验证——这是本轮新驱动要补的证据（非 IND 帧限速全文日志 + 计数器）。

### 1.2 两个控制面不要混淆

**(A) 带内 MAP 命令（IP_HW0 数据通道）——已工作，不在本次范围。**
modem 在数据流内嵌 `rmnet_map_header`+控制命令：FLOW_DISABLE=1 / FLOW_ENABLE=2
（FLOW_START=7/END=8 为 DL marker）。已部署的上游 `rmnet.ko`
（`rmnet_map_command.c`）做 flow control（netif stop/wake 对应 vnd），
并以 `rmnet_map_send_ack` 改 `cmd_type` 后经 `rmnet_mhi0` 的
`ndo_start_xmit` 把同一 skb 发回作 ACK（ACK=1/UNSUPPORTED=2/INVALID=3）。
聚合（aggregation）是 netmgr `librmnetctl` 对 vnd/物理口下发
`RMNET_IOCTL_SET_AGGREGATION` 等 ioctl（host→modem 的 expectations 在
ioctl 面，不在这条通道上）；数据面聚合包本身在 IP_HW0 上以 MAP 头分流、
DL marker v2 由上游 handlers 处理。

**(B) 带外 RMNET_CTL 通道 QMAP 命令（chan 109/110）——本次缺失的部分。**
帧头 `struct qmap_cmd_hdr`（12B，packed）：`cd_bit:1/pad_len:6`、`mux_id`、
`pkt_len` (be16，不含 4B qmap_hdr)、`cmd_name`、`cmd_type:2` (REQUEST=0/ACK=1/
UNSUPPORTED=2/INVALID=3)、`reserved2`、`tx_id` (be32)。
命令：DFC_CONFIG=10、DFC_IND=11、DFC_QUERY=12、DFC_END_MARKER=13、
DFC_POWERSAVE=14、LL_SWITCH=25、LL_SWITCH_STATUS=26。
Qualcomm host 协议（`datarmnet/core/rmnet_qmap.c` + `dfc_qmap.c`）：

| 帧 | vendor host 行为 |
|---|---|
| 校验失败（无 cd_bit 或 `len != pkt_len+4`） | 直接丢弃，不回 |
| DFC_IND REQUEST | 解析 bearer/grant/seq → 做 burst 流控（按 grant 停/唤队列）；handler 返回 QMAP_CMD_ACK：4.19 原机 ACK 走**带内**（数据口 dev_queue_xmit），datarmnet 走 ctl 通道；短帧回 INVALID（4.19 带内 / datarmnet ctl）。详见 ADDENDUM-419.md §2 |
| DFC_END_MARKER REQUEST | 无 bearer/QoS 状态时立即回 ACK（ctl 通道，cmd_type=1，同 tx_id）；有状态且 seq 匹配最新值时先挂起，burst 完成后发 end-marker cnf |
| DFC_CONFIG ACK（modem 回 host 配置） | 标记 `dfc_config_acked`，不回 |
| DFC_CONFIG REQUEST | 走 default → 回 UNSUPPORTED |
| DFC_QUERY ACK（响应） | 解析 rx_bytes/grant，不回 |
| DFC_QUERY REQUEST | 直接 DONE，不回 |
| POWERSAVE/LL_SWITCH/未知 REQUEST | 回 UNSUPPORTED（LL 有专用 handler，本栈未启用 LL 切换，UNSUPPORTED 与 default 分支一致） |
| 其它非 REQUEST | 计数丢弃 |

即 vendor 期望 host 在这条通道上至少做到：**校验、按上表逐命令回应、
DFC_IND 时执行 grant 流控、DFC_CONFIG 由 host 主动发**（`dfc_qmap_send_config`，
内容含 QMI DFC 服务的 ep_type/iface_id，需 dfc_qmi 服务到达后触发）。
本栈没有 dfc_qmi，所以 host 从不发 CONFIG；但 modem 仍在发 IND 类帧
（32B），说明 modem 侧 DFC 路径被 qcril/netmgr 的某层打开了，
host 侧却无人应答。

### 1.3 与 rc=-3 的因果链（假设强度声明）

vendor 的设计意图是：modem 的 rmnet/DFC 状态机等 host 对
END_MARKER/配置类 REQUEST 的 ACK 才推进。host 全丢弃 ⇒ teardown 时
modem 侧 bearer/endpoint 不能完成回收 ⇒ qcril 的 WDS 同步 QMI
（stop_network、SET_DEFAULT_PROFILE_NUM 等）排在未完成的 modem 任务后超时
（`qmi_client_send_msg_sync returns -3`）⇒ `respErr=5`；NAS 是独立 QMI
endpoint 故不受影响，与 12-09 实测（NAS 秒回、WDS 全 -3）及 12-08
`ANALYSIS.md` 判定一致。此因果链与 vendor 协议设计相符，但 modem 内部
等待细节无 AMSS 日志可证，定级为**强一致假设**；新驱动的计数器
（rx_end_marker/tx_ack 及每类帧计数）是验证/证伪它的直接证据。

## 2. mhi_net.c teardown 路径审计

对象：`pdn-volte-20261208/mhi-net-rmnet/mhi_net.c`（493 行，上游
`drivers/net/mhi_net.c` + fx3 ioctl 增补），物理口 `rmnet_mhi0`（IP_HW0），
bind 在 `mhi_net_probe`，一生只注册/注销一次。

- **每 PDN teardown 不碰 MHI ring**：删 `rmnet_dataX` 只是上游 rmnet
  `rmnet_vnd_dellink`（`egress_dev=NULL`、计数减一）+ rtnl 注销 vnd。
  `fx3_mhi_net` 无 per-PDN 状态，不存在“rmnet_data3 teardown 停 ring”路径。
  真正不在 `fx3_mhi_net` 的是带内命令的 ACK 发送方（upstream rmnet 直调物理口
  `ndo_start_xmit`，见 §1.2A）。
- **物理口 down/up 路径**：`mhi_ndo_stop` = stop queue + carrier off +
  `cancel_delayed_work_sync(rx_refill)`；`mhi_ndo_open` 重排 refill + carrier on。
  实测 teardown 窗口内 `rmnet_mhi0` 始终 UP，物理口未被 down，故 refill
  worker 被取消不是本次 wedge 的触发点；但若 ipacm/netmgr 在某些关数路径
  down 物理口，`ndo_stop` 后 DL 回调仍可达（`skbagg_head` 在 stop 时不清零，
  仅 dellink 释放）——残留半包聚合头会泄漏并污染下一包首片段的拼接状态。
- **DL 聚合泄漏**：`-EOVERFLOW` 分片只进 `skbagg_head/tail` 链，
  尾片到达才合并上送；流在半包处中断（teardown）时该链无人释放，
  直到模块卸载（`mhi_net_dellink: kfree_skb(skbagg_head)`），
  且下一包的尾片会被误拼到旧头上。建议后续在 `ndo_stop` 里一并丢弃
  `skbagg_head`（本次未改 mhi_net，超出最小范围，列入 §6 阶段 2）。
- **UL 背压**：`mhi_ndo_xmit` 队列满即 `netif_stop_queue`（物理口级，所有 vnd 共用），
  UL 回调在 `!mhi_queue_is_full` 时唤醒；xmit 失败直接丢 skb 并计 dropped 后回 TX_OK，
  掩盖了持续拥塞信号。若 modem 侧 endpoint 已关但 UL ring 仍被填（带内 ACK
  在 teardown 后经物理口 xmit 就是走这条路），队列停在 stopped 直到 ring 排空，
  新 PDN 的上行会整体停摆——这是除 RMNET_CTL 外的第二嫌疑路径，
  同样靠新计数器/ring 状态在下轮验证时区分。
- **dellink 竞态（仅卸载路径）**：`unregister_netdev → unprepare → free_netdev →
  dev_set_drvdata(NULL)`，`free_netdev` 与置空 drvdata 之间 DL 回调若进入会用已释放
  priv。上游 mhi_net 同形态；正常 PDN teardown 不卸载物理驱动，故不解释本次故障，
  仅记录。
- ioctl 面：物理口对未知 ioctl 回 0（仿 vendor mhi_netdev）；
  `SET_SLEEP_STATE`、`OPEN/CLOSE` 均为 no-op 成功——netmgr 认为已生效的
  sleep/aggregation 语义实际未下发到 modem。是否参与 wedge 无直接证据，
  与 `CONTINUATION.md` 的 desync 记录呼应，但优先级低于 ctl ACK 缺失。

**结论**：`fx3_mhi_net` 本身没有 per-PDN ring 泄漏点；最符合证据的
teardown 停滞点在 RMNET_CTL 无应答（§1.3）与带内 ACK 的物理口发送
（第二嫌疑）。本次只改 `fx3_rmnet_ctl` 是最小且可归因的切入。

## 3. 最小正确实现（已修改代码）

### 3.1 结构（对照 vendor 三件套的 upstream-ABI 移植范围）

vendor 原件不能直接编译进本栈：`rmnet_ctl_mhi.c` 用 msm MHI ABI
（`mhi_queue_transfer`、`mhi_get_no_free_descriptors`、skb ownership、
`mhi,mru` DT 属性），与已部署 upstream `mhi.ko`（`mhi_queue_buf`、
`mhi_get_free_desc_count`）ABI 不合（modem-fix 报告已论证全栈换 ABI 的风险）。
故本次移植其逻辑而非源码，AC 化范围如下：

- **传输层** ≈ `rmnet_ctl_mhi.c`：probe 投递 MRU=256 DL 缓冲、refill 复用、
  UL 完成释放。差异：TX 缓冲改为 `kmalloc` 帧拷贝（UL 回调 `kfree`），
  不引入 skb ownership；remove 时额外 `mhi_unprepare_from_transfer`
  （与本栈 `fx3_mhi_net` dellink 一致）并先删 debugfs。
- **endpoint** ≈ `rmnet_ctl_client.c` 收缩版：本栈只有一个 ctl 客户端，
  因此去掉 RCU client 注册表，DL 回调直调命令处理器；发送直调本模块 TX。
  未来若要挂 dfc_qmap 真客户端，再恢复三件套拆分。
- **命令层** ≈ `rmnet_qmap.c`/`dfc_qmap.c` 语义子集（行为≈§1.2B 表格）：
  校验（cd_bit+长度）→ 非 IND 帧限速日志（cmd/type/mux/tx_id）→
  IND 只计数 + ctl ACK（4.19 原机走带内 ACK，两路均被 modem 接受，
  见 ADDENDUM-419.md；短帧回 INVALID）、END_MARKER REQUEST 回 ACK、
  CONFIG ACK 计数 / REQUEST 回 UNSUPPORTED、QUERY ACK 计数 / REQUEST 不回、
  POWERSAVE/LL/未知 REQUEST 回 UNSUPPORTED、其余计数丢弃。
  ACK = 原帧逐字节拷贝、仅改 `cmd_type`（byte5 低 2 位）、经 RMNET_CTL UL
  以 `tx_lock` 保护的 `mhi_queue_buf` 发出，与 vendor 复用 skb 的做法等价。
- **可观测性**：`atomic64` 计数器（每类 rx/tx/invalid/err）+
  `/sys/kernel/debug/fx3_rmnet_ctl/stats` 只读 seq_file；DL/UL/status 回调
  对 `drvdata==NULL` 做了守卫（remove 竞态）。
- **刻意不做**（阶段 2+，需 runtime 证据后再定）：DFC_IND 的 grant
  队列流控（停/唤 vnd TX 队列）、host 主动发 DFC_CONFIG（需 QMI DFC 服务的
  ep_type/iface_id）、LL switch 状态机、END_MARKER 的 bearer 级延迟确认。
  当前数据面在无 grant 流控下已可收发（12-08 突破后持续工作），
  故阶段 1 只补 ACK 语义与可观测性，保持行为差分最小。

### 3.2 ABI / 构建约束与验证（离线完成）

- 仍为 upstream MHI client ABI：`mhi_queue_buf`/`mhi_get_free_desc_count`/
  `mhi_prepare/unprepare_for_transfer`/驱动注册，模块名 `fx3_rmnet_ctl`、
  alias `mhi:RMNET_CTL`、GPL 不变，`depends=mhi` 不变 ⇒ vendor 侧
  `modules.dep`/加载顺序无需改（替换同名 .ko 即可）。
- 构建：`.kernel-sources/e5-src` + `O=.kernel-sources/e5d9-v8-kernel-out`，
  `clang-r450784e` 工具链，`KBUILD_EXTRA_SYMBOLS` 指向从 deployed 导出表
  （`all-exports.symvers` 中 `lib/modules/5.15/mhi` 的 31 条）抽出的
  `peer-mhi.symvers`（全量 modules-only.symvers 会因重复导出被 modpost 拒绝）。
- 结果（`BUILD-EVIDENCE.txt`）：CC/LTO/MODPOST/LD/BTF 全过；
  vermagic 精确匹配 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；
  modversions `ok=30 mism=0 miss=0`（24 vmlinux + 6 mhi）；
  `module_layout` CRC `0x0222dd63` 正确；`__cfi_check` 存在；
  新 .ko sha256 `b273a03d…`（旧 stub `b2c35591…`，回滚对照）。

## 4. 分阶段计划

| 阶段 | 内容 | 门槛 |
|---|---|---|
| 0（已完成） | 本补丁：解析+ACK（END_MARKER/UNSUPPORTED/INVALID）+计数器+限速日志 | 离线构建/ABI 验证通过（§3.2） |
| 1（待设备窗口） | KSU 活体替换或 vendor.img 持久化二选一部署（§5），跑 §5 验收 | teardown 不再 70s 挂死、计数器有 tx_ack |
| 2 | 依计数器定夺：若 rx_dfc_ind 暴涨且 tx 队列停摆，补 grant 流控；`ndo_stop` 丢弃 `skbagg_head`；核查带内 ACK 的物理口发送路径 | 阶段 1 数据 |
| 3 | 如 modem 明确等待 DFC_CONFIG：移植 dfc_qmi（QMI 服务发现 ep_type/iface_id）+ host 发 CONFIG | 阶段 1/2 日志证据 |

## 5. 验证方案（全部待执行；设备占用期间不跑任何一条）

部署选项（需协调批准，二选一）：
- **A. KSU 活体替换（先验证，推荐）**：按 modem-r5 s10 顺序
  `stop vendor.qcrild vendor.qcrild2 vendor.ims_rtp_daemon` →
  `rmmod fx3_rmnet_ctl` → `insmod` 新 .ko → 恢复三服务。
  回滚对称操作换回旧 stub（sha256 `b2c35591…`）。
- **B. vendor 持久化**：同名替换 `vendor/lib/modules/5.15/fx3_rmnet_ctl.ko`
  后 `mk_erofs.sh vendor` + fastbootd 刷 vendor（需单独批准；
  `modules.dep` 无需变更，同名同依赖）。

验收步骤（每步留命令输出）：
```sh
# 基线（部署前）
adb -s 7f95dee9 shell 'su -c "lsmod | grep fx3_rmnet_ctl; cat /sys/module/fx3_rmnet_ctl/sections/.text 2>/dev/null; sha256sum /vendor/lib/modules/5.15/fx3_rmnet_ctl.ko"'
adb -s 7f95dee9 shell 'getprop gsm.network.type; dumpsys telephony.registry | grep -E "mDataConnectionState|notifyDataConnection" | tail -5'
# 计数器基线/归零对照
adb -s 7f95dee9 shell 'su -c "cat /sys/kernel/debug/fx3_rmnet_ctl/stats"'
# 触发一次 teardown（由协调者选 WiFi 开关或数据开关，记录墙钟）
dumpsys telephony.registry | grep notifyDataConnectionForSubscriber   # 看 DISCONNECTING→DISCONNECTED 时长（验收: <2s，旧为 70.0s）
cat /sys/kernel/debug/fx3_rmnet_ctl/stats                            # rx_end_marker/tx_ack 应在 teardown 前后增加
logcat -b radio -d | grep -E "qmi_client_send_msg_sync returns|respErr|DisconnectingState|Timer expired"
# 数据复验
ping -c2 223.5.5.5
# 回滚演练（选项A）后重复基线命令，确认计数器文件消失且旧 .ko 哈希生效
```

需要采集的证据：部署前后各一份 stats、teardown 前后 radio 日志（rc=-3 计数清零与否）、
registry 的 DISCONNECTING 时长、以及首轮非 IND 帧的限速日志（确认 32B 帧的真实 cmd_name）。

## 6. 风险与未决项

- 32B 帧身份仍未实证（IND 是按结构体大小的推断）；若实际是其它命令，
  新驱动的限速日志与计数器会在首个运行窗口内指明，ACK 策略按 §1.2B 表修正。
- END_MARKER 的无状态立即 ACK 与 vendor 有状态路径不同：若 modem 要求
  end-marker cnf 走 bearer 数据通道（in-band）而非 ctl 通道，回滚式对比
  （A/B 计数器+teardown 时长）可判定，届时再补 bearer 级实现。
- `fx3_mhi_net` 的 `skbagg_head` 泄漏与物理口级 TX 停摆（§2）未在本补丁处理，
  若阶段 1 后 teardown 仍挂，下一嫌疑即按此顺序排查。
- debugfs stats 文件在模块卸载竞态下仅做了常规防护（先删 debugfs 再 unprepare）；
  长开的 seq_file 句柄不 pin 模块，属调试面固有风险，量级可接受。

## 7. 交付物

- `REPORT.md`（本文件）；`ADDENDUM-419.md`（结合原机 4.19
  `~/android_kernel_oneplus_sm8250` 的对照与一处语义更正）
- `0001-fx3-rmnet-ctl-qmap-ack.patch`（对 `modem-r5/work/rmnet-ctl/fx3_rmnet_ctl.c` 的差分）
- `BUILD-EVIDENCE.txt`（构建命令与离线验证结果、新旧 .ko sha256）
- `work/fx3_rmnet_ctl/`：修改后源码、原源码 `.orig`、Kbuild、`peer-mhi.symvers`
- 规范源码已就地修改：`fx3_device_analysis/bringup-20261207/modem-r5/work/rmnet-ctl/fx3_rmnet_ctl.c`
  （该目录整体未跟踪，提交策略留协调方；`.ko` 不入 git）
