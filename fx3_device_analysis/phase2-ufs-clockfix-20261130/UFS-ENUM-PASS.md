# UFS first-stage 枚举成功：DTB clock ID 修正（2026-11-30）

镜像：`candidate/phase2-ufs-clockfix.img`
SHA256：`c501ac046fc191f35dcc15865d1530641ce478cf20bbbf62e3c14e34a9c9cd25`
设备日志：`../exp-boot1/device-logs/usbfix-msm-dwc3-ufs-clockfix-20261130/`

## 1. 根因

前一轮 UFS firststage 镜像（`b05aa1fd…`）已经加载 9 个 UFS 模块，但
`ufshcd-qcom 1d84000.ufshc` 在 `ufshcd_setup_clocks` 失败：

```
gcc_usb30_sec_master_clk: status stuck at 'off' after 200 us
ufshcd-qcom 1d84000.ufshc: core_clk_unipro prepare enable failed, -16
ufshcd-qcom 1d84000.ufshc: probe of 1d84000.ufshc failed with error -16
```

custom DTB 的 UFS clock ID 仍是 4.19 编号：

| clock-name | custom DTB 旧 ID | 5.15 实际映射 | 正确 ID |
|---|---:|---|---:|
| core_clk | 0xa7 (167) | PHY_AUX_CLK_SRC | 0xa2 (162 AXI) |
| iface_clk | 0xa6 (166) | PHY_AUX_CLK | 0xa1 (161 AHB) |
| core_clk_unipro | 0xb3 (179) | **USB30_SEC_MASTER** | 0xab (171) |
| core_clk_ice | 0xaa (170) | TX_SYMBOL_0 | 0xa4 (164) |
| tx_lane0_sync | 0xb2 (178) | USB30_PRIM_SLEEP | 0xaa (170) |
| rx_lane0_sync | 0xb0 (176) | USB30_PRIM_MOCK_UTMI_SRC | 0xa8 (168) |
| rx_lane1_sync | 0xb1 (177) | USB30_PRIM_POSTDIV | 0xa9 (169) |
| ufsphy ref_aux_clk | 0xad (173) | USB30_PRIM_MASTER | 0xa6 (166) |

`0xb3` 正好是 `GCC_USB30_SEC_MASTER_CLK`，所以日志同时出现
`gcc_usb30_sec_master_clk status stuck at 'off'`。这不是 UFS 模块 ABI、
不是 regulator、也不是 PHY PLL 问题。

## 2. 最小修正

只改 DTB 两个 `clocks` 属性：

- `/soc/ufshc@1d84000/clocks`：9 个 specifier 换成 5.15
  `gcc-sm8250` 的 AXI(0xa2)、AGGRE(0x06)、AHB(0xa1)、UNIPRO(0xab)、
  ICE(0xa4)、RPMH CXO(0x15 0)、TX(0xaa)、RX0(0xa8)、RX1(0xa9)；
- `/soc/ufsphy_mem@1d87000/clocks`：ref_aux 从 0xad 换成 PHY_AUX(0xa6)。

`dtb-diff.json` 证明整份 DTB 只有这两个属性变化；kernel/initramfs/
cmdline/9 个 UFS 模块与 firststage 镜像完全一致。

## 3. 实机结果

```
ufshcd-qcom 1d84000.ufshc ... scsi host0: ufshcd
sd 0:0:0:0: [sda] 30816256 4096-byte logical blocks: (126 GB/118 GiB)
sda: sda1 sda2 sda3 sda4 sda5 sda6 sda7 sda8 sda9 sda10 sda11
sd 0:0:0:1: [sdb] ... sdb1 sdb2
sd 0:0:0:2: [sdc] ...
sd 0:0:0:3: [sdd] ... sdd1..sdd5
sd 0:0:0:4: [sde] ...
sd 0:0:0:5: [sdf] ...
```

- UFS host/PHY bind，SCSI host0 注册；
- 126 GB sda + 11 分区，另有 sdb/sdc/sdd/sde/sdf LUN；
- ADB `echo hello` 同时正常，runner `capture_ok=1`、回 stock；
- 无 SMMU context/global fault、无 oops。

## 4. 非致命但需处理的项

- `ufs_qcom_set_bus_vote: set bus vote failed -22`、
  `QoS groups undefined`、`failed to get ib/ab`：这是 5.15 UFS 驱动走
  legacy bus/QoS 路径而 custom DT 没有对应 `qcom,ufs-bus-bw`/ICC 数据。
  不影响枚举，但影响性能/投票；下一步应改为 `qcom,ufs-bus-bw` +
  ICC 路径，或显式移除 legacy 属性并验证。
- `FX3UFS: wait result=TIMEOUT ... block_count=0`：3 秒等待结束时 UFS
  尚未完成 SCSI scan；ADB 建立后已枚举。等待应改为更长/事件式，或作为
  软观测不参与判定。
- Kona PHY 模块按评审建议可移出最小链；当前只是额外加载、没有 bind
  错误。

## 5. 结论

- **CONFIRMED**：UFS first-stage 存储枚举成功（host、PHY、SCSI、分区）。
- **CONFIRMED**：根因是 custom DTB 的 4.19 GCC clock ID 与 5.15
  `gcc-sm8250` 不匹配。
- **UNKNOWN**：metadata/super/AVB 挂载、first-stage switch_root 仍未验证；
  本镜像只证明块设备枚举。
- **P1**：UFS bus vote/QoS -22 需要后续修正。
- 回退：UFS firststage `b05aa1fd…`（无时钟修正，probe 失败）→ R3
  `2c75576b…` → stock；UFS 模块链/clockfix 不应在未验证 mount 前
  称为完整 first-stage 可用。
