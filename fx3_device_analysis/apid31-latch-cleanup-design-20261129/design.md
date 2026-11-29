# apid31 / pm8150b DCDC latch cleanup 离线设计

日期：2026-11-29  
性质：**仅静态源码与既有离线证据分析**。本文未调用 adb/fastboot/su，未读写 `/dev`，未刷写或启动任何镜像，未做也不声称任何运行时验证。

## 0. 范围与一个重要纠偏

已接受背景是：apid=31 对应 SID2/pm8150b peripheral 0x11，跨 kexec 后偶发 `spurious spmi irq received for apid=31` 与 pmic_arb WARN；问题非致命，但阻碍“干净 PMIC handoff”声明。既有主评审也确认该 latch 在多组运行中例行存在，只是 WARN 是否撞上清理窗口具有时序性（`/home/bruce/kernel_build/fx3_device_analysis/spmi-apid31-spurious-audit-20261129-main-review.md:13-24`），并明确要求未来 clean handoff 先清除或 quiesce（同文件 `:28-31`）。合并包评审同样把 apid31 latch race 列为未处理风险（`/home/bruce/kernel_build/fx3_device_analysis/combined-package-offline-20261129-main-review.md:137-145`）。

**静态 DT 证据与“irq4=input-current-limiting、irq5=concurrent-mode-disable”的已接受表述不一致：**

-  vendor `pm8150b.dtsi` 的 DCDC tuple 顺序为 irq0/1/2/4/5/6，对应名称依次是 `otg-fail`、`otg-oc-disable-sw`、`otg-oc-hiccup`、`high-duty-cycle`、`input-current-limiting`、`concurrent-mode-disable`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/pm8150b.dtsi:124-141`）。
- 项目反编译 effective DTS 也显示同样顺序（`/home/bruce/kernel_build/fx3_device_analysis/iommu-provider-preparation-20261129/draft/iommu-provider-base.dts:4283-4287`）。

因此严格按这些 DT 文本：**irq4=high-duty-cycle，irq5=input-current-limiting，irq6=concurrent-mode-disable**。但观测到需要清理的是硬件 bit4/bit5，所以本设计把最小 mask 定义为 `BIT(4)|BIT(5)=0x30`，而不是按名称推导出 `BIT(5)|BIT(6)=0x60`。这是一种必须记录的语义风险；后续若确实要覆盖 `concurrent-mode-disable`，应把 mask 扩展为 `0x70` 或经运行时有效 DT再次确认后修正。由于本任务禁止设备操作，本文只做静态标注，不做运行时断言。

---

## 1. `spurious spmi irq` 的确切触发条件与代码路径

### 1.1 触发路径

父中断 `periph_irq` 进入 chained handler `pmic_arb_chained_irq()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/spmi/spmi-pmic-arb.c:558-625`）：

1. 对每个 32-bit APID block 读 `owner_acc_status`（`:579-581`）。
2. 对置位 bit 计算 `apid = id + i * 32`（`:585-588`）。
3. 若 `apid < pmic_arb->min_apid || apid > pmic_arb->max_apid`，执行：
   `WARN_ONCE(true, "spurious spmi irq received for apid=%d\n", apid)`（`:589-593`）。
4. 该分支随后 `continue`；**这里不写 PIC irq clear、不写外设 latch clear、不调用 `periph_interrupt()`**（`:589-594`）。

`min_apid/max_apid` 初始被设为反向空区间：`max_apid=0`、`min_apid=max_periphs-1`（同文件 `:1839-1842`）。之后只有在 DT IRQ translation 成功时才按遇到的 APID 更新边界（`:815-823`）。因此“spurious”不是对外设 interrupt bit 是否真实的判断，而是：**一个已经搅动 PMIC arbiter owner ACC status 的 APID，落在当前 Linux irqdomain translation 已建立过的 APID 边界之外**。

### 1.2 `cleanup_irq` 是另一条路径，不等于 WARN 分支

若 APID 在边界内且 arbiter access enable bit 置位，则进入 `periph_interrupt()`：读取 per-APID arbiter IRQ status（`:595-599`、`:544-545`），逐 bit 查 `irq_find_mapping()`（`:546-550`）。

- 有 Linux irq mapping：`generic_handle_irq()`（`:554`）。
- 无 mapping：调用 `cleanup_irq()`（`:550-552`）。

`cleanup_irq()` 打印：

`cleanup_irq apid=%d sid=0x%x per=0x%x irq=%d`

然后只写 arbiter/PIC 的 `irq_clear`（`:525-535`）。它**没有**写 QPNP 外设侧的 `LATCHED_CLR`。因此它能清一层 arbiter pending，却不能保证 pm8150b DCDC 外设内部 latch 不再重新向 arbiter 置位。这解释了为什么 `cleanup_irq apid=31 ... irq=4/5` 可在 handoff 后反复出现；该现象在评审中也被视为“pending latch routine + WARN timing race”（`/home/bruce/kernel_build/fx3_device_analysis/spmi-apid31-spurious-audit-20261129-main-review.md:13-24`）。

### 1.3 正常 ack/unmask 才是双层清理

PMIC arbiter irqchip 的正常 `irq_ack` 做两级动作：

1. 写 arbiter per-APID `irq_clear`（`spmi-pmic-arb.c:627-635`）；
2. 对外设 `QPNPINT_REG_LATCHED_CLR` 写同一 irq bit（`:636-638`）。

QPNP interrupt block  offset定义为：`RT_STS=0x10`、`LATCHED_CLR=0x14`、`EN_SET=0x15`、`EN_CLR=0x16`、`LATCHED_STS=0x18`（`:481-490`）。DCDC base 是 `0x1100`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/power/supply/qcom/smb5-reg.h:12-18`），所以目标寄存器为：

| 名称 | SPMI 地址 | bit4/5 mask |
|---|---:|---:|
| DCDC `INT_RT_STS` | `0x1110` | `0x30` |
| DCDC `INT_LATCHED_CLR` | `0x1114` | `0x30` |
| DCDC `INT_EN_SET` | `0x1115` | `0x30` |
| DCDC `INT_EN_CLR` | `0x1116` | `0x30` |
| DCDC `INT_LATCHED_STS` | `0x1118` | `0x30` |

`irq_domain_activate()` 在资源激活时也会先写 `EN_CLR` 再写 `LATCHED_CLR`（`spmi-pmic-arb.c:745-773`）；`irq_unmask()` 在发现外设 enable 尚未置位时，会连续写 `LATCHED_CLR` 与 `EN_SET`（`:648-670`）。这说明主线设计已经认识到“enable 前必须清 latch，否则会制造假中断”。

---

## 2. apid31 / DCDC 0x1100 / irq4,5 在 SMB5 中的注册与清除

### 2.1 DT 注册

DCDC 节点为 `qcom,dcdc@1100`，`reg=<0x1100>`，interrupt specifiers 使用 SID2、peripheral `0x11`、irq bit 0/1/2/4/5/6，触发类型均为 edge-both（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/qcom/proprietary/devicetree/qcom/pm8150b.dtsi:124-133`）。名称为 `:135-141`。

SMB5 驱动侧 enum 把 DCDC IRQ 排为 `OTG_FAIL_IRQ` 到 `SWITCHER_POWER_OK_IRQ`，其中 `INPUT_CURRENT_LIMITING_IRQ` 和 `CONCURRENT_MODE_DISABLE_IRQ` 相邻（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/power/supply/qcom/smb5-lib.h:160-168`）。

`smb5_irqs[]` 中：

- `high-duty-cycle` 使用 `smb5_high_duty_cycle_irq_handler`，且 wake=true（`qpnp-smb5.c:2422-2426`）；
- `input-current-limiting` 使用 `smb5_default_irq_handler`（`:2427-2430`）；
- `concurrent-mode-disable` **没有 handler**（`:2431-2433`）；
- `switcher-power-ok` 有专用 handler（`:2434-2437`）。

### 2.2 request/mapping 的细微差别

`smb5_request_interrupts()` 遍历所有 child node 的 `interrupt-names` 并调用 `smb5_request_interrupt()`（`qpnp-smb5.c:2699-2715`）。`smb5_request_interrupt()` 先用 `of_irq_get_byname()` 取 IRQ（`:2651-2662`），再查表；若该表项无 handler，则直接返回 0，不执行 `devm_request_threaded_irq()`，也不会把 Linux irq number 存入 `smb5_irqs[].irq`（`:2664-2695`）。

但 `of_irq_get_byname()` -> `of_irq_get()` 会调用 `irq_create_of_mapping()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/of/irq.c:399-413`、`:426-438`），所以“无 handler”的 `concurrent-mode-disable` 仍可能已有 irqdomain mapping；区别是它不会经历 request-time activation/startup。真正 request 时，`request_irq` 路径会激活并启动 IRQ（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/irq/manage.c:1738-1749`、`:1776-1779`），从而触发 arbiter `activate` 的 `EN_CLR+LATCHED_CLR`（`spmi-pmic-arb.c:769-772`）。

### 2.3 运行期抑制逻辑

SMB5 在请求完所有 IRQ 后立刻投票禁用 input-current-limiting 与 high-duty-cycle：`vote(... CHARGER_TYPE_VOTER, true, 0)`（`qpnp-smb5.c:2717-2718`）。相关 callback 对 `INPUT_CURRENT_LIMITING_IRQ` 调 `disable_irq_nosync()` 或 `enable_irq()`（`smb5-lib.c:1797-1816`）。PD/QC 等 charger-type 状态会切换该 vote，例如 PD active 时 false、非 PD 时 true（`smb5-lib.c:4751-4784`），QC2/3 检测超时时 false（`:5830-5836`），拔线/重置时 true（`:1289-1293`、`:6372-6376`）。

重要限制：pmic_arb irqchip 只实现 `irq_mask`、`irq_unmask` 等，未实现 `irq_disable`（`spmi-pmic-arb.c:776-785`）。generic IRQ 层在这种 chip 上使用 lazy disable：只标记软件 disabled，通常不立即访问硬件；注释明确说明这一点（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/irq/chip.c:367-389`）。只有后续中断进入 flow handler 且发现 disabled/no action 时，才 `mask_ack_irq()`（同文件 `:799-812`），间接执行 pmic_arb `irq_mask` + `irq_ack`。

---

## 3. 为什么 latch 跨 kexec 存活

### 3.1 kexec 会走 device_shutdown，但不等于 PMIC 复位

`reboot(LINUX_REBOOT_CMD_KEXEC)` 调 `kernel_kexec()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/reboot.c:385-388`）。普通非 preserve-context kexec 路径设置 `kexec_in_progress`、调用 `kernel_restart_prepare("kexec reboot")`，然后 `machine_shutdown()`、`machine_kexec()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/kexec_core.c:1170-1187`）。`kernel_restart_prepare()` 内部确实调用 `device_shutdown()`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/reboot.c:77-83`）。

因此 SMB5 的 `.shutdown` 会被调用；但 kexec 不是 PMIC POR/reset。只要外设 latch 或 arbiter pending 在最后的 shutdown 窗口残留，新内核开始时 PMIC 硬件状态仍可表现为已置位。

### 3.2 SMB5 shutdown 做了什么

`smb5_shutdown()` 当前做四组动作（`qpnp-smb5.c:3234-3253`）：

1. 调 `smb5_disable_interrupts()`，注释为 disable all interrupts（`:3239-3240`）；
2. 清 `MISC_SMB_EN_CMD_REG` 的 `EN_CP_CMD_BIT`（`:3242-3243`）；
3. Type-C 机器切到 UFP/sink-only（`:3245-3248`）；
4. force enable/rerun APSD 并退出 HVDCP 配置（`:3250-3252`）。

`smb5_disable_interrupts()` 本身只遍历 `smb5_irqs[i].irq > 0` 的项并调用 `disable_irq()`（`:2734-2741`）。

### 3.3 SMB5 shutdown 没做什么

静态源码中它**没有**：

- 写 DCDC `0x1116/INT_EN_CLR` 做外设级硬 mask；
- 写 DCDC `0x1114/INT_LATCHED_CLR` 清 bit4/bit5；
- 读回 DCDC `0x1118/INT_LATCHED_STS` 验证；
- 写 PMIC arbiter per-APID `irq_clear`；
- 对无 handler、因而 `smb5_irqs[].irq` 仍为 0 的 `concurrent-mode-disable` 做任何 shutdown 动作。

此外，即使对有 `.irq` 的项，`disable_irq()` 在上述 no-`irq_disable` irqchip 上是 lazy 的，不保证立刻写外设 `EN_CLR`（`kernel/irq/chip.c:367-389`）。而 shutdown 后半段改变 Type-C role、重跑 APSD/HVDCP，反而可能在最后的不可服务窗口诱发输入限流/高占空比相关边沿。该窗口之后没有可控的清 latch 步骤。

PMIC arbiter 平台驱动本身也只有 `.probe` 与 `.remove`，无 `.shutdown`（`spmi-pmic-arb.c:1915-1923`），所以它不会在 kexec shutdown 阶段主动 quiesce PIC/APID 状态。

---

## 4. cleanup 方案对比

### 方案 A：kexec 前在 init 中通过现有 debugfs/sysfs 触发

**现状可行性：低，当前内核配置下不可作为写方案。**

证据：

- `qcom-spmi-pmic` probe 会为 pm8150b regmap 注册 QTI regmap debugfs（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/mfd/qcom-spmi-pmic.c:137-156`）。
- QTI regmap debugfs 暴露 `address`、`count`、`data`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/drivers/base/regmap/qti-regmap-debugfs.c:507-514`）。
- 但写 `data` 只有在 `CONFIG_REGMAP_QTI_DEBUGFS_ALLOW_WRITE` 时存在；否则 `data` 是 0400 只读（同文件 `:414-454`）。当前构建配置为 `CONFIG_REGMAP_QTI_DEBUGFS=m` 且 `# CONFIG_REGMAP_QTI_DEBUGFS_ALLOW_WRITE is not set`（`/home/bruce/kernel_build/oneplus11_a16/kernel_platform/out/kona-thinlto/dist/.config:1863-1867`）。
- spmi-pmic-arb 自带 debugfs 只提供 `spmi_addr -> soc_addr_start/end` 的地址映射查询，不提供 SPMI 数据读写（`spmi-pmic-arb.c:1492-1588`）。
- SPMI debug bus 虽有全外设读写能力，且 binding 明确说它可绕过 ownership，但生产设备通常被 eFuse 禁用（`qcom,spmi-pmic-arb-debug.txt:7-10`）；当前 effective DT 中 `qcom,spmi-debug@6b0f000` 为 `status="disabled"`（`iommu-provider-base.dts:5362-5372`）。

若强行启用写 debugfs，概念命令是向 regmap `data` 写 `0x30`，在写前把 `address` 设为 `0x1114`。但这只能清外设 latch；不能清已经留在 arbiter PIC 的 pending。并且全局 raw regmap 写接口容易被误用。

| 维度 | 评价 |
|---|---|
| 可行性 | 当前镜像不可写；读 gate 可用，写 cleanup 不可行 |
| 是否改内核 | 至少需改 kernel config/模块；若用 SPMI debug bus 还需 DT 且可能被 fuse 阻断 |
| 风险 | 高误操作风险；只清一层；依赖 debugfs mounted 与确切设备名 |
| 离线验证 | 可静态验证 config/DT/debugfs ABI；不能离线证明硬件 latch |

### 方案 B：SMB5 shutdown/模块参数在 outgoing kernel 源端 quiesce

**推荐主方案。**

概念设计（不是补丁）：在 `smb5_shutdown()` 现有 Type-C/APSD/HVDCP 动作之后、函数返回前，做一次有边界的 DCDC IRQ quiesce：

1. 用 `mask=0x30` 写 `0x1116`（`DCDC INT_EN_CLR`），先阻止 bit4/5 再向 arbiter 传播；
2. 用同一 mask 写 `0x1114`（`DCDC INT_LATCHED_CLR`）；
3. 读 `0x1118`（`INT_LATCHED_STS`）并记录一行结构化日志，例如：
   `SMB5-DCDC-KEXEC-QUIESCE mask=0x30 latched_before=0xXX latched_after=0xXX rt=0xXX rc=0`；
4. 若 after 仍含 mask，可固定重清一次；最多一次，禁止无限重试。重复置位应视为真实硬件活动或竞态，而不是自动隐藏。

寄存器写可复用 SMB5 的 regmap helper：`smblib_write()` / `smblib_read()` 分别是 `regmap_write()` / `regmap_read()` 的薄封装（`smb5-lib.c:49-80`）。`CONFIG_QPNP_SMB5=m`（`out/kona-thinlto/dist/.config:3448`），因此实验期理论上只需重建/替换对应 vendor module 与 initramfs 模块集；不需要改核心镜像其余部分。

建议实验期引入模块参数而不是直接上游化：

- `dcdc_kexec_quiesce` bool，默认实验包内设 1，upstream 讨论可默认 0；
- `dcdc_kexec_quiesce_mask` hex，默认 `0x30`，仅用于解决 bit 语义纠偏；稳定后应固化为经 DT 确认的最小 mask。

| 维度 | 评价 |
|---|---|
| 可行性 | 高；owner driver 最了解 DCDC IRQ 语义 |
| 是否改内核 | 是，需改 SMB5 module；不动设备树也可以 |
| 风险 | 低-中；shutdown dead window 收不到 bit4/5 通知，但新内核 probe 会重新 activate/unmask；不能单独清除已滞留 arbiter PIC pending |
| 离线验证 | 可静态审查寄存器/mask/调用顺序、重建 module、审计符号与 initramfs；不能声称硬件效果 |
| 根本覆盖 | 只对“运行修改版 SMB5 的 outgoing kernel”有效；不能修复完全不受控的前级内核 |

### 方案 C1：PMIC arbiter 层把 `cleanup_irq()` 改成双层清

**推荐作为防御性补充，不作为唯一方案。**

`cleanup_irq()` 已经知道 apid、sid、per、irq bit（`spmi-pmic-arb.c:525-535`）。概念上可在写 arbiter `irq_clear` 后，再用 SPMI extended write 对 `(per << 8) + QPNPINT_REG_LATCHED_CLR` 写同一 bit，模仿 `irq_ack` 的第二级动作（`:627-638`）。

| 维度 | 评价 |
|---|---|
| 可行性 | 中-高；改动小，语义是“既然已经决定丢弃 unmapped IRQ，就连源头 latch 一起清” |
| 是否改内核 | 是，改 spmi-pmic-arb 模块/核心代码 |
| 风险 | 中；可能在 driver probe 前清掉真实但尚未注册的事件；不能阻止第一次 WARN，因为 WARN 分支不走 `cleanup_irq()` |
| 离线验证 | 静态可证明调用顺序；硬件效果仍需后续运行 gate |
| 价值 | 能消除反复 `cleanup_irq` 与 latch reassert，是很好的 backstop |

### 方案 C2：PMIC arbiter `.shutdown` 主动 sweep/屏蔽

概念：给 `spmi_pmic_arb_driver` 增加 `.shutdown`，扫描 owned APID 的 PIC status/access enable，或至少针对映射表中的 pm8150b DCDC APID 做 mask+clear。

| 维度 | 评价 |
|---|---|
| 可行性 | 中；arbiter 有能力清两层，但不知道各外设 IRQ 的业务语义 |
| 是否改内核 | 是，且是通用中断控制器行为变更 |
| 风险 | 高；可能广泛清除 power/thermal/charger/按键等真实 pending；shutdown 顺序也难以证明所有 child 已完成 |
| 离线验证 | 只能验证代码路径，不能离线证明“哪些事件可丢弃” |
| 结论 | 不建议作为第一步；最多做严格 DT/模块参数限定的定向实验 |

### 方案 C3：修正 WARN 边界的误报语义

概念：当 APID 在 translation 边界外但 v5 APID map 表明它是有效且归当前 EE 所有时，不直接 WARN；可转入 `periph_interrupt()` 让 unmapped bit 走清理，或至少 ratelimited debug。`min/max` 只是 translation 边界而不是硬件合法性证明（translation 更新逻辑见 `spmi-pmic-arb.c:815-823`）。

| 维度 | 评价 |
|---|---|
| 可行性 | 中；能消除“尚未 translation 的有效 APID”假 WARN |
| 是否改内核 | 是，通用 irqchip 语义变化 |
| 风险 | 中-高；可能掩盖真正 abnormal owner ACC bit；需要非常谨慎地区分 valid mapping 与越界垃圾 |
| 结论 | 可长期研究，不作为最小 cleanup 方案 |

---

## 5. 推荐方案

**推荐：B 为主，C1 为可选 backstop。**

- 第一阶段只落 B：在 SMB5 shutdown 尾部 quiesce DCDC bit4/5。它是在正确 owner 层、针对正确硬件块、对充电状态机侵入最小的方案。
- 若 gate 仍出现单个 `cleanup_irq apid=31` 或 arbiter pending 已先行滞留，再评估 C1。C1 不应替代 B，因为它本质上是事后清理，不能避免新内核入口第一次中断/WARN。
- 不建议采用 debugfs/sysfs 作为主方案：当前配置写不可用，即便可用也只能清外设层且误操作面大。
- 不建议 arbiter 全量 shutdown sweep：风险明显大于收益。

---

## 6. 最小验证 gate（未来运行时使用；本文未执行）

以下 gate 设计为“只读证明 + 日志否定证据”。除方案实现本身新增的一行日志外，不要求任何写操作。

### Gate 0：静态/离线前置

1. 确认目标 mask：观察对象是硬件 bit4/5，故 `mask=0x30`；若需求改成 semantic `input-current-limiting + concurrent-mode-disable`，必须先重新解析 effective DT，因为这可能意味着 `BIT(5)|BIT(6)`。
2. 确认模块包含 shutdown quiesce 日志字符串与参数；确认 `CONFIG_QPNP_SMB5=m` 的对应模块被替换而非只替换内核 Image。
3. 确认未启用有副作用的 SPMI debug bus；本方案不依赖它。

### Gate 1：outgoing kernel  cleanup 后只读外设 latch

QTI regmap debugfs 即使写关闭，读仍可用。pm8150b 的 regmap 目录名来自 SPMI device name：`spmi_device_add()` 使用 `%d-%02x`（`drivers/spmi/spmi.c:62-80`），pm8150b USID 是 2；在单控制器系统通常是 `0-02`，即预期路径形态为：

`/sys/kernel/debug/regmap/0-02/{address,count,data}`

但控制器编号是动态分配，实际脚本应按 `/sys/bus/spmi/devices/*-02` 或 regmap `name` 解析，不得硬编码死。

只读步骤（概念）：把 `address` 设为 `0x1118`，读取 `data`，期望该 byte 满足 `(value & 0x30) == 0`。再把 `address` 设为 `0x1110` 读 realtime status，用于区分“实时条件仍存在”与“陈旧 latch 未清”。该路径的读实现见 `qti-regmap-debugfs.c:386-412`，`address/count/data` 创建见 `:507-514`。

合格判据：

- `LATCHED_STS bit4/5 == 0`；
- 若 `RT_STS` 非零而 `LATCHED_STS` 为零，说明不是 stale latch，而是当前实时状态/新边沿，不能把它误判为 cleanup 失败。

### Gate 2：outgoing kernel 实现日志

若采用方案 B，必须看到恰好一类结构化行（示例）：

`SMB5-DCDC-KEXEC-QUIESCE mask=0x30 latched_before=0xXX latched_after=0xYY rt=0xZZ rc=0`

合格判据：`rc=0` 且 `(latched_after & 0x30)==0`。若没有该行，说明 cleanup 未运行；不能凭后续无 WARN 反推 cleanup 已运行。

### Gate 3：new/reader kernel 否定日志

在 SMB5 probe 完成前及完成后全量检查：

- 不得出现：`spurious spmi irq received for apid=31`；
- 不得出现伴随的 pmic_arb WARN backtrace；
- 不得出现重复 `cleanup_irq apid=31 sid=0x2 per=0x11 irq=4` 或 `irq=5`。

出现一次 `cleanup_irq` 已经说明预防层没有完全成功；若之后停止，只能说明 backstop 或 late activation 清掉了，不应宣称 clean handoff。

### Gate 4：可选 arbiter 寄存器判读（仅内核内实现，不建议用户态 `/dev/mem`）

已有日志证明该平台 arbiter 是 v5（例如 `PMIC arbiter version v5 (0x50010000)`，见 `fx3_device_analysis/spmi-apid31-spurious-audit-20261129/raw-evidence/ffs-pmic-irq-kexec-lines.txt:2`）。v5 的 per-APID arbiter 地址函数为：

- `acc_enable = wr_base + 0x100 + 0x10000*apid`（`spmi-pmic-arb.c:1257-1265`）
- `irq_status = wr_base + 0x104 + 0x10000*apid`（`:1281-1289`）
- `irq_clear  = wr_base + 0x108 + 0x10000*apid`（`:1305-1313`）

apid=31 时相对 `chnls/wr_base` 的偏移分别为 `0x1f0100/0x1f0104/0x1f0108`。DT 的 `chnls` physical base 是 `0x0c600000`（`sm8150.dtsi:3202-3209`；项目反编译值同样列出 `0xc600000`，见 `iommu-provider-base.dts:3517-3521`），所以静态推导物理地址为：

- `ACC_ENABLE`: `0x0c7f0100`
- `IRQ_STATUS`: `0x0c7f0104`
- `IRQ_CLEAR`:  `0x0c7f0108`

合格判据是 `IRQ_STATUS & 0x30 == 0`。该检查若要做，应在内核诊断路径中读并打结构化日志；本任务禁止 `/dev` 访问，本文没有也不会执行。

---

## 7. 风险清单

1. **bit/name 映射错误风险**：静态 DT 与既有口头结论不一致。按错误名称选 mask 可能清错 bit。当前最小设计必须围绕实际报警 bit4/5=`0x30`。
2. **误清真实中断**：input-current-limiting/high-duty-cycle 可能代表真实 charger 状态。风险被 shutdown 场景降低，因为 outgoing kernel 即将消失；但若用于非 shutdown 路径，则不可接受。
3. **影响充电状态机**：SMB5 用 input-current-limiting/high-duty-cycle 辅助弱充电/QC/PD 状态处理（`smb5-lib.c:4751-4784`、`:5830-5836`）。清理 latch 不改变模拟充电限流本身，但死区内丢失软件通知；新内核 probe 后必须通过 initial-status 重新同步。
4. **arbiter 单层残留**：SMB5 regmap 只能可靠清 pm8150b 外设层；若 arbiter PIC 已经 latch，则仍可能在 new kernel 触发一次。因此 gate 必须同时看外设 latch 与 new-kernel 否定日志，不能只看 `0x1118`。
5. **shutdown 尾部竞态**：最后一次 clear 到 `machine_kexec()` 之间仍可能产生新边沿。方案只能把窗口缩到最小，不能数学上证明为零。
6. **lazy disable 误判**：`smb5_disable_interrupts()` 的注释容易让人以为硬件已 mask；实际上 pmic_arb 无 `irq_disable` callback，generic lazy disable 可能不写硬件。设计不能依赖该函数完成 quiesce。
7. **concurrent-mode-disable 无 handler**：它没有 request-time activation，也没有 `.irq` 供 shutdown loop 使用；若后续确认它也在 stale bit 集合中，必须显式按 bit 处理，而不是依赖 `smb5_irqs[].irq`。
8. **跨前级内核边界**：若 latch 是由未修改的 stock/其他前级内核留下，修改当前 5.15 SMB5 shutdown 无法预防第一轮 handoff；该方案只对“执行过修改版 shutdown 的 outgoing kernel”有效。
9. **debugfs raw 写风险**：启用 regmap 写 debugfs 会暴露整个 PMIC regmap，容易误写充电、type-c、watchdog 等寄存器；不适合作为安全 handoff 主路径。
10. **arbiter 全量 sweep 风险**：无差别清理可能吞掉电源键、热告警、charger plug 等真实事件。除非有严格 allowlist 和审计，不应采用。

---

## 8. 结论

最小、低风险、语义正确的方向是：**在 outgoing kernel 的 SMB5 shutdown 尾部，对 pm8150b DCDC bit4/5 执行外设级 EN_CLR + LATCHED_CLR，并读回记录**。它直接针对 latch 源头，且不改变正常运行期 SMB5 状态机。PMIC arbiter `cleanup_irq()` 双层清可作为后续 backstop，但不能代替源端 shutdown quiesce。当前结论全部来自静态分析；是否真正消除 WARN 必须等待被批准的后续运行按第 6 节 gate 验证。
