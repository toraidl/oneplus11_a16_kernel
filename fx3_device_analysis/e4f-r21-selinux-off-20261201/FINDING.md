# E4f-r21：`selinux=0` 未被内核识别，卡点锁定在 SELinux 策略提交（2026-12-01）

镜像：`candidate/phase2-ufs-e4f-r21.img`
SHA256：`909bec0e7a867d3cfcf8b75b9a7c735a3a7d0d3f292ff86bfba43d681c138d20`

## 1. 变量

r18（r17 CPIO + QOS DTB + r14 wrapper）的 cmdline **最前面**加
`selinux=0`，其余不变。

## 2. 结果

- 内核日志明确把 `selinux=0` 列为
  `Unknown kernel command line parameters ... will be passed to user space`：
  该 5.15 内核未启用 `CONFIG_SECURITY_SELINUX_BOOTPARAM`，`selinux=`
  不是有效启动参数，SELinux 仍初始化并加载策略。
- 日志仍走到 `init: Loading SELinux policy`（1.840 s），内核打印
  capability 行（1.898 s，含 unknown 9/12）。
- 1.927 s 出现一条 `avc: denied { read } ... permissive=1`
  （pid=122，logger 读已删除的 /dev/kmsg）。
- **没有** stock 启动中紧随 capability 行的
  `audit type=1403/1404 ... enforcing=1`（stock 在 capability 后约
  123 ms 出现），也没有 `selinux: Loaded file context` 或
  `init second stage started`。
- reserve5 共 1418 条记录，之后静默；设备挂死，120 s 内未回 stock。

## 3. 结论

- `selinux=0` 这条路在当前内核配置下无效；要真正禁用 SELinux 必须
  改内核配置/加 bootparam 支持。
- 卡点不是“策略加载完成后的 init 下一步”，而是 **策略提交阶段**：
  内核已解析策略并打印 capability，但从未发出 1403/1404 完成审计，
  说明 `security_load_policy`/`selinux_policy_commit` 路径没有返回。
- 这与 r19/r20 的现象一致：策略提交持有 SELinux 锁，logger 的块设备
  写和 watchdog 的 procfs 读都被 SELinux 检查挡住，栈只进了 ramoops，
  冷复位丢失。

## 4. 下一步

已交给 SWE-2.1 Max 做离线根因分析（services.c 两阶段加载、sidtab、
synchronize_rcu、avc_ss_reset、OPPO/Qualcomm 回移、KASAN）。优先考虑：

1. 内核侧 kmsg/panic dumper 直接写 sdf17（绕过 SELinux）；
2. 重新编译内核打开 `CONFIG_SECURITY_SELINUX_BOOTPARAM` 后用
   `selinux=0` 验证；
3. 检查策略提交路径的锁/RCU 死锁。

## 5. 回退

设备已回 stock 4.19.325-perf+（boot_id 124b5061...），STOP 已恢复；
未 flash/erase/format/EDL。
