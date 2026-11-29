# D2：PHY init 与 UDC 注册成功（2026-11-29）

镜像：`cf2068f8c35536d0ca4ee10b1e90a9bcf08ed1432a4422a0eb38ee8ee4a359a4`
内容：DT 删除 `ssusb` 的 `iommus`、`dr_mode="otg"`；不加载 arm_smmu；`dwc3-msm` **不传 gdsc_only**（正常 PHY init 路径）。
runner rc=0，`capture_ok=1`，`diagnostic_chain_ok=1`，返回 stock #155。

## 1. 关键结果

```
DWC3-PROBE driver_registered=1 ssusb_driver_symlink=BOUND gdsc_only_param=0
GDSC-GATE result=FOUND state=enabled num_users=1 consumer_link=1
UDC-STATE a600000=PRESENT class_dir=1

[16.475] msm-dwc3 a600000.ssusb: DWC3 exited from low power mode
[16.478] dwc3 a600000.dwc3: Configuration mismatch. dr_mode forced to gadget
[16.543] msm-dwc3 a600000.ssusb: dwc3 msm iommu domain not available
[33.476] FX3DIAG: a600000.dwc3 BOUND
[33.521] FX3DIAG: UDC registered
[33.521] FX3DIAG: ssusb BOUND-msm-dwc3
```

SSPHY 的 QMP 寄存器访问真实发生且未挂起：

```
[16.475] msm-usb-ssphy-qmp 88e8000.ssphy: USB DP QMP PHY: Update TYPEC CTRL(3)
```

## 2. 这证明了什么

| 目标 | 结果 |
|---|---|
| dwc3 probe | **成功** |
| `usb30_prim_gdsc` 持有 | **是**：`enabled / num_users=1 / consumer_link=1` |
| PHY init | **发生**（QMP TYPEC CTRL 写入），未 hang |
| DWC3 core 子设备 | **BOUND** |
| UDC | **注册**（`/sys/class/udc/a600000.dwc3`） |
| SMMU fault / SError | 无（SMMU 未加载） |
| 基线 gate | 全部通过 |

这是移植以来第一次同时满足 controller probe、PHY init、GDSC vote 和 UDC 注册。

## 3. 必须记录的边界

- 这是 **DT 删除 `iommus` 的 bypass**：`dwc3 msm iommu domain not available`，
  DMA 不经过 apps-SMMU，不能用于任何隔离或 DMA 结论。
- `dr_mode forced to gadget` 是 glue（otg）与核心（gadget）的配置不一致，
  当前结果是一个 gadget 模式控制器，不是完整 OTG。
- UDC 注册不等于枚举：没有配置 gadget function，也没有在 host 侧观察到 USB 设备。
- PHY init 成功只说明寄存器路径可用，不证明 SS 速率或链路训练。
- SSPHY 的 `usb3_dp_phy_gdsc` 仍是 dummy regulator，电源岛归属仍未证明。

## 4. 下一步（D3）

1. 在 init 里用 configfs 绑定一个最小 gadget（FunctionFS 或 ACM）；
2. host 侧（开发机）在 5.15 窗口内检测 `lsusb` 是否出现新设备；
3. 若枚举成功，再讨论传输；
4. arm_smmu 仍作为独立开放项，不阻塞 USB 功能主线。

## 5. 证据

- `exp-boot1/device-logs/usbfix-msm-dwc3-d2-20261129/`
- 包：`msm-dwc3-consumer-stage-d1-20261129/`（d2/）
