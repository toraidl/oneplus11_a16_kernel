# Find X3 5.15 E2c 与 E4f stock init 模块加载独立审查

2026-12-01 · 离线镜像读回、源码与既有运行日志交叉核对。

## 判定

**当前 r9 暂缓实机。优先取得独立于 UFS 的早期日志，再用 E2c 派生镜像做单变量对照。** r9 可以检验“把前 23 个模块改为直接预加载是否改变结果”，但 E2c 的 apps-SMMU 实际在 qnoc/ICC 注册时才开始 probe，r9 将这段留给 stock init。当前 r9 还在创建 logger 之前同步调用 `finit_module`，早期挂死会使这一轮没有持久日志。若只能做一轮且已有经验证的 UART，优先完整采集 r8b 对照，确认真正的末端和复位发起方。若 UART 不可用，先解决 pstore 保留与首读，或用 E2c 已知可用的 ADB 通道分段确认后期边界。 [r9 wrapper](/home/bruce/kernel_build/fx3_device_analysis/e4f-r9-preload-20261201/source/init_r9.c:1300) · [E2c 原始 FFS 捕获](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-capture.bin) · [E4d ramoops 审查](/home/bruce/kernel_build/fx3_device_analysis/review-e4d-20261130/VERDICT.md)

## 1. 两条启动路径的实际差异

### 镜像和参数

从 Android boot v2 镜像直接提取 kernel、DTB 和 gzip newc。E2c、E4、r2、r8b 与本次读取的 r9 内嵌 kernel Image SHA-256 均以 `5e97d120678e` 开头，DTB 均以 `76686b73d53d` 开头，50 个同名 `.ko` 逐文件内容相同。E2c 的路径是 `/modules`，E4 系列是 `/lib/modules/5.15`。r4 单独换了 `arm_smmu.ko`（`81a5ff47bb9d`，基线 `926183900bf8`）；r5–r7 的 50 个模块文件都还在。E4 系列的镜像头增加 Android boot device、fstab、AVB 和 SCM 参数，和 E2c 的头不同。两个镜像族仍要分别判断 bootloader 最终传给内核的 cmdline、bootconfig 和设备树属性。 [E2c provenance](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/build-provenance.json) · [E4 provenance](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/build-provenance.json) · [r9 provenance](/home/bruce/kernel_build/fx3_device_analysis/e4f-r9-preload-20261201/candidate/build-provenance.json)

E2c 在 `finit_module` 显式传 SCM 的 `download_mode=0 diag_skip_dload_query=1 diag_skip_kexec_poweroff_actions=1`，以及 SMMU 的 `disable_bypass=0`。E2c 捕获读到两个 SCM 诊断开关为 `Y`，`download_mode` 无可读 sysfs 属性。r2/r4 的 SCM `Loading module` 实参为空，即便打包 cmdline 中有带前缀的参数。r8b 的 `modules.options` 同时加入上述两组参数，SCM 实参在实机日志中可见，SMMU 传参由打包内容及 loader 逻辑支持，失败机上未读回实际参数。当前 r9 镜像 `42a3d8ae15dede121fc0a9469b503944f1c9ba838dfc65c91efc1140df979f0d` 保留 r8b 的 `modules.options`、模块和 stock init，newc 条目内容仅 `init` 改变。r8b 相对 r2 还新增了根目录 `.` 条目并重编号了 cpio 元数据，模块和两个 init ELF payload 一致。 [r2 原始日志](/home/bruce/kernel_build/fx3_device_analysis/e4f-r2-20261201/tail-parse/reserve5-log.txt:616) · [r8b 原始日志](/home/bruce/kernel_build/fx3_device_analysis/e4f-r8-modules-options-20261201/run-20261201T023832Z/tail-parse/reserve5-log.txt:615) · [r8b 结果](/home/bruce/kernel_build/fx3_device_analysis/e4f-r8-modules-options-20261201/run-20261201T023832Z/RESULT.md)

### 插入、probe 和初始化时序

| 项目 | E2c 自定义 init | E4f 执行 stock init |
|---|---|---|
| 早期开场 | fork 170 s 重启子进程，mount sysfs，约等 8 s；逐个同步发 `finit_module`。 | wrapper 起 logger 并等待 ACK，然后 PID 1 exec `/init.stock`。按本地 AOSP 参考，first stage 建 `/dev` tmpfs、devpts、proc（hidepid）、sysfs、selinuxfs、节点与 staging tmpfs，再加载模块。实机 r8b 约 0.822 s 出现 `init first stage started!`。 |
| 前 23 项 | 与 E4 列表的相对顺序一致，唯独把首项 SCM 移到 `clk-qcom` 之后（第 18 次），即 SPMI/RTC/ADC/GPIO 与 hwspinlock/SMEM/RPMh/clk 已尝试插入。其后 `secure_buffer → iommu-logger → qcom_iommu_util → arm_smmu → gcc-sm8250`。 | SCM 第 1 项，随后 IPC、regmap-spmi、SPMI arb、qti-regmap-debugfs，约 0.865 s 已到第五项。后续实际内核日志显示 RPMh/SPMI、qnoc 与 apps-SMMU 仍有活动；最后一条 stock 模块日志停在 qti-regmap 不能定位该模块为阻塞者。 |
| GCC 之后 | 运行 SCM DT、bind 和参数门槛；挂 proc 并写 `panic_on_oops=0`，发生在首次插入 SMMU 之后、实际 probe 之前。子进程装 `qcom-pdc`，父进程等约 6 s、检查绑定；再尝试 `secure_buffer`，运行 Stage A 检查和 IOMMU util/logger 重试。 | 列表紧接 `qcom-pdc` 和 socinfo/ICC/qnoc。当前 E4f wrapper 不调 sysctl。构建配置 `CONFIG_PANIC_ON_OOPS=y`，失败机实际值缺运行读回。 |
| UFS、qnoc 与 USB | UFS 9 项提前到 socinfo/ICC/qnoc **之前**。随后 qnoc 注册、检查 SMMU 与 ICC；TLMM 带诊断参数，USB/充电链在 RTC/ADC、HS PHY、SMB5、PD/SS PHY 各处有等待或校验，最后 DWC3/FunctionFS ADB。 | UFS 9 项在列表第 42–50 项，位于 qnoc、TLMM 和 DWC3 后。Stock first stage 要在加载完成后自行识别设备、挂载并继续启动。 |

[E2c 启动与早期加载](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c:3188) · [E2c UFS 与 qnoc 顺序](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c:3266) · [E4 实际 modules.load](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/modules.load) · [AOSP first-stage mounts](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/init/first_stage_init.cpp:195)

**最关键的是模块注册与设备 probe 相隔约 9.19 s。** E2c 日志显示 `arm_smmu` 插入成功，9.721782 s 已到 `early_arm_smmu before_gcc=1`。18.909802 s qnoc 首个 ICC provider 注册，18.910479 s 才出现 apps-SMMU `probe_entry`。18.916787 s 写后，18.916795 s 到 `reset_exit`，18.916832 s 完成 SMR mask test，18.917795 s 才 `probe_success_exit`，随后 18.924648 s 出现 UFS SCSI host，22.617034 s ADB gadget BOUND。18.912596 s 的 `apps_smmu_bound=1` 读到的是 driver symlink，当时 probe 仍在执行。打包 DTB 的 apps-SMMU 有指向 `1500000` 与 `1620000` 的 ICC phandle，驱动通过 `devm_of_icc_get` 取路径。r8b 也在 qnoc provider 陆续注册时启动 SMMU worker（0.975999 s 首个 provider，0.976925 s `probe_entry`），但 PDC、UFS 以及其余消费者的准备顺序不同。现有日志支持供应者与并发顺序是关键变量，具体哪一项是必要条件仍未知。 [E2c FFS 捕获](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-capture.bin) · [E2c 校验节录](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-validation.txt:278) · [r8b qnoc 与 probe 交错](/home/bruce/kernel_build/fx3_device_analysis/e4f-r8-modules-options-20261201/run-20261201T023832Z/tail-parse/reserve5-log.txt:706) · [SMMU ICC 源码](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu-qcom-pm.c:283) · [driver core](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/base/dd.c:582)

### Loader 与 EEXIST

E2c 直接 open/finit/close 并记录返回码，靠手工顺序满足依赖。一般 `loadrep` 返回负值后仍继续，SCM gate 另有阻断。Android 12.1 本地参考会 canonicalize 名称、读 `modules.dep/alias/softdep/options`、合并 cmdline 模块参数、按顺序遍历列表；遇到未加载项会逆序递归加载硬依赖，尝试 pre-softdep，再装目标、尝试 post-softdep。softdep 是尽力加载，例如 `arm_smmu pre: virt-arm-smmu-v3` 指向此包中不存在的模块，`smem` 预加载 hwspinlock、`pinctrl_msm` 预加载 PDC，DWC3 含 PHY/EUD。OPPO 二进制的私有行为以实机日志为准。 [E2c 直接加载](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c:141) · [modules.dep](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/modules.dep) · [modules.softdep](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/candidate/modules.softdep) · [libmodprobe 配置与递归](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/libmodprobe/libmodprobe.cpp:316)

预加载的同名 LIVE 模块在新 loader 第一次遇到时仍会经过依赖解析、open、`finit_module`；参考内核返回 `-EEXIST` 后不会重跑 module init、重设参数或取消 deferred probe。参考 libmodprobe 接受 `EEXIST` 并缓存，只有实际插入才增加计数。依赖、模块路径和剩余 27 项仍要通过。若当前实例还在 COMING，内核可能等待；其他真实错误可令 strict 装载失败。部分预载失败再交给 stock init，产生的是混合顺序和既有驱动状态。 [内核模块重复加载](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/kernel/module.c:3906) · [参考 libmodprobe EEXIST](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/libmodprobe/libmodprobe_ext.cpp:34) · [参考 first stage 错误处理](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/aosp-src/system-core/init/first_stage_init.cpp:284)

## 2. r8b 的 sCR0 与最后可见记录

| 运行 | 最后可用边界 | logger header `total_seq` / 最后持久序号 |
|---|---|---|
| r2 | 0.968536 s，`reset_scr0_write_before` | 1004 / 614 |
| r4 | 0.919520 s，`cfg_id0_after`；当前前缀未到被改动的写点 | 1011 / 579 |
| r5 | 删除 SMMU 列表项，未见 SMMU breadcrumb；后续有充电与 1.539 s devinfo 日志 | 923 / 631 |
| r6 | 除列表项仍经硬依赖尝试 qti-regmap；1.594 s 有 UFS 带宽投票错误 | 954 / 652 |
| r7 | 同时删去 qti-regmap 硬依赖，tail 无有效头或记录 | 0 / 无 |
| r8b | 0.982777 s，`reset_scr0_write_after` | 1002 / 613 |

`make_header()` 写入 `mem_next_seq - 1`。r8b 写最后有效 header 时，logger 已给比持久前缀多 **389 条**的内存记录编号。r2/r4 同样有 390/432 条差额。`lost_count=0` 和无 sequence gap 只描述已计数的缓冲丢失与盘上前缀内部，无法排除整个尾段未刷盘。r8b 的最后时间是 printk 产生时间，UFS 随后能够供 logger 写出有效数据，不能用 0.982777 s 断言设备当场复位。PS_HOLD 是下一次 stock 启动记录的复位机制，发起者和触发原因仍待取证。 [logger 序号与写盘](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:692) · [r8b parse report](/home/bruce/kernel_build/fx3_device_analysis/e4f-r8-modules-options-20261201/run-20261201T023832Z/tail-parse/reserve5-parse-report.json) · [r2 parse report](/home/bruce/kernel_build/fx3_device_analysis/e4f-r2-20261201/tail-parse/reserve5-parse-report.json) · [r2–r7 运行索引](/home/bruce/kernel_build/fx3_device_analysis/e4f-r4-smmu-skip-20261201/BISECTION.md)

**r7 带入了独立的软件失败。** `qcom-spmi-pmic.ko` 的 `modinfo depends` 含 qti-regmap-debugfs，ELF 对 `devm_regmap_qti_debugfs_register` 有未定义导入。仅删 `modules.dep` 边会让参考 loader 在 provider 未加载时直接遇到 unresolved symbol，可能走 strict fatal，且提前挡住后续 UFS/logger。r7 空盘无法区分这条路径与硬件故障。r5 的 E4 硬依赖表也无其他项引用 SMMU，因而它是“这组复位可在没有显式 SMMU 插入的情况下出现”的证据，尚缺失效瞬间的完整模块清单。 [r7 打包变更](/home/bruce/kernel_build/fx3_device_analysis/e4f-r7-no-smmu-regmap-dep-20261201/candidate/provenance.json) · [E4 qcom-spmi-pmic ELF](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/tmp/audit-modules/qcom-spmi-pmic.ko) · [r5 原始持久日志](/home/bruce/kernel_build/fx3_device_analysis/e4f-r5-no-smmu-20261201/run-20261201T022855Z/tail-parse/reserve5-log.txt:895) · [r6 原始 UFS 日志](/home/bruce/kernel_build/fx3_device_analysis/e4f-r6-no-smmu-regmap-20261201/run-20261201T023107Z/tail-parse/reserve5-log.txt:908)

**与 r8b 最后一条记录相邻，没有后续同步硬件操作。** `arm_smmu_gr0_write(sCR0, reg)` 返回后紧接两次 `dev_info`，分别是 `write_after` 与 `reset_exit`。apps QSMMUv500 实现走 `writel_relaxed`，无 sCR0 写后读回证据；确切原值、写入值、硬件 readback 都未知。模块构建配置为 `CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y`。若 `disable_bypass=0` 生效，驱动清 `USFCFG`，默认未匹配流可 bypass，配合清 `CLIENTPD` 开放 client 访问。此写还启用 global fault report/IRQ、调整广播/shareability，并可能设置 VMID16/EXID。匹配到旧 SMR/S2CR/CB 的流仍走对应状态，`qcom,skip-init` 跳过主 reset 循环，仍执行 global FSR、TLBI 和 sCR0。r8b 同时改变两组参数，且记录有尾部缺失，不能把推进或故障单独归因给 bypass。 [reset 源码](/home/bruce/kernel_build/fx3_device_analysis/e4f-r4-smmu-skip-20261201/arm-smmu.c.orig:3151) · [MMIO helper](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.h:676) · [QSMMUv500 ops](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/arm-smmu-qcom.c:2847)

若真实故障确实贴着写点，优先看 **client 解封后并发 DMA/全局 fault IRQ 或异步总线异常**。两条 global IRQ 早已注册，IRQ handler 可异步读 GFSR/GFSYNR 并清状态。日志已越过 ID0/1/2、sACR、IOMMU register、TLB sync；直接的前置 global register 读取失败及早期 secure restore 返回失败优先级低。`cfg_sec_cfg_after` 只表示 helper 走完，静态 CB 未启用时可直接返回，不能视作 SMC 成功证明。真正后续同步硬件访问是 SMR mask test 的读写，再到 IRQ selftest、后续 IOMMU consumer/CB attach，是否执行均需完整尾段。现有只读日志版还保留原有写、额外读大量寄存器且会改变时序，适合稳定路径观察 bootloader 交接状态；故障点优先使用短标记或已经存在的 fault 状态。 [r8b SMMU 日志](/home/bruce/kernel_build/fx3_device_analysis/e4f-r8-modules-options-20261201/run-20261201T023832Z/tail-parse/reserve5-log.txt:776) · [global fault handler](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/source/patched/arm-smmu.c:1068) · [secure restore 条件](/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/source/patched/arm-smmu.c:169) · [reset 返回后的调用链](/home/bruce/kernel_build/fx3_device_analysis/e4f-r4-smmu-skip-20261201/arm-smmu.c.orig:4103) · [只读日志模块报告](/home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130/report.md)

## 3. 假设排序与每项首选观测

观测本身只读。变更启动条件、加载模块和任何新一轮启动都由 lead 单独协调。

| 优先级 | 假设 | 最能区分的一项只读观测 |
|---|---|---|
| 1 | reserve5 截掉真实失败，复位发生在 SMMU reset 返回后，包括 strict init fatal、later probe 或 watchdog | 一份独立于 UFS、按单调时间覆盖至复位边缘的 kernel/init trace，检查第一条 fatal / panic / watchdog / restart 记录及调用者。 |
| 2 | SMMU 实际 probe 时的 supplier/consumer 状态不同，qnoc 注册后 deferred worker 与后续模块重叠触发 | 同一处 apps-SMMU `probe_entry` 的带时间戳事件，连同当时 qnoc/GCC/PDC/UFS 的已绑定状态，以 E2c 已捕获的事件窗口为基准。 |
| 3 | sCR0 切换触发某个在途 SID 的 DMA fault、IRQ storm 或 interconnect SError | 第一条紧随 sCR0 的原始硬件 fault 记录，优先取现有 IRQ handler 的 GFSR/GFSYNR（含 SID），若为 SError 则取 ESR/PC。 |
| 4 | SCM 启动参数改变 secure 状态，或不同 boot path 的策略使 oops 最终转复位 | 完整 trace 中第一条有返回状态与调用符号的 SCM/SMC 失败或 panic 栈；若首次 oops 可见，再核对当时的 `panic_on_oops`。 |
| 5 | 核心复位在 SMMU 之外，可由 PDC/SPMI、UFS/ICC 或 init 错误造成 | 在 r5/r6 等无 SMMU 插入路径的完整 trace 上，取第一条有调用位置的故障/重启发起记录，核验该事件发生时尚无 apps-SMMU probe。 |

## 4. r9 风险和实验门槛

- **当前实现只复制插入前缀。** 23 项及显式 SCM/SMMU 参数和 E2c 前缀一致，省略了 E2c 的 sysfs 与 8 s 等待、SCM 确认、proc/sysctl、PDC 等待、UFS 前置与 qnoc 后的收敛。它可能通过改变早期启动环境使故障消失，也可能把同一个 deferred probe 带到 stock init 或把失败点前移。仅看 `PRELOAD_OK` 证明不了 bind。 [r9 模块表与返回码](/home/bruce/kernel_build/fx3_device_analysis/e4f-r9-preload-20261201/source/init_r9.c:1154)
- **同步 PID 1 与观测。** 当前先 preload、后 fork/logger ACK；只在 syscall 返回后打印每项状态。同步挂死、hard reset 或 syscall 落入不可中断状态时，现有 ACK 超时无法覆盖，父子进程隔离也无法兜住 SoC stall。可观测版至少要有独立 sink 的 `BEGIN/RET`、明确 exec 边界，以及 provider bind 与参数证据。避免因 preload 引入 stock first-stage 的永久 mount 或后台设备控制；如临时用 sysfs/proc 做检查，需给 stock init 干净的挂载现场。 [r9 preload 调用位置](/home/bruce/kernel_build/fx3_device_analysis/e4f-r9-preload-20261201/source/init_r9.c:1299) · [E4f logger 运行循环](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:1049)
- **ABI、参数与回退。** 当前 payload 读回消除了这份 r9 的新模块二进制差异。后续换件须重查 vermagic、imports/CRC、签名与参数、硬依赖和 runtime provider 绑定。失败后的 `exec` 会保留已经插入的模块和硬件状态，不能靠再次传参还原。若向前推进，reserve5 raw 写与 stock fstab 后续 metadata/其他分区行为都可能真的发生；仅临时启动和回 stock 不能还原已发生的写，运行评审须按完整路径授权范围判定。 [r9 镜像构建记录](/home/bruce/kernel_build/fx3_device_analysis/e4f-r9-preload-20261201/candidate/build-provenance.json) · [E4f reserve5 打开和几何](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c:994) · [stock fstab 审查](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/MATRIX.md:121)

## 5. 建议顺序

1. **UART 优先，pstore 有条件后备。** UART 若可接入，先验证零时刻输出与硬复位时持续接收，既有 cmdline 有 `printk.disable_uart=1`。pstore 要先验证 PS_HOLD 保留、布局及 stock 返回之后的首读。已有 E4d 写法的地址与其他 ramoops 区重叠，且中间 stock 启动保留尚无闭环。 [E4d 地址及保留证据](/home/bruce/kernel_build/fx3_device_analysis/review-e4d-20261130/VERDICT.md:10)
2. **用 E2c 派生对照逐步改变条件，保留 host 侧 pre/post。** 原版 ADB 是有限命令解释器，无通用 `insmod`，且 FunctionFS 在 SMMU/qnoc/DWC3 后才可用。把全 50 项在 ADB 上重放通常只会遇到已加载模块，且无法覆盖发生在 USB 建链前的窗口。可用原版采集同一 boot 的参数、状态和 dmesg。若需主动二分，派生版固定 ADB 所需前缀，只把经审查的、尚未加载又不承载 ADB 的后续项交由有限调试入口分段触发，保留每次调用前后 host 记录；前缀变化仍需独立早期通道。E2c 的 `phase2-exit` 有实测挂起，恢复应由 lead 按已验证路径安排。 [E2c ADB 命令表](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e2c-20261130/candidate/init_kexecfull.c:1426) · [E2c phase2-exit 事故](/home/bruce/kernel_build/fx3_device_analysis/e2c-identity-515-20261201/RESULT.md)
3. **把 r9 留作后续的 stock handoff 对照。** 若独立日志具备，再将 r9 与 r8b 按同一 kernel/DTB/模块/参数比较。成功边界应包括 `probe_success_exit`、预加载的真实状态、stock exec 与模块阶段结束。若只观察到相邻 SMMU 标记移动，或新方案再次得到空 tail，判为证据不足。

本审查未访问设备、运行构建、修改现有源码或提交 Git。r9 结论仅对应上述读回镜像及 provenance 固定的 wrapper 源码，设备行为仍待验证。
