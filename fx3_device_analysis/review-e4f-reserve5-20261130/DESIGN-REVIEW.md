# E4f oplusreserve5 预启动日志器：独立设计审查

日期：2026-11-30  
结论：**NO-GO（按当前描述不得作为 E4 的决定性诊断镜像）**

## 审查范围与证据边界

本次只审查设计和现存静态证据；没有运行 adb/fastboot、构建或启动镜像，也没有修改设备或执行 Git 操作。审查时 `phase2-ufs-e4f-reserve5-20261130/source/` 与 `tools/` 为空，故 E4f logger 的具体 syscall 错误处理、记录格式和 fork/exec 实现尚不能逐行确认。结论针对交办描述的“预载 modules.load、等待 sdf17、fork `/dev/kmsg` logger 写入 reserve5 末 2 MiB、exec `/init.stock`”设计。

## 结论表

| 项目 | 判定 | 结论 |
|---|---|---|
| 1. reserve5 几何 | **PASS（已知 OPLUS 区域）/ FAIL（完整保留范围尚未证实）** | 62–64 MiB 与现有 UEFI/kernel_log 头和 OPLUS 八个 2 MiB 槽不重叠；仍需把可覆盖范围限定为该专用尾区，并核对 preimage 与其他写入者。 |
| 2. PID 1 / exec / mount | **PASS（满足条件）** | PID 1 直接 `execve` 会保留 PID；argv0 `/init` 且不带 stage 参数可进入 first-stage。wrapper 已挂载的 `/proc` 必须在 exec 前卸载；logger 必须提前打开所需 fd。 |
| 3. `/dev/kmsg` 与写入 | **FAIL（目前设计证据不足）** | 多 reader 可并行，但要显式处理 EAGAIN、EPIPE/序号缺口、记录分片及写盘短写；userspace 写盘不能保证 panic/hang/watchdog 前最后一段落盘。 |
| 4. 模块预载 | **FAIL（改变待测路径）** | 在 stock init 前加载全部 50 个模块，会把 stock init 的模块装载与设备探测移出被测路径，无法再将结果归因于原始 E4。qcom-scm 首位仅在参数和模块字节完全匹配时合理。 |
| 5. 失败路径 / marker | **FAIL** | reserve5 不可用、open/write 失败或 fork 失败时，没有独立持久证据证明日志器启动或失败原因。 |
| 6. logger 类型与下一步 | **FAIL（当前设计）** | userspace logger 可补充捕获 stock init 日志，但不应独自承担内核崩溃取证。现有 donor 5.15 OPLUS writer 尚不可交付/加载；先修设计并补齐源码审查，无需现在升级 Devin Opus 5.5。 |

## 1. reserve5 区域：已知几何通过，完整所有权未证实

目标分区在既有证据中为 `oplusreserve5 -> sdf17`，容量为 64 MiB。donor OPLUS writer 定义 `UEFI_HEAD_OFFSET=0`、`KERNEL_HEAD_OFFSET=4 MiB`、4 KiB header block、每槽 512×4096 = 2 MiB、8 槽。写槽公式为：

```text
4 MiB + 4 KiB + (bootcount % 8) × 2 MiB
```

故已知 kernel_log 槽区结束于 `20 MiB + 4 KiB`，与建议实验区 `[62 MiB, 64 MiB)` 不相交。源注释把 `0–4 MiB` 留给 UEFI log；UEFI header 在 offset 0。基于这份 donor writer，62 MiB 起点与 4 KiB 写块对齐，是可用的实验边界。既往 `init_resv.c` 曾在 63 MiB 写过一个 4 KiB 报告，但那只能证明旧实验曾选择该处，不能证明所有 OPLUS/UEFI/userspace 写入者都不会使用尾区。

**推荐边界：**仅使用分区相对 offset `0x03E00000`（62 MiB），长度 `0x00200000`（2 MiB），最大结束 offset `0x04000000`（64 MiB）；每次底层写都用 4096 字节对齐的 offset/长度。设备打开后应以 `BLKGETSIZE64` 再确认容量至少 64 MiB；禁止初始化时清零整块分区或写 offset 62 MiB 之前的数据。启动前保留只读 64 MiB preimage/hash，启动后保留 postimage/hash，以 byte-level diff 确认改动仅在 `[62,64) MiB`。

**未证实边界：**本次检索和输入材料没有完整枚举所有 OPLUS userspace/UEFI 的 reserve5 写入者。因此不能写成“整个尾区已由所有组件正式保留”。E4f 必须把 2 MiB 尾区作为单独实验区，并把严格的 pre/post 限区校验作为验收条件。

参考：[`oplus_kmsg_wb.c`](../reserve5-writer-offline/source/oplus_kmsg_wb.c#L38) 的常量、槽选择和 offset；[`init_resv.c`](../exp-boot1/init_resv.c#L54) 的旧 sdf17/63 MiB 单次写入路径；[`PROGRESS.md`](../PROGRESS.md#L1173) 的历史说明。

## 2. PID 1、argv 与 mount 切换

- Linux `execve()` 替换当前进程映像，不创建新 PID。因此如果 wrapper 本身是内核启动的 PID 1 并直接 `execve("/init.stock", {"/init", NULL}, envp)`，stock init 仍是 PID 1。不要额外传 `selinux_setup`、`second_stage` 等 stage 参数；stock init 应从 first-stage 入口开始。
- Android 12 AOSP first-stage 初始化序列不要求 argv0 对应磁盘上的可执行文件名；它依赖 init 的常规入口，之后自己以 `argv={"/system/bin/init", "selinux_setup"}` exec 第二阶段。PID 1 身份由直接 exec 保留。
- mount 是关键阻断点。wrapper 为读取 `/proc/partitions` 而 mount `/proc` 后，必须在 exec 前成功 `umount2("/proc", 0)`。Android 12 first-stage 会重新 mount `/proc`，而且把 mount 错误累积为致命启动错误。若 wrapper 也 mount 了 `/sys`，同样要确保 stock init 重 mount 前已卸载。不要先把 `/proc` 设为不可卸载的 shared mount。
- stock first-stage 会把 `/dev` 覆盖为 tmpfs，再创建自己的 `/dev/kmsg`。logger 应在 exec 前先打开 `/dev/kmsg` reader，并确保该 fd 不带 `FD_CLOEXEC`（logger child 不 exec）；挂载切换不会使已打开的 char fd 失效。若 reserve5 block fd 在 exec 前已可用，也可预开并保留；若按下文移除全模块预载，则应让 child 等 stock init 创建设备节点后再打开 block fd。不能在新 `/dev` 上继续依赖旧节点路径。
- `/proc` 卸载后 logger 不应再依赖 `/proc/partitions` 轮询。可以在 exec 前准备好分区 major/minor，但不要因“已经 mknod”就假设 stock init 重建 `/dev` 后旧节点仍可见。

按上述条件，PID/exec 机制本身是 **PASS**；当前描述没有交代 proc 卸载、fd 生命周期和 `/dev` 重建，因此实现审查前仍不能判定整项完成。Android 12 参考：[AOSP `first_stage_init.cpp`](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r31/init/first_stage_init.cpp#187)（first-stage mount、错误检查和第二阶段 exec）。

## 3. `/dev/kmsg` 捕获与 block 写盘

Linux `/dev/kmsg` 使用每个打开句柄独立的读取位置；多个 reader 不会互相消费掉对方的记录。因此 stock init 后续自己的 kmsg reader 不会把 logger 的记录“抢走”。新打开的 reader 首次读取从当时 printk ring buffer 的第一条记录开始；所以若日志器在 exec stock init 前打开且 ring 尚未覆盖，可读到更早的 kernel/module/initramfs 日志。它无法追回打开前已被 printk ring 覆盖的内容。

必须正确处理以下行为，否则输出可能静默缺段：

1. 用 `O_NONBLOCK` 时，空队列的 `read()` 返回 `EAGAIN`，这是正常等待，不是 EOF/退出。也可用 poll；任一方式都要持续 drain。
2. ring 覆盖未读取记录时，后续 `read()` 返回 `EPIPE` 并跳到当前最早记录。`/dev/kmsg` 记录带 64 位 seq，应在磁盘格式保留 seq、boot 标识和丢失计数；检测到 EPIPE/seq gap 要写入显式 LOST marker，不能把缺口伪装成连续日志。
3. 每次 read 返回一条完整记录，但一条日志可能有 continuation/fragments；需保留原始记录头、序号和 fragment flags，避免把相邻记录错误拼成一条。read buffer 应足以接收单条最大记录，并对 `EINTR`、`EINVAL`、`EPIPE` 和非预期 errno 分别记录。
4. pwrite 只写 4096 字节倍数，offset 从 62 MiB 起也按 4096 对齐。实现必须循环处理短写/`EINTR`，每块写完验证返回值；`fsync`/`fdatasync` 错误必须被记录。长度前缀只保护解析边界，不自动保证底层扇区写入原子或已到 UFS 非易失介质。
5. 2 MiB 只能容纳有限日志。若每个记录占一个 4 KiB block，最多 512 条记录，很容易溢出；应在 4 KiB block 内紧凑打包多条记录，支持跨块记录/分片，并用单调序号、长度、CRC 和提交字段识别完整块。采用固定长度环形区时须保留 head/tail/overrun 计数，不能简单从头覆盖而丢失日志新旧顺序。

**能否捕获 stock init 的失败文本：**若 logger 已打开 kmsg reader、持续 drain，UFS 已可写且没有过早 ring 覆盖，它足以持久化 stock init 写进 printk 的错误行，包括 module loader 的 fatal 信息。这是有条件的 best-effort，不是已验证保证。

**panic/hang/watchdog 边界：**用户进程无法在 CPU/调度停止后继续 drain，也无法确保最后一批已 pwrite 数据已越过 UFS cache。panic、总线 hang、硬复位和 watchdog 都可能丢失 ring 尾部、logger 缓冲区或未完成块。`fsync` 减少窗口但不能令这个方案成为 panic-safe writer。既有 run 2 也说明 stock 4.19 会重新 attach 与 5.15 共址的 ramoops 区域，导致其后 pstore 空不能判定 E4 是否产生了 crash log。

参考：[Linux 5.16 `/dev/kmsg` ABI](https://www.kernel.org/doc/html/v5.16/admin-guide/abi-testing.html#symbols-under-dev-kmsg)（多 reader、首次 read、EAGAIN/EPIPE 和 seq）；[`RUN2-INCONCLUSIVE.md`](../phase2-ufs-e4-run-20261130/RUN2-INCONCLUSIVE.md#L56)（ramoops 重叠和证据局限）。

## 4. modules.load 预载与 qcom-scm

E4 静态报告确认 pinned first-stage cpio 实际有 **50 个**非 fx3kmsg 模块，`modules.load` 也是 50 项，首项 `qcom-scm.ko`；候选参数含 `qcom-scm.download_mode=0`、`diag_skip_dload_query=1` 和 `diag_skip_kexec_poweroff_actions=1`。报告同时明确 stock init 下的 strict 装载路径还没有实测，13 个模块的 vermagic 与 kernel banner 有差异。不要把 E4f 描述成“49 modules”。

Android 12 libmodprobe 对 `finit_module()` 的 `EEXIST` 明确按“module already loaded”成功处理；因此重复项本身不是必然的 strict-loader 致命错误。strict 模式仍会在真实加载失败时停止，不能把“多数模块之前成功”当作 stock init 会继续的保证。qcom-scm 首位符合当前 modules.load 约定，也能在依赖它的模块之前加载；但 wrapper 使用裸 `finit_module()` 时，必须把三个安全参数明确拼入该次 syscall 的参数字符串。仅把 token 留在 kernel cmdline 不等于每次手动 `finit_module()` 都会自动读取这些参数。必须从同一 E4 cmdline 和精确模块文件导出参数、顺序及 SHA256，确保先载入的 qcom-scm 与 stock init 预期一致。

**主要问题是实验混杂：**先于 stock init 加载全部 50 个模块，就把模块插入顺序、参数来源、模块依赖重试、probe 时机以及 UFS/USB/PMIC 设备探测全部提前。即使每项最后都返回成功，加载时序本身也可能触发或绕过原 E4 故障。若 E4 故障正发生在 stock init 的 strict `modules.load`，本 logger 会在故障前替 stock init 做完它，改变被观测对象。qcom-scm first 对加载约束合理，但**不能抵消**整组预载产生的因果混杂。

**必须改为：**先 fork logger 并开始 drain kmsg，再直接 exec stock init，让 stock init 保持原模块列表/顺序/参数/strict 行为。logger 在 child 中等待 stock first-stage 建立 sdf17 可见节点，出现后打开 reserve5、写入 RAM backlog 和 live stream。不要预载非 UFS 模块。若必须预先让 UFS 可写，只能把精确的 UFS host/PHY/crypto 依赖闭包作为单独、有意的诊断变量；这样的 run 不能再宣称复现 stock init 原模块加载路径。该闭包及“只预载 UFS”均需要独立记录和审核。

参考：[`phase2-ufs-e4-20261130/REPORT.md`](../phase2-ufs-e4-20261130/REPORT.md#L21)（模块数、首项和静态边界）；AOSP [first-stage loader](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r31/init/first_stage_init.cpp#130) 与 [Android 12 libmodprobe `EEXIST`](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r10/libmodprobe/libmodprobe_ext.cpp#39)。

## 5. 失败路径与可见 marker

当前描述下有以下不可判别结果：

| 失败 | 当前可见性 | 必须行为 |
|---|---|---|
| sdf17 未出现 | 最多写进易失 `/dev/kmsg`；随 reset 丢失 | logger 继续保留 RAM 环形 backlog；写入明确 `SDF17_TIMEOUT`/major-minor/耗时信息。若最终无介质，报告该 run 无持久日志，不能当“无错误”。 |
| reserve5 open/pwrite/fsync 失败 | 错误可能只在易失 kmsg；postimage 不变看不出 logger 是否启动 | 每个返回码、偏移和已成功字节数写到自身 RAM ring 与 `/dev/kmsg`；检查所有 syscall。不能通过写入 OPLUS header 区来“证明失败”。 |
| logger fork 失败 | 没有异步 reader，exec 后只有内核 ring | fork 失败时先在可用 reserve5 尾区同步提交单页 `FORK_FAIL`，再按设计决定 exec；若介质未就绪则明确记录为无持久证据。 |
| `/init.stock` exec 失败 | PID 1 若继续循环/退出，启动会变成另一个故障 | 记录 `EXEC_FAIL errno` 到已打开的备用 reserve5 fd；不要返回普通用户态、不应伪称 stock init 已运行。 |
| logger 被终止或卡在 UFS write | 没有心跳或终止状态；数据可能停在上一个成功 flush | 每个已提交 block 带 seq/time；由 wrapper 预写 `LOGGER_ARMED`，exec 前写 `EXEC_STOCK_INIT`，并预留 `LOGGER_STOP/ERR` 仅作为可选终止记录。用离线 parser 区分“没有日志”和“日志器没存活”。 |

`EXEC_STOCK_INIT`/`LOGGER_ARMED` 都只能证明某一时间点尝试发生，不能证明 stock init 运行或 logger 存活到复位。每条 marker 需包含本次实验 magic、镜像/boot 标识、时间/递增序号及 CRC；已有 63 MiB 旧实验文本可能存在，postimage 必须按 pre/post byte diff 识别当前记录，不能用裸字符串搜索宣称同次启动。

## 6. 与 OPLUS kernel writer 比较及确切下一步

| 能力 | userspace `/dev/kmsg` child | OPLUS kernel `oplus_kmsg_wb` |
|---|---|---|
| 启动前读取 kmsg buffer | 可以在 stock init exec 前打开并从当时 ring 起点 drain；受 ring 覆盖影响 | kernel thread 可由 initcall 启动；当前 donor 是 `late_initcall` 线程 |
| 多 reader | 支持独立 reader | 使用 `kmsg_dump_get_line` iterator |
| sync 与写入节奏 | 完全取决于 child 实现 | 已知 donor 每 500 ms poll/write，并以同步 I/O 持久化 |
| 不改 stock modules.load 路径 | 可以，若 logger 不预载模块并在 sdf17 出现后打开 | 可做到，但仍需 UFS/partition 可用、writer 可加载和 ABI 闭包 |
| panic/hard hang 保证 | 没有 | 当前 donor 也是周期线程，不是 panic dumper；不能保证最后一次 kmsg 或 panic stack |
| E4 可交付状态 | 尚无 E4f source 可审 | 离线报告尚未产出可加载 `.ko`，Phoenix/project 导入未解析；UFS/DT链也未运行时验证 |

kernel writer 在“内核最早期自动持久化”上更合适，但当前 donor 不能直接用于 E4：离线报告记录 4 个未解析强 Phoenix/project 符号和 1 个弱符号的无条件 CALL26，严格 modpost 未产出可交付 `.ko`；E4 镜像也没有已经验证的 5.15 writer 集成。不要把 donor C 源存在等同于 writer 能在 E4 内加载。反过来，当前 OPLUS worker 本身也不是 panic callback，所以仅把它换成 kernel thread 并不会解决硬 hang/看门狗前的最后尾日志。

**准确的下一步（先离线，不启动设备）：**

1. 补齐 `phase2-ufs-e4f-reserve5-20261130/source/` 内真实 wrapper/logger 源码及构建 provenance；目前该目录为空，故本审查尚无实现可批准。
2. 删除“预载全部 50 个模块”。wrapper 在 fork 前准备 `/dev/kmsg` reader；child 立刻 drain 到内存环形缓冲，parent 在完成必要 pre-exec marker 后直接 exec 原 `/init.stock`。child 不使用 PID 1 的 fd 0/1/2，也不能污染 init 的标准输出。
3. child 等 stock first-stage 创建设备节点并加载出 UFS 后再 open sdf17、校验 64 MiB 容量，然后把 RAM backlog 和 live records 写进 62–64 MiB 自有环形格式。这样保留 stock init 的模块加载行为；若故障早于 UFS 出现，则将该 run 标为“无 reserve5 持久通道”，不得从无记录推断无日志。
4. 修正 proc 生命周期：先用 `/proc/partitions` 得到设备信息后，在 exec stock init 前卸载 `/proc`；不要提前 mount `/sys`；让 stock first-stage 自己重建 `/dev`、`/proc`、`/sys`。日志 child 所需的 `/dev/kmsg` fd 要在 mount 切换前打开，reserve5 fd 在新节点出现后再打开。
5. 实现块级长度/CRC/提交字段、seq gap/EPIPE/短写/EINTR/fsync 错误记录、2 MiB 满区策略和 host parser；先做 host-only 格式验证与源码静态审查。若目标要求保存 kernel panic/hang 最后尾段，再单独立项接入可加载 ABI 闭包的 kernel dumper 或验证与 stock 后续 boot 不冲突的非重叠 pstore/持久区。

**升级判断：**目前不需要 Devin Opus 5.5/root-cause escalation。阻断点是明确的架构变量和缺失源码，可以由当前实现者按上述约束修正后提交 review。若后续只在“不预载全部模块、stock init 原路径不变”的前提下仍无法捕获，且离线分析发现 `exec`/logger 生命周期或 UFS writer ABI 存在深层冲突，再考虑授权更高成本的根因分析。任何设备运行仍必须沿用单独的设备身份、preimage、限区写入和一次性授权流程。

## 审查引用

- [E4 first-stage 离线报告](../phase2-ufs-e4-20261130/REPORT.md)
- [E4 run 2 未决证据报告](../phase2-ufs-e4-run-20261130/RUN2-INCONCLUSIVE.md)
- [OPLUS writer 离线报告](../reserve5-writer-offline/report.md)
- [donor 5.15 writer source](../reserve5-writer-offline/source/oplus_kmsg_wb.c)
- [stock 4.19 writer source](../reserve5-writer-offline/source/stock4.19-oplus_kmsg_wb.c)
- [旧 reserve5 init source](../exp-boot1/init_resv.c)
- [旧 FunctionFS init source](../exp-boot1/init_ffsexfil.c)
- [reserve5 历史](../PROGRESS.md)
- [Android 12 AOSP first-stage init](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r31/init/first_stage_init.cpp)
- [Android 12 AOSP libmodprobe](https://android.googlesource.com/platform/system/core/%2B/refs/tags/android-12.0.0_r10/libmodprobe/libmodprobe_ext.cpp)
- [Linux 5.16 `/dev/kmsg` ABI](https://www.kernel.org/doc/html/v5.16/admin-guide/abi-testing.html#symbols-under-dev-kmsg)
