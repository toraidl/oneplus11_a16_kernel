# M5c SS 尝试：物理链路仍为 HS（2026-11-30）

镜像：`m5_acm120/m5-acm120.img`
SHA256：`4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`
（未修改，仅换线缆/翻面）

## 实机结果

主机 gadget 枚举：

```
/sys/bus/usb/devices/5-1 1d6b:0104 speed=480 version=2.10
```

- 仍在 Bus 005（USB2 半边），没有 Bus 006 设备。
- `lsusb`：`Bus 005 ... ID 1d6b:0104 Linux Foundation Multifunction Composite Gadget`。
- ACM echo：`status=pass`，`FX3-ACM-PING` -> `FX3ACM:FX3-ACM-PING`，read_s=0.002。
- 设备日志：`TYPEC CTRL(3)`（lane B），SSPHY bound，无 QMP/PLL timeout，
  无 `NO SW PORTSELECT`，无稳压器错误。
- runner `capture_ok=1`、`diagnostic_chain_ok=1`，回 stock。

## 为什么这次不能判 5.15 SS 失败

M5c 是 SS-capable 的：

- configfs ACM 没有写 `max_speed`，UDC 不受 HS 上限约束；
- `f_acm` 有 `acm_ss_function`（SS 端点 + companion 描述符）；
- `composite.c` 在 `gadget_is_superspeed()` 且链路为 SS 时把设备描述符
  `bcdUSB` 设为 `0x0320`，在 HS 时设为 `0x0210`。主机看到的 `version=2.10`
  正是“SS-capable gadget 当前跑 HS”，不是配置写死 HS。

因此 480M + 无 QMP timeout 说明：主机/线缆没有建立 SS 链路，SS PHY 没有
进入需要 PLL 训练的 SS 状态。这是物理层问题，不是 5.15 SS 驱动失败。

## 结论与下一步

- **M5c ACM 在 HS 下 CONFIRMED**；**SS 状态 UNKNOWN（物理链路受限）**。
- 现有两根线都不能给出 5000M；不再用它们反复测 SS，也不再为此改 5.15。
- 暂停 SS ADB/SS 压力测试，直到有一根确认可跑 5Gbps 的 USB3 数据线
  （最好先用已知 USB3 SSD/扩展坞在同一口验证线缆）。
- 继续 P0：R4′ BCM/RPMh trace、SMMU 只读状态读出、构建硬门。
