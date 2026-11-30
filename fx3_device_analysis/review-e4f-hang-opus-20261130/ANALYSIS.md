# E4f run1 无 USB hang：根因分析（只读）

日期：2026-11-30  
范围：`ufs-e4f-run1`，镜像 `27a2eb7a…`，wrapper ELF `80cd79f8…`  
性质：**只读离线分析**。未运行 adb/fastboot/EDL/reboot，未修改本目录以外的任何文件，未执行 git。主机侧只做了：读既有证据；反汇编已上机的 wrapper ELF；从 E4 `kernel.Image` 抽取内嵌 IKCONFIG；读主机 `journalctl -k` 的 USB 记录；编译运行一个与设备无关的 x86_64 ABI 复现程序（`repro/`）。**本文不构成设备运行时证明**，设备当前状态均为推断。

## 0. 结论摘要

1. **排名第一（置信约 90%）：wrapper 自身的 PID1 死锁，stock init 从未被 exec。**
   [`init_e4f.c`](../phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c) 第 1104 行把同步 pipe 声明为 `long syncpipe[2]`，但 `pipe2(2)` 只写入两个 32 位 `int`。于是 `syncpipe[0] = 读端 | (写端 << 32)`，`syncpipe[1]` 保持栈上初值（初始进程栈为零页，几乎必为 0）。结果：
   - child 把 `'R'` ack 写到 fd `syncpipe[1]`（=0），不是 pipe 写端；
   - parent “关闭写端”时关掉的也是 fd 0，真正的写端一直被 parent 与 child 同时持有；
   - parent `read(syncpipe[0])`（内核把 fd 截断为 32 位，正好是读端）既等不到数据也等不到 EOF → **PID1 永久阻塞在第 1136 行；第 1172 行 `execve("/init.stock")` 永远不会执行。**

   已上机 ELF 的反汇编（[`repro/init-start-disasm.txt`](repro/init-start-disasm.txt)）与源码一致；主机复现（[`repro/pipe_ack_repro.out`](repro/pipe_ack_repro.out)）显示 `long[2]` 时 parent 永久阻塞、`int[2]` 时立即收到 ack。
2. **该机制完整解释全部观测**：stock init 未运行 → 50 个模块（UFS、DWC3/USB、PMIC/充电）一个都没加载 → 没有 UFS/sdf17，没有 USB 控制器上拉（主机内核日志：22:06:46.50 fastboot 断开后，到 22:18:52 主机关机前**没有任何 USB 事件**，连枚举失败都没有；主机 22:19 重启后至 22:48 仍无手机）；没有 first-stage 的 `LOG(FATAL)`→reboot；内核没有 panic（E4 kernel `CONFIG_PANIC_TIMEOUT=-1`，任何 panic 都会立刻复位——那会“看起来像 E4”）；没有 watchdog（XBL `HW Wdog Setting from PCD : Disabled`，kernel `# CONFIG_QCOM_WDT is not set`，`modules.load` 无 watchdog 模块）；PID1 阻塞在 pipe 上是可中断睡眠（S 态），hung-task 检测不覆盖且不 panic。设备因此处于“内核活着、PID1 卡死、几乎无驱动”的稳定状态，可无限期持续。
3. **E4 自动回 stock 的原因**：E4 中 stock init 真正运行，它的失败（`LOG(FATAL)`→`InitFatalReboot`→`reboot(RESTART2,"bootloader")`，或内核 panic→`panic_timeout=-1`）都会经 PSCI 复位；5.15 内核没有 reboot-mode 驱动，“bootloader” 原因丢失，所以不回 fastboot 而是直接回 stock（主机日志：E4 run2 fastboot 断开 18:53:12.95 → stock `22d9:2769` 枚举 18:53:40.43，27.5 s）。**E4f 在 PID1 就分岔，根本到达不了这些复位路径。**
4. **前提更正**：E4d 从未上机（只有离线构建 + Luna NO-GO，见 [`PROGRESS.md`](../PROGRESS.md) L6208–6247），可对照的只有 E4 run1/run2。委托中“panic_timeout=0”与 IKCONFIG 不符，实际为 `-1`（运行时 cmdline 也无 `panic=`）。
5. **run1 没有测试到 E4f 的设计核心**（logger 与 stock init 并发访问 UFS）。按 H1，hang 期间 UFS host 驱动都没加载，不可能有分区写入；物理强制重启对存储无额外风险；reserve5 预计没有任何 E4f 写入。
6. 修复后的下一版仍有必须处理的风险（§6），最重要的原则：**PID1 wrapper 的任何路径都只能以 exec 或显式复位收尾，绝不能无界等待或无限循环。**

## 1. 证据清单

| 证据 | 路径 | 用途 |
|---|---|---|
| run1 时间线 | [`run1/E4F-RUN1-HANG.md`](../phase2-ufs-e4f-reserve5-20261130/run1/E4F-RUN1-HANG.md) | boot OKAY 22:06:43；22:06:47 fastboot 消失；8+ min 无设备 |
| harness 记录 | [`ufs-e4f-run1/summary.json`](../exp-boot1/device-logs/ufs-e4f-run1/summary.json) L37–54、[`usb-timeline.log`](../exp-boot1/device-logs/ufs-e4f-run1/usb-timeline.log)、[`host.log`](../exp-boot1/device-logs/ufs-e4f-run1/host.log) L73–113 | poll 标志全 false；preflight 电量 100%、USB 供电 |
| 主机内核 USB 日志（本次提取） | [`repro/host-kernel-usb-journal.txt`](repro/host-kernel-usb-journal.txt) | E4f：断开后 12 min 零 USB 事件；E4 run2：27.5 s 后 stock 枚举 |
| wrapper 源码 | [`source/init_e4f.c`](../phase2-ufs-e4f-reserve5-20261130/source/init_e4f.c) L1034–1049、L1098–1181 | 缺陷位置 |
| wrapper 反汇编（本次） | [`repro/init-start-disasm.txt`](repro/init-start-disasm.txt) | 已上机二进制同样有缺陷 |
| ABI 复现（本次） | [`repro/pipe_ack_repro.c`](repro/pipe_ack_repro.c)、[`repro/pipe_ack_repro.out`](repro/pipe_ack_repro.out) | long[2] 阻塞 / int[2] 正常 |
| E4 kernel 配置（本次） | [`repro/e4-kernel-ikconfig-excerpt.txt`](repro/e4-kernel-ikconfig-excerpt.txt) | `PANIC_TIMEOUT=-1`、无 `QCOM_WDT`、无 reboot-mode、hung-task/softlockup 不 panic；同 kernel 运行时 cmdline 无 `panic=` |
| XBL 日志样本 | [`rec-boot_dmesg.txt`](../exp-boot1/device-logs/usbfix-msm-dwc3-d3p-20261129/rec-boot_dmesg.txt) L51–52、L194、L462–465；[`boot_dmesg-root.txt`](../exp-boot1/device-logs/pstorepanic1-recovered/boot_dmesg-root.txt) L51–53、L194 | HW Wdog 关闭；PMIC 复位/上电原因行格式；`kernel err 3 times, will go to recovery` |
| 静态审计 | [`tools/audit_e4f.py`](../phase2-ufs-e4f-reserve5-20261130/tools/audit_e4f.py) L131–140、[`static-checks.json`](../phase2-ufs-e4f-reserve5-20261130/candidate/evidence/static-checks.json) | 21/21 均为字符串/结构匹配，无执行测试 |
| 实现评审 | [`review-e4f-build-20261130/VERDICT.md`](../review-e4f-build-20261130/VERDICT.md) L25、L115、L129 | 只核对 pipe2 syscall 号/寄存器；已记录 fd0–2 低位分配事实 |
| E4 对照 | [`INCONCLUSIVE-RUN1.md`](../phase2-ufs-e4-run-20261130/INCONCLUSIVE-RUN1.md)、[`RUN2-INCONCLUSIVE.md`](../phase2-ufs-e4-run-20261130/RUN2-INCONCLUSIVE.md)、[`ufs-e4-run2/usb-timeline.log`](../exp-boot1/device-logs/ufs-e4-run2/usb-timeline.log) | 两次约 30 s 自动回 stock |
| E4/E4f 镜像 | [`phase2-ufs-e4-20261130/REPORT.md`](../phase2-ufs-e4-20261130/REPORT.md)、[`candidate/modules.load`](../phase2-ufs-e4-20261130/candidate/modules.load)、[`phase2-ufs-e4f-reserve5-20261130/REPORT.md`](../phase2-ufs-e4f-reserve5-20261130/REPORT.md) | 同 kernel/DTB/cmdline；UFS/USB/PMIC 全是模块 |
| 设计评审 / 所有权 | [`DESIGN-REVIEW.md`](../review-e4f-reserve5-20261130/DESIGN-REVIEW.md)、[`review-reserve5-ownership-20261130/FOLLOWUP.md`](../review-reserve5-ownership-20261130/FOLLOWUP.md) | 设计约束；post 验收规则 |
| AOSP first-stage | [`first_stage_init.cpp`](../review-e4f-log-matrix-20261130/aosp-src/system-core/init/first_stage_init.cpp) L183–385、[`switch_root.cpp`](../review-e4f-log-matrix-20261130/aosp-src/system-core/init/switch_root.cpp) L72–95 | stock init 挂载/致命/switch_root 行为 |
| reserve5 writer | [`stock4.19-oplus_kmsg_wb.c`](../reserve5-writer-offline/source/stock4.19-oplus_kmsg_wb.c) L398–425、L487–488 | bootcount 只由 stock 4.19 writer 递增；slot = bootcount % 8 |

## 2. 根因 H1 详解

### 2.1 源码

```c
1104  long syncpipe[2];
1119  pr = sc4(SYS_pipe2, (long)syncpipe, 0, 0, 0);    // 内核只写 int fd[2]，共 8 字节
1124  pid = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
1125  if (pid == 0) {
1127      parent_close(wfd, syncpipe[0], ...);         // close() 截断为 32 位 → 读端（“碰巧”正确）
1128      child_entry(syncpipe[1]);                   // syncfd = 0，不是写端
1129  }
1131  if (syncpipe[1] >= 0) parent_close(wfd, syncpipe[1], ...);  // parent 关的是 fd 0
1136  rr = sc3(SYS_read, syncpipe[0], (long)&c, 1);   // 读端；写端仍被双方持有 → 永不返回
```

`child_entry()`（L1034–1046）向 `syncfd` 写 `'R'` 后 close，然后进入 `logger_main()` 无限循环，从不关闭真正的写端；parent 也从不关闭真正的写端。没有数据、没有 EOF、没有信号，`read()` 只在 `-EINTR` 时重试（L1135–1137）。L1149–1172（所有 marker、`EXEC_STOCK_INIT`、`execve`）全部不可达。内核侧依据：`pipe2` 只 `copy_to_user` 一个 `int[2]`；`close`/`read` 的 fd 参数是 `unsigned int`，64 位值被截断。

### 2.2 已上机 ELF 的反汇编（SHA256 `80cd79f8…`）

- `0x201af0 add x0, sp, #80` → `0x201b04 svc`（x8=59，pipe2）：数组位于 `[sp+80, sp+96)`，内核只写 `[sp+80, sp+88)`。
- parent：`0x201b40 ldr x3, [sp, #88]`（syncpipe[1]）→ `0x201b4c` close；`0x201c30 ldr x3, [sp, #80]`（64 位，读端|写端<<32）→ `0x201c50` read。
- child：`0x201bac ldr x3, [sp, #80]` → close；`0x202060 ldr x9, [sp, #88]`、`and x20, x9, #0xffffffff` → `0x20209c` write('R')、`0x2020c0` close。
- pipe2 之前没有任何指令写 `[sp+88]`（只有 pipe2 失败时 `str q0, [sp, #80]` 置 -1）。

### 2.3 栈槽初值与两种 fd 布局

`_start` 是进程入口，帧位于初始 sp 之下；exec 时内核只在 sp 之上布置 argc/argv/envp/auxv/字符串，sp 之下是新分配的零页，所以 `syncpipe[1]` 几乎必为 0。即使不是 0，只要它不恰好等于写端 fd 号，结论不变（parent 依然持有写端，child 依然不写写端）。

PID1 进入时 fd 0–2 是否已打开取决于内核 `console_on_rootfs()` 能否打开 `/dev/console`（built-in `qcom_geni_serial` 是否为 `console=ttyMSM0` 注册了 tty，未知）。两种情形都死锁：

| 情形 | wfd | pipe | syncpipe[0] / [1] | child | parent |
|---|---|---|---|---|---|
| A：fd 0–2 为 console | 3 | 读 4 / 写 5 | `0x0000000500000004` / `0` | close(4)；kfd=4；向 console 写 `R` 后 close(0)；kmsg 写 fd 3 仍有效，`FX3E4L EV=…` 事件进 kmsg | close(0)；`read(4)` 永久阻塞 |
| B：fd 0–2 关闭 | 0 | 读 1 / 写 2 | `0x0000000200000001` / `0` | close(1)；kfd=1；向 fd 0（kmsg 写端）写 `R`（kmsg 留一条内容为 `R` 的记录）后 close(0)，此后事件写失败（EBADF），只留 RAM | close(0)（关掉自己的 wfd）；`read(1)` 永久阻塞 |

两种情形 parent 都写不出任何 `FX3E4P`/`FX3E4:` marker（它们都在 read 之后）。logger child 之后每 500 ms 打开 `/proc/partitions`，因 `/proc` 从未挂载而得到 `-ENOENT`（`PROC_PART_POLL ERR=-2`，限速），120 s 后 `SDF17_TIMEOUT`；全部只在 RAM（情形 A 还在 kmsg）。

### 2.4 主机侧复现（ABI 级，非设备证据）

[`repro/pipe_ack_repro.c`](repro/pipe_ack_repro.c) 在 x86_64 上原样复现 L1104–1146 的 fd 逻辑（`fork` 代替 `clone(SIGCHLD)`，`/dev/null` 代替 `/dev/kmsg`，syncpipe[1] 预置 0 模拟零页栈）：

- `A long` / `B long`：syncpipe 值与上表一致；child 3 s 后退出，parent `poll(6 s)=0`，`read()` 只能被测试 alarm 打断；parent fd 表中读端与写端同时存在。
- `A int` / `B int`（修正对照）：`read()=1, c='R'`，立即通过。

x86_64 与 arm64 的 pipe2/close/read 语义相同，因此复现对该缺陷忠实；它不证明设备实际执行到哪一步。

### 2.5 为什么正好是“fastboot 离开 → 无 USB → 不复位 → 无限期”

- fastboot 在 t≈4.1 s 消失，与 E4 run2 相同：bootloader 已交接给 5.15 内核，内核到 exec `/init`（wrapper）的路径与 E4 相同。
- UFS/USB/PMIC 全靠 stock init 加载模块（`# CONFIG_SCSI_UFS_QCOM is not set`；`ufs_qcom.ko`、`dwc3-msm.ko`、`qpnp-smb5-main.ko` 均在 `modules.load`）。stock init 不运行 → 一个都不加载 → 无 sdX/sdf17、无 UDC/gadget、USB 线上无上拉。主机日志证实 22:06:46.50 之后没有任何 `new … USB device` 或 `descriptor read` 错误。
- 不复位：无 panic（否则 `panic_timeout=-1` 立即复位）；无 reboot syscall（stock init 没跑）；无 watchdog（XBL 关闭 HW Wdog，内核无 `QCOM_WDT`、无 watchdog 模块）；PID1 为 S 态（hung-task 只查 D 态且不 panic）；logger 每 150/500 ms 轮询，调度正常。
- 设备当前预计：5.15 内核空闲运行，屏幕停在 bootloader 最后画面或黑屏，无存储写入，PMIC 硬件维持供电；可以安全等待物理复位。

### 2.6 为什么 21/21 静态检查和两轮评审都没抓到

- `audit_e4f.py` L131–140 只做字符串包含判断（如 `"else\n\t\t\tlogger_ack = 1;"`），无类型检查、无执行测试；
- 实现评审 VERDICT L115 只核对 pipe2 syscall 号与多余寄存器，没核对指针目标类型；
- 主机没有 qemu-aarch64，wrapper 在任何环境都没执行过。

教训：任何作为 PID1 的代码都必须至少通过一次“假 rootfs + 假 `/init.stock`”执行测试，确认在有界时间内 exec。

## 3. 为什么 E4 自动回 stock 而 E4f 不回

| 项 | E4 run1/run2 | E4f run1 |
|---|---|---|
| fastboot 消失 | t≈4.1 s | t≈4.1 s |
| PID1 | stock `/init` 直接运行 | wrapper；按 H1 卡在 sync pipe read |
| 模块加载 | stock init 执行（结果未知） | 从未发生 |
| 复位触发 | stock init fatal→`InitFatalReboot`→reboot，或 panic→`panic_timeout=-1`；都经 PSCI 复位，无 reboot-mode 驱动故不回 fastboot | 无任何触发源 |
| 回 stock | run2：断开后 27.5 s 枚举 `22d9:2769`（bcdDevice 4.19） | 12+ min 零 USB 事件 |

- E4 的具体失败阶段仍未知（无 5.15 日志；metadata mount count 每次 +2 也无法区分）。对本问题，关键是 **E4 的复位来自 stock init 或它加载的模块，而 E4f 没有到达那里**。
- 反向检验：若 wrapper 崩溃（SIGSEGV）或 `/init` exec 失败，内核会 `Attempted to kill init`/`No working init found` panic，并因 `panic_timeout=-1` 立即复位，表现会像 E4。“不复位”本身就指向“PID1 活着但被阻塞”一类状态，H1 正属此类。
- 同类第二陷阱：exec 失败时 L1174–1180 无限 sleep。run1 没走到，但修复 pipe 后若 exec 失败会再次造成无复位 hang。

## 4. 排名假设表

| # | 假设 | 置信 | 支持证据 | 反对证据 | 恢复后单一只读判别观测 | 代码改动 / 下一实验 |
|---|---|---|---|---|---|---|
| H1 | wrapper `long syncpipe[2]` 与 pipe2 `int[2]` 不匹配 → PID1 在 exec 前永久阻塞 | **约 90%** | 源码 L1104/1119/1124–1146；ELF 反汇编；主机复现；同 kernel 的 E4 2/2 复位而 E4f 不复位；主机 USB 完全静默；panic/watchdog/reboot 三条复位路径均被排除 | 无设备侧日志直接显示 PID1 状态；栈槽初值为推断（结论对其不敏感） | reserve5 `[62,64) MiB` 与 preimage 逐字节相同、`[0,4 MiB)` 仍全零、只多出一个 stock slot（bootcount 1651）——必要条件；若 pstore 意外保留 5.15 console，出现 `FX3E4L EV=LOGGER_READY`/`PROC_PART_POLL ERR=-2`（或孤立 `R`）而无 `FX3E4: LOGGER_ARMED*`、`EXEC_STOCK_INIT`、`init first stage started!` 即为充分证据 | `int syncpipe[2]` + 静态断言；ack 非阻塞有界等待；E4g 对照（§8.3），预期约 30 s 自动回 stock |
| H5 | 与 logger 无关的 5.15 内核/DT 早期 hang（built-in 驱动、SMMU/ICC/时钟竞争），偶发 | 约 3% | 无任何 5.15 日志；本移植有 SMMU/ICC hang 历史 | 同 kernel/DTB/cmdline 在 E4 中 2/2 走到复位；H1 下无模块代码运行 | 无持久判别（ramoops 与 stock 冲突，reserve5 不可达）；以 E4g 判别 | E4g；若 E4g 也 hang，需要非 USB 的 RAM/串口通道 |
| H6a | 主机/线缆 USB 故障，手机其实已自行回 stock | 约 2% | harness 只看 adb/fastboot/lsusb | 同端口 22:06:38 刚枚举成功；之后 12 min 零 USB 事件；主机重启后仍无；stock 通常约 28 s 内枚举 | reserve5 bootcount 增量：2（多出约 22:07 的 stock slot）支持；1 反对 | 复位前看屏幕：stock 锁屏 vs 静止 logo/黑屏 |
| H2 | wrapper ELF 不能执行/崩溃，或 exec `/init.stock` 失败后 EXEC_FAIL 无限循环 | 约 2% | E4f 特有；EXEC_FAIL 循环（L1174–1180）确是无复位路径 | ELF 为静态 EXEC aarch64、无 PT_INTERP；崩溃/exec 失败→panic→立即复位（与观测矛盾）；EXEC_FAIL 须先到达 execve，被 H1 阻断；`/init.stock` 字节/权限同 E4 `/init` | 无持久判别；离线以执行测试判别 | fake-rootfs 执行测试；EXEC_FAIL 改为显式复位/退出 |
| H4 | logger 打开/写 sdf17（pwrite/fsync/BLKGETSIZE64）与 stock init 的 UFS/挂载并发导致 UFS/块层 hang；或 `InitFatalReboot` 的 `device_shutdown()` 与 logger 在途 I/O 冲突 | 约 1%（对 run1） | 没有任何已证实的 5.15 UFS 写（E2/E3 只读；63 MiB 文本由 stock 4.19 对照写入）；fsync 发 FLUSH；fatal reboot 不杀进程不 sync | 需要 stock init 已运行、`/proc` 已挂、UFS 已探测——H1 下均不可能 | tail 出现有效 `FX3E4LG1`/`FX3BLK01` 且含 `RESV5_OPEN_OK` → 直接推翻 H1、抬升 H4（最后 seq 指示进度） | 先在 ADB 可见的 custom-init 路径单独验证 5.15 UFS 写；r2 logger 用 `O_DIRECT\|O_DSYNC`、批量、见 reboot 标记即停 I/O |
| H3 | stock init first-stage 因 wrapper 造成的差异（fd/env/argv0/子进程）卡住且不复位 | 约 1% | 理论可能 | 需要 exec（被 H1 阻断）；first-stage 失败路径都是 fatal→reboot 或 panic，都复位；`clearenv()`；argv0 `/init` 由 `main()` 正常分派到 first-stage；`/dev` tmpfs 覆盖 wrapper 节点无冲突 | metadata 超级块 mount count/last mount time 与基线比较（5.15 first-stage 若挂过 /metadata 会多一次；需基线，见 §7） | E4g |
| H6b | 设备其实已断电（非 hang） | 约 1% | 无 USB | 预检电量 100%、USB 供电；H1 路径无关机动作 | `/proc/boot_dmesg` XBL 段 `PM: … RESET by …` 与 `PON:/WR:/ON:/POFF:` 字段：长按 S2 复位 vs 从关机 `PON:KPD` 上电 | — |
| H7 | kmsg 多 reader / O_NONBLOCK / 150 ms 循环 / 4 KiB pwrite 造成内核或用户态死锁 | <1% | — | /dev/kmsg 每个 open 独立读位置；O_NONBLOCK 返回 EAGAIN；事件限速；run1 中 logger 只做失败的 `/proc/partitions` 轮询，无块 I/O | 同 H1 | 无需单独改动；保持限速 |

## 5. 对委托 6 项的逐项评估

1. **logger 在模块加载/分区扫描/metadata 挂载期间打开/写 sdf17**：对 run1 不适用。H1 下 `/proc` 从未挂载（`/proc/partitions` 永远 ENOENT），UFS 驱动从未加载，sdf17 不存在，logger 不可能 open/pwrite/fsync/BLKGETSIZE64。机制上：BLKGETSIZE64 是纯内存 ioctl；`open` 只会在 SCSI EH 进行中等待；真正产生 I/O 的是 pwrite 后的回写与 fsync 的 FLUSH。这些对修复后的下一次运行是真实风险（§6、§8），不是 run1 的原因；与 E4 的差异在 PID1，不在 I/O。
2. **wrapper/PID1/exec 缺陷**：
   - fork/clone + ack pipe：**根因**（§2）。
   - rootfs 中 mknod `/dev/kmsg`/`console`/`null`：无害（`CONFIG_INITRAMFS_SOURCE=""` 时内核 built-in 默认 initramfs 通常已有 `/dev/console`，EEXIST 被忽略）；stock init 先在 `/dev` 挂 tmpfs（first_stage_init.cpp L201）再 mknod（L222），不冲突。
   - 不挂 `/proc`/`/dev`：符合设计；副作用是 logger 只能在 stock init 挂载后看见 `/proc/partitions`，而 switch_root（`MS_MOVE`+`chroot`，switch_root.cpp L72–95）之后 child 的根仍是旧 rootfs、`/proc/partitions` 再度 ENOENT——logger 只能在 switch_root 之前发现 sdf17。
   - argv0 `/init` vs 可执行 `/init.stock`：无害（init `main()` 只看 basename 是否 `ueventd` 和 argv[1]）。
   - envp 仅 PATH：无害（`FirstStageMain` 首先 `clearenv()`）。
   - exec 失败循环：第二个潜在无复位 hang 源（L1174–1180），必须改。
   - fd 0/1/2：情形 B 中 child 因 syncfd=0 关闭了自己的 kmsg 写 fd 0；若之后 sdf17 被打开成 fd 0，`write_kmsg_best_effort()`（L433–450）会用非定位 `write()` 把事件文本写进 sdf17 偏移 0（UEFI 区）。run1 未发生（sdf17 从未打开），但这是必须消除的数据损坏隐患。
   - stock init 的 `/dev` tmpfs 覆盖 wrapper 节点：无害；child 已开的 fd 继续有效；child 之后创建的 `/dev/sdf17` 会落在 stock init 的 tmpfs，并随 switch_root 进入 Android `/dev`（非 stock 残留节点）。
   - logger 生命周期：无限运行；进入 Android 后会把大量 kmsg 写入 2 MiB 环并回绕，覆盖最有价值的 first-stage 记录（§6）。
3. **stock init first-stage hang/fatal**：本次未运行。E4 的复位说明这个 kernel 上 stock init 的失败（或其模块引发的 panic）会复位；`panic_timeout` 为 **-1** 而非 0；HW watchdog 被 XBL 关闭，故只有“无 panic 的卡死”才会无限期；PID1 状态与 logger child 不会把 fatal reboot 变成 hang，除非 logger 在 `device_shutdown()` 时有在途 UFS I/O（H4 变体，对修复后版本有效）。
4. **kmsg reader/writer 交互**：未发现死锁路径（H7）。
5. **与 logger 无关的内核/模块/UFS/SCM hang**：H1 下模块根本未加载，模块/UFS/SCM 代码没运行；只剩 built-in 早期 hang（H5，约 3%），以 E4g 判别。
6. **硬件/电源/USB**：任何 5.15 卡死状态下“无 USB”都是预期（无 gadget 配置不会上拉），不具判别力；真正判别点是“不复位”。断电（H6b）与主机 USB 故障（H6a）均与证据矛盾。长按电源的 S2 复位通常由 PMIC 硬件完成，不依赖 5.15 驱动，物理恢复应可用。

## 6. 修复后下一版必须处理的缺陷（按优先级）

1. **P0 PID1 有界性**：exec 前每个 syscall 都必须有界。ack 用 `pipe2(O_NONBLOCK|O_CLOEXEC)` + 有界轮询（总计例如 ≤200 ms），超时写 `LOGGER_ARMED_UNCONFIRMED` 后照常 exec。任何不可恢复错误（含 exec 失败）必须显式复位（例如 PID1 `_exit(1)` → panic → `panic_timeout=-1` 立即复位，或 `reboot(RB_AUTOBOOT)`），不得无限循环。
2. **P0 类型/ABI**：`int syncpipe[2]`，传 syscall 时显式转换；加 `_Static_assert(sizeof(syncpipe[0]) == 4, ...)`。全文复查其他“内核写 int、用户声明 long”的位置（本次只发现这一处）。
3. **P0 低位 fd 卫生**：wrapper 入口先用 `/dev/null` 占满 fd 0–2（open 直到返回 ≥3），确保 wfd/pipe/kfd/disk fd 不落在 0–2；child 写 kmsg 前 `fstat` 确认是字符设备 1:11；任何时候都不对可能是块设备的 fd 用非定位 `write()`。
4. **P1 环回绕与生命周期**：first-stage 证据不得被 Android 阶段日志覆盖。改为“写满即停”或“前 1 MiB 只写一次 + 后 1 MiB 环”；见到 `Switching root`/`init second stage started!` 或超过 T 秒后冻结、关闭 sdf17 并停止 I/O。
5. **P1 reboot 路径**：`InitFatalReboot` 不杀进程不 sync。logger 见到 `InitFatalReboot`/`Reboot ending`/`reboot:` 类 kmsg 行即做最后一次提交并停止一切 I/O，避免与 `device_shutdown()` 冲突；这也是捕获 fatal 原因的唯一窗口（可 `setpriority(-20)`）。
6. **P1 UFS 写方式**：考虑 `O_DIRECT|O_DSYNC`（缓冲区已 4 KiB 对齐），以 FUA 代替“缓冲写 + fsync(FLUSH)”，避免 bdev page cache/回写参与；写入批量化、低频。
7. **P2 switch_root 后可见性**：必须在 switch_root 前打开 sdf17，否则永远找不到；需要后续阶段时，提前保存目录 fd 再用 `openat`，或明确接受盲区。
8. **P2 SELinux**：policy 加载后 child 处于 `kernel` 域，对 tmpfs 上 `/dev/sdf17` 的写可能被拒；应在 `selinux_setup` 前停止写盘。

## 7. 最安全的恢复顺序（用户可物理操作后）

0. **复位前**：确认主机没有残留 harness/poller 会在手机重新枚举时自动发 adb/fastboot 命令；保留 STOP；保持 USB 线连接；记录屏幕状态（静止 logo/黑屏/stock 锁屏），这是 H6a/H6b 的廉价判别。可选：主机只读 `journalctl -kf` 记录重新枚举时间。
1. **物理强制复位**：只长按电源键约 10–15 s，直到熄屏/震动后松开。不要同时按音量键（避免进入 fastboot/recovery/EDL）。20 s 无反应再按机型说明用组合键。若误入 fastboot，只允许用户选择 START/`fastboot reboot`（不写分区）；不得 boot 任何镜像、不得 flash/erase/EDL。
2. **等待 stock 正常启动**（预期约 25–35 s 到 ADB）。若进入 ColorOS recovery（Phoenix 累计 `kernel err` 达 3 次会进 recovery，见 XBL 样本 L462–465），只选“重启到系统”，禁止清除数据/格式化。
3. **stock ADB 可用后、任何再次重启之前**，按易失优先只读采集一次（全部 `su -c`；保存命令、退出码、时间、serial、boot_id、sha256）：
   1. 身份：`uname -r -v`、`ro.build.version.incremental`、`/proc/sys/kernel/random/boot_id`；
   2. `/proc/boot_dmesg`：XBL 段的 `PM: … RESET by …`、`PON:/WR:/ON:/POFF:`、`HW Wdog`、`kernel err N times`、`phoenix boot to recovery`；
   3. `/proc/cmdline`（`androidboot.startupmode=`、`androidboot.mode=`）与 `getprop ro.boot.bootreason`、`sys.boot.reason`、`persist.sys.boot.reason.history`；
   4. `ls -la /sys/fs/pstore` 并拷出全部文件（低预期：E4 run2 为空；若意外保留 5.15 console，可直接检验 H1 签名）；
   5. reserve5 全量 `cat /dev/block/sdf17`（必须 67,108,864 B）；
   6. metadata 超级块只读：`dd if=/dev/block/by-name/metadata bs=4096 count=1`（或设备上有的 `dumpe2fs -h`），记录 mount count/last mount time。
4. **离线分析**：
   - `reserve5_analyze.py`：期望 post bootcount=1651、slot3、只有一个新 slot；若为 1652+，逐个新 slot 看 cmdline（`androidboot.mode=recovery`）和内容，再判 H6a 或“recovery + normal 两次 stock 启动”；
   - `parse_reserve5_log.py` 解析 tail：H1 下应为“无 `FX3E4LG1`/invalid”，且 `[0x03e00000,0x04000000)` 与 preimage 逐字节相同；
   - 确认 `[0,0x400000)` 仍全零（排除 §5-2 的 fd 0 误写路径）；
   - `validate_relaxed_diff.py` 确认只有 stock writer 的预期变化；
   - XBL 复位原因分类（H6b）；pstore 中搜 `FX3E4`、`init first stage started!`；
   - metadata：与最近已知值（post-run2 = 801）比较，只有在知道“每次 stock 启动的 mount 增量”和“期间 stock 启动次数”（由 reserve5 bootcount 计）后才有意义，作低优先级旁证。
5. **保持 STOP**；修复、执行测试和独立评审完成前不再做任何 5.15 启动。注意：恢复后 post image 与冻结 preimage 之间若不止一次 stock 启动，RUNBOOK 的 1651/slot3 窄验收不再适用，须按实际 bootcount 重算并记录原因。

## 8. 下一步计划

### 8.1 离线修复（E4f-r2，不碰设备）

按 §6 P0 修 wrapper（int pipe、有界非阻塞 ack、fd 0–2 预占、exec 失败显式复位），P1 作为 logger 策略修订。重跑现有静态检查，并新增类型断言和 §8.2 的执行测试。

### 8.2 执行型测试门槛（新增，必须）

- 在主机用 qemu-aarch64 user-mode（是否安装 `qemu-user-static` 由用户决定）或同逻辑的 x86_64 构建，在 `unshare -Urpm` + chroot 的假 rootfs 中运行 wrapper：假 `/init.stock` 打印令牌后退出；断言 ≤500 ms 内 exec；覆盖 fd 0–2 打开/关闭两种情形、pipe2/clone 失败注入、exec 失败注入（应显式退出/复位，不得循环）。
- logger 用假 `/proc/partitions` 和回环文件代替 sdf17，验证不写 `[62,64) MiB` 之外、不对 fd 0–2 写、环冻结策略生效。
- PID1 正确性不再以字符串匹配为依据。

### 8.3 因果阶梯（每步单独授权、一次性、不刷写）

1. **E4g（确认 H1 并验证 wrapper 通路）**：E4 原样 + 修复后的 wrapper + child 仅在 RAM drain kmsg（不轮询 `/proc`、不碰 sdf17）。预期同 E4：fastboot 消失后约 30 s 自动回 stock。若是，run1 hang 归因于 wrapper 死锁基本闭环，fork/exec 通路也被验证不改变 E4 的复位行为。若 E4g 也 hang，H1 不充分，转查 H5/H3，并需要非 USB 的 RAM/串口通道。
2. **5.15 UFS 写去风险**：在已证明能到 ADB 的 custom-init 路径（E2c 类）中，对 reserve5 尾区做一次 4 KiB `O_DIRECT|O_DSYNC`（或 pwrite+fsync）写并回读，全程 ADB 可见；把 H4 风险先放在可观测环境里验证。
3. **E4f-r2**：修复后 wrapper + 修订后 logger 策略，沿用 RUNBOOK 的收窄 postimage 验收。

### 8.4 E4f 方法是否需要修订

- **概念尚未被测试**，不能因 run1 hang 否定；run1 的直接原因是 wrapper 编码缺陷，与“并发写 reserve5”无关。
- 建议修订写盘策略：RAM 优先、批量/FUA 写、关键 kmsg 模式触发即时提交、reboot 标记后停 I/O、first-stage 证据不回绕、switch_root/second stage 后冻结退出。不建议把“等 stock init 完成 UFS/挂载后才写”作为唯一策略：若 E4 在 first-stage 挂载前或期间失败，那样什么都留不下；更合适的是“sdf17 一出现就低频小批量写 + fatal 模式即时提交”。
- 结构性盲区不变：若 E4 失败在 `ufs_qcom.ko`（`modules.load` 第 50 项）之前，任何基于 reserve5 的 userspace logger 都没有持久通道。若 E4g/E4f-r2 显示 E4 失败很早，应换通道：例如让失败路径落回 fastboot（需要 reboot-reason/PON reboot-mode 支持，属新的内核/模块变量），再用 reader-only 镜像在 stock 覆盖前收割 RAM；或使用与 stock 不重叠的持久 RAM 区。

## 9. 证据边界

- 结论来自源码、ELF 反汇编、内核配置、既有日志、主机 USB 日志和主机 ABI 复现；**没有设备运行时证明**。
- 置信度是基于证据的主观估计，不是统计量。
- 主机复现只证明 ABI 行为；`syncpipe[1]` 零初值依据 Linux exec 栈布局推断，但结论对其不敏感。
- 恢复后若 reserve5 tail 出现有效 E4f 记录，H1 即被推翻，应以 tail 内容重排。
- 本目录写入：`ANALYSIS.md`、`repro/pipe_ack_repro.c`、`repro/pipe_ack_repro.out`、`repro/init-start-disasm.txt`、`repro/e4-kernel-ikconfig-excerpt.txt`、`repro/host-kernel-usb-journal.txt`。未修改其他文件，未执行 git。
