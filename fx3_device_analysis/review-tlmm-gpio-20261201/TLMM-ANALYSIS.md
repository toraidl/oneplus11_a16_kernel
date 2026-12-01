# Find X3 5.15 TLMM GPIO 初始化与 PS_HOLD 复位离线审查

**结论**：r11 最后留下 GPIO7 的读前记录，最后确认读完的是 GPIO6。r12 最后留下 `gpio_init_enter`。两份镜像的 logger 在最后一次 header 更新时已从日志流接收比落盘多 700 余条记录，因此两处都只能作为运行进度下界。E2c 使用相同的内核、DTB 和 TLMM 模块，实测完成 173 次 GPIO 方向读取及 Kona probe。下一轮建议以 r12 为基线，只修正 logger 有积压进展时仍休眠的策略，优先取得最终 probe、UFS 和 stock first-stage 的相对顺序。

## 1. 最后持久化的位置

从 r10–r13 的 64 MiB pre/post 原件复核，四轮 pre 尾区均全零，四个 `tail-post.bin` 均与各自 post 原件的 `[62,64) MiB` 逐字节相同。这里使用 E4f 独立的 `FX3E4LG1` 尾区格式。以下 `seq` 是内核 `/dev/kmsg` 序号，和 logger 自己的记录序号分属两套计数。

| 运行 | 最后一条持久化记录与已确认进度 | logger 已接收 / 已提交 |
| --- | --- | --- |
| r10 `9cfb095c` | T1，`seq=650`，`0.991395 s`，`gpio_init_enter`。TLMM `trace=0`。T123 已记录 SMMU `reset_exit`、`smr_mask_test_after`、`interrupt_selftest_after`。 | 1029 / 653，差 376 |
| r11 `93a92fc8` | T1，`seq=647`，`0.998972 s`，`get_direction_before gpio=7 name=gpio7 tile=0 ctl=0x907000 phys=0xf907000 oe_bit=9`。GPIO0–6 有配对返回，GPIO6 为 `seq=646`、`0.998963 s`，`ctl_value=0x00000001 actual=in returned=in force_input=0`。 | 1376 / 650，差 726 |
| r12 `bca21087` | T1，`seq=650`，`0.996812 s`，`gpio_init_enter ngpio=181 ngroups=184 static_reserved=0 qcom_reserved_cells=-22 gpio_reserved_range_cells=4 gpio_ranges=0 gpios_prop_count=-22 skip_direction=-1 real_range=0..1000000`。TLMM `trace=1`。T123 已记录相同 SMMU 三个里程碑。 | 1359 / 653，差 706 |
| r13 `9be18d14` | 全零的 2 MiB，无 header、无记录。CPIO 内两份 TLMM ELF 均保留，删除的是 `modules.load` 和 `modules.dep` 中相应条目。 | 无持久化证据 |

r10–r12 各有 37 个有效数据块和有效 header，未发现同启动未提交块、外来块或已提交记录中的 seq gap。源码 `make_header()` 把 `mem_next_seq - 1` 写进 `total_seq`，表示写 header 时 logger 已编号的最高记录，包含控制事件。上述差值证明有实质性持久化积压，无法恢复其内容或判断哪个线程生成了它们。四轮 stock 回读的 bootloader 段均报告 `PM: HARD RESET by PS_HOLD`，只能确认复位方式，触发者仍未知。

证据：[r10 ORDER-FIX](../e4f-r10-ufs-first-20261201/ORDER-FIX.md)、[r10 末段](../e4f-r10-ufs-first-20261201/run-20261201T030421Z/tail-parse/reserve5-log.txt#L911)、[r11 末段](../e4f-r11-pinctrl-options-20261201/run-20261201T030641Z/tail-parse/reserve5-log.txt#L921)、[r11 parser](../e4f-r11-pinctrl-options-20261201/run-20261201T030641Z/tail-parse/reserve5-parse-report.json)、[r12 末段](../e4f-r12-full-order-20261201/run-20261201T032044Z/tail-parse/reserve5-log.txt#L911)、[r12 parser](../e4f-r12-full-order-20261201/run-20261201T032044Z/tail-parse/reserve5-parse-report.json)、[r13 RESULT](../e4f-r13-no-pinctrl-20261201/run-20261201T032404Z/RESULT.md)、[r12 stock 回读](../e4f-r12-full-order-20261201/run-20261201T032044Z/raw/boot_dmesg-post.raw#L51)、[logger header 源码](../phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c#L692)。

## 2. 从两个标记继续走的代码

1. **进入 `msm_gpio_init()` 前。** 已完成 TLMM resource 映射、`pm_reset_setup_return`、平台父 IRQ 查询（r12 为 298）、`pinctrl_register_return ok=1`。`runtime_gpio_hogs_complete count=0` 来自 probe 前段的 DT 诊断。PM reset setup 只在 SoC 功能表含 `ps_hold` 时注册回调。已对齐的 Kona 表没有该名称。通用回调里的 `writel(0, regs[0] + 0x820)` 属于 restart/poweroff 调用路径，晚于 setup，不能由 setup 标记推定已执行。
2. **r12 `gpio_init_enter` 之后。** 先配置 gpiochip/irqchip，按 `wakeup-parent` 找 `DOMAIN_BUS_WAKEUP`，缺失会返回 `-EPROBE_DEFER`。随后配置 irqchip 父回调与分配父 IRQ 数组，记录 `gpiochip_add_enter` 并调用 `gpiochip_add_data()`。r11 实际进入方向扫描，说明该次调用已越过 wakeup domain 查找。r11 入口的 `has_valid_mask=0` 在 core 调用之前打印，不能据此判断最终 mask。
3. **`gpiochip_add_data_with_key()` 内。** 5.15 core 参考实现分配 valid mask，`of_gpiochip_add()` 清除 DT 保留位、处理 DT `gpio-ranges` 并扫描 OF hog，再初始化驱动侧 mask，随后对 valid offset 调用 `get_direction()` 并缓存 `FLAG_IS_OUT`。r12 的 `gpio-ranges` 缺席、OF hog 为零。r11 GPIO7 读前标记之后就是参数判断及原有 `msm_readl_ctl()`，按 OE bit 9 解码、打印读后记录、返回，再扫描后续有效线。掉在这条日志之后也可能只是 logger 截止。
4. **扫描后。** core 继续通用 pin range、ACPI/machine hog、IRQ valid mask、irqchip/domain 注册和 gpiochip 发布。返回到 MSM 后，因 DT 无 `gpio-ranges`，驱动才执行 `manual_pin_range_enter/return`（0→0、181 线），接着记录 `gpio_init_return`。外层还处理额外直连 IRQ、syscore/PM notifier，再返回 `probe_return` 和 `kona_probe_return`。早期的 DT range 阶段和扫描后的手动 range 阶段是不同调用。

证据：[MSM probe](../tlmm-reserved-ranges-20261129/source/module-source-v30h/drivers/pinctrl/qcom/pinctrl-msm.c#L2215)、[MSM IRQ 与 gpiochip](../tlmm-reserved-ranges-20261129/source/module-source-v30h/drivers/pinctrl/qcom/pinctrl-msm.c#L1717)、[PS_HOLD 回调](../tlmm-reserved-ranges-20261129/source/module-source-v30h/drivers/pinctrl/qcom/pinctrl-msm.c#L1875)、[Kona 功能表](../tlmm-reserved-ranges-20261129/source/module-source-v30h/drivers/pinctrl/qcom/pinctrl-kona.c)、[gpiolib 注册顺序](../tlmm-reserved-ranges-20261129/source/input/gpiolib.c#L743)、[OF mask](../tlmm-reserved-ranges-20261129/source/input/gpiolib-of.c#L954)、[OF range 与 hog](../tlmm-reserved-ranges-20261129/source/input/gpiolib-of.c#L1062)。历史 core 反汇编对应旧 kernel Image `0ff4cfba…`。当前 `5e97d120…` 对标准 mask 的行为由同 Image 的 E2c 实际回调集合独立验证。[历史 core 绑定](../tlmm-reserved-ranges-20261129/main-core-binding/MAIN_REVIEW.md)。

## 3. 参数与 E2c 对照

从 boot v2 内嵌 CPIO 读回 E2c、E4、r10–r13，三份模块跨镜像字节相同：`pinctrl-msm.ko a0b157d5ca1a…`、`pinctrl-kona.ko a81e5720654e…`、`arm_smmu.ko 926183900bf8…`。两份 pinctrl 模块也与 v30h 源码快照旁的 ELF 逐一匹配。各镜像 kernel 相同 `5e97d120678e…`。从 E2c、r10–r13 的 boot v2 直接读回的基底 DTB 同为 `76686b73d53d…`，E2c 与 stock 系列的 cmdline 和 init 有差异。E4 原包未携带 `modules.options`，Kona 硬依赖 MSM/SCM、MSM 硬依赖 SCM，MSM 另有 `pre: qcom-pdc`。E4 将 qnoc/Kona 放在 UFS 模块链之前。r10–r12 都是 UFS 25–33、qnoc-kona 39、MSM/Kona 40–41。r11 相对 r10 的 CPIO payload 只改 options，r12 相对 r11 只改 load 列表，把 SCM 从首项移到第 18 项。实际 provider probe 可晚于模块插入，stock loader 的依赖递归也会改变插入时点。

这八个参数均为加载期、只读 sysfs 权限 `0444`，仅在 `gpiochip_add_data()` 期间的诊断窗口生效：

| 参数 | E2c / r11 / r12 | 实现与影响 |
| --- | --- | --- |
| `fx3_diag_skip_direction` | `-1` | `-2` 跳过所有进入回调的 GPIO，非负值跳过同号 offset。`-1` 不命中。跳过时直接返回 input，省略 CTL 读取。 |
| `fx3_diag_real_direction_first`、`fx3_diag_real_direction_last` | `0`、`1000000` | 闭区间以外走同一跳过分支。当前覆盖 GPIO0–180 的全部有效 offset。 |
| `fx3_diag_skip_range_first`、`fx3_diag_skip_range_last` | `0`、`-1` | 闭区间内走同一跳过分支，当前为空。 |
| `fx3_diag_force_input_first`、`fx3_diag_force_input_last` | `0`、`-1` | 仍读取 CTL；闭区间内将回调的返回值改成 input，影响 gpiolib 缓存。`force_input` 路径本身不写 OE，当前区间为空。已跳过的 GPIO 先返回，不进入这里。 |
| `fx3_diag_trace_direction` | `1` | 每次记录 before 和 after，跳读时记录 before 和 skipped。除此之外不改变 GPIO 读取与返回语义，printk 仍会影响时序和日志量。默认是 `0`，其余七项都等于源码默认值。 |

已从 **E2c 原始 FFS** 计数，173 条 before 与 173 条 after 逐一匹配，范围为 **0–27、32–39、44–180**，零 skipped、零 force-input。GPIO7 为 input，GPIO8 读取 `0x000003c3` 并返回 output，GPIO180 `ufs_reset` 也完成读取。屏蔽的 28–31、40–43 来自标准 DT `<28 4 40 4>`。r10/r11/r12 的运行时 DT 都打印同样的字节，r11/r12 缺少最终 mask 与回调集合的持久化读回。E2c 随后确实有 `gpiochip_add_return rc=0 has_valid_mask=1`、手工 range 返回 0、Kona 返回 0、UFS/SCSI 枚举及 7/7 只读分区头通过。早期 v30 前缀对照把 GPIO28 提升为曾经的可疑边界，但单点对照两臂均无有效抓取，不能推定 GPIO28 有特权限制。

**E2c 通过的条件与 stock 复位的原因仍需拆开看。** E2c 直接逐项 `finit_module`，PDC 子进程后约等 6 s，UFS 前置探测等待上限 3 s（实测超时但继续），qnoc 后轮询 5 个 ICC 路径和 apps-SMMU driver link，再插入 pinctrl。Pinctrl 之后仍有 RTC/ADC、HS-PHY、SMB5、PD/SS-PHY 等等待或门槛。E2c 还尝试将 `panic_on_oops` 写为 0；r12 wrapper 与 stock init 路径的运行值无证据。E2c 实际也有 T1/T123 重叠：Kona `probe_enter` 为 18.916847 s，SMMU `interrupt_selftest_after` 为 18.916849 s，SMMU `probe_success_exit` 为 18.917795 s，Kona `probe_return` 为 18.919564 s。故一次重叠和 driver link 出现本身都不足以定因。r12 复现静态列表和参数，仍有上述运行时差异，且接着进入 stock first-stage 的模块、分区与挂载流程。

**r13 的含义。** UFS 硬依赖表没有直接依赖 TLMM 的 ELF 符号，DT 的 `ufshc@1d84000` 则通过 `pinctrl-0/1` 引用 TLMM 的 `ufs_reset` assert/deassert 状态。driver core 还在消费者 probe 前处理 pinctrl 映射，引用缺少的 provider 可触发 defer。因而 r13 无盘尾与失去 UFS/TLMM supplier 路径一致。r10–r12 则至少已经打开并写入 `sdf17`，进一步降低「同步卡死在最后一条 TLMM 标记」的可信度。对失败启动仍缺少 UFS 绑定与 TLMM 最终返回的同次证据，无法仅凭该依赖推定扫描已完整结束。

证据：[参数源码](../tlmm-reserved-ranges-20261129/source/module-source-v30h/drivers/pinctrl/qcom/pinctrl-msm.c#L100)、[回调实现](../tlmm-reserved-ranges-20261129/source/module-source-v30h/drivers/pinctrl/qcom/pinctrl-msm.c#L738)、[E4 load](../phase2-ufs-e4-20261130/candidate/modules.load)、[E4 dep](../phase2-ufs-e4-20261130/candidate/modules.dep)、[E4 softdep](../phase2-ufs-e4-20261130/candidate/modules.softdep)、[r12 options](../e4f-r12-full-order-20261201/candidate/modules.options)、[r12 构建审计](../e4f-r12-full-order-20261201/R12.md)、[E2c init](../phase2-ufs-e2c-20261130/candidate/init_kexecfull.c#L3239)、[E2c FFS 原件](../exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-capture.bin)、[E2c 结果](../phase2-ufs-e2c-20261130/UFS-E2-PASS.md)、[历史 GPIO28 对照](../tlmm-causal-audit-20261129/report.md)、[UFS DT](../smmu-rootcause-audit-20261130/dtb-v3e.dtc.dts#L5482)、[UFS reset states](../smmu-rootcause-audit-20261130/dtb-v3e.dtc.dts#L12133)、[driver core pinctrl](../arm_smmu-breadcrumb-20261129/kernel/drivers/base/pinctrl.c#L21)、[stock first-stage 流程](../track-a-firststage-20261130/report.md#L254)。

## 4. 复位假设排序

以下判别证据均指离线回读已有记录，或未来经授权启动时被动采集原有路径，不需要额外触发 GPIO/MMIO 操作。

| 优先级 | 假设与现有约束 | 区分它的一条只读观察 |
| --- | --- | --- |
| 1 | **TLMM 已完成，随后 stock 模块/first-stage 或其他消费者触发。** 已落盘的 37 块与数百条积压使这一方向优先；E2c 不运行 stock first-stage。 | 同一次失败启动内抓到 `kona_probe_return rc=0` 后紧接的首条 fatal/oops 或 reboot 请求，带调用者与内核时间戳。 |
| 2 | **SMMU/qnoc/UFS 的并发或下游 attach。** r11 的 T123 `irq_request_before`（0.998951 s）夹在 GPIO5 读前与读后之间。r10/r12 的 reset、SMR、selftest 都已返回；其后仍可能走 runtime PM、`arm_smmu_bus_init()` 与设备 attach。E2c 的良性重叠排除了“只要重叠就会复位”。 | 同次失败启动的最后一条带 TID 的 SMMU fault/attach 错误或 `probe_success_exit`，与 T1 的 Kona 阶段对齐。 |
| 3 | **TLMM 单个 CTL MMIO 读取或该时刻的总线异常。** GPIO0–6 已读通。GPIO7 的 before 在 E2c 也有成功 after，当前没有能指向 GPIO7/8 的 fault PC。 | 原有 `readl` 路径的异常记录，包含 PC 和 FAR/相应总线 PHYS；若同次出现扫描终点的读后记录，则可排除整轮在 CTL 扫描内同步卡死。 |
| 4 | **方向缓存与之后的消费者。** 当前没有强制 input；历史 skip-all 同时省略读并改变缓存，无法区分两者。E2c 的 GPIO8 输出是实测正常情形。 | 一个失败消费者的记录同时给出 GPIO offset、该线实际/缓存方向和因方向产生的错误码，例如请求 IRQ 时拒绝已缓存为 output 的 GPIO。 |
| 5 | **reserved-mask 未生效或实机 DT 范围变化。** 三次失败启动都看见正确的 DT cells，且同 Image 的 E2c 明确跳过保留槽，优先级较低。 | 失败启动原有扫描中任一条 GPIO28–31 或 40–43 的 `get_direction_before`，会直接显示该 offset 到了回调。 |
| 6 | **PDC/wakeup domain 或 TLMM irqchip。** r11 进入扫描表明当次已过 wakeup 查找。父 IRQ 298 只证明查找结果，无法代表后续 irqchip 注册或首次中断处理。 | 同次带阶段的 GPIO irqchip 注册返回或首次父 IRQ 异常记录，明确是在方向扫描之后。 |
| 7 | **供电/时钟。** TLMM probe 在所读路径没有显式的 regulator/clk 干预，且多个 CTL 已读通。仍可能是后续 qnoc/UFS vote 或掉电。 | 同次原有 clk/regulator/ICC 跟踪中，在异常前记录关联供应者的 disable、掉票或错误。 |
| 8 | **安全世界限制。** 旧的保留范围推断与 PS_HOLD 方式均不能证明访问权限；Kona 诊断方向读是直接 CTL MMIO。 | 现有可信固件或 NoC fault 记录明确标明保护拒绝、TLMM 目标地址和事务发起方。 |

证据：[r11 交错时序](../e4f-r11-pinctrl-options-20261201/run-20261201T030641Z/tail-parse/reserve5-log.txt#L960)、[SMMU 自检后的成功出口](../arm_smmu-breadcrumb-20261129/source/patched/arm-smmu.c#L4102)、[E2c/SMMU 时序对照](../review-e2c-stock-smmu-20261201/REVIEW.md#L21)、[过去的标准 mask 实测](../tlmm-reserved-ranges-runtime-20261129.md)。

## 5. 下一轮单变量与持久化策略

**首选只改变 r12 logger 在积压时的休眠判定。** 固定 kernel、DTB、cmdline、全部 50 模块、各模块参数、stock init 和 load/dep/softdep。wrapper 循环现为 `drain_kmsg(kfd, 24)`、`process_disk(6)`，即使本轮已经成功从 RAM 队列推进六条，只要 `got==0` 就休眠 150 ms。建议以 `process_disk(6)` 的实际进展作为另一个继续条件：本轮没有新 kmsg、也没有可提交队列进展时才按原策略休眠。出错或进入退避时允许休眠，盘未就绪时维持原 500 ms 扫描节奏。保留 block/header 双 fsync、格式、2 MiB 区间和满盘/EIO 冻结策略。更密集的提交仍会影响调度和 UFS I/O 时序，复位行为改变时应保留这项干扰。离线先用已有解析器和可控输入验证积压时持续推进、EIO 退避仍生效、无盘或无积压时不忙转。

**单轮判断标准。** 用同次 header、最后已提交记录及内核时间核对差值和阶段。获得 `gpiochip_add_return`、`kona_probe_return` 或后续失败的正证据才可更新故障范围。若只有新的 before 与仍明显的积压，继续把它当作前缀。r10 的 `trace=0` 仍停在 37 块，单独关 trace 已有低信息对照。若之后取得可信证据表明停在同一有效 GPIO 的原有方向读取上，才考虑独立一轮设置唯一的 `fx3_diag_skip_direction=<该 offset>`。即使改善，该参数同时改变硬件读取和缓存方向，结论须保持这两项的歧义。

**刷盘与日志体积。** 37/511 块、RAM 入队量低于 2048 槽且 header 的 lost 为零，证据指向提交速度或最后一次写入截止，未来仍须留意未落盘的 I/O 错误。逐 GPIO 两条长日志在 E2c 产生 346 条记录，后续可单独将其替换为首/末、tile 边界及已缩小窗口的短前后标记，并保留 probe 返回、SMMU 最终返回、UFS/stock fatal。已有 50/250 ms 规则依据最后一次 append 的时间，且入口受队列积压和轮询节奏限制。只缩短超时或逐行 fsync 可能加重 I/O。若后续实测积压主要来自首次获得 `sdf17` 太迟，可另审独立通道或小批阶段记录优先提交，保留序号与明确的过滤统计。任何 UFS-on-logger 方案都要求调度和存储在复位前仍可用。

证据：[logger 主循环](../phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c#L1049)、[提交与超时](../phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c#L784)、[满盘与错误冻结验证](../phase2-ufs-e4f-reserve5-20261130/REPORT.md#L76)。

本次仅执行宿主机文件读取、内嵌 CPIO 哈希与现有日志校验。设备访问、候选生成、修改和提交均未执行。
