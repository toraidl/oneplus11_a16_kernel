# 补遗：结合原机 4.19 内核（~/android_kernel_oneplus_sm8250）的对照分析

- 源码树：`/home/bruce/android_kernel_oneplus_sm8250`，Makefile 显示 4.19.325，
  OnePlus SM8250（kona）原机内核。注意机型差异：该树主征 OnePlus 8 系
  （内置 modem/IPA 为主路径），Find X3（PEDM00）为外置 SDX55M
  （PCIe/MHI + RMNET_CTL 软件 QMAP）。RMNET_CTL 协议栈本身两机同源，
  以下对照的是协议栈与驱动语义，不是整机路径。
- 范围不变：只读源码，未执行任何 adb/设备操作；代码补丁见 REPORT.md 与
  `0001-fx3-rmnet-ctl-qmap-ack.patch`（含本补遗触发的修正，见 §2）。

## 1. 原机 4.19 的 RMNET_CTL 栈结构

```
drivers/soc/qcom/rmnet_ctl/
  rmnet_ctl_mhi.c     传输层（chan "RMNET_CTL"）：mhi_queue_transfer 投递/回收，
                      DL 帧经 rmnet_ctl_endpoint_post() 送客户端；
                      probe 从 DT 读 "mhi,mru"，缺省 256；remove 只 setdev(NULL)+synchronize_rcu()
  rmnet_ctl_client.c  endpoint：RCU 单客户端注册表 + ipc_log（RX/TX 前 32B 环形日志）
                      + debugfs ipc_log_lvl；endpoint_post 恒 alloc_skb 拷贝
drivers/soc/qcom/dfc_qmap.c    唯一客户端（ctl_dl_client_hook）
drivers/soc/qcom/dfc_qmi.c     QMI DFC 服务客户端：服务到达 → dfc_qmap_client_init()
                      注册 ctl 客户端并立即 dfc_qmap_send_config()
                      （hdr: cd=1,mux=0,cmd=DFC_CONFIG,REQUEST,tx_id 自增；
                       payload: cmd_ver=1, cmd_id=DFC_IND, tx_info=1,
                       ep_type/iface_id 来自 QMI svc_info）
include/soc/qcom/rmnet_ctl.h   CONFIG_RMNET_CTL=y（kona defconfig 均开，
                      apollo/iot 另开 DEBUG）
```

与 OnePlus11 时代 datarmnet 的差异（细枝末节，不影响语义结论）：
endpoint_post 无 `len==0xFFFFFFFF` 的 skb 直通快捷径（后加，服务 IPA 零拷贝）；
`rmnet_ctl_send_client` 在 dev 缺失时直接回 -EINVAL 不释放 skb
（ownership 在调用方，`dfc_qmap_send_cmd` 失败分支才 kfree）；debugfs 在
`endpoint_setdev` 时建、置 NULL 时删（datarmnet 改在注册/注销时）。

## 2. 语义更正：DFC_IND 必须回 ACK（本补遗的核心发现）

初版补丁基于对 datarmnet `dfc_qmap_handle_ind` 的截断阅读误判为“回 DONE 不发 ACK”。
4.19 原机与 datarmnet 两版源码复核确认：

- `dfc_qmap_handle_ind()` 正常路径（tx_info 与 grant 两种）均以
  `goto done; return QMAP_CMD_ACK;` 结束（4.19 `dfc_qmap.c:206`，
  datarmnet `dfc_qmap.c:195`）；短帧回 `QMAP_CMD_INVALID`。
- 回ACK 的通道在两版间演进：
  - **4.19 原机**：`dfc_qmap_cmd_handler` 对 IND 特判走
    `dfc_qmap_send_inband_ack()`——改 skb 的 dev 为物理口（real_dev）、
    protocol 置 ETH_P_MAP、`dev_queue_xmit` **带内**发回（IP_HW0 数据通道）；
    其余命令的 ACK/UNSUPPORTED 走 ctl（`dfc_qmap_send_cmd` → `rmnet_ctl_send_client`）。
  - **datarmnet**：`rmnet_qmap_cmd_handler` 仅当 rc==`QMAP_CMD_ACK_INBAND` 才带内；
    handle_ind 返回普通 ACK(1) → **ctl 通道**回同帧改 cmd_type=ACK。
- END_MARKER 的 confirm 两版均以带内为主：4.19 `dfc_qmap_send_end_marker_cnf`
  经 `rmnet_map_tx_qmap_cmd` 在 `qos->real_dev` 带内发送（seq 与 bearer 最近值
  匹配时先置 `ack_req/ack_txid` 挂起，burst 结束后由 `dfc_qmap_send_ack` 补发；
  无 dev/qos 时 4.19 直接放弃不发）。datarmnet 在无 dev/qos/bearer 时改为
  返回 ACK 由上层在 ctl 通道回整帧 ACK。

结论：modem 侧命令处理器能从两条通道（IP_HW0 带内 / RMNET_CTL）接收 ACK
——4.19 与 datarmnet 两个量产版本选择了不同通道且都工作在同族 modem 上；
IND 的 ACK 本身不可缺省，它是 modem grant 窗口的回收信号。
**已修正补丁**：IND 合法 REQUEST 现在回 ctl ACK（计数器 rx_dfc_ind/tx_ack），
短帧回 INVALID；END_MARKER 保持 ctl ACK（对应 datarmnet 无 bearer 回退路径）；
重构建通过（新 .ko sha256 `c6f0061a…`，取代先前 `b273a03d…`，
vermagic/modversions/CFI 复验全过，见 BUILD-EVIDENCE.txt）。
若阶段 1 计数器显示 tx_ack 正常增长但 teardown 仍挂，阶段 1b 即把
IND/END_MARKER 的 ACK 改走带内（经 `rmnet_mhi0` 的 `dev_queue_xmit`，
需在 fx3_rmnet_ctl 中按名查找物理 netdev 或在 fx3_mhi_net 增加导出 helper）。

## 3. 原机 mhi_netdev 与 fx3_mhi_net 对照

`drivers/bus/mhi/devices/mhi_netdev.c`（1175 行，Qualcomm 量产版）：

- ioctl 面与 fx3 几乎逐项相同（`SET_LLP_IP/GET_LLP/GET_OPMODE` 回 RAWIP、
  `SET_QOS_ENABLE` 回 -EINVAL、`OPEN/CLOSE` 回 0、未知 ioctl 回 0）——
  fx3_mhi_net 的 ioctl 处理是照此抄的，没有协议层错误。
  唯一实质差异：`RMNET_IOCTL_SET_SLEEP_STATE` 原机真做 MHI LPM vote
  （`mhi_device_get/put(MHI_VOTE_DEVICE)` 计数），fx3 为 no-op。
  上游 MHI core 的电源投票 API 与 msm 不同，阶段 2 若查到 netmgr 在
  teardown 时等 sleep-state 生效，再按 upstream 语义补
  （`mhi_device_get_sync/put` 或 chan 的 wake 投票），不在阶段 1 范围。
- 原机没有 `ndo_stop`：open 仅按 `ul_chan` 有无 start/stop TX 队列；
  iface 的 enable/disable 绑在 MHI 通道状态回调（chan start/stop 与
  status 四路），不随单个 PDN 的生灭——与 §2 审计结论一致，
  fx3 的 per-PDN 无状态判断成立。
- 原机 xmit 失败回 `NETDEV_TX_BUSY` 并 stop 队列（保留 skb 交上层重试），
  fx3 直接丢 skb 回 TX_OK（掩盖拥塞）。这不会挂 teardown，
  但会让“物理口 TX 停摆”不可见，阶段 2 建议对齐为 BUSY 或至少加 dropped 计数告警。
- 幅面差异（NAPI、page 链、IP_HW_ADPL/RSC 多通道）在 Find X3 外置
  SDX55M + 软件 QMAP 路径上非必需，不移植。

## 4. 对修复计划的更新

| 阶段 | 内容 | 依据 |
|---|---|---|
| 1（当前补丁，已修正） | ctl 解析 + IND/END_MARKER ACK + UNSUPPORTED/INVALID + 计数器 | §2：IND ACK 不可缺省 |
| 1b（条件触发） | IND/END_MARKER ACK 改带内（`dev_queue_xmit` 到 rmnet_mhi0） | 仅当阶段 1 tx_ack 增长但 teardown 仍挂 |
| 2 | grant 流控（`dfc_do_burst_flow_control` 语义：按 grant 停/唤对应 vnd 队列）+ `skbagg_head` 在 ndo_stop 丢弃 + xmit BUSY 化 + SET_SLEEP_STATE vote 核查 | 原机 dfc_qmi.c:1059 起的 burst FC 实现可参照计数/seq 逻辑；上游 rmnet 的 port/bearer 结构与 vendor 不同，需以 mux_id→vnd 映射重写，不能直抄 |
| 3 | dfc_qmi 客户端：QMI 服务发现拿 ep_type/iface_id → 注册真客户端 → 发 DFC_CONFIG | 原机 dfc_qmap_client_init 流程；仅当 modem 证据表明等待 CONFIG |

runtime 验收清单（REPORT.md §5）追加两条：teardown 前后
`cat /sys/kernel/debug/fx3_rmnet_ctl/stats` 中 `rx_dfc_ind` 与 `tx_ack`
的增量对照；首轮非 IND 帧限速日志确认 32B 帧的 cmd_name
（若是 IND 且 tx_ack 同步增长而问题依旧，直接跳 1b）。
