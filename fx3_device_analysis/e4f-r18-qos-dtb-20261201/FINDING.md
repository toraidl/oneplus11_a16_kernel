# E4f-r18：QOS DTB 清零 UFS -22，但 SELinux policy 仍然卡死（2026-12-01）

镜像：`candidate/phase2-ufs-e4f-r18.img`
SHA256：`6ada9eabb74f9e43ecf006874ac45e031ac4f07d09a53c781fb46c16d6812637`

## 1. 变量

相对 r17 只换 DTB：

- CPIO：r17（移除 oplusreserve2 + devkmsg）
- cmdline：r17
- DTB：`dtb-v3e-qos.dtb`（`f7686af1...`）

字节级核对：两个 DTB 仅 `/soc/ufshc@1d84000` 增加 6 个属性
（`interconnects`、`interconnect-names`、`qcom,ufs-bus-bw,*`），
无删除、无其他节点/属性变化。

## 2. 结果

- UFS `-22` 相关日志：**0 条**（`failed (-22) to get ib/ab`、
  `set bus vote failed -22`、`update_bus_bw_vote: failed -22` 均未出现）。
  QOS DTB 的修复在 stock-init 路径上同样成立。
- 卡点不变：日志停在 1.912113 s 的
  `init: Loading SELinux policy`，之后整机静默，UFS 日志线程也不再
  输出，设备无 adb/fastboot/9008。
- 需要用户物理 PS_HOLD 重启；回到 stock 4.19.325-perf+，
  boot_id `2687cdc4-f6fe-4795-8696-24b57c84de3f`。

后镜像：`6eede213...`，tail `72d4cdbc...`，1405 条记录，
`lost_count=0`，`valid=true`。

## 3. 结论

- UFS ICC/时钟投票缺陷**不是** SELinux policy 卡死的原因；r17 与 r18
  的卡点完全一致。
- 卡死发生在 init 把策略写入 kernel 的过程中或紧随其后：
  r17 已看到内核打印 policy capability 行（1.764 s），r18 在
  `Loading SELinux policy` 后立即静默。
- 由于日志线程也停止，无法区分“内核 oops/panic”“D 状态挂死”和
  “UFS I/O 队列卡死”；PS_HOLD 断电又丢失了 ramoops。
- 内核配置确认：`PANIC_ON_OOPS=y`、`DETECT_HUNG_TASK=y`、
  `SOFTLOCKUP_DETECTOR=y`、`PSTORE_RAM/CONSOLE/PMSG=y`，ramoops
  已在 5.15 启动日志中注册（0xb0000000，4 MiB）。

## 4. 下一步（r19）

在 wrapper 中把 procfs 挂到 `/proc2`，exec stock init 前设置：

- `kernel.panic=10`（温重启，保住 ramoops）
- `kernel.panic_on_oops=1`
- `kernel.hung_task_timeout_secs=30`、`hung_task_panic=1`、
  `hung_task_all_cpu_backtrace=1`
- `softlockup_panic=1`、`softlockup_all_cpu_backtrace=1`

若卡死是 oops 或 D 状态挂起，内核会自动 panic 并温重启，panic 栈写入
pstore；stock 起来后立即读 `/sys/fs/pstore/dmesg-ramoops-0`。若设备
仍不自动重启，则说明是硬锁死（中断关闭），需要另找通道。

## 5. 回退

pre 镜像已保存；设备当前 stock；未 flash/erase/format/EDL。
