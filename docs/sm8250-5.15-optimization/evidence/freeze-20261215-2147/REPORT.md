# Find X3 2026-12-15 21:47 通话挂断后卡死现场（opporeserve5 分析）

- **设备**: OPPO Find X3 `PEDM00` (`7f95dee9` / `192.168.144.247:5555`)
- **内核/基线**: `5.15.197-o-g5f6c469e916c-dirty`，SELinux Enforcing，新 DMIC boot `ae7e05e4`（`machine_dlkm` Build ID `ce55238e7f1fbe02ec03105abddb23b72c5545a4`），vendor `a557580a`
- **抓取时间**: 2026-12-15 21:49 CST（设备随后已重启进入系统，`boot_id=14c1c299-fdc9-48f0-abd0-eaab7a41b942`，`bootreason=reboot`）
- **PHOENIX 槽位**: `/data/local/tmp/fx3_crash/20261215-214712/slot.bin`
  `bootcount=2432 previous_slot=7 captured=20261215-214712`，SHA-256 `9f2a9c3f6fdac8b5c1c0ac1f8c083db8594818a72227a68485882f2084bcabb7`
- **完整分区备份**: `out/fx3-crash-20261215-2147/opporeserve5.bin`（`67,108,864 B`，SHA-256 `a28b78b62e2e11d5bef6c48a8425037adfc479ea1aebed3b8c1a847105a25dd9`）
- **结论等级**: 卡死时日志戛然而止且无 panic/oops/hung_task `VERIFIED`；音频 q6asm 异常、MHI M3 suspend `-16` 与卡死存在时间相关性 `VERIFIED`；具体根因 `HYPOTHESIS`；是否为 P0 cpuidle/关机问题延伸 `HYPOTHESIS`。

## 1. 槽位有效段

槽位为环形缓冲，前面夹有旧启动残留；本次失败启动（21:36:49 启动 → 21:47:11 重启）的**有效最新段为内核时间 `466.186718–530.000864 s`**，共 19,014 行日志，之后是未写入区域。原始解析见 `slots/20261215-214712.timeline.txt`、`last_active_segment.txt`。

**最后时刻没有 panic / Oops / BUG / hung_task / softlockup / RCU stall / watchdog / blocked-for 输出，也没有 `power_off hook` / shutdown 流程；日志在 `530.001 s` 直接停止（530s 只有最后 2 行，531s 起为 0 行）**：

```
466.187–469.699  q6asm_get_audio_client: invalid session: 0   ×800（T20863/T20865）
469.694          msm-pcm-routing: ASoC error soc_component_* -5 ×4
472.110          oplus_display_set_power_status=0 / SDE_MODE_DPMS_OFF
475.085–500.979  PM: suspend entry (s2idle) ×12
475.110–501.003  fx3_mhi_pci: M3 suspend failed: -16 / pci_pm_suspend 返回 -16 ×11
475.085/475.346/475.779/476.644/478.483 ... 每次 suspend 立即 abort
492.425          Freezing of tasks aborted: Pending Wakeup Sources: hal_bluetooth_lock, 998000.qcom,qup_uart
503.022          panel on / 60→120Hz / 120→60Hz
511.599–518.776  touchpanel 触摸事件 ×9
527–529          qcom_smp2p sleepstate_see 仍在更新
529.547          logd: UpdateProgInfo progname=com.android.incallui pid=21627（最后一条非 QRTR）
530.001          最后一条 QRTR SLPI 日志；之后整段为零
```

## 2. 关键发现

1. **非 panic 硬卡死（`VERIFIED`）**
   - 全段 IPC 日志直到最后一毫秒仍在正常流动：`qrtr src=9:*` 4,667 条、`src=3:*` 326 条；`529.510/529.521` 仍有 MPSS `src=3:73` QMI 消息。
   - `530.001` 之后所有 printk 同时停止（不仅是 SLPI QRTR，`logd`/init/触摸/GPU 全部停止），没有 panic/ hung_task 记录，符合“主机侧硬挂/无法调度，或日志写回被冻结”，**不是 modem 先失联**。当时 SLPI/MPSS 均在响应。
2. **通话相关音频异常（`VERIFIED` 现象，`HYPOTHESIS` 因果）**
   - 卡死前约 60 s（466.187–469.699 s）出现 **800 次** `q6asm_get_audio_client: invalid session: 0`，来自 T20863/T20865（用户态音频线程），随后 `msm-pcm-routing` 报 4 次 `soc_component_read/write_no_lock -5`。
   - 时间上贴近通话音频会话结束/切换阶段，但没有 call 状态用户态日志可直接绑定“挂断”瞬间；且距离最终 530s 卡死约 60s，**不能仅凭时间相邻判定 q6asm 是卡死直接原因**，需要抓通话 UI/audio HAL logcat 和 `q6asm` 调用栈确认是否存在 session 0 释放竞态。
3. **MHI M3 suspend 反复 `-16`（`VERIFIED`）**
   - 472s 屏幕熄灭后，475–501s 连续 12 次进入 `s2idle`，其中 11 次在 `mhi_pci_suspend` 因 `M3 suspend failed: -16` 失败并立即退出 suspend；一次因 `hal_bluetooth_lock` 未释放中止。
   - `fx3_mhi_net: PM_SUSPEND_PREPARE -> mhi_device_put` / `PM_POST_SUSPEND -> mhi_device_get` 成对出现，但 MHI 仍返回 `-16`（EBUSY）。这说明 **r7 的 M3 suspend 在当前 modem 活跃/通话后状态下失败**，导致系统无法正常进入 s2idle，只能反复 suspend-abort，可能放大功耗/调度异常；与最终卡死是否直接相关仍为 `HYPOTHESIS`。
4. **相关并发异常（不是当前卡死直接证据）**
   - 当前和上一启动的 dropbox 中 `android.hardware.camera.provider@2.4-service_64` 每 ~5s SIGABRT 一次（21:36:48–21:37:05，21:47:10–21:47:27），属于持续存在的独立问题。
   - `vendor.dataqti` 每次退出 status 255 并被 init 重启（4 分钟内 4 次触发 `flags_health_check`），也在本次启动持续循环，未见直接致命。
   - 启动/运行中仍有 `android.hardware.nfc@1.2::INfc/default` 缺失、`ISupplicant/default` 缺失等重复噪声日志；未见与卡死直接相关。
5. **崩溃转储开关没有按预期保护现场（`VERIFIED` 缺陷）**
   - `/data/adb/service.d/fx3-guard-loop.sh` 持续报 `/system/bin/date: No such file or directory`（还有 `/system/bin/tail|grep|head` 不存在），未能把 `hung_task_timeout_secs` 压回 60s；当前设备 `getprop khungtask.enable=true`，但 `hung_task_timeout_secs=720`、`hung_task_panic=1`。
   - 若这次是 D 状态 hang_task，需等 720s 才 panic；而设备在约 21:47 已重启，所以没有 hung_task backtrace。若为 CPU 硬锁/IRQ 关闭，hung_task 本身也不会运行。需要修复 guard 脚本（使用设备实际 busybox/toybox 路径或替换为纯 shell + `/proc`），并考虑重编内核开启 hardlockup detector/缩短 timeout。
6. **日志噪声与环形窗口**
   - `op_kernel_log` 在 `467.882` 打印 `slot wrapped at 18878464 bytes, continuing`；QRTR SLPI 高频日志（每 20 ms 多条）把 2 MiB 槽位窗口压缩到约 64s，较早的通话/挂断上下文已丢失。
   - 后续需要降低 QRTR 日志等级或为 `q6asm`/MHI/挂断事件保留单独 trace ring。

## 3. 等级与下一步

- **VERIFIED**：本次为无 panic 的主机侧突然停摆；停止前 MPSS/SLPI QRTR 均活着；发生前存在 q6asm session 0 大量错误、MHI M3 suspend `-16` 循环、音频 ASoC `-5`。
- **HYPOTHESIS**：卡死可能由通话挂断/音频会话释放触发 ADSP/内核死锁，或与 MHI M3 suspend `-16`/s2idle 路径失败后的驱动状态异常、或 P0 cpuidle/PSCI 路径相关；当前缺少 panic 栈/线程栈，不能定论。
- **建议**：
  1. 修复 `fx3-guard-loop.sh` 的二进制路径并恢复 `hung_task_timeout_secs=60`（或在内核 cmdline 固定 `ro.khungtask.timeout=60`）；下次挂起前保证能拿到 blocked-state/panic 栈；
  2. 用 logcat 保存下一次通话前/后的 audio/telecom/incallui 日志，并降低 SLPI QRTR 日志级别，避免槽位 64s 即写满；
  3. 针对 q6asm `invalid session: 0` 查调用来源（`q6asm_get_audio_client` 对 session 0 的调用者）并核对通话挂断 audio session 生命周期；
  4. 针对 MHI r7 `mhi_pci_suspend` 返回 `-16` 检查 `mhi_pm_suspend` 失败原因/引用计数（`fx3_mhi_net` PM notifier、modem 活跃状态），确认是否与 r7 `sys_link_mode=2`/M3 状态机冲突；
  5. 在获得 panic/线程栈前不做进一步 `adb reboot`/破坏性测试，避免丢失现场。

## 4. 原始文件

- `slots/20261215-214712.meta.txt`
- `slots/20261215-214712.slot.bin`（本地，gitignore `*.bin`，SHA-256 `9f2a9c3f6fdac8b5c1c0ac1f8c083db8594818a72227a68485882f2084bcabb7`）
- `slots/20261215-214712.timeline.txt`（全槽解析，含旧启动残留）
- `last_active_segment.txt`（466–530s 有效段，含 QRTR）
- `active_segment_non_qrtr_tail.txt`（有效段去掉 QRTR/glink 噪声）
- `opporeserve5_full_hash.txt`、`pre_pull_meta.txt`、`current_boot_extra.txt`、`dropbox_and_logs.txt`
