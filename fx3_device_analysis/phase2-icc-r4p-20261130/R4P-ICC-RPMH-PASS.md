# R4′：ICC → BCM voter → RPMh 完整链路通过（2026-11-30）

镜像：`candidate/phase2-icc-r4p.img`
SHA256：`41b177932f1f82ed43eade604bb841d21cc0884c0a6dfc72a7fcc44c10b7ceea`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-phase2-icc-r4p-20261130/`

R4′ 只改 init：trace 起点从 `write_UDC` 前移到 `icc-rpmh.ko` 后、
`qnoc-qos.ko`/`qnoc-kona.ko` 前；kernel/DTB/cmdline/41 模块与 R4/R3
字节一致。新增 32 KiB 上限的 `/sys/kernel/debug/cmd-db` dump。

## 1. 实机结果

```
FX3TRACE: lines=127 bytes=20563 total_bytes=19800
FX3CMDB: lines=145 bytes=6904 total_bytes=5599
```

事件计数：

| event | count |
|---|---:|
| `icc_set_bw` | 33 |
| `bcm_voter_commit` | 15 |
| `rpmh_send_msg` | 49 |
| `rpmh_tx_done` | 34 |

时间线：qnoc 注册 15.802–15.804 s；apps-SMMU `icc_set_bw` 15.833 s；
DWC3 `icc_set_bw` 16.517 s；trace 起点在 qnoc 之前；`write_UDC` 19.5 s。
R4 的空 trace 确实是窗口太晚，不是 tracepoint 缺失。

ADB、ICC summary、`capture_ok=1`、`diagnostic_chain_ok=1`、回 stock 均正常。

## 2. DWC3 / apps-SMMU 的 `icc_set_bw`

DWC3 四条路径（16.517 s）：

```
xm_usb3_0-ebi        a600000.ssusb node=xm_usb3_0 ... avg=1000000 peak=1250000
xm_usb3_0-qhs_ipa    a600000.ssusb ...                 avg=0       peak=2400
acm_apps-qhs_usb3_0  a600000.ssusb ...                 avg=0       peak=40000
```

apps-SMMU（15.833 s）：

```
qnm_gemnoc-qhs_imem_cfg dev=15000000.apps-smmu node=qnm_gemnoc ...
    avg=0 peak=1000
```

与 R3 的 `interconnect_summary` 完全一致；这次是 tracepoint 逐节点记录，
不是聚合快照。

## 3. BCM voter 与 RPMh

cmd-db 地址映射（`FX3CMDB`）：

| addr | BCM | 观测 data |
|---|---|---|
| 0x50000 | MC0 | `0x6fa03e80` |
| 0x50004 | SH0 | `0x6fa03e80` |
| 0x50028 | SN0 | `0x6fa03e80` |
| 0x5002c | SN1 | `0x6fa03e80` |
| 0x50074 | CN0 | `0x6fa03e80` |
| 0x50078 | QUP0 | `0x6fa03e80` |
| 0x50044 | SN7 | `0x21d78936` |
| 0x50014 | SH4 | `0x60000014` |
| 0x500a4 | SN11 | `0x60000001` / `0x60000004` / `0x6000004b`；SLEEP `0x40000000` |

- **CONFIRMED：keepalive BCM 被无条件投 16000**。`0x6fa03e80` 的低 16 位
  `0x3e80=16000`，bit30 为 commit；这与 `bcm-voter.c` 的 init 分支和 Opus
  审计的预测一致。MC0/SH0/SN0/SN1/CN0/QUP0 上的 DWC3/apps-SMMU 票在硬件
  层被 keepalive 掩盖。
- **CONFIRMED：非 keepalive BCM 收到 USB 票**：SN7 `0x21d78936`、
  SH4 `0x60000014`、SN11 `0x60000001/0x60000004/0x6000004b`。
- **CONFIRMED：RPMh 提交与完成**：每个 `rpmh_send_msg` 都有对应
  `rpmh_tx_done`（49/34，含同一 request 的多个 cmd），没有
  `Error sending AMC RPMH requests`。
- **HYPOTHESIS：BCM data 到带宽的精确换算**。cmd-db aux 已拿到
  （SN7 `[50 16 08 00 10 00 03 00]` 等），但本轮只验证地址/值/提交，
  没有把 unit/width/vcd 解码成 MB/s。原始 data 已保存在
  `fx3trace.txt`/`fx3trace.json`，需要时再算。

## 4. 结论

- **ICC 五段链路全部 CONFIRMED**：consumer `icc_set_bw` →
  qnoc aggregate → BCM voter commit → RPMh send → tx_done。
- **keepalive 掩盖假说 CONFIRMED**：CN0/QUP0/SN0/SN1/SH0/MC0 的
  `0x6fa03e80` 是 init 票；DWC3 的真实贡献只在 SN7/SH4/SN11 上可见。
- **R4 的空 trace 已解释并修正**；R4′ 是 ICC 的最终硬件层证据。
- **SS 仍与 ICC 无关地挂起**（物理线缆受限）；本结果不影响 USB2 下的
  ACM/ADB 基线。

## 5. 产物

- `fx3trace.txt`：127 行 trace 原文
- `fx3cmdb.txt`：145 行 cmd-db 映射
- `fx3trace.json`：解析后的 ICC/BCM 汇总
- `host-adb.log`：主机 ADB 证据
- `ffs-validation.json`：`capture_valid=true`、`diagnostic_chain_verified=true`
