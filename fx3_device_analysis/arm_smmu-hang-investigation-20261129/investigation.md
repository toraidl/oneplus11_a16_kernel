# arm_smmu probe 挂起：静态调查

日期：2026-11-29  
范围：静态源码、DT 和既有 D1 对照记录分析。未执行设备操作；以下没有新增运行时验证。D1/D1s/D1-noarm 的结果是任务提供的既有实机事实，不是本次复测。

## 结论摘要

最早且最可疑的挂起点不是 TBU 子设备初始化，而是 `arm_smmu_device_cfg_probe()` 对 apps-SMMU `ID0` 的第一次寄存器读取（`arm_smmu.c:3944-3949, 3451-3453`）。在该调用前，父 apps-SMMU 的 power resources 是空集：DTS 没有它自己的 `clock-names` 或 `qcom,regulator-names`，驱动也不解析 `power-domains`；`arm_smmu_power_on()` 因而不会替它启时钟或电源（`arm-smmu-qcom-pm.c:129-164, 208-280`；DT `combined-v3e.dts:11469-11486`）。这与“无 SMMU 时成功、加载该模块即无日志停住”相符，但**时钟实际被 gate 及 MMIO 总线实际无响应仍是推断**，不能由静态代码证明。

`qcom,skip-init` 在这份驱动中未读取。即便补丁只跳过 reset，也仍会先读 ID0、ID1、ID2，调用 QCOM `sACR` cfg probe，并可能执行 handoff；所以它不规避最早风险。正常 TBU probe 仅读 DT、获取资源并 ioremap，不会访问 TBU 寄存器；相应 TBU GDSC 未启用不能解释首个父 SMMU ID0 访问挂住。

## 1. Probe 顺序与第一个可能无响应的 MMIO

针对该 `qcom,qsmmu-v500` 节点，probe 的顺序如下：

1. 检查 DMA-IOMMU readiness；分配 `arm_smmu_device`；读取 DT 匹配数据和 binding（`arm-smmu.c:3873-3890, 3781-3815`）。这部分不访问 SMMU MMIO。
2. 映射 `reg[0]` base，调用 `arm_smmu_impl_init()`。QSMMUv500 路径创建 archdata、读取 ACTLR 属性并 `of_platform_populate()` TBU 子设备（`arm-smmu.c:3892-3904`; `arm-smmu-qcom.c:2865-2914`）。父 TCU 在 `CONFIG_ARM_SMMU_TESTBUS` 下会被 ioremap，但仅映射不等于读写（`arm-smmu-qcom.c:2890-2900`）。子 TBU 初始化准备 power resources、映射其寄存器窗口并解析 SID/IOVA；正常 probe 没有 TBU MMIO 读写（`arm-smmu-qcom.c:1612-1663, 825-840, 1000-1055`）。
3. 统计 IRQ 并取 IRQ；初始化父 power resources；调用 `arm_smmu_power_on()`（`arm-smmu.c:3906-3947`）。父节点缺 clocks / `qcom,regulator-names` / `interconnects`，因此这次 power-on 没有已声明的 clock/regulator/ICC 项目可启用（DT `11469-11486`; PM `208-280, 283-304, 129-164`）。
4. 调用 `arm_smmu_device_cfg_probe()`。其最早寄存器访问是 `arm_smmu_gr0_read(... ID0)`（`arm-smmu.c:3948, 3435-3453`），宏最终使用 `readl_relaxed()`（`arm-smmu.h:676-681, 719-722`）。若父 SMMU 接口没有时钟/供电，此处是**全 probe 最早可能无响应的 MMIO**。随后读 ID1、ID2（`arm-smmu.c:3555-3557, 3595-3597`），并在 cfg probe 末端调用 QSMMUv500 的 `sACR` read/write/read（`arm-smmu.c:3631-3635`; `arm-smmu-qcom.c:2763-2778`）。
5. 解析 impl-def 属性、请求全局 IRQ；记录父资源地址、解析已支持的 driver options、做 handoff 检查（`arm-smmu.c:3952-3997`）。`qcom,skip-init` 不在支持选项表中（`arm-smmu.c:94-103`），handoff 有寄存器读取的条件路径（`arm-smmu.c:3290-3388`），取决于配置/DT。
6. 注册 IOMMU，再调用 `arm_smmu_device_reset()`，之后 SMR-mask 与中断自测；最后才启用 runtime PM（`arm-smmu.c:3999-4030`）。如果第一次 ID0 成功，reset 的首个寄存器访问是 sGFSR read/write（下节）。

因此完整顺序不是“先 reset 再识别芯片”：ID0/ID1/ID2 等硬件探测在 reset 前。`disable_bypass=0` 只影响 reset 最终设置的 bypass 配置，不能绕开 ID0 读取。

## 2. Reset 在清除 CLIENTPD 前的寄存器访问

`arm_smmu_device_reset()` (`arm-smmu.c:3150-3231`) 按顺序进行：

1. 读 `sGFSR` 并写回清故障状态（3155-3157）。这就是 **reset 路径**首个 MMIO。
2. 逐个 mapping group 写 SME：S2CR，若有 SMR 则也写 SMR（3174-3181；具体写入见 1833-1838）。
3. 遍历全部 context banks：写 bank 配置；对未分配 bank 写 SCTLR=0；随后写 CB_FSR 清 fault（3182-3186；bank 写函数见 1226-1237）。
4. 写 `TLBIALLH`、`TLBIALLNSNH`（3190-3191），再读 sCR0（3193）。
5. 在内存中改 sCR0：开 fault reporting、设置 VMIDPNE/PTM、清 CLIENTPD、按 `disable_bypass` 设 USFCFG、清 FB/BSU，并按硬件 feature 设置位（3195-3223）。
6. 若 impl 有 reset callback 则调用；全局 TLB sync 写 sync 寄存器并轮询状态，最后写 sCR0（含清 CLIENTPD 后的值）（3225-3230；sync 的有限轮询见 `arm-smmu.c:484-535`）。

若 SMMU 基址端口在初始 ID0 时就无响应，probe 会更早挂在第 4 节，不会进入 reset。若 ID 读取可返回、而时钟/总线在后续不可用，则 reset 首个 sGFSR 访问是最早 reset 阶段挂点；之后任一批 SMR/CB/TLBI/sCR0 访问也可能失败。TLB sync 软件轮询有上限，但单次 MMIO 读写是否能返回由总线硬件决定。

## 3. QSMMUv500 TBU 初始化与 GDSC

- `qsmmuv500_create()` 枚举子节点并等待 TBU driver probe（`arm-smmu-qcom.c:2905-2912`）。`qsmmuv500_tbu_probe()` 初始化资源、调用实现初始化、ioremap TBU、读 DT 属性并设置 drvdata（1612-1663）。`arm_tbu_impl_init()` 只配实现指针和读取 `qcom,micro-idle`；此 DT 的 10 个 apps TBU 未见该属性（825-840；DT 11489-11637）。正常启动路径无 TBU 寄存器访问。
- TBU 注册只配置 IRQ、链表和 debugfs 文件（`arm-smmu-qcom.c:2664-2729`）。`qtb500_impl_init()` 也只解析属性和映射 debug resource（1000-1055）。实际 testbus/capture/debug 读写在用户显式访问 debugfs 或运行时具体操作时才触发，不是当前 probe 的常规 TBU init。
- HF0/HF1/SF0/SF1 子节点有 `qcom,regulator-names="vdd"` + 对应 `vdd-supply`，指向四个 MMNOC TBU GDSC（DT 11517-11546, 11607-11635；phandle provider 定义 3237-3270）。power-resource parser 按 `qcom,regulator-names` 获取 regulator，`arm_smmu_power_on()` 才 regulator_enable、prepare/enable 子节点 clocks，并调用 resume 回调（PM `254-280, 107-127, 129-164`）。TBU probe 本身只初始化这套资源，并不调用 power_on（TBU `1626-1637`）。
- 因此，相关 GDSC 在 probe 时仍 disabled 是允许的；单凭这一点不能推导 probe 应挂。若后续某条路径确实对未供电 TBU 做 MMIO，则有风险，但本次常规初始化没有那种访问。更关键的是 apps-SMMU 父节点资源为空，父 `arm_smmu_power_on()` 不会启用这些子 TBU 电源。
- `def_domain_type` 在 IOMMU master/domain 建立场景使用：QSMMUv500 根据客户端 `qcom,iommu-dma` 选择 unmanaged/DMA/identity（`arm-smmu-qcom.c:2809-2832`）；它不是 `arm_smmu_device_probe()` 的初始化阶段，不能解释当前 insmod 即挂。

## 4. gcc-sm8250 的 SMMU/TCU gate 检查

在指定 `gcc-sm8250.c` 中，没有 apps-SMMU 或 TCU clock 名称/branch。该文件唯一命名为 TBU 的两个时钟是 `gcc_aggre_noc_pcie_tbu_clk`（1684-1694）与 `gcc_ddrss_pcie_sf_tbu_clk`（1916-1926），均为 **PCIe TBU** 时钟；clock branch 通过 `enable_reg` 的 BIT(0) 控制（1690-1693、1920-1925）。没有证据可称这两个时钟是 apps-SMMU/TCU clock。

同一 GCC 文件定义四个 MMNOC TBU GDSC，状态类型 `PWRSTS_OFF_ON` 且标记 `VOTABLE`（4061-4095），并登记到 GDSC 表（4302-4318）。这证明有独立 TBU power gates；它不证明 apps-SMMU/TCU 主寄存器时钟由此 GCC 文件 gate。对 apps-SMMU 父节点，DTS 的 `reg-names` 有 base 与 tcu-base，但没有 `clocks`、`clock-names`、`power-domains`、`qcom,regulator-names`（DT 11469-11486）。**结论：在被审的 GCC 文件与这份 DT 中找不到 apps-SMMU/TCU clock 的显式声明或 gate 控制；真实时钟是否在其他 controller/boot firmware 中被 gate，未知。**

## 5. 最小修复候选与下次可观察判据

| 候选 | 改动、风险、离线验证、重建要求 | 下一次实机运行的判据（预期/证伪） |
|---|---|---|
| **A. init 先 enable TBU GDSC / SMMU clock** | 若只启用 DT 中四个 TBU GDSC，改 init 脚本并重打 ramdisk/包，不需重建模块；可离线核对 phandle/名字、启用顺序及目标 GDSC。风险：多余常开电源、vote 泄漏；手动 enable 无法替代驱动 power_count；更重要的是父 SMMU 没有 `clock-names`/`qcom,regulator-names`，且 gcc-sm8250 没有 apps-SMMU clock，所以 TBU GDSC 操作不能保证解决首个 ID0 挂起。**原提案中的“enable SMMU clock”目前无可确认的 clock 名称，不能盲加。** | 若只启 TBU GDSC 后仍在 ID0 阶段无日志/无设备响应，支持“问题在 parent SMMU供电/时钟或更早”的判断；若 probe 开始输出硬件配置、最终 `apps-smmu` bound，则说明额外电源投票改变了访问结果，但仍需区分哪个 vote 起作用。不要只以 TBU GDSC state=enabled 判成功。 |
| **B. `qcom,skip-init` 跳过 reset** | 在 `arm_smmu_device_probe()` 识别该 DT 属性并跳过 `arm_smmu_device_reset()`，改内核并重建 arm_smmu 模块。风险：当前驱动仍会先读 ID0/1/2、运行 QCOM sACR cfg probe，之后还可能做 handoff、SMR 测试/IRQ 自测；故并不规避更早 MMIO。并且跳过必要的 bypass/fault/SMMU 状态重设可能与 bootloader 留下状态不一致，导致 DMA/隔离失效。离线可检查控制流与编译，但不证明能启动。 | 只有当 ID probe 的日志已完整、最后停在 reset 内时，此方案才预测能越过 reset；本次“无 5.15 日志”的事实不能确定卡在 reset，所以当前不应先选。若仍停在首个 ID0，跳过 reset 完全无效；若过 reset 后在 SMR/IRQ 自测卡住，也不算成功。 |
| **C. 从 ssusb 删除 `iommus`（方案 B）** | 对当前启用的 `ssusb@a600000` 删除 `iommus = <apps-smmu ...>`（DT 17166-17172）；如果 init 仍显式加载 arm_smmu，模块 probe 挂起不会改变，必须与不加载 provider 配合。改 DTB/包即可，不需模块重建。离线可验证此节点不再引用 phandle 0x47。风险：USB DMA 改为无 SMMU 翻译/隔离，DMA 范围与驱动兼容性需评估；不能删其他设备的 iommus。 | 若不加载 arm_smmu 且 DT 删除此 iommus 后，预期 `ssusb` 不再因缺失 IOMMU provider 而 defer，继续进入 DWC3/USB probe；要观察 USB controller bound、UDC/Gadget/host role 等后续证据。若仍 defer，查其他 provider/dependency；若仍显式加载 arm_smmu，则预期原挂起不变。 |
| **D. 最小安全回退：init 不加载 arm_smmu** | 恢复到任务提供的 D1-noarm 配置；只改 init/ramdisk，不需模块重建。离线可确认模块不在加载清单且保持 39 个包模块不变。风险/限制：IOMMU consumer（包括带 iommus 的 ssusb）继续 defer，不能视为 USB 功能修复；其价值是保住已知启动路径。 | 已有 D1-noarm 基线预期：系统正常推进，`capture_ok=1`；SMMU 未 bound；DWC3 因 provider 不在而 defer；GDSC 无 USB consumer vote。再次满足这些只验证回退路径，不验证 SMMU 修复。 |
| **E. 诊断版 probe breadcrumb（非修复）** | 在 ID0 前后、QCOM sACR 前后、reset sGFSR 前后、TLB sync 前后加 `dev_info`，有条件再细分 SME/CB 循环。需改/重建模块；可离线审查日志路径及编译。风险低但引入日志/时序变化，且如果单次 MMIO 本身挂住，后置标记不会出现。 | 日志最后一条明确定位在 ID0、sACR、sGFSR、具体 reset 区段或 sync；这样下一轮只改变对应电源/时钟或单项代码，避免把 probe 前/后阶段混为一谈。仍须以系统启动与 USB 的独立证据判断功能。

## 6. 推荐顺序

**当前先采用 D 作为启动安全基线，不再把“跳过 reset”当首修。**这是任务给出的唯一已成功对照，并且避免在无日志挂起下继续加载 SMMU。对真正恢复 SMMU 的修复，静态证据更支持先补齐 apps-SMMU 父设备正确的 clock/power dependency，而不是只开 TBU GDSC；但要先从匹配的硬件 DT/时钟 provider 找出准确时钟/电源名，再决定是 DT 声明还是驱动 PM 改动。当前指定 GCC/DT 证据不足以安全写出这些名字。若资源来源确认后仍不明，再用候选 E 确认停点。候选 B/C 都不能在目前证据下作为无风险最小修复。

## 7. 静态边界

- 已确认（任务提供）：D1 与 D1s 加载模块失败，D1-noarm 成功；失败未留下 5.15 reserve5 记录；DTS 与驱动属性支持情况如上。
- 本次静态确认：父 power resources 空声明；第一个确定 MMIO 在 ID0；正常 TBU probe 没有 TBU 寄存器读写；GCC 指定文件不含 apps-SMMU/TCU clock branch。
- 推断：parent SMMU/TCU 供电或时钟不足导致 ID0 MMIO 总线挂起，是目前最匹配证据的原因。
- 未知：实际挂起指令/地址、父时钟由哪个硬件块控制、MMIO 是否会总线级不返回、改变 power vote 后的实机行为。本次没有运行构建、设备或运行时验证。
