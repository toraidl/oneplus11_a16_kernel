# E4f-r19：panic-on-hang 捕获未成功（2026-12-01）

## r19a（构建错误，已废弃）

`candidate/phase2-ufs-e4f-r19.img`（`0a8f13f5...`）以**原始 stock CPIO** 为基底，
丢失了 r14 的 `modules.load` 顺序与 `modules.options`；启动后早期复位，reserve5
全零。与 wrapper 代码无关，是打包基底错误。

## r19b（修正 CPIO 后）

`candidate/phase2-ufs-e4f-r19b.img`（`ac6e43ae...`）以 r17 CPIO 为基底，仅替换
`/init`；wrapper 挂 `/proc2` 并设置 panic/hung_task/softlockup 捕获。

- reserve5 仅 18 条记录（1 个 4 KB 块），停在时间戳 0 的早期启动；
- 设备约 22 s 后自动回 stock，未出现 adb 中的 5.15 用户态；
- `/sys/fs/pstore` 为空；
- 说明：要么内核在 1.4 s 左右锁死，要么 logger 的后续写被 SELinux policy
  load 挡住；PS_HOLD/冷复位丢失 ramoops。

## 结论

panic-on-hang 的 **pstore 通道不可用**（冷复位丢失 ramoops）；需要绕过
SELinux 检查的持久通道或 UART。r19b 仍确认了 QOS DTB 下无 UFS -22。
