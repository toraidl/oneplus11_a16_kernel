# E4f-r17：越过 oplusreserve2 等待，卡在 SELinux policy load（2026-12-01）

镜像：`candidate/phase2-ufs-e4f-r17.img`
SHA256：`497840eb6e48c476664d30b4873cf8881ec33c64fea25e3f3c05fd9d06b21eba`

## 1. 变量

相对 r14 CPIO（`e4f-r14-flush-20261201/candidate/initramfs-stock-e4f-r14.cpio.gz`）：

1. 删除 `oplus.fstab` 与 `fstab.qcom` 中三条 `oplusreserve2` 条目；
2. cmdline 前置 `printk.devkmsg=on`（r16b 已验证可生效）。

kernel、DTB（clockfix）、其余 CPIO 条目不变。

r16b 已证明：5.15 暴露的是 `opporeserve2`，stock fstab 等的是
`oplusreserve2`，first-stage 在 uevent 上等待约 10 s 后重启。r17 移除
该等待，用于暴露下一阶段。

## 2. 结果

设备启动后 **未在 300 s 内回到 stock ADB**，主机侧 USB 完全消失
（无 adb/fastboot/9008）。用户物理长按电源重启后设备回到 stock
4.19.325-perf+ #155，boot_id `7fa673e0-18c3-4563-afda-9546be5fea4a`。
stock boot_dmesg 记录 `PM: POWER ON by CBLPWR, POWER OFF by PS_HOLD`，
确认是物理 PS_HOLD 重启。

重启后立即抓取 reserve5 后镜像，5.15 日志完整保留：

- post image SHA256：`98a980a11f9741d330cbf3ed1e51c2dfa2718e38a4456841ae41cfa7d64c5afa`
- tail（offset 62 MiB，2 MiB）SHA256：`7ea6e9616e4a89202489fb90c90377ac44462d92cd1e92b1e6313f6fdb78865b`
- 1440 条记录，`lost_count=0`，`seq_gap_count=0`，`valid=true`

## 3. 时间线（5.15 日志）

| 时间 | 事件 |
|---|---|
| 0.75 s | first stage started，开始加载模块 |
| 1.51 s | `dt_fstab`、metadata 挂载 |
| 1.564 s | 创建 dm-0..dm-12 逻辑分区 |
| 1.571 s | `/system` 以 erofs 挂载成功，`Switching root to '/system'` |
| 1.573–1.585 s | `/system_ext`、`/product`、`/vendor`、`/odm`、`/mnt/vendor/my_*` 全部 erofs 挂载成功 |
| 1.697 s | `secValue = 1`、`Using Android DT directory` |
| 1.699 s | `Opening SELinux policy` |
| 1.707 s | `Loading SELinux policy` |
| 1.760 s | 最后一次 UFS `-22 failed to get ib/ab`（T103） |
| 1.764 s | 内核打印 SELinux policy capability 行（network_peer_controls 等） |
| 之后 | **日志完全停止**；UFS `-22` 刷屏同时停止；设备无 USB，直到物理重启 |

## 4. 结论

- r17 **成功越过** `oplusreserve2` 等待：first-stage 完成了 metadata、
  super 逻辑分区、system/vendor/product/system_ext/odm 的挂载，并切换
  根到 `/system`。
- 卡点推进到 **SELinux policy 加载**：内核已开始解析策略（打印
  capability 行），随后整机静默。
- 日志线程本身写 `sdf17`；UFS `-22` 工作队列与日志在同一时刻停止，
  说明 UFS I/O 队列被卡住（或内核在该点死锁），而不是简单的 init
  等待。设备无 USB 是因为 init 还没走到 USB gadget 配置。
- 目前不能区分“SELinux 策略解析死锁”与“policy/后续 exec 的 UFS 读
  挂起”；两者都与 UFS 时钟/投票缺陷（`qbsd=NULL`，`-22`）在同一
  时间点重合。

## 5. 下一步（r18）

单变量：把 DTB 从 clockfix 换成已验证的 `dtb-v3e-qos.dtb`
（`f7686af17a972b6d91ce7e6ef84457fe879d3985b72184067c2c1f7e4ef05786`）。
该 DTB 只增加 6 个 UFS bus-bw 属性，已在本 kernel/本机证明 `-22` 清零、
UFS 枚举与 ADB 正常。

判别：

- 若 r18 越过 SELinux policy 并继续启动 → `-22`/时钟投票缺陷是卡死
  根因；
- 若仍在同一位置静默 → 与 `-22` 无关，下一轮用 wrapper 预读
  system/vendor/super 设备定位具体挂起的 I/O。

## 6. 回退

- r17 前镜像已保存：`raw/oplusreserve5-pre.img`；
- 设备已回 stock 4.19.325 #155；
- 未做任何 flash/erase/format/EDL，仅临时 fastboot boot 与 sdf17 尾部
  日志区写入。
