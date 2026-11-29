# apps-SMMU 电源/时钟依赖静态审计

日期：2026-11-29。范围仅为指定 4.19 live FDT、5.15 effective DTS、stock 启动日志和本地 5.15 源码。没有设备操作，也没有运行时验证。`stock-live-dtc.dts` 是对 stock `stock-boot-fdt.dtb` 的 DTC 反编译；`candidate-v3e-dtc.dts` 是对 effective `combined-v3e.dts` 的 DTC 规范化反编译。对比范围是 apps-SMMU/TBU 子树、GCC provider、MMNOC TBU GDSC 和 RPMh RSC 子树；RPMh 比较把 5.15 新加的 `drv@2` 包装层归一化后再比较。

## 1. 4.19 日志中，apps-SMMU 探测前后的动作顺序

日志显示，apps-SMMU 探测之前先有若干 GDSC provider 相关日志（`proc-boot_dmesg-post.raw:1166-1191`），然后 AOP clock provider 注册（1192），GCC 供电链接并完成 clock 注册（1193-1197）；随后 GPU/NPU/video clock controllers 注册（1198-1209），RPMh interconnect 初始化（1228-1236）。接着 KGSL SMMU 输出 table-walk 与 stream-matching 配置（1237-1240），apps-SMMU 输出相同类配置并报 `87 register groups`（1241-1243），四个 MMNOC TBU 才分别出现 regulator consumer link（1244-1247）。

能从日志确认的是 provider/init 日志顺序。日志没有记录 apps-SMMU 父设备执行 `regulator_enable()` 或 `clk_enable()`；TBU 行的 `Linked as a consumer` 只说明 regulator consumer 建立，不等同于上电。因而 4.19 成功读出 ID 并完成 probe，不能据此说四个 TBU GDSC 在 SMMU 的 ID0 读取前被打开。DT 中父 apps-SMMU 没有显式 clock/regulator 属性，4.19 与 5.15 此处也一致（stock DTC：12111-12129；candidate DTS：11469-11487）。

## 2. 4.19 live DT 与 5.15 effective DT 的相关节点差异

对比结果如下；DTB 已先用仓库内构建的 DTC 反编译，避免把源 DTS 的格式差异当作属性差异。

| 节点范围 | 差异 |
|---|---|
| `/soc/apps-smmu@15000000` | 节点属性逐项相同：`reg`、`reg-names`、interrupts、ACTLR、`qcom,skip-init` 等相同；两份树都没有 `clocks`、`clock-names`、`power-domains`、`qcom,regulator-names`、`vdd-supply` 或 `interconnects`。见 stock DTC 12111-12129、candidate DTS 11469-11487。 |
| 10 个 apps TBU 子节点 | 两份树中 10 个节点、reg 区域和 SID range 相同。5.15 为全部 10 个 TBU 新增 `qcom,iova-width`：ANOC/PCIe 为 `0x24`，MMNOC/compute DSP/ADSP 为 `0x20`。四个 MMNOC TBU 的 `qcom,regulator-names="vdd"` 和 `vdd-supply` 对应关系保持不变。stock DTC 12131-12268、candidate DTS 11489-11636。 |
| PCIe TBU clock | `anoc_1_pcie_tbu` 的 `clock-names` 都是 `gcc_aggre_noc_pcie_tbu_clk`，但 GCC clock ID 从 stock `<... 0x03>` 改为 candidate `<... 0x04>`；`qcom,gcc-sm8250.h` 将此 ID 定义为 `GCC_AGGRE_NOC_PCIE_TBU_CLK=4`。它是 PCIe TBU clock，不能当作 apps-SMMU/TCU 主寄存器时钟。stock DTC 12226-12238、candidate DTS 11591-11605、binding header `qcom,gcc-sm8250.h:18`。 |
| `/soc/qcom,gcc@100000` | 寄存器范围、供电 phandle、clock/reset cells 和 phandle 相同；compatible 从 `qcom,gcc-kona` 变为 `qcom,gcc-sm8250`。5.15 节点新增 GCC 输入 `clocks` 与 `clock-names`（bi_tcxo、bi_tcxo_ao、sleep_clk、usb3 PHY pipe clock）。没有 apps-SMMU/TCU clock 名称。stock DTC 3712-3721、candidate DTC 3081-3092。 |
| 四个 MMNOC TBU GDSC | 四个 provider 节点地址、名称、`qcom,no-status-check-on-disable`、timeout 和 phandle 相同；没有新增 always-on 属性。stock DTC 3866-3900、candidate DTC 3237-3271。 |
| Apps RPMh RSC `/soc/rsc@18200000` | 地址、reg、interrupts、RSC compatible、TCS offset/config、driver ID 等共有根属性相同；5.15 新增 `qcom,drv-count=<3>`。旧 `qcom,rpmhclk` 子节点由 `drv@2/clock-controller` 替代（compatible 从 `qcom,kona-rpmh-clk` 到 `qcom,sm8250-rpmh-clk`）；新增 `drv@2/channel@0`、`drv@2/bcm_voter`；原 RSC 下 RPMh clock/regulator 子树收进 `drv@2`。归一 `drv@2` 路径后，已匹配 regulator 节点属性没有其他差异。stock DTC 6205-6230、candidate DTC 5549-5588。 |
| Display RPMh RSC `/soc/rsc@af20000` | 属性和子节点无差异。stock DTC 7148-7168、candidate DTC 6506-6526。 |

逐个 TBU 的 `qcom,iova-width` 新增值为：`anoc_1_tbu@15185000=0x24`、`anoc_2_tbu@15189000=0x24`、`mnoc_hf_0_tbu@1518d000=0x20`、`mnoc_hf_1_tbu@15191000=0x20`、`compute_dsp_1_tbu@15195000=0x20`、`compute_dsp_0_tbu@15199000=0x20`、`adsp_tbu@1519d000=0x20`、`anoc_1_pcie_tbu@151a1000=0x24`、`mnoc_sf_0_tbu@151a5000=0x20`、`mnoc_sf_1_tbu@151a9000=0x20`。candidate 的新 RPMh `drv@2/channel@0` 包含 `qcom,tcs-config=<0x02 0x02 0x00 0x03 0x01 0x03 0x03 0x00 0x04 0x00>`（candidate DTC 5570-5576）；stock 没有该 channel 子节点。其余 apps RSC 根配置保持相同，旧的 rpmh clock 与新增/迁移子树已在表中列出。

补充：5.15 GCC compatible/输入 clock 改变是 SoC clock-controller 描述差异；它本身没有给 apps-SMMU 声明 clock consumer。RPMh clock 节点迁移到 `drv@2` 是 RPMh DT binding 结构变化，不是 SMMU 父节点增加了依赖。

## 3. 5.15 GDSC 初始状态和 late-unused 时序

**GDSC probe 不会因为 bootloader 状态为 ON 就主动把它关掉。** `gdsc-regulator.c` probe 会清理 HW-control/SW-override 配置位，然后调用 `gdsc_init_is_enabled()` 读取并缓存当前状态，之后注册 regulator；默认 `toggle_logic=true`，只有 DT 写 `qcom,skip-logic-collapse` 才走另一分支。相关代码为 `gdsc-regulator.c:877-888, 1061-1119, 1133-1161`。对 GDSC clock/power-domain 实现，`gdsc.c:361-427` 检查初始 ON 状态；ON 时同步父 supply/votable vote 并以 active 状态初始化 genpd，没有通用的 probe-time power-off。SM8250 四个 MMNOC TBU 域在 GCC 表中为 `PWRSTS_OFF_ON | VOTABLE`（`gcc-sm8250.c:4061-4095`）。

**未使用 regulator 的清理是延迟执行。** regulator core 在 `late_initcall_sync` 把 full constraints 置位，并排程 30 秒后的 delayed work；work 先重试 supply 解析，再对“非 always-on、允许改状态、use_count 为 0、当前读为 enabled”的 regulator 调用 disable（`drivers/regulator/core.c:6139-6202, 6207-6234`）。这些四个 DT GDSC 没有 always-on 标志。`qcom,no-status-check-on-disable` 只影响 disable 时的状态轮询，不会阻止 disable（DT 行见上节；驱动读取该属性见 `gdsc-regulator.c:824-829`）。

因此，MMNOC TBU GDSC **可能**在 arm_smmu 模块 probe 前被 regulator late cleanup 关闭：条件是 late-init 延迟工作已运行且当时无 consumer vote。静态源码不能确定当前失败启动中模块加载相对这 30 秒 work 的先后，也不能证明 GDSC 实际当时为 OFF。GDSC regulator 的 `sync_state` 还可能撤销临时 proxy consumer（`drivers/regulator/proxy-consumer.c:359-394`），实际状态要在 D0 用只读接口记录。

另外，CCF 有独立 `late_initcall_sync(clk_disable_unused)`，会遍历未启用引用的 clock，必要时调用 gate disable；`clk_ignore_unused` 可跳过该 pass（`drivers/clk/clk.c:1369-1402, 1412-1451`）。GCC 的 `sync_state` 调用 `clk_sync_state()` 并撤销时钟电压 proxy vote（`drivers/clk/qcom/common.c:439-445`）。该时序说明 bootloader 留下的未引用 clock 不必然永久保持开启；它仍不能指出被关的就是 apps-SMMU 所需 clock。

## 4. GCC 是否重置或 gate apps-SMMU/TCU clock

`gcc_sm8250_probe()` 没有 GCC 全局 reset。代码映射 GCC 后针对 NPU/GPU 输入做两个特定寄存器修改，注册 RCG DFS，然后对注释列出的 11 个时钟置 always-enabled 位，再调用 `qcom_cc_really_probe()`（`gcc-sm8250.c:4417-4472`）。其中没有 apps-SMMU/TCU 分支名。文件里可见的两个 `*_tbu_clk` 是 PCIe TBU：`gcc_aggre_noc_pcie_tbu_clk`（1684-1694）和 `gcc_ddrss_pcie_sf_tbu_clk`（1916-1927）。

故不能说 GCC probe 重置 GCC 并特意 gate 掉 apps-SMMU/TCU；也不能仅凭文件内容排除通用 CCF unused-clock 清理影响某个未引用 gate。父 DT 与驱动都没有给出 apps-SMMU/TCU 的具体 clock 名/ID。可能来源只能列为待核实项：SoC 上游 always-on/reference clock、boot firmware 留下且未被 Linux 关闭的 gate、由别的 power-domain/GDSC 维持的总线/寄存器访问通路，或另一 clock controller 中未在指定 GCC 文件找到的分支。**本次材料不足以为任何一个来源定名。**

## 5. 父 `arm_smmu_power_on()` 的实际效果；TBU GDSC 是否随父节点启用

父 probe 在 `arm_smmu_device_probe()` 中确实先调用 `arm_smmu_power_on(smmu->pwr)`，再进入 cfg probe（`arm-smmu.c:3936-3949`）；cfg probe 的第一处配置寄存器读取为 ID0（`arm-smmu.c:3435-3453`）。但 power resources 从设备自己的 `clock-names`、`qcom,regulator-names`、`interconnects` 解析（PM `208-305, 310-335`）。在父 DT 这三类属性均缺失时，`arm_smmu_power_on()` 只锁 mutex；ICC helper、regulator/clock 循环都为空操作，resume callback 为空，最后把软件 `power_count` 设为 1（`arm-smmu-qcom-pm.c:91-105, 107-127, 129-175`）。这不是硬件电源或时钟 enable。

每个 TBU 在自己的 `qsmmuv500_tbu_probe()` 中独立解析该子节点的 power resources，并只做资源映射、SID/IOVA 属性解析（`arm-smmu-qcom.c:1612-1663`）；`of_platform_populate()`/子节点注册发生在父 SMMU impl init（2905-2914、2664-2729）。父 SMMU 的 `pwr` 不递归包含子节点 regulator，所以父 `power_on()` **不会**启用四个 TBU 的 `vdd` GDSC。TBU power vote 来自针对该 TBU 的独立 power path（例如 debug/testbus 操作 1196-1207、1240-1246、以及 outstanding transaction work 1579-1597），不是父节点空资源的替代品。正常 TBU probe 中没有先 power_on TBU 的调用。

## 6. D0 baseline 的只读采集路径

仅从 D0（不加载 `arm_smmu`）记录以下已由内核导出的 sysfs/debugfs。先确认 debugfs 已挂载；不要使用 `/dev/mem`、`devmem`、ioremap helper 或写入接口。

| 路径 | 读取字段 | 目标/预期 |
|---|---|---|
| `/sys/class/regulator/regulator.N/name` | regulator 名称 | 遍历各 `regulator.N`，找四个 `hlos1_vote_mmnoc_mmu_tbu_{hf0,hf1,sf0,sf1}_gdsc`。 |
| `/sys/class/regulator/regulator.N/state` | `enabled` / `disabled` / `unknown` | 四个 GDSC 当前逻辑状态；sysfs 的读取接口是 regulator core `state` 属性（`drivers/regulator/core.c:720-742`）。 |
| `/sys/class/regulator/regulator.N/num_users` | regulator framework `use_count` | 记录当前用户数；该值不等同于所有远端 GDSC votable master 的硬件 vote（`core.c:856-862`）。 |
| `/sys/kernel/debug/regulator/regulator_summary` | regulator 行的名称、use_count、open_count、opmode、电压/电流；consumer 行的 consumer 名和 enable_count | 一次采到四个 TBU GDSC 及其 consumer 列表（`core.c:5921-5965, 6109-6127`）。 |
| `/sys/kernel/debug/clk/clk_summary` | clock 名、enable_count、prepare_count、rate；缩进树表示 parent | 保存完整表；重点检索 `smmu`、`tcu`、`mmnoc`、`gcc_aggre_noc_pcie_tbu_clk`、`gcc_ddrss_pcie_sf_tbu_clk` 及其父级。由于所审 GCC 没有 apps-SMMU/TCU clock 名，不要只过滤已知字符串而丢掉未知父 clock。格式和 debugfs 路径见 `drivers/clk/clk.c:3141-3199,3548-3559`。 |

解释边界：四个 GDSC `state=disabled` 与 `num_users=0` 能证明 framework 视角下 vote/state，不证明 apps-SMMU 根端口缺时钟；四个 GDSC enabled 也不能证明父 apps-SMMU 的 ID0 可访问。CCF enable_count 为 0/1 可帮助识别 Linux clock vote，但不单独证明硬件总线响应。

## 7. 最小修复候选及其证据边界

| 候选 | 证据、风险、离线可验证性 |
|---|---|
| **先识别并给父 apps-SMMU 声明真实 clock，probe 期间由其 `clock-names` 持有** | 证据：5.15 PM 驱动按父节点 `clock-names` 取 clock 并在 ID probe 前 enable（PM `208-251, 129-164`；probe `arm-smmu.c:3936-3949`）；目前父 DT 完全没有此项。必须先由同平台可信 DT/时钟拓扑确认 clock provider + ID + 名称，再补 `clocks`/`clock-names`。风险：错误 ID/错误电源顺序会引入新的探测失败或其他设备时钟异常。离线可验证 DTS phandle、clock ID 对应 binding/header、provider 可解析，以及生成 DT 中父节点有属性；不能离线证明电气上是正确根时钟。当前材料不能给出安全的具体 clock 名。 |
| **仅作诊断：在 insmod 前暂时持有四个 MMNOC TBU GDSC vote** | 候选对象精确为 `hlos1_vote_mmnoc_mmu_tbu_hf0/hf1/sf0/sf1_gdsc`（DT 与 GCC 源见第 2、3 节）。可帮助区分“这些 TBU 电源被 late cleanup 关闭”是否改变结果；但由于父 ID0 在 TBU runtime power path 之前读取，而且父 `power_on()` 不启子节点，这不是针对当前首个 MMIO 的有力根修复。风险是额外常开电源/功耗及 vote 生命周期管理。离线可核对 phandle/名称和先后顺序，无法验证是否影响 probe。不得把“已持有 TBU GDSC”当作 SMMU 根 clock 已供电的证据。 |
| **仅作诊断：暂时保留未使用 GCC clock（如 `clk_ignore_unused`）** | 源码证明存在通用 late unused-clock pass，但没有定位到 apps-SMMU clock（`drivers/clk/clk.c:1412-1451`）。它是全局开关，会让其他本应关闭的 clock 留开，风险为功耗增加/状态差异；只适合受控诊断，不是最终定点修复。可离线确认 cmdline 生效条件和 CCF 逻辑，不能离线判断是否存在 SMMU 相关被关 gate。 |
| **补父 GDSC/供电属性，仅在实际父 power gate 被确认后** | `arm_smmu_init_regulators()` 支持父节点 `qcom,regulator-names`（PM `254-280`），但是当前 DT 与四个 MMNOC TBU GDSC 之间没有证据表明它们就是父 SMMU 根供电。风险同样是错接 GDSC、把无关 TBU 域当 root power。离线可以核对供电 phandle及 PM parser；当前无法命名正确父 GDSC。 |

不建议把“开四个 TBU GDSC”或直接沿用 PCIe TBU clock 当成首修；这两者在结构上都没有建立父 SMMU 的依赖。保留 `iommus` 且不绕过 reset 的定点修复路径，是先通过 D0 导出的只读 regulator/clock state 与匹配硬件 DTS 找出真正父端依赖，再把该资源建模到父 apps-SMMU。`qcom,skip-init` 不参与当前驱动资源解析，也不跳过 ID0，这一点已有第一轮报告确认（`arm_smmu-hang-investigation-20261129/investigation.md:8-10, 18-23`）。

## 结论和静态边界

最强的源码事实是：5.15 父 apps-SMMU 的 power resource 集合为空；probe 仍调用空操作式 `power_on()`，随后立刻读取 ID0。4.19 日志证明相同父 DT 配置下曾成功完成 87 组 stream matching，但日志没有证明依赖由哪个 clock/GDSC 提供。MMNOC TBU GDSC 有自己的 regulator vote，late cleanup 可能在无人使用时关闭它们，但它们不随父 power_on 启用，且正常 TBU probe 尚未访问 TBU MMIO。当前最可能解释是 5.15 父 SMMU/TCU 的访问所需时钟或供电未被声明/持有；**具体被 gate 的 clock、电源域和实际 ID0 总线响应仍未知**。这是一项静态根因假设，不是运行时验证结论。
