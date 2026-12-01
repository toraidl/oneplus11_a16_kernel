# Find X3 r35 第二阶段停止点取证

**结论（高置信度）**　r35 已完成 SELinux policy commit、挂载 `/vendor`、跑完 `apexd-bootstrap` 和 `perform_apex_config`。最后一条可恢复的内核记录是 **3.184919 s，PID 1 报告音频 modprobe 服务已创建，PID 313**。捕获尚未出现该服务的 `SVC_EXEC … waiting`、退出状态、子进程 exec 或任何具体模块加载/初始化记录。**首要调查分支是音频 modprobe 启动后的执行路径，根因置信度中低**。2.827146 s 的 apexd 冻结等待已有后续进展，不能据此定位终止点。当前证据无法区分采集链路先失明、PID 1 等待子进程，或内核/硬件失去进展。

范围为 2026-12-01 的 Find X3 SM8250/kona 5.15.197 r35 单次捕获。运行记录将镜像、内核和 wrapper 分别标为 `dfc15495…`、`39e2eeef…`、`1965cccf…`。下文 **K** 为文本中 `prio,seq,usec` 的内核序号，秒数是内核单调时间。另有 logger 容器序号。只做离线分析。 [运行结论](../e4f-r35-run-20261201T075931Z/FINDING.md) · [运行登记](../PROGRESS.md#e4f_r35_second_stage_20261201) · [r35 cmdline](../review-dwc3-ufs-avb-neon-20261201/candidate/cmdline-r35.txt)

## 捕获边界

直接比对确认两份 pre/post 原始镜像各 64 MiB，`tail-post.bin` 与 post 最后 2 MiB 逐字节相同，`marker-page.bin` 与 post 最后 4 KiB（`0x3fff000`）相同，与 pre 同位置不同。这里解析的是 `0x3e00000` 起的 **FX3E4LG1** 试验尾区。头 CRC 有效，boot magic `0x465833451f760baa`，456 个有效当前块、0 个坏当前块。解析器在 511 个数据块位置中报出的 foreign #510 正是 marker 页的位置，未计入 r35 日志记录。已捕获区无序号缺口，仍无法衡量最后一笔之后未读取、未落盘的记录。共 **6,037 条容器记录**，最后一条内含 **K6032**，头 `total_seq=6038`。marker 为 `FX3MKR01`，写入序号 159，长度 460，载荷与容器 #6013（K6008）逐字节相同。 [同次解析结果](../e4f-r35-run-20261201T075931Z/tail-parse/reserve5-parse-report.json) · [marker](../e4f-r35-run-20261201T075931Z/raw/marker-page.bin)

## 最后 500 ms（2.684919–3.184919 s）

前置里程碑为 K1283–1284／1.644535–1.644553 s（`VerificationDisabled`、`HASHTREE disabled`），K1291／1.645368 s（dm-1 上的 `/vendor` EROFS mount 成功），K1572／1.826453 s（commit exit），K1574／1.829957 s（拦截切 enforcing，保持 permissive），K1584／1.856932 s（second-stage init），K2326／2.162138 s（T1 同步等待 PID 219 的 bootstrap），K2327、2341（ueventd 启动并解析 vendor rc）。挂载结论只涉及本次启动的实际挂载结果。

| 时间 (s) | K 序号 | 恢复出的操作或状态 |
|---|---:|---|
| 2.685190–2.824289 | 5858–5915 | 并行创建 loop 和挂载 APEX；K5911 的 `ueventd` 已完成 `/sys/class` restorecon 耗时日志；T270、T272 分别报告 loop30、loop32 容量变化（K5912、5914）。 |
| 2.827146 | 5916 | CPU5 心跳。T270、T272 `apexd` 在 `blk_freeze_queue`，`nD=5`，另外三项未列出。T1 为 `R/2/0`，处于可运行状态且采样时不在 CPU 上，仍在 bootstrap 动作期间。无冻结调用链或队列 ID。 |
| 2.827875–2.929728 | 5917–5933 | loop/挂载继续；**同两个 TID** 分别完成 loop30/32 上的 EROFS 挂载（K5924／2.854838 s、K5927／2.867826 s）。T219 报告激活 39 包。 |
| 2.931991–2.986845 | 5934–5979 | `/my_bigball/opex` 不存在，loop 0–38 已占用；随后成功增配 12 个（K5975），`OnBootstrap done`（K5976），T1 回收 PID 219，退出状态 0（K5977）并清理 cgroup。 |
| 2.996456–3.013230 | 5980–6007 | T305 报告完成 `/sys/module` restorecon；T1 因 scratch 未挂载跳过 APEX overlay，随后解析已挂载 APEX 的 init rc。 |
| 3.051318 | 6008 | 最后持久化的心跳（CPU1）。T1 为 `S/4/0`，栈有 `do_sys_poll → __arm64_sys_ppoll`；唯一列出的 D 态是 T311 `linkerconfig`，`lock_page_maybe_drop_mmap → filemap_fault`。仅凭这段栈无法识别 backing device 或文件。 |
| 3.059127–3.123428 | 6009–6012 | T311 报告 VNDK 列表文件 ENOENT；T300 报告完成 `/sys/bus` restorecon；T1 仍成功生成 linkerconfig，`perform_apex_config` 耗时 123 ms 后返回成功。 |
| 3.128826–3.146546 | 6013–6021 | T1 进入 vendor `init.qcom.rc:84`。tracefs 返回 EBUSY，三个根目录固件链接返回 EROFS，UFS `clkscale_enable` 打开返回 EACCES，T1 继续执行。 |
| 3.148025–3.181919 | 6022–6028 | `exec 1` 加载 `msm_11ad_proxy`，PID 312，等待 32 ms 后退出状态 1，清理完成。准确失败原因未捕获。 |
| 3.182098–3.184919 | 6029–6032 | T1 进入 `init.target.rc:36`，启动 `exec 2 (/vendor/bin/modprobe -a -d /vendor/lib/modules audio_q6_pdr … audio_ak4376)`，创建 PID 313 cgroup，报 started。到捕获边界为止，无确认子进程执行到哪一步的记录。 |

[运行日志（阶段前置）](../e4f-r35-run-20261201T075931Z/tail-parse/reserve5-log.txt#L2510) · [运行日志（窗口起点）](../e4f-r35-run-20261201T075931Z/tail-parse/reserve5-log.txt#L7085) · [最后一拍](../e4f-r35-run-20261201T075931Z/tail-parse/reserve5-log.txt#L7235) · [最后的服务](../e4f-r35-run-20261201T075931Z/tail-parse/reserve5-log.txt#L7256)

**心跳解读。** 两个绑定 worker 各约 512 ms 一拍，交错实现约 250 ms 的总体观察间隔。CPU 顺序为 0–7，IRQ 数值是同一 worker 上一次采样以来的累计中断增量，`i` 是当次采样的 idle 位。K5916 为 `1688,610,482,515,1239,948,951,703`，K6008 为 `1393i,604,378i,414i,860i,636i,598,713`，八核均有正增量，可确认各自在其观测窗口处理过中断。无法用它们判断 3.184919 s 后的 CPU 或 UFS IRQ 状态。T1 的累计切换数 `sw` 从 1527 升至 1680，后续 T1 还有多条成功/进展日志。两拍均 `ph=c:exit pr=388`，`st=1/2` 是各 worker 对 **SELinux 进度值**连续相同的计数，达到 2 才扩展栈；它不衡量 T1 的调度停滞。按同核间隔推算，CPU5 下一拍约在 3.34 s，晚于日志边界约 0.15 s。没有可恢复的下一拍，也没有该拍本应在尾记录前出现的证据。 [心跳字段与遍历](../review-selinux-opus-20261201/r28-selinux-lazy-label-hb.patch#L131) · [心跳线程周期](../review-selinux-opus-20261201/r28-selinux-lazy-label-hb.patch#L207)

## 嫌疑排序

| 排名 | 候选与置信度 | 当前证据 |
|---:|---|---|
| 1 | **(b) 音频 modprobe 路径**。停止位置高，根因中低 | K6029–6032 是较晚且同步的 rc exec 边界。工作区已有导出的 `init.target.rc`，第 36/43 行与动作和完整 argv 对上，第 45 行的 `sched_boost` write 可作为后续动作标记。仍可能止于 exec、动态链接、读取依赖/模块、模块验证、模块回调或等待固件。历史 vendor ABI 审计有大量 4.19 模块与当时 5.15 导出的符号差异，只能说明应核对 r35 精确输入。模块拒载也可能迅速返回，K6026 是该次另一组 modprobe 已返回的例子。没有证据把第一个 argv 或任一 codec 定为卡住的模块。 |
| 2 | **(c) UFS 或其他 block I/O，含 logger 自身**。中低 | K1209 见 logger T124 的 `submit_bio_wait`，随后大量持久化数据说明该早期等待无法单独解释最终终止。r34 的独立 marker 确有 flush 等待，r35 同步路径仍在。K1101 确认 UFS no-PM 功能命中，但补丁只清指定 gating/hibern8/aggressive PC 能力位，设置 runtime active 级别与 AHIT=0，仍调用 clock-scaling init 并保留 system PM 路径。K6021 报错只是 vendor 禁用 clock scaling 的写入未能打开；实际 scaling 状态未知。loop/dm 自己的队列生命周期以及物理命令完成、错误恢复或同步缓存均需独立观测。末尾没有这类长期未完成请求或 UFS 错误的正证据。 |
| 3 | **(a) apexd 的 dm/loop freeze**。瞬时等待高，持续到终点很低 | K5916 直接支持两个 APEX 线程进入 freeze，但 K5924、5927 见它们继续挂载，K5977 bootstrap 退出，K6012 APEX 配置完成。直接由这两个同步等待拖住 T1 到 3.2 s 的说法已被同次记录否定。残留队列或稍后新的 freeze 仍可作为条件分支，需证明 queue identity、持续未 thaw 及其与终端请求的依赖。 |
| 4 | **(d) SELinux/restorecon 或 vendor 权限**。低 | K1572 commit 已返回，K1574 保持 permissive，K1575–1576 的 logger AVC 带 `permissive=1`，且后续成功采集。K5980/K6010 有 restorecon 完成；K6017–6021 的错误已返回并跨到下一动作。vendor 语法问题（K2342–2343）、根目录只读、DAC 或 sysfs 限制仍可间接改变节点、固件或 PM 状态；需把具体失败与子进程的后续等待关联。 |
| 5 | **(e) 其他驱动或系统级异常**。低，开放分支 | 最后心跳未定位占死的 CPU，最后持久窗口无 panic、SError、硬锁死或已定位的驱动栈。r33 的 DWC3 绕过和 r35 越过旧窗口说明不宜径直复用 ~1.8 s 的解释。若模块触发 DSP、时钟、总线或其他驱动路径，其分支应随首个未返回的调用或异常记录重新归类。 |

[本地导出的音频 rc](../vendor_meta/init.target.rc#L36) · [早期 vendor rc](../vendor_meta/init.qcom.rc#L84) · [历史 vendor ABI 审计](../android-firststage-audit-20261130/vendor-abi/report.md#L113) · [r35 SELinux/UFS 补丁](../review-dwc3-ufs-avb-neon-20261201/r35-selinux-ufs-hb.patch) · [r33/r34 合并运行结论](../e4f-r33-dwc3nopm-20261201/FINDING.md)

r33 的 raw marker K1302／1.775947 s 明确是 T1 在 `blk_freeze_queue → blk_mq_freeze_queue → scsi_device_quiesce → ufshcd_wl_shutdown → device_shutdown → kernel_restart`，其 ring K1292／1.748518 s 已报 `InitFatalReboot: signal 6`。r34 没有单独的 FINDING，raw marker K1407／1.774677 s 明确是 T124 在 `submit_bio_wait → blkdev_issue_flush → blkdev_fsync → __arm64_sys_fsync`。r35 的 apexd `wchan` 同名无法识别同一条调用链。r35 同时改了多个条件，本次跨越旧界点无法单独归因到其中一个修改。 [r33 marker](../e4f-r33-dwc3nopm-20261201/run-20261201T071012Z/raw/marker-page.bin) · [r34 marker](../e4f-r34-shortcmd-20261201/run-20261201T071351Z/raw/marker-page.bin)

## r36 判别矩阵（待验证）

| 分支 | 至少要捕获的同次证据 | 会证伪或降低优先级的结果 |
|---|---|---|
| b. 音频 modprobe | 给 T1 action、fork、child exec/返回、wait/reap 加关联序号；记录 PID 313 对应的真实子进程身份、cmdline、errno、退出信号与栈。以模块名和 PID 配对标记文件/依赖读取、`finit_module` 进入/返回及 `do_init_module` 调用前后，必要时加关联 probe/firmware 的起止。追踪的是实际遍历顺序。 | 子进程及其相关 probe 均结束、T1 执行后续动作时仍重现同点，削弱音频同步阻塞；若子进程从未进入加载 syscall，直接证伪模块 init 已进入后卡住，转查 exec/读取路径。 |
| c. UFS/block/logger | 记录提交/完成配对的 major:minor、操作类型（含 flush）、tag、hctx、状态与最长等待时间，关联 loop/dm backing 到真实 UFS LUN 和 logger sdf17。采样 UFS IRQ 增量、outstanding tags、EH/PM/scaling 状态；同时记录 logger 三段 I/O 的 enter/return。 | 相关设备的目标请求与 flush 均完成且关键线程栈无 I/O 等待，独立通道记录阻塞于其它路径，削弱该因果链。sdf17 独自停顿而独立心跳和 action 继续，判为采集失明，不能用盘上尾点给系统定时。 |
| a. dm/loop freeze | 对关键 queue 记 freeze start/wait/end/unfreeze、queue ID/dev、调用者 TID、栈、freeze depth 与 pending 引用，关联 loop backing 和 dm target。追加 bootstrap/后续 apexd PID 退出记录。 | 所有相关 freeze 解冻，相关队列随后有成功提交与完成，bootstrap 退出且断点仍重现；排除该次冻结持续阻塞。若观察到后续新 freeze，按新 queue 和新调用链分析。 |
| d. 权限/restorecon | 对具体操作配对路径、PID、上下文、实际 errno、审计与有效 enforcing 状态。检查失败节点是否被 audio 模块或 ueventd 后续请求依赖；记录对应 restorecon enter/exit 及阻塞栈。 | 恢复失败路径的必要条件后同一个请求仍停在相同内核栈，或者完整追踪显示错误已返回且没有终端依赖。已见 AVC 只在 permissive 记录、后续路径成功时，不能将该 AVC 判作阻断。 |
| e. 其他驱动 | 独立保留 panic/SError/watchdog 与 reset 证据，采样每核进展和具体驱动 IRQ；按调用者保留关键 worker 栈及 probe、firmware、remoteproc 事件。 | 泛称“其他驱动”不可整体证伪。指名某个驱动后，以对应 enter/exit、IRQ/队列进展，以及另一路已闭合的阻塞链降低其优先级。 |

## 优先补齐观测

1. **核对 logger 真实行为。** r35 源码仍先 pwrite data block、再 pwrite header，随后每次 header 提交执行一次 fsync。每条被匹配到的 FX3SEL 记录还在同一 drain 循环中同步 pwrite 最后一页，写满 4 KiB 后调用 fsync 并丢弃返回值。去掉的是 data block 写入后的额外 fsync。单页 marker 无历史，证明这条 payload 可读，无法证明对应 fsync 已返回。K6008 之后仍恢复出 24 条内核记录，因此该 marker 写入阶段没有永久卡住 drain；后续 header/数据/marker 操作、非阻塞 kmsg 的读权限或尾部排空仍可造成失明。特别记录 K6021 附近旧 fd 与当前 `/dev/kmsg` 的 inode、读取权限和成功读的最后序号；本地 qcom rc 紧接着有 chown/chmod，不能从 rc 静态推断它会撤销已打开 fd 的读取。 [drain 与 marker 调用](../review-dwc3-ufs-avb-neon-20261201/source/init_e4f_r35.c#L562) · [header fsync](../review-dwc3-ufs-avb-neon-20261201/source/init_e4f_r35.c#L835) · [marker fsync](../review-dwc3-ufs-avb-neon-20261201/source/init_e4f_r35.c#L873) · [qcom rc](../vendor_meta/init.qcom.rc#L109)
2. **先让心跳与 UFS 写入脱钩。** 在能证明保留并可读回的独立介质上，保存带 boot ID、单调时间、序号和校验的有界历史。可评估保留 RAM 或早期串口，须先离线确认内存区不重叠、回 stock 后读取路径可用；同一 sdf17 的另一个槽不能作为 UFS 故障的独立证据。记录每核轻量 tick 与重栈采样各自的 begin/end，跟踪 T1、modprobe、logger 和相关工作线程的状态。用有界缓冲分离采集和 I/O 确认，保存 `last_kmsg_read`、`last_enqueued`、`last_block_written`、`last_fsync_returned` 与各阶段 errno/耗时。这样能区分采样线程卡在取栈、logger 卡在写入，以及内核真正停止进展。
3. **补齐精确 vendor 输入。** 工作区的 `vendor_meta/init.target.rc` 和冻结输入副本 SHA256 同为 `4a924da4…df0ba3`，且音频 argv 与本次日志吻合。仍需对 r35/r36 实际来源镜像做离线只读核对，固定 rc/import、modprobe 二进制、模块依赖表、实际 .ko 及对应内核符号。固定同次捕获 pre/post、marker 和镜像哈希。若 r36 改动了音频动作、APEX 或 PM 路径，要逐项记录，跨界只证明该组合有效。 [冻结输入](../android-firststage-inputs-20261130/meta/init.target.rc#L36)

**最终置信度。** 高置信度定位到 vendor early-init 音频服务创建后的证据断点。对具体模块、等待对象及系统是局部阻塞还是整机失去进展，当前均为未知。r35 已有直接证据排除先前观测到的 bootstrap 同步冻结持续阻塞到终点。r36 最有判别力的是同次见到 PID 313 的首个未返回操作，并用独立心跳与 logger I/O 完成标记确认捕获截止的原因。
