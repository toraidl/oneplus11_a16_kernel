# Find X3 P0-M7.2：USB SuperSpeed 就绪静态审计

日期：2026-11-30  
范围：只读审计源码、保存的 DT/日志与既有实验报告；没有执行 adb、fastboot、su、刷写或设备操作。新建交付物仅在本目录。

## 结论标记与当前边界

- **CONFIRMED**：`usb5`/`usb6` 是同一 xHCI `0000:c8:00.3` 对应的 USB2/USB3 半边；从该口出现 480M 不代表插错物理端口。Find X3 DWC3 的 USB3 链路目标速率是 **5000M**，不要把 root hub 显示的 10000M 当成手机链路速率。[计划审计 §B.1、§C.2](../opus-project-plan-20261130/report.md:20)；stock DWC3 DT 写 `maximum-speed = "super-speed"`：[boot-dtb.dts](../boot-unpack/boot-dtb.dts:15328)
- **CONFIRMED**：ADB Phase2 init 明确把 configfs `/max_speed` 写成 `high-speed`，注释说明 FFS 没有 SS 描述符；它不能作为 SS 功能对照。[init_kexecfull.c](../phase2-adb-20261130/adb_r2/init_kexecfull.c:1616)
- **CONFIRMED**：M5c 配置 ACM 时没有写 `max_speed`；`f_acm` 的 SuperSpeed 描述符表含 Bulk SS companion descriptors。但 M5c 写 `bcdUSB=0x0200`，这是值得记录的描述符兼容性变量；它不等同于 DWC3 的 5G 上限，也不应在本轮先改镜像。[m5_gadget_helpers.c](../m5-acm-20261130/m5_acm/m5_gadget_helpers.c:594)；[f_acm.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:240)
- **CONFIRMED**：既有 M5c ACM 双向 echo 通过，但记录未包含 host `lsusb -t`/sysfs speed，所以不能把 ACM 数据通过升级成“SS 已通过”。[M5C-PASS.md](../m5-acm-20261130/M5C-PASS.md:16)；速度漏记也见[项目计划](../opus-project-plan-20261130/report.md:110)
- **UNKNOWN**：stock 用已确认 USB3 线成功谈到 5000M 与否。14:01 的 stock 快照仍是 22d9:2769、USB 配置 adb、Bus 005 `480M`；文件没有证明当时用了 USB3 线。14:08 翻面快照没有已连接设备，不能用来证明 lane 或 orientation 的结果。[stock-usb-speed-20261130.txt](../exp-boot1/device-logs/stock-usb-speed-20261130.txt:1)；[flipped snapshot](../exp-boot1/device-logs/stock-usb-speed-20261130-flipped.txt:1)

## 1. gadget max_speed 与 ACM SS 描述符

### M5c 是否把软件 max_speed 限低

- **CONFIRMED**：M5c 的 `configure_acm_gadget()` 依次设置 VID/PID、`bcdUSB=0x0200`、strings/config、创建 `acm.usb0` 并写 UDC；代码没有写 `/sys/kernel/config/usb_gadget/g1/max_speed`。[m5_gadget_helpers.c](../m5-acm-20261130/m5_acm/m5_gadget_helpers.c:594)
- **CONFIRMED**：此源码树 `configfs.c` 的 gadget descriptor `max_speed` 初始化为 `USB_SPEED_SUPER_PLUS`（1740、1865 行）。所以“M5c 不写 max_speed”不是“默认 UNKNOWN”；本树的 configfs 默认上限是 SuperSpeedPlus。[configfs.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/configfs.c:1735)
- **CONFIRMED**：实际 UDC/控制器上限仍是另一层：stock DWC3 子节点为 `maximum-speed = "super-speed"`，QCOM parser 据此设置硬件上限；如果 max speed 输入为 UNKNOWN，`dwc3_msm_set_max_speed()` 会改用 `max_hw_supp_speed`，见 `dwc3-msm-core.c:725-739,5683-5687`。M5c configfs 默认 SSP+ 不会把 5G DWC3 变成 10G。[dwc3-msm-core.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:725)
- **CONFIRMED**：DWC3 在 Connect Done 时读取 `DSTS`，把当前 link speed 设为 `gadget->speed`；断开时先置 `USB_SPEED_UNKNOWN`。因此 UNKNOWN 是连接前的当前状态，不是 M5c 写入的配置上限。设备 SS 预期 host speed 为 5000M。[gadget.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:3906)；[Connect Done](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/gadget.c:4012)
- **CONFIRMED**：`f_acm` 的 SS 描述符数组包括 SS Bulk IN/OUT endpoint companion descriptors（`USB_DT_SS_ENDPOINT_COMP`）；ACM 具备被 host 以 SS 枚举的描述符条件。[f_acm.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/gadget/function/f_acm.c:240)
- **HYPOTHESIS**：`bcdUSB=0x0200` 可能影响 host 的 BOS/USB 3 descriptor 处理或枚举互操作性，应在 SS 链路已达到 5000M、但设备/ACM 枚举异常时用 host `lsusb -v` 检查。不要用改变 `bcdUSB` 或构建镜像来污染本轮的单变量实验。

## 2. QMP SSPHY：时钟、供电、复位与错误日志

适用驱动是本树的 `drivers/usb/phy/phy-msm-ssusb-qmp.c`；不要把另一个通用 `phy-qcom-qmp.c` 中的 QMP/PLL 逻辑当成该 USB PHY 的直接诊断代码。

### 时钟与供电

- **CONFIRMED**：probe 必需获取 `aux_clk` 与 `pipe_clk`；缺失时会报 `failed to get aux_clk` / `failed to get pipe_clk` 并 probe 失败。`com_aux_clk` 仅在 DT 的 `clock-names` 出现时请求，失败报 `failed to get com_aux_clk ret %d`。`ref_clk_src`、`ref_clk`、`pipe_clk_mux`、`pipe_clk_ext_src` 的获取失败被置空且无对应错误日志；注意 enable 路径随后对 pipe mux/source 做 parent 切换。
- **CONFIRMED**：QMP 初始化 enable 顺序为 ref source、ref、com aux、aux、可选 cfg AHB、pipe mux 选 external pipe source、最后 enable pipe clock；suspend 时反向停 pipe、切回 ref/XO、再停其余时钟。`clk_prepare_enable()` 与 `clk_set_parent()` 的返回值未检查，故运行时 enable/parent 失败可能没有直接错误行。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:816)
- **CONFIRMED**：`vdd` 与 `core`（驱动变量 `core_ldo`）是必需 regulator。缺失会分别报 `unable to get vdd supply`、`unable to get core ldo supply` 并导致 probe 失败；运行时的 load/voltage/enable/disable 错误会报 `Unable to set HPM...`、`Unable to set voltage...`、`Unable to enable...` 等。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:1123)
- **CONFIRMED**：QMP 初始化先 `msm_ssusb_qmp_ldo_enable(1)`；失败打印 `msm_ssusb_qmp_ldo_enable(1) failed, ret=%d`。其内部按顺序打开可选 PHY GDSC、vdd、core_ldo；在失败路径回收前级资源。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:240)

### reset、PLL 和 PCS timeout

- **CONFIRMED**：DP combo 且非 USB/DP concurrent 时，reset 顺序是 global PHY reset assert → USB PHY CSR reset assert → CSR deassert → global deassert；每步有 `global_phy_reset ... failed` / `phy_reset ... failed` 日志。concurrent 时仅对 `phy_reset` assert/deassert。普通 USB QMP 路径则是 `phy_phy_reset` assert、`phy_reset` assert、写 TCSR USB mode、依次 deassert CSR 与 PHY reset；失败分别打印相应 reset 名称。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:582)
- **CONFIRMED**：关键陷阱：`msm_ssphy_qmp_init()` 调用 reset 后没有检查返回值，直接继续 portselect、power-up、写 init table。因此日志出现 reset failed 不能据此认为 init 已中止；需要继续检查随后的 PHY timeout、UDC 状态及 host speed。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:517)
- **CONFIRMED**：init table 写完后驱动清 `USB3_PHY_SW_RESET`、写 `USB3_PHY_START=0x03`，轮询 `USB3_PHY_PCS_STATUS.PHYSTATUS`。计时结束仍未清零才报 `QMP PHY initialization timeout` 和 `USB3_PHY_PCS_STATUS:%x`，返回 `-EBUSY` 并关 PHY/时钟/regulators。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:538)
- **CONFIRMED**：该驱动中没有单独的 PLL-lock poll，也没有明确的 `PLL lock failed` 日志。寄存器 init table 含 PLL 配置，但 PLL、ref clock、供电等不能仅凭“无 PLL 错误行”判定正常；它们可能最终表现为 PCS PHYSTATUS 超时，或者安静地失败在返回值被忽略的时钟 enable 路径。
- **CONFIRMED**：`NO SW PORTSELECT` 只在 combo PHY、没有可用 lane 标志、且编译启用 `CONFIG_PINCTRL` 并且 device 没有关联 pinctrl state 时打印。存在此行应先调查方向数据；它不是 PLL 故障日志。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:435)

## 3. Type‑C orientation / lane mux / PD 与 extcon

- **CONFIRMED**：QMP 位定义 `SW_PORTSELECT=BIT(0)`：0=Lane A、1=Lane B；`SW_PORTSELECT_MX=BIT(1)`：1=software control。`PHY_LANE_A` 编码 `TYPEC CTRL(2)`；`PHY_LANE_B` 编码 `TYPEC CTRL(3)`。历史每次日志 `USB DP QMP PHY: Update TYPEC CTRL(3)` 表示当次确实选择 software lane B；翻面若极性更新到 CC1/lane A，预期值为 `TYPEC CTRL(2)`。[phy-msm-ssusb-qmp.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:49)；方向计算：[同文件](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:393)；`PHY_LANE_A/B` flags：[dwc3-msm.h](../../oneplus11_a16/kernel_platform/msm-kernel/include/linux/usb/dwc3-msm.h:16)
- **CONFIRMED**：DWC3 的 `dwc3_set_ssphy_orientation_flag()` 清除旧 lane flag 后，优先使用用户 override，其次 redriver orientation，最后使用 polarity extcon 的 `EXTCON_PROP_USB_TYPEC_POLARITY`。0 选 lane A，1 选 lane B。[dwc3-msm-core.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:3576)
- **CONFIRMED**：USBPD policy engine 通过 SMB5 `TYPEC_CC_ORIENTATION` 读 CC orientation，并将 `CC2` 映射成 polarity=1，通过 extcon 发布 `EXTCON_USB`/`EXTCON_USB_HOST` 的 `TYPEC_POLARITY` 与 `USB_SS` 属性；DWC3 从其 `extcon` phandle 中选择提供 polarity capability 的 provider。[policy_engine.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/pd/policy_engine.c:563)；[start peripheral](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/pd/policy_engine.c:618)；[DWC3 extcon parse](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4760)
- **CONFIRMED**：stock live-DT 保存目录 `/fx3_device_analysis/live-dt/soc/ssusb@a600000/extcon`、`.../ssphy@88e8000/extcon` 均存在；`ssusb` 还没有 `ssusb_redriver` 属性。DWC3 的 fallback 因而应检查 USBPD/extcon 极性是否随着插头翻面变化。live-DT 树保存时间为 2026-11-27；2026-11-30 的 run snapshot 也打印了 SSPHY extcon phandle `0000070c`，但没有采集翻面后的值。
- **CONFIRMED**：`qcom,usb-ssphy-qmp-dp-combo` 表示 USB/DP 共用 combo PHY 寄存器/复位资源，不代表连接 USB 时自动占用 DP lane。若 DP alt mode 真进入四 lane DP，DWC3 的 DP-only 路径会将 USB max speed 降为 High Speed；2-lane concurrent 路径则保留 USB/DP 并发模式。M7.2 应确保无主动 DP alt mode/显示扩展器参与。[dwc3-msm-core.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5381)；[DP lane handling](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5438)

## 4. 两个 GDSC consumer 与 dummy regulator

- **CONFIRMED**：`USB3_GDSC-supply` 属于 `ssusb@a600000` 的 DWC3/MSM wrapper consumer；driver 以 `"USB3_GDSC"` 获取，供 controller power-collapse 时 enable/disable。保存的 stock live DT 有此属性。若没有 regulator pointer，`dwc3_msm_config_gdsc()` 返回 `-EPERM`；真实 enable/disable 失败分别报 `unable to enable usb3 gdsc` / `unable to disable usb3 gdsc`。[dwc3-msm-core.c](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:3003)；[get regulator](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4532)
- **CONFIRMED**：`usb3_dp_phy_gdsc` 是 QMP PHY 自己的可选 consumer，功能不同。stock live DT 的 `ssphy@88e8000` 有 `vdd-supply`、`core-supply`，**没有** `usb3_dp_phy_gdsc-supply`；QMP driver 对 `-ENODEV` 打印 `usb3_dp_phy_gdsc optional regulator missing`，并令 `msm_ssusb_qmp_gdsc()` 变成 no-op。无需为 M7.2 加 dummy supply 或改 DT。[live-DT property inventory](../live-dt/soc/ssphy@88e8000)；[boot DT](../boot-unpack/boot-dtb.dts:15391)；[QMP optional handling](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:1137)
- **CONFIRMED**：dummy regulator 只能让 regulator API 表面上可调用，不能证明硬件 GDSC rail 被投票/上电。PHY GDSC 缺失因 driver 明确 optional 而可被 no-op 接受；把 dummy 用到必需的 `vdd` / `core`，或用它代替 DWC3 的 `USB3_GDSC`，都不是可接受的硬件就绪证明。

## 5. Redriver 与 DP combo

- **CONFIRMED**：stock live-DT `ssusb@a600000` 没有 `ssusb_redriver`；设备树没有独立 redriver child node。DWC3 调用 `usb_get_redriver_by_phandle()` 时未获得 redriver 后会置 NULL，方向回退到 extcon。故当前 priority 低于先验证 CC polarity 与 QMP 时钟/PHY init。[live-DT node](../live-dt/soc/ssusb@a600000)；[lookup](../../oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5924)
- **CONFIRMED**：DP combo 的共享 reset/mode 处理会影响 USB SS：init 先做 combo reset，写 TYPEC lane control，再设 combo mode/reset override；当 DP 独占四 lane 时 USB 被降速。无 DP alt mode 的普通 USB 试验仍应走正常 USB SS。
- **UNKNOWN**：当前用户连接线是否有内部 redriver/retimer 芯片、stock firmware 是否另行配置了它；静态 DT 未描述 redriver 不证明主板没有模拟器件。

## 6. P0-M7.2 单变量执行顺序（供获授权后执行）

### A. P0-M7.0：stock + 已验证 USB3 数据线

1. **冻结对照条件**：保持 stock #155、当前同一手机/同一 host 物理 USB-C 口、原本数据模式；记录时间、USB 配置、host controller 和线缆标签。只更换线缆；不刷写、不启用调试 patch、不动 kernel/DT。
2. **连接后先看 host**：记录完整 `lsusb -t`、`lsusb -d 22d9:2769` 和 `/sys/bus/usb/devices/5-1/{speed,version}`；若设备出现在 USB3 半边，再记录 `/sys/bus/usb/devices/6-1/{speed,version}`。用 `readlink -f /sys/bus/usb/devices/{5-1,6-1}` 确认枚举拓扑。将 10000M root hub 与手机自身 5000M device speed 分开记录。
3. **预期/通过**：同一物理口出现手机设备在 Bus 006/USB3 half，`speed=5000`；host root hub 可显示 10000M。stock 完成这一步才允许进入 M7.2。
4. **若仍 480M**：不跑 M5c。先确认线缆确为 USB 3 数据线且手机处于可用数据功能模式；按计划切 stock 至“文件传输/MTP”后重新采集一组 host speed，作为不同 USB gadget mode 的独立子观察。条件允许时用第二根已知 USB3 线做 stock 控制。两根线/两种数据模式仍 480M，停止 M7.2 并下调 USB SS 优先级；排查 stock USB function、线/host/Type‑C 接口。
5. **翻面仅作可解释的 A/B**：stock 主对照通过后，如果时间允许，记录同线反插后的 host 拓扑与设备是否仍有连接。仅 USB2 的 stock 路径没有设备端 lane 日志时，host 观察不能单独归因 orientation。

### B. P0-M7.2：M5c SS 测试

1. **镜像不变**：使用 M5c `m5-acm120.img`，SHA256 `4863389271b18f4e8813741b79cde790088a458c50e28ad2ad398885e0cb66d3`；只换为 A 阶段验证通过的 USB3 线，其他变量（手机、host 物理口、线方向、init 镜像）不改。M5c 无 ICC，便于独立观察 SSPHY/DWC3 链路。
2. **前置记录**：记录 host `lsusb -t`、当前 22d9/ACM 设备 sysfs speed/version、USB 配置；设备侧保留该次 boot 的完整 `TYPEC CTRL`、`QMP PHY initialization timeout`、`USB3_PHY_PCS_STATUS`、`NO SW PORTSELECT`、regulator/reset、DWC3/UDC、IOMMU fault 和 reboot/STOP 标记。不要只收缩成摘要后丢弃原始 capture。
3. **实际 ACM 连接**：在 host 记录是否出现 `1d6b:0104`、设备所在 Bus/Port、`lsusb -t` 速度、`/sys/bus/usb/devices/<bus>-1/{speed,version}`；再执行既有 `acm_probe.py` echo 并保存完整 JSON 与时间。主机的 5000M link 证明物理/协议 SS 链路；echo 另行证明 ACM endpoint 数据面。
4. **通过条件**：Bus 006 上设备 `speed=5000`、M5c ACM echo match、设备日志没有 QMP timeout/稳压器致命错误/DWC3 链路错误、无 SMMU fault。M5c 原先的 ACM echo pass 不替代 speed 记录。
5. **失败后不要改镜像**：先保留单次完整日志、原始 capture 与 STOP。只有第一组 capture 完整且可复核时，才把“插头翻面”作为下一个明确的单变量样本；翻面后重新记录 host speed 与设备 `TYPEC CTRL`。不要在同一个失败样本中同时改线、改 USB mode、调 orientation override、加 regulator 或重建镜像。

## 7. 失败矩阵与下一步

| 观测 | 判定 | 下一步（只做一项） |
|---|---|---|
| stock + 新线仍 480M | **UNKNOWN**：host/线/stock gadget 尚未闭环；M5c 结果无法归因 | 检查已知 USB3 线和手机数据模式；第二线及 MTP stock 控制完成前不跑 M5c |
| stock 5000M，M5c 480M，无 QMP timeout | **CONFIRMED**：主机口/线/stock 端 SS 可用；**HYPOTHESIS**：M5c 的 orientation、PHY/时钟、Gadget/描述符路径之一阻塞 | 先看当前 `TYPEC CTRL`；若 CTRL(3)，翻面做单变量样本并期望 CTRL(2)。仍失败再查 pipe clock parent/rate、extcon polarity、DWC3 `maximum-speed`、`qcom,vbus-valid-override` 及 host descriptors |
| QMP `initialization timeout` + `PCS_STATUS` 值 | **CONFIRMED**：QMP init 的 PHYSTATUS 未清；不是“已确认 PLL 坏” | 保存寄存器值和时间邻近日志；先检查 clock provider/pipe clk mux/ref_clk_src/com_aux_clk enable、vdd/core_ldo enable/voltage、reset 错误；PLL lock 只能作为底层假设，不存在直接 lock 错误行 |
| 出现 `Unable to ...` regulator 或 `msm_ssusb_qmp_ldo_enable(1) failed` | **CONFIRMED**：对应 regulator API/供电步骤返回失败 | 按报错区分 vdd、core_ldo 或可选 PHY GDSC；不要以 `usb3_dp_phy_gdsc optional-missing` 误判必需供电缺失 |
| 出现 `NO SW PORTSELECT`，或 QMP 未打印 TYPEC CTRL | **HYPOTHESIS**：DWC3 未提供 lane flag、extcon polarity 无效，或 pinctrl/orientation 输入未就绪 | 检查 USBPD 的 CC orientation、extcon `EXTCON_USB` 状态与 `TYPEC_POLARITY`，DWC3 `polarity_idx`、override 和 lane flag；先不要强制写 sysfs orientation |
| 反插后 CTRL(3)→CTRL(2)，速度从 480→5000M | **CONFIRMED**：本链路的 orientation/CC-lane 路径是决定因素 | 将两面原始日志及 host topology 成对保存；不再改其它变量 |
| 反插物理插头但 CTRL 仍为 3 | **HYPOTHESIS**：extcon 没更新/读到旧 polarity，或 DWC3 没在新连接路径刷新 lane flag | 检查 policy_engine CC orientation 到 extcon 的映射及 reconnect/resume 时序；CTRL(3)本身不是“固定 lane B 的 PHY 硬件损坏”证明 |
| lane B 只有 CTRL(3)失败、lane A CTRL(2)成功，或反之 | **CONFIRMED**：表现与方向相关；**UNKNOWN**：根因在 CC/extcon、QMP lane mux、线缆触点还是主板通道 | 保留两次连接方向与端口/线缆状态，检查 Type‑C polarity、QMP 写值/读回、接触/host log；不要同时加 redriver/DP/电源改动 |
| host 已见设备 5000M，但 ACM echo 不通过 | **CONFIRMED**：SS link 已经训练；**UNKNOWN**：ACM descriptors/端点/DMA/软件数据面问题 | 保留 host `lsusb -v`、sysfs speed、ACM probe 与 SMMU faults；重点观察 M5c `bcdUSB=0x0200` 与 SS descriptor 互操作，不再把问题归到线缆/PLL |

## 证据索引

- Kernel：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c`；`drivers/usb/dwc3/dwc3-msm-core.c`；`drivers/usb/gadget/configfs.c`、`function/f_acm.c`；`drivers/usb/pd/policy_engine.c`。
- Stock DT：`fx3_device_analysis/live-dt/soc/ssphy@88e8000/`、`.../ssusb@a600000/`；解包 DT 文字视图 `fx3_device_analysis/boot-unpack/boot-dtb.dts`。live-DT 中可直接看见 supply/extcon 属性文件；不把目录缺失项伪装成已捕获的 regulator 运行状态。
- 实验记录：`fx3_device_analysis/opus-project-plan-20261130/report.md`；`fx3_device_analysis/m5-acm-20261130/M5C-PASS.md`；`fx3_device_analysis/exp-boot1/device-logs/stock-usb-speed-20261130*.txt`。

## 最后 200 字总结

**CONFIRMED：**M5c 的 configfs 没写低速上限，ACM 有 SS companion 描述符；DWC3/stock DT 的能力上限是 SuperSpeed，目标为 5000M。保存的 stock live DT 已有 DWC3 `USB3_GDSC-supply` 与 Type‑C extcon，QMP PHY GDSC 则可选且缺属性，未发现 redriver 节点。每次 CTRL(3)表示 lane B；翻面应由 CC/extcon 切到 CTRL(2)。最可能的阻塞仍是线缆/stock 模式或方向输入，其次才是 pipe/ref clock、core_ldo/vdd 与 QMP 初始化。**UNKNOWN：**stock USB3 线对照尚未通过，且旧翻面快照没有设备连接。先做三项观察：stock 新线的 host 5000M；M5c 首面 host speed 与 TYPEC CTRL；若仍为 CTRL(3)+480M，翻面复测并确认 CTRL(2)。

