# 协调方复核：Neon errfatal 分析 §3/§5 与 stage1b 加固范围

日期：2026-12-09。复核对象：
`NEON-ERRFATAL-ANALYSIS-20261209.md`（commit ff99b584e）。

## 1. §3 协议对照 — 事实核验通过

在 stock 4.19 `/home/bruce/android_kernel_oneplus_sm8250/drivers/soc/qcom/dfc_qmap.c`
逐行核对：

- `:346-352` 的 ACK 分派确认为：
  `if (cmd_name == QMAP_DFC_IND) dfc_qmap_send_inband_ack();
  else dfc_qmap_send_cmd();`
  → **DFC_IND 的 ACK 只走带内 `dev_queue_xmit`（:143-156），从不走
  RMNET_CTL UL**。§3.1 表述正确。
- `dfc_qmap_handle_ind()`（:158-206）在**应用完 flow control 后**
  总是返回 `QMAP_CMD_ACK`；即 stock 对每个 IND 都 ACK，但先处理
  `tx_info`（link status）或 `grant`（burst flow control）。
- END_MARKER confirm `dfc_qmap_send_end_marker_cnf()`（:420-452）
  注释明确 "needs to be sent in-band"，走 `rmnet_map_tx_qmap_cmd`。
- 头布局核对：`qmap_cmd_hdr` 的 `cmd_type` 位于 **byte 5 低 2 位**；
  `qmap_dfc_ind` 的 flags 在 **byte 17**（bit0 tx_info_valid、
  bit1 tx_info、bit2 rx_bytes_valid），`grant` 在 **byte 20**。
  stage1b 的 `skb->data[5]` 补丁与 `[17]/[20]` 计数偏移**完全正确**。
- stub 行为核对（`fx3_rmnet_ctl.c.orig:49-52`）：只 `dev_info` 打印，
  不回任何 ACK → §3.1 表中 "Dropped" 正确。

结论：§3 的协议结论成立。H1（ctl ACK 越规）是**合理且首要**的嫌疑，
但仍是假说，必须由 stub 单变量实验判定。

## 2. §5 加固范围 — 比"5 行"更大，实际约 20–25 行

Neon 只提到 DFC_IND 去掉 ctl fallback。严格对齐 4.19 还需要覆盖
短帧 INVALID 与 END_MARKER 两处，否则仍会向 ctl 发越规帧：

| 位置（`fx3_rmnet_ctl.c`，stage1b） | 现状 | 加固后 |
|---|---|---|
| `fx3_rmnet_ctl_send_ack()` :238-251 | 带内失败 → ctl fallback | 增加 `allow_ctl_fallback` 参数；DFC_IND/END_MARKER 调用方传 false |
| DFC_IND ACK :310 | `send_ack(..., true)` | 带内 only；失败 `tx_inband_err++` 后丢弃 |
| DFC_IND 短帧 :288-291 | ctl INVALID | 带内 INVALID only（4.19 对 IND 一律带内） |
| END_MARKER ACK :334 | `send_ack(..., true)` | 带内 only |
| END_MARKER 短帧 :325-328 | ctl INVALID | 带内 INVALID only |
| 其它命令（CONFIG/QUERY/UNKNOWN）:330+ | ctl | **保持不变**（4.19 用 `dfc_qmap_send_cmd`） |

影响面：仅 `fx3_rmnet_ctl.c` 单模块、无新依赖、无 ABI 变化；
`depends=mhi` 不变，`modules.dep` 无需改。

## 3. 计数器判读规则（建议写进验收矩阵）

- `tx_inband_ack` ≈ `rx_dfc_ind` + `rx_end_marker`；
  加固后 **`tx_ctl_fallback` 必须恒为 0**（出现即加固失效）
- `tx_inband_err > 0`：`rmnet_mhi0` 不存在或入队失败 → 按 4.19 语义
  **丢弃即可**，不应回退 ctl
- `rx_ind_tx_down > 0`：teardown 窗口出现 tx-down → 支持 Stage 2a
  （`netif_stop_queue`）
- `rx_ind_grant_bytes == 0` 且 `rx_dfc_ind > 0`：modem 未启用 grant 模式
  （无 DFC_CONFIG）→ Stage 2a 大概率无收益
- `rx_end_marker == 0`（11:14 / 11:33 / 12:17 三次均为 0）：
  END_MARKER 路径从未被触发 → Stage 3 的 END_MARKER 部分暂不需要；
  70 s teardown 与 END_MARKER 无关
- 重要保留：`dev_queue_xmit` 返回成功 ≠ 报文送达。
  `mhi_ndo_xmit` 在 UL ring 满时会静默丢包并返回 `NETDEV_TX_OK`，
  因此 `tx_inband_ack` 只证明"提交成功"。若需确认送达，要在
  `fx3_mhi_net` 增加 ring-full 计数（Neon 已指出，同意）

## 4. 测试矩阵 — 一处必须收紧

Neon 的 G1-G5 里含"3× 受控 WiFi-off 蜂窝提升周期"。**不建议 3 次**：

- 每次 WiFi-off 都可能触发 errfatal，失败后只能冷启动；
- 每次冷启动又有 LP1/关机卡死风险（今天多次复现）。

建议改为：

1. stub 镜像冷启动 → 只读基线（MHI ~28、SIM、rmnet_mhi0、QMAP）
2. **1 次** WiFi-off 蜂窝提升，抓：
   - ctnet teardown 时长（radio log 时间戳）、是否 `PENDING_TEAR_DOWN_ALL`
   - `mdm_errfatal` / `errfatal irq` / MHI 通道数变化
   - QMAP 计数（stub 无 debugfs，需确认身份标识）
3. 判读：无 errfatal → H1 成立；有 errfatal → H1 证伪，转 H3
4. 最多 2 个 boot 周期，超过即停、报告

## 4.1 修订（Neon 指正，已复核）

**本文件 §2 第 5 行（END_MARKER 短帧 INVALID）写错了**：stock 4.19
`dfc_qmap_handle_end_marker_req()` 对短帧返回 `QMAP_CMD_INVALID`
（`:283-284`），回到 ACK 分派处 `:346-352` 时 `cmd_name != QMAP_DFC_IND`
→ 走 `dfc_qmap_send_cmd()`（ctl）。**只有合法 END_MARKER 的 cnf
（`:420-452`，DONE 路径）才带内**。所以短帧 END_MARKER 保持 ctl 是
正确行为，我原第 5 点不成立，撤回。

**最终加固范围（4 处代码 + 2 个计数器）：**

| # | 位置 | 改动 |
|---|---|---|
| 1 | `fx3_rmnet_ctl_send_ack()` :238-251 | 增加 `allow_ctl_fallback` 参数；DFC_IND/END_MARKER 的 ACK 调用传 false |
| 2 | DFC_IND ACK :310 | 带内 only，失败 `tx_inband_err++` 后丢弃 |
| 3 | DFC_IND 短帧 INVALID :288-291 | 带内 only（4.19 对 IND 一律带内，含 INVALID） |
| 4 | END_MARKER ACK :334 | 带内 only |
| — | END_MARKER 短帧 INVALID :325-328 | **保持 ctl**（4.19 行为） |
| — | 其它命令（CONFIG/QUERY/UNKNOWN） | 保持 ctl |

**计数器（Neon 指出的真实缺陷）：**
`fx3_rmnet_ctl_tx_inband()` :230-231 当前不区分 `ack_type`，一律
`tx_inband_ack++`。加固后 DFC_IND 短帧 INVALID 会走带内，会破坏
`tx_inband_ack ≈ rx_dfc_ind + rx_end_marker` 的等式。改为：

- `ack_type == QMAP_CMD_ACK` → `tx_inband_ack++`
- `ack_type == QMAP_CMD_INVALID` → 新增 `tx_inband_invalid++`
- 恒等式恢复为：`tx_inband_ack == rx_dfc_ind + rx_end_marker`，
  `tx_inband_invalid == rx_dfc_ind_short`（END_MARKER 短帧走 ctl，
  计入既有 `tx_invalid`）

## 5. 结论

- 同意 §3 事实与 §5 排序：**stub 先行（6cf8044f）→ 加固 stage1b → 数据驱动
  Stage 2/3**。
- 加固 stage1b 的范围按本文件 §4.1 的最终版：**4 处代码 + 2 个计数器**
  （原 §2 第 5 行 END_MARKER 短帧带内的说法已撤回，保持 ctl）。
- warm-SSR（P1）同意为独立正交项：当前任何 SSR 都只能冷启动恢复，
  应并行修，但不阻塞 stub 判读。
- 设备访问：Neon 优先；冷启动后我只做只读复核，不与其抢窗口。
