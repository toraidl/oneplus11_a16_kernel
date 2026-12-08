# Find X3 5.15 熄屏与重启黑屏离线排查

## 结论与基线

- **已证实**：5.15 显示驱动有两条在特定条件下必然阻塞的路径。一条是命令模式 idle 在持有 `rc_lock` 时同步等待可能需要该锁的 ESD 恢复 worker。另一条是 autorefresh 打开后，之前排入的 delayed-off work 在有帧待处理时同步取消自身。两个候选补丁分别切断这两条路径。
- **未验证**：12 月 8 日三次黑屏、USB 掉线停在何处。报告中的三次分别是普通重启、重启到 fastboot，以及停止 SurfaceFlinger 后设置 `reboot,fastboot`。均缺同次故障的 5.15 现场，LP1 是否进入及 USB 在哪一层断开都待测。
- **已更正**：reserve3 watchdog 片段可归到旧 4.19 techpack 系列，精确构建未绑定，四条堆栈不能用于给 5.15 认锁。5.15 的 `panel_release()` 只更新引用并返回。旧树的 `oplus_display_longrui_holds_panel` 和 `oplus_display_panel_longrui_aod_release` 在本次核对的三份候选源码及 boot-45 模块符号表均缺席，5.15 的 Longrui 释放候选调用是 OFP 模式变更触发的 `oplus_ofp_aod_off_handle()`。 [转储归属更正](../freeze-20261208/REPORT.md#结论更正) · [转储第 86–174 行](../freeze-20261208/opporeserve3-watchdog-blocked-state.txt#L86) · [5.15 panel_release](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-60hz-garble/work/build-source/display-drivers/oplus/oplus_display_panel.c:411)

从归档 boot-45 ramdisk 读取 `msm_drm.ko`，与独立归档文件逐字节相同。镜像 SHA-256 为 `e706f0f91db140dfced0bef11d91786d4cacdeb9237d6d7e812a5156c5606788`，模块为 `6ecc42821b3a732732edc77557ddc6c586be1c55beca057f14ae420f4a139dcc`。模块 vermagic 是 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`。同版内核字符串可出现在多张镜像里，三次故障各自的 boot 和模块哈希仍待确认。 [boot-45 SHA256SUMS](../display-60hz-garble/boot45-res-guard-refresh/SHA256SUMS) · [历史刷入回读](../display-60hz-garble/boot45-res-guard-refresh/REPORT.md#实机结果2026-12-08)

补丁基于 boot-45 构建脚本列出的 `adfr-oplus-fix/work/ref-baseline` 加原有 7 份补丁，用原顺序和 `--fuzz=0` 在临时目录重建。下文 `msm/` 和 `oplus/` 行号指向仓库保留的 `display-60hz-garble/work/build-source/display-drivers/`。其中 `sde_connector.c`、`sde_kms.c`、`dsi_panel.c`、两条修复涉及的 `sde_encoder.c` 基线及 OFP 源码与重建源码一致。`dsi_display.c` 的 LP 和 ESD 段一致，靠后的 disable/unprepare 行号因已有分辨率补丁偏移。内核路径相对于 `oneplus11_a16/kernel_platform/msm-kernel/`。 [boot-45 构建来源](../display-60hz-garble/boot45-res-guard-refresh/build-module.sh#L15)

## 按优先级查找阻塞路径

| 路径 | 源码证据和触发条件 | 同次复现的判别 |
|---|---|---|
| 1. encoder idle 与 ESD 恢复互等。静态已证实 | LP1/LP2 下缩短 idle timer，`sde_encoder.c:2018–2041`。同一命令模式 encoder 的 ENTER_IDLE 在 `:2317` 获取 `rc_lock`，在 `:2347–2348` flush 对应 `event_thread`。ESD 失败在 `sde_connector.c:3207–3226/3109–3115` 启动恢复，`sde_encoder.c:6899–6905` 把 `esd_trigger_work` 送到同一 worker 并等待。该工作 `:4553–4564` 调 KICKOFF，`:2492–2495/2081` 需要同一个 `rc_lock`。当该工作先于 flush 栅栏排队且 idle 先拿锁，双方均无法前进。 | `crtc_commit`/idle 栈为 ENTER_IDLE → `kthread_flush_worker`，同一 CRTC 的 `crtc_event` 处于 `esd_trigger_work` → KICKOFF → `mutex_lock`。关联 work 地址、encoder 地址和锁地址。若 flush 已返回、ESD 恢复 work 未排到该 worker，或该 encoder 未走命令模式 idle，此条件不成立。 |
| 2. autorefresh 与 delayed-off 自取消。静态已证实 | `sde_encoder.c:3228–3257/3994–4005`，delayed-off 回调发 ENTER_IDLE。若 rc_state 为 ON、panel 未标 dead 且 frame pending 或 `kickoff_in_progress`，`:2328–2334` 调 `_sde_encoder_rc_kickoff_delayed`。若此时命令模式 connector 的 AUTOREFRESH 属性已打开，`:348–371/2067–2073/2048–2053` 同步取消当前 `delayed_off_work`。`kernel/kthread.c:787–794/1278–1292/1126–1137` 显示当前工作只能等自身返回后才可执行唤醒它的 flush 工作。 | `sde_encoder_off_work` 进入后，同 PID、同 work 进入 `kthread_cancel_delayed_work_sync`，最终在 `kthread_flush_work` 等待。确认触发时的 AUTOREFRESH 值和 pending/kickoff 分支。若独立采样属性为 0 且该函数没有进入 cancel，走其他分支。另保留跨线程 cancel 等 `rc_lock` 的可能性，需现场证实具体调用点。 |
| 3. OFP → LP1/LP2、AOD exit 或 blank notifier。假设 | DSI connector 的 OPLUS ops 指向 `oplus_display_set_power`，见 `sde_kms.c:2144–2165`。它先更新请求态，LP 路径可调用 OFP，再同步发 blank notifier，见 `oplus_display_private_api.c:2848–2874`。OFP 持 `oplus_ofp_lock`，启用对应 panel/模式时先切 ADFR TE，再发 LP1 与 LP2，见 `oplus_onscreenfingerprint.c:2850–2869/2871–2944/2992`。TE 切换可在 LP1 前等待 TX_COMPLETE，见 `oplus_adfr.c:2749–2752/2786–2799`。AOD off 的 NOLP 和回灌背光先后进入 panel 锁，见 OFP `:2791–2819`。模式变更和 AOD work 的调用点分别是 OFP `:4535–4543` 和 `:3279–3304`。同步 panel notifier 会在释放 entries 锁后调用触屏等已注册回调，见 `oplus_display_interface.c:593–624`、`drivers/soc/qcom/panel_event_notifier.c:139–165`。 | 比较 `set_power → ofp → enc_wait → lp1 → lp2 → notifier` 最后的入/出对。LP1 在锁前停住，查 panel 锁 owner。锁已获取而 LP1 未返回，查 DSI 命令、runtime PM、时钟、regulator。LP1/LP2 都已返回而 notifier 未返回，取订阅回调的栈。若 OFP 跳过且 LP1 无入口，转查 panel-off、commit 或 shutdown。 |
| 4. ESD 与普通 LP / OFF 的锁竞争、同步取消。假设 | ESD worker 取 `c_conn->lock` 后再取 `panel_lock`，见 `sde_connector.c:3184–3210`、`dsi_display.c:1223–1238/1333–1338`。LP 属性更新持有 `property_lock`，但在调用 set_power 和同步取消 ESD 前都明确释放 connector 锁，见 `sde_connector.c:1157–1166/829–855/786–790`。因此这条路径本身没有形成 connector ↔ panel 的 ABBA。ESD 模式受当前 panel/DT 配置约束，检查中禁用错误中断、探测、释放锁。检测失败后 worker 还能在 `kthread_flush_work(esd_trigger_work)` 堵住，接上第 1 条。 | 若 commit 停在 `cancel_delayed_work_sync` 且 worker 在运行，追踪该 worker 最后一对事件。commit 挂在 LP1 的 panel 锁，ESD 一直持该锁，须找到 ESD 持锁中的具体下游等待和它的对端。只有两个等待栈、没有地址和持有者时，最多能确认争用。 |
| 5. 真实关屏及 command DMA/TE。假设 | `dsi_drm.c:331–403` 的 bridge disable/post-disable 经 connector flush 状态更新，调用 display pre-disable、disable、unprepare。显示侧持 `display_lock` 后调用需 `panel_lock` 的 pre-off/off，见 `dsi_display.c:9696–9716/9760–9804/9948–9969` 和 `dsi_panel.c:5998–6012/6034–6058`。POMS 的 cancel 只在 `poms_pending && poms_align_vsync` 时触发，对端取 panel 锁，见 `dsi_display.c:9719–9746/9762–9765`。命令路径 `dsi_ctrl.c:3494–3515/445–505` 可在取 ctrl 锁前等待上一条异步 DMA；host disable 的防御 drain 见 `dsi_display.c:3386–3405`。单次 DMA completion 有超时，见 `dsi_ctrl.c:370–411`。 | 查 `pre_disable/disable/unprepare` 边界，POMS/async 标志，worker 栈与 runtime PM/clock 控制。区分 DMA 一次超时、有界返回、后续 drain 持续等待。普通 LP1 直接进入面板低功耗，无需经过这整套 bridge off。 |
| 6. DRM commit、fence、lastclose 与 shutdown。假设 | 非阻塞 commit 排到 display kthread，`msm_atomic.c:603–615/649–656`；`complete_commit` 等输入 fence、disable、commit 完成，最后 `commit_destroy` 清 pending mask，见 `:155–161/561–600`。输入 fence 是 `drm_atomic_helper_wait_for_fences(..., false)`，见 `drm_atomic_helper.c:1494–1518` 和 `include/linux/dma-fence.h:599–603`。后续 commit 等 pending mask 的 wait 是 interruptible，见 `msm_atomic.c:785–798`。重启 `kernel/reboot.c:77–83/250–260` 到 `device_shutdown()`，`msm_pdev_shutdown` 同步走 `msm_lastclose` 后才置 shutdown 标记，见 `msm_drv.c:2449–2468`。lastclose 的有界 pending wait 之后仍 flush display/event kthread，见 `:1195–1214/1051–1067`。SDE lastclose 还会锁 modeset 做 reset commit，见 `sde_kms.c:3181–3236`。 | 若进入 shutdown 而 lastclose 不出，找它在等的 CRTC/worker 和前序 commit。若 commit 卡在输入 fence，查 fence producer 与 signal。若 `sde_kms_wait_for_commit_done` 入口停住，查 encoder TX/WRPTR/TE 和超时后进入的 ESD，见 `sde_kms.c:1974–1988`、`sde_encoder_phys_cmd.c:649–681/1772–1801`。若 DRM shutdown 正常返回，继续区分其他 shutdown handler、syscore、reboot target。若 `kernel_restart_prepare` 从未进，保留 Android init 关机和重启请求尚未到内核的分支。 |
| 7. SDE 资源关停、power_event 或硬件关停。假设 | `sde_kms->power_event` 是 `struct sde_power_event *`，见 `sde_kms.h:264`、`sde_kms.c:2651–2655`。真正的互斥是 `phandle_lock`，见 `sde_power_handle.h:174–181`。持锁同步执行 power callback 及 RSC、clk、vreg 和 ICC 降票，见 `sde_power_handle.c:45–56/864/920–962`。KMS PRE_DISABLE 关 IRQ，再按条件请求 VBIF halt，见 `sde_kms.c:5019–5028`。 | `sde_power_resource_enable(enable=0)` 开始后找回调进入/返回，再检查 RSC、ICC/clock、runtime PM 状态。USB 在关机流程中也会被拆除，掉线只标记连接中断。用最后一个 `device_shutdown` 边界或 syscall 后内核状态确认整机走到哪里。 |

锁对象对应关系：`dsi_display.display_lock` 属于 display，定义于 `dsi_display.h:217`。面板命令和 ESD 使用 `dsi_panel.panel_lock`，定义于 `dsi_panel.h:378`，包装函数在 `:481–489`。`sde_connector.lock` 是 connector 锁，定义于 `sde_connector.h:589`。`msm_property_info.property_lock` 保护属性与状态缓存，定义于 `msm_prop.h:74`，`msm_property_alloc_state` 在 `msm_prop.c:441–456` 内成对获取和释放。`oplus_ofp_lock` 定义于 `oplus_onscreenfingerprint.c:71`，OFP 状态路径在上述调用点串行。对于 LP1，直接未初始化分支以及发命令失败都经过 panel 解锁（`dsi_panel.c:5348–5373`），ESD 的 early/goto 走统一释放。普通 task exit 或 `kthread_stop` 强制夺走持锁者的推断缺依据，kthread worker 在两次工作之间检查 stop，见 `kernel/kthread.c:769–794`。

## 补丁与离线验收

1. [0001，把 event worker drain 移出 rc_lock](0001-drain-sde-event-worker-outside-rc-lock.patch)。保持原先仅命令模式 idle 下的 drain。解锁后 flush 一次，重新获取后复查 CRTC、master、panel_dead、rc_state 和 pending/kickoff。ESD 的 `delay_kickoff` 已用于跳过 idle timer 重排，现也跳过 autorefresh 的同步 cancel，避免 event worker 在 drain 期间反等 delayed-off。未增锁级或延长锁持有区间。
2. [0002，autorefresh 时跳过已经启动的过期 delayed-off](0002-skip-stale-sde-idle-work-during-autorefresh.patch)。在 `rc_lock` 内核对当前线程及 worker 的当前工作指针，仅匹配同一 encoder 的 delayed-off 回调。若 AUTOREFRESH 已打开，退出 callback 的 idle 路径。若属性在判断后改变，当前 callback 的 busy 分支也只走原来的异步重排函数，避开同步取消自身。外部 idle request 保持原路径。其他 caller 持锁 cancel 活跃 delayed-off 的问题需按实际栈另行定位。

从 boot-45 的重建 `display-drivers` 根目录顺序检查并应用。在别的 boot 基线上先核对同一函数控制流。补丁修复已识别的等待环，三次旧故障的归因与当前机器上的兼容性需实测。

```sh
for delta in /home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/display-lp1-deadlock-20261208/000[12]-*.patch; do
    git apply --check "$delta" && git apply "$delta" || exit 1
done
```

用原 boot-45 clang、固定 kernel out 与同一份 `all-exports.symvers`，在临时源码树以 `ARCH=arm64 LLVM=1 LLVM_IAS=1`、`CONFIG_ARCH_KONA=y CONFIG_CFI_CLANG=y CONFIG_LTO_CLANG_THIN=y` 完成 Kbuild 和严格 MODPOST。两份依次通过 `git apply --check`，合并后的临时 `msm_drm.ko` 已 strip，SHA-256 `f12c33815855ee91bc125bec61b94fbfacd9749a95b22249c5cd68f4c4b6cb86`。与原模块比对，629 个未定义导入、630 条导入 CRC（含 module_layout）、105 个导出及其 CRC、modinfo 均相同，CFI 检查符号存在，未解析符号和 CRC 不匹配均为 0。没有打包镜像。建议先获取原模块的一次同 boot 证据，再按命中路径独立验证补丁，从普通锁屏/唤醒到标准重启，各阶段核对 WRPTR、TX_COMPLETE、PANEL_DEAD、idle 进出与真实视觉恢复。若只命中一种等待环，首个候选仅引入对应补丁，0002 补丁内容可在同一原基线上按函数移植。若堆栈指向别的阻塞点，保留本补丁为独立缺陷修复，沿现场查证。

`mutex_trylock` 适用于可安全跳过并严格保留生命周期的诊断/低优先级 ESD 探测。用于 LP1 或 commit 时会把未完成的面板切换和上层状态分离。`cancel_delayed_work_sync` 改成非同步还会改变销毁、重排和 ESD 失败恢复语义。把 LP1/ESD 放上同一队列会额外改动 commit 与 worker 的超时、生命周期、同步关系，且仍需解除现有 event-thread 等待环。本次两处问题可局部修复。

## 下一次取证，按可行性排序

### 1. 现有内核，先验证 reserve5，再给单次复现上保险

- 记录操作者确认的 serial、USB/网络连接、PEDM00/SM8250、slot、build fingerprint、`/proc/version`、boot ID、uptime、当前镜像和模块 SHA-256，以及复现前 AOD/屏幕状态。主机在两条独立流里保存 `dmesg -w`、`logcat -b all -v monotonic`，另用 USB 日志在主机端记录断开和是否重新枚举。加同一个唯一试验标记到 `/dev/kmsg` 和 trace marker，方便按 boot ID 与单调时钟关联。USB 掉线后主机日志到此截断。
- 按已验证的 PHOENIX2.0 路径先写一次 `w` 到 `/proc/sysrq-trigger`，确认同一 boot 的 reserve5 槽能看到标记及 `Show Blocked State`。现有归档的 `oplus_kmsg_wb.ko` 在 boot-45 `modules.load` 第 35 行，DRM 是第 77 行，且写回模块与 boot-27 记录的模块完全一致（SHA-256 `554896bcb23696bcfc10cb3c7ba426837b608d772ff9822fafbce8ea1c028c55`）。确认正在运行的版本已打印 `[op_kernel_log] bootcount=... slot=...`，单看 lsmod 不能判断它成功打开分区。 [PHOENIX 布局与历史 SysRq 验证](../freeze-20261208/CRASH_LOG_DESIGN.md#分区与格式已验证)
- `hung_task_panic` 在 0 时不触发 panic，但 timeout 非 0 且 warnings 允许时仍可能打印 D 栈。已观察到它下次启动为 0，归档 Kconfig 本身默认 0。是否在**同一次 boot**被另一进程回写未验证。当前 `fx3-crash-capture.sh` 是一次性写入且屏蔽失败，无法维持其值。下方 180 秒卫兵每秒检查、仅在数值变化时重写并回读。复现前保留它的输出和一份独立读回。阈值从 30 秒起，5 秒扫描间隔，以 30–40 秒量级等第一批栈。它需要可调度的用户态，可能在 Android shutdown 中止。 [现有一次性脚本](../freeze-20261208/fx3-crash-capture.sh#L4)
- 保留 `hung_task_warnings` 和全 CPU backtrace。该内核扫描条件是 `t->__state == TASK_UNINTERRUPTIBLE`，且挂起准备阶段可暂停扫描。用户态 futex/Binder 等待、`TASK_KILLABLE`、活锁与 CPU 停止调度不受这条路覆盖。同 boot 的工作进度探针、主机日志和人工批准的 SysRq 才能补这些盲区。 [hung_task.c](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/hung_task.c:204)

以下卫兵作为临时 root shell 脚本使用，配合已设好权限的本地日志，退出时恢复所接管的值。若从 shell 执行，须在设备端独立 root 进程运行，标准输入与 USB 分离。只启动一份。确认输出 `armed` 后才允许触发。设备 SELinux 若拒绝，保留错误并停该轮。

```sh
#!/system/bin/sh
set -eu
cd /proc/sys/kernel
keys='hung_task_timeout_secs hung_task_check_interval_secs hung_task_warnings hung_task_all_cpu_backtrace panic hung_task_panic'
values='30 5 10 1 20 1'
original=''
for key in $keys; do
    IFS= read -r value < "$key"
    original="$original $value"
done
restore() {
    set -- $original
    for key in $keys; do
        printf '%s\n' "$1" > "$key" || printf 'restore failed: %s\n' "$key" >&2
        shift
    done
}
rearm() {
    set -- $values
    for key in $keys; do
        IFS= read -r value < "$key"
        if [ "$value" != "$1" ]; then
            printf '%s\n' "$1" > "$key"
            IFS= read -r readback < "$key"
            IFS=' ' read -r uptime unused < /proc/uptime
            printf '%s %s %s -> %s\n' "$uptime" "$key" "$value" "$readback"
            [ "$readback" = "$1" ] || return 1
        fi
        shift
    done
}
trap restore EXIT
trap 'exit 0' HUP INT TERM
rearm
printf 'armed boot_id=%s\n' "$(cat /proc/sys/kernel/random/boot_id)"
round=0
while [ "$round" -lt 180 ]; do
    sleep 1
    rearm
    round=$((round + 1))
done
```

用户态分支另设单次外部观察：如果屏幕/合成卡住而设备仍可调度，在跨过预定窗口后从独立 root shell 获取 `/proc/<pid>/task/<tid>/{stat,wchan,stack}`、`w`（D）、`l`（CPU 栈），必要时 `t`（含 S 的全任务，输出体积大）并保存 trace。可在已验证链路且获得单次批准时用 `c` 做受控 panic 检查。标准重启期间进程可能先被杀，硬锁期间所有用户态动作都可能失效；两种情况下要靠事前流式标记或已验证的内核持久记录。重启后先存上次的槽头和整槽，使用快照脚本的前一槽公式 `(bootcount - 1) % 8`，前提是当前模块已经成功增过 bootcount。保留原始 2 MiB、SHA-256、原 boot 关联和解析输出，避免用下一次试验覆盖第一次失败。 [快照脚本](../freeze-20261208/fx3-boot-snapshot.sh#L8) · [槽恢复工具](../freeze-20261208/tools/fx3_slot_timeline.py)

### 2. 同一内核用 tracefs 锁定阶段

下面是可直接追加到 `/sys/kernel/tracing/kprobe_events` 的 ARM64 基础定义，使用独立组 `fx3_lp1`。先核对同次 boot 的 `/proc/kallsyms`，确认模块已加载并匹配符号。把这一段逐行追加，每行检查结果，若有失败查看 `error_log` 并从未启用状态修正。保存既有 tracer 配置。主机流式取 trace 时保留独立 trace instance，panic 需要留存时把这组同样启用在主 ring，并避免从主 ring 的 `trace_pipe` 消费。可在短窗口针对性启用 `sched/sched_kthread_work_execute_start` 与 `..._end`，用 work 地址关联；避免在整个系统上无过滤地探测每次 mutex。探针参数的 `%x0`、`%x1` 是 ARM64 参数，`$retval:s32` 用于 C int 返回。

```text
p:fx3_lp1/power_in msm_drm:oplus_display_set_power conn=%x0 mode=%x1:s32 display=%x2
r32:fx3_lp1/power_out msm_drm:oplus_display_set_power rc=$retval:s32
p:fx3_lp1/ofp_in msm_drm:oplus_ofp_power_mode_handle display=%x0 mode=%x1:s32
r32:fx3_lp1/ofp_out msm_drm:oplus_ofp_power_mode_handle rc=$retval:s32
p:fx3_lp1/lp1_in msm_drm:dsi_panel_set_lp1 panel=%x0
r32:fx3_lp1/lp1_out msm_drm:dsi_panel_set_lp1 rc=$retval:s32
p:fx3_lp1/lp2_in msm_drm:dsi_panel_set_lp2 panel=%x0
r32:fx3_lp1/lp2_out msm_drm:dsi_panel_set_lp2 rc=$retval:s32
p:fx3_lp1/esd_in msm_drm:dsi_display_check_status conn=%x0 display=%x1 te_override=%x2:u8
r32:fx3_lp1/esd_out msm_drm:dsi_display_check_status rc=$retval:s32
p:fx3_lp1/aod_off_in msm_drm:oplus_ofp_aod_off_handle display=%x0
r32:fx3_lp1/aod_off_out msm_drm:oplus_ofp_aod_off_handle rc=$retval:s32
p:fx3_lp1/aod_work_in msm_drm:oplus_ofp_aod_off_set_work_handler work=%x0
r32:fx3_lp1/aod_work_out msm_drm:oplus_ofp_aod_off_set_work_handler
p:fx3_lp1/longrui_in msm_drm:oplus_ofp_set_longrui_aod_mode buf=%x0
r32:fx3_lp1/longrui_out msm_drm:oplus_ofp_set_longrui_aod_mode rc=$retval:s32
p:fx3_lp1/notifier_in msm_drm:oplus_panel_event_data_notifier_trigger panel=%x0 event=%x1:u32
r32:fx3_lp1/notifier_out msm_drm:oplus_panel_event_data_notifier_trigger rc=$retval:s32
p:fx3_lp1/panel_off_in msm_drm:dsi_display_disable display=%x0
r32:fx3_lp1/panel_off_out msm_drm:dsi_display_disable rc=$retval:s32
p:fx3_lp1/commit_in msm_drm:complete_commit commit=%x0
r32:fx3_lp1/commit_out msm_drm:complete_commit
p:fx3_lp1/frame_wait_in msm_drm:sde_encoder_wait_for_event enc=%x0 event=%x1:s32
r32:fx3_lp1/frame_wait_out msm_drm:sde_encoder_wait_for_event rc=$retval:s32
p:fx3_lp1/idle_in msm_drm:sde_encoder_off_work work=%x0
r32:fx3_lp1/idle_out msm_drm:sde_encoder_off_work
p:fx3_lp1/esd_recovery_in msm_drm:sde_encoder_esd_trigger_work_handler work=%x0
r32:fx3_lp1/esd_recovery_out msm_drm:sde_encoder_esd_trigger_work_handler
p:fx3_lp1/rc_in msm_drm:sde_encoder_resource_control enc=%x0 event=%x1:u32
r32:fx3_lp1/rc_out msm_drm:sde_encoder_resource_control rc=$retval:s32
p:fx3_lp1/resources_in msm_drm:sde_power_resource_enable handle=%x0 enable=%x1:u8
r32:fx3_lp1/resources_out msm_drm:sde_power_resource_enable rc=$retval:s32
p:fx3_lp1/power_event_in msm_drm:sde_kms_handle_power_event event=%x0:u32 kms=%x1
r32:fx3_lp1/power_event_out msm_drm:sde_kms_handle_power_event
p:fx3_lp1/restart_prepare_in kernel_restart_prepare
r32:fx3_lp1/restart_prepare_out kernel_restart_prepare
p:fx3_lp1/device_shutdown_in device_shutdown
r32:fx3_lp1/device_shutdown_out device_shutdown
p:fx3_lp1/msm_shutdown_in msm_drm:msm_pdev_shutdown pdev=%x0
r32:fx3_lp1/msm_shutdown_out msm_drm:msm_pdev_shutdown
p:fx3_lp1/lastclose_in msm_drm:msm_lastclose dev=%x0
r32:fx3_lp1/lastclose_out msm_drm:msm_lastclose
```

只对 SHA `6ecc4282…` 的原 boot-45 模块再加下面的指令点。用同版 Clang 随附的 `llvm-objdump -dr --start-address=` / `--stop-address=` 核对每个 `bl` 和 relocation，再换成该版实际偏移。offset 前的 `%x0` 是此指令即将使用的锁或 work 指针，下一条指令用作调用已返回标记。基础事件可按阶段精简到所需部分。这里没有旧版 `...aod_release` 探针。

```text
p:fx3_lp1/lp1_panel_lock msm_drm:dsi_panel_set_lp1+0x40 lock=%x0
p:fx3_lp1/lp1_panel_locked msm_drm:dsi_panel_set_lp1+0x44
p:fx3_lp1/esd_panel_lock msm_drm:dsi_display_check_status+0x4c lock=%x0
p:fx3_lp1/esd_panel_locked msm_drm:dsi_display_check_status+0x50
p:fx3_lp1/esd_connector_lock msm_drm:sde_connector_check_status_work+0x28 lock=%x0
p:fx3_lp1/esd_connector_locked msm_drm:sde_connector_check_status_work+0x2c
p:fx3_lp1/prop_lock msm_drm:_sde_connector_update_dirty_properties+0x40 lock=%x0
p:fx3_lp1/prop_locked msm_drm:_sde_connector_update_dirty_properties+0x44
p:fx3_lp1/ofp_lock msm_drm:oplus_ofp_power_mode_handle+0x74 lock=%x0
p:fx3_lp1/ofp_locked msm_drm:oplus_ofp_power_mode_handle+0x78
p:fx3_lp1/drain_event_worker msm_drm:sde_encoder_resource_control+0xd08 worker=%x0
p:fx3_lp1/drain_event_worker_done msm_drm:sde_encoder_resource_control+0xd0c
p:fx3_lp1/esd_cancel msm_drm:sde_connector_schedule_status_work+0xe8 dwork=%x0
p:fx3_lp1/esd_cancel_done msm_drm:sde_connector_schedule_status_work+0xec
p:fx3_lp1/phandle_lock msm_drm:sde_power_resource_enable+0x38 lock=%x0
p:fx3_lp1/phandle_locked msm_drm:sde_power_resource_enable+0x3c
```

若重点查自取消，另挂 `p:fx3_lp1/koff_cancel kthread_cancel_delayed_work_sync dwork=%x0`，用已知同一 boot 的 work 地址滤出目标，或按 PID/短时间窗口采样。 `struct kthread_delayed_work` 的首字段是 work，可以直接与 `idle_in` 的 work 地址比对。 [kthread 类型定义](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/include/linux/kthread.h:137)

验证时显式打开该组的 `events/fx3_lp1/enable` 与对应 `tracing_on`，触发一次可恢复的非故障显示交互，检查 PID 和入/出标记。旧启动脚本会清空整个 `kprobe_events`，应在它运行完后再挂载本组。复现后保存 `kprobe_profile` 的 hit/missed、trace per-CPU stats 和 trace clock。只有注册成功、采样窗口覆盖触发、missed 无相关异常时，缺少返回才可作为线索。结束时逐个删除本组事件（`-:fx3_lp1/<event>`）并恢复设置。 [kprobe 内核语法](</home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/Documentation/trace/kprobetrace.rst:25>)

### 3. 日志持久性补强

- **优先在现有 reserve5 路径取证**。写回从已存在的 printk ring 定期取数据，源码 500 ms 尝试写回，O_DSYNC 后还有 block flush。panic notifier 只是唤醒 writer/flush kthread 并等待有限时间，实际能否保存尾段取决于其他 CPU、调度和 UFS。当 panic 停住别的 CPU 时，不能从 notifier 存在推断它能执行完成。使用短窗口、小 trace ring。允许时用 `/proc/sys/kernel/ftrace_dump_on_oops=1` 让全局 trace 在 panic notifier 中进 printk，注意输出会挤掉旧记录。此内核的 `panic_print` 位 16 在 `kmsg_dump` 之后运行，不能依赖这一位保留同次 panic 的 trace。至少做一次非破坏性的 sysrq 到槽验证，若获单次授权再做受控 panic 验收尾段。 [连续写回与 panic notifier](../kmsg-wb/oplus_kmsg_wb.c#L241) · [panic 顺序](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/panic.c:319) · [ftrace panic notifier](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/kernel/trace/trace.c:9862)
- **提前 PHOENIX 仅对启动早期窗口有益**。boot-45 在 first-stage ramdisk 已排在显示模块前，通常开机稳定十几分钟后的故障用当前链路即可覆盖到最后一次正常 flush。实际就绪要等 UFS/GPT 出现、打开 PARTLABEL、头和槽初始化，示例源码只重试 50 次、每次 100 ms。要保更早启动 printk，等价的改动是保证首阶段 UFS ready 后立即加载/打开，并在 reload、镜像轮转中保持唯一写者。更早模块 init 时间无法绕过 UFS，关机后 UFS 不响应也不能靠提前加载解决。若要改 panic 记录机制，应先验证后端的 panic 安全性。 [写回分区查找](../kmsg-wb/oplus_kmsg_wb.c#L150) · [槽初始化](../kmsg-wb/oplus_kmsg_wb.c#L360)
- **ramoops/pstore 作为独立实验**。归档 kernel out 已有 `CONFIG_PSTORE=y`、`CONFIG_PSTORE_RAM=y`、`CONFIG_PSTORE_CONSOLE=y`，旧空目录不能证明存储后端有效。先离线验证有效 DT 的 ramoops 物理地址、size/record-size/console-size、保留区冲突和热复位是否留存 DDR，然后核对 probe 与 pstore backend 的启动日志。若配置和地址均可确认，再申请独立诊断启动验收，先备份/保存已有归档。pstore/ramoops 在本移植暂无成功记录，不能替代 reserve5。真正 hard lock 如停在关中断或无法调度，靠硬件 watchdog、可用串口或独立保留 RAM 的渠道。归档现场 `hardlockup_panic` 不存在。 [内核配置](/home/bruce/kernel_build/.kernel-sources/e5d9-v8-kernel-out/.config:6201) · [ramoops probe](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/fs/pstore/ram.c:638) · [历史限制](../freeze-20261208/CRASH_LOG_DESIGN.md#已验证--未覆盖)

### 4. Lockdep 内核作为第二阶段

先用同版模块抓出阻塞阶段。若仍需锁 owner 或顺序证据，再在不同输出目录做专用诊断配置 `CONFIG_PROVE_LOCKING=y`。核对 `LOCKDEP`、`DEBUG_LOCK_ALLOC` 和非 RT 的 `DEBUG_MUTEXES` 是否由 Kconfig 选中。Mutex 调试改变结构体和锁函数，必须用该内核重新构建必需模块并复验实际 `Module.symvers`、CFI/ThinLTO、启动链与镜像 size，原版模块的 CRC/布局兼容性不能直接沿用。分析 lockdep 报告与 held-lock dump，依旧保留同 boot 的 work 栈，因为原生 kthread completion 的队列互等不保证可由 lockdep 自动发现。其额外 CPU、内存与时序改变可能移动复现窗口。首次须有已验回滚、明确授权与独立归档，此轮仅做离线分析。 [Kconfig](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/lib/Kconfig.debug:1258) · [mutex 布局](/home/bruce/kernel_build/oneplus11_a16/kernel_platform/msm-kernel/include/linux/mutex.h:67)

### 单次复现与判定

1. 先确认同 boot 的 SysRq 标记已到 reserve5、卫兵已读回 1、关键探针有正常入/出和可用余量。保留当前 ROM 能正常运行时的对照。只选一个获授权的入口，若目的是区分单纯 LP 与 Android 重启，可优先选同配置下普通锁屏，能够正常唤醒时保留这一结果，在另一次授权后再选已知的标准重启入口。
2. 如果 USB 消失，按主机记录区分「预期断开且后续重新枚举」和「断开后无新设备」。在确认仍可调度的情况下等待覆盖 hung-task 扫描窗口。若看到 panic/自动重启，优先提取上一槽。若必须人工复位，记录复位方式及时间。空槽或缺最后几行都算取证失败，保留原始数据，先查触发和持久化链再决定下一轮。
3. 有调用栈时按上表收束。若没有内核 restart 入口但日志完整覆盖触发，追踪 Android init、SurfaceFlinger/HWC/Binder 的最后进展。若 DRM shutdown 已返回而 `device_shutdown` 未返回，查同次最后一个设备回调。若已进入 `machine_restart` 才停，才审计 reboot mode/bootloader 的实际转接。首次故障归档后停止重复触发。
