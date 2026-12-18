# SM8250 Linux 5.15 Oplus 厂商驱动全量审计报告与分阶段集成执行方案

> **文档路径**：`docs/sm8250-5.15-optimization/OPLUS_DRIVERS_AUDIT_AND_EXECUTION_PLAN.md`  
> **编写日期**：2026-12-15（**2026-12-18 更新**：Phase 1 + 2 + 3 + 4 + 5A 共 23 个默认模块已合入 `kernel_sm8250_5.15@72159871a` 并完成双机实机刷写验收）  
> **适用范围**：SM8250 (`kona`, 4+3+1) 4.19 → 5.15.197 移植项目双机统一配套  
> - **OnePlus 8T (`KB2000` / `kebab`)**：USB ADB `50a390b0`，ColorOS `KB2000_17.0.2.301(CN01)`  
> - **OPPO Find X3 (`PEDM00` / `OP4E5D`)**：USB ADB `7f95dee9`，ColorOS `PEDM00_17.0.2.301(CN01)`  
> **文档定位**：结合两台实机只读运行态审计、隔离试编 ABI/CRC 验证结果、4.19 SM8250 维护分支与 5.15 一加 11 源码供体，形成可直接指导后续工程落地的**完整评估报告 + 分阶段规划执行手册（Fresh-Context Ready）**。  
> **关联文档**：
> - `PROJECT_STATE.md`（单协调者全局状态表，子 Agent 严禁直接修改）
> - `docs/sm8250-5.15-optimization/EXECUTION_PLAN.md`（用户空间 4.19→5.15 路径断层与前期 Tier 1/2 规划）
> - `docs/sm8250-5.15-optimization/NEXT_STEPS_RUNBOOK.md`（Stage 0–8 服务清理、WALT/PerfHAL、基带 r7/r8 固化手册）
> - `docs/sm8250-migration/13-dual-sync-p1p2-20261218.md`（2026-12-18 双机 `a363634d2` 打包、刷机与 Phase 1/2 验收报告）
> - `docs/sm8250-migration/14-dual-vendor-p3p4p5a-20261218.md`（2026-12-18 双机 `72159871a` Phase 3 + 4 + 5A `vendor` 打包、刷机与全项验收报告）
> - `sm8250_nfc_nq_nci/README.md`（SM8250 通用 `nxp-nci.ko` 适配记录）
> - 本地离线试编审计归档：`/home/bruce/sm8250-oplus-audit-fJqoOSoN/{README.md,matrix.csv,qabi.tsv,reference419.txt,walt-build.txt,qcom.sh,qcom-extra.sh}`

---

## 0A. 2026-12-18 执行进度快照（`VERIFIED`，双机实机已刷写）

> **活跃代码基线**：`~/kernel_sm8250_5.15@72159871a`，共享核心 `5.15.197-o-g8d7cf4db3a07`（KMI/CRC 零改动，`out/core/SHA256SUMS` 不变）。
> **实机在役镜像**（`out/release-20261218-72159871a/`，详见 `docs/sm8250-migration/14-dual-vendor-p3p4p5a-20261218.md`）：
> - **OPPO Find X3 (`7f95dee9`)**：`boot-findx3-5.15.197-a363634d2-drv-ksulkm.img` (`7f8beec0...`, 不变) + `vendor-findx3-5.15.197-72159871a-p3p4p5a.img` (`e85ee322...`，`137 + 68 = 205` `.ko`，Phase 1/2/3/4/5A 全量固化)。
> - **OnePlus 8T (`50a390b0`)**：`boot-kebab-5.15.197-icc-syncstate-fix-sm8250-ksulkm-drv.img` (`6f7de33e...`, 不变) + `vendor-kebab-5.15.197-72159871a-p3p4p5a.img` (`fe819fed...`，`138 + 71 = 209` `.ko`，Phase 1/2/3/4/5A 全量固化)。

| 阶段 | 状态 | 提交（`kernel_sm8250_5.15`） | 双机验收结论 & 范围调整记录 |
|---|---|---|---|
| **Phase 1（基础接口止血）** | ✅ **INTEGRATED & VERIFIED** | `944e17af3`, `cf5e1bb16`, `4f49a1620`, `3864860f9`, `5d33365d8`, `a363634d2` | `rq_stats`、`nxp-nci`、`horae_shell_temp`、`oplus_bsp_mm_osvelte`、`oplus_bsp_midas`（修 `rasm_data` 踩内存与 Find X3 双 probe，息屏 219/193 次 `s2idle` 零异常）、`oplus_nfc` 全部在 `post-fs` 自动加载；双机 `horae` ENOENT = 0、`/proc/oplus_nfc/chipset=SN100T`、`/dev/osvelte` & `/dev/midas_dev` & `/dev/binder_stats` 权限与 SELinux 标签正常。**延后项**：`fsa4480-i2c` 延后至音频/USB-PD 专项（5.15 依赖 `ucsi_glink`、4.19 依赖已移除的 `POWER_SUPPLY_PROP_TYPEC_MODE`，且当前 `machine_dlkm` 未启用消费）。 |
| **Phase 2（观测与负载监控）** | ✅ **INTEGRATED & VERIFIED** | `f97d3c1f7`, `deaca5c8e`, `00c083573`, `6141e9a59`, `5d33365d8`, `a363634d2` | `oplus_procs_load` (`/proc/oplus_power/top_process`)、`oplus_freqqos_monitor` (`/proc/oplus_freqreq_monitor/*`, 3 簇 + `policy_ready=1`)、`oplus_bsp_task_cpustats` (`/proc/task_cpustats`)、`sm8250_sleep_stats` 均双机固化自启并通过验收。**范围调整**：① `oplus_subsys_sleep_monitor` 已修补空指针/泄漏并保留为可选源码（不默认自启），因双机实测 SM8250 4.19 ADSP/CDSP/SLPI 固件不写 SMEM 590/591（`-ENOENT`）；② `oplus_bsp_waker_identify` 延后（注册 `android_rvh_try_to_wake_up_success` 与 `game_opt/rt_info.c` 共享槽位，且并非 `s2idle` 唤醒源工具）。 |
| **Phase 3（调度基座）** | ✅ **INTEGRATED & VERIFIED**（含 6 笔审核修复；1 处低危 SLUB WARN 待补） | `7956b27ab`, `5b949f120`, `2664d04d7`, `7a9dbf725`, `c75dfb74d..61b7d02a4` | `oplus_bsp_sched_assist`（去 `kprobe` 规避 CFI Panic、统一 `oplus_sched_flags.mk` 锁定 `oplus_task_struct`、可回滚/永久初始化拆分）、`oplus_schedinfo`（修 `cpu_info_read` 2176B 栈帧与 `osi_preemptirq` 槽位 Bug）、`oplus_bsp_task_load` 双机固化自启。双机 `sched_assist_enabled=1`、29 个 cgroup 完整识别、`PerformanceService` `cpu_loading`/`sched_assist` 报错归零。**实机新抓 1 处供体 Bug**：Find X3 过载时 `osi_hotthread.c` 对带 `ctor` 的 slab 调 `kmem_cache_zalloc` 触发 1 次非致命 `WARN_ON_ONCE`（`mm/slub.c:1998`），下轮去掉 `ctor` 即可根除。 |
| **Phase 4（帧调度与游戏优化）** | ✅ **INTEGRATED & VERIFIED** | `27b5cb426`, `c9531d6ec`, `841318e2d`, `ca7b6bc74`, `7bba1bf8d` | `oplus_bsp_frame_boost` (V1)、`ua_cpu_ioctl` (V1)、`task_overload` 与 16 节点全量版 `game_opt`（含 5.15 移植 `dstate_dump.c`、`render_thread_info`、`ui_assist_thread`、`key_tasks`）双机固化自启。实测 ColorOS 17 `/proc/oplus_frame_boost/info` 已活跃录入 `ndroid.launcher`/`RenderThread` 与 `surfaceflinger`/`RenderEngine`，`gameopt-service` 活跃持有 `cpu_max_freq`/`cpu_min_freq` FD，0 AVC。 |
| **Phase 5A（Binder/锁/任务/QoS 调度）** | ✅ **INTEGRATED & VERIFIED** | `24ab80abe`, `eda4ad365`, `53ad3935b`, `e6258041f`, `22380e909`, `72159871a` | `oplus_binder_strategy` (`async_ux_enable=1`, 9 节点)、`oplus_locking_strategy` (mutex/rwsem/futex)、`oplus_bsp_task_sched` (`version=2`, 10 节点)、`oplus_bsp_qos_sched`（经 `sched_assist:qos_wake_up_new_task_callback` 链式转发规避第 3 个 RVH 注册者 `-EBUSY`，首次实机开机自启成功，5 节点读写正常）双机固化验收通过，0 BUG/CFI/AVC。 |
| **Phase 5B（WALT 完整协同重编）** | 🔜 **NEXT（需同步 `boot` `sched_walt.ko`）** | — | 待在 `qcom/perf/` 打开 `sched_walt.ko` 与 SA/FBG 双向协同宏，解耦循环依赖并评估切换 `walt` governor 及清理 4.19 `post_boot` 写入路径。 |
| **Phase 6–8** | ⏳ 待推进 | — | Phase 6 内存优化（`kswapd_opt` / `uxmem_opt` / `zram_opt` / `dynamic_readahead`，复用 `oplus_sched_flags.mk`）、Phase 7 网络优化、Phase 8 深度平台专项按路线图推进。 |

---

## 0. 执行红线与治理约束（Agent 必读）

1. **证据分级严格区分**：
   - `VERIFIED`：已在双机实测抓取或已实际隔离编出 `.ko` 并通过静态 `modversions` CRC 对照。
   - `HYPOTHESIS`：基于源码接口、DT 匹配度与用户空间消费方判断具备集成价值，但**尚未上机加载、未验证运行时稳定性/SELinux/功耗收益**。
   - `REJECTED` / `REGRESSION`：已验证与当前基线冲突或导致退化，严禁引入。
2. **禁止破坏当前 `vmlinux` KMI**：当前运行内核 `5.15.197-o-g5f6c469e916c-dirty` 与 `out-control/vmlinux.symvers`（8,638 符号 / 548 个 `android_vh/rvh`）完全一致。Phase 1–7 仅构建 out-of-tree `.ko`，所有上线模块必须 100% 通过静态 CRC 对照，严禁改动 `vmlinux` 符号表。
3. **严禁在线 `rmmod`**：禁止对运行中设备卸载任何 vendor/调度/硬件/相机/PCIe 模块（易触发内核 panic 或挂死）。所有模块验证必须通过开机 overlay / `vendor` 镜像生效并干净重启。
4. **严禁未经用户批准刷写分区、合并或推送**：优先使用零刷机 KSU 模块 / `insmod`（仅限独立无状态测试模块）验证，通过门禁后再统一固化到 `/vendor/lib/modules/5.15/`。
5. **严禁 `ioremap` 未验证 MMIO 地址**；严禁破坏已验证的 **`s2idle` 深度休眠基线**（`suspend_stats/success` 正常递增）与 **Find X3 纯软件 QMAP 5G 基带通路**。
6. **严禁引入与 KernelSU LKM v3.3.2 冲突的安全拦截模块**（`secureguard/rootguard`、`gki1.0/2.0`）或重编已证回归的 `qca_cld3_wlan.ko`。
7. **单一变量与留档**：每个 Phase 单独验证、单独留档到 `docs/sm8250-5.15-optimization/evidence/`；崩溃取证统一使用 `opporeserve5`（`oplus_kmsg_wb`），不使用 `ramoops`/`pstore`。重启验证注意规避当前 PSCI `cpuidle` 5.15 暖 `adb reboot` 锁死 P0（必要时使用 Recovery / 物理冷重启）。

---

## 1. 审计总览与核心结论

### 1.1 审计基准与试编汇总（`VERIFIED`）

| 审计项目 | 已核验基准 / 结果 |
|---|---|
| **OnePlus 8T (`KB2000`)** | 序列号 `50a390b0`，主快照 boot ID `58ded101-240d-45f6-a499-fc9dfbdbec30`（WALT 单独采样 `b1ad6c48`） |
| **OPPO Find X3 (`PEDM00`)** | 序列号 `7f95dee9`，快照 boot ID `2fbc73f2-3170-4b04-af11-e38000a67454` |
| **实机内核与配置哈希** | `5.15.197-o-g5f6c469e916c-dirty`，双机 `/proc/config.gz` 与 `out-control/.config` SHA-256 完全一致 (`aebc6069f5dacbab...`) |
| **权威参考符号表** | `fx3_device_analysis/review-ksu-20261205/build-v3.2.2/out-control/vmlinux.symvers` (`88cb4810...`) + `smem.symvers` + 联合构建 `qcom/Module.symvers` |
| **4.19 SM8250 参考源码** | `~/android_kernel_oneplus_sm8250`，分支 `feat/oplus-kernel-log-v2`，HEAD `8e94f0df0ba0` |
| **5.15 Oplus 供体源码** | `/home/bruce/kernel_build/oneplus11_a16/{vendor/oplus/kernel,kernel_platform/msm-kernel}`（仓库 HEAD `6b14b080` / `common` `5f6c469e9`） |
| **离线试编工具链与构建树** | `clang-r450784e` (`LLVM=1 LLVM_IAS=1`) + `.kernel-sources/e5d9-v8-kernel-out`（与真机同 release，仅差异 `I2C_QCOM_GENI` 与 KSU 菜单） |
| **隔离试编软件模块成果** | 共成功生成 **55 种**不同名称的 `.ko`；其中 **54 种**静态 `modversions` CRC 100% 对照通过（余 1 个 `oplus_bsp_hybridswap_zram.ko` 依赖未纳入参考集的 `zsmalloc` 10 项导出）；**13 条**试编路径未通过（含重复/旧版目录） |
| **硬件/DT 扩展审计补充** | 双机实测 `/sys/bus/{i2c,platform}/devices` 未绑定设备清单，识别出 NFC、Type-C 模拟音频开关、壳温、Sensor Feedback、SIM/RF 检测、安全信息及 Find X3 2S 充电/无线充等具体硬件缺口 |

> **核心架构判断（三源协同原则）**：
> 当前 SM8250 5.15 已经打通了绝大多数基础硬件驱动，但 **Oplus 软件栈（调度辅助、帧率加速、功耗统计、内存观测、游戏优化、网络策略）仍存在大面积缺口**，导致 ColorOS 17 用户层多个常驻服务持续空转或报错。本次隔离试编证明：**无需从头把 4.19 整套调度/软件栈硬搬到 5.15**，最合理的工程策略是三源协同：
> 1. **5.15 一加 11 源码 (`oneplus11_a16/vendor/oplus/`)**：提供驱动主体、5.15 内核 API 适配与 Android GKI Vendor Hook 实现；
> 2. **4.19 SM8250 维护分支 (`~/android_kernel_oneplus_sm8250`)**：提供机型专属硬件驱动、SM8250 SMEM/充电架构参考及 5.15 缺失的旧用户层 ABI 补齐（如 `game_opt` 的 `dstate_dump.c`、`op_ant_detect.c`）；
> 3. **双机 ColorOS 17 实机用户空间**：作为最终 ABI 验收标准，决定实际需要保留、改名或补齐的 `/proc`、`/dev`、`/sys` 与 Netlink 接口。

---

### 1.2 双机当前已加载的 Oplus/厂商驱动基线（`VERIFIED`，无需重复移植）

| 功能域 | 当前实现（已加载或内置） | 8T (`50a390b0`) | Find X3 (`7f95dee9`) | 备注 |
|---|---|---|---|---|
| **应用冻结（墓碑）** | `oplus_hans.ko` | ✅ | ✅ | 已对接 `hans` 守护进程 |
| **存储 IO 统计 / 文件监控** | `CONFIG_OPLUS_FEATURE_STORAGE_IO_METRICS=y`、`FILE_MONITOR=y`、`BLOCKIO_UX_OPT=y`、`F2FS_APPBOOST=y` | ✅ | ✅ | 已内置于 `vmlinux`，对应 `/proc/oplus_storage` |
| **基础调度配置** | `CONFIG_OPLUS_FEATURE_PERFORMANCE_SCHED=y`、`OPLUS_SCHED_TUNE=y`、`SCHED_DDL=y`、`SCHED_GROUP_OPT=y` | ✅ | ✅ | 内置，但 SA/FBG/EAS/QoS 均未启用 |
| **高通调度本体** | `sched_walt.ko`（Build ID `c88cff6c636342c2ef785a503f12e35e8e8e0d34`） | ✅ | ✅ | **编译时关闭了 SA/FBG 协同宏**（见 §2.2） |
| **异常日志写回** | `oplus_kmsg_wb.ko` (`opporeserve5`) | ✅ | ✅ | 崩溃抓包核心，禁止被其他方案替换 |
| **基带重启记录** | `oplus_mdmrst.ko` | ✅ | ✅ | 与 `qcom_q6v5` 协同 |
| **工程与启动信息** | `oplus_project.ko`、`oplusboot.ko`、`buildvariant.ko`、`boot_mode.ko`、`device_info.ko` | ✅ | ✅ | `/proc/oplusVersion`、`/proc/devinfo` |
| **触控模块组** | `oplus_bsp_tp_{comon,custom,syna_comnon,tcm_oncell}.ko` + `oplus_bsp_fw_update.ko` | ✅ | ✅ | 仅缺少数扩展节点（`tp_misc`/`wireless_charge_detect`） |
| **光学指纹** | `oplus_fp_common.ko` + `goodix_optical_fp.ko` + `panel_event_notifier.ko` | ✅ | ✅ | `/dev/goodix_fp` 已实机验证 |
| **显示扩展** | `msm_drm.ko`（含 `/dev/oplus_display` 与 `/sys/kernel/oplus_display/*`） | ✅ | ✅ | `fp_type=BIT(0)` 隔离 HBM/`UI_READY`，勿盲开完整 OFP/ADFR |
| **触感与音频 PA** | `aw8697.ko`、`haptic_feedback.ko`、`tfa98xx_v6_dlkm.ko` | ✅ | ✅ | 双机均为双 `tfa98xx@34/35` |
| **电量计 / 充电基础** | `oplus_bq28z610_bms.ko`、`qpnp_smb5_main.ko`；8T 另含 `oplus_fastchg.ko` | ✅（含快充） | ⚠️（仅基础充/BMS） | Find X3 缺 `/sys/class/oplus_chg` 及 6 个充电硬件驱动 |
| **NFC / 三段式 / 传感器** | 8T：`nxp_nci.ko`、`oplus_bsp_tri_key.ko`、`oplus_bsp_ist_{up,down}.ko`、`oplus_sensor.ko`；Find X3：`oplus_sensor6.ko`、`mhi_dev_satellite.ko` | ✅ | ⚠️（缺 NFC） | Find X3 缺 `nxp-nci.ko` 固化 |

---

### 1.3 实机用户空间明确缺失的内核接口与硬件未绑定清单（`VERIFIED`）

#### A. 软件与系统服务接口缺口（双机实测）

| 内核接口路径 | 8T (`50a390b0`) | Find X3 (`7f95dee9`) | 对应功能与消费方 | 实机运行态/日志实证 |
|---|---|---|---|---|
| `/sys/devices/system/cpu/cpu0/rq-stats/def_timer_ms` | ❌ | ❌ | IRQ 均衡定时通知 (`vendor.msm_irqbalance`) | 服务约每 5s 循环 `restarting`，MHI 中断 100% 压在 CPU0 |
| `/proc/shell-temp` + `shell_{back,frame,front}` TZ | ❌ | ❌ | 机身壳温管理 (`horae`) | `horae` 运行中；`logcat`: `E horae: open /proc/shell-temp failed (ENOENT)` |
| `/dev/midas_dev` + `/dev/binder_stats` | ❌ | ❌ | 功耗与 Binder 统计 (`midasd` / `cammidasservice`) | `midasd`、`cammidasservice` 运行中；Find X3 DT `midas_pdev` 未绑定 |
| `/dev/osvelte` | ❌ | ❌ | 进程/DMA-BUF 内存统计 (`performance.hal`) | `init` 声明 `chown/chmod /dev/osvelte`，节点缺失 |
| `/proc/oplus_healthinfo/cpu_loading` 等 | ❌ | ❌ | CPU 负载与卡顿监控 (`performance.hal` / `midasd`) | `logcat`: `PerformanceService: open /proc/oplus_healthinfo/cpu_loading failed!` |
| `/proc/oplus_scheduler/sched_assist/*` | ❌ | ❌ | Oplus UX 调度辅助 (`ormsHalService` / `gameopt`) | `ormsHalService` 运行中；`post_boot` 仍在写旧 4.19 路径 |
| `/proc/oplus_frame_boost/sys_ctrl` | ❌ | ❌ | 帧调度加速 (`ormsHalService` / `gameopt`) | `ormsHalService` 与 `gameopt` 均访问，节点缺失 |
| `/proc/game_opt/*` (13 个节点) | ❌ | ❌ | 游戏性能/限频/D-state 监控 (`gameopt_hal_service`) | `gameopt_hal_service-1-0` 运行中，目录完全缺失 |
| `/proc/oplus_mem/kswapd_debug` & `kswapd_load_stat` | ❌ | ❌ | `kswapd` 内存回收观测与调控 (`oplus_kswapd_profile.sh`) | `logcat`: `Process: Unable to open /proc/oplus_mem/kswapd_debug` |
| `/proc/oplus_subsys_sleepmon/{adsp,cdsp,slpi}_compact` | ❌ | ❌ | 子系统休眠统计 (`QcomSubSystemLpmParser`) | `logcat`: `file not exists: /proc/oplus_subsys_sleepmon/adsp_compact` |
| `/proc/task_overload/{abnormal_task,skip_goplus_enabled}` | ❌ | ❌ | 异常负载监控 (`ormsHalService` / `init.oppo.reserve.rc`) | `init` 声明权限，节点缺失 |
| `/dev/nq-nci` | ✅ | ❌ | NXP SN100T NFC (`nqnfc_1_2_hal_service`) | 8T `3-0028` 已绑定；Find X3 `6-0028` 未绑定 |
| `/sys/class/oplus_chg/*` & `/dev/oplus_chg` & `/dev/wls_dev` | ✅ | ❌ | Oplus 充电/电量/无线充 HAL (`charger-V6-service` / `power.stats`) | `logcat`: `Failed to open /sys/class/oplus_chg/common/plc` 与 `battery_rm` |

#### B. 双机设备树中未绑定的厂商硬件/平台节点补充（`VERIFIED`）

| 未绑定 DT 节点 / 总线地址 | `compatible` | 适用机型 | 对应 5.15 / 4.19 源码 |
|---|---|---|---|
| `shell_back` / `shell_frame` / `shell_front` | `oplus,shell-temp` | **双机** | 5.15 `vendor/oplus/kernel/cpu/thermal/horae_shell_temp.c` |
| `midas_pdev` | `oplus,midas-pdev` | Find X3 | 5.15 `vendor/oplus/kernel/cpu/midas/v1_gki/` |
| `i2c 6-0028` (`984000.i2c`) | `qcom,nq-nci` | Find X3 | 仓库已有 `sm8250_nfc_nq_nci/nxp-nci.ko` |
| `soc:nfc_chipset` | `oplus-nfc-chipset` | **双机** | 5.15 `msm-kernel/drivers/nfc/oplus_nfc/oplus_nfc.c` |
| `i2c 2-0042` (`884000.i2c`) | `qcom,fsa4480-i2c` | **双机** | 5.15 `out/kona-thinlto/dist/fsa4480-i2c.ko`（或 `vendor/oplus/kernel/audio/codecs/fsa44xx`） |
| `soc:oplus_sim_detect` | `oplus, sim_detect` | **双机** | 5.15 `vendor/oplus/kernel/network/oplus_network_sim_detect/sim_detect.c` |
| `soc:oplus_rf_cable` / `soc:oem_rf_cable` | `oplus,rf_cable` / `oem,rf_cable` | Find X3 / 8T | 5.15 `msm-kernel/drivers/misc/oplus_rf_cable_monitor.c` / 4.19 `op_ant_detect.c` |
| `soc:oplus-gpio` | `oplus,oplus-gpio` | Find X3 | 5.15 `msm-kernel/drivers/misc/oplus_gpio.c` |
| `soc:oplus_secure_common` | `oplus,secure_common` | **双机** | 5.15 `vendor/oplus/secure/common/bsp/drivers/oplus_secure_common/` |
| `soc:sensor_fb` | `oplus,sensor-feedback` | **双机** | 5.15 `vendor/oplus/sensor/kernel/qcom/sensor/oplus_sensor_feedback/` |
| `3-000a` / `3-0068` / `8-005c` / `8-0061` / `soc:oplus,{battery_log,track-charge}` | `oplus,rk826-fastcg` / `oplus,da9313-divider` / `oplus,mp2650-charger` / `oppo,nu1619-charger` | Find X3 | 4.19 `drivers/power/oplus/` + 5.15 `vendor/oplus/kernel/charger/`（需架构适配） |

---

## 2. 驱动分类评估与技术分析

### 2.1 第一类：优先直接编译/集成的驱动（高确定性、低改动）

#### A. 已隔离试编并通过 CRC 校验的软件/系统模块（`VERIFIED` 编译+CRC / `HYPOTHESIS` 上机）

| 模块 | 试编 | CRC 项数 | 集成难度 | 优先级 | 核心价值与上机前置核查点 |
|---|---|---|---|---|---|
| **`rq_stats.ko`** | ✅ | 18 (OK) | 低 | **P0** | 提供 `/sys/devices/system/cpu/cpu0/rq-stats/def_timer_ms`，根治 `vendor.msm_irqbalance` 每 5s 重启与 MHI 中断单核堆积（需早于 `msm_irqbalance` 加载） |
| **`horae_shell_temp.ko`** | ✅ | 30 (OK) | 低 | **P0** | 绑定双机 `shell_{back,frame,front}` DT，创建 `/proc/shell-temp`，消除 `horae` 持续 ENOENT；上机需核对三路索引映射与用户层回写值 |
| **`nxp-nci.ko`**（已有产物） | ✅ | 已有 | 低（Find X3 固化） | **P0** | 复用 `sm8250_nfc_nq_nci/nxp-nci.ko` 补齐 Find X3 NFC (`/dev/nq-nci`)，按 `984000.i2c` + `qcom,nq-nci` 识别 |
| **`oplus_bsp_midas.ko` (`v1_gki`)** | ✅ | 56 (OK) | 低至中 | **P0** | 提供 `/dev/midas_dev` 与 `/dev/binder_stats` 给 `midasd` / `cammidasservice`；**必须选 `v1_gki`**（`v1` 缺 `oplus_midas.h`，`v2` 缺 `trace/hooks/midas_dev.h`）；需核对 ColorOS 17 `midasd` ioctl 与共享内存布局 |
| **`oplus_bsp_mm_osvelte.ko`** | ✅ | 113 (OK) | 低至中 | **P1** | 提供 `/dev/osvelte`（DMA-BUF、进程内存、lowmem 调试）；`sm8250_515_opt/tier1_mm/` 已有构建脚本；需核查 SELinux 标签与 ioctl 兼容 |
| **`oplus_freqqos_monitor.ko`** | ✅ | 50 (OK) | 低 | **P1** | 观测 FreqQoS 投票源，排查异常锁频/功耗问题 |
| **`oplus_bsp_task_cpustats.ko`** | ✅ | 36 (OK) | 低 | **P1** | 任务级 CPU 负载与能耗统计，补齐功耗观测链路 |
| **`oplus_bsp_waker_identify.ko`** | ✅ | 39 (OK) | 低 | **P1** | 唤醒源识别，辅助排查 `s2idle` 待机 `[timerfd]` 等唤醒源 |
| **`oplus_procs_load.ko`** | ✅ | 29 (OK) | 低 | **P1** | 进程负载统计（`midasd` 探测 `/proc/oplus_power/top_process` 相关） |
| **`oplus_bsp_sigkill_diagnosis.ko`** | ✅ | 21 (OK) | 低至中 | **P2** | 记录异常 `SIGKILL` 诊断，辅助定位后台杀进程 |
| **`oplus_freeze_debug.ko`** | ✅ | 20 (OK) | 低至中 | **P2** | 配合 `oplus_hans` 进行应用冻结/解冻调试 |

#### B. 硬件/平台与事件上报补充候选（来源 5.15 同源树，待单独试编+CRC 核验）

| 模块 | 5.15 源码路径 | 优先级 | 说明与注意事项 |
|---|---|---|---|
| **`oplus_nfc.ko`** | `msm-kernel/drivers/nfc/oplus_nfc/oplus_nfc.c` | P1 | 绑定双机 `soc:nfc_chipset`，提供 `/proc/oplus_nfc/chipset`，仅依赖 `oplus_project` (`get_project`) |
| **`fsa4480-i2c.ko`** | `out/kona-thinlto/dist/fsa4480-i2c.ko` / `vendor/oplus/kernel/audio/codecs/fsa44xx/` | P1 | 绑定双机 `2-0042` (`qcom,fsa4480-i2c`) Type-C 模拟音频开关，需做 CRC 校验与 Type-C 耳机实测 |
| **`oplus_network_sim_detect.ko`** | `vendor/oplus/kernel/network/oplus_network_sim_detect/sim_detect.c` | P2 | 绑定双机 `soc:oplus_sim_detect` (`oplus, sim_detect`)，纯 GPIO + `/proc/sim_detect` |
| **`oplus_rf_cable_monitor.ko`** (+ 8T `op_ant_detect`) | 5.15 `msm-kernel/drivers/misc/oplus_rf_cable_monitor.c`；8T 参考 4.19 `op_ant_detect.c` | P2 | 绑定 Find X3 `oplus,rf_cable` 与 8T `oem,rf_cable` |
| **`oplus_secure_common.ko`** | `vendor/oplus/secure/common/bsp/drivers/oplus_secure_common/` | P2 | 绑定双机 `soc:oplus_secure_common`，提供 `/proc/oplus_secure_common/{secureSNBound,oemLogEncrypt}` 供 `oplus_log_olc.sh` 读取；需核验 `qcom_scm_query_encrypted_log_feature` 导出 |
| **`oplus_gpio.ko`** | `msm-kernel/drivers/misc/oplus_gpio.c` | P2 | 绑定 Find X3 `soc:oplus-gpio` |
| **`keventupload` / `dft/feedback` / `dft/olc`** | `vendor/oplus/kernel/{secureguard/keventupload,dft/common/{feedback,olc}}/` | P2 | 为运行中的 `oplus_kevent`、`olc2-V1-service` 及 `sensor_feedback` 提供 `oplus_kevent_fb` / `olc_raise_exception` 上游符号 |

---

### 2.2 第二类：最具性能价值、需成组联合适配的 Oplus 调度与内存栈（13 个模块）

在补齐 QCOM / WALT / Audio Perf 构建开关后，以下 **13 个核心模块已全部联合编译成功且静态 CRC 100% 通过**（`VERIFIED`）：

| 模块 | 核心功能 | CRC 项数 | 依赖 (`modinfo depends`) |
|---|---|---|---|
| **`oplus_bsp_sched_assist.ko`** | Oplus UX 调度辅助（全栈基石） | 141 | 无（依赖 `vmlinux` VH） |
| **`oplus_schedinfo.ko`** | CPU Jank 统计、`/proc/oplus_healthinfo/*` | 149 | `oplus_bsp_sched_assist` |
| **`oplus_bsp_frame_boost.ko`** | 帧调度加速与 FBG 核心 | 89 | `oplus_bsp_sched_assist` |
| **`ua_cpu_ioctl.ko`** | 用户层 `/proc/oplus_frame_boost/sys_ctrl` ioctl 入口 | 73 | `oplus_bsp_frame_boost` |
| **`oplus_bsp_qos_sched.ko`** | 线程 QoS 分级调度 | 50 | `oplus_bsp_sched_assist` |
| **`oplus_bsp_task_sched.ko`** | 任务调度优化 | 75 | `oplus_bsp_frame_boost` |
| **`oplus_bsp_task_load.ko`** | 任务负载统计 | 36 | 无（可独立链接） |
| **`oplus_binder_strategy.ko`** | Binder 调度与 UX 继承 | 81 | `oplus_bsp_sched_assist` |
| **`oplus_locking_strategy.ko`** | Mutex/RWSEM 锁竞争与 UX 继承 | 78 | `oplus_bsp_sched_assist` |
| **`task_overload.ko`** | 异常负载监控 (`/proc/task_overload/*`) | 40 | `oplus_bsp_frame_boost` |
| **`oplus_bsp_uxmem_opt.ko`** | 前台 UX 快速页池优化（实际使用 `android_vh_free_unref_page_bypass`，非 `free_page`） | 61 | `oplus_bsp_sched_assist` |
| **`oplus_bsp_zram_opt.ko`** | ZRAM 调度协同优化 | 28 | `oplus_bsp_sched_assist` |
| **`oplus_bsp_dynamic_readahead.ko`** | 动态文件预读优化 | 16 | `oplus_bsp_sched_assist`, `oplus_schedinfo` |

**模块依赖层次（严禁混用不同编译开关的产物，因共享 `android_oem_data1` 布局）**：

- **`oplus_bsp_sched_assist.ko`**（根依赖）
  - **`oplus_schedinfo.ko`** → `oplus_bsp_dynamic_readahead.ko`
  - **`oplus_bsp_frame_boost.ko`** → `ua_cpu_ioctl.ko`、`task_overload.ko`、`oplus_bsp_task_sched.ko`
  - `oplus_bsp_qos_sched.ko`
  - `oplus_binder_strategy.ko`
  - `oplus_locking_strategy.ko`
  - `oplus_bsp_uxmem_opt.ko`
  - `oplus_bsp_zram_opt.ko`
  - `oplus_bsp_dynamic_readahead.ko`
- `oplus_bsp_task_load.ko`（可独立链接）

**已验证联合编译参考命令**（摘自 `/home/bruce/sm8250-oplus-audit-fJqoOSoN/{qcom.sh,qcom-extra.sh}`）：

```bash
# 主组合（9 模块）
flags_include="$(find "$PWD/qcom" -name Makefile -printf "-I%h ")"
opts=()
flags="-I$PWD/inc -DCONFIG_OPLUS_SYSTEM_KERNEL_QCOM=1 -DCONFIG_SCHED_WALT_MODULE=1 -DCONFIG_OPLUS_CPU_AUDIO_PERF=1"
for k in FEATURE_SCHED_ASSIST FEATURE_FRAME_BOOST FEATURE_CPU_JANKINFO \
         FEATURE_QOS_SCHED LOCKING_STRATEGY BINDER_STRATEGY \
         FEATURE_TASK_SCHED FEATURE_TASK_LOAD FEATURE_ABNORMAL_FLAG; do
  opts+=("CONFIG_OPLUS_$k=m")
  flags="$flags -DCONFIG_OPLUS_${k}_MODULE=1"
done
make -s -C "$B" M="$PWD/qcom" ARCH=arm64 LLVM=1 LLVM_IAS=1 CC=clang \
  "${opts[@]}" CONFIG_OPLUS_CPU_AUDIO_PERF=y KCFLAGS="$flags $flags_include" -j6 modules

# 扩展模块（ua_cpu_ioctl / uxmem_opt / zram_opt / dynamic_readahead），需传入 KBUILD_EXTRA_SYMBOLS=$PWD/qcom/Module.symvers
```

**上机前必须解决的 5 个关键技术问题**：

1. **当前实机 `sched_walt.ko` 关闭了 Oplus 协同分支（`VERIFIED`）**：
   - 双机运行中的 `sched_walt.ko` Build ID 为 `c88cff6c636342c2ef785a503f12e35e8e8e0d34`，对应配置中 `CONFIG_OPLUS_FEATURE_SCHED_ASSIST` 与 `CONFIG_OPLUS_FEATURE_FRAME_BOOST` 均未开启；
   - `msm-kernel/kernel/sched/walt/walt_rt.c:118–138` 等处的 `#if IS_ENABLED(CONFIG_OPLUS_FEATURE_FRAME_BOOST)` 协同代码在编译期被裁掉。
   - **对策**：分两步走 —— Phase 3/4 先在现有 `sched_walt.ko` 下验证独立 SA / FBG / SchedInfo 加载与基础接口（严查 `android_rvh_*` 注册槽位竞争、回调顺序与失败回滚）；Phase 5 再联动重编 Oplus 版 `sched_walt.ko` + 整套调度栈，并解决双向符号/循环依赖与 SM8250 3 簇（`4+3+1`）拓扑适配。
2. **ColorOS 用户空间脚本仍在写入 4.19 调度接口（`VERIFIED`）**：
   - 实机 `/system_ext/etc/init/init.sm8250.post_boot.rc`、`/system/bin/sm8250_post_boot.sh` 与 `/vendor/bin/init.qcom.post_boot.sh` 仍在写入已废弃的 `/proc/sys/kernel/{sched_assist_enabled,sched_qos_enable,sched_qos_mode,sched_upmigrate,sched_downmigrate}`；
   - 5.15 `sa_sysfs.c:1184` 创建的是 `/proc/oplus_scheduler/sched_assist/sched_assist_enabled`，且 WALT 路径在 `/proc/sys/walt/*`。需同步修正打包脚本和 `init` 配置并去重。
3. **Frame Boost 依赖独立 `ua_cpu_ioctl.ko`（`VERIFIED`）**：
   - 实际创建 `/proc/oplus_frame_boost/sys_ctrl` 的是 `cpu/uad/ua_ioctl/frame_boost/frame_ioctl_V1.c:804`，必须与 `oplus_bsp_sched_assist.ko` + `oplus_bsp_frame_boost.ko` 三件套同编同载，并核对 ColorOS 17 用户层 ioctl 命令字、结构体布局及是否需要 Multi-RTG。
4. **`oplus_schedinfo.ko` 栈帧超限警告（`VERIFIED`）**：
   - 链接阶段出现 `ld.lld: warning: stack frame size (2176) exceeds limit (2048) in function 'cpu_info_read'`；正式集成前必须将局部大数组改为 `kzalloc` / `kvzalloc` 动态分配，消除内核栈溢出风险。
5. **`oplus_bsp_eas_opt.ko` 功能宏裁剪提示（`VERIFIED`）**：
   - 本轮试编 `oplus_bsp_eas_opt.ko` 仅含 4 个导入符号，经查其 `Makefile` 发现 `fake_cap.o` 与 `oplus_iowait.o` 分别受 `CONFIG_OPLUS_FEATURE_FAKE_CAP` 和 `CONFIG_OPLUS_CPUFREQ_IOWAIT_PROTECT` 控制；后续如需补齐 `ormsHalService` 访问的 `/proc/eas_opt/*`，必须在编译参数中显式开启这两个子宏并与 WALT 联动验证。

---

### 2.3 第三类：可编译但用户空间 ABI / 路径 / SMEM 需改造的驱动

| 模块 | 试编 / CRC | 实机差异与改造方案 |
|---|---|---|
| **`game_opt.ko`** | ✅ / 86 (OK) | ColorOS 17 `gameopt_hal_service` 需要 13 个 `/proc/game_opt/*` 节点，5.15 版覆盖 8 个（`cpu_load`, `cpu_max_freq`, `cpu_min_freq`, `disable_cpufreq_limit`, `game_pid`, `heavy_task_info`, `rt_info`, `rt_num`），缺失 **5 个**：`render_thread_info`、`key_tasks`、`dstate/{dump_enable,duration,interested_tids}`。**方案**：以 5.15 `game_opt` 为主体，从 4.19 `drivers/soc/oplus/game_opt/dstate_dump.c:264` 及对应文件移植这 5 个节点，并核对 `render_thread_info` 交互格式。 |
| **`oplus_subsys_sleep_monitor.ko`** | ✅ / 13 (OK，补 `smem`) | 5.15 源码创建 `/proc/subsys_sleepmon/{adsp,cdsp,slpi}_compact`，而实机 `QcomSubSystemLpmParser` 读取 `/proc/oplus_subsys_sleepmon/*`。**方案**：修正 proc 目录命名，并实测核验 SM8250 ADSP/CDSP/SLPI 固件是否按预期 SMEM PID/ID 填充 `LPRINFO_SMEM_ID` / `SLEEPVOTERS_SMEM_ID`（缺失时安全返回空，不得崩溃）。 |
| **`oplus_bsp_kswapd_opt.ko`** | ✅ / 39 (OK) | 创建实机缺失的 `/proc/oplus_mem/{kswapd_debug,kswapd_load_stat,alloc_adjust_ctrl,kswapd_nice}`，但同时注册内存分配 VH 会改变真实回收行为。**方案**：拆分为两步 —— 先仅启用只读统计接口验证无异常，再单独开启分配策略做 PSI / LMKD / 掉帧 / 冷启 A/B 对照。 |
| **`oplus_sensor_feedback` & `oplus_ssc_interact`** | 待专项编译 | 双机 `soc:sensor_fb` (`oplus,sensor-feedback`) 未绑定，`oplus_sensor_fb` 守护进程访问 `/sys/devices/platform/soc/soc:sensor_fb/adsp_notify`；`init` 声明 `/dev/ssc_interactive`。**方案**：对照 4.19 核验 SM8250 `SMEM_SENSOR_FEEDBACK` (128) 结构体大小（参考 `oplus_sensor6` 6792B 对齐经验），并将 `oplus_ssc_interact` 显示回调对齐当前 `msm_drm.ko` 导出链。 |

---

### 2.4 第四类：Oplus 网络与 Wi-Fi 优化模块（11 个可编译，与基带数据面解耦推进）

| 模块 | 试编 / CRC | 4.19 维护分支启用状态 | 优先级与集成说明 |
|---|---|---|---|
| **`oplus_data_module.ko`** | ✅ / 78 (OK) | `CONFIG_OPLUS_FEATURE_DATA_MODULE=y` | **网络优先 1**：移动数据统计与策略 |
| **`oplus_stats_calc.ko`** | ✅ / 28 (OK) | `CONFIG_OPLUS_FEATURE_STATS_CALC=y` | **网络优先 2**：网络流量与状态统计 |
| **`oplus_score.ko`** | ✅ / 27 (OK) | 配套能力 | **网络优先 3**：链路质量打分 |
| **`oplus_connectivity_sla.ko`** | ✅ / 26 (OK) | `CONFIG_OPLUS_FEATURE_WIFI_SLA=y` | **网络优先 4**：Wi-Fi/蜂窝双通道协同 |
| **`oplus_connectivity_routerboost.ko`** | ✅ / 18 (OK) | `CONFIG_OPLUS_FEATURE_WIFI_ROUTERBOOST=y` | **网络优先 5**：路由器与游戏网络加速 |
| **`oplus_dns_hook.ko`** | ✅ / 39 (OK) | `CONFIG_OPLUS_FEATURE_DNS_HOOK=y` | DNS 劫持/加速处理 |
| **`oplus_wificapcenter.ko`** | ✅ / 20 (OK) | 配套能力 | Wi-Fi 能力中心 |
| **`oplus_app_monitor.ko`** | ✅ / 35 (OK) | 配套能力 | 应用网络状态监控 |
| **`oplus_vnet.ko`** | ✅ / 36 (OK) | 配套能力 | 虚拟网络功能 |
| **`oplus_qr_scan.ko`** | ✅ / 17 (OK) | 配套能力 | 扫码场景网络优化 |
| **`oplus_game_first.ko`** | ✅ / 19 (OK) | 配套能力 | 注：`android_rvh_udp_recvmsg` 在 `#ifdef TRACE_FUNC_ON` 下关闭，需确认有效功能面 |
| **`oplus_networks_tuning.ko`** / **`netlink_esreport.ko`** | ✅ / 2, 3 (OK) | — | **暂缓**：仅 2–3 个导入项，功能宏可能被裁剪或仅有初始化骨架 |
| **`oplus_wifi_wsa`** | ❌（缺 `get_project`） | — | 补 `oplus_project` 符号表后可重测，先确认硬件是否具备智能天线开关 |

> **网络模块集成约束**：正式加载前必须逐一核对 ColorOS 17 用户空间客户端（`com.oplus.framework.network.drs`、`opluswifikitservice`、`opluslinkkit`、`osysnetcontrol`）使用的 Generic Netlink family 名称、命令编号与属性结构，并排查哪些能力已迁至 `oplus_net_bpfloader` eBPF 以免重复挂钩。**底层 SDX55M / ESOC / MHI / QMAP / RMNET 仍按 `NEXT_STEPS_RUNBOOK.md` Stage 4–7 独立闭环**，最后再做双层联合验收。

---

### 2.5 第五类：试编未通过或需大改、暂缓直接加载的模块

| 模块 / 路径 | 实测问题 (`VERIFIED`) | 处置建议 |
|---|---|---|
| **`src/cpu/uad` (`UAG` governor)** | 补 QCOM WALT 私有头与 nonlinear freq 后仍报 `no member named 'len' in 'struct uag_gov_policy'` 与 `implicit declaration of function 'get_opp_capacity'` | **暂缓（Phase 8）**：先用高通原生 5.15 `walt` governor + SA/FBG/PerfHAL 2.2 释放红利 |
| **`src/cpu/cpufreq_health`** & **`src/power/cpufreq_health`** | 条件编译不完整（`undeclared identifier 'freq'` / 缺 `linux/cpufreq_health.h`） | 修正 QCOM 分支宏与私有头后再评估 |
| **`src/cpu/cpufreq_bouncing`** / **`cpufreq_effiency`** / **`oplus_omrg`** | 补私有头后试编通过（38 / 16 / 71 CRC OK），但强耦合平台频点表与热管理策略 | 暂缓至 Phase 8 结合 SM8250 OPP 与热控单独评估 |
| **`src/cpu/midas/v1`** & **`v2`** | `v1` 缺 `linux/oplus_midas.h`；`v2` 缺 `trace/hooks/midas_dev.h` | 废弃，统一使用已通过的 **`cpu/midas/v1_gki`** |
| **`src/mm/process_reclaim`** | 使用 4.19/旧版 `task_struct.state` 接口（5.15 已改为 `__state`） | 按 5.15 语义修正后再评估是否必要 |
| **`src/mm/gloom`** | 缺少 `register_trace_android_vh_get_from_fragment_pool` | 依赖基础内核未导出 hook，暂缓 |
| **`src/mm/ezreclaimd`** | 缺少 `ezr_min_avail_buffers_value` 等内存管理导出符号 | 需成套依赖移植，暂缓 |
| **`src/mm/exit_mm_optimize`** | 缺少 `get_next_memcg_break` memcg 扩展接口 | 暂缓 |
| **`src/cpu/power_diag`** & **`src/power/power_diag`** | `modpost: "cmdq_dump_usage"`（残留 MTK 平台依赖） | 清理 MTK 依赖后再评估 |
| **`oplus_bsp_hybridswap_zram.ko`** + **`oplus_bsp_zsmalloc.ko`** | 93 项导入中有 10 项 `zs_*` 依赖定制 `zsmalloc`，与当前运行态标准 `zram.ko`/`zsmalloc.ko` 互斥 | **独立专项（Phase 8）**：暂不替换现有稳定内存栈 |
| **Find X3 完整 Oplus 充电/无线充框架** | 5.15 `oneplus11_a16` 主框架依赖 `pmic_glink` (`qti_battery_charger`)，而 SM8250 是 SPMI `qpnp-smb5`；且 Find X3 DT 有 `oppo,nu1619-charger`（前缀差异）、`mp2650`、`rk826`、`da9313` 及旧 `usbpd_svid_handler` 兼容问题 | **硬件专项推进**：以 4.19 SM8250 充电实现 + `t3/charging-*` 分支 + 5.15 `oplus_chg` sysfs 契约分层适配，**禁止直接套用 8T `oplus_fastchg.ko`** |
| **DFR PMIC 强耦合模块** (`qcom_pmicwd`, `qcom_pmic_monitor`, `oplus_ordump`) | 直接访问 PMIC/PON 寄存器（PM8150 vs PM8550 差异），且当前存在 PSCI `cpuidle` 5.15 暖重启锁死 P0 | 待暖重启 P0 收口后，对照 PM8150 寄存器再评估 |

---

### 2.6 第六类：明确排除 / 冲突 / 非本机硬件（`REJECTED` / 不集成）

- **`vendor/oplus/kernel/secureguard/{rootguard,gki1.0,gki2.0}`**：拦截 `su`/`mount`/`execve`，与 **KernelSU LKM v3.3.2** 直接冲突，严禁集成。
- **`qca_cld3_wlan.ko` 重编**：`PROJECT_STATE.md` 已证 `oneplus11_a16` 源码重编导致卡 Logo `REGRESSION`，继续锁定出厂 `qca_cld3_wlan.ko`。
- **非本机硬件模块**：`explorer/`（马里亚纳 X / AON）、`charger/wireless_pen`、`device_info/pogo_keyboard`、`sensor/kernel/oplus_consumer_ir`（双机无红外）、`audio/mtk/`、`audio/codecs/{aw87xxx,aw882xx,sia81xx,sia91xx,sipa}`、`hall-mxm1120`（8T 实机三段式芯片为已加载的 IST8801，MXM1120 为板级二供空节点）。
- **已废弃 4.19 内核机制**：`sdcardfs`、`xt_qtaguid`、`lowmemorykiller`（Android 17/5.15 已由 FUSE-BPF + eBPF + PSI/LMKD 替代）。

---

## 3. 双机差异化硬件处理清单（OnePlus 8T vs OPPO Find X3）

| 硬件差异项 | OnePlus 8T (`KB2000`, `50a390b0`) | OPPO Find X3 (`PEDM00`, `7f95dee9`) | 统一适配策略 |
|---|---|---|---|
| **NFC (`SN100T`)** | `984000.i2c` / `3-0028` / `qcom,nq-nci` — **已绑定**，`/dev/nq-nci` 存在 | `984000.i2c` / `6-0028` / `qcom,nq-nci` — **未绑定**，`/dev/nq-nci` 缺失 | 复用 `sm8250_nfc_nq_nci/nxp-nci.ko` 固化进 Find X3 `vendor.img`；脚本与探测均按 `984000.i2c` + `compatible` 识别，**不硬编码 I2C 总线号** |
| **充电与快充** | 已加载 `oplus_fastchg` + `oplus_bq28z610_bms`，`/sys/class/oplus_chg` 存在 | 仅 `oplus_bq28z610_bms` + `qpnp_smb5_main`；缺 `/sys/class/oplus_chg` 与 6 个 DT 节点（`mp2650`/`rk826`/`da9313`/`nu1619` 等） | 保持 8T 现有基线不动；Find X3 按 4.19 参考 + `t3/charging-*` 分层独立推进（Gauge → 有线 2S 充电/VOOC → USB-PD → AirVOOC 无线充） |
| **三段式开关** | 已加载 `oplus_bsp_tri_key` + `oplus_bsp_ist_{up,down}` | 无硬件 | 保持 8T 独有模块集 |
| **RF 天线检测** | `soc:oem_rf_cable` (`oem,rf_cable`) | `soc:oplus_rf_cable` (`oplus,rf_cable`) | 5.15 `oplus_rf_cable_monitor.ko` 扩展兼容表或为 8T 适配 4.19 `op_ant_detect.c` |
| **Sensor SMEM 驱动** | `oplus_sensor.ko` | `oplus_sensor6.ko` (6792B 对齐) | 保持各机现有已验模块，新增 `oplus_sensor_feedback` 时按双机分别校验 SMEM 结构 |

---

## 4. 分阶段规划与执行路线图（Phase 1 – Phase 8）

### 4.1 与 `NEXT_STEPS_RUNBOOK.md` (Stage 0–8) 的协同关系

为避免两条主线冲突或重复构建，执行顺序与接口对齐如下：
- **Phase 1 的 `rq_stats.ko`** = `NEXT_STEPS_RUNBOOK.md` **Stage 2**（同一产物，直接共享构建与门禁 `G-S2`）；
- **Phase 1–2（观测与基础接口）** 可与 `NEXT_STEPS_RUNBOOK.md` Stage 1（服务清理）/ Stage 4（基带 r7 固化）并行推进，互不干扰；
- **Phase 3–5（Oplus 调度栈 + WALT 协同）** 紧接 `NEXT_STEPS_RUNBOOK.md` Stage 3（5.15 `post_boot` + `walt` governor A/B/C 对照）与 Stage 8（PerfHAL 2.2 / UClamp 迁移），统一清理 4.19 残留脚本写入；
- **Phase 7（Oplus 网络优化）** 必须在 `NEXT_STEPS_RUNBOOK.md` Stage 4–6（基带 r7 固化、状态机启停、r8 Warm-SSR）稳定后才进入联合验收。

---

### 4.2 逐阶段详细执行计划

#### Phase 1：基础接口止血与高确定性模块落地（P0）— ✅ 已完成并双机固化验收（2026-12-18，`a363634d2`）
- **目标模块**：
  - 双机共用：`rq_stats.ko`、`horae_shell_temp.ko`、`oplus_bsp_midas.ko` (`v1_gki`)、`oplus_bsp_mm_osvelte.ko`（按需同步验证 `oplus_nfc.ko`、`fsa4480-i2c.ko`）
  - Find X3 独有补齐：`nxp-nci.ko`（复用 `sm8250_nfc_nq_nci/nxp-nci.ko`）
- **工程任务**：
  1. 在工作区 `sm8250_515_opt/oplus_p1/` 建立可复现 Kbuild（全部模块相对 `out-control/vmlinux.symvers` 做 100% CRC 门禁校验 + `llvm-strip --strip-debug`）；
  2. `rq_stats.ko`：确保加载时机早于 `vendor.msm_irqbalance`，保留 SM8250 `/vendor/etc/msm_irqbalance.conf` 的 `PRIO=1,1,1,1,0,0,0,0`；
  3. `horae_shell_temp.ko`：逐一核验 `shell_front`/`shell_frame`/`shell_back` 编号映射，确认 `horae` 正常写入温度且 `thermal_zone*/temp` 读数合理（非异常恒 0 或跳变）；
  4. `oplus_bsp_midas.ko` (`v1_gki`) 与 `oplus_bsp_mm_osvelte.ko`：**分开单变量验证**，核查 `/dev/midas_dev`、`/dev/binder_stats`、`/dev/osvelte` 节点创建时机早于 `init` `chown/chmod`，抓取 `midasd`、`cammidasservice`、`performance.hal` 真实 `ioctl` 与 `avc: denied` 日志；
  5. Find X3 零刷机验证 `nxp-nci.ko` 绑定 `6-0028`、创建 `/dev/nq-nci` (`nfc:nfc 0660`)、刷卡/NFC 开关正常。
- **验收门禁 `G-P1`**：
  - `vendor.msm_irqbalance` 常驻 > 10 分钟不退出，`mhi`/`wlan` 中断分散至 `CPU0–3`；
  - `logcat` 中 `horae: open /proc/shell-temp failed` 归零，三路壳温随负载平滑变化；
  - `midasd` / `performance.hal` 无 ioctl 报错、无新 kernel warning/oops、无 SELinux 阻断性 `avc`；
  - 息屏 30 分钟 `s2idle` 成功率与待机电流无退化。
- **回滚**：移除 Phase 1 KSU overlay 并干净重启（严禁热 `rmmod`）。

#### Phase 2：待机观测与低风险负载监控补齐（P1）— ✅ 已完成并双机固化验收（2026-12-18，`a363634d2`）
- **目标模块**：`oplus_subsys_sleep_monitor.ko`、`oplus_freqqos_monitor.ko`、`oplus_bsp_task_cpustats.ko`、`oplus_bsp_waker_identify.ko`、`oplus_procs_load.ko`（可选 `oplus_bsp_sigkill_diagnosis.ko`、`oplus_freeze_debug.ko`）。
- **工程任务**：
  1. `oplus_subsys_sleep_monitor.ko`：将 `/proc/subsys_sleepmon` 适配为实机期望的 `/proc/oplus_subsys_sleepmon`（或兼容双路径），传入 `smem.symvers` 编译；实机验证 SM8250 ADSP/CDSP/SLPI 的 SMEM 条目是否真实存在及输出格式是否被 `QcomSubSystemLpmParser` 正确解析；
  2. 独立构建其余 4 个观测模块并通过 CRC 校验；
  3. 结合 `oplus_bsp_waker_identify.ko` 与 `oplus_subsys_sleep_monitor.ko` 采集一轮锁屏待机日志，直接反哺 P1 待机功耗（`~40–48 mA` floor / `[timerfd]` 唤醒）分析。
- **验收门禁 `G-P2`**：
  - `logcat` 中 `file not exists: /proc/oplus_subsys_sleepmon/*` 消除；
  - 所有观测模块加载后零 oops/SMEM 越界，息屏 30 分钟不增加额外唤醒次数。
- **回滚**：移除 Phase 2 overlay 重启。

#### Phase 3：Oplus 调度基座 `Sched Assist` + `SchedInfo` 落地（P0/P1 核心）— ✅ 已完成并双机固化验收（2026-12-18，`72159871a`）
- **目标模块**：`oplus_bsp_sched_assist.ko` (141 CRC)、`oplus_schedinfo.ko` (149 CRC)、`oplus_bsp_task_load.ko` (36 CRC)。
- **工程任务**：
  1. **修复 `oplus_schedinfo` 栈帧警告**：将 `cpu_info_read` 的 `2176B` 栈变量改为堆分配，确保编译 0 stack-frame warning；
  2. 在独立构建目录 `sm8250_515_opt/oplus_sched/` 按 `qcom.sh` 统一宏开关构建，导出 `Module.symvers` 供 Phase 4–6 共享；
  3. **不替换现有 `sched_walt.ko`** 先行验证：静态审查 `oplus_bsp_sched_assist` 与现有 `sched_walt.ko` 注册的所有 `android_rvh_*`（确认无重复抢占同一 restricted vendor hook 导致注册返回 `-EBUSY`）；
  4. **用户空间 4.19→5.15 路径迁移**：修正 `init.sm8250.post_boot.rc` / `sm8250_post_boot.sh`，停止写废弃的 `/proc/sys/kernel/sched_assist_enabled`，切换至 `/proc/oplus_scheduler/sched_assist/sched_assist_enabled` 并补齐 `ormsHalService` 权限与 SELinux `genfscon`。
- **验收门禁 `G-P3`**：
  - `dmesg` 无 `register_trace_android_rvh_* failed`、无 `android_oem_data1` 越界或 CFI fault；
  - `/proc/oplus_scheduler/sched_assist/*` 与 `/proc/oplus_healthinfo/cpu_loading` 节点就绪，`PerformanceService: open /proc/oplus_healthinfo/cpu_loading failed` 归零；
  - 连续 20 次滑动/冷启及 30 分钟 `s2idle` 稳定无异常。

#### Phase 4：帧调度加速与游戏优化 (`Frame Boost` + `UA ioctl` + `Game Opt`)（P1）— ✅ 已完成并双机固化验收（2026-12-18，`72159871a`）
- **目标模块**：`oplus_bsp_frame_boost.ko` (89 CRC)、`ua_cpu_ioctl.ko` (73 CRC)、`task_overload.ko` (40 CRC)、`game_opt.ko` (86 CRC，改造版)。
- **工程任务**：
  1. 与 Phase 3 同套 `Module.symvers` + 宏开关构建 `oplus_bsp_frame_boost.ko`、`ua_cpu_ioctl.ko`、`task_overload.ko`；
  2. 核对 ColorOS 17 `ormsHalService` / `gameopt-service` 调用 `/proc/oplus_frame_boost/sys_ctrl` 的 ioctl 命令号与数据结构，确认 Frame Boost V1 兼容性及是否需 Multi-RTG；
  3. **改造 `game_opt.ko`**：基于 5.15 `vendor/oplus/kernel/cpu/game_opt/`，参考 4.19 `drivers/soc/oplus/game_opt/dstate_dump.c` 补齐 5 个缺失节点（`render_thread_info`、`key_tasks`、`dstate/{dump_enable,duration,interested_tids}`），确保 13/13 覆盖 ColorOS 17 `gameopt_hal_service`；
  4. 补齐 `/proc/oplus_frame_boost/sys_ctrl`、`/proc/game_opt/*`、`/proc/task_overload/*` 的 `chown/chmod` 与 SELinux 策略。
- **验收门禁 `G-P4`**：
  - `/proc/oplus_frame_boost/sys_ctrl` 与 13 个 `/proc/game_opt/*` 节点全部可读可写且 `gameopt_hal_service` 零 ENOENT/EINVAL；
  - `dumpsys gfxinfo` 20 次桌面/信息流滑动 Jank % 及典型游戏帧率稳定性不低于并优于基线；`s2idle` 无回归。

#### Phase 5：WALT 完整协同重编 + `QoS` / `Task Sched` / `Binder` / `Locking`（P1 核心收益期）— 🟡 Phase 5A（4 模块）已完成固化验收（2026-12-18，`72159871a`）；Phase 5B（WALT 协同）待推进
- **目标模块**：Oplus 协同版 `sched_walt.ko` + 全套联合编译的 `oplus_bsp_sched_assist.ko`、`oplus_bsp_frame_boost.ko`、`oplus_bsp_qos_sched.ko`、`oplus_bsp_task_sched.ko`、`oplus_binder_strategy.ko`、`oplus_locking_strategy.ko`（按需评估开启 `FAKE_CAP`/`IOWAIT_PROTECT` 后的 `oplus_bsp_eas_opt.ko`）。
- **工程任务**：
  1. 在 `msm-kernel/kernel/sched/walt/` 启用 `CONFIG_OPLUS_FEATURE_SCHED_ASSIST=m`、`CONFIG_OPLUS_FEATURE_FRAME_BOOST=m`（核对 `walt_rt.c:118–138`、`cpufreq_walt.c` 等协同路径），解耦或处理 `sched_walt.ko` 与 SA/FBG 间的函数指针注册（避免模块循环依赖）；
  2. 逐项校验 **SM8250 3 簇（`0-3 / 4-6 / 7`）** 与 SM8550 4 簇在 WALT/SA/FBG/EAS 中的簇索引假设；
  3. 同步集成 `oplus_binder_strategy.ko` (81 CRC) 与 `oplus_locking_strategy.ko` (78 CRC)，开启 Binder 与互斥锁的 UX 优先级继承；
  4. 与 `NEXT_STEPS_RUNBOOK.md` Stage 3/8 对齐，确认 `walt` governor + UClamp + Oplus 调度协同运行且 `sched_boost` 无开机残留。
- **验收门禁 `G-P5`**：
  - 整套模块零循环依赖、按 `modules.dep` 顺序冷启一次加载成功；
  - 重负载下（相机录像 + 后台切换 + 滑动）无锁死/softlockup/CFI 异常，冷启动速度、滑动掉帧与多任务保活对比 Phase 0 基线形成可量化提升；
  - 夜间 `s2idle` 深度休眠率与待机功耗不劣化。

#### Phase 6：Oplus 内存优化扩展（`UXMem` / `Kswapd` / `MGLRU Opt` / `ZRAM Opt` / `Dynamic Readahead`）（P1/P2）
- **目标模块**：`oplus_bsp_mglru_opt.ko`、`oplus_bsp_kswapd_opt.ko`、`oplus_bsp_uxmem_opt.ko`、`oplus_bsp_zram_opt.ko`、`oplus_bsp_dynamic_readahead.ko`（以及按需评估 `oplus_bsp_proactive_compact.ko`、`oplus_bsp_kshrink_{lruvecd,slabd}.ko`、`oplus_bsp_abort_mm_opt.ko`、`oplus_bsp_pcppages_opt.ko`）。
- **工程任务**：
  1. 复用 Phase 3/5 同一套 `SA` + `SchedInfo` `Module.symvers` 构建 `uxmem_opt`、`zram_opt`、`dynamic_readahead`；
  2. `oplus_bsp_kswapd_opt.ko` 先以**纯观测模式**上线，验证 `/proc/oplus_mem/{kswapd_debug,kswapd_load_stat}` 消除报错后，再单独开启 `alloc_adjust_ctrl` 做 A/B 对照；
  3. 与 `NEXT_STEPS_RUNBOOK.md` Stage 8.3 配合开启原生 5.15 MGLRU (`/sys/kernel/mm/lru_gen/enabled`) 与 `vm.page-cluster=0`。
- **验收门禁 `G-P6`**：
  - 15 App 轮切后台存活率、`/proc/pressure/memory` (PSI)、`allocstall_*`、LMKD 杀进程频次、大应用冷启耗时形成完整前后对比数据，无 OOM 异常或卡顿回退。

#### Phase 7：Oplus 上层网络与 Wi-Fi 策略模块（P2）
- **目标模块（优先 5 项）**：`oplus_data_module.ko`、`oplus_stats_calc.ko`、`oplus_score.ko`、`oplus_connectivity_sla.ko`、`oplus_connectivity_routerboost.ko`；次优：`oplus_dns_hook.ko`、`oplus_wificapcenter.ko`、`oplus_app_monitor.ko`、`oplus_vnet.ko`、`oplus_qr_scan.ko`。
- **工程任务**：
  1. 逐一反查实机 ColorOS 17 网络框架/Wi-Fi HAL 的 Generic Netlink family 名称与消息协议，剔除已完全迁至 eBPF 的冗余模块；
  2. 单模块逐个验证注册与通信，严防与 `netd` / `oplus_net_bpfloader` 冲突；
  3. 在 Find X3（5G NR_SA SIM + Wi-Fi 共存）执行 SLA 切换、Wi-Fi/蜂窝并发下载、飞行模式切换与 `s2idle` 穿插压测。
- **验收门禁 `G-P7`**：
  - `rmnet_mhi0` 保持 `dropped=0`、`pending=0`，无网络断流、无 kernel skb/netfilter panic，与 SDX55M 基带 r7/r8 和平共存。

#### Phase 8：深度平台适配专项（独立立项，不阻塞前 7 阶段）
- **专项 A — Find X3 完整充电/SuperVOOC/AirVOOC 无线充栈**：对照 4.19 `drivers/power/oplus/` 与 `t3/charging-*` 分支，分层打通 `mp2650`、`rk826`、`da9313`、`oppo,nu1619-charger` 及 `/sys/class/oplus_chg/*`、`/dev/oplus_chg`、`/dev/wls_dev`，同时维持 `s2idle` 不漏电。
- **专项 B — 传感器反馈与显示交互**：`oplus_sensor_feedback`（校验 SM8250 SMEM 128 结构体）+ `oplus_ssc_interact`（对接 `msm_drm` 通知链）+ `dft/{feedback,olc}` + `keventupload`。
- **专项 C — 深度内存与调频评估**：`HybridSwap` (`oplus_bsp_hybridswap_zram.ko` + `oplus_bsp_zsmalloc.ko` 整套替换)、`UAG` governor（重写 `uag_gov_policy` 与 OPP 接口）、`cpufreq_bouncing` / `oplus_omrg`、`process_reclaim` (`__state` 适配)。

---

### 4.3 固化与工程化交付架构（脱离长期 KSU 依赖）

每阶段通过 KSU overlay 零刷机验收后，统一固化到双机 `noksu` `vendor.img`：

```text
/vendor/lib/modules/5.15/
├── modules.dep                    # 严格由 depmod 生成，锁定 SA -> FBG/SchedInfo -> 扩展模块顺序
├── modules.load                   # 按阶段分批合入，确保 rq_stats 早于 msm_irqbalance
├── rq_stats.ko                    # Phase 1
├── horae_shell_temp.ko            # Phase 1
├── oplus_bsp_midas.ko             # Phase 1 (v1_gki)
├── oplus_bsp_mm_osvelte.ko        # Phase 1
├── nxp-nci.ko                     # Phase 1 (Find X3 同步补齐，与 8T 统一)
├── oplus_subsys_sleep_monitor.ko  # Phase 2
├── oplus_freqqos_monitor.ko       # Phase 2
├── oplus_bsp_task_cpustats.ko     # Phase 2
├── oplus_bsp_waker_identify.ko    # Phase 2
├── oplus_procs_load.ko            # Phase 2
├── sched_walt.ko                  # Phase 5 (Oplus 协同重编版)
├── oplus_bsp_sched_assist.ko      # Phase 3 / 5
├── oplus_schedinfo.ko             # Phase 3 / 5
├── oplus_bsp_frame_boost.ko       # Phase 4 / 5
├── ua_cpu_ioctl.ko                # Phase 4 / 5
├── task_overload.ko               # Phase 4 / 5
├── game_opt.ko                    # Phase 4 (13/13 补齐版)
├── oplus_bsp_qos_sched.ko         # Phase 5
├── oplus_bsp_task_sched.ko        # Phase 5
├── oplus_binder_strategy.ko       # Phase 5
├── oplus_locking_strategy.ko      # Phase 5
├── oplus_bsp_mglru_opt.ko         # Phase 6
├── oplus_bsp_kswapd_opt.ko        # Phase 6
├── oplus_bsp_uxmem_opt.ko         # Phase 6
├── oplus_bsp_zram_opt.ko          # Phase 6
├── oplus_bsp_dynamic_readahead.ko # Phase 6
└── oplus_{data_module,stats_calc,score,connectivity_sla,connectivity_routerboost}.ko  # Phase 7
```

**同步固化配套 4 件套**：
1. **自动化构建与 CRC 门禁脚本**：所有 `.ko` 统一通过 `modprobe --dump-modversions` 与 `out-control/vmlinux.symvers` + 内部 `Module.symvers` 自动校验，存在 1 个不匹配即终止打包；
2. **`vendor` init 与权限时序**：加载顺序在 `on post-fs` / `init.{sm8250,fx3}-5.15.rc` 中早于对应 HAL 启动，`chown/chmod` 紧随模块节点创建之后；
3. **SELinux 策略 (`vendor_sepolicy.cil`)**：按 VNDK 30 语法补齐新增 `/proc/oplus_*`、`/dev/midas_dev`、`/dev/osvelte`、`rq-stats` 等 `genfscon` 与 `allow` 规则，保持全程 `Enforcing` 零阻断 `avc`；
4. **ColorOS 打包防漂移校验**：清理 `init.sm8250.post_boot.rc` / `sm8250_post_boot.sh` 的 4.19 冗余写入，将新模块 SHA-256 纳入 `vendor.img` 打包 manifest 强制核验。

---

## 5. 附录：离线隔离试编全量速查表（55 成功 + 13 未通过）

> 来源：`/home/bruce/sm8250-oplus-audit-fJqoOSoN/{matrix.csv,qabi.tsv}`（`VERIFIED` 静态构建与 CRC 对照；仅代表离线构建状态，不代表已上机验证）。

### 5.1 试编通过模块全表（55 种）

| # | 模块名 | 分组建议 | 导入版本项数 | 静态 CRC 对照 | 内部依赖 | 规划归属 |
|---|---|---|---:|---|---|---|
| 1 | `rq_stats.ko` | 优先验证接口 | 18 | OK | - | Phase 1 (P0) |
| 2 | `horae_shell_temp.ko` | 优先验证接口 | 30 | OK | - | Phase 1 (P0) |
| 3 | `oplus_bsp_midas.ko` (`v1_gki`) | 优先验证接口 | 56 | OK | - | Phase 1 (P0) |
| 4 | `oplus_bsp_mm_osvelte.ko` | 优先验证接口 | 113 | OK | - | Phase 1 (P1) |
| 5 | `oplus_subsys_sleep_monitor.ko` | 补 smem 后可编，需改 proc 路径 | 13 | OK | `smem` | Phase 2 (P1) |
| 6 | `oplus_freqqos_monitor.ko` | 试编通过，需确认运行行为 | 50 | OK | - | Phase 2 (P1) |
| 7 | `oplus_bsp_task_cpustats.ko` | 试编通过，需确认运行行为 | 36 | OK | - | Phase 2 (P1) |
| 8 | `oplus_bsp_waker_identify.ko` | 试编通过，需确认运行行为 | 39 | OK | - | Phase 2 (P1) |
| 9 | `oplus_procs_load.ko` | 试编通过，需确认运行行为 | 29 | OK | - | Phase 2 (P1) |
| 10 | `oplus_bsp_sigkill_diagnosis.ko` | 试编通过，需确认运行行为 | 21 | OK | - | Phase 2 (P2) |
| 11 | `oplus_freeze_debug.ko` | 试编通过，需确认运行行为 | 20 | OK | - | Phase 2 (P2) |
| 12 | `oplus_bsp_sched_assist.ko` | 联合构建，需调度接口适配 | 141 | OK | - | Phase 3 / 5 |
| 13 | `oplus_schedinfo.ko` | 联合构建，需修 2176B 栈帧 | 149 | OK | `oplus_bsp_sched_assist` | Phase 3 / 5 |
| 14 | `oplus_bsp_task_load.ko` | 联合构建（可独立链接） | 36 | OK | - | Phase 3 |
| 15 | `oplus_bsp_frame_boost.ko` | 联合构建，需调度接口适配 | 89 | OK | `oplus_bsp_sched_assist` | Phase 4 / 5 |
| 16 | `ua_cpu_ioctl.ko` | 联合构建，提供 FBG `sys_ctrl` | 73 | OK | `oplus_bsp_frame_boost` | Phase 4 / 5 |
| 17 | `task_overload.ko` | 联合构建，需调度接口适配 | 40 | OK | `oplus_bsp_frame_boost` | Phase 4 / 5 |
| 18 | `game_opt.ko` | 覆盖 8/13，需从 4.19 补 ABI | 86 | OK | - | Phase 4 |
| 19 | `oplus_bsp_qos_sched.ko` | 联合构建，需调度接口适配 | 50 | OK | `oplus_bsp_sched_assist` | Phase 5 |
| 20 | `oplus_bsp_task_sched.ko` | 联合构建，需调度接口适配 | 75 | OK | `oplus_bsp_frame_boost` | Phase 5 |
| 21 | `oplus_binder_strategy.ko` | 联合构建，需调度接口适配 | 81 | OK | `oplus_bsp_sched_assist` | Phase 5 |
| 22 | `oplus_locking_strategy.ko` | 联合构建，需调度接口适配 | 78 | OK | `oplus_bsp_sched_assist` | Phase 5 |
| 23 | `oplus_bsp_kswapd_opt.ko` | 节点可编，分离统计与分配策略 | 39 | OK | - | Phase 6 |
| 24 | `oplus_bsp_uxmem_opt.ko` | 联合构建，依赖 SA | 61 | OK | `oplus_bsp_sched_assist` | Phase 6 |
| 25 | `oplus_bsp_zram_opt.ko` | 联合构建，依赖 SA | 28 | OK | `oplus_bsp_sched_assist` | Phase 6 |
| 26 | `oplus_bsp_dynamic_readahead.ko` | 联合构建，依赖 SA + SchedInfo | 16 | OK | `oplus_bsp_sched_assist`, `oplus_schedinfo` | Phase 6 |
| 27 | `oplus_bsp_proactive_compact.ko` | 试编通过，需确认消费者与行为 | 21 | OK | - | Phase 6 (可选) |
| 28 | `oplus_bsp_kshrink_lruvecd.ko` | 试编通过，需确认消费者与行为 | 43 | OK | - | Phase 6 (可选) |
| 29 | `oplus_bsp_kshrink_slabd.ko` | 试编通过，需确认消费者与行为 | 36 | OK | - | Phase 6 (可选) |
| 30 | `oplus_bsp_abort_mm_opt.ko` | 试编通过，需确认消费者与行为 | 7 | OK | - | Phase 6 (可选) |
| 31 | `oplus_bsp_pcppages_opt.ko` | 试编通过，需确认消费者与行为 | 6 | OK | - | Phase 6 (可选) |
| 32 | `oplus_bsp_dump_tasks_mm.ko` | 试编通过，需确认消费者与行为 | 26 | OK | - | 按需调试 |
| 33 | `oplus_bsp_file_read_record.ko` | 试编通过，需确认消费者与行为 | 39 | OK | - | 按需评估 |
| 34 | `oplus_bsp_memleak_detect.ko` | 试编通过，需确认消费者与行为 | 72 | OK | - | 仅调试按需 |
| 35 | `oplus_bsp_atd.ko` | 试编通过，需确认消费者与行为 | 45 | OK | - | 按需评估 |
| 36 | `oplus_stability_helper.ko` | 试编通过，需确认消费者与行为 | 12 | OK | - | 按需评估 |
| 37 | `oplus_data_module.ko` | 网络优先 1，需校验 Netlink | 78 | OK | - | Phase 7 |
| 38 | `oplus_stats_calc.ko` | 网络优先 2，需校验 Netlink | 28 | OK | - | Phase 7 |
| 39 | `oplus_score.ko` | 网络优先 3，需校验 Netlink | 27 | OK | - | Phase 7 |
| 40 | `oplus_connectivity_sla.ko` | 网络优先 4，需校验 Netlink | 26 | OK | - | Phase 7 |
| 41 | `oplus_connectivity_routerboost.ko` | 网络优先 5，需校验 Netlink | 18 | OK | - | Phase 7 |
| 42 | `oplus_dns_hook.ko` | 试编通过，需确认 Netlink | 39 | OK | - | Phase 7 |
| 43 | `oplus_wificapcenter.ko` | 试编通过，需确认 Netlink | 20 | OK | - | Phase 7 |
| 44 | `oplus_app_monitor.ko` | 试编通过，需确认 Netlink | 35 | OK | - | Phase 7 |
| 45 | `oplus_vnet.ko` | 试编通过，需确认 Netlink | 36 | OK | - | Phase 7 |
| 46 | `oplus_qr_scan.ko` | 试编通过，需确认 Netlink | 17 | OK | - | Phase 7 |
| 47 | `oplus_game_first.ko` | 试编通过（UDP hook 默认关闭） | 19 | OK | - | Phase 7 |
| 48 | `oplus_bsp_eas_opt.ko` | 仅 4 项（缺 `FAKE_CAP`/`IOWAIT` 宏） | 4 | OK | - | 补宏后入 Phase 5/8 |
| 49 | `oplus_networks_tuning.ko` | 仅 2 项（功能宏裁剪，暂缓） | 2 | OK | - | 暂缓 |
| 50 | `netlink_esreport.ko` | 仅 3 项（功能宏裁剪，暂缓） | 3 | OK | - | 暂缓 |
| 51 | `cpufreq_bouncing.ko` | 补私有头后可编，需平台适配 | 38 | OK | - | Phase 8 |
| 52 | `cpufreq_effiency.ko` | 补私有头后可编，需平台适配 | 16 | OK | - | Phase 8 |
| 53 | `oplus_omrg.ko` | 补私有头后可编，需平台适配 | 71 | OK | - | Phase 8 |
| 54 | `oplus_bsp_zsmalloc.ko` | 替代现有内存栈，暂缓 | 61 | OK | - | Phase 8 (专项) |
| 55 | `oplus_bsp_hybridswap_zram.ko` | 替代现有内存栈，暂缓 | 93 | 缺 `zsmalloc` 10 项 `zs_*` | `zsmalloc` | Phase 8 (专项) |

### 5.2 本轮试编未通过路径全表（13 条）

| # | 试编路径 | 首个报错 | 处置策略 |
|---|---|---|---|
| 1 | `src/cpu/uad` (`UAG`) | `no member named 'len' in 'struct uag_gov_policy'` / `get_opp_capacity` | Phase 8 重构适配，前期用原生 `walt` |
| 2 | `src/cpu/power_diag` | `modpost: "cmdq_dump_usage"` | MTK 依赖，暂缓 |
| 3 | `src/power/power_diag` | `modpost: "cmdq_dump_usage"` | 同上重复路径，暂缓 |
| 4 | `src/cpu/cpufreq_health` | `use of undeclared identifier 'freq'` | 修正 QCOM 条件编译分支后再评 |
| 5 | `src/power/cpufreq_health` | `'linux/cpufreq_health.h' file not found` | 同上重复路径 |
| 6 | `src/power/cpufreq_effiency` | `'linux/cpufreq_effiency.h' file not found` | 与 `src/cpu/cpufreq_effiency` 重复（后者已通过） |
| 7 | `src/cpu/midas/v1` | `'linux/oplus_midas.h' file not found` | 废弃，使用 `v1_gki` |
| 8 | `src/cpu/midas/v2` | `'trace/hooks/midas_dev.h' file not found` | 废弃，使用 `v1_gki` |
| 9 | `src/mm/gloom` | `register_trace_android_vh_get_from_fragment_pool` 缺失 | 暂缓 |
| 10 | `src/mm/process_reclaim` | `no member named 'state' in 'struct task_struct'` | 改 `__state` 后再评估 |
| 11 | `src/mm/ezreclaimd` | `modpost: "ezr_min_avail_buffers_value"` | 暂缓 |
| 12 | `src/mm/exit_mm_optimize` | `modpost: "get_next_memcg_break"` | 暂缓 |
| 13 | `src/wifi/oplus_wifi_wsa` | `modpost: "get_project"` | 补 `oplus_project` 符号表后可重测，先确认硬件需求 |
