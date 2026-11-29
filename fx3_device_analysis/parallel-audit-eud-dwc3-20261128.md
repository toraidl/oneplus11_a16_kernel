# Find X3 EUD / DWC3 / USB PHY 静态审计（2026-11-28）

范围：只读核对 Kona 5.15 源码、Find X3 stock boot DT / DTBO 与本地 4.19 对照。没有操作设备、构建模块、改 DT 或改现有候选。此报告只处理 TLMM、SMB5/PDPHY 已成功解锁之后的 EUD、MSM DWC3 glue、HS/SS PHY。

## 结论摘要

1. **已确认的优先级最高的兼容差异：** stock DWC3 子节点使用 `dr_mode = "drd"`。4.19 的 USB mode parser 和 MSM DWC3 state machine都支持 `drd`；当前 5.15 的 `dwc3-msm-core.c` 和 common USB mode parser都不支持这个字符串。MSM glue把它解析成 `USB_DR_MODE_UNKNOWN`。有效 DT 同时有 extcon，所以 probe 不走“无 extcon”默认启动分支；VBUS notifier 仅在 glue mode 为 OTG 时排队 OTG resume work。该差异足以解释“SSUSB 已 bind 但 core/UDC 未开始初始化”的可能路径，尚未有 5.15 实机 probe 记录证明它就是本次 UDC 缺失的根因。
2. **其他关键 DT 资源未发现确定的缺项：** EUD 的 compatible、两段寄存器资源、secure 模式属性、PDC IRQ 和 `eud_ahb2phy_clk` 名称与驱动要求相符。DWC3 的 `core_base`、必需 `pwr_event_irq`、GDSC、必需 clocks/reset、GSI 参数、IOMMU 以及 HS/SS PHY phandles均存在。HS/SS PHY compatible、regulator、clock/reset 名称和必需 init 数据也能匹配当前驱动。
3. **DTBO 会恢复 USB0 对两个 extcon provider 的引用。** `kona-pmic-overlay.dtsi` 的 `&usb0` overlay 明确设置 `extcon = <&pm8150b_pdphy>, <&eud>`。基 DT 的 `ssusb@a600000` 没有 extcon 属性；只改基 DT 中该属性不足以隔离 EUD，除非最终有效树上的 fragment 也被处理。PDPHY 供应链不在本报告的重复审计范围内。
4. **不要把模块加载成功当作设备 probe 成功。** `insmod` 返回值只说明 driver 注册；设备是否绑定、probe 的返回 errno、以及随后是否初始化 Synopsys core 是三个不同阶段。旧的“EUD/DWC3 崩溃”无 trace 的尝试仍不能当作确证。

## 1. EUD：匹配项和 probe 资源

### DT 与 driver 对照

| 用途 | stock Find X3 DT | 5.15 EUD driver 要求 | 静态结论 |
|---|---|---|---|
| match | `/soc/qcom,msm-eud@ff0000`，`compatible = "qcom,msm-eud"` | `msm_eud_dt_match[]` 匹配 `qcom,msm-eud` | 相符；节点单元地址名 `@ff0000` 不影响按 compatible 匹配 |
| EUD MMIO | `reg = <0x88e0000 0x2000>, <0x88e2000 0x1000>`；`reg-names = "eud_base", "eud_mode_mgr2"` | 必取 `eud_base`；仅 secure 模式取 `eud_mode_mgr2` | 相符 |
| 安全模式 | 存在 `qcom,secure-eud-en` | 该属性使 probe 使用第二段 `eud_mode_mgr2` 并调用 SCM IO read | 资源存在；SCM 运行结果尚无本次 5.15 捕获 |
| IRQ | `interrupt-names = "eud_irq"`，PDC hwirq 11 / level-high | `platform_get_irq_byname(..., "eud_irq")`，随后请求 IRQ 和 wake IRQ | 名称及源属性相符；要用 probe/bind 证据确认 IRQ domain 当时可用 |
| clock | `qcom,eud-clock-vote-req`；`clock-names = "eud_ahb2phy_clk"`，GCC USB PHY CFG AHB2PHY | 该布尔属性使 probe 必取并 enable `eud_ahb2phy_clk` | 名称及 provider 符合目标 DT |
| 可选 clock | DT 没有 `eud_clkref_clk` | `eud_clkref_clk` 获取失败会置 NULL，不是 probe 必需项 | 不是静态缺项 |
| 可选 TCSR | DT 没有 `qcom,eud-tcsr-check-enable` | 只有该属性开启时才要求 `eud_tcsr_check_reg` | 不适用；DT 缺这个可选资源不构成 mismatch |

证据行：`eud.c:638-719, 743-763, 765-806, 831-849`；stock unpacked DT `boot-unpack/boot-dtb.dts:5060-5072`；Kona 源 DT `kona.dtsi:2580-2592`。

### Probe 会做什么

- Probe 分配并注册 EUD extcon、映射 `eud_base`、取 IRQ/secure resource/clock、请求 IRQ、启用 IRQ wake、注册 UART port。`eud.c:647-739`。
- `qcom,secure-eud-en` 打开时，probe 的 `check_eud_mode_mgr2()` 会做 SCM read；随后 `msm_eud_hw_is_enabled()` 再检查 bootloader 留下的 EUD 状态。若 bootloader 已使能，driver 会启用 EUD IRQ mask、设置 extcon USB/SDP 状态并跟随现存 EUD 状态运行。相关路径在 `eud.c:128-155, 765-804`。
- Probe 本身没有无条件把 EUD 从 disabled 切为 enabled。实际 `enable_eud()` 会写 EUD CSR、可能通过 SCM 写 secure enable，并改变 extcon；它由 module parameter 的 set callback 调用，见 `eud.c:157-198, 235-264`。隔离试验不要传入或写入 `enable=1`；需要记录参数默认值和 bootloader-state 分支。`enable=1` 参数若在 module init 前处理时，callback 因 `eud_ready == false` 直接返回，不能当作已经启用的证明。
- EUD 的 `msm_eud_probe()` 没有稳定的 success log。单看 `eud.ko` 的加载 rc 不够；至少要在 FFS 日志中看到 `88e0000.qcom,msm-eud` 的 driver symlink，或用独立诊断模块输出 probe entry/return。

## 2. DWC3 MSM：当前 stock 属性契约

驱动 match 为 `qcom,dwc-usb3-msm`，driver 名是 `msm-dwc3`；不要按 `dwc3-msm` 去查绑定。见 `dwc3-msm-core.c:7334-7355`。

### Parent `ssusb@a600000`

stock DT `boot-dtb.dts:15297-15326` 的资源与硬性读取如下：

- `compatible = "qcom,dwc-usb3-msm"` 与 match 表相符；`reg-names = "core_base"` 是 probe 必需的 MMIO resource，存在。
- 必需中断名只有 `pwr_event_irq`；stock 有它。`dp_hs_phy_irq`、`dm_hs_phy_irq`、`ss_phy_irq` 都存在；缺少的 `hs_phy_irq` 在 5.15 中是 optional，不构成不兼容。Driver 表和检查在 `dwc3-msm-core.c:374-442, 5949-5977`。
- `USB3_GDSC-supply` 与 `devm_regulator_get(..., "USB3_GDSC")` 对应。
- 必需 clock/reset 名：`iface_clk`、`core_clk`、`sleep_clk`、`utmi_clk`、`core_reset`，stock 都有。`bus_aggr_clk` 也有；`noc_aggr_clk` 和 `cfg_ahb_clk` 没有，但这两者是按可选路径处理。必需检查见 `dwc3-msm-core.c:4532-4634`。
- `qcom,core-clk-rate`、`qcom,core-clk-rate-hs`、`qcom,num-gsi-evt-buffs = <3>` 和六个 `qcom,gsi-reg-offset` 值都存在；代码要求核心频率值和数量为 6 的 GSI offset，见 `dwc3-msm-core.c:4568-4583, 5809-5833`。
- `iommus` 和 `qcom,iommu-dma` 存在；其 provider compatible `qcom,qsmmu-v500` 在该树的 ARM SMMU match 表内（`drivers/iommu/arm/arm-smmu/arm-smmu.c:3686`）。如果 SMMU 实际未 bind，仍可能在 driver core 层延期；这是 supplier 状态，不是缺少 DT 属性。
- **已知但非 probe blocker 的整合差异：** stock node 带旧式 `qcom,msm-bus:name/num-cases/num-paths/vectors-KBps`，没有 5.15 `dwc3_msm_interconnect_vote_populate()` 要求的 `interconnect-names` 与 `qcom,interconnect-values-nom/svs`。该 helper 会返回 `-EINVAL`，但 `dwc3_msm_parse_params()` 只打印 `Using default bus votes` 并继续；后续 ICC path 失败也被置空。因此这是 bus vote 降级，不是目前可证明的 DWC3 probe 失败原因。5.15 读取位置 `dwc3-msm-core.c:5741-5800, 5845-5863`；4.19 driver 使用 msm-bus API，可见 `android_kernel_oneplus_sm8250/drivers/usb/dwc3/dwc3-msm.c:2519, 4002`。

### Parent/child 和 PHY phandle

- child `/soc/ssusb@a600000/dwc3@a600000` 使用 `compatible = "snps,dwc3"`，`reg`、GIC IRQ 和 `usb-phy = <HS PHY>, <SS PHY>` 均在 stock DT 中。5.15 MSM glue 明确读取这两个 legacy `usb-phy` phandle 并调用 `devm_usb_get_phy_by_node()`，`dwc3-msm-core.c:5677-5713`。这不是 5.15 新式 `phys`/`phy-names` 布局缺失。
- Core PHY init 不等同于 PHY module 加载。`dwc3_msm_core_init()` 先调用 HS `usb_phy_init()`，super speed 时再调用 SS `usb_phy_init()`，然后才 populate `snps,dwc3` 子设备，见 `dwc3-msm-core.c:5552-5596`。因此要分开看 PHY platform probe、MSM DWC3 platform probe、USB PHY init 和 Synopsys child bind。

## 3. 明确的 `dr_mode="drd"` 不兼容

stock child DT 明确为 `dr_mode = "drd"`（`boot-dtb.dts:15328-15342`）。4.19 的 `drivers/usb/common/common.c:98-104` 把 `drd` 映射到 `USB_DR_MODE_DRD`，并且 4.19 MSM glue 在 `dwc3-msm.c:4097-4113` 对 `USB_DR_MODE_DRD` 有明确分支。

当前 5.15 的差异是确定的：

1. `dwc3-msm-core.c:348-353` 的 `usb_dr_modes[]` 只有 UNKNOWN、host、peripheral、otg；
2. `dwc3_msm_parse_core_params()` 在 `:5689-5692` 用该表 `match_string()`，所以 DT 的 `drd` 变成 `USB_DR_MODE_UNKNOWN`；
3. child 自己经 5.15 common parser `common.c:175-199` 也会把 `drd` 变成 UNKNOWN，DWC3 core 再在 `dwc3/core.c:54-55` 把 UNKNOWN 默认成 OTG。故 child core 的 fallback 与 glue 的 `mdwc->dr_mode` 状态不一致；
4. 有效 stock overlay 在 parent USB0 上加入 `extcon`。因此 `dwc3_msm_probe()` 会运行 `dwc3_msm_extcon_register()`，而不会走 `!mdwc->extcon` 的 default-mode 初始化路径（`:6114-6117, 6145-6178`）。
5. `dwc3_msm_vbus_notifier()` 会更新 `vbus_active`，但只在 `mdwc->dr_mode == USB_DR_MODE_OTG` 时为 OTG queue resume work（`:4714-4722`）。若初始事件仅为 VBUS 且 mode 保持 UNKNOWN，`sm_work` 的 `DRD_STATE_UNDEFINED` 初始化入口不会由这个路径启动；只有 `qcom,msm-probe-core-init` 可走另一个显式入口，而 stock parent 没有该属性（base node `:15297-15326`，DTBO fragment 9 仅添 extcon）。

这是 **静态可证的解析不匹配 + 由控制流支持的启动阻断假设**，不是“已经证实的 UDC 根因”。若 `msm-dwc3` bind 成功但没有 `dwc3` child/UDC，优先检查此路径。

最小候选修法（仅建议，未改动）：

- 在 `dwc3-msm-core.c` 的 glue 层解析中把输入字符串 `"drd"` 显式规范化为 `USB_DR_MODE_OTG`，再做现有索引解析；**不能**只把字符串追加到数组，因为当前 common enum 没有 `USB_DR_MODE_DRD`，会造成枚举值错位。
- 或者在最终有效 DT 的 `dwc3@a600000` child 上把 `dr_mode` 改成 `"otg"`。stock fragment@9 只设置 parent `extcon`，未重写 child `dr_mode`，因此这个属性可在最终 DT patch 中单独处理。两条路都需先取得 DWC3 probe/core-init/UDC 的分层证据，再决定是否固化。

## 4. HS / SS PHY 资源和实际硬件访问顺序

### HS PHY `hsphy@88e3000`

stock `boot-dtb.dts:15374-15388` 与 `phy-msm-snps-hs.c` 要求对应：compatible `qcom,usb-hsphy-snps-femto` 在 match 表中；`reg-names` 含 `hsusb_phy_base` 和 `eud_enable_reg`；有 `ref_clk_src`、`phy_reset`、三项 `qcom,vdd-voltage-level`，以及 `vdd`、`vdda33`、`vdda18` supplies。override 序列也在 DT 中。probe 读取并映射 EUD enable resource，见 `phy-msm-snps-hs.c:844-903, 905-1008`。

需要把它与 EUD 分开：HS PHY probe 尾部会读 `eud_enable_reg`，若 EUD 已开启则会调用 `msm_hsphy_enable_power(phy, true)` 保持 LDO，见 `:1014-1021`。这是加载 HS PHY driver 时可能发生的实际 rail 操作，哪怕 DWC3 MSM glue 尚未加载。因此先做纯 EUD-only 观测，不要把 HS PHY 一并带入；之后再单独验证 PHY probe。disable 路径也会读同一寄存器（`:758-773`）。

### SS PHY `ssphy@88e8000`

stock `boot-dtb.dts:15391-15407` 使用 `qcom,usb-ssphy-qmp-dp-combo`，在 5.15 match 表支持范围内（`phy-msm-ssusb-qmp.c:151-169`）。驱动硬性要求 `qmp_phy_base`、`qcom,qmp-phy-reg-offset`、非空 `qcom,qmp-phy-init-seq`、三项 `qcom,vdd-voltage-level`、`vdd-supply` 和 `core-supply`；stock 全部存在，见 `:980-1017, 1049-1079, 1103-1135`。

stock clock names 包含驱动要求的 `aux_clk`、`pipe_clk`，有条件获取的 `com_aux_clk`，以及后续 clock-parent 选择需要的 `pipe_clk_mux`/`pipe_clk_ext_src`；`ref_clk_src` 可选。reset names `global_phy_reset`、`phy_reset` 存在。驱动解析位置 `:816-880, 883-927`。`usb3_dp_phy_gdsc-supply` 没出现在该 stock PHY node；驱动将其作为 optional regulator，并对 `-ENODEV` 继续，见 `:1137-1145`，所以静态 DT 缺项不是确定 mismatch。

QMP 的实际寄存器 init 序列发生在 `usb_phy_init()`，不是单纯 `insmod phy-msm-ssusb-qmp.ko`。在 SSUSB probe 尚未被批准前，PHY driver load/probe 和 PHY power-up/init 应分阶段取证。

## 5. DTBO 与供应链边界

- base `boot-unpack/boot-dtb.dts:15297-15326` 的 `ssusb@a600000` 没有 `extcon`。
- stock `kona-pmic-overlay.dtsi:240-245` 对 `&usb0` 设置 `extcon = <&pm8150b_pdphy>, <&eud>`。提取 DTBO 的 `dtbo.0.dts:2329-2335, 16863-16865` 显示 fragment@9 target 是 `usb0`，extcon 两项由本地 phandle `0x08`（PM8150B USB-PDPHY，`:865-875`）和外部 EUD symbol fixup组成。
- 因此只删/改打包 base DT 的 extcon，原 DTBO overlay 生效后会恢复它。若需单独诊断 EUD，采用“设备驱动尚未注册”的隔离方式，不要假定 base DT 上删属性就会移除供应关系。
- 5.15 MSM DWC3 的 `MODULE_SOFTDEP("pre: phy-generic phy-msm-snps-hs phy-msm-ssusb-qmp eud")`（`dwc3-msm-core.c:7353-7355`）只是加载顺序提示，不代表这些 platform device 已成功 probe/bind。

## 6. TLMM/SMB5/PDPHY 解锁后的最小诊断矩阵

每阶段用相同的 Image、最终 DTB/DTBO 组合、cmdline、PDC variant、基础模块和 FFS/ramoops 读取路径；每阶段只加列出的 provider/driver。先要求 TLMM、SMB5、PDPHY 的设备确实绑定，再开始本矩阵。EUD 参数保持默认，不向 `/sys/module/eud/parameters/enable` 写值。

| 阶段 | 允许新增 | 必须暂不注册/加载 | 关键判据 |
|---|---|---|---|
| A：无 EUD 基线 | 已验证的 TLMM、SMB5、PDPHY 与基础诊断模块 | `eud.ko`、HS/SS PHY module、`dwc3-msm.ko` | 记录 `88e0000.qcom,msm-eud` 的 deferred supplier，`a600000.ssusb` driver/unbound 状态，`/sys/class/udc`；这一阶段只作已知基线 |
| B：EUD-only | 仅新增 `eud.ko` 及其已验证基础 provider | HS/SS PHY 和 `dwc3-msm.ko` | FFS 中分别记录模块 load rc、EUD device driver symlink、EUD extcon 是否注册、SCM/IRQ 错误及 bootloader EUD state；SSUSB 不应开始 probe，因为 glue driver 未注册。若这里就无 capture，只能说明 EUD-only 候选未留证，不能据此断言 EUD panic |
| C：PHY provider-only | 保持 B，再单独加载 HS PHY，捕获并复核；通过后再单独新增 SS PHY | `dwc3-msm.ko` | 查看各 PHY device symlink、probe error/deferred、module rc；特别记录 HS PHY 的 `eud_enable_reg` read/rail-enable 分支。无 DWC3 glue 时，这能把 PHY platform probe 与 DWC3/SSUSB probe 分开 |
| D：释放 SSUSB probe | 保持已验证 EUD + 两 PHY + TLMM/SMB5/PDPHY；最后加载 `dwc3-msm.ko` | 不省略任何已有供应商，不同时换 DT/PDC/module | 先判断 `a600000.ssusb -> msm-dwc3`；再判断 child `a600000.dwc3 -> dwc3`、`/sys/class/udc`。采集 child mode 字符串与 glue 解析结果，核查 `drd` 是否落到 UNKNOWN、是否进入 resume/core init；记录 `devices_deferred` 和 EUD/PDPHY extcon event |

阶段顺序必须保证 EUD-only 阶段没有已经注册的 `msm-dwc3` driver：当 EUD bind 后，driver core 会自动重试因 extcon supplier 延期的 SSUSB probe，不能在同一阶段“顺带”注册 glue。若需要观察真实 SSUSB probe，单独在阶段 D 才注册 `dwc3-msm`。

### 如何取得真实 probe 结果

- load rc、platform driver registered、platform device bound 是分开的字段。对成功结果，记录 device 的 `driver` symlink；对子设备同样记录 `a600000.dwc3/driver`。module load rc=0 不代替这两项。
- probe 失败时保存完整 5.15 kmsg。driver core 对非 `-EPROBE_DEFER/-ENODEV/-ENXIO` 失败会打印 `probe of <device> failed with error <errno>`，见 `common/drivers/base/dd.c:521-535`。`-EPROBE_DEFER` 则应同步保存 `/sys/kernel/debug/devices_deferred` 的具体 supplier reason；它不属于一般的失败 errno 输出。
- 对 probe 成功但未有明确返回 log 的 EUD / MSM DWC3，可在**独立诊断副本**中加 probe entry / exit + `ret` 单行标记，确保写入 FFS 所读的同一 kmsg/ramoops。不要把 `insmod` rc 或手工 sysfs `bind` store rc 当作原始 probe return；`device_driver_attach()` 会把 `-EPROBE_DEFER` 改成 `-EAGAIN`（`common/drivers/base/dd.c:1071-1084`）。
- DWC3 内层阶段要同时记录：MSM glue probe return、core child platform probe/bind、`usb_phy_init()` 返回、UDC 是否注册。`dwc3_msm_core_init()` 只有在 state machine / resume 路径进入时才初始化 PHY 和 populate child（`dwc3-msm-core.c:5552-5596, 6924-6950`）。
- 每个阶段捕获一次后先验证 raw capture/5.15 banner、目标身份和 stock recovery，再分析；no-capture 没有探针阶段和错误 errno，不能替代 probe 返回证据。

## 7. 证据边界与可执行判断

**已证实：** 当前 stock base DT + stock DTBO 对应 EUD/PDPHY extcon 依赖；EUD、DWC3 硬性资源名及 PHY 必需配置总体匹配；5.15 `drd` 解析不匹配是源码事实；4.19 接受 `drd`；旧无 capture 测试不是 panic 证明。现存有效采集记录 `a600000.ssusb` 等待 `88e0000.qcom,msm-eud`，UDC absent，但没有 EUD 已 bind 后的 DWC3 probe 返回码。

**较强假设：** 如果后续 EUD bind、MSM DWC3 bind 都成功，但 child/UDC 不起来，`dr_mode=drd -> UNKNOWN` 可能使 extcon VBUS notifier不启动 MSM glue state machine；这是先验证/修复的首要源码路径。

**未知：** EUD probe 的实际 SCM/IRQ 返回，bootloader EUD 初始状态；MSM DWC3 在当前模块 ABI/有效 overlay 下的 probe return；HS/SS PHY probe 和 init 是否成功；core child/UDC 是否会在 `drd` 规范化后注册；legacy msm-bus 到 ICC 的缺失对实际性能/USB runtime 的影响。任何 module rc=0、stock recovery、FFS reader 枚举都不能单独补足这些未知。

