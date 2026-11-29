# msm-dwc3 阶段前置事实（root 直接核对，2026-11-29）

本文件是给设计任务的**输入事实**，不是设计本身。每条都可复核。

## 1. 当前内核根本没有 msm-dwc3 驱动

`usb-phy-core-controlled-pair-20261129/builds/patched-artifacts/.config` 中：

```
CONFIG_USB_DWC3=y
CONFIG_USB_DWC3_DUAL_ROLE=y
CONFIG_USB_DWC3_QCOM=y
# 没有 CONFIG_USB_DWC3_MSM
```

`drivers/usb/dwc3/Kconfig:161` 定义 `config USB_DWC3_MSM`；
`drivers/usb/dwc3/Makefile:57` 是 `obj-$(CONFIG_USB_DWC3_MSM) += dwc3-msm.o`。

因此运行时 `FX3DIAG: msm-dwc3 NOT-registered` 的含义是**驱动不存在**，不是 probe 失败。

## 2. DT 契约（combined DTB `b03de387…`）

`/soc/ssusb@a600000`：

| 属性 | 值 | 解析 |
|---|---|---|
| `compatible` | `qcom,dwc-usb3-msm` | 注意不是 `qcom,msm-dwc3` |
| `reg` | `<0xa600000 0x100000>` | core_base |
| `USB3_GDSC-supply` | `<0x181>` | `/soc/qcom,gdsc@10f004` = usb30_prim_gdsc |
| `iommus` | `<0x47 0x00 0x00>` | `/soc/apps-smmu@15000000`（当前 unbound） |
| `qcom,iommu-dma` | `"atomic"` | |
| `dpdm-supply` | `<0x182>` | `/soc/hsphy@88e3000` |
| `usb-phy`（子节点 dwc3@a600000） | `<0x182 0x183>` | hsphy + `/soc/ssphy@88e8000` |
| `interrupts-extended` + `qcom,use-pdc-interrupts` | PDC | qcom-pdc 已加载 |
| `clocks` / `clock-names` | gcc 6 路 + reset | gcc-sm8250 已加载 |
| `dr_mode` | `"drd"` | |

`/soc/ssusb@a800000` 是 `status = "disabled"`。

## 3. 源码事实（msm-kernel 5.15）

`drivers/usb/dwc3/dwc3-msm-core.c`：

| 位置 | 事实 |
|---|---|
| `3007-3030` | `dwc3_msm_config_gdsc()`：`regulator_enable()` / `regulator_disable()` 包住 `mdwc->dwc3_gdsc` |
| `4532-4542` | `dwc3_msm_get_clk_gdsc()`：`devm_regulator_get(mdwc->dev, "USB3_GDSC")`，`-EPROBE_DEFER` 会向上传播 |
| `5882` | `dwc3_msm_probe()` |
| `5932-5935` | probe 内调用 `dwc3_msm_get_clk_gdsc()`，失败即 `error getting clock or gdsc` |
| `4119` | 正常上电路径调用 `dwc3_msm_config_gdsc(mdwc, 1)` |
| `4029` | 关闭路径调用 `dwc3_msm_config_gdsc(mdwc, 0)` |
| `6887-6900` | `dwc3_msm_iommu_get_domain()`：`iommu_get_domain_for_dev()`；拿不到 domain 只打印 `dwc3 msm iommu domain not available`，**不返回错误** |

推论（待设计任务确认）：`iommus` 指向未绑定的 apps-smmu **可能不会阻塞** dwc3-msm probe；GDSC 则会通过 `USB3_GDSC` consumer 名强制获取，并在正常上电时 enable。

## 4. r2 运行时事实

| 时刻 | 事件 |
|---|---|
| 15.76 s | `SSPHY-WAIT result=BOUND`（`msm-usb-ssphy-qmp`） |
| 31.73 s | `usb30_prim_gdsc: disabling`（T63） |
| 31.92 s | `kexec_file_load_rc=0` |

- SSPHY 在 GDSC 开启窗口内绑定，但不投票，GDSC 仍被 late-unused pass 关闭。
- `usb3_dp_phy_gdsc not found, using dummy regulator` 仍成立。
- 因此 msm-dwc3 必须在 probe/上电路径中自己 `regulator_enable("USB3_GDSC")`，不能依赖“当前是开的”。

## 5. 由此得到的最小设计约束

1. 必须启用 `CONFIG_USB_DWC3_MSM`（内建或模块），并确认 `dwc3-msm.o` 的依赖闭包。
2. `USB3_GDSC` 的 provider (`gdsc-regulator` + `gcc-sm8250`) 必须先就绪，否则 probe defer。
3. 必须定义“GDSC 已持有”的只读 gate（例如 regulator use_count / always_on，或 dwc3 自己的 enable 返回）。
4. 不得在 GDSC 未确认前触碰任何 SS PHY 寄存器。
5. IOMMU 是否阻塞 probe 必须从 probe 实际路径确认，不能假设。
