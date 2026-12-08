# 卡死分析：opporeserve3 watchdog 转储（2026-12-08）

## 日志位置纠正

| 分区 | 内容 |
|---|---|
| `opporeserve5` (`sdf17`) | **只有 4.19.157 原厂内核的旧 PHOENIX 日志**（移植前遗留），前 4 MB 全零 |
| `opporeserve3` (`sdf15`) | **本次 5.15.197 卡死日志**（203 处内核标记），watchdog 转储位于分区尾部 |

`/sys/fs/pstore` 为空、`/proc/last_kmsg` 不存在，所以唯一可用的证据就是
`opporeserve3` 尾部这份 watchdog 转储。

## 时间线（uptime）

| 时刻 | 事件 |
|---|---|
| 1049.81 / 1049.89 | `critical svc surfaceflinger exit with 0 !`（连续两次） |
| 1050.19 / 1050.40 | 另外两个 `main` 关键服务退出 |
| 1051.6 | `msm_watchdog` 最后 ping：`cpu avail mask: 0x6f; ping mask: 0xb` |
| 1055.72 | `sysrq: Show Blocked State` 第 1 次转储 |
| 1144.67 | 第 2 次转储（同样的任务集合） |
| 1228.69 | 第 3 次转储 → 之后用户强制重启 |

SurfaceFlinger 以 `exit 0` 结束，是它**自带的 watchdog 在提交超时后主动退出**，
不是崩溃（`exit 0`）；随后无人合成画面，整机表现为卡死。

## 阻塞任务集合（60 个 D 状态任务，三次转储完全一致）

显示链路上有四个任务，**全部在等锁，没有一个是持锁者**：

| 任务 | 卡在 |
|---|---|
| `kworker/3:4`（`sde_connector_check_status_work`） | `dsi_display_check_status` → `mutex_lock` |
| `crtc_commit:141` | `dsi_panel_set_lp1` → `oplus_display_longrui_holds_panel` → `mutex_lock` |
| `composer-servic` | `msm_property_alloc_state` → `mutex_lock`（`sde_connector_atomic_duplicate_state`） |
| `cat` | `oplus_display_panel_longrui_aod_release` → `mutex_lock` |

另有旁证（非显示）：

- `usbtemp_kthread`：`geni_i2c_xfer` 等 I2C 传输完成（第一次转储），后续转为正常 `msleep`
- `panic_flush`、`shortc_thread`、`bcc_kthread`：常规驻留线程

## 结论

1. **直接死因**：显示子系统的一个互斥锁被永久持有——四个使用者（ESD 状态检查、
   LP1/AOD 设置、atomic commit、AOD 释放）全部阻塞，且卡死集合里没有任何任务
   持有该锁。符合「持锁任务在持锁期间退出/被杀」的形态（内核 mutex 不会因任务
   退出自动释放）。
2. **系统级表现**：SurfaceFlinger 的提交拿不到锁 → 自身 watchdog 超时 → `exit 0`
   → 无合成 → 屏幕定格（正是你看到的「静态虚图」）→ 只能强制重启。
3. **无 DSI 硬错误**：转储与分区里没有 `PANEL_DEAD`、`Command transfer failed`、
   `fifo_first`、`FX3 S6E3HC3` 标记，说明不是 60/120 切换的 DMA 超时路径，
   而是面板状态机（LP1/AOD）与 ESD 检查之间的锁争用。
4. AOD/LP1 相关代码是 OPLUS 专有路径（`oplus_display_longrui_*`），我们此前的
   显示补丁未触碰这些函数，因此**更可能是移植后 AOD 服务在 5.15 上的行为差异**
   被相机/预览场景触发，而不是 boot-45 全 modeset 的直接缺陷。

## 尚未确定

- 持锁者身份。现有转储没有 `Showing all locks held` 段，无法直接列出锁的 owner。
  需要下面任一手段才能定位：
  1. 打开 `CONFIG_PROVE_LOCKING`（lockdep）或 `CONFIG_DEBUG_MUTEXES` 重编内核；
  2. 打开 `hung_task_panic=1` 配合 panic 抓取完整上下文；
  3. 在 `oplus_display_longrui_holds_panel` / `dsi_display_check_status` 入口加
     `mutex_trylock` + 失败日志，定位谁先拿到锁。

## 复现条件（推断）

触发前正在使用相机预览（静态虚图）。相机预览会持续提交 buffer，同时 OPLUS 的
AOD/面板 LP1 逻辑也在跑，两者在同一个面板锁上竞争；一旦持锁路径异常退出就永久
死锁。

## 证据

- `opporeserve3-watchdog-blocked-state.txt`：完整 watchdog 转储（7020 行）
- `key-events.txt`：SF 退出与 watchdog 触发前后的原始行
