# Find X3 (PEDM00 / 5.15.197) 实机只读审计 — 2026-12-09 09:32 CST

等待 Opus 5.5 分析 `/data` umount busy 期间的只读巡检。无重启、无刷机、无模块装卸；
唯一写入设备的是推送只读脚本 `/data/local/tmp/fx3_live_audit_root.sh`（审计后删除，源码见 `root_capture.sh`）。

- 设备：USB `7f95dee9`，`5.15.197-o-g5f6c469e916c-dirty`，`sys.boot_completed=1`，电量 83% Charging（Good，34.1°C，cycle 1847）
- 证据：`00_meta.txt` … `11_stats.txt`、`timeline-090805.txt`、`timeline-091930.txt`（slot.bin 源在设备 `/data/local/tmp/fx3_crash/20261209-090805|091930/`，主机副本不入 git；07:23/07:39 两槽此前已分析，本轮新增 09:08/09:19 两槽）
- 勘误：`01_basic.txt`/`02_interrupts_wakeup.txt`/`09_remoteproc_subsystems.txt` 的 root 段因 `su -c` 引号被 adb 拆开而失败（文件头可见），已被 `10_root.txt`（推送脚本方式重抓）取代；非 root 段（df、interrupts、dumpsys）有效。

## 结论分级

### P0 — 已知在途项，本轮确认仍未生效（不要在本审计内处理）

1. **自动亮度/ALS 仍缺失**：`Total 21 h/w sensors`（仅 lsm6dso + 虚拟），`mLightSensor=null`、`mAmbientLux=-1.0`、FallbackBrightness；`sensors_list.txt` 无 tcs3408/alsps/light；SLPI/ssc running，`pad_als row_coe=110 110`；`oplus_sensor` 与 `oplus_sensor5` 双 [permanent] 并存。待 vendor 刷 7492 B 版（sensor 线）。
2. **s2idle/WiFi/BT 修复均未在当前启动生效**：
   - `fx3_s2idle_guard` 仍持锁，`suspend_stats/success=0`；
   - `WCNSS_qcom_cfg.ini` bind 未生效：`/vendor/...` 仍 `gEnableLpassSupport=1` 且无 `gSuspendMode`，mount 表无 wcnss bind（`/data/vendor/...` 补丁副本存在）。注意 09:08 启动时序：ksud post-fs-data 7.865–8.416s 结束，`fx3_wlan_module` 8.452s 加载——时序余量仅 36ms，且当时脚本尚未部署（09:25 才部署）；当前启动脚本已在但 bind 仍不在 mount 表，疑似 HybridMount 命名空间/overlay 未传播到 wlan 读取路径。下一步给脚本加日志（对照 sensor 脚本的 `exec >>"$LOG"`）再冷启验证，禁止运行时热重载 wlan。
   - `msm_geni_serial` 补丁参数不存在（`/sys/module/msm_geni_serial/parameters/` 无此目录）→ 当前是原厂模块，补丁 `.ko` 仅在 `/data/local/tmp` 待刷 vendor。
   - 关联状态：`wifi_on=0`（09:09 热重载测试关 WiFi 后未恢复）、`bluetooth_on=1`/BT State=ON、蜂窝 `rmnet_data2` 有 IP 数据正常。
3. **`/data` umount busy**：新增槽位证据支持 Opus 分析——bootcount=2201 于 5185.748s 收到 `reboot,shell`，5188.851s 起 init 成功卸载 8 个 `/data_mirror/*` 子挂载，`/data/user/0` 首次 busy，随后 `/data` 每 ~100ms 重试 busy（捕获到 30 次）。关机段另有未被回收的未跟踪僵尸（pid124 init、pid19067 com.phoenix.read）。本轮 `lsof /data`（toybox）为空、`/sys/fs/pstore` 为空，持有者定位需 `/proc/*/fd` + mountinfo 扫描。

### P1 — 已知但未修复，本轮仍复现（跨线已记录）

4. **Goodix FP `gf_release` IRQ 双重释放**：每次启动必现 `Unbalanced IRQ 507 wake disable` + `Trying to free already-free IRQ 507`（`gf_release+0x54/0x60 [goodix_optical_fp]` → `__fput`）。091930 启动在 13.482s、47.843s 各一次，2201 启动在 4808.279s 一次。此问题在 `sensors-20261208/live/dmesg.txt`、`fp-ta-fix/FP_TA_STATUS_ANALYSIS.md` 等多处早有记录，仍未修；风险为 FP IRQ wake 状态损坏。另其他启动中出现 IRQ505/506 变体（动态号）。
5. **ThermalHAL 盲区 + 无 cpuidle**：`dumpsys thermalservice` 显示 HAL 2.0 已连接但温度/cooling 全空、headroom 全 NaN；大量 `-usr`/skin/PMIC 区为空（`-step` 区可读 34.7–42.6°C）；`cpuidle/current_driver=none`。已在 `thermal-20261209/REPORT.md` Rank1/Rank5 定性，本轮确认持续存在（当前温度仅因负载低而温和）。
6. **SoundWire IRQ 不平衡**：091930 启动 15.087s `Unbalanced enable for IRQ 506`，栈 `enable_irq <- swrm_runtime_suspend [swr_ctrl_dlkm]`（runtime suspend 路径）。单次事件，音频 suspend/resume 唤醒链需留意。

### P2 — 本轮新发现/新确认的潜在问题

7. **NFC AOSP HAL 缺失并以 1Hz 空转重试**：`android.hardware.nfc@1.2::INfc/default` 未注册，hwservicemanager 每秒重试（87s 窗口 87 次；2201 槽 378 次）；`persist.sys.nfc.chip_name=unknown`；`/vendor/lib/modules/5.15` 无任何 `n*` NFC 模块、lsmod 无 nfc。OPLUS 的 nfc 服务虽 running，但框架侧 NFC 实际不可用，且该 1s 循环会在撤掉 s2idle-guard 后持续打断深度睡眠。
8. **1s/5s 复发失败环污染日志与唤醒**：QTI SDM/diag rmnet（1s，USB peripheral/diag socket 打不开）、OplusGpuMinidump（1s）、subsystem_ramdump（5s，exit 255）、MSM-irqbalance + SmcInvoke/ion/PFM（5s）、horae `/proc/shell-temp`（5s）、camera APS_ALOG 写 `/data/vendor/cam_alog_*.txt` 失败（5s，HAL 自述需关 SELinux）、PerformanceService `sched_assist_scene` 缺失（10s，`CONFIG_OPLUS_SCHED_GROUP_OPT` 关闭所致）。后果：logcat 3000 行仅覆盖 ~87s、dmesg 环约数分钟即轮转（当前 dmesg 仅剩 696s 之后），取证窗口被压缩；撤 guard 后这些 1–5s 唤醒将直接吃掉 s2idle 收益。瞬时 CPU 低（top 770% idle）。
9. **充电/电池统计 HAL 节点错位**：charger-V6 每 ~5s 打不开 `/sys/class/oplus_chg/common/plc`；power.stats 每 ~30s 找不到 `battery_rm/passedchg/...` 等节点；`OplusBatteryService: wirelessEnable is null`；`dumpsys battery` 中 `UsbHwStatus/BatteryHwStatus` 为 INT_MIN 哨兵。实际充电功能正常（83%、308mA），但快充/电池统计类特性大概率降级失效。
10. **其余信号**：`sensors-hal: ISystemSuspend::getService() failed`（单次，09:31:37，suspend 集成相关）；LinkPower/OplusNetlinkSocket `getFamilyId failed` 每 ~20s 重启线程；当前 2 个僵尸（`bspFwUpdate` ppid=1、`oemnvbkdaemon`）；hybrid-mount 在 8.330s 触发 21 条 ext4 kernfs `can not remove` WARNING（`ext4_put_super` 路径）——与 KSU HybridMount 挂载操作相关，建议 `/data` 话题一并评估该 metamodule 在关机卸载路径中的角色。
11. **091930 槽的第五次 suspend 挂死点**：`631.843s pmo_core_enable_wow_in_fw: system suspend wow` 后槽位戛然而止；此前 4 次 suspend 均由 IRQ453 `hs_uart_wakeup` 在 ~100–300ms 内唤醒。79.717s 的 `Hard Unloading` 后 reload 日志已滚出槽环（79.914s→421.030s 无保留行），不能用该槽证明 reload 时序，但 421s 起的 wlan bus suspend/resume 证明驱动已重新加载并在 WoW 路径下运行。

### 已改善/未复现

- `camera-provider@2.4` 5s SIGABRT 风暴（thermal-20261209 Rank2）：本轮 87s logcat 窗口 CamX/SIGABRT 为 0，provider 进程已存活 14 分钟。需更长窗口确认是否启动依赖性复发。
- 四个 remoteproc（lpass/ssc/turing/esoc0）均 running；蜂窝数据面正常；BT ON。

## 建议顺序（不在本审计执行）

1. 等 Opus 对 `/data` 卸载结论；优先决定 HybridMount 在卸载路径的角色与 `/data/user/0` busy 持有者。
2. s2idle 验证前先修 `fx3-wifi-suspend-fix/post-fs-data.sh` 的可观测性（落日志 + 绝对路径 + 校验 mount 结果），冷启确认 `/vendor` 文件内容为补丁值后再进 suspend 测试；恢复 `wifi_on`。
3. 撤 guard 前先处理 1s/5s 失败环与 NFC 重试（否则 s2idle 验收会被唤醒噪声污染），并单独验证 IRQ453 计数。
4. Goodix FP gf_release IRQ 配对修复、SWR IRQ506 runtime-suspend 配对修复应排期（每启动必现 WARNING）。
5. ThermalHAL/cpuidle 按 thermal-20261209 报告路线处理，勿与 s2idle 验证混跑。
