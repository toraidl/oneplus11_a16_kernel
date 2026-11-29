# D2 PHY init 安全边界离线设计（2026-11-29）

**性质：仅静态分析。** 本次未访问设备，未执行 adb/fastboot/su，未读写 `/dev`，未刷写或启动镜像，未修改内核源码；本文不构成运行时验证。除特别标注“实机已证实”的既有审计结论外，其余均为源码/DT 静态推论。

路径约定：`K=/home/bruce/kernel_build`；下文引用均写成相对 K 的 `文件:行号`。

---

## 0. 核心结论

1. **一旦 msm-dwc3 probe 成功并进入第一次 runtime resume，SSPHY init 不是由真实线缆触发，而是 OTG 状态机初始化路径的一部分。** `DRD_STATE_UNDEFINED` 先 runtime resume，再直接执行 `dwc3_msm_core_init()`；无 VBUS/ID float 的判定在 core-init 之后才执行：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6933-6963`。
2. **当前 combined DT 有一个更危险的触发语义：`dr_mode="drd"` 在 glue 驱动字符串表中并不存在，静态上会被解析为 UNKNOWN，随后落入默认分支并合成 `vbus_active=true`。** 这会在无真实 VBUS 时也把 `B_SESS_VLD` 置位，并可能继续跨过 peripheral 启动边界；证据见 §2.3。D0 因 apps-smmu 未 ready 未走到这里，尚未实机证实。
3. **第一处 SSPHY MMIO 不是初始化序列本身，而是 `usb_qmp_update_portselect_phymode()` 内部提前调用的 `usb_qmp_powerup_phy()`。** 它写 `USB3_DP_COM_POWER_DOWN_CTRL` 与 `USB3_DP_PCS_POWER_DOWN_CONTROL`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:393-405,472-499`。
4. **最大风险不是 2 ms PCS 超时，而是“电源岛/时钟错误时 MMIO 读回 0x00000000 被误判为 ready”以及“MMIO 本身引发 NoC/SError/硬挂起”。** PCS 轮询在 bit6 为 0 时立即退出；全 0 与 ready 无法区分：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:553-569`。
5. **未修改驱动时不存在真正的“GDSC 已开但 PHY MMIO 尚未发生”的运行时前置 gate。** GDSC enable、controller clocks、core_init 与 PHY init 都在同一条内核状态机路径内连续完成；外部只能在加载前做静态/provider gate，在加载后做短时只读采样和事后判定。
6. **PHY init 返回失败后，OTG 状态机会重新排队，静态上形成无边界重试。** `core_init failed` 分支设置 `work=true`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6940-6946`，函数末尾又 `queue_work()`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:7100-7104`。并且此时 `mdwc->dwc3` 仍为 NULL，`rmmod/unbind` 走 remove 会在 `platform_get_drvdata(mdwc->dwc3)` 处存在 NULL 解引用风险：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6195-6199`。因此失败后的止损不是盲目卸模块，而是固定观察窗口后立即 capture/kexec。

---

## 1. 已接受输入事实

- r2 合并包已实机通过 SCM、Stage-A IOMMU 与 SSPHY bind；边界仍是 arm_smmu absent、msm_dwc3 absent、UDC absent，PHY init 未证明：`fx3_device_analysis/combined-package-offline-20261129-main-review.md:150-165`。
- `usb30_prim_gdsc` 的 phandle/名称/retain 属性见 combined DT：`fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:3221-3227`；`ssusb@a600000` 是其消费者：`fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17166-17184`。
- `ssphy@88e8000` 无 GDSC supply、无 `power-domains`，只有 vdd/core/clocks/resets：`fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17260-17275`；既有审计接受“硅片电源岛归属未知，必须保守视为依赖 usb30_prim_gdsc”：`fx3_device_analysis/ssphy-gdsc-power-domain-audit-20261129-main-review.md:16-25`。
- SSPHY probe 本身 inert：probe 只做时钟/reset/regulator/映射/表解析，不做寄存器读写或使能；root 审核接受：`fx3_device_analysis/ssphy-postbind-audit-20261129-main-review.md:7-13`。
- D0 实机证实 dwc3-msm 驱动可注册，但 `a600000.ssusb` 因 `supplier 15000000.apps-smmu not ready` defer，因此没有 PHY init：`fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d0-20261129/d0-runtime-20261129.md:8-17,23-32`。

---

## 2. 问题 1：从 probe 到 `usb_phy_init(ss_phy)` 的完整调用链与跳过条件

### 2.1 静态调用链

```text
dwc3-msm.ko module_init
  -> dwc3_msm_init()
  -> platform_driver_register("msm-dwc3")
  -> dwc3_msm_probe(a600000.ssusb)
       -> redriver / USB3_GDSC / clocks / resets / IRQ / core_base ioremap / parse dwc3 child
       -> 不立即上电；设置 POWER_COLLAPSE|SS_PHY_SUSPEND, in_lpm=1
       -> dwc3_ext_event_notify() 排队 sm_work
  -> dwc3_otg_sm_work(DRD_STATE_UNDEFINED)
       -> pm_runtime_enable()
       -> pm_runtime_resume_and_get()
       -> dwc3_msm_runtime_resume()
       -> dwc3_msm_resume()
            -> dwc3_msm_config_gdsc(1)
            -> assert/deassert core_reset，等待 1000-1200 us
            -> dwc3_clk_enable_disable(true)
            -> dwc3_msm_power_collapse_por()
       -> dwc3_msm_core_init()
            -> usb_phy_init(hs_phy)
            -> if max_speed >= USB_SPEED_SUPER:
                   usb_phy_init(ss_phy)
                     -> msm_ssphy_qmp_init()
```

关键证据：

- 驱动名、compatible、probe/remove/PM 回调：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:7328-7362`。
- probe 获取资源：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5924-6077`。
- “clocks/regulators 到第一次 runtime-PM resume 才打开”的注释和初始 LPM 状态：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6079-6088`。
- runtime resume 回调：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:7317-7324`。
- GDSC on、core reset、clocks on：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4116-4140`。
- controller POR 读 `GSNPSID` 且要求非零：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4177-4188,3448-3498`。
- core-init 先 HS、再按速度条件 SS：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5552-5573`。
- `usb_phy_init()` 只是调用 `x->init(x)`：`oneplus11_a16/kernel_platform/msm-kernel/include/linux/usb/phy.h:187-194`；SSPHY probe 将该函数指针设为 `msm_ssphy_qmp_init`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:1149-1155`。

### 2.2 必然/条件触发

| 条件 | 对 SS PHY init 的影响 | 证据 |
|---|---|---|
| apps-smmu provider ready | 当前 DT 保留父节点 `iommus` 时是 probe 前置；D0 已实机证实缺失会 defer | `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17166-17172`；`fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d0-20261129/d0-runtime-20261129.md:15-17,32-40` |
| msm-dwc3 probe 成功且状态机被排队 | 进入第一次 runtime resume 的前提 | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6173-6178,6903-6940` |
| runtime resume 成功 | 失败则不会执行 core-init | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6933-6946` |
| HS PHY init 成功 | HS 失败直接跳 err，SS 不执行 | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5561-5572` |
| `maximum-speed >= super-speed` | 当前 effective DT 是 `"super-speed"`，所以执行 SS init | `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17207-17210`；`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5567-5573` |
| `uphy->flags & PHY_DP_MODE` | PHY init 在资源使能前返回 `-EBUSY` | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:512-515` |

### 2.3 无 VBUS、ID float、runtime suspend 的真实语义

1. **无 VBUS/ID float 不阻止第一次 PHY init。** 状态机是在 core-init 后才检查 `ID && !B_SESS_VLD` 并 `pm_runtime_put_sync()`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6940-6963`。所以“先 init、后决定是否 suspend”是驱动原生顺序。
2. **当前 effective DT 还会合成 VBUS。** `ssusb` 父节点无 extcon/role-switch；子节点 `dr_mode="drd"`：`fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17166-17212`。glue 私有 `usb_dr_modes` 只含 `host/peripheral/otg`，不含 `drd`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:348-353`；`match_string` 失败会写成 `USB_DR_MODE_UNKNOWN`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5689-5692`。在无 extcon/role-switch 的 switch 中，UNKNOWN 落到 default，`vbus_active=true`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6145-6170`；随后 `B_SESS_VLD` 被置位并排状态机：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4270-4281,4324-4325`。
3. 因此静态推论是：**当前 DT 下即使物理无 cable，第一次 SSPHY init 也很可能发生；并且 core-init 后可能不会走“ID float/no VBUS 立即 suspend”，反而进入 IDLE 的 peripheral 分支。** 该分支会 `dwc3_otg_start_peripheral()`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6990-7008`。这是 D2 前必须纳入验收边界的 scope deviation 风险，不能假设“无线缆所以只 init 不关 UDC”。
4. runtime suspend 之后通常**不会重新 init**。suspend 使用 `usb_phy_set_suspend()`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:3968-3998`；resume 用 `usb_phy_set_suspend(...,0)`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4152-4161`。core-init 开头若 `mdwc->dwc3` 已存在会直接返回：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5558-5560`。

---

## 3. 问题 2：SSPHY init 资源、顺序与失败回卷

### 3.1 DT/驱动资源清单

| 资源 | 目标值/语义 | 证据 |
|---|---|---|
| MMIO | `ssphy@88e8000`，`qmp_phy_base` `0x88e8000..+0x3000` | `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17260-17263` |
| vdd | `pm8150_l18`，DT 电压等级 `<0 912000 912000>` uV，最大负载 47000 uA | `oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-usb.dtsi:143-146`；数值形态见 `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17264-17267` |
| core | `pm8150_l9`；节点无 `qcom,core-voltage-level`，驱动默认 `<0 1200000 1200000>` uV、默认负载 30000 uA | `oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-usb.dtsi:146`；`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:30-33,1082-1101` |
| usb3_dp_phy_gdsc | 当前 DT 缺失/(dummy)，即使 enable 也不构成真实电源岛投票 | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:240-255,1137-1145`；`fx3_device_analysis/ssphy-gdsc-power-domain-audit-20261129-main-review.md:9-10` |
| clocks | `aux_clk,pipe_clk,pipe_clk_mux,pipe_clk_ext_src,ref_clk_src,com_aux_clk` | `oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-usb.dtsi:309-317`；`fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17271-17272` |
| resets | `global_phy_reset=GCC_USB3_DP_PHY_PRIM_BCR`，`phy_reset=GCC_USB3_PHY_PRIM_BCR` | `oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-usb.dtsi:319-321` |
| init sequence | combined DT 288 个 u32 = 144 对 `<offset,value>`；驱动不支持第三项 delay | `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17269`；`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:365-379` |
| 关键寄存器偏移 | PCS_STATUS1 `0x1c14`、AUTONOMOUS `0x1f08`、LFPS_CLR `0x1f14`、POWER_DOWN `0x1c40`、SW_RESET `0x1c00`、START `0x1c44`、COM_POWER_DOWN `0x08`、COM_SW_RESET `0x04`、COM_RESET_OVRD `0x1c`、COM_PHY_MODE `0x00`、COM_TYPEC_CTRL `0x10`、PCS_CLAMP `0x1c8c` | `fx3_device_analysis/combined-armb-scm-r1-stagea-r1-20261129/candidate/combined-v3e.dts:17270`；宏定义示例 `oneplus11_a16/kernel_platform/msm-kernel/include/dt-bindings/phy/qcom,kona-qmp-usb3.h:599-616,634,723-728` |

### 3.2 `msm_ssphy_qmp_init()` 精确顺序

1. 若 `PHY_DP_MODE`，直接 `-EBUSY`，不使能资源：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:512-515`。
2. `msm_ssusb_qmp_ldo_enable(1)`：先 optional `usb3_dp_phy_gdsc`，再 vdd load/voltage/enable，再 core load/voltage/enable；失败逐级回卷：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:258-363`。
3. `msm_ssphy_qmp_enable_clks(true)`：顺序为 `ref_clk_src -> ref_clk -> com_aux_clk -> aux_clk -> cfg_ahb_clk -> clk_set_parent(pipe_clk_mux,pipe_clk_ext_src) -> pipe_clk`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:883-906`。**该函数为 void，所有 clock enable/parent 错误都被丢弃**；这是静态设计上的高危盲区。
4. combo PHY 走 `msm_ssphy_qmp_dp_combo_reset()`。非 concurrent 模式顺序：assert global、assert phy、deassert phy、deassert global：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:582-634`。返回值赋给 `ret` 后**没有检查**，继续 MMIO：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:527-539`。
5. `usb_qmp_update_portselect_phymode()` 先调用 `usb_qmp_powerup_phy()`，产生第一处 PHY MMIO；combo 类型还写/读 common/mode/typec/reset override 寄存器：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:393-470,472-499`。
6. 再次 powerup，然后写 144 对初始化序列；无逐项 delay：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:535-543,365-379`。
7. 写 `PCS_SW_RESET=0`、`PCS_START_CONTROL=0x03`，`mb()` 后轮询 `PCS_STATUS1 & BIT(6)`；bit 为 1 时 `usleep_range(1,2)`，bit 为 0 立即退出，最多 1000 次，名义预算约 1–2 ms：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:28,35-37,545-560`。
8. 超时打印 `QMP PHY initialization timeout` 和 `USB3_PHY_PCS_STATUS:%x`，返回 `-EBUSY`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:562-569`；glue 再打印 `failed to init SS PHY`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5567-5572`。
9. fail 回卷会写 `POWER_DOWN_CONTROL=0`、关 clocks、关 LDO：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:572-579`。注意：如果失败根因是电源岛/总线不可达，这个“清理写”本身也是一次高风险 MMIO。

### 3.3 delay 结论

- controller core reset 有 1000–1200 us：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:4122-4128`。
- PHY reset assert/deassert 之间没有显式 delay：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:607-630`。
- init-seq 的 DT 注释虽写 `<reg_offset,value,delay>`，但驱动结构体只有 `<offset,val>` 并顺序写，无 delay：`oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/kona-usb.dtsi:147-149`；`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:109-113,365-379`。
- PCS 轮询不是无限循环，最多 1000 次；但如果单次 `readl` 本身因总线错误卡住，软件计数无法救回：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:553-560`。

---

## 4. 问题 3：GDSC 是否覆盖 0x88e8000 不能由 DT 证明；如何降风险

1. DT 只能证明 `ssusb` 消费 `usb30_prim_gdsc`，不能证明 `ssphy@88e8000` 在哪个电源岛；既有审计已接受这一点：`fx3_device_analysis/ssphy-gdsc-power-domain-audit-20261129-main-review.md:16-25`。
2. 因此设计必须把 PHY 当作“可能受 usb30_prim_gdsc 控制”的保守模型；任何独立 direct-init/read-only MMIO dump 都不许做。
3. 未修改驱动时不能在 GDSC on 与 first PHY MMIO 之间插入外部 gate。可行性边界只有：
   - **加载前置 gate**：apps-smmu、GCC/gdsc provider、HS/SS PHY bind、regulator 实例、clock 名称全部就绪后才允许 `dwc3-msm.ko`。
   - **事后/并行只读 gate**：采样 regulator state/use_count/consumer link、clk_summary、dmesg/pstore；采样窗口必须有上限。
   - **不做 PHY MMIO 探测**：不要用 devmem 或内核诊断去读 `0x88e8000` 来“测试是否通电”。
4. 如果未来要求真正 pre-MMIO gate，必须单独审阅并修改驱动/模块参数/状态机；这超出本文范围，本文不写补丁。

---

## 5. 问题 4：失败模式与可观测信号

| 失败模式 | 驱动内可观测信号 | 静态分析 |
|---|---|---|
| vdd/core load、voltage、enable 失败 | `Unable to set HPM/voltage`、`Unable to enable/disable`、`msm_ssusb_qmp_ldo_enable(1) failed` | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:281-322,517-523`；此时尚未 PHY MMIO，相对可控 |
| clock enable/parent 失败 | **无直接错误日志**；函数丢弃返回值 | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:883-906`；只能事后用 clk_summary/超时/总线症状间接判断 |
| reset assert/deassert 失败 | `global_phy_reset/phy_reset ... failed`，但 init 继续 | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:607-630,527-539`；日志有但不中止，风险高 |
| PCS bit 永远为 1，包括读回 `0xffffffff` | `QMP PHY initialization timeout` + `USB3_PHY_PCS_STATUS:ffffffff` + glue `failed to init SS PHY` | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:553-569`；`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5567-5572` |
| MMIO 读回 `0x00000000` | **可能无任何错误**；bit6=0 被当作 ready | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:553-560`；这是最危险 false-pass |
| NoC/SError/总线 hang | 可能有 `SError`、NoC、watchdog/hung task、pstore；也可能无任何内核日志 | `readl_relaxed/writel_relaxed` 无错误返回，MMIO 点见 `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:472-499,545-566`；既有审计明确风险：`fx3_device_analysis/ssphy-postbind-audit-20261129-main-review.md:18-21` |
| controller GDSC/clock/POR 失败 | `unable to enable usb3 gdsc`、各 clock enable failed、`Controller was not turned on properly` | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:3014-3019,3806-3887,4116-4188` |
| PHY init 返回失败后的状态机循环 | ipc/dbg `core_init failed` 后 `work=true` 并重新排队 | `oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6940-6946,7100-7104`；可能导致重复上电/重复 MMIO |

pstore/日志可见性结论：regulator、reset、PCS timeout 通常有 dev_err；clock 失败和全 0 false-pass 可能没有；硬 hang/SError 是否进 pstore 取决于故障发生时机和内核能否继续执行，不得作为必然可观测条件。

---

## 6. 问题 5：最小只读 gate

### 6.1 加载 `dwc3-msm.ko` 前（只允许只读检查）

PASS 必要条件：

1. apps-smmu provider 已绑定，deferred list 不再含 `a600000.ssusb ... supplier 15000000.apps-smmu not ready`。D0 证明这是硬前置：`fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-d0-20261129/d0-runtime-20261129.md:15-17,32-38`。
2. `/sys/bus/platform/devices/88e8000.ssphy/driver` 或等价 driver symlink 存在；r2 已证明 SSPHY probe/bind 可成功，但仍 inert：`fx3_device_analysis/combined-package-offline-20261129-main-review.md:157-160`。
3. regulator core 中存在 `name=usb30_prim_gdsc` 的实例。`state` 输出语义是 enabled/disabled/unknown，`num_users` 是 `use_count`：`oneplus11_a16/kernel_platform/common/drivers/regulator/core.c:720-742,856-862`。
4. HS PHY、SS PHY、GCC、`gdsc-regulator`、interconnect provider 均已绑定；否则不加载 dwc3-msm。

### 6.2 PHY init 前后（短窗口只读采样）

**(a) GDSC 仍被持有** —— 同一采样点满足：

```text
/sys/class/regulator/regulator.N/name       == usb30_prim_gdsc
/sys/class/regulator/regulator.N/state      == enabled
/sys/class/regulator/regulator.N/num_users  >= 1
/sys/class/regulator/regulator.N/a600000.ssusb-USB3_GDSC 存在
```

consumer link 的命名规则来自 `<consumer-kobj>-<supply>`：`oneplus11_a16/kernel_platform/common/drivers/regulator/core.c:1833-1868`；`use_count` 在最后一个 enable 时增加、最后 disable 时清零：`oneplus11_a16/kernel_platform/common/drivers/regulator/core.c:2898-2901,2990-3008`。若已经 runtime suspend，`state=disabled/num_users=0` 是预期，不应误判为 init 失败；consumer link 只证明曾获取引用，不证明当前仍上电。

**(b) clocks 已开** —— 在有效窗口内只读 `/sys/kernel/debug/clk/clk_summary`（或逐时钟只读 `clk_enable_count/clk_prepare_count`，若 debugfs 存在）确认至少：

- PHY：`usb3_prim_phy_aux`、`usb3_prim_phy_com_aux`、`usb3_prim_phy_pipe`、pipe mux/source 的实际 clk_summary 名称；
- controller：`usb30_prim_master/core`、`cfg_noc_usb3_prim_axi/iface`、`aggre_usb3_prim_axi/bus_aggr`、`usb30_prim_mock_utmi`、`usb30_prim_sleep`。

精确 clk_summary 名称必须实机枚举，不能凭 DT phandle 名称硬编码。禁止写 `clk_prepare_enable` debugfs；该节点在配置下可写：`oneplus11_a16/kernel_platform/msm-kernel/drivers/clk/clk.c:3477-3490`。

**(c) PHY 未报错** —— 日志/pstore 中不得出现：

```text
msm_ssusb_qmp_ldo_enable(1) failed
QMP PHY initialization timeout
USB3_PHY_PCS_STATUS:
failed to init SS PHY
Controller was not turned on properly
unable to enable usb3 gdsc
SError / NoC error / SMMU fault / oops / BUG / WARN
```

同时，`of_platform_populate()` 只有在两个 PHY init 返回后才执行：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:5561-5584`。因此 dwc3 child platform device出现/绑定可作为“init 函数未返回错误”的间接证据，但**不能证明模拟 PHY 真正锁定，也不能排除读回全 0 false-pass**。

采样建议：加载前启动只读采样，10–20 ms 间隔、总预算不超过 2 s；不得无限循环等待。若没捕获瞬时 enabled，只能写“未观察到”，不能写“从未发生”。

---

## 7. 问题 6：回滚与止损

### 7.1 分阶段止损

1. **加载前 gate 失败**：不加载 `dwc3-msm.ko`，保持 r2/D1 边界，直接 capture/kexec。这是唯一完全无 PHY MMIO 风险的回滚。
2. **GDSC/controller clock/POR 失败**：尚未进入 PHY init。runtime resume 失败后状态机不会执行 core-init：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6933-6946`。不要手动写 GDSC/clock；记录日志后按正常 capture/kexec。
3. **PHY init 返回失败**：不要认为系统稳定。状态机将 `work=true` 并重新排队，静态上可无边界重复：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6940-6946,7100-7104`。外层实验流程必须采用固定短观察窗；一旦看到失败签名，立即停止等待后续 USB/UDC 目标，保留 capture 并尽快 kexec 回 stock。
4. **不要盲目 `rmmod dwc3-msm` 或 unbind 作为失败止损**。若 SS PHY init 在 populate 前失败，`mdwc->dwc3` 仍为 NULL；remove 开头即 `platform_get_drvdata(mdwc->dwc3)`：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6195-6199`，静态上存在 NULL 解引用风险。即便 child 已创建，remove 也会执行 runtime/clock/GDSC 路径：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/dwc3/dwc3-msm-core.c:6212-6263`，不应把它当作无风险修复手段。
5. **硬 hang/SError**：没有软件内回滚。唯一止损是事前不允许在未满足 provider/power 假设时触碰 MMIO。pstore 可能留下 SError/NoC 片段，但必须接受“无任何日志”的可能。

### 7.2 是否需要额外超时/跳过条件

- PHY 自带 PCS 轮询已有约 1–2 ms 上限，普通“bit 不变”的 PLL/PCS 失败不会无限等待：`oneplus11_a16/kernel_platform/msm-kernel/drivers/usb/phy/phy-msm-ssusb-qmp.c:553-569`。
- 但这不够：它不能覆盖 MMIO hard hang、读回全 0 false-pass、clock 错误被吞、reset 错误被吞、状态机无限重试。
- 当前 D2 设计不写补丁；因此**必须在外层实验流程设置固定观察窗和失败即 kexec 的止损**。若未来允许补丁，最小安全改动应单独审查，至少包括：core_init 失败不自动重试、clock/reset 返回值上抛、PHY init 一次性执行、失败禁止重复 MMIO 清理写或改为可审计路径。

---

## 8. 问题 7：明确禁止项

1. 禁止 adb/fastboot/su、禁止读写 `/dev`、禁止刷写/启动镜像；本设计未执行且未来 stage 也必须另行授权。
2. 禁止用 devmem/devmem2/`/dev/mem`、内核模块或 debugfs 直接 dump/读写 `0x88e8000` 任何寄存器；“只读 MMIO”仍然是 MMIO。
3. 禁止绕过 msm-dwc3 直接调用/触发 `usb_phy_init(ss_phy)`。
4. 禁止手工写 regulator enable/disable、GDSC、clock enable/parent/rate debugfs 或 reset 控制来“预通电”。
5. 禁止在 arm_smmu/apps-smmu 未 ready 时加载 dwc3-msm；禁止删除/屏蔽 `iommus` 作为默认变通。
6. 禁止把 `usb3_dp_phy_gdsc` dummy regulator 当作真实电源投票。
7. 禁止把 PCS_STATUS 读回 0 当作 PHY ready 的充分证据；禁止声称 USB link/UDC/DMA ready。
8. 禁止无限轮询 regulator/clk/log；所有采样必须有次数/时间上限。
9. PHY init 失败后禁止盲目 `rmmod/unbind`、禁止二次强制 probe、禁止重复触发状态机。
10. 禁止启动 gadget function、FFS、USB DMA 数据传输或任何越过“PHY init 未报错”边界的操作。

---

## 9. 残余未知

1. `0x88e8000` 的实际 silicon power-island 归属仍未知。
2. `pipe_clk_ext_src` 的实际频率/父子关系及既有审计所称 1 kHz placeholder 对 PLL/PCS 的影响未消解：`fx3_device_analysis/ssphy-postbind-audit-20261129-main-review.md:20-21`。
3. 当前 DT `dr_mode="drd"` 是否为打包/overlay 有意语义尚需 root 复核；在现有驱动字符串表下它不等价于 `otg`。
4. 未做也无法声称任何运行时验证；所有 gate 只是下一次获授权运行的设计。
