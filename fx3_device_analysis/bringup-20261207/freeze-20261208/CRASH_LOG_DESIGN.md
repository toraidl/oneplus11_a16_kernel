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

## 实装（2026-12-08）

### 设备端（KernelSU 启动脚本，重启后自动执行）

| 路径 | 作用 |
|---|---|
| `/data/adb/service.d/fx3-crash-capture.sh` | 打开全部触发开关（sysrq、hung_task_panic 60 s、softlockup/RCU stall/oops panic、panic=20），并重新挂 4 个面板锁 kprobe |
| `/data/adb/service.d/fx3-boot-snapshot.sh` | 每次开机把**上一槽**（`(bootcount-1) % 8`）整段 2 MiB 拷到 `/data/local/tmp/fx3_crash/<ts>/slot.bin`，保留 10 份 |

快照器细节：

```sh
# 头部在 4 MiB（第 1024 个 4 KiB 块），槽 i 起始块 = 1025 + i*512
bc=$(dd if=$PART bs=4096 skip=1024 count=1 | od -An -tu8 -N8)
prev=$(( (bc - 1) % 8 ))
dd if=$PART bs=4096 skip=$((1025 + prev*512)) count=512 of=$out/slot.bin
```

存放位置必须用 `/data/local/tmp/fx3_crash`：`/data/vendor` 是 700，
adb（shell 用户）无法穿越，文件权限再开也没用。

### 主机端还原

```sh
adb pull /data/local/tmp/fx3_crash/<ts>/slot.bin .
python3 tools/fx3_slot_timeline.py slot.bin slot.txt
```

槽是环形写入、写游标未知，直接按字节读是乱序的；工具按 `[uptime]`
排序输出 `uptime / 优先级 / 任务 / 内容`，实测一次槽 19,020 行、
556 s → 6,655 s 连续时间线。日志突然断掉的最后一屏就是卡死现场。

## 删除操作安全规则（必读）

这些脚本会做轮转删除，`rm -rf` 用错变量会毁数据。本仓库统一规则：

1. 不对可能为空/未定义的变量直接 `rm -rf`；必要时用 `${VAR:?}` 或先判空。
2. 删除目标必须是绝对路径，且 `[ -d "$dir" ]` 校验通过。
3. 批量删除用**白名单前缀**匹配（`case "$d" in "$D"/*)`），不匹配一律跳过。
4. 常量根目录加兜底断言，例如
   `case "$D" in /data/local/tmp/*) : ;; *) exit 1 ;; esac`。
5. 能删单个产物就不删目录树；能在 `find -delete` 里限定路径就不裸删。

`fx3-boot-snapshot.sh` 已按上述规则加固（轮转删除带前缀白名单与目录校验）。

## 为什么历史上所有卡死都没有转储：llkd.rc 主动把 hung_task_panic 写回 0

根因（2026-12-08 定位，基带线程发现 + 本线程离线核实）：

`/system/etc/init/llkd.rc`

```
on property:ro.debuggable=*
    setprop khungtask.enable ${ro.khungtask.enable:-0}      # 未设置 => 0
on property:khungtask.enable=false
    write /proc/sys/kernel/hung_task_panic 0               # ← 每次开机归零
on property:khungtask.enable=true
    write /proc/sys/kernel/hung_task_timeout_secs ${ro.khungtask.timeout:-720}
    write /proc/sys/kernel/hung_task_warnings 65535
    write /proc/sys/kernel/hung_task_check_count 65535
    write /proc/sys/kernel/hung_task_panic 1
```

设备上 `ro.khungtask.enable` 未设置 → `khungtask.enable=false` → init 主动写
`hung_task_panic 0`；因此即使我们开机后写成 1，属性一旦被重新求值又会被归零。
这就是"卡死时内核不 panic、reserve5 里没有 oops/blocked-state"的原因。

### 修复（/data 持久化，无需改镜像）

1. `setprop khungtask.enable 1` —— 让 init 自己走 true 分支写 `panic=1`；
2. 注意该分支会把 `hung_task_timeout_secs` 写成 **720**（不是 60）、`warnings` 写成
   65535，所以需要守卫脚本在属性落地后压回 `timeout=60`、`warnings=10`；
3. `/data/adb/service.d/fx3-guard.sh` + `/data/local/tmp/fx3-guard-loop.sh`：
   每秒检查 `hung_task_panic`/`timeout`/`warnings`，仅在变化时记录
   时间戳 + 旧值/新值 + `dmesg | tail -20` + 相关进程，然后写回并回读确认；
   日志 `/data/local/tmp/fx3-guard.log`。

### 长期方案（需重打 boot）

把 `ro.khungtask.timeout=60` 放进 boot cmdline（`ro.*` 只能在启动时定），
即可摆脱"写 720 再压回 60"的竞争。

### 附注：LLKD 与"持有者消失"

LLKD 会 kill 长时间 D 状态任务，因此原厂 4.19 时期"所有等待者都在、持有者不在"
可以用它解释；但本机 `getprop llk.enable` = false，当前 5.15 上 LLKD 并未 kill，
所以 5.15 的同类现象仍需按 panic 转储重新判定。
