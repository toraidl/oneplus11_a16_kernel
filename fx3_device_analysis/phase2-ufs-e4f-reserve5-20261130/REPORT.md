# E4f oplusreserve5 预启动日志器

日期：2026-11-30  
状态：离线构建与静态审计完成；**未执行、未启动、未刷写镜像**。

## 产物与哈希

| 项目 | 值 |
|---|---|
| 镜像 | `candidate/phase2-ufs-e4f.img` |
| 镜像大小 | 53,628,928 bytes |
| 镜像 SHA256 | `3b5fb7e411eed88cf745ef7df557896476424443a1973e7d5f3b511a8e7b44f8` |
| 静态 wrapper/logger ELF SHA256 | `cef4efb2437b4a15f6c564e524759ab0c6d4ec6a1949e03e5964f3b6d95bdde8` |
| C 源码 SHA256 | `见 SHA256SUMS` |
| 重命名后的 `/init.stock` SHA256 | `8773fd85c7cabc2172622a4afb8b4a7bc99da604c7338abf75bd33ce54b51285` |
| E4 kernel SHA256 | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| E4 DTB SHA256 | `76686b73d53d0820764db9fabea657c5cf82be22fa9be2ab33d65176d200a07b` |
| E4 cmdline SHA256 | `638796b8b985e0ca3b4104c1fbf7384ce730899159dfa42f90f2019ad6cfc4a5` |

## 实现

- 从固定的 E4 CPIO 生成 newc：原 `/init` 仅改名为 `/init.stock`，内容及元数据保持不变；新增静态 `/init`。原有 `/fstab.qcom`、`/oplus.fstab`、AVB 文件和全部 **50 个** `.ko` 文件内容均逐项比对一致。
- 使用 E2 clang r450784e 编译 AArch64 静态 ELF。PID 1 wrapper 创建缺失的 `/dev/kmsg`（1:11）、`/dev/console`（5:1）和 `/dev/null`（1:3），fork 一个 logger 子进程；不预载模块，不挂载 `/proc` 或 `/sys`。父进程在 child 打开 kmsg reader 后写 `FX3E4: LOGGER_ARMED`，随后直接 `execve("/init.stock", {"/init", NULL}, {"PATH=/sbin:/system/bin", NULL})`。fork 失败仍继续 exec。
- child 以 `O_RDONLY|O_NONBLOCK` 打开 `/dev/kmsg`，保留内核原始记录、seq 与 continuation flags，并将记录写入 4 MiB RAM ring。它等待 stock init 提供 `/proc/partitions` 中的 `sdf17`，再按 major/minor 创建设备节点并打开分区；通过 `BLKGETSIZE64` 确认容量至少 64 MiB。
- 持久区仅限分区相对 `[62 MiB, 64 MiB)`：一页 4 KiB header 加 511 个 4 KiB 数据块。每条记录保存单调 seq、flags、长度和数据；块与 header 有 CRC，块带 commit 字段。块写、header 写分别执行 4 KiB 对齐 pwrite 与 fsync；EINTR、短写、seq gap、EPIPE、容量错误、reserve5 open/pwrite/fsync 错误会进入 RAM ring 和/或 kmsg，并包含错误值及偏移。环形覆盖累加 lost 计数。
- host parser 验证 header/block CRC、commit、记录顺序和 seq gaps/lost，并导出文本；独立 diff 工具校验 pre/post reserve5 镜像的尾区外字节相同。
- 镜像为 Android boot header v2、4096-byte page，嵌入的 kernel、DTB 和 cmdline 与 E4 输入逐字节一致。CPIO/gzip 与 boot image 两次连续重建产物哈希一致，gzip mtime 为 0。

## 验收结果

`candidate/evidence/static-checks.json` 中 14/14 项通过：CPIO 内容/元数据保留、`/init.stock` 哈希、fstab/AVB、50 个模块、静态 AArch64 ELF、wrapper syscall 约束、reserve5 几何、boot header 与输入组件、parser 与 diff 自测、确定性重建。

`tools/parse_reserve5_log.py --self-test` 覆盖有效合成记录、CRC/commit 校验、seq gap 与损坏检测。`tools/check_reserve5_diff.py --self-test` 覆盖仅尾区变化接受和尾区外变化拒绝。

## 证据边界与剩余风险

- 所有验证都是本机离线静态/合成验证。没有执行镜像或设备启动。目录中有 reserve5 preimage，但没有对应 postimage，未做实镜像差异审计；diff 工具目前只通过合成自测，不能证明实际设备写入范围。
- 若 UFS/sdf17 在 stock init 故障前未就绪，日志只能留在易失 RAM ring/kmsg，复位后没有 reserve5 持久记录；因此“无 reserve5 数据”不等于“没有启动错误”。
- userspace logger 依赖调度与存储写入，不具备 panic、总线 hang、硬复位或 watchdog 下的最后日志保证；fsync 也不证明数据已越过设备的所有缓存。
- 62–64 MiB 是本实验限定的写区，现有 donor 几何不显示与已知 UEFI/kernel_log 区重叠；但所有 OPLUS/UEFI/userspace reserve5 写入者的尾区所有权仍未完全证明。
- fork 失败时 wrapper 记录可见错误并继续 exec；没有 logger RAM ring 或持久日志。logger 中途退出/卡住也无法由本格式单独证明其继续存活。

## 重建与校验

按 [REBUILD.md](REBUILD.md) 从固定 E4 输入重建。完成后在本目录执行 `sha256sum -c SHA256SUMS`。不要把本产物描述为设备运行或启动验证结果。
