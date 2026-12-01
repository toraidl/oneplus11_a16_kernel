# E4f oplusreserve5 预启动日志器

日期：2026-11-30  
状态：离线构建与静态审计完成；**未执行、未启动、未刷写镜像**。

## 产物与哈希

| 项目 | 值 |
|---|---|
| 镜像 | `candidate/phase2-ufs-e4f.img` |
| 镜像大小 | 53,633,024 bytes |
| 本轮镜像 SHA256 | `7aea45bdb2f7c55e2d0b2132952d41071cfeda3cdcc91356632ddd6f08edcdad` |
| 上一版镜像 SHA256 | `27a2eb7ac140265ade26f62aaaed5df9f25b2dc0e5fc0f677810b80b2545bcf0` |
| 静态 wrapper/logger ELF SHA256 | `c2af00bd3572d25ab3deabad841fdf1eb5b0aab8c787a64bb5891f5979a4a204` |
| C 源码 SHA256 | `见 SHA256SUMS` |
| 重命名后的 `/init.stock` SHA256 | `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285` |
| E4 kernel SHA256 | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| E4 DTB SHA256 | `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b` |
| E4 cmdline SHA256 | `638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5` |

## 实现

- 从固定的 E4 CPIO 生成 newc：原 `/init` 仅改名为 `/init.stock`，内容及元数据保持不变；新增静态 `/init`。原有 `/fstab.qcom`、`/oplus.fstab`、AVB 文件和全部 **50 个** `.ko` 文件内容均逐项比对一致。
- 使用 E2 clang r450784e 编译 AArch64 静态 ELF。PID 1 wrapper 创建缺失的 `/dev/kmsg`（1:11）、`/dev/console`（5:1）和 `/dev/null`（1:3），fork 一个 logger 子进程；不预载模块，不挂载 `/proc` 或 `/sys`。child 确认已打开 kmsg reader 后通过 pipe ack；仅收到 ack 时父进程写 `FX3E4: LOGGER_ARMED`，pipe/fork/ack 不成立时写 `LOGGER_ARMED_UNCONFIRMED`，fork 失败另写 `FORK_FAIL`，所有路径继续直接 exec `/init.stock`。父进程 marker 使用处理 EINTR/short write 的 `write_all`。
- child 以 `O_RDONLY|O_NONBLOCK` 打开 `/dev/kmsg`，保留内核原始记录、seq 与 continuation flags，并将记录写入 4 MiB RAM ring。它把 `/proc/partitions` 读到 EOF（16 KiB buffer，循环处理 EINTR/short read），每 500 ms 扫描 `sdf17`，空闲时 sleep 150 ms。
- 打开 `/dev/sdf17` 前，先以 `newfstatat(..., AT_SYMLINK_NOFOLLOW)` 确认节点是 block device 且 `st_rdev` 的 major/minor 匹配 `/proc/partitions`；错误节点先 unlink 并重建。打开时使用 `O_NOFOLLOW`，随后再 `fstat` 验证 fd，只有验证通过才 ioctl/open reserve5 通道。容量仍须经 `BLKGETSIZE64` 确认为至少 64 MiB。
- 持久区仅限分区相对 `[62 MiB, 64 MiB)`：一页 4 KiB header 加 511 个 4 KiB 数据块。每条记录保存单调 seq、flags、长度和数据；块与 header 有 CRC，块带 commit 字段。块写、header 写分别执行 4 KiB 对齐 pwrite 与 fsync。RAM ring 只有在实际淘汰尚未复制到 disk block 的记录时才增加 RAM loss；已复制进 pending block 的记录不计 loss。disk ring 重写已占用 block 时明确记 `DISK_RING_WRAP` 和 overrun。EINTR、短写、seq gap、EPIPE、容量错误、reserve5 open/pwrite/fsync 错误记录到 RAM/kmsg 并带错误值/偏移。
- host parser 除 CRC/commit 外，校验 `head == blocks_written % block_count`、当前有效 block 序列窗口与 `blocks_written`、记录最大 seq 不超过 header `total_seq`；CLI 和 JSON 显示 `lost_count`、seq-gap 数和缺失条数，并导出文本。合成自测覆盖三项 header consistency、loss summary、CRC/commit 和 CLI/JSON。另有只读 diff 工具及合成边界自测。
- 镜像为 Android boot header v2、4096-byte page，嵌入的 kernel、DTB 和 cmdline 与 E4 输入逐字节一致。CPIO/gzip 与 boot image 两次连续重建产物哈希一致，gzip mtime 为 0。


## PID1 pipe deadlock fix（run1 hang）

上一版镜像 `27a2eb7ac140265ade26f62aaaed5df9f25b2dc0e5fc0f677810b80b2545bcf0`
在 E4f run1 中实际 hang：`source/init_e4f.c` 曾把同步 pipe 声明为
`long syncpipe[2]`，而 `pipe2` 只写入两个 32-bit int。`syncpipe[0]`
被读成“读端|写端<<32”，`syncpipe[1]` 是未初始化的 0；child 把 `'R'`
ack 写到 fd 0，parent 关的也是 fd 0，真正的写端一直开着，parent 的
`read()` 永久阻塞，`execve("/init.stock")` 从未执行。stock init 和
50 个模块因此全未运行，没有 UFS/USB/PMIC；E4 kernel 的
`CONFIG_PANIC_TIMEOUT=-1` 且无 QCOM watchdog，所以设备稳定 hang。

当前镜像改为：

- `int syncpipe[2]` + `_Static_assert(sizeof(int) == 4)`；
- 启动时把 fd 0/1/2 绑到 `/dev/null`；
- ack 读改为非阻塞 + 1 s 超时，超时记录 `LOGGER_SYNC_TIMEOUT` 后仍 exec；
- `execve` 失败记录 `EXEC_FAIL` 并显式 `reboot`/`exit`，不再无限循环；
- logger 的 sdf17 打开 fd 不会落到 0/1/2。

`tools/audit_e4f.py` 新增
`pid1_pipe_ack_fd_and_exec_safety` 检查；当前 24/24。E4f run1 测试的是
旧镜像 `27a2...`，当前 `c9598b3c...` 尚未上机。Opus 5.5 的反汇编与
host ABI 复现在 `../review-e4f-hang-opus-20261130/`。

## H1 硬化与 QEMU virt 执行门

在执行门审查中又修复了 4 个会把等待变成无界或把错误 fd 带进 exec 的缺陷：

- `ensure_std_fds()` 现在返回错误，并用 `fstat` 校验 fd 0/1/2 都是 `/dev/null`（char 1:3）；open/dup3/fstat 任一失败都走 `STD_FDS_FAIL` + reboot/exit，不再静默继续。
- ack pipe 改为 `pipe2(O_NONBLOCK | O_CLOEXEC)`，不再依赖可能失败的 `F_SETFL`。
- ack 循环对 `EINTR`/`EAGAIN` 限 120 次；deadline 仍为 1 s，单调时钟失败时也有 1.2 s 量级上界；超时/EOF/错误都记录后继续 exec。
- kmsg、sdf17 和诊断输出 fd 全部 `O_CLOEXEC`；exec 后不再泄漏 pipe/kmsg/块 fd。exec 失败统一走 `fatal_reboot()`。
- 修正 arm64 `O_NOFOLLOW` ABI：arm64 的 `O_NOFOLLOW` 是 `0100000`，原来的 `00400000` 是 `O_LARGEFILE`，导致 `/dev/sdf17` 的 open 会跟随符号链接。源码加静态断言，审计新增 `arm64_open_flag_abi`（当前 24/24）。

当前镜像 `7aea45bdb2f7c55e2d0b2132952d41071cfeda3cdcc91356632ddd6f08edcdad`（53,633,024 B），wrapper `c2af00bd3572d25ab3deabad841fdf1eb5b0aab8c787a64bb5891f5979a4a204`（22,464 B），`/init.stock` 仍 `8773fd85...`；审计 24/24 并通过确定性重建。

主机用真实 E4 内核（`5e97d120...`）在 `qemu-system-aarch64 -M virt` 中跑了 13 个场景：正常、fd 全开/全闭/部分关闭、kmsg 不可打开、exec 失败、null 不可打开、dup3 失败、ack delay/drop/EINTR/clock/fcntl。最终 wrapper 13/13 通过：正常 exec 0.008 s，ack 失败路径 ≤1.34 s，旧 ABI red control 超时挂起；详见 `../host-exec-gate-20261201/VM-GATE.md`。

边界：QEMU `virt` 没有 UFS、没有 50 个模块、没有真实 stock init，也没有块写入；H2 写行为和手机端仍未验证，镜像仍未上机。

## H2 写行为修复（容量、冻结）

H2 复跑发现三个安全缺陷，已在同一源码修复：

- `/proc/partitions` 中 `sdf17` 的 1 KiB block 数必须精确等于 65,536（64 MiB），否则记录 `RESV5_PROC_GEOMETRY` 并零写退出。
- `BLKGETSIZE64` 从“至少 64 MiB”改为“必须精确等于 64 MiB”；fake 分区报小、实际 backend 64 MiB 的情况现在零写。
- ring 写满 511 个 data block 后置 `disk_frozen`，记录 `DISK_FROZEN_FULL`，不再覆盖首阶段记录。
- 连续 4 次 block/header pwrite/fsync 失败后置 `disk_frozen`，记录 `DISK_FROZEN_EIO`，不再无限重试。

当前镜像 `7aea45bd...`（wrapper `c2af00bd...`，22,464 B），审计 24/24。H2 复跑：normal 通过；fake-low 零写；32 MiB backend 零写；ring 冻结在 `blocks_written=511`、`head=0`、`lost_count=0` 且 parser valid；persistent EIO 在 4 次 fsync 错误后冻结、raw 不变。详见 `../h2-write-gate-20261201/H2-GATE.md` 的“修复后复跑”。

边界：E4 kernel 无 virtio-blk，H2 使用 USB/SCSI 后端；短写/pwrite EINTR/node replacement 未注入；PARTNAME、父设备和起始扇区仍未由 wrapper 核验。设备端 UFS 与 U 仍 NO-GO。

## 验收结果

`candidate/evidence/static-checks.json` 中 24/24 项通过：原有 CPIO/stock init/fstab/AVB/50 模块、ELF、E4 boot image 与 reserve5 几何检查，加上 sdf17 验证顺序、proc EOF 读取、idle cadence、loss accounting、ack markers、parser consistency 与 runbook 条目检查。parser 与 diff 自测通过；两次连续重建的 wrapper/CPIO/gzip/image SHA256 完全一致。

`tools/parse_reserve5_log.py --self-test` 覆盖有效合成记录、header head/blocks_written/total_seq consistency、CRC/commit 校验、seq gap/lost 统计及 CLI/JSON 输出。`tools/check_reserve5_diff.py --self-test` 覆盖仅尾区变化接受和尾区外变化拒绝。未来一次性设备运行的收窄验收步骤与结果矩阵见 [RUNBOOK.md](RUNBOOK.md)。

## 证据边界与剩余风险

- 所有验证都是本机离线静态/合成验证。没有执行镜像或设备启动。目录中有 reserve5 preimage，但没有对应 postimage，未做实镜像差异审计；diff 工具目前只通过合成自测，不能证明实际设备写入范围。
- `RUNBOOK.md` 所述窄验收假设恰好一次 stock boot；冻结 preimage 推导 bootcount 1650→1651、slot3。换 preimage 必须重新计算，缺少同次 `/proc/boot_dmesg` bound、bootcount delta 不为 1 或 validator 失败时均 NO-GO。
- 若 UFS/sdf17 在 stock init 故障前未就绪，日志只能留在易失 RAM ring/kmsg，复位后没有 reserve5 持久记录；因此“无 reserve5 数据”不等于“没有启动错误”。
- userspace logger 依赖调度与存储写入，不具备 panic、总线 hang、硬复位或 watchdog 下的最后日志保证；fsync 也不证明数据已越过设备的所有缓存。
- 62–64 MiB 是本实验限定的写区，现有 donor 几何不显示与已知 UEFI/kernel_log 区重叠；但所有 OPLUS/UEFI/userspace reserve5 写入者的尾区所有权仍未完全证明。
- fork 失败时 wrapper 记录可见错误并继续 exec；没有 logger RAM ring 或持久日志。logger 中途退出/卡住也无法由本格式单独证明其继续存活。

## 重建与校验

按 [REBUILD.md](REBUILD.md) 从固定 E4 输入重建。完成后在本目录执行 `sha256sum -c SHA256SUMS`。不要把本产物描述为设备运行或启动验证结果。
