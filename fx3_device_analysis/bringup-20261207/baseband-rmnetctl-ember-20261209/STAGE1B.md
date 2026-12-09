# Stage 1b：IND/END_MARKER ACK 改带内（dev_queue_xmit on rmnet_mhi0）

- 日期：2026-12-09；范围：只改 `fx3_rmnet_ctl`，离线构建验证完毕。
  **未碰设备**（无 adb、无重启、无刷机、无 CNSS 重试）。
- 触发条件（协调方实机证据，`MERGED-VERIFY-1114.txt`）：stage 1 的 ctl ACK
  已生效（`rx_dfc_ind=35 tx_ack=35 rx_invalid=0 tx_err=0`）但 ctnet teardown
  仍挂（11:14:10 deactivate → DisconnectingState 90s timer → 11:16:18 才回，
  约 128s；`rx_end_marker=0` 全程无 END_MARKER 帧到达）。
  即 REPORT/ADDENDUM 预设的“tx_ack 增长但 teardown 仍挂 → 进 1b”条件成立。
- 部署路径硬约束（`LIVE-SWAP-FAIL.txt`）：`rmmod/insmod` 活体替换会触发
  MHI RMNET_CTL channel reset 不完成（`Failed to reset channel, still resetting`，
  新模块不 bind、modem 下线）。**只能走 vendor.img 开机加载**，活体替换已证伪，勿重试。

## 1. 实现（仅 fx3_rmnet_ctl.c，补丁 0002 为 stage1→1b 增量）

分发策略（`fx3_rmnet_ctl_send_ack(ctx, data, len, ack_type, prefer_inband)`）：

| 命令 | ACK 通道 | 说明 |
|---|---|---|
| DFC_IND 合法 REQUEST | **带内优先**（rmnet_mhi0 `dev_queue_xmit`），失败/无设备回 ctl | 4.19 原机行为；grant/tx_info 字段同时计数（见下） |
| END_MARKER REQUEST | **带内优先**，ctl 兜底 | 4.19 confirm 带内；datarmnet 无 bearer 时 ctl ACK，本驱动无 bearer 状态 |
| CONFIG/POWERSAVE/LL/未知 REQUEST → UNSUPPORTED；短帧 → INVALID | ctl（不变） | 协议级回复，两版 vendor 一致走 ctl |

带内发送（`fx3_rmnet_ctl_tx_inband`，无需改 fx3_mhi_net、不需要新导出符号）：

- 每次 ACK 用 `dev_get_by_name(&init_net, "rmnet_mhi0")` 现查物理口，
  `dev_put()` 在 xmit 后释放——不缓存 netdev 指针，fx3_mhi_net
  卸载/重载顺序无关，无 stale 指针风险。控制帧频率（boot 窗口 35 包量级）下
  按名查表开销可忽略；不进数据热路径。
- 帧内容：收帧逐字节拷贝、仅改 `cmd_type`（byte5 低 2 位）、
  `skb->protocol = ETH_P_MAP`、`skb->dev = rmnet_mhi0` 后 `dev_queue_xmit`，
  与 4.19 `dfc_qmap_send_inband_ack` 的做法等价（它复用收帧 skb 本身）。
- 上下文安全性：上游 MHI 的 `dl_xfer_cb` 在 threaded IRQ 线程执行
  （`mhi_intvec_threaded_handler`），进程上下文，`dev_get_by_name` +
  `dev_queue_xmit` + `alloc_skb(GFP_ATOMIC)` 均合法。
- 失败回退：查不到 `rmnet_mhi0`（物理口未 probe）或 xmit 返回错误时
  计 `tx_inband_err` 并回 ctl ACK（`tx_ctl_fallback` 计数）。注意
  `dev_queue_xmit` 吞掉 skb，ctl 兜底用的是新拷贝，只在带内未确认送达时触发，
  不会与成功带内 ACK 重复。
- 新增计数器：`tx_inband_ack`、`tx_inband_err`、`tx_ctl_fallback`、
  `rx_ind_txinfo`（IND 中 tx_info_valid 的帧数）、`rx_ind_tx_down`
  （tx_info=0 的帧数，modem 侧 TX link down 信号）、
  `rx_ind_grant_bytes`（非 tx_info 帧的 grant 累加）。
  debugfs 路径不变：`/sys/kernel/debug/fx3_rmnet_ctl/stats`。
  字段偏移按 vendor `qmap_dfc_ind`：flags@17（tx_info_valid=bit0、
  tx_info=bit1、rx_bytes_valid=bit2），grant@20 be32（用 memcpy 取值）。

## 2. Stage 2 grant 流控评估：本轮不实现，先取证

结论：**stage 1b 不做按 grant 的停/唤队列**，理由：

1. 触发条件未满足：stage 1 已证明 IND 在流（35 包且被 ACK），
   但 grant 停队列是 host 侧 TX 节流，解决的是“发多”，
   而本次故障是 teardown 时 modem 侧 endpoint 不回收（128s），
   方向不符；且本轮 `rx_end_marker=0` 说明 teardown 期间 modem 根本没走
   DFC 的 end-marker 收尾流程——缺的是确认路径/配置协商，不是 grant。
2. 实现面不止 fx3_rmnet_ctl：grant 流控需要 mux→vnd 映射与
   按 bearer 的 TX 计量/停唤队列，vendor 版绑在 `rmnet_port/qos` 结构上，
   上游 rmnet 的 port 结构私有于 rmnet.ko；在本模块单边实现只能停物理口总队列
   （误伤其它 vnd/IMS），风险大于收益，且不可经单模块回滚干净验证。
3. 先取证再定：1b 新增的 `rx_ind_tx_down` / `rx_ind_grant_bytes` 两个计数器
   直接回答“teardown 前后 modem 是否用 IND 的 tx_info=0 表示链路已下、
   grant 是否归零”。若下轮数据显示 tx_down 在 teardown 瞬间出现而
   WDS 仍等，stage 2 只需在**物理口粒度**做最小停队列
   （经同一按名查找在 IND tx_down 时 `netif_stop_queue(rmnet_mhi0)`、
   grant 帧到达时 wake），仍可只改本模块；若 tx_down 不出现，
   则问题在 DFC_CONFIG 未协商（stage 3：dfc_qmi 客户端发 CONFIG），与流控无关。

## 3. 离线构建与 ABI 校验（已完成，见 BUILD-EVIDENCE.txt 末节）

- 构建：`.kernel-sources/e5-src` + `O=.kernel-sources/e5d9-v8-kernel-out`，
  clang-r450784e，同 stage1 的 `peer-mhi.symvers`（31 条 mhi 导出）。
- 新 .ko sha256：`90dba3dfbe3b4682dcca8f344dc8605b286a4becb64a1c21eefbd27673feaec6`
  （stage1 设备在用 `7f3b1923…`、原 stub `b2c35591…` 为回滚对照；
   三者 vermagic 应一致，替换前请按 §4 复核）。
- vermagic 精确匹配设备内核；`depends=mhi`、alias `mhi:RMNET_CTL` 不变 ⇒
  `modules.dep` 与加载顺序零变更，只替换同名文件。
- modversions：36 条导入全 CRC 匹配（30 vmlinux + 6 mhi，新增
  `dev_get_by_name`、`dev_queue_xmit` 均在 vmlinux 导出集内），
  `module_layout = 0x0222dd63`，`__cfi_check` 存在。与 mhi peer 的 6 条 CRC 未变。

## 4. 打包与验收（设备窗口执行；本轮未做）

以 merged vroot2 为基底只替换 fx3_rmnet_ctl.ko（宿主机操作，刷机需另行批准）：

```sh
# 1) 记录基底现行模块哈希（回滚点；设备镜像基底为 f5112a3b，含 stage1 7f3b1923，
#    宿主机 vroot2 现存的可能是 stub b2c35591——以 sha256sum 实测为准，勿凭本文猜测）
sha256sum /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/fx3_rmnet_ctl.ko
cp /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/fx3_rmnet_ctl.ko \
   /tmp/opencode/fx3_rmnet_ctl.ko.rollback
# 2) 替换为 stage1b（先离线复核新 .ko 哈希 = 90dba3df… 或重新构建后的记录值）
cp <stage1b fx3_rmnet_ctl.ko> /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/fx3_rmnet_ctl.ko
grep fx3_rmnet_ctl /home/bruce/vendor-build-20261208/vroot2/vendor/lib/modules/5.15/modules.dep
# 3) 重打 vendor.img（命令以 coloros_port 现行 mk_erofs.sh 为准，与上次 merged 打包一致）
cd /home/bruce/coloros_port && bash mk_erofs.sh vendor /home/bruce/vendor-build-20261208/vroot2
# 4) 校验新镜像后经 fastbootd 只刷 vendor（独立窗口/批准；活体 insmod 路径已证伪勿用）
```

验收（刷后开机，协调窗口内只读抓取）：
```sh
adb -s 7f95dee9 shell 'su -c "cat /sys/kernel/debug/fx3_rmnet_ctl/stats; lsmod | grep fx3_rmnet_ctl"'
adb -s 7f95dee9 shell 'getprop gsm.network.type; dumpsys telephony.registry | grep -E "mDataConnectionState|notifyDataConnection" | tail -5'
# 由协调者触发一次受控 ctnet teardown（WiFi 开关），记录墙钟后读：
adb -s 7f95dee9 shell 'su -c "cat /sys/kernel/debug/fx3_rmnet_ctl/stats"'
adb -s 7f95dee9 shell 'logcat -b radio -d -v time | grep -E "deactivateDataCall|DisconnectingState|qmi_client_send_msg_sync returns|respErr" | tail -30'
adb -s 7f95dee9 shell 'ping -c2 -W3 223.5.5.5'
```
通过判据：teardown 的 DISCONNECTING→DISCONNECTED < 2s（基线 128s）；
`tx_inband_ack` 随 `rx_dfc_ind` 同步增长且 `tx_ctl_fallback` 为 0（或仅开机早期）；
teardown 后不再出现 rc=-3/respErr=5 且数据可重入。
若仍 >2s：看 `rx_ind_tx_down` 是否在 teardown 瞬间跳变（→ stage 2 物理口停队列）
与 `rx_end_marker` 是否仍为 0（→ stage 3 DFC_CONFIG 协商问题）。

回滚：把备份的旧 .ko 放回 vroot2 同路径重打 vendor.img 经 fastbootd 刷回，
或再次打包时直接用 stage1 的 7f3b1923 文件；两条回滚都已在设备验证可达状态
（基底 f5112a3b 镜像即回滚点）。

## 5. 交付物

- `STAGE1B.md`（本文件）
- `0002-fx3-rmnet-ctl-stage1b-inband-ack.patch`（stage1→1b 增量）；
  `0001-fx3-rmnet-ctl-qmap-ack.patch` 已刷新为最终源码对 stub 的全量差分
- `BUILD-EVIDENCE.txt` 末节追加 stage1b 构建与校验记录
- 规范源码已就地修改（`modem-r5/work/rmnet-ctl/fx3_rmnet_ctl.c`，未改 fx3_mhi_net）；
  副本与 stage1 快照在 `work/fx3_rmnet_ctl/`（`.c.stage1`），.ko 产物已删不入 git
