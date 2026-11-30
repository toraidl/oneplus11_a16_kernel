# Find X3 · Linux 5.15 Android 首阶段取证计划

2026-12-01，PEDM00 / OP4E5D / kona。**当前决定：保持 STOP，只做离线工作。** 下列“已证”指文件、字节或实现层面的核验，“已观察”指已有采集中的事件，“推断”指可由新证据推翻的解释，“待测”指未来实验。所有门槛、时限与工时均为建议。

## 1. 先把哪一个未知数消掉

**建议先做主机执行门，再取 run1 恢复后的只读现场；默认先做可观测的 E2c 隔离写测，E4g 有条件保留，E4f-r2 最后。** 不直接启动现有修复镜像。主机实验不消耗手机启动次数，能直接观察 PID1 是否成功 exec。E4g 若只有“回到 stock”一个信号，每次都要现场人员承担再次失联的代价，所得证据却不能区分早期 panic 和 stock init 退出。UFS 隔离实验能在同一轮内回答目标分区身份、写入、回读、返回 stock 四个问题。

| 状态 | 证据与边界 |
|---|---|
| 已观察 · E4 | run1 的 harness 在 handoff 时误发过 reboot；run2 没有该干扰，fastboot 消失后约 28 秒回到 stock 4.19。两轮均无 5.15 首阶段记录。run2 的 metadata mount count 799→801，跨越实验与 stock 两段，不能定位写者。**“E4 已运行 stock init 且 init 失败”仍是推断。** [run1](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-run-20261130/INCONCLUSIVE-RUN1.md) · [run2](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-run-20261130/RUN2-INCONCLUSIVE.md) |
| 已观察 · E4f run1 | 旧镜像 `27a2eb7a…` 临时启动返回 OKAY，11 月 30 日 22:06:47 离开 fastboot，8 分钟以上无 USB、ADB、FFS、fastboot 或 EDL；22:14:45 记录 PARTIAL 和 STOP。host 没有发 flash/erase/format；guest 是否写盘尚待 postimage。 [原始摘要](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/ufs-e4f-run1/summary.json) |
| 已证 / 推断 · 死锁 | 旧 ELF 以两个 64 位 long 接收内核写的两个 32 位 fd；旧指令与主机 ABI 复现支持“真正写端未关，parent 读不到 ack/EOF”。具体栈值、PID1 在手机上的 PC、stock init 是否从未运行均未观测。Opus 的约 90% 是主观排序。内核 panic_timeout=-1 对已经发生的 panic 可立即复位；等待 pipe 本身不会触发 panic，且未配置 QCOM WDT。 [反汇编、复现与配置](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-hang-opus-20261130/ANALYSIS.md) |
| 已证 / 待测 · 修复包 | 本次从实际 boot image 解包复核，镜像 53,633,024 B，SHA-256 `2b0a0255061df1613b1ae667cd56b3c2375c17e0e749f48985b6f24561b9cba6`；内嵌 wrapper 21,280 B，`a65d825b…`；内嵌 stock init 2,263,824 B，`8773fd85…`。当前详细审计记录 22/22、两次重建相同。顶层 evidence.json 仍写 21/21、旧 CPIO/源码哈希和旧 wrapper 长度；RUNBOOK 第 97 行的 parser 路径漏了日期。需先校正运行表单，当前包没有实机执行证据。[详细审计](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/candidate/evidence/static-checks.json) · [旧字段](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/evidence.json) |
| 已观察 / 待测 · UFS | E1 汇总称 sdf 是无分区的 8 MB LUN；partnames2 原始 FFS 第 1984 行、E2c 第 1976 行实际均出现 sdf1…sdf18，E2c 时间为 18.977180 s。E2c 的自制 ADB 有 echo 回执。LUN 名称有冲突，且枚举不能证明 PARTNAME、容量或可写，必须在**本次**启动绑定身份。[E1 汇总](/home/bruce/kernel_build/fx3_device_analysis/review-ufs-avb-20261130/E1-PARTNAME-RESULT.md) · [E2c 原始采集](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/ffs-capture.bin) · [ADB 回执](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/host-adb.log) |
| 已证 / 待测 · 观测盲区 | E4d 只构建，未上机。stock 4.19 与 E4 使用相同 ramoops 区，历史空 pstore 无法排除 5.15 panic；stock 已知可经 reserve5 取日志。5.15 donor writer 有 ABI/符号依赖且写 Phoenix 原生区，与本轮尾区合同不符。若 50 项 strict module list 在末项 UFS 前终止，尾区 logger 无法保存故障。[E4d](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4d-fx3kmsg-20261130/REPORT.md) · [writer 审查](/home/bruce/kernel_build/fx3_device_analysis/reserve5-writer-offline/report.md) |

## 2. 恢复后先保什么、如何分流

**取证优先于解锁 STOP。** 仅在用户可现场恢复、同意只读取证时操作。先记人工操作及是否经过 recovery、屏幕与 USB 时间线。首个正常 stock boot 核对 USB serial `7f95dee9`、PEDM00 / OP4E5D / kona、4.19.325-perf+ #155、build `C.3601857-f47121-f4775e`、slot 属性实值（历史为空）、正常模式与 boot_completed。将完整 sdf17（67,108,864 B）与同 boot 的原始 `/proc/boot_dmesg` 直接流到 host，记采集前后 boot_id、时间、退出码、长度、SHA-256；保留已出现的 reset reason、pstore。避免额外启动和手机临时文件。

| 恢复后观察 | 可得结论 / 仍未知 | 下一动作 |
|---|---|---|
| A. stock 身份正常，尾区逐字节等于 run1 pre | 已恢复，结果与 PID1 死锁相容；早期崩溃或未建持久通道也会有同一结果。 | 封存原件，先做下述窄差异验证；继续主机执行门。仅凭空尾区不能给 E4 首阶段分类。 |
| B. 尾区有新 E4f 数据 | 相对 pre 有新块，并通过本代 header/CRC/commit/seq/boot_magic、5.15 来源和当次时间链校验，才支持 logger 确实落盘；这反驳“run1 没有 UFS 写”。child 可在 parent 等待时运行；`EXEC_STOCK_INIT` 只是调用前标记。同次 `init first stage started!` 才能直接反驳“从未进入 stock init”。 | 查第一条明确失败、最后一个成功阶段及丢包数；若已取得可归因的 stock-init 故障，直接分析该故障，可省后续探索性开机。CRC 坏或仅有旧 63 MiB 的 `FX3_515_RESERVE5_PROBE` 则按未知处理。 |
| C. bootcount/slot 偏移 | 对 run1 的冻结 pre=1650，只有一次 stock writer 启动才预期 1651/slot 3。计数属于 stock writer，不能据此推定多跑了一次 5.15。 | 用实际 pre/post 的 PHOENIX2.0 header、各 slot 的 count、log number、kernel、sidecar 重建次序；若 Δ≠1 或 sidecar 不匹配，窄验收失败。保留多 boot 描述，未来单独冻结新 pre；禁止改期望值给 run1 补 PASS。 |
| D. 无正常 stock / 只回 fastboot、recovery 或仍无 USB | stock 回退未验收；USB 沉默不足以诊断存储损坏、掉电或 PID1。 | 停止实验启动。等人在现场按机型已确认的恢复流程选择正常系统；一次获准恢复仍失败则保留屏幕/枚举记录，请用户决定维修路径。无自动重试、EDL 或写分区恢复。 |
| E. 其他区变化、额外 writer 或只有 Stop 下界 | 完整性或写者归属不明；不能直接归罪 E4f，也不能宣称限区成功。 | 按地址保存所有 diff、pre/post 哈希及 sidecar；查 UEFI、其他槽、stock writer 生命周期。保持 STOP，若需严格证明，设计同 boot 无 OPLUS writer 收割；已发生的 stock 写不能事后消除。 |

**字节验收。** 用 [reserve5_analyze.py](/home/bruce/kernel_build/fx3_device_analysis/reserve5-tools/reserve5_analyze.py) 绑定这一 boot 的 sidecar。恰好一次 stock writer 启动时，只允许 40 B header `[0x400000,0x400028)`、一个 `0x401000+(post_count%8)×0x200000` 起的槽至同 boot 最终 writer 上界，以及 `[0x3e00000,0x4000000)`。最终界必须有唯一匹配的 Finish、`upper_bound_is_final_writer_bound=true` 且未越槽；单独 Stop 只给下界。运行 [窄差异校验器](/home/bruce/kernel_build/fx3_device_analysis/review-reserve5-ownership-20261130/validate_relaxed_diff.py) 要求 rc=0 且 valid=true，再用[实际存在的尾区 parser](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/tools/parse_reserve5_log.py)独立判码。区域合规、通道成功、取得首阶段故障是三个不同结果。严格 tail-only 要求从 pre 到 post 之间没有 stock/OPLUS writer，优先在实验当次取 post；已有 stock boot 后再启动无 writer reader 无法满足这点。[所有权复核](/home/bruce/kernel_build/fx3_device_analysis/review-reserve5-ownership-20261130/FOLLOWUP.md)

## 3. 启动前硬门（逐项留证）

- [ ] **H0 主机行为。** 在隔离 AArch64 VM 的假 root 运行从最终镜像解出的原样 ELF，PID namespace 中为 PID1；假 kmsg、假块后端、静态假 `/init.stock`。隔离真实设备与宿主 reboot，外层硬超时杀整个 VM/进程组。先用旧 ABI 复现作红对照，再测修复版。替身以 exec 后 token、相同 PID 和 fd 表证明转交；仅有调用前 marker 不通过。原生 x86 shim 可作排错，不能代替最终 ELF。
- [ ] **H1 超时与 fd。** 预置 0/1/2 全开、全闭和部分关闭。正常 ack 后 ≤0.5 s exec；延迟/无 ack、EOF、kmsg 缺失、pipe/clone 失败在 1 s ack 预算 + 0.5 s 调度余量内转交（以 guest 单调时钟计）。注入 fcntl/clock_gettime/dup3 失败、重复 EINTR、无效 null；失败必须在预算内转交或安全终止，禁止错误 fd 写。成功转交时 0/1/2 对应 null，无 pipe/kmsg/块 fd 泄漏，块 pwrite 从不落在 0–2。exec 失败必须记录 errno 并观察到 guest 重启或退出路径。当前实现忽略 F_SETFL 与 dup3 返回值，EINTR 分支跳过截止检查；“有 1 s 常量”不足以通过。建议在 pipe2 原子设置 NONBLOCK/CLOEXEC，并给重试次数设上限。[现有实现](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c)
- [ ] **H2 写行为。** 最终 writer 对 PARTNAME=oplusreserve5、分区父设备/起始扇区、块类型、major:minor、容量恰 64 MiB 交叉核验；若与预期 sdf17 不同，记录真实映射并退出，不临时替换路径。当前实现仅查 sdf17/设备号及容量 ≥64 MiB。用填有哨兵的假盘记录每个 open/pwrite/fsync，错标签、同名错盘、错几何、节点替换均为零写。模拟短写、EINTR、EIO、首末页、容量耗尽与块/header 间中断；验收全盘 diff、恢复到最后有效提交或明确报损坏、冻结后零进一步写。E4g 的 RAM 模式须独立证实没有任何块写调用。
- [ ] **H3 产物和表单。** 同一组冻结输入重建两次，解实际启动镜像回读 kernel、DTB、cmdline、CPIO、wrapper 与 stock init、两个 fstab、AVB 文件、50 个模块及顺序。以[当前校验清单](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4f-reserve5-20261130/SHA256SUMS)与 E4 [输入报告](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-20261130/REPORT.md)为基线；新方案逐一解释差异，重新锁定完整 hash。修正顶层摘要与 parser 路径，模拟运行完整验收表，拒绝缺文件、破损 post 或非零退出码。
- [ ] **H4 现场授权与回退。** 保存原始 STOP 与 run1 证据。仅在用户明确决定如何处理 STOP、批准一个指定 hash 的一次临时启动及相应写入量、人员在场可恢复后放行；不允许脚本清 STOP 或自动推进下一级。核对 serial/USB 物理端口（E2c 自制 ADB 为 FX3ADB0001）、model、SoC、build、slot、供电和 stock 正常启动条件。每轮紧邻启动重新只读采集完整 pre 与 sidecar，核对冻结副本 hash；run1 基线为 `2f07fb4ead8ca0cddac32462885844c3a4815465c9ae1cdc8003502a6f5a4449`，今后每轮另算。约定恢复动作、单次观察上限（建议 480 s）及何时停止。意外 reset、SMMU fault、写错、断联超时立即封存；无补跑、清尾、备份回写、刷写、擦除、格式化或 EDL。
- [ ] **H5 stock init 的实际写边界。** 当前授权禁止写 metadata/super/userdata/vbmeta。stock fstab 的 metadata 有 `check,formattable`，正常挂载也可能写；只给 logger 加白名单不能限制 stock init。E4g/E4f-r2 若保持原 stock 流程，必须先有经过验证、覆盖实验全程的块层写保护，或由用户另行明确改变写入边界；两者均缺时暂缓这两级，仍可推进无挂载的隔离实验。写保护自身须作为独立基线，保护触发只能诊断该受限环境；正常 stock 回退的系统自身写入也要在运行约定中说明。[实测差异](/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-run-20261130/RUN2-INCONCLUSIVE.md) · [stock 阶段与 fstab](/home/bruce/kernel_build/fx3_device_analysis/track-a-firststage-20261130/report.md)

## 4. 条件实验阶梯

每一级设备实验独立授权，均执行 H4。每次结束要验证同机正常 stock 身份及 boot_completed，保存原始结果，保留下一轮 STOP 决策；超时按 §2-D 人工恢复。回退指回到原有 stock 启动路径，无分区回写。

| 级别及唯一变量 | 目的、输入与精确通过条件 | 可证伪的判断 / 失败去向 |
|---|---|---|
| **U：首选设备实验**。以 E2c custom-init/ADB/FFS（实跑 hash 与当前文件均为 48ea0ccb…d5be156f，[启动清单](/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-ufs-e2c-20261130/execution-started.json)）为对照，唯一增量为一次定界写探针；保留原驱动顺序和回退窗口。 | H0–H4 的适用项通过，无分区挂载。先在 host 用既有传输协议演练 64 MiB 原始流及超时；历史 ADB echo 只证明命令通路。先在本 boot 建立可工作的 ADB、身份映射和全盘 pre；仅授权写一次位于 `[0x3fff000,0x4000000)` 的末页。用预注册 run nonce、pre 哈希和 CRC 构造 4096 B；一次定偏 pwrite=4096、fsync=0，关闭重开核读回。留存同 boot 全盘 post，**只有该页可变且整页等于预期**；回 stock 后仍读得该页并满足窄差异。全部满足才接受本路径一次写入及持久性。 | ADB 未就绪、映射不唯一、pre 不符则零写退出；断联、超时、I/O 错、差异越界即 STOP。U 失败否定“现有 custom-init 写路径已就绪”，不能推定 stock init 失败。读回只在同 boot 成功则持久性待证。 |
| **G：按需 E4g**。以 E4 为对照，只加入通过 H0/H1 的 wrapper + RAM-only child；相对 r2 关闭同一 logger 的盘后端。 | 在 H5 解决后，当需要量化 wrapper 对返回路径的影响，或修复后仍怀疑硬件上转交时执行。镜像与 E4 的 kernel/DTB/cmdline/stock 元素相同。可接受“返回行为复现”的条件是单次 handoff 后，观察窗内自行回到同机正常 stock，host 全程没有发 reboot，reserve5 尾区逐字节保持；记录延迟并与 28 s 参考比较。若已有独立实时通道，须另见同代 5.15 的 stock-init 首阶段签名才接受已执行。 | 再次无 USB/不回 stock 即表明修 ABI 不足以保证该环境恢复，转可见通道。只有回 stock 则 exec 仍未知。若 H0/H1、U 均过且只能观测回 stock，可申请跳过 G；旧 run1 已取得同次 stock-init 正证据时也可省 G。 |
| **F：E4f-r2**。以 G 的同一父进程、RAM ring、冻结规则和输入为对照，仅启用经 U 验证的持久后端。 | H0–H5 全过。把批量、刷盘和冻结策略在 host 先定版；不用上机顺带改 UFS flags、模块、DTB 或 fstab。发现目标后小批提交，块先于 header；满即冻结保首阶段，遇 fatal/切根/时限时尽力提交并关闭，记录丢失计数。一次临时启动后验 §2 窄差异，tail 至少一块已提交、CRC/boot_magic/seq 一致、当轮身份可归属、LOGGER_READY 和 RESV5_OPEN_OK。**取得 stock 日志**还要求同次 5.15 与明确 init 输出；**定位根因**还要求首个明确 fatal/errno 与相邻因果链，报告缺口。 | U 通过而 F 无有效 tail，说明可观测 custom-init 结果不能迁移到 stock 时序。查 sdf17 出现时刻、child 存活及 switch_root 对路径的影响；禁止用空盘把故障归到 AVB。G 通过而 F 又挂则提高写路径/时序的嫌疑，不能单凭一次差异定因。 |

**备选取证。** 若 U 看不到目标，先在同一 ADB 可见阶段只读导出全部 LUN/partition uevent、kmsg 与设备树路径；不选择大小相近的其他设备写入。若首阶段早于 UFS 结束，可单独设计只导出 RAM ring 的 USB/FFS 观察镜像，以 host 收到当轮标记和连续日志作为通过条件；其 USB 初始化会改变时序，E2c 成功不能替代 E4 验证。若已见 switch_root/second stage，才考虑由后段进程接手同 boot RAM backlog，并以一次准许的晚刷盘验证；在此之前 reset 会丢掉全部 RAM。缺日志时先换观测点。已有日志则按模块 strict 首错 → UFS/by-name → metadata/dm-linear → AVB/挂载 → switch_root 的最远已证阶段定位，保留现有 flags=3 基线。[阶段矩阵](/home/bruce/kernel_build/fx3_device_analysis/review-e4f-log-matrix-20261130/MATRIX.md)

## 5. 风险与近两日安排

| 风险 | 可能性 / 后果（判断） | 控制措施 |
|---|---|---|
| 再次无自动复位、现场无人 | 中 / 高 | H0/H1 及现场回退；无人时零设备实验，超时封存。 |
| reserve5 错盘、越界或其他 writer 冲突 | 中 / 极高 | PARTNAME+设备号+几何，假盘故障注入，同 boot 全盘 diff；所有权未闭环时阻断下一写。 |
| stock 回退失败或误入 recovery | 中 / 高 | 一次临时 boot，正常 stock 身份验收；现场恢复失败交用户决定，不用镜像覆盖。 |
| STOP 被误清、候选被重复启动 | 低 / 高 | 首先核验原始 STOP；启动数和 hash 绑定单次授权，runner 无自动清理/重试。 |
| 无盘后记录被误判为 init/AVB 失败 | 高 / 高 | 分别报告捕获条件、最后阳性阶段和证据缺口；查旧数据、代号与丢失记录。 |
| stock fstab 越过授权边界 | 首阶段走到挂载时高 / 高 | H5；优先 U，独立写保护验证前不运行原 stock 首阶段方案。 |

| 优先级 | 接下来 24–48 小时的离线工作 | 估算 |
|---|---|---|
| 1 | 核对/生成单一 manifest 与运行表单；用既有 pre、合成单槽/多槽 post 演练采集分析顺序，校验 parser 路径、退出码与 STOP 拒绝路径。 | 1–2 小时 |
| 2 | 实现隔离的最终 ELF 执行夹具，重现旧 ABI 红例；注入 H1 故障，记录待修分支和修复后的逐项绿例。 | 3–6 小时 |
| 3 | 从 E2c 原始 FFS 整理 LUN 时间线，设计基于身份的单页探针及同 boot 全量收割；完成假盘越界、断写、错盘、冻结模拟。 | 3–5 小时 |
| 4 | 评估 H5 能否在当前授权内满足；准备 G/F 的差异清单、失败退出条件、独立观测方案及按 hash 授权的表单。 | 2–4 小时 |

本轮交付为离线计划。停止点仍是 E4f run1，尚缺同次恢复 postimage、最终 ELF 的执行门结果和任何修复镜像的实机证据。
