# Oplus reserve5 writer：离线编译与接入审查

## 结论

在私有源码副本中，donor 5.15 writer 的 C 前端对象编译成功，AArch64 LTO relocatable ELF 也成功生成；CC/LTO 成功行保留在首次 full-peer 尝试日志中。该次因 peer 表重复导出而在 modpost 失败；改成 kernel-first peer fallback 后复用同一 ELF，严格 modpost 因四个强未解析 Phoenix/工程接口失败，仍没有生成可交付的 .ko。失败来自四个强未解析接口：phx_is_boot_from_normal、phx_is_normal_mode、get_eng_version、phx_is_userdebug。第五个接口 phx_is_system_server_init_start 在 C 声明中为 weak，但 ELF 中仍有直接 AArch64 CALL26 调用重定位；没有供应者时不能据此视为可安全加载。

因此本轮已证明“源码对象能编译”，没有证明“完整模块可链接/可加载”，也没有验证“UFS 到 reserve5 的硬件链”。所有步骤均为 host 离线构建和静态检查。

## Image、vmlinux 与 Module.symvers 来源

- 冻结 Image SHA-256：0ff4cfba48ec933b9aa5683a3ccd0240e0f1640ea1cd1c544fc261e29448de0d；专属副本与当前 common/arch/arm64/boot/Image 字节一致。
- 精确 kernel export 表是 common/Module.symvers，SHA-256 b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f。配对 vmlinux build ID 为 5831ffa9edc619388c9eb58453ed37039b99b189。最终 LTO ELF 的 26 个冻结 vmlinux 导入项都已逐项将 common/Module.symvers CRC 与配对 vmlinux 的 __crc 符号直接交叉核对且匹配；完整结果在 vmlinux-crc-import-crosscheck.json。Image 生成命令在 .Image.cmd 中明确由该 vmlinux objcopy 得到，命令副本留在 frozen-image-build-command.txt。
- out/kona-thinlto/gki_kernel/common/Module.symvers 是另一张表，SHA-256 9046c742e1cb5ba622fa81d419583895fdf2bbadfa93867cea9c1657a51e4272；不能拿它覆盖冻结 Image 的 kernel-first 表。out/gki dist vmlinux.symvers 和 out/msm-kernel/Module.symvers 与精确表存在 11 个同名 CRC 冲突，冲突清单在 symvers-source-manifest.json；本 writer 的实际 ELF imports 没有命中这 11 个冲突。
- 离线 modpost 输入按冻结 vmlinux 表优先，仅补充其缺失的 peer module exports，不合并 peer vmlinux 行、不改写任何 CRC。直接用完整 peer 表的首次尝试因重复 media_entity_pads_init 失败，日志留在 build/build-full-peer-rejected.log。

## ELF 与 modpost 证据

source/oplus_kmsg_wb.o 是 Clang 14 生成的 LLVM bitcode；source/oplus_kmsg_wb.lto.o 是 ELF64 little-endian AArch64 relocatable object，以下 import 统计以该最终 LTO ELF 为准。最终 LTO ELF 有 32 个 undefined/import 项（编译器在前置 bitcode 的 29 项上另合成 __stack_chk_fail、memcpy、memset 三个导入）：26 个命中冻结 vmlinux exports，1 个是模块本地 __this_module 元数据，4 个强接口缺少任何冻结 kernel 或 peer provider，另有 1 个 weak Phoenix API 缺失。严格 modpost 在四个强未解析符号上退出，未产生 .ko。

弱接口的 LTO ELF 符号表把 phx_is_system_server_init_start 标为 WEAK/UND；重定位表在 wb_kernel_log 与 reserve_log_main 都含 R_AARCH64_CALL26 到该符号。它被无条件调用，不存在先判断函数指针是否为 NULL 的保护。弱绑定只解释了 modpost 为何未把它列为同一类强错误，不能证明运行时调用有效。

generic_write_sync 的核对已纠正：在匹配头文件 include/linux/fs.h:3049-3057 中它是 static inline；本对象没有 generic_write_sync ELF import，实际导入的是 vfs_fsync_range，精确冻结表 CRC 为 0x539dcc01。

逐符号来源、调用点、行为、ELF 绑定和可选 provider 路径见 symbol-dependencies.json 与 provider-reference/ 下的只读源码副本。简表如下：

| ELF 接口 | 供应者实现/导出 | writer 中的效果 |
|---|---|---|
| phx_is_normal_mode | phoenix_watchdog.c:179-184 | 与另外两个监控条件一起控制 header monitoring/last_bootcount 及超时反馈；不直接选 slot 或停止采集 |
| phx_is_userdebug | phoenix_watchdog.c:186-190 | userdebug 时跳过监控/header 反馈；不直接选 slot 或停止采集 |
| get_eng_version | qcom/oplus_project.c:270-276；GKI variant:257-263 | AGING/HIGH_TEMP_AGING 时跳过监控/header 反馈；不直接选 slot 或停止采集 |
| phx_is_boot_from_normal | phoenix_watchdog.c:192-200 | 选择采集结束后的等待时长：普通启动 50 秒，异常启动 120 秒；本身不选 slot 或结束主采集循环 |
| phx_is_system_server_init_start | phoenix_base.c:217-222，状态在 245-257 设置 | 直接结束日志采集；同时阻止超时反馈 header 更新；不选 slot。ELF 为 weak 但有无条件直接调用重定位 |

## 正确 provider 来源与构建边界

donor vendor 源中，前三个 Phoenix 函数由 phoenix_watchdog.c 导出，system-server 状态由 phoenix_base.c 导出；其 composite 由 oplus_phoenix Makefile 的 oplus_phoenix-y 组成，Kconfig 为 tristate 且默认 n。工程版本函数由 oplus_project qcom/GKI 源变体导出，Kconfig 同样是 tristate 且默认 n。专属目录中的 provider-reference 是源码审查副本，尚未构建。

vendor/oplus/kernel/boot/Makefile 与 Kconfig 将 Phoenix/project 目录挂入 boot 子树；msm-kernel 的 drivers/soc/Kconfig 引入该 boot Kconfig。专属目录复制留档了聚合 Kconfig/Makefile 与两个子目录的 Kconfig/Makefile，供核对集成点。

vendor/oplus/kernel/boot/oplus_project/Makefile 有版本选择差异：QCOM 且 OPLUS_FEATURE_OPROJECT=y 选择 qcom/oplus_project.o；设为 m 时该 Makefile 的分支选择 gki/oplus_project.o。两个变体都导出 get_eng_version，但要选用与目标产品配置相符的实现。复制留档的 evidence/out-msm-kernel.config 中 OPLUS_SYSTEM_KERNEL_QCOM=y，而 PHOENIX 与 OPROJECT 均未启用；当前 dist 有 boot_mode.ko，没有 oplus_phoenix.ko 或 oplus_project.ko。boot_mode.ko 的导出符号已记在 evidence/dist-boot_mode-symbols.txt，不提供上述接口。

可选的模块化路径是从同一 vendor 源版本构建 Phoenix 与 project provider module，并将各自生成的 Module.symvers 供 writer modpost 使用；所有 kernel imports 仍须以冻结 Image 的 exact common/Module.symvers 为准，peer module export 只能补充 kernel 不存在的符号。运行时必须先有两个 provider module，再装 writer。该 provider 路径本轮没有构建或验证。若产品必须使用 qcom project 分支的 built-in 形式，则 OPROJECT=y 会进入 Image，需重建并重新验证 Image exports/KMI；本轮没有修改 ABI whitelist、导出表或 Image。独立 logger 若移除 Phoenix 调用属于源码设计变更，会改变 userdebug/aging/normal-mode 的监控抑制、boot 完成判定、stop-record 和 header 反馈行为，不属于本轮完成项。

## UFS、DT 与候选包闭包

UFS/PHY 根模块按 dist modules.dep 静态解析出的 ELF 依赖闭包为：

| 根/供应者类别 | 模块 |
|---|---|
| UFS host | ufs_qcom、device_info、ufshcd-crypto-qti、crypto-qti-common、crypto-qti-tz、qcom-scm、phy-qcom-ufs、minidump、smem、clk-qcom、gdsc-regulator、qcom_ipc_logging |
| Kona UFS PHY | phy-qcom-ufs-qmp-v4-kona、phy-qcom-ufs、minidump、smem |
| DT reset/TLMM | pinctrl-msm、pinctrl-kona；不在 ELF closure，但 DT 的 UFS reset states 引用 ufs_reset，需要 TLMM 路径启用时再核验 |
| interconnect/clock 相关 | gcc-sm8250、icc-rpmh、qnoc-kona、qnoc-qos、icc-bcm-voter、clk-qcom 等在官方列表/输出中；host DT 有 qcom,msm-bus vectors，ELF 依赖图不能证明 provider probe 或 bus vote 正常 |
| IOMMU | arm_smmu、qcom_iommu_util、iommu-logger 在官方列表/输出中，但不在该 UFS ELF closure；候选 UFS host 节点无 iommus 属性，因此这里不把它们认定为已证实前置条件 |

上表完整逐模块列出官方 modules.list.msm.kona、modules.load 位置和 dist 文件存在状态见 ufs-module-closure.json。modules.load 的文本顺序把 ufs_qcom 列在 position 45，而 UFS crypto 三模块出现在 positions 67-69；modules.dep 有静态依赖关系，但此处未验证实际 init loader 如何消费 modules.load，不能从清单推导实际 probe 成功。

在当前 USB 候选 CPIO 的 UFS/TLMM 相关模块集合中，只包含 pinctrl-msm.ko 和 pinctrl-kona.ko；不包含 UFS host、UFS PHY、crypto providers、writer、Phoenix 或 project provider。当前候选 v3e DTB SHA-256 为 7a91c9a188d7b48650a00ca44aa5a1b51b41ad0728053a9ccd57de15e391ed55；其中 /soc/ufshc@1d84000 和 /soc/ufsphy_mem@1d87000 均为 disabled。该文件是候选 effective-DT artifact 的离线检查，不是手机 live readback。即使把完整 ELF UFS module 闭包放入包中，也不能令 disabled DT 节点绑定或让 reserve5 自动出现。

## Reserve5 几何、打开策略和新旧源码差异

donor writer 参数为 4 MiB 内核 header 起始偏移、4 KiB header block、每槽 512×4 KiB=2 MiB、8 槽。按公式它会占用从 4 MiB 到 20 MiB+4 KiB 的内核日志区域；这不等于可对整块 reserve5 任意写入。UEFI header 从偏移 0 读取。donor 内核 header 与 stock 4.19 的字段相同，典型自然对齐大小为 40 字节；UEFI header 在 donor 增加 retry_bootcount，stock 为 32 字节、donor 为 40 字节。donor 只读取该 UEFI header，retry_bootcount 仅随扩大的 read 进入内存，源中只打印 bootcount，没有读取 retry_bootcount 字段作决策。需按目标 bootloader 的 UEFI header 版本确认读长安全。

两版都按 50 次×100ms 找分区，名义超时约 5 秒，之后线程退出，不在以后重新探测。donor 只找 PARTLABEL=oplusreserve5，要求 FMODE_READ|FMODE_WRITE|FMODE_EXCL 并以 THIS_MODULE 持有；stock 4.19 还回退找 opporeserve5，打开时没有 FMODE_EXCL。donor 每 500ms 轮询日志并进行同步写，主采集最多 180 秒，之后另有 50/120 秒等待策略。争用中的 block device 会使独占打开失败。

这是一条周期性 kmsg 读取/块设备写入路径，不是 panic-stack 保证。调度停止、UFS 不可用、硬复位、设备锁住或最后一次 500ms 周期未落盘，都可能缺最后一段日志；panic/pstore/ramoops 的注册与重启后读取仍需单独验证。

## 未来任何获准装载前的安全契约（本目录不含装载脚本）

在模块插入之前完成目标机型/版本/slot/build identity 与 Image hash 核对；只读确认 UFS host 与 Kona PHY 已 enabled、已 bind，目标分区以 PARTLABEL=oplusreserve5 正确枚举并核对 major:minor、分区名、容量；先保存只读 preimage 并按匹配版本解析 header/slot 几何，确认数据允许被此 writer 更新以及无冲突的现有持有者；验证 Phoenix/project provider 与实际 ABI 后再决定是否加载。writer 的 late_initcall 会马上启动线程并在找到分区后初始化 header，因此这些检查必须先于 writer 插入。不要用未经验证的偏移或写入 marker 作测试。

## 可复现离线构建

运行 build-offline.sh 会在本目录的 build/kernel-source 私有副本内放入冻结 config 与 exact kernel-first symvers，执行 olddefconfig/syncconfig，再以仓库 Clang 14 对 source/ 做 Kbuild。当前最终失败日志位于 build/build.log；不使用 KBUILD_MODPOST_WARN、weak stub、假返回值、release 改写或 CRC 伪造。专属目录以外的源码和输出不由该脚本写入。
