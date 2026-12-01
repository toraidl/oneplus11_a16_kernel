# E4f-r20：独立 watchdog 快照也未落盘（2026-12-01）

镜像：`candidate/phase2-ufs-e4f-r20.img`
SHA256：`e3bd6eb8a7a702f49efcf1c8eb41d1c7c176298f014b35d0065692c5625b7818`

## 变量

在 r19b 基础上，于 logger fork 之前再 fork 一个 watchdog：

- 自建 `/proc3` procfs；
- 扫描 `/proc3/partitions` 找到 sdf17，建 `/dev/sdf17w`；
- 每秒读 `/proc3/1/stat`；PID1 连续 3 次 R/D 时读 `wchan`、`syscall`、
  `stack`；
- 把快照 pwrite 到 reserve5 最后一页 `0x3FFF000`（U-lite 验证过的位置）
  并 fsync。

## 结果

- `0x3FFF000` 页读取为**全零**，watchdog 没有写出任何快照；
- reserve5 仅 35 条记录（2 个 4 KB 块），仍在时间戳 0 的早期启动；
- 设备约 22 s 后回 stock，pstore 为空。

## 解释

logger 在磁盘打开后写入了最初 35 条记录；SELinux policy load 开始后，
logger 的后续 pwrite 与 watchdog 的 procfs 读取都被 **SELinux 检查**
挡住（policy load 持有锁/策略状态不一致），因此两者都无法继续。
22 s 复位很可能是 `softlockup_panic=1` 触发（r17/r18 无此设置时可挂数
分钟），但栈只进了 ramoops，冷复位后丢失。

## 下一步

1. 确认是否有 UART 可用（最直接）；
2. 若无 UART，做一个内核侧 kmsg/panic dumper，在 softlockup/panic 路径
   直接写 sdf17，绕过 SELinux 用户态检查；
3. 或先做 `selinux=0` 单变量，确认卡死是否确实在 policy load。
