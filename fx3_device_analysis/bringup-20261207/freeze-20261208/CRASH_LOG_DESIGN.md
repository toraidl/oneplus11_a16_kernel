# 崩溃/卡死日志系统设计（基于 opporeserve5 / PHOENIX2.0）

## 结论先行

**reserve5 机制没有失效。** 实测链路：

```
sysrq 'w'
  → dmesg 出现 "sysrq: Show Blocked State"
  → opporeserve5 槽 6（offset 16 MB）同步出现同样内容
```

写回驱动 `oplus_kmsg_wb`（`[op_kernel_log]` 标签）持续 500 ms 刷盘，
分区里有 98 条模块自身日志、17 处 `FX3 S6E3HC3` 标记、多个 5.15 启动的
uptime 段（0–500 / 500–999 / 1000–1499 / 2000–2499 s），`PHOENIX2.0` 头
bootcount=2110、8 槽 × 2 MiB 轮转正常。

**真正缺的是「谁去触发转储」。** 历史 boot 里模块自己 dump 出的配置为：

```
lockup_config ... panic=0 panic_on_warn=0 panic_on_oops=0
hung_task_timeout_secs=0 hung_task_panic=0 softlockup_panic=0
hardlockup_panic=-2 panic_on_rcu_stall=0 hung_task_all_cpu_backtrace=0
```

全部关闭，且 `sysrq=0` —— 卡死时内核没有任何理由写日志，所以
`opporeserve5` 里搜不到 `Show Blocked State` / `watchdog: BUG`。

## 分区与格式（已验证）

| 项 | 值 |
|---|---|
| 分区 | `opporeserve5` = `/dev/block/sdf17`，GPT `PARTNAME=opporeserve5` |
| 头偏移 | 4 MiB，`struct { u64 bootcount; char magic[12]="PHOENIX2.0"; ... }` |
| 槽位 | 槽号 = `bootcount % 8`，每槽 512 × 4 KiB = 2 MiB |
| 写回驱动 | `oplus_kmsg_wb`，参数 `continuous=Y` |
| 分区定位 | 先 `PARTLABEL=oplusreserve5`，失败回退 `PARTLABEL=opporeserve5` |
| panic 钩子 | `panic_notifier` 注册，panic 时 `blkdev_issue_flush` |

## 设计（四层）

### L1 触发（已实装，运行时生效，KSU 启动脚本固化）

`/data/adb/service.d/fx3-crash-capture.sh`：

```sh
echo 1  > /proc/sys/kernel/sysrq
echo 60 > /proc/sys/kernel/hung_task_timeout_secs
echo 1  > /proc/sys/kernel/hung_task_panic
echo 1  > /proc/sys/kernel/softlockup_panic
echo 1  > /proc/sys/kernel/panic_on_oops
echo 1  > /proc/sys/kernel/panic_on_rcu_stall
echo 1  > /proc/sys/kernel/hung_task_all_cpu_backtrace
echo 20 > /proc/sys/kernel/panic
```

效果：任意任务 D 状态超 60 s / 软锁死 / oops / RCU stall → panic →
自动写回槽位 → 20 s 后热重启 → 转储保留（热重启不断 DDR）。

### L2 用户态兜底看门狗（待做）

内核 `hung_task` 只覆盖 D 状态任务。SurfaceFlinger 这类**用户态卡住**但
内核任务都正常的情况，需要用户态看门狗（对应 4.19 的 `shortc` 机制）：
监测 SF / binder 心跳，超时后 `echo l` + `echo w` 到 sysrq-trigger 留下现场，
再 `echo c` 触发 panic 收尾。

### L3 收集器（待做，可选）

开机把当前 `bootcount % 8` 槽位的 2 MiB 拷到
`/data/vendor/fx3_crash/<时间戳>/kmsg.bin`，保留 10 份。
好处：不用每次 `dd` 64 MB 分区；也能直接进 git（文本化后）。

### L4 主机侧（已就位）

`dmesg -w` 流式抓取 + kprobe（`dsi_display_check_status` / `dsi_panel_set_lp1`
进出）作为补充，卡死瞬间主机侧不会丢日志。

## 已验证 / 未覆盖

- 已验证：写回链路（sysrq 'w' 端到端）、分区格式、槽位轮转、驱动参数。
- 未覆盖：`hardlockup_panic`（当前内核无 hardlockup detector，
  `hardlockup_panic` 文件不存在）——真正的 CPU 硬锁只能靠看门狗复位，
  要覆盖需重编内核开 `CONFIG_HARDLOCKUP_DETECTOR`。
- 未覆盖：冷断电（长按电源）会丢最后 500 ms，且可能整段丢失；
  这就是上次卡死的现场丢失原因。

## 验收方法

1. 非破坏性：`echo w > /proc/sysrq-trigger`，确认 `opporeserve5` 当前槽位出现
   `Show Blocked State`（已通过）。
2. 破坏性（一次）：`echo c > /proc/sysrq-trigger` → panic → 20 s 后重启 →
   当前槽位应包含完整 oops 上下文。
3. 真实卡死：复现后不再需要长按电源等待，60 s 自动 panic 并保留现场。
