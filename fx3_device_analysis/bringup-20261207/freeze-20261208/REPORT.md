# 卡死日志排查（2026-12-08）：opporeserve3/5 均无 5.15 转储

## 结论（更正）

上一版把 `opporeserve3` 尾部的 watchdog 转储当作本次 5.15 卡死证据，**这是错的**。

判定依据：该转储里的 `oplus_display_longrui_holds_panel`、
`oplus_display_panel_longrui_aod_release` 两个符号：

- 只存在于 **4.19 原厂 techpack**
  （`~/android_kernel_oneplus_sm8250/techpack/display/oplus/oplus_display_private_api.c:254`）
- 我们的 5.15 基线源码树中**没有**这两个函数
- 设备上 `/vendor/lib/modules/5.15/*.ko`、`/vendor_dlkm`、`/lib/modules`、
  `/vendor/lib64` 全部 grep 不到该字符串

因此那份 watchdog 转储来自原厂 4.19 内核的旧崩溃，属分区残留。

## 各分区实际内容

| 分区 | 内容 |
|---|---|
| `opporeserve5` (`sdf17`) | 仅 4.19.157 PHOENIX 旧日志，前 4 MB 全零，之后两段 4.19 启动日志 |
| `opporeserve3` (`sdf15`) | 大量 5.15 logcat / tombstone（相机 provider 每 5 s 崩溃那段）、`rebootdetectcapture at 2026-12-08 10:32:07`，以及尾部一份 **4.19** 内核 watchdog 转储 |

`/sys/fs/pstore` 为空、`/proc/last_kmsg` 不存在 → **本次 5.15 卡死没有留下
内核态转储**。PHOENIX 只捕获 panic/异常重启，普通 hang 不会落盘。

## 那么本次卡死留下了什么

- logcat 段（10:24 左右）记录了相机 provider 反复 `SIGABRT`
  （`CamX::HwEnvironment::GetInstance()`，每 5 s 一次）——那是加载相机模块前的状态。
- `rebootdetectcapture at 2026-12-08 10:32:07` 表明 10:32 发生过一次重启。
- 没有任何 5.15 的 hung-task / watchdog / call trace。

## 下一步：让下一次卡死能被抓到

已可用的手段（无需重编内核）：

1. **`hung_task_panic=1`**（运行时可写）——任务阻塞超时直接 panic，
   PHOENIX 就会把 5.15 的完整上下文写进 opporeserve3。
   配合 `hung_task_timeout_secs` 调小（如 30 s）缩短复现等待。
2. **kprobe 插桩**：`dsi_display_check_status`、`dsi_panel_set_lp1` 在本内核中
   都存在，已成功挂上探针；记录进出与 pid，可在卡死前定位谁先进入面板锁路径。
3. **主机侧持续抓取**：`adb shell su -c 'dmesg -w'` 流到主机，
   卡死瞬间之前的最后输出不会丢（内存缓冲区会滚掉，主机侧不会）。

## 证据

- `key-events.txt`：4.19 转储与 logcat 交界处的原始行
- `opporeserve3-watchdog-blocked-state.txt`：**4.19 遗留**转储（仅供对照，不作为本次结论）
