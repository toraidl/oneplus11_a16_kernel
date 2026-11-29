# msm-dwc3 consumer stage 离线设计（2026-11-29）

**性质：仅静态分析。** 未访问设备，未执行 adb/fastboot/su，未读写 `/dev`，未构建或修改内核；本文件不构成运行时验证。

## 0. 已接受输入与目标

已接受：r2 合并包离线审计通过；SCM provider、`qcom_dma_iommu`/`soc:dma_dev`、SSPHY 绑定曾分别在授权运行中成立；边界仍是无 `arm_smmu`、无 `msm-dwc3`、无 UDC。`usb30_prim_gdsc` 的唯一 DT 消费者是 `ssusb@a600000`，SSPHY 无独立 GDSC/`power-domains`，所以下一阶段只能由控制器 glue `msm-dwc3` 合法持有 GDSC 投票。

目标不是启 UDC/数据路径，而是设计一个可审计的 **consumer stage**：加载最小 provider 链，使 `msm-dwc3` probe/状态机获取并至少在一次可观测窗口内持有 `usb30_prim_gdsc`；以只读 sysfs/debugfs 证据闭环；失败时停止在可回滚边界。

---

## 1. dwc3-msm 对 USB3 GDSC 的引用

证据链：

1. 有效合并 DT 中 `qcom,gdsc@10f004`：`compatible="qcom,gdsc"`、`regulator-name="usb30_prim_gdsc"`、`qcom,retain-regs`、phandle `0x181`：`combined-v3e.dts:3221-3227`；源 DT 同样在 `kona.dtsi:1278-1283`。
2. `ssusb@a600000`：`compatible="qcom,dwc-usb3-msm"`，`USB3_GDSC-supply=<0x181>`：`combined-v3e.dts:17166-17180`；源 DT 为 `kona-usb.dtsi:6-24`。
3. `msm-dwc3` 驱动匹配字符串是 `qcom,dwc-usb3-msm`，平台驱动名 `msm-dwc3`：`dwc3-msm-core.c:7334-7349`。
4. 驱动私有结构保存 `struct regulator *dwc3_gdsc`：`dwc3-msm-core.c:511`。
5. regulator consumer 名为 **`USB3_GDSC`**；probe 中 `devm_regulator_get(mdwc->dev, "USB3_GDSC")`：`dwc3-msm-core.c:4532-4541`。DT property 与 consumer 名的关系由 regulator core 的 `<name>-supply` 规则解析：`common/drivers/regulator/core.c:462-477`。
6. GDSC provider 是 `gdsc-regulator.ko`，匹配 `qcom,gdsc` 并调用 `devm_regulator_register()`：`gdsc-regulator.c:1128-1145,1169-1180`。

---

## 2. regulator 时序、失败路径和 probe defer

### 2.1 获取/释放

- 获取发生在 `dwc3_msm_probe()` 早期：`ret = dwc3_msm_get_clk_gdsc(mdwc)`，失败直接跳 `err`：`dwc3-msm-core.c:5932-5937`。
- `devm_regulator_get(...,"USB3_GDSC")` 只有在返回 `-EPROBE_DEFER` 时原样返回并导致 glue probe defer；其他错误被转换成 `mdwc->dwc3_gdsc=NULL` 且 probe 继续：`dwc3-msm-core.c:4536-4541`。这是一个关键风险：**“非 defer 的 GDSC 获取失败”不会自动阻止 probe**。
- regulator core 的语义：DT 中有 supply 节点但 provider 尚未注册时返回 `-EPROBE_DEFER`：`common/drivers/regulator/core.c:1979-1993`；非 `-ENODEV` 错误直接上抛，`NORMAL_GET` 在无 DT 匹配且 full constraints 下可能给 dummy regulator：`core.c:2159-2188`。
- 没有显式 `regulator_put()`；`devm` 在 detach 时自动释放：`common/drivers/regulator/devres.c:17-20,43-55`。`msm-dwc3` remove 只显式关断 GDSC：`dwc3-msm-core.c:6262`，devm 释放发生在设备解绑资源回收阶段。

### 2.2 enable/disable 时序

`dwc3_msm_config_gdsc()` 是唯一控制点：`on=1` 调 `regulator_enable()` 并设置 `CLKFLAG_RETAIN_MEM`；`on=0` 清 retain flag 后 `regulator_disable()`：`dwc3-msm-core.c:3003-3032`。

时序：

1. probe 获取引用但**通常不立即 enable**。驱动明确注释 clocks/regulators 到第一次 runtime-PM resume 才打开，并初始化 `MDWC3_POWER_COLLAPSE|MDWC3_SS_PHY_SUSPEND`、`in_lpm=1`：`dwc3-msm-core.c:6079-6088`。
2. 例外：若 DT 有 `ahb2phy_base` 资源，probe 会短暂 `gdsc on -> cfg_ahb_clk on -> 写 AHB2PHY -> clk off -> gdsc off`：`dwc3-msm-core.c:6006-6034`。当前有效 DT `ssusb` 只有 `core_base` reg-names（`combined-v3e.dts:17166-17170`），所以该路径不应发生。
3. probe 末尾经 `dwc3_ext_event_notify()` 排队 OTG 状态机：`dwc3-msm-core.c:6173-6178`；状态机 `DRD_STATE_UNDEFINED` 先 `pm_runtime_enable()`、`pm_runtime_resume_and_get()`：`dwc3-msm-core.c:6926-6940`。
4. runtime resume 调 `dwc3_msm_resume()`：`dwc3-msm-core.c:7317-7324`；power-collapse 位存在时先 `dwc3_msm_config_gdsc(...,1)`，再 assert/deassert `core_reset`，然后开 `iface/noc/core/utmi/bus_aggr` clocks：`dwc3-msm-core.c:4116-4140`。实际时钟顺序和失败回卷在 `dwc3-msm-core.c:3806-3887`。
5. resume 成功后状态机才执行 `dwc3_msm_core_init()`：先 `usb_phy_init(hs_phy)`，高速以上再 `usb_phy_init(ss_phy)`，然后 `of_platform_populate()` 创建 `snps,dwc3` 子设备：`dwc3-msm-core.c:5552-5597`。
6. 若 ID float 且无 VBUS，状态机立即 `pm_runtime_put_sync()`，允许回到 suspend：`dwc3-msm-core.c:6952-6963`。suspend 先关 clocks，再 power collapse/GDSC off：`dwc3-msm-core.c:4023-4030`。**因此在“无外设/无 VBUS”的稳定状态下，GDSC 可能只是一个短暂窗口，而不是长期持有。**
7. 若有 peripheral VBUS，IDLE 分支再次 resume-and-get 并启动 peripheral：`dwc3-msm-core.c:6990-7008`；这会跨过 UDC 边界，不属于最小 consumer-only 目标。

### 2.3 失败路径

- `regulator_enable()` 失败：直接返回错误并打印 `unable to enable usb3 gdsc`：`dwc3-msm-core.c:3014-3019`；resume 跳到 error：`4116-4121`。
- GDSC on 后 clocks 开失败：关 clock 链并 `config_gdsc(...,0)`：`4134-4139`。
- power-collapse POR 检查失败：再次关 clocks 和 GDSC：`4177-4188`。
- suspend/remove 中 `config_gdsc(...,0)` 的返回值未上抛：suspend 调用点 `4027-4030`、remove `6262`。因此 gate 不能只看“无错误日志”，必须看 regulator 状态。
- GDSC provider enable 会清 `SW_COLLAPSE`、轮询 `PWR_ON`，失败报超时；成功后 `is_gdsc_enabled=true`：`gdsc-regulator.c:345-429`。disable 会置 `SW_COLLAPSE`、轮询 off、最后 `is_gdsc_enabled=false`：`gdsc-regulator.c:432-543`。

---

## 3. 当前 `ssusb@a600000` 为什么未 probe

### 3.1 直接原因

当前 r2 合并包明确 `dwc3_load=0`，init 边界检查要求 `msm_dwc3_registered=0-expected`：`combined init_kexecfull.c:1360-1364,1591`；`dwc3-msm.ko` 也不在 34 个必需模块清单中，清单只见 `gdsc-regulator`、两个 PHY 等：`build_combined.py:54-64`。所以当前未 probe 的直接原因是 **msm-dwc3 平台驱动未打包、未注册**，不是 `ssusb` DT 节点缺失。

### 3.2 provider 依赖矩阵（静态）

| 依赖 | DT/代码证据 | 当前 r2 静态状态 | 缺口/判断 |
|---|---|---|---|
| clock | `ssusb` clocks: `core_clk/iface_clk/bus_aggr_clk/utmi_clk/sleep_clk/xo`，`combined-v3e.dts:17181-17186`；`dwc3-msm` 强制获取 iface/core/sleep/utmi：`dwc3-msm-core.c:4543-4611` | `clk-rpmh/gdsc-regulator/clk-qcom/gcc-sm8250` 已在 r2 加载序列：`init_kexecfull.c:1457-1463`；r2 尚未实机 | provider 静态存在，但必须在 gate 中确认 GCC 绑定与 `clk_summary` |
| regulator/GDSC | `USB3_GDSC-supply`：`combined-v3e.dts:17179` | `gdsc-regulator.ko` 已打包/加载：`init_kexecfull.c:1460` | consumer `msm-dwc3` 缺失；provider 加载不等于 vote |
| power-domain | `ssusb`/`ssphy` 均无 `power-domains`；SSPHY `combined-v3e.dts:17260-17275` | 无 genpd consumer 契约 | 不是 probe 硬依赖；但“硅片电源岛归属未知”仍是风险 |
| IOMMU | 有效 DT 把 `iommus=<0x47 0x0 0x0>` 放在 **父节点 ssusb**：`combined-v3e.dts:17170-17172`；Stage-A 只证明 `soc:dma_dev`，未证明 apps SMMU：`iommu-stagea-r1-runtime-20261129-main-review.md` | `arm_smmu.ko` 未打包/未加载，边界预期 absent | 保留该 `iommus` 时，probe 可能在 DMA configure 阶段 defer；见 §4 |
| PHY | `usb-phy=<0x182 0x183>`：`combined-v3e.dts:17201`；glue 直接按 child `usb-phy` 取 HS/SS PHY：`dwc3-msm-core.c:5696-5710` | `phy-msm-snps-hs.ko`、`phy-msm-ssusb-qmp.ko` 已打包；Arm B 曾证明 SSPHY BOUND 但 inert | PHY provider 是 core-init 硬依赖；缺一会从 `dwc3_msm_parse_core_params` 返回错误 |
| extcon | 源驱动只在父节点有 `extcon` property 时注册 notifier：`dwc3-msm-core.c:6114-6143`；有效 DT `ssusb` 无 `extcon` 行（检索仅无命中） | `CONFIG_EXTCON=y` 内建：`exact-image.config:5407` | 当前 DT 下不是硬依赖；PDPHY/extcon 只影响后续线缆事件 |
| redriver | probe 开头尝试 `usb_get_redriver_by_phandle(...,"ssusb_redriver",0)`，错误会 abort：`dwc3-msm-core.c:5924-5930`；`dwc3-msm.ko` 直接依赖 `redriver`（离线 modinfo） | `redriver.ko` **不在 r2 34 模块清单** | 必须补入，否则 `finit_module` 因 unresolved/depends 失败 |
| interconnect | DT 源有 `interconnects`/votes：`kona-usb.dtsi:52-63`；驱动 parse：`dwc3-msm-core.c:5741-5778` | `icc-*` 已按序加载：`init_kexecfull.c:1509-1512` | 需要 gate 绑定；失败会影响 resume bus vote |
| IRQ/PDC | `interrupts-extended`/`pwr_event_irq`：`combined-v3e.dts:17176-17178`；`pwr_event_irq` mandatory：`dwc3-msm-core.c:5949-5977` | `qcom-pdc` 加载/绑定逻辑存在：`init_kexecfull.c:1487-1501` | 若 IRQ 资源 defer/fail，probe fail |

---

## 4. msm-dwc3 与 arm_smmu 的关系

### 4.1 probe 是否“必须有 IOMMU”

驱动源码没有显式 `if (!iommu) return`；fault-handler 注册只是 `iommu_get_domain_for_dev()` 成功则注册，否则只打印 `domain not available`：`dwc3-msm-core.c:6887-6900`。但这不是“可无 IOMMU probe”的充分结论：

- 有效 DT 的 `iommus` 在父 `ssusb` 上（`combined-v3e.dts:17170`）。平台总线在 probe 前做 `platform_dma_configure()` -> `of_dma_configure()`：`common/drivers/base/platform.c:1433-1445,1454-1462`。
- OF IOMMU 若找到 `iommus` 但尚未有 provider ops，会建立空 fwspec并返回 `driver_deferred_probe_check_state()`，通常即 `-EPROBE_DEFER`：`common/drivers/iommu/of_iommu.c:22-50,110-178`；defer 状态由 `common/drivers/base/dd.c:271-297` 决定。
- 因此，**保留当前有效 DT 时，apps SMMU provider 是 msm-dwc3 probe 的实际前置条件**。删除/屏蔽 `iommus` 是另一种设计，但那改变 DMA 隔离语义，不能隐含在 consumer stage 中。

此外，`snps,dwc3` child 有 `linux,sysdev_is_parent`：`combined-v3e.dts:17202`；DWC3 core 因此用父设备做 DMA：`core.c:1397-1402`，event buffer 用 `dma_alloc_coherent(dwc->sysdev,...)`：`core.c:416-417`。所以即使 probe 能绕过 IOMMU，未 translated DMA 也不能声称 USB DMA ready。

### 4.2 arm_smmu shutdown/CLIENTPD 对 kexec reader 的影响

`arm_smmu_device_shutdown()` 直接调用 `arm_smmu_device_remove()`：`arm-smmu.c:4085-4088`；remove 在 impl remove 后写 `ARM_SMMU_GR0_sCR0 = ARM_SMMU_sCR0_CLIENTPD`：“Turn the thing off”：`arm-smmu.c:4069-4075`。初始化时则清 `CLIENTPD` 才 enable client access：`arm-smmu.c:3193-3230`。

结论：一旦 arm_smmu 在外层 5.15 加载，kexec shutdown 会走 remove/shutdown 并把 SMMU client port 关掉。后级 reader 若不重新初始化同一 SMMU，不能假设外层 DMA translation 或 bypass 状态仍可用；这会影响任何依赖 apps SMMU 的 USB DMA。consumer stage 若只证明 GDSC/PHY init 而不做 USB DMA，可接受该边界，但报告必须禁止推断 reader DMA readiness。

---

## 5. 最小可验证只读 gate

所有 gate 均应只读；不得写 regulator enable/disable，不得 MMIO dump。

### 5.1 定位 regulator 实例

regulator core 将设备注册为 `/sys/class/regulator/regulator.N`，设备名格式由 `dev_set_name(&rdev->dev,"regulator.%lu")` 决定：`common/drivers/regulator/core.c:5576-5581`。属性语义：

- `name` 应为 `usb30_prim_gdsc`（provider `rdesc.name` 来自 DT `regulator-name`：`gdsc-regulator.c:755-758`）。
- `state` 输出 `enabled/disabled/unknown`：`common/drivers/regulator/core.c:720-742`。
- `num_users` 输出 `rdev->use_count`：`core.c:856-862`。
- consumer link 形如 `a600000.ssusb-USB3_GDSC`：supply link 由 `<consumer-kobj-name>-<supply>` 生成并创建在 regulator kobj 下：`core.c:1833-1868`。
- 注意：代码中 **没有独立的 `always_on` sysfs attribute**；只能用 DT/约束和 `num_users/state` 判定，不能虚构 `always_on` 文件。

建议 gate：

```sh
# 只读发现实例
for r in /sys/class/regulator/regulator.*; do
  [ "$(cat $r/name 2>/dev/null)" = "usb30_prim_gdsc" ] && echo "$r"
done

# 期望 PASS 条件（同一采样点）
# $R/name == usb30_prim_gdsc
# $R/state == enabled
# $R/num_users >= 1
# test -e $R/a600000.ssusb-USB3_GDSC
```

### 5.2 时序判定

- `num_users>=1 + state=enabled + consumer link present` 是“consumer 正持有 vote”的最小充分用户态证据。
- 仅 `state=enabled` 不充分：boot/always-on、其他内核路径或硬件初始状态可能造成 enabled；无 consumer link 时不能归为 msm-dwc3 vote。
- 若按当前无外设语义，GDSC 可能只在 core-init 窗口 enabled，随后 suspend 关掉。因此 gate 必须在内核日志出现 `msm-dwc3`/PHY 初始化活动后按短间隔采样，或者设计为捕获**瞬时窗口**；不得把一次瞬时 PASS 说成长期保持。
- 可辅证：`/sys/bus/platform/drivers/msm-dwc3/a600000.ssusb` 表示 glue 绑定；`/sys/kernel/debug/clk/clk_summary` 检查 `usb30_prim` 相关 clock enable counts（只读，但 debugfs 形态需实机枚举）；`/sys/kernel/debug/regulator/regulator_summary` 如存在也只读。

### 5.3 最小 PASS/FAIL

PASS（consumer-stage 狭义）：

1. `msm-dwc3` driver registered 且 `a600000.ssusb` symlink 存在；
2. regulator gate 同一采样周期满足 §5.1；
3. 日志无 `unable to enable usb3 gdsc`、`error getting clock or gdsc`、SMMU fault、oops/WARN；
4. 不声明 UDC ready、USB link、DMA translated 或 PHY link。

FAIL/停止：

- `num_users=0`、`state=disabled`、无 consumer symlink、probe defer 残留、PHY `-EPROBE_DEFER`/init error、任何 SMMU fault。

---

## 6. 模块、顺序、ABI/vermagic

### 6.1 内建/模块属性

- DWC3 core 是内建：`CONFIG_USB_DWC3=y`、`CONFIG_USB_DWC3_DUAL_ROLE=y`（`exact-image.config:4602-4605`），其驱动 `module_platform_driver(dwc3_driver)` 但随 core 内建：`core.c:2150-2166`。
- glue 是模块：vendor `CONFIG_USB_DWC3_MSM=m`（`out/kona-thinlto/msm-kernel/include/config/auto.conf:1900`）；对象构成为 `dwc3-msm-core.o debug_ipc.o`，ARM64 再加 `dwc3-msm-ops.o`：`drivers/usb/dwc3/Makefile:57-60`。
- `dwc3-msm` softdep：`pre: phy-generic phy-msm-snps-hs phy-msm-ssusb-qmp eud`：`dwc3-msm-core.c:7353-7355`；模块 init 先注册 kretprobe 再注册 platform driver：`7357-7362`。`dwc3-msm-ops.c` 证明这些 kretprobe 用于 gadget/trace 钩子，不是 GDSC 本身：`dwc3-msm-ops.c:255-294`。
- ABI 必须继续使用 frozen controlled tree：r2 审计 `module_layout CRC 0x0222dd63`、1631 imports 0 mismatch；目标 vermagic 形态是 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`（Stage-A R1 controlled `qcom_iommu_util.ko` 实测 modinfo）。**不能直接拿旧 dist `g8b939bbf6d30` 模块**。

### 6.2 建议加载顺序

在保持 r2 已验证顺序基础上插入：

1. 基础：`qcom_hwspinlock/smem/cmd-db/qcom_rpmh/clk-rpmh/gdsc-regulator/rpmh-regulator/clk-qcom/gcc-sm8250`（r2 顺序证据：`init_kexecfull.c:1455-1463`）。
2. SCM gate：`qcom-scm.ko` 及 postload gate 通过后才继续（r2 既有语义）。
3. IOMMU provider：`secure_buffer -> iommu-logger -> qcom_iommu_util`（r2/Stage-A 顺序）；若保留 `ssusb` 的 `iommus`，再加载 `arm_smmu.ko` 并确认 apps SMMU bound；否则不得加载 `msm-dwc3`。
4. interconnect、pinctrl、HS PHY、SMB5/PDPHY、SSPHY（沿用 r2：`init_kexecfull.c:1509-1569`）。
5. 新增 `redriver.ko`（dwc3-msm depends）；按需 `phy-generic.ko`、`eud.ko` 满足 softdep。`phy-msm-snps-hs` 与 `phy-msm-ssusb-qmp` 必须先 bound。
6. 最后 `dwc3-msm.ko`。不得在 `arm_smmu` 未 ready、GDSC provider 未注册、PHY 未 bound、clock provider 未 bound 时加载。

---

## 7. 风险清单与回滚

| 风险 | 静态依据/影响 | 回滚/缓解 |
|---|---|---|
| GDSC 与 PHY 电源岛归属未知 | audit 已接受 `ssphy@88e8000` 无 GDSC/power-domains；是否被 usb30_prim_gdsc 覆盖未知 | 不单独触碰 PHY MMIO；只有 msm-dwc3 vote + rails + clocks gate 后才允许 PHY init；失败即停止 |
| 时钟未开/时钟树缺 provider | glue 强制 iface/core/sleep/utmi；时钟错误导致 probe/resume fail | gate `clk_summary` 和 GCC binding；缺任一项不加载 dwc3-msm；已加载则以 `rmmod dwc3-msm` 或停止后续链回滚 |
| IOMMU 未就绪 | 当前 DT `iommus` 在父 ssusb；apps SMMU absent 会 defer/阻塞 probe | 保留边界：无 arm_smmu 不加载 dwc3-msm；若 arm_smmu gate fail，回滚到 r2 边界 |
| SMMU fault | fault handler只是 debug dump且返回 `-ENOSYS`：`dwc3-msm-core.c:5715-5738`，不会真正处理 fault | 任一 SMMU fault 即 STOP；不进入 DMA/UDC；保留 capture 后回 stock |
| arm_smmu shutdown CLIENTPD | shutdown/remove 写 CLIENTPD：`arm-smmu.c:4072-4075` | 不声称 reader DMA；reader 若需 DMA 必须自有 SMMU 初始化设计，另行审查 |
| GDSC 投票只短暂存在 | 无 cable/VBUS 时状态机 core-init 后可立即 runtime suspend：`dwc3-msm-core.c:6952-6963` | gate 必须同时采样 consumer link/use_count/state；若仅瞬时 PASS，结论写“瞬时发现”，不得写持续持有 |
| 非 defer regulator 获取失败被吞 | 非 `-EPROBE_DEFER` 变 NULL 且 probe 继续：`4536-4541` | 运行时 gate 不依赖 probe rc；必须看到 consumer link 才算 vote |
| redriver 缺模块 | probe 可能因 phandle 错误退出；且 `dwc3-msm.ko` depends `redriver` | 把 `redriver.ko` 加入 ABI 审计和包；缺失则 BUILD FAIL，不 boot |
| UDC 边界被意外越过 | peripheral VBUS 会启动 device：`6990-7008`；DWC3 gadget init在 peripheral/drd 模式下可能发生：`core.c:1296-1330` | consumer stage 明确定义验收不含 UDC；观察 `/sys/class/udc` 只读边界，若出现须作为 scope deviation 报告，不继续 gadget/FFS 数据路径 |
| kexec 时序/apid31 | 已知 pm8150b DCDC latch race 非致命但未修复 | 与 USB stage 分开记录；出现 WARN 不归因于 dwc3，除非有新增证据；保持 STOP 语义 |
| probe 触发 PHY MMIO | core-init 调 `usb_phy_init(ss_phy)`：`dwc3-msm-core.c:5561-5572` | 这正是 consumer stage 的受控边界；必须先有 GDSC vote/时钟证据；任何超时立即停止 |

回滚方案：首选“不加载新增模块”的构建级回滚；运行时若已加载 `dwc3-msm`，只执行其正常 remove/rmmod 路径（remove 会 runtime resume、关 clocks、`config_gdsc(...,0)`：`dwc3-msm-core.c:6195-6263`），不得手工写 GDSC/MMIO；若 arm_smmu 已加载，接受 shutdown CLIENTPD 作为已知状态，不尝试绕过。所有失败均保留 capture 并返回 stock；STOP_ALL_TESTS 语义不变。

---

## 8. 建议实施切片

1. **离线切片 D0（下一步）**：在 r2 基础上只做包级审计，加入 `redriver.ko`、按需 `phy-generic/eud`、候选 `arm_smmu.ko`/`dwc3-msm.ko`，重建 frozen ABI symvers/CRC/vermagic，审计 DT 是否保留父节点 `iommus`。禁止 boot。
2. **离线切片 D1**：用 host 静态符号依赖证明加载闭包；明确选择：(A) arm_smmu-first + msm-dwc3，或 (B) 改 DT 去 iommu 的 bypass 变体。推荐 A，因 B 改变隔离语义。
3. **运行候选（需另行授权）**：一次 boot，只测 §5 gate；不启 gadget function、不做 DMA 数据、不做 PHY MMIO 直读。若只捕获瞬时 GDSC vote，也只能报告瞬时。
