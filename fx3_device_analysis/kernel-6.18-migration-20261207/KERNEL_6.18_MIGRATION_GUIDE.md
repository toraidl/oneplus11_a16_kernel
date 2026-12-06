# OPPO Find X3 (SM8250 / Kona) 内核迁移至 Linux 6.18 可行性评估与分阶段迁移指南

- **评估日期：** 2026-12-07
- **目标设备：** OPPO Find X3（`PEDM00` / `OP4E5D`，项目 `20061`，SoC SM8250 / Qualcomm `kona` v2.1）
- **当前基线：** Qualcomm downstream `msm-kernel` Linux `5.15.197`（`8b939bbf6`，`AU_LINUX_KERNEL.PLATFORM.2.0.R1.00.00.00.004.146`）+ Android 17 / ColorOS 原厂用户空间（未重编 framework/vendor）
- **研究约束：** 纯离线代码盘点 + 公开官方资料联网核查；未接触设备、未编译内核；严格区分**已核实事实（附链接）**与**工程推断/未找到公开证据**。

---

## 1. 执行摘要

1. **Linux 6.18 已于 2025-11-30 发布并确立为 LTS，预计维护至 2028-12**（[kernel.org Releases](https://www.kernel.org/category/releases.html)，核查时最新 `6.18.67`）；Google 已发布对应分支 **`android17-6.18`**（KMI 代次 `5`，[android17-6.18 constants.scl](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r21/bazel/constants.scl)）。
2. **Qualcomm 公开 downstream BSP 对 SM8250 (`kona`) 的支持止于 Linux 5.15**（`KERNEL.PLATFORM.2.0/2.1`），在 6.1/6.6/6.12/6.18 均**未找到公开的 `kona` 6.18 BSP 或完整 techpack 证据**。
3. **本机保留原厂 ColorOS / Android 17（未重编 vendor）时，直接迁移至 `android17-6.18`（路线 A）判定为 NO-GO**：需跨 4 个 LTS 代际强行前移 208 个 5.15 模块及闭源强耦合 techpack（`msm_kgsl`、`msm_drm`、`qca_cld3_wlan`、`audio-kernel`、`SDX55M`），且 96 MiB `boot` 分区（无 `vendor_boot`/`system_dlkm`）剩余仅 708 KiB，几乎必然触顶溢出，成本高达 **32–60 人周**。
4. **纯 Mainline 6.18 + 非 Android 用户空间（路线 B，postmarketOS/Armbian）判定为 GO（仅限 Linux 实验机场景）**：SM8250 主线支持成熟，本工作区 `armbian-oneplus-kebab` 已在 6.18.43 实机跑通 USB/WiFi/fbcon/Adreno 650，但将**永久失去原厂 Android/ColorOS、指纹、SuperVOOC、多摄算法与完整 5G VoLTE/IMS**。
5. **留在 Linux 5.15 + 选择性回移安全修复（路线 C）判定为 RECOMMENDED（唯一合理的日常 Android 路线）**：虽 5.15 上游已于 `5.15.227` EOL，但 AOSP `android13-5.15` / `android14-5.15` 仍按季度维持安全更新至 2027 年底（[GKI Release Process](https://source.android.com/docs/core/architecture/kernel/gki-releases)），应优先收尾当前 5.15 剩余 6 项并推广至 OnePlus 8 系列。

### 三条路线总览裁决表

| 路线 | 技术定位 | 可行性裁决 | 可保住核心能力 | 必然/高概率丢失能力 | 预计工作量 | 核心硬阻塞 |
|---|---|---|---|---|---|---|
| **路线 A** | ACK/GKI `android17-6.18` + 改写现有 vendor 模块（保留原厂 ColorOS） | **NO-GO（工程不推荐）** | 高投入后仅可能保住 SoC 基础、ZRAM/TSENS、部分非闭源外设 | 相机、5G SDX55M、WALT 调度、SuperVOOC、s2idle 稳定性；`kgsl`/`msm_drm`/`qcacld`/`audio` 维护极脆弱 | **32–60 人周** | 无 `kona` 6.18 BSP；原厂闭源 HAL 绑定 4.19/5.15 ABI；96 MiB `boot` 空间无 `system_dlkm`/`vendor_boot`；kCFI+Kleaf+4 代 LTS API 断层 |
| **路线 B** | 纯 Mainline 6.18 + 上游驱动 + postmarketOS / Armbian | **GO（仅限非 Android Linux 场景）** | CPUFreq/UFS/USB/PCIe、QCA6390 WiFi (`ath11k`) + BT (`hci_qca`)、开源 GPU (`msm`+Mesa)、基础音频/充电 | **原厂 ColorOS/Android**、Goodix 光学指纹、65W SuperVOOC/30W AirVOOC、原厂多摄、SLPI 传感器融合、5G VoLTE/IMS | **4–8 人周（最小）/ 12–20 人周（可用桌面）** | Find X3 `S6E3HC3` 1440×3216 DSC CMD 面板主线化；非 Android 生态取舍 |
| **路线 C** | 留在 Linux 5.15.197 + 选择性 Backport 6.18 安全/子系统修复 | **RECOMMENDED（强烈推荐）** | **100% 保住已实机验证全部子系统** + 顺利收尾 5G/快充/休眠/指纹 HAL | 无原生 EEVDF / `sched_ext` / Rust Binder / kCFI / 16KB 页 | **1–3 人周（收尾）+ 0.5–1 人日/季度** | 上游 5.15 EOL（可由 `android14-5.15` 季度安全更新缓解至 2027-12） |

---

## 2. 当前设备与 5.15 基线盘点

### 2.1 硬件、分区与镜像约束（已核实本地事实）

基于本仓库已归档证据（[REPORT.md](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/REPORT.md)、[DTS_STRATEGY.md](/home/bruce/kernel_build/fx3_device_analysis/DTS_STRATEGY.md)、[DTBO_REQUIRED_LABEL_MAP.tsv](/home/bruce/kernel_build/fx3_device_analysis/DTBO_REQUIRED_LABEL_MAP.tsv)、[validation.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot19/validation.json) 及 [SM8250_UNIFIED_PORTING_ARCHITECTURE.md](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/SM8250_UNIFIED_PORTING_ARCHITECTURE.md)），当前设备的关键硬约束如下：

| 维度 | 现状实测值 | 对迁移至 Linux 6.18 的直接影响 |
|---|---|---|
| **设备与 SoC** | OPPO Find X3 (`PEDM00` / `OP4E5D` / `20061`)，SM8250-AC (`kona` v2.1，`qcom,msm-id=<0x164 0x20001>`) | 上游 `sm8250.dtsi` 覆盖 SoC 主体，但缺乏 OPLUS 板级外设（2S 快充、Goodix 光学指纹、S6E3HC3 面板） |
| **用户空间** | Android 17 / ColorOS 原厂 `system` + `vendor`（未重编 framework） | **最强约束**：所有 HAL（HWC、Gralloc、Adreno EGL/Vulkan、Audio、Camera、Sensor `sscrpcd`、FP HIDL、RIL）均为 4.19 时代遗留或原厂闭源二进制，绑定特定 ioctl/sysfs/char-dev ABI |
| **内核源码基线** | `msm-kernel` 5.15.197 (`8b939bbf6`, `AU_LINUX_KERNEL.PLATFORM.2.0.R1.00.00.00.004.146`)，Clang ThinLTO + 严格 CFI + `modversions` | 5.15 时代为旧 Clang CFI（依赖 LTO + `__cfi_check`）；6.18 全面切换为 kCFI（`__kcfi_typeid_*`）及 `gendwarfksyms`，所有 208 个 `.ko` 必须全部源码重编 |
| **启动分区与容量** | Android Boot **Header v2**，非 A/B（A-only）；**无 `vendor_boot`、无 `system_dlkm`**；`boot` 上限 `100,663,296` B（96 MiB），当前 `boot-19` 已占 **`99,954,688` B**（仅剩 **`708,608` B**） | **硬瓶颈**：6.18 GKI 内核本体（含 Rust/EEVDF/新网络栈）+ `system_dlkm` 概念在本机无独立分区可放，若全部塞入 `boot` ramdisk 将直接超容，除非改写 `/vendor/lib/modules` 或迁移到二阶段加载 |
| **设备树与 DTBO** | `boot` 含 3 个拼接 FDT（`dtb.0` 为 kona v2.1）；`dtbo.img` 含 1 个 644 KiB overlay（80 fragments，79 个依赖 `__fixups__`，共 **187 个下游 label**） | 实测上游 `sm8250.dtsi` 几乎无法匹配 187 个 downstream label（见 [DTS_STRATEGY.md](/home/bruce/kernel_build/fx3_device_analysis/DTS_STRATEGY.md)）；6.18 必须二选一：放弃 stock DTBO 或自行重做完整 DTBO |
| **硬件调试条件** | 零售机，**无外接 UART 串口**；依赖 `oplus_kmsg_wb`（写入 `oplusreserve5` 8×2 MiB 环槽）、`ramoops`（普通重启不保证保留 DRAM）、PMIC PON、initramfs 落盘标记 | 6.18 早期启动盲调成本极高；在 UFS 未通前 `oplus_kmsg_wb` 不可用，且 `oplus_kmsg_wb` 本身因块设备 API 变更（`blkdev_get_by_path` → `bdev_file_open_by_path`）必须重写 |

### 2.2 已实机验证的 5.15 子系统与历史踩坑经验映射

在 5.15 bring-up 过程中踩过的典型坑点，在 Linux 6.18 上的演化状态如下：

| 5.15 已踩坑点（本地经验） | 6.18 上的演化状态（已核实/推断） | 对迁移的启示 |
|---|---|---|
| `vermagic` / `Module.symvers` 必须精确匹配，否则模块拒载 | **依然存在且更严格**：6.18 ACK 引入 `gendwarfksyms`（6.14+）+ STG ABI 检查，且 `MODULE_IMPORT_NS` 语法强制改为字符串字面量（6.13+） | 必须保持唯一 `vmlinux` + 同一 DDK/Kleaf 工具链构建全量模块 |
| 严格 Clang CFI（`__cfi_check`）导致模块 CRC/签名失配 | **形态彻底改变**：Linux 6.1 起用 **kCFI** 取代旧 LTO-based Clang CFI，不再依赖 `__cfi_check` 跳表，但要求 Clang ≥ 16 且汇编间接调用带 `SYM_TYPED_FUNC_START` | 5.15 现有的 `__nocfi`/`__cficanonical` 补丁全部失效或报错；kCFI 解除对 LTO 的硬绑定，调试单模块反而比旧 CFI 稍友好 |
| `fw_devlink` 导致 GENI I²C（`984000`/`988000`/`994000`）因 `gpi-dma` 延迟 probe | **依然存在（默认 `fw_devlink=on` 更严格）**：6.x 的 `fw_devlink` 已完整追踪 `dmas`/`iommus`/`interconnects`/`power-domains` 依赖链 | DT 中缺失或写错 supplier 引用会继续静默阻塞外设 probe，必须在早期开启 `fw_devlink.strict=0` 排查 |
| ramdisk `modules.load` 顺序敏感（`oplus_sensor` 必须早于 SLPI 启动） | **依然存在**：内核异步模块加载与 remoteproc 启动时序本质未变 | 若走路线 A，仍需严格固化早期模块加载队列 |
| downstream `glink-edge` 通道命名与 `qrtr` / `fastrpc` 绑定 | **路线 A 仍需维护；路线 B 已由上游 `sm8250.dtsi` 标准化** | 上游 `qcom_glink_smem` + `qrtr` + `fastrpc` 使用标准 DT 命名，与下游 `qcom,msm-fastrpc-rpmsg` 绑定不兼容 |
| WALT 调度器为 Qualcomm downstream 私有；ColorOS 仍写 4.19 `/dev/stune` | **鸿沟扩大**：6.18 上游彻底移除 CFS 启发式并完成 EEVDF + `sched_ext`，4.19 `schedtune` 早被 `uclamp` 取代 | 6.18 上无法直接复用 5.15 WALT 模块；若要自定义调度只能转向 `sched_ext` BPF 调度器或依赖 EEVDF+EAS+vendor hooks |
| `kgsl`（Adreno 闭源用户态依赖）与上游 `msm` DRM 对立 | **根本性对立依然存在**：原厂 ColorOS 的 `libEGL_adreno.so`/`vulkan.adreno.so` 仅认 `/dev/kgsl-3d0`，不认上游 `/dev/dri/renderD128` | **路线 A 的最大死穴**；路线 B 则可直接使用上游 `msm` DRM + Mesa Freedreno/Turnip |
| SoC 私有电源域/CPR/EPSS 依赖 downstream 非标准 binding | **路线 B 已由上游 `qcom-cpufreq-hw` + `rpmhpd` 覆盖；路线 A 冲突剧烈** | 上游 6.18 对 SM8250 的 EPSS/RPMh/ICC 支持已非常完善，无需 downstream 私有 binding |

---

## 3. Linux 6.18、Android ACK/GKI 与 Qualcomm BSP 事实核查

> 本节所有版本号、发布日期、分支名与提交哈希均于 **2026-12-07** 通过官方源实时核查。

### 3.1 Linux 6.18 上游客观状态

- **发布日期：** **2025-11-30**（Linus Torvalds 正式发布，见 [LWN: Linux 6.18](https://lwn.net/Articles/1048823/)、[KernelNewbies: Linux_6.18](https://kernelnewbies.org/Linux_6.18)）。
- **LTS 状态与 EOL：** **已确立为 LTS（Longterm）内核**（第 26 个 LTS），维护者为 Greg Kroah-Hartman & Sasha Levin；官方预计维护终止日期（Projected EOL）为 **2028 年 12 月（Dec, 2028）**（见 [kernel.org Active kernel releases](https://www.kernel.org/category/releases.html)，页面更新于 2026-12-01）。
- **当前点版本与 5.15 状态对照：** 截至 2026-12-07，[kernel.org finger_banner](https://kernel.org/finger_banner) 显示：
  - `6.18` 最新长期支持版：**`6.18.67`**（2026-12-06 发布，[releases.json](https://www.kernel.org/releases.json)）；
  - `6.12` 最新长期支持版：`6.12.121`（EOL 同为 Dec, 2028）；
  - `6.6` 最新长期支持版：`6.6.164`（EOL Dec, 2027）；
  - `5.15` 最新版本：**`5.15.227 (EOL)`** —— 表明 5.15 在 kernel.org 上游已正式停止维护。
- **6.18 相对 5.15 的六大核心架构演进：**
  1. **调度子系统（EEVDF + `sched_ext`）：** Linux 6.6 引入 EEVDF（Earliest Eligible Virtual Deadline First）取代 CFS（[KernelNewbies 6.6](https://kernelnewbies.org/Linux_6.6)），Linux 6.12 完成 EEVDF 全面切换并合入基于 BPF 的可扩展调度类 **`sched_ext`**（[KernelNewbies 6.12](https://kernelnewbies.org/Linux_6.12)、[Linux 6.12 EEVDF Docs](https://docs.kernel.org/6.12/scheduler/sched-eevdf.html)）。
  2. **前向控制流完整性（Clang CFI → kCFI）：** Linux 6.1 通过 `kcfi-v6.1-rc1`（merge commit [`865dad2022c5`](https://github.com/torvalds/linux/commit/865dad2022c52ac6c5c9a87c5cec78a69f633fb6)）用 `-fsanitize=kcfi` 取代旧的 LTO-based Clang CFI，移除 `__cficanonical`/`function_nocfi`/`CONFIG_CFI_CLANG_SHADOW`，改用 `__kcfi_typeid_*` 类型哈希校验（[LWN: KCFI support](https://lwn.net/Articles/907639/)、[AOSP KCFI Docs](https://source.android.com/docs/security/test/kcfi)）。
  3. **Rust-for-Linux 与 Rust Binder：** Linux 6.1 合入 Rust 基础设施；6.14 合入 `gendwarfksyms`（[Linux 6.14 gendwarfksyms Docs](https://docs.kernel.org/6.14/kbuild/gendwarfksyms.html)）解决 Rust 模块的 `CONFIG_MODVERSIONS` CRC 计算；**Linux 6.18 正式合入 Google 的 Rust Binder 驱动**（C 实现短期内并行保留以验证行为等价，见 [LWN: The end of the 6.18 merge window](https://lwn.net/Articles/1041004/)）。
  4. **内存管理重构：** Maple Tree 取代 VMA 红黑树（6.1）、per-VMA 锁（6.4）、`vm_flags_set()`/`vm_flags_clear()` 禁止直接写 `vma->vm_flags`（6.3）、`get_user_pages` 移除 `vmas` 参数（6.5，[LWN](https://lwn.net/Articles/929424/)）、动态 `shrinker_alloc()`（6.7）、**彻底移除 SLAB 分配器** 仅保留 SLUB（6.8，[KernelNewbies 6.8](https://kernelnewbies.org/Linux_6.8)）、`struct folio` 普及以及 6.18 新增的 **Slab Sheaves** 高速缓存层（[LWN 6.18 Release](https://lwn.net/Articles/1048703/)）。
  5. **块层与存储子系统：** UFS 驱动目录由 `drivers/scsi/ufs/` 整体迁移至 `drivers/ufs/`（5.19）并拆分 `ufshcd.h`；块设备打开接口经历 `blkdev_get_by_path()` → `bdev_open_by_path()`(6.8) → **`bdev_file_open_by_path()` 返回 `struct file *`**（6.9，merge commit [`910202f00a43`](https://github.com/torvalds/linux/commit/910202f00a435c56cf000bc6d45ecaabac4dd598)）；`blk_mq_alloc_disk()` 引入原子化 `struct queue_limits`（6.9/6.10，[LWN](https://lwn.net/Articles/966542/)）。
  6. **重要移除项（直接影响 Android/下游驱动）：** `CONFIG_ION`（5.11 移除，[linux-driver-devel](https://www.spinics.net/lists/linux-driver-devel/msg139178.html)）、`CONFIG_ASHMEM`（5.18 移除，commit [`721412ed3d81`](https://github.com/torvalds/linux/commit/721412ed3d819e767cac2b06646bf03aa158aaec)）、`set_fs()` 彻底清除（5.18，[LWN](https://lwn.net/Articles/888736/)）、`strlcpy()` 彻底移除（6.8，commit [`d26270061ae6`](https://github.com/torvalds/linux/commit/57f22c8dab6b266ae36b89b073a4a33dea71e762)）、`EXTRA_CFLAGS` kbuild 变量移除（6.15，commit [`e966ad0edd00`](https://github.com/torvalds/linux/commit/e966ad0edd0056c7491b8f23992c11734ab61ddf)）、`del_timer*`/`from_timer` 移除（6.15/6.16，commit [`41cb08555c41`](https://github.com/torvalds/linux/commit/41cb08555c4164996d67c78b3bf1c658075b75f1)）。

### 3.2 Android ACK / GKI 6.18 核查结果

- **官方分支存在性：** **已核实存在** —— AOSP `kernel/common` 已维护 **`android17-6.18`** 主线及季度发布分支/标签：
  - 开发与 LTS 分支：[android17-6.18](https://android.googlesource.com/kernel/common/+log/refs/heads/android17-6.18)、`android17-6.18-lts`（如 [`android17-6.18.32_r00`](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18.32_r00)）；
  - 季度发布标签：[`android17-6.18-2026-06_r19`](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r19)、[`android17-6.18-2026-09_r12`](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-09_r12) 等，完整发布清单见 [android17-6.18 release builds](https://source.android.com/docs/core/architecture/kernel/gki-android17-6_18-release-builds)。
  - **页面大小与发布节奏：** `a17-6.18*` 原生支持 **16 KB 页大小**，KMI 冻结后按季度发布（3/6/9/12 月），见 [GKI Release Process](https://source.android.com/docs/core/architecture/kernel/gki-releases)。同一份官方排期表还证实：`android13-5.15` 与 `android14-5.15` 截至 2027-12 仍保持季度安全更新（为路线 C 提供关键支撑）。
- **KMI 代次与锁定工具链：** 从 [`android17-6.18-2026-06_r21/bazel/constants.scl`](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r21/bazel/constants.scl) 核实：
  - `BRANCH="android17-6.18"`
  - `KMI_GENERATION=5`
  - `CLANG_VERSION="r584948c"`（Clang 22.0.1）
  - `RUSTC_VERSION="1.91.1.p3"`
  - `AARCH64_NDK_TRIPLE="aarch64-linux-android31"`
- **KMI 冻结规则、符号表与 vendor 模块硬约束：**
  1. **跨代零兼容性：** AOSP 文档明确指出，KMI 仅在同一 `ANDROID_RELEASE-KERNEL_VERSION` 分支内冻结稳定，跨分支（如 `android13-5.15` → `android17-6.18`）**不提供任何 ABI 兼容性**（[Maintain a stable KMI](https://source.android.com/docs/core/architecture/kernel/stable-kmi)）。
  2. **符号表目录与 STG 工具：** Android 16+ 统一迁至 `gki/{ARCH}/symbols/*`（含 `oplus`、`xiaomi`、`db845c` 等伙伴列表）和 `gki/aarch64/abi.stg`，由 **STG** 取代 `libabigail` 执行 `tools/bazel run //common:kernel_aarch64_abi_dist` 校验（[ABI Monitoring](https://source.android.com/docs/core/architecture/kernel/abi-monitor)、[Howto ABI Monitor](https://source.android.com/docs/core/architecture/kernel/howto-abi-monitor)）。vendor 模块若引用不在 allowlist 的内核符号将被内核加载器直接拒绝。
  3. **KABI 预留宏：** `include/linux/android_kabi.h`（[android17-6.18 源码](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r78/include/linux/android_kabi.h)）提供 `ANDROID_KABI_RESERVE` / `ANDROID_KABI_USE` / `ANDROID_KABI_BACKPORT_OK`，并在 6.14+ 配合 `gendwarfksyms` 保持 DWARF 符号 CRC 稳定。
  4. **`MODULE_IMPORT_NS` 强制字符串字面量：** 6.13+ 内核中未加引号的 `MODULE_IMPORT_NS(VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver)` 无法通过编译，必须改为 `MODULE_IMPORT_NS("...")`（commit [`cdd30ebb1b9f`](https://github.com/torvalds/linux/commit/cdd30ebb1b9f36159d66f088b61aee264e649d7a)）。
  5. **模块签名与 `system_dlkm` 分区：** GKI 内核开启 `CONFIG_MODULE_SIG_ALL=y` 仅用于签名 Google 随内核同编的 GKI 模块（放在 `system_dlkm` 分区，清单在 `android17-6.18` 起迁至 `common/bazel/modules_private.bzl`，见 [Configure GKI modules](https://source.android.com/docs/core/architecture/kernel/convert-or-add)）；**vendor 模块不支持单独签名**，必须设置 `# CONFIG_MODULE_SIG_ALL is not set` 并依托 `dm-verity` 分区校验（[Loadable kernel modules](https://source.android.com/docs/core/architecture/kernel/loadable-kernel-modules)）。
  6. **DDK / Kleaf 构建体系：** 5.15 的 `build/build.sh` 已被 **Kleaf（Bazel）** 与 **DDK（`ddk_module()` / `ddk_headers()`）** 全面取代（[Kleaf Docs](https://android.googlesource.com/kernel/build/+/refs/heads/main-kernel/kleaf/docs/kleaf.md)、[ddk_module.bzl](https://android.googlesource.com/kernel/build/+/main/kleaf/impl/ddk/ddk_module.bzl)）。Android 16+ 的 `ddk_module()` 已隐式依赖 `//common:all_headers_aarch64`（[DDK Common Headers](https://android.googlesource.com/kernel/build/+/refs/heads/main/kleaf/docs/ddk/common_headers.md)）。
  7. **Android 17 调度与 Rust Binder：** `android17-6.18` 在 EEVDF+EAS 上保留 `trace_android_rvh_select_task_rq_fair` 等 vendor hooks，且包含 `sched_ext`（需 `CONFIG_SCHED_CLASS_EXT`）和 `drivers/android/binder/*.rs` Rust Binder（[android17-6.18-2026-06_r17](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r17)）。

### 3.3 Qualcomm 侧 BSP 核查结果

在 CodeLinaro（`git.codelinaro.org/clo/la/kernel/*`）公开仓库检索结果如下：

| Qualcomm `KERNEL.PLATFORM` 代际 | 对应内核分支 | 公开 `kona` (SM8250) 支持证据 | 可核查来源 |
|---|---|---|---|
| **SM8250 手机原厂 BSP** | `msm-4.19` | 消费级手机出厂基线（Find X3 原厂 `4.19.325`） | 本地实机提取证据 |
| **`KERNEL.PLATFORM.2.0 / 2.1`** | `msm-5.15` (`kernel.lnx.5.15.*`) | **有公开证据（主要为 IoT/residual target）**：含 `build.config.msm.kona`、`kona_GKI.config`、`modules.list.msm.kona` | [CLO kernel-platform-2-0-os/msm-5.15](https://git.codelinaro.org/clo/kernel-platform-2-0-os/kernel/msm-5.15/-/blob/KERNEL.PLATFORM.2.0.r11-02200-kernel.0/build.config.msm.kona)、[CLO la/kernel/msm-5.15](https://git.codelinaro.org/clo/la/kernel/msm-5.15/-/blob/kernel.lnx.5.15.r26-rel/build.config.msm.kona) |
| **`KERNEL.PLATFORM.3.0 / 3.2 / 3.3`** | `kernel.lnx.6.1.*` | **未找到公开 `kona` target 证据**（服务 SM8650 等后续平台） | [CLO la/kernel/qcom tags](https://git.codelinaro.org/clo/la/kernel/qcom/-/tags?page=20) |
| **`KERNEL.PLATFORM.4.0 / 4.1`** | `kernel.lnx.6.6.*` | **未找到公开 `kona` target 证据**（服务 SM8750/`sun`/`kera` 等平台） | [CLO la/kernel/qcom tags](https://git.codelinaro.org/clo/la/kernel/qcom/-/tags?page=4) |
| **`KERNEL.PLATFORM.5.0`** | `android16-6.12` 基线 | **未找到公开 `kona` target 证据**（见 `KERNEL.PLATFORM.5.0.r1-16400-kernel.0` 等 tag） | [CLO la/kernel/common tags](https://git.codelinaro.org/clo/la/kernel/common/-/tags) |
| **`KERNEL.PLATFORM.6.0` / `6.18` BSP** | `android17-6.18` | **未找到公开的 Qualcomm 6.18 downstream SoC BSP 或完整 techpack 发布证据**（CLO 仅见 `aosp-common/android17-6.18` 镜像分支与上游 `v6.18.x` tag） | [CLO la/kernel/msm branches](https://git.codelinaro.org/clo/la/kernel/msm/-/branches) |

**关键结论：**
1. **SM8250/kona 的 Qualcomm 公开 downstream BSP 生命周期止于 Linux 5.15**（且 5.15 本身已是 IoT 残余支持，需要本团队大量回补手机外设才在 Find X3 上跑通）。
2. **新平台 6.18 BSP 获取门槛：** Qualcomm 面向 2026–2027 旗舰芯片的 6.18 BSP 属于商业授权资产，通过 Qualcomm ChipCode / CreatePoint 在 NDA 协议下向签约 OEM/ODM 定向分发，即使未来在 CodeLinaro 公开部分 GPL 内核仓（`graphics-kernel`、`display-drivers`、`audio-kernel-ar`、`dsp-kernel` 等），也**绝不会重新为 2020 年的 SM8250/Adreno 650/SDX55M 维护目标配置与闭源用户态匹配**。
3. **社区先行案例参考（非官方，需审慎区分）：** 社区项目 [`suvojeet-sengupta/redwood-6.18-kernel`](https://github.com/suvojeet-sengupta/redwood-6.18-kernel) 与 [`redwood-6.18-modules`](https://github.com/suvojeet-sengupta/redwood-6.18-modules) 已在 Snapdragon 778G（SM7325 / `yupik` / `lahaina` 家族）上通过将 6.12 CLO techpack（311 个模块：238 in-tree + 73 out-of-tree，含 `msm_kgsl`、`msm_drm`、`audio-kernel`、`camera`、`qcacld-3.0`、`dataipa`、`securemsm`）手动前移至 `android17-6.18.66`，跑通了 PixelOS 17 / AOSPA。**但该案例不可直接外推到 Find X3 路线 A**：① SM7325 有可借鉴的 6.12 CLO `lahaina` 继承链，而 SM8250 的公开 CLO 链止于 5.15；② `redwood` 运行的是**全开源重编的第三方 AOSP ROM**（可自由修改 HAL、vendor、SEPolicy 与分区），而 Find X3 运行的是**未重编的原厂 ColorOS Android 17**；③ Find X3 还背负 2S SuperVOOC、外挂 SDX55M 5G 模组、OPLUS 私有光学指纹与 96 MiB 无 `vendor_boot` 分区限制。

---

## 4. 三条技术路线的可行性裁决

### 4.1 路线 A：Google ACK/GKI `android17-6.18` + 改造现有 vendor 驱动为 6.18 模块

- **明确裁决：NO-GO（工程上不可行 / 性价比极差，严禁作为日常机升级主线）。**
- **硬阻塞清单：**
  1. **无官方 6.18 `kona` BSP 与 techpack 源码：** 需一次性将 5.15 的 Qualcomm downstream 平台补丁 + 全部核心 techpack（`msm_kgsl`、`msm_drm`、`q6/apr/bolero/machine_dlkm`、`cnss2/qca_cld3_wlan`、`qcom_esoc/mhi`、`camera`）跨越 **5.15 → 6.1 → 6.6 → 6.12 → 6.18** 四个 LTS 代际强行前移，仅代码适配规模就在数十万行量级。
  2. **闭源用户态 ABI 死锁（原厂 ColorOS 未重编）：**
     - **GPU (`kgsl`)：** 原厂 Adreno 用户态库（`libEGL_adreno.so`、`libGLESv2_adreno.so`、`vulkan.adreno.so`）硬依赖 `/dev/kgsl-3d0` ioctl；而上游 6.18 的 `msm` DRM 仅服务 Mesa Freedreno/Turnip（[XDC 2023: Freedreno on Android](https://indico.freedesktop.org/event/4/contributions/198/attachments/128/188/XDC_2023_Lucas_Fryzek_Freedreno_on_Android.pdf)）。若不重编整个 Android vendor 图形栈（SurfaceFlinger/HWC/Gralloc/Mesa），就**被迫把庞大的 5.15 `msm_kgsl` 移植到 6.18**（遭遇 `vm_flags_set`、per-VMA 锁、`shrinker_alloc`、`dma_resv`、`kCFI`、`iommu` 重构等密集破坏）。
     - **Display (`msm_drm` / SDE)：** 原厂 HWC 依赖 downstream `msm_drm` 私有属性（UBWC/multirect/SDE 私有 ioctl）和三星 `S6E3HC3` 面板私有节点，无法直接切上游 DPU1 DRM。
     - **Camera / Fingerprint / Modem：** 原厂 Spectra 相机闭源 HAL、Goodix 光学指纹 HIDL、SDX55M 5G RIL/esoc/MHI 全部绑定 downstream 驱动接口与 4.19/5.15 语义。
  3. **96 MiB `boot.img` 与分区架构冲突：** Find X3 为 Android Boot v2 + A-only，**无 `vendor_boot`、无 `system_dlkm`**。5.15 `boot-19` 已占 `99,954,688` B（余量 708 KiB）。6.18 GKI 内核（含 Rust Binder、更大符号表与 BTF/kCFI 元数据）+ 200+ 模块将直接冲破 96 MiB 上限，被迫改造 `/vendor/lib/modules` 或侵入 `super` 动态分区，破坏"只刷 boot、可一键回退原厂 #155"的安全底线。
  4. **调度器断层：** WALT 调度器在 6.18 EEVDF 内核上无法直接加载，ColorOS 4.19 遗留 `stune` 控制脚本亦完全失效。
- **能力留存预测：**
  - *高投入后有望保住：* SoC 基础（GCC/RPMh/TLMM/SMMU/UFS/USB/I²C/SPI/PCIe）、ZRAM/TSENS、重写后的 `oplus_kmsg_wb`、基础蓝牙（FIFO UART）、在巨量前移 techpack 后勉强点亮的 Display/KGSL/WiFi/Audio/Goodix/MP2650。
  - *极高概率长期残缺或丢失：* **完整多摄相机**、**SDX55M 5G 基带稳定态**、**WALT 调优与 s2idle 低功耗休眠**（当前 5.15 尚在修 `qca_cld3_wlan` s2idle -110 休眠死机）、**RK826 65W SuperVOOC 2.0 满血安全认证**、**后续每季度安全更新的可持续性**。
- **工作量估算：** **32–60 人周**（且存在高度不确定的黑盒调试风险）。
- **不可逆风险：** 若为突破 96 MiB 限制或替换 Gralloc/HAL 而修改 `super`/`vendor`/`dtbo` 分区，将显著提高变砖风险并丧失纯 `boot` 分区回退能力。

### 4.2 路线 B：纯 Mainline Linux 6.18 + 上游驱动 + 非 Android 用户空间

- **明确裁决：GO（仅当明确将设备定位转为 Linux 掌机 / postmarketOS / Armbian 实验终端时可行；不适合作为日常 Android 手机）。**
- **上游与本地可行性证据：**
  - SM8250 主线生态极其成熟：上游内核已合入 `arch/arm64/boot/dts/qcom/sm8250.dtsi`，OnePlus 8 系列通用设备树 `sm8250-oneplus-common.dtsi` 与 `sm8250-oneplus-kebab.dts` 已在邮件列表迭代并广泛用于 postmarketOS / Armbian（[LKML: sm8250-oneplus-common.dtsi](https://lkml.iu.edu/2610.1/18194.html)、[dri-devel: add OnePlus 8T kebab](https://www.spinics.net/lists/dri-devel/msg451143.html)、[postmarketOS linux-postmarketos-qcom-sm8250](https://repology.org/project/linux-postmarketos-qcom-sm8250/versions)）。
  - 本工作区 [`armbian-oneplus-kebab`](/home/bruce/kernel_build/armbian-oneplus-kebab/README.md) 已经证明在同平台 OnePlus 8T 上运行 **Linux 6.18.43** 可直接打通 USB Type-C NCM gadget、QCA6390 WiFi（上游 `ath11k_pci`，免去 `cnss2`/`qca_cld3_wlan` 噩梦）、Adreno 650 上游 `msm` DRM 初始化、Linux fbcon 显示以及 PM8150 PON 重启原因读取。
- **能力留存与必然丢失清单：**
  - **可保住（全部使用上游干净驱动）：** CPUFreq EPSS、UFS 3.x、USB DWC3、PCIe、GENI I²C/SPI/UART、QCA6390 WiFi (`ath11k_pci`) + BT (`hci_qca`)、Adreno 650 开源 GPU 加速（上游 `msm` DRM + Mesa Freedreno/Turnip Vulkan 1.3）、Synaptics `S3908` 触控（可复用上游/社区 RMI4/TCM 驱动）、基础显示（需为三星 `S6E3HC3` 1440×3216 DSC CMD 编写 `drm_panel` 驱动并适配 DPU1 DSC 参数）、基础音频（上游 `q6afe`/`lpass` + `wcd938x` + `tfa9874`）、基础充电（SMB5/限流脚本）。
  - **必然丢失：**
    - 整个 **Android / ColorOS 生态**（微信/支付宝/银行/NFC 公交卡/日常手机软件）；
    - **Goodix `G_OPTICAL_G3S` 屏下光学指纹**（闭源 TEE TA 与图像识别算法，无 Linux 开源栈）；
    - **65W SuperVOOC 2.0 (`RK826`) 与 30W AirVOOC (`SP6001`)**（私有握手协议与安全热控状态机）；
    - **原厂多摄影像系统**（上游 `qcom-camss` 缺乏 ISP 3A/HDR/OIS/防抖闭源算法，成像不可日常用）；
    - **SLPI 专有传感器融合与 OPLUS ALS 校准**（`SMEM_SENSOR 130` 为私有协议）；
    - **SDX55M 5G 完整通话/VoLTE/IMS**（上游 `mhi` + `wwan` + ModemManager 最多支持蜂窝数据，语音/IMS 在主线 Linux 长期不完善）；
    - `oplus_kmsg_wb` 黑匣子（非必需，Linux 下改用 `pstore` + `journald` + USB gadget SSH）。
- **工作量估算：** 最小可启动 Linux + USB SSH + WiFi + fbcon 约 **4–8 人周**；完善 `S6E3HC3` 高刷/DSC + 音频 UCM2 + Mesa Wayland/Phosh 桌面约 **12–20 人周**。
- **不可逆风险：** 若在独立 Linux 分区或双启动方案下操作需格外小心 GPT 与 `userdata`；严格备份原始 GPT 与 stock `boot.img`/`dtbo.img` 即可规避不可逆变砖。

### 4.3 路线 C：留在 Linux 5.15.197 + 选择性 Backport 6.18 安全修复与特性

- **明确裁决：RECOMMENDED（强烈推荐，当前最优投入产出比）。**
- **核心依据：**
  1. **资产复用最大化：** 5.15.197 已经在 Find X3 上实机跑通 10+ 核心子系统（启动时间缩短至 48.10s，CPUFreq、Display/KGSL、WiFi、BT FIFO、双 TFA9874 音频、SLPI/GLINK/QRTR/FastRPC、指纹内核驱动、GENI I²C、ZRAM/TSENS、`oplus_kmsg_wb` 全部 PASS），且已规划好覆盖 **Find X3 / OnePlus 8T / 9R / 8 / 8 Pro** 5 款机型的统一架构（[SM8250_UNIFIED_PORTING_ARCHITECTURE.md](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/SM8250_UNIFIED_PORTING_ARCHITECTURE.md)）。
  2. **安全支持窗口依然充足：** 虽然上游 `linux-5.15.y` 已在 `5.15.227` 结束生命周期，但 Google 官方 **`android13-5.15` 与 `android14-5.15` 季度 GKI 安全发布延续至 2027 年 12 月**（[GKI Release Process](https://source.android.com/docs/core/architecture/kernel/gki-releases)）。通过从 `5.15.197` 追平至 `5.15.227` 并持续 cherry-pick `android14-5.15` 的 ASB 安全补丁，足以覆盖 SM8250 硬件的剩余服役周期。
  3. **可安全回移的 6.x 收益：** 安全 CVE 修复、ZRAM/zsmalloc 改进、binder 稳定性补丁、网络栈修复、`s2idle` 电源管理补丁以及驱动 bugfix 均可以极低风险按需回移；无需为了 EEVDF 或 Rust Binder 付出重写 208 个模块的代价。
- **能力留存：** **100% 保留现有全部实机能力**，并可将宝贵研发精力集中于最后 6 项收尾（SLPI 传感器、WiFi s2idle 休眠、MP2650/RK826 快充、FP HAL、SDX55M 5G 基带、Boot splash 亮度）。
- **工作量估算：** **1–3 人周** 完成 5.15 收尾与 `5.15.227` 安全基线对齐；后续每季度 ASB 同步仅 **0.5–1 人日**。

---

## 5. Linux 5.15 → 6.18 API / ABI 破坏清单（按本设备子系统拆解）

> 完整 48 项结构化数据表见同目录 [`API_BREAKAGE_MATRIX.tsv`](/home/bruce/kernel_build/fx3_device_analysis/kernel-6.18-migration-20261207/API_BREAKAGE_MATRIX.tsv)。以下按 Find X3 实际使用的子系统归纳最高冲击的破坏项，并标注置信度（**高置信度** = 已核实上游 commit/文档；**需验证** = 细节需结合目标驱动源码编译实测）。

### 5.1 Driver Core、字符串、GPIO、Pinctrl 与 IRQ

| 破坏项 | 首次版本 | 上游依据 / Commit | 置信度 | 对 Find X3 驱动影响与改法 |
|---|---|---|---|---|
| `platform_driver.remove` 返回类型由 `int` 改为 `void` | 6.11（6.3 引入过渡 `remove_new`） | [`0edb555a65d1`](https://lists.openwall.net/linux-kernel/2024/06/05/623) / [Linux 6.12 Platform Docs](https://docs.kernel.org/6.12/driver-api/driver-model/platform.html) | 高置信度 | 命中几乎全部 208 个平台模块（`btpower`、`cnss2`、`oplus_*`、`tfa98xx`、`sensors_ssc` 等）：将 `.remove` 函数签名改为 `void` 并删除 `return 0;` |
| `i2c_driver.probe_new` 移除、`.probe` 去掉 `i2c_device_id` 参数；`.remove` 返回 `void` | 6.1 (`remove`), 6.6 (`probe_new`) | [`ed5c2f5fd10d`](https://github.com/torvalds/linux/commit/ed5c2f5fd10dda07263f79f338a512c0f49f76f5)、[`5eb1e6e459cf`](https://github.com/torvalds/linux/commit/5eb1e6e459cfa025f79c43014f66ff62a55542f1) | 高置信度 | 命中全部 I²C 外设驱动（`S3908` 触控、`TFA9874`、`FSA4480`、`SN100T` NFC、`MP2650`/`RK826`/`BQ28Z610`/`SP6001`、`AW8697`）：改用单参 `.probe(struct i2c_client *)` 与 `void` `.remove` |
| `spi_driver.remove` 返回类型改为 `void` | 5.18 | `spi: make remove callback a void function`（[linux-yocto log](https://git.yoctoproject.org/linux-yocto/log/drivers/iio/potentiometer)） | 高置信度 | 命中 Goodix 光学指纹 SPI 驱动（`goodix_optical_fp`）与 SPI 触控代码：`.remove` 改为 `void` |
| `class_create()` 移除 `THIS_MODULE` (`owner`) 参数；`struct class`/`bus_type` 常量化 (`const *`) | 6.4 | [`driver-core-6.4-rc1`](https://github.com/torvalds/linux/commit/556eb8b79190151506187bf0b16dda423c34d9a8) / [LKML](https://lkml.indiana.edu/hypermail/linux/kernel/2303.1/07656.html) | 高置信度 | 命中所有创建字符设备节点的驱动（`goodix_optical_fp`、`kgsl`、`msm_drm`、`oplus_kmsg_wb`、`fastrpc`、`sensors_ssc`）：改为 `class_create("name")`，`devnode` 等回调改为 `const struct device *` |
| `strlcpy()` 彻底移除 | 6.8 | [`d26270061ae6`](https://github.com/torvalds/linux/commit/57f22c8dab6b266ae36b89b073a4a33dea71e762) | 高置信度 | 下游 Qualcomm 与 OPLUS 驱动中出现数百次：全局替换为 `strscpy()`（注意返回值语义差异：截断时返回 `-E2BIG` 而非源长） |
| `of_get_named_gpio_flags()` 移除；`devm_gpio_request()` 移除；`of_get_named_gpio()` 废弃 | 6.3 / 6.17 | [`40fc56ee608c`](https://github.com/stancheff/linux/commit/40fc56ee608cdb20022c225ac6f1e4b7ba63f8f1)、[`a55893133830`](https://lists.buildroot.org/pipermail/buildroot/2026-January/793986.html) | 高置信度 | 命中 `oplus_fp_common`、`goodix_optical_fp`、`btpower`、触控、快充 GPIO 开关：迁移到描述符接口 `devm_gpiod_get*()`（`<linux/gpio/consumer.h>`） |
| `struct gpio_chip::set()` / `set_multiple()` 返回类型由 `void` 改为 `int` | 6.17（6.15 引入过渡 `set_rv`） | [Linux 6.18 GPIO Docs](https://kernel.org/doc/html/v6.18/driver-api/gpio/index.html) / [LWN](https://lwn.net/Articles/1012781/) | 高置信度 | 命中自定义 GPIO 控制器（`pinctrl-kona`、`spmi-pmic-gpio`、扩展 GPIO 驱动）：修改 `.set` 回调返回 `0` 或负错误码 |
| `struct irq_chip` 引入 `IRQCHIP_IMMUTABLE` 不可变标记与 `gpiochip_enable_irq` 显式调用 | 5.18 | [linux-arm-kernel: gpiolib immutable irq_chip](https://lists.infradead.org/pipermail/linux-arm-kernel/2022-April/736738.html) | 高置信度 | 命中 `pinctrl-kona` / `pinctrl-msm` 与 PMIC IRQ：需将 `irq_chip` 设为 `const` 并加 `IRQCHIP_IMMUTABLE` |

### 5.2 电源、时钟、OPP、Interconnect、PM 与设备树 Binding

| 破坏项 | 首次版本 | 上游依据 / Commit | 置信度 | 对 Find X3 驱动影响与改法 |
|---|---|---|---|---|
| OPP 配置合并为 `dev_pm_opp_set_config()`，移除 `dev_pm_opp_set_regulators()` 等旧接口返回 `opp_table*` 语义 | 6.0 | [LKML: OPP dev_pm_opp_set_config](https://lkml.iu.edu/hypermail/linux/kernel/2207.0/00230.html)、[pm_opp.h](https://github.com/torvalds/linux/blob/master/include/linux/pm_opp.h) | 高置信度 | 命中 `msm_kgsl`、`msm_drm`、UFS、CPUFreq/devfreq 调压驱动：改用 `dev_pm_opp_set_config()` 返回整数 token 并配对 `dev_pm_opp_clear_config()` |
| `icc_sync_state` 与 `qcom_icc` / `rpmh` 带宽投票收紧 | 6.0+ | [LKML: interconnect qcom icc_sync_state](https://lore.jethome.com/lkml/?t=20220705074640) | 高置信度 | 若 DT 节点缺少 `interconnects` 声明或消费者未按期 probe，总线在 `sync_state` 后会降频/断带宽（正是 5.15 BT UART SE-DMA 死机的同类机制） |
| `DEFINE_SIMPLE_DEV_PM_OPS` / `pm_sleep_ptr()` 取代旧 `SIMPLE_DEV_PM_OPS`（配合 `-Werror` 下 `#ifdef CONFIG_PM` 警告） | 5.17 | [LKML: pm-5.17-rc1-2](https://lkml.iu.edu/hypermail/linux/kernel/2201.2/01265.html) | 高置信度 | 命中所有实现 suspend/resume 的外设模块：改用 `DEFINE_SIMPLE_DEV_PM_OPS` + `pm_sleep_ptr()` 避免 `CONFIG_WERROR=y` 编译报错 |
| GenPD `resume_noirq` / `syscore` 行为收紧与 `dev_pm_domain_attach_list()` | 6.x | [CLO gpucc-sun syscore commit](https://git.codelinaro.org/clo/la/kernel/qcom/-/commit/3c1f31518edb7b094b9b9285287ba49a5c9196d8) | 需验证 | 命中 GPU `gx_gdsc`、Display `dispcc`、Camera `titan_top_gdsc` 休眠唤醒时序：需按 6.x PM 生命周期审计 GDSC 时钟与投票 |
| `nvmem` 布局框架重构（`nvmem_layout` / `of_nvmem_cell_get` 属性校验加强） | 6.4 / 6.8 | [Linux 6.18 DT Schema Docs](https://docs.kernel.org/6.18/devicetree/bindings/writing-schema.html) | 需验证 | 命中 Qualcomm QFPROM / 校准数据读取（如热敏 TSENS、WiFi/BT 校准）与 DT binding 写法 |
| DT YAML Schema 强制化（`make dtbs_check W=1`）与 `qcom,kona-*` vs `qcom,sm8250-*` binding 分裂 | 6.x | [Linux 6.18 Clean DTS Docs](https://docs.kernel.org/6.18/process/maintainer-soc-clean-dts.html) | 高置信度 | 下游 `pinctrl@f000000`、`qcom,gcc-kona`、`qcom,pil-tz-generic` 在上游驱动中完全不匹配，必须全量映射为 `pinctrl@f100000`、`qcom,sm8250-gcc`、`qcom,sm8250-*-pas` |

### 5.3 DRM / 显示、GPU (`kgsl` vs `msm`) 与媒体

| 破坏项 | 首次版本 | 上游依据 / Commit | 置信度 | 对 Find X3 驱动影响与改法 |
|---|---|---|---|---|
| `drm_mode_config_funcs.fb_create()` 新增 `const struct drm_format_info *info` 参数 | 6.17 | [`81112eaac5`](https://lists.freedesktop.org/archives/dri-devel/2025-July/513188.html) / [drm-misc-next 6.17](https://lore-kernel.gnuweeb.org/intel-xe/20250717-efficient-kudu-of-fantasy-ff95e0@houat/t/) | 高置信度 | 命中 `msm_drm`（SDE/DPU）framebuffer 创建路径：必须为 `.fb_create` 及 `drm_helper_mode_fill_fb_struct()` 透传 `info` |
| `drm_bridge` 与 `drm_panel` 强制引用计数分配（`devm_drm_bridge_alloc()` / `devm_drm_panel_alloc()`） | 6.16 / 6.17 | [drm for 6.17-rc1](https://lists.freedesktop.org/archives/dri-devel/2025-July/517499.html)、[dri-devel panel alloc](https://lists.freedesktop.org/archives/dri-devel/2025-March/498427.html) | 高置信度 | 命中三星 `S6E3HC3` 面板驱动及任意 DSI bridge 驱动：弃用裸 `devm_kzalloc` + `drm_panel_init`，改用 `devm_drm_panel_alloc()` |
| `drm_fb_helper` / `drm_atomic` 辅助接口多轮重构（如 `drm_client`、`drm_gem_shmem`、`drm_display_mode` const 化） | 6.0–6.18 | [drm for 6.17-rc1](https://lists.freedesktop.org/archives/dri-devel/2025-July/517499.html) | 需验证 | 路线 A 强行前移 5.15 `msm_drm` 需逐文件改写上百处 DRM 核心回调；路线 B 直接使用上游 `drivers/gpu/drm/msm/` 可免除核心适配 |
| **KGSL (`/dev/kgsl-3d0`) 与上游 `msm`/Freedreno 的架构对立** | 持续存在 | [XDC 2023 Freedreno on Android](https://indico.freedesktop.org/event/4/contributions/198/attachments/128/188/XDC_2023_Lucas_Fryzek_Freedreno_on_Android.pdf) | 高置信度 | 原厂 ColorOS Adreno 闭源驱动无法运行在上游 `msm` DRM 上；路线 A 必须前移 `msm_kgsl`（耦合大量 MM/IOMMU/DMA-BUF API），路线 B 直接用上游 `msm` + Mesa |

### 5.4 调度器、内存管理、Android IPC / DMA-BUF 与块/文件系统

| 破坏项 | 首次版本 | 上游依据 / Commit | 置信度 | 对 Find X3 驱动影响与改法 |
|---|---|---|---|---|
| CFS → **EEVDF** 替换 + `sched_ext` 引入；WALT 调度器彻底失配 | 6.6 / 6.12 | [KernelNewbies 6.6](https://kernelnewbies.org/Linux_6.6)、[KernelNewbies 6.12](https://kernelnewbies.org/Linux_6.12) | 高置信度 | 5.15 `sched-walt.ko` 与 OPLUS 调度增强无法编译或挂接；需改用 EEVDF + EAS + `android17-6.18` vendor hooks（或 `sched_ext`），并迁移 `coloros_port` 的 `/dev/stune` 写入到 `cpuctl`/`uclamp` |
| 直接修改 `vma->vm_flags` 被设为只读，改用 `vm_flags_set()` / `vm_flags_clear()` | 6.3 | [mm VMA locking / vm_flags_set](https://askubuntu.com/questions/1567827/nvidia-390-157-driver-fails-to-compile-on-kernel-6-8-geforce-gt-710)（辅助佐证，源头 6.3 `mm` 合并窗口） | 高置信度 | 命中 `msm_kgsl`、`fastrpc`、`camera`、`audio` mmap 路径：所有 `vma->vm_flags \|=` 改为 `vm_flags_set(vma, ...)` |
| `get_user_pages()` / `get_user_pages_remote()` 移除 `vmas` 参数 | 6.5 | [`ca5e863233e8`](https://lwn.net/Articles/929424/) / [include/linux/mm.h](https://github.com/torvalds/linux/blob/v6.6/include/linux/mm.h) | 高置信度 | 命中 `msm_kgsl`、`fastrpc`、音频/媒体用户态内存钉扎路径：删除 `vmas` 参数，必要时改用 `vma_lookup()` |
| `register_shrinker()` 移除，改为动态分配 `shrinker_alloc()` + `shrinker_register()` | 6.7 | [Linux 6.7 ChangeLog](https://www.kernel.org/pub/linux/kernel/v6.x/ChangeLog-6.7) | 高置信度 | 命中 `msm_kgsl`、`zsmalloc`、OPLUS 内存回收模块：把静态 `struct shrinker` 改为动态指针并改用 `shrinker_free()` |
| `CONFIG_SLAB` 彻底移除（仅保留 SLUB）；`kmap_atomic()` 废弃转向 `kmap_local_page()`；`struct folio` 全面替代 `struct page` | 6.1–6.8 | [KernelNewbies 6.8](https://kernelnewbies.org/Linux_6.8)、[Linux 6.6 highmem Docs](https://docs.kernel.org/6.6/mm/highmem.html) | 高置信度 | 命中 `msm_kgsl`、`oplus_hans`、自定义文件系统/内存调试驱动：关闭 `CONFIG_SLAB`，替换 `kmap_atomic` 为 `kmap_local_page` |
| **ION 移除（5.11）与 Ashmem 移除（5.18）**；`dma_buf_map` 重命名为 `iosys_map`（5.18） | 5.11 / 5.18 | [`721412ed3d81`](https://github.com/torvalds/linux/commit/721412ed3d819e767cac2b06646bf03aa158aaec)、[`7938f4218168`](https://github.com/archlinux/linux/commit/7938f4218168ae9fc4bdddb15976f9ebbae41999) | 高置信度 | Android 17 用户态默认走 `memfd` + `dma-buf heaps`（`/dev/dma_heap/system`），但需核验原厂 ColorOS 4.19 遗留 vendor HAL（如相机/音频/gralloc）是否仍尝试打开 `/dev/ion` 或 `/dev/ashmem` |
| **Rust Binder 合入 6.18**（C Binder 暂并存） | 6.18 | [LWN 6.18 merge window](https://lwn.net/Articles/1041004/)、[android17-6.18-2026-06_r17](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r17) | 高置信度 | `android17-6.18` GKI 使用 Rust Binder（带优先权继承增强），需检查 OPLUS/ColorOS 私有 binder vendor hooks（如 `oplus_hans` 冻结通知）是否兼容 Rust Binder |
| `set_fs()` 彻底移除；`kernel_read()` / `kernel_write()` 为内核文件 I/O 唯一接口；`inode_operations` 用 `struct mnt_idmap` 取代 `user_namespace` | 5.18 / 6.3 | [LWN 5.18](https://lwn.net/Articles/888736/)、[`05e6295f7b5e`](https://github.com/torvalds/linux/commit/05e6295f7b5e05f09e369a3eb2882ec5b40fff20) | 高置信度 | 命中 OPLUS 固件/校准文件读取模块与任何自定义 VFS 钩子：严禁 `set_fs()`，改用 `kernel_read`/`kernel_write` 或 `request_firmware()` |
| `blkdev_get_by_path()` → `bdev_file_open_by_path()` 返回 `struct file *`；`blk_mq_alloc_disk()` 传 `queue_limits`；`drivers/scsi/ufs/` → `drivers/ufs/` | 5.19 / 6.9 | [`910202f00a43`](https://github.com/torvalds/linux/commit/910202f00a435c56cf000bc6d45ecaabac4dd598)、[`27e32cd23fed`](https://github.com/xuemanyi/linux-6.1.y/commit/27e32cd23fed1ab88098897897dcb9ec2bdba4de) | 高置信度 | **直接命中 `oplus_kmsg_wb.ko`**（写 `oplusreserve5` 分区）与 UFS/ZRAM 驱动：`oplus_kmsg_wb` 必须改用 `bdev_file_open_by_path()` + `file_bdev()` + `fput()` |

### 5.5 定时器、工作队列、网络/WiFi、模块 ABI、CFI 与 Kbuild

| 破坏项 | 首次版本 | 上游依据 / Commit | 置信度 | 对 Find X3 驱动影响与改法 |
|---|---|---|---|---|
| `del_timer()` / `del_timer_sync()` / `from_timer()` / `destroy_timer_on_stack()` 全面更名并删除旧名 | 6.15 / 6.16 | [`41cb08555c41`](https://github.com/torvalds/linux/commit/41cb08555c4164996d67c78b3bf1c658075b75f1) / [LWN](https://lwn.net/Articles/1017426/) | 高置信度 | 命中几乎全部外设与无线驱动（`qca_cld3_wlan`、`cnss2`、`goodix`、快充、`msm_kgsl`）：批量替换为 `timer_delete()`、`timer_delete_sync()`、`timer_container_of()`、`timer_destroy_on_stack()` |
| `flush_scheduled_work()` 与 `flush_workqueue(system_*)` 发出编译/运行时警告并禁用 | 6.5 / 6.6 | [LKML: warn flushing systemwide wq](https://lkml.iu.edu/hypermail/linux/kernel/2306.3/06542.html) | 高置信度 | 命中旧版触控/充电/音频驱动：必须创建私有 `alloc_workqueue(..., WQ_UNBOUND, 0)` 取代 `schedule_work` + `flush_scheduled_work` |
| `cfg80211_ops` 多次破坏性签名变更：MLO `link_id`（6.0–6.14）、`set_monitor_channel` 加 `net_device*`（6.13）、`set_wiphy_params`/`set_tx_power`/`get_tx_power` 加 `int radio_idx`（6.17） | 6.0–6.17 | [`b74947b4f6ff`](https://lists.buildroot.org/pipermail/buildroot/2026-January/793986.html)、[mwifiex/cfg80211.c](https://github.com/torvalds/linux/blob/master/drivers/net/wireless/marvell/mwifiex/cfg80211.c) | 高置信度 | **重创 `qca_cld3_wlan`**（路线 A 仅适配 `cfg80211` 回调与 `netif_napi_add` 去掉 `weight` 参数即需数人周）；路线 B 改用上游 `ath11k_pci` 可完全规避 |
| `EXPORT_SYMBOL_NS()` / `MODULE_IMPORT_NS()` / `DEFAULT_SYMBOL_NAMESPACE` 强制改为字符串字面量 | 6.13 | [`cdd30ebb1b9f`](https://github.com/torvalds/linux/commit/cdd30ebb1b9f36159d66f088b61aee264e649d7a)、[Linux 6.13 Docs](https://docs.kernel.org/6.13/core-api/symbol-namespaces.html) | 高置信度 | 所有导入 `VFS_internal_*`、`DMA_BUF`、`ANDROID_GKI_VFS_EXPORT_ONLY` 等命名空间的 vendor 模块必须加双引号 |
| **Clang CFI → kCFI** + `gendwarfksyms` (6.14) + STG KMI (`gki/aarch64/abi.stg`) | 6.1 / 6.14 | [`865dad2022c5`](https://github.com/torvalds/linux/commit/865dad2022c52ac6c5c9a87c5cec78a69f633fb6)、[gendwarfksyms Docs](https://docs.kernel.org/6.14/kbuild/gendwarfksyms.html) | 高置信度 | 删除 5.15 `__nocfi`/`__cficanonical` 补丁；汇编回调补 `SYM_TYPED_FUNC_START`；模块版本校验切换 DWARF 驱动的 `gendwarfksyms` |
| Kbuild 移除 `EXTRA_CFLAGS` / `EXTRA_AFLAGS` / `EXTRA_LDFLAGS` | 6.15 | [`e966ad0edd00`](https://github.com/torvalds/linux/commit/e966ad0edd0056c7491b8f23992c11734ab61ddf) | 高置信度 | 几乎所有 4.19/5.15 OPLUS 与 Qualcomm 外部模块 `Makefile`/`Kbuild` 使用 `EXTRA_CFLAGS`：全部改为 `ccflags-y`（且注意 `$(src)` 与 `$(M)` 路径解析） |

---

## 6. 工具链、构建系统与设备树（DT）迁移策略

### 6.1 Linux 6.18 与 `android17-6.18` 工具链硬要求对比

| 工具 / 配置项 | 上游 Linux 6.18 最低要求（[6.18 changes.html](https://docs.kernel.org/6.18/process/changes.html)） | ACK `android17-6.18` 锁定版本（[constants.scl](https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r21/bazel/constants.scl)） | 相对当前 5.15 (`clang-r450784e`) 的变化与注意事项 |
|---|---|---|---|
| **Clang / LLVM** | `15.0.0`（推荐最新正式版；kCFI 需 Clang ≥ 16） | **`r584948c`（Clang 22.0.1）**（社区亦有 `r596125` / 22.0.2） | 5.15 的 `clang-r450784e`（Clang 14）**彻底不可用于 6.18**；必须升级至 Clang 18–22 |
| **GNU GCC（可选）** | `8.1` | 不使用（GKI 强制全 LLVM） | 路线 B 可选 GCC 12+/Clang 18+；路线 A 必须严格使用 AOSP 预构建 Clang |
| **Binutils / LLD** | `binutils 2.30`；推荐 `LLVM=1`（`ld.lld`、`llvm-ar`、`llvm-objcopy` 等，[6.18 llvm.html](https://docs.kernel.org/6.18/kbuild/llvm.html)） | 全套 Hermetic LLVM (`LLVM=1`) | ThinLTO (`CONFIG_LTO_CLANG_THIN=y`) 仍是 22 GiB 内存宿主机唯一安全选择（Full LTO 易 OOM） |
| **Rust / bindgen** | **可选**（`Rust 1.78.0`、`bindgen 0.65.1`） | **`rustc 1.91.1.p3`**（启用 Rust Binder 时必需） | 路线 B 可设 `CONFIG_RUST=n` 完全免除 Rust 依赖；路线 A 若遵循官方 `gki_defconfig` 则必须包含 Rust 工具链 |
| **pahole (BTF)** | `1.16`（启用 BTF/BPF 推荐 ≥ `1.21` / `1.26`） | Kleaf 预构建工具链自带 | 启用 `CONFIG_DEBUG_INFO_BTF=y` 时旧版 `pahole` 会直接编译失败 |
| **构建入口** | `make LLVM=1 ARCH=arm64` | **Kleaf (`tools/bazel`) + DDK (`ddk_module`)** | 5.15 的 `build/build.sh` 与 `EXT_MODULES` 已在 ACK 6.12+/6.18 废弃 |
| **告警与检查门禁** | `CONFIG_WERROR`、`W=1`、`make dtbs_check`（需 `dtschema` + `yamllint`，[writing-schema.html](https://docs.kernel.org/6.18/devicetree/bindings/writing-schema.html)） | GKI 默认严格告警 + STG ABI Diff 门禁 | 移植 5.15 旧驱动至 6.18 时，Clang 22 更严格的 `-Werror=incompatible-function-pointer-types` 与 `-Werror=implicit-function-declaration` 会第一时间暴露大量类型/签名错误 |

### 6.2 5.15 → 6.18 设备树（DT / DTBO）迁移策略裁决

OPPO Find X3 的 stock bootloader 在启动前会从 `dtbo` 分区加载 `oplus,dtsi_no=0x4e5d` overlay，并依赖 base DTB 中的 **187 个下游 label**（见 [DTBO_REQUIRED_LABEL_MAP.tsv](/home/bruce/kernel_build/fx3_device_analysis/DTBO_REQUIRED_LABEL_MAP.tsv)）。迁移至 6.18 时存在两种截然不同的 DT 策略：

| 维度 | 策略 1：保留 OEM DTBO 兼容层（继续下游 `kona*.dtsi` 命名） | 策略 2：彻底切换上游 `sm8250.dtsi` + `sm8250-oneplus-common.dtsi` + 独立板级 DTS（停用 stock DTBO） |
|---|---|---|
| **适用路线** | 仅路线 A | **路线 B（及任何真正上游化尝试）** |
| **bootloader 兼容处理** | 在 6.18 中强行维持 187 个下游 `__symbols__` label，使原厂 `dtbo.img` 可被 ABL 成功 `ufdt_apply_overlay` | 在 boot 镜像内打包完整合并后的 `sm8250-oppo-findx3.dtb`（含 `qcom,msm-id=<0x164 0x20001>`），并向 `dtbo` 刷入空/占位 DTBO 或不匹配 `board-id` 以避免 ABL 叠写旧 4.19 节点（注意：需单独审批 `dtbo` 变更，或采用 ABL 二次加载方案如 `armbian-oneplus-kebab` 的 `pack-abl-boot.sh` 验证路径） |
| **`make dtbs_check` 合规性** | **完全不合规**（数百条 `qcom,kona-*` / `oplus,*` schema 报错） | **可 100% 通过 `make dtbs_check W=1`** |
| **驱动复用收益** | 零上游复用；迫使 GCC/TLMM/UFS/USB/Display/Audio 全套退回 downstream 驱动 | 直接复用上游 6.18 全部 SM8250 驱动（`gcc-sm8250`、`pinctrl-sm8250`、`ufs-qcom`、`dwc3-qcom`、`ath11k_pci`、`hci_qca`、`msm` DRM、`q6afe`） |
| **关键映射清单** | 不涉及 | `pinctrl@f000000` → `tlmm: pinctrl@f100000`；`qcom,gcc-kona` → `qcom,sm8250-gcc`；`qcom,qup_uart@a90000` → `uart12: serial@a90000`（`earlycon=qcom_geni,0xa90000`）；`qcom,ufshc` → `qcom,sm8250-ufshc`；`qcom,dwc-usb3-msm` → `qcom,sm8250-dwc3`；`qcom,pil-tz-generic` → `qcom,sm8250-{adsp,cdsp,slpi}-pas`；`qcom,cnss-qca6390` → `pci0` + `ath11k_pci` + `qca6390_pmu`（参考 `armbian-oneplus-kebab/dts/patches/0001-sm8250-oneplus-kebab-qca6390-pmu-wifi.patch`） |

**DT 策略结论：** 在 6.18 上**不存在"既吃上游驱动红利又原封不动复用原厂 4.19 DTBO"的中间路径**。若坚持原厂 ColorOS + 原厂 DTBO，应留在 5.15（路线 C）；若决心进入 6.18，就应采用策略 2（路线 B），彻底摆脱 4.19 下游 DTBO 的历史包袱。

---

## 7. 针对 OPPO Find X3 的分阶段落地迁移计划

> 本计划同时标明 **路线 B（推荐的 6.18 实验路径，纯 Mainline + Linux rootfs）** 与 **路线 A（仅供立项评估参考的 ACK 6.18 + Android 路径）** 的差异工时与门禁。所有实机操作均遵循 `fx3_device_analysis/DEVICE_AUTHORIZATION.md`：优先 `fastboot boot` 一次性验证、严禁未确认改动 `dtbo`/`vbmeta`/`super`、保留一键回退 stock #155 路径。

### 7.1 阶段 0：盘点、工具链冻结与构建骨架

- **入口条件：** 已完成当前 5.15 `boot-19` 备份与 SHA-256 锁定；宿主机具备 ≥ 22 GiB RAM 与 ≥ 150 GiB 可用磁盘。
- **核心任务：**
  - 路线 B：拉取 `linux-6.18.y`（如 `6.18.67`）+ `sm8250-mainline` / `armbian-oneplus-kebab` 差异补丁；准备 LLVM 18–22（`LLVM=1`）+ `dtschema`；建立 `arch/arm64/boot/dts/qcom/sm8250-oppo-findx3.dts`（派生自 `sm8250-oneplus-common.dtsi`，首版仅留 CPU/GIC/Timer/TLMM/UART12/UFS/USB/PM8150/ramoops，关闭 `dispcc`/`gpu`/`camera`/`adsp`/`slpi`）。
  - 路线 A：按 `android17-6.18` `manifest_$BID.xml` 初始化 Kleaf/Bazel 树，固定 `clang-r584948c` + `rustc 1.91.1.p3`，运行 `API_BREAKAGE_MATRIX.tsv` 静态扫描 208 个模块源码的 API 断点数。
- **验收命令：**
  - 路线 B：`make LLVM=1 ARCH=arm64 defconfig` → `make LLVM=1 ARCH=arm64 Image qcom/sm8250-oppo-findx3.dtb` 且 `make LLVM=1 ARCH=arm64 dtbs_check DT_SCHEMA_FILES=qcom` 零新增错误。
  - 路线 A：`tools/bazel run //common:kernel_aarch64_dist` 生成 `Image`、`vmlinux.symvers`、`abi.stg`，并完成至少 1 个最小 `ddk_module()` 空模块编译。
- **可回滚点：** 纯离线构建阶段，设备零改动；直接删除独立实验目录即可回滚。
- **预计人日：** 路线 B **3–5 人日**；路线 A **7–10 人日**。
- **Go / No-Go 判据：** 必须产出合法 ARM64 `Image` + DTB 且满足 Boot v2 打包容量（< 96 MiB）；若路线 A 的静态扫描发现 `msm_kgsl`/`msm_drm`/`qca_cld3_wlan` 缺关键闭源头文件或超过预算阈值，直接触发 **No-Go**。

### 7.2 阶段 1：SoC 核心与无 UART 最小可启动闭环（Minimal Boot）

- **入口条件：** 阶段 0 构建产物离线校验全绿（Boot v2 header、DTB `qcom,msm-id=<0x164 0x20001>`、最小静态 aarch64 initramfs）。
- **核心任务：**
  - 打通 `gcc-sm8250`、`rpmh-clk`、`rpmh-regulator`、`rpmhpd`、`pinctrl-sm8250`、`arm-smmu`、`qnoc-sm8250`（interconnect）、`ufs-qcom` + `phy-qcom-qmp-ufs`、`dwc3-qcom`（强制 `dr_mode = "peripheral"`，启用 USB NCM/ADB gadget）。
  - **无 UART 诊断链落地：** 先验证 PM8150 PON 重启原因 + `ramoops@0xb0000000` + USB gadget（`172.16.42.1` SSH 或 `adbd`）；路线 A 同步将 `oplus_kmsg_wb.ko` 改写至 `bdev_file_open_by_path()`（6.9+ API）并在 UFS 就绪后写 `oplusreserve5` 验证。
- **验收命令：**
  - 通过 `fastboot boot` 启动实验镜像后，宿主机执行 `ip a` / `ssh root@172.16.42.1 'uname -r && lsblk && dmesg | grep -E "ufshcd|dwc3|rpmh|smmu"'`（路线 B）或读取 `oplusreserve5` 环槽中的 `Linux version 6.18.` 与 `FINDX3_618_INIT_OK` 标记（路线 A）。
- **可回滚点：** `fastboot boot` 不改写 `boot` 分区，长按电源键强制重启即 100% 回到原厂或 5.15 `boot-19`。
- **预计人日：** 路线 B **5–10 人日**；路线 A **15–25 人日**（因需先移植全部 Qualcomm 核心 downstream/混合驱动与 187 个 DTBO label 兼容）。
- **Go / No-Go 判据：** 必须拿到 **6.18 内核实机 `dmesg`** 且 UFS 块设备与 USB gadget 稳定枚举；若连续 2 周无法通过 USB/ramoops 获取任何 6.18 启动日志，立即中止并审查 DTBO 叠写冲突或 `reserved-memory` 重叠。

### 7.3 阶段 2：显示（Display）、GPU 基础与触控输入

- **入口条件：** 阶段 1 稳定进入 initramfs / Linux shell，SSH/ADB 日志畅通。
- **核心任务：**
  - **路线 B：** ① 为 Find X3 三星 `S6E3HC3`（`1440×3216` DSC CMD，先起 `1080×2412@60Hz` 或降分辨调试，再冲原生 `1440×3216`）编写基于 `devm_drm_panel_alloc()`（6.16+）的 `panel-samsung-s6e3hc3.c`；② 参考 `armbian-oneplus-kebab/kernel/patches/patch-dpu-*.py` 核对 ABL 与上游 DPU1/DSI CMD DSC 寄存器状态，点亮 `fbcon` / `simpledrm` 过渡到原生 `msm` DRM；③ 启用 `&gpu`（Adreno 650 + `a650_zap.mbn`）验证 `kmscube` / Mesa Turnip；④ 适配 `qupv3_se13_i2c`（`0x4B`）上的 Synaptics `S3908` 触控。
  - **路线 A：** 移植 5.15 `msm_drm`（适配 6.17 `.fb_create`、6.16 panel/bridge、`vm_flags_set`、kCFI 等）+ `oplus_bsp_tp_comon`/`syna_tcm_oncell`（适配 `i2c_driver` `.probe`/`.remove`、GPIO descriptor、`timer_delete_sync`）。
- **验收命令：**
  - `modetest -M msm` / `cat /sys/class/drm/card0-DSI-1/status`（返回 `connected`）；`evtest` 读取触控多点上报；`glmark2-es2-wayland` 或 `vulkaninfo` 识别 `Turnip Adreno (TM) 650`（路线 B）。
- **可回滚点：** 保留独立的 `boot_safe.img`（关闭 `&dispcc` 与 `&gpu`，参见 `armbian-oneplus-kebab` 做法），防止显示时钟死锁导致无法进 shell。
- **预计人日：** 路线 B **15–25 人日**（`S6E3HC3` DSC CMD 调通为最大变量）；路线 A **35–60 人日**。
- **Go / No-Go 判据：** 显示无花屏/背光可控且触控可用；若路线 B 的 `S6E3HC3` DSC CMD 无法稳定，可降级使用 `simpledrm`（复用 ABL splash framebuffer）维持无加速可用态；路线 A 若 `msm_drm` 无法与原厂 HWC 握手则直接 **No-Go**。

### 7.4 阶段 3：Android 用户空间与图形/IPC HAL 对接（仅路线 A 适用；路线 B 跳过并切换为 Linux 桌面/Phosh）

- **入口条件：** 阶段 2 显示与触控可用；已确认 `boot` 分区容量或已审批 `/vendor/lib/modules` 方案。
- **核心任务（路线 A）：**
  - **Binder：** 验证 `android17-6.18` Rust Binder（或回切 C Binder `CONFIG_ANDROID_BINDER_IPC=y`）与 ColorOS `servicemanager`/`hwservicemanager` 的全量 IPC 兼容性及 SELinux 上下文。
  - **Ashmem → Memfd & ION → DMA-BUF Heaps：** 核验 `libutils`/`libcutils` 与原厂 vendor 服务是否全部走 `memfd` + `/dev/dma_heap/system`；排查是否残留 `/dev/ion` 或 `/dev/ashmem` 调用（6.18 上游均已删除，若原厂闭源库强依赖则需 out-of-tree shim）。
  - **KGSL / Gralloc：** 强行将 `msm_kgsl` 移植到 6.18（适配 `vm_flags_set`、`get_user_pages` 去 `vmas`、`shrinker_alloc`、`iosys_map`、`arm-smmu`、`kCFI`、`dev_pm_opp_set_config`），验证 `/dev/kgsl-3d0` 与原厂 `libEGL_adreno.so`、`SurfaceFlinger` 渲染不黑屏、不 GPU fault。
  - **KGSL 替代方案评估（可行性说明）：** 若放弃 `msm_kgsl` 改用上游 `msm` DRM + Mesa Turnip/Freedreno，则必须**同步替换 Android Gralloc（如 `minigbm`）+ HWC（`drm_hwcomposer`）+ EGL/Vulkan HAL**，这已超出"保留原厂 ColorOS vendor"的前提，实质等价于**重编整套第三方 AOSP ROM**。
- **验收命令：**
  - `adb shell dumpsys SurfaceFlinger` 正常输出合成帧率；`dumpsys gfxinfo` 硬件加速生效；`logcat -b crash` 无 `kgsl` / `gralloc` / `binder` 崩溃循环。
- **可回滚点：** 必须保留原始 `boot.img`、`vendor` 只读快照或独立 A/B/recovery 还原包。
- **预计人日：** 路线 A **45–90 人日**（最高风险阶段，极易卡死在闭源 HAL 行为差异）；路线 B 为 **0 人日**（替换为 5–10 人日搭建 postmarketOS/Phosh/Armbian Wayland）。
- **Go / No-Go 判据：** **一票否决线** —— 若 SurfaceFlinger 无法基于硬件 GPU 合成启动 Launcher，或闭源 Gralloc/Adreno 出现无法绕过的 ioctl/fence 崩溃，**立即终止路线 A**。

### 7.5 阶段 4：外设全量适配（WiFi / BT / Audio / Sensors / FP / Charger / Modem）

| 外设子系统 | 路线 B（Mainline 6.18）实施路径与人日 | 路线 A（ACK 6.18 + ColorOS）实施路径与人日 | 验收命令 |
|---|---|---|---|
| **WiFi (QCA6390)** | 直接复用上游 `ath11k_pci` + `kebab` QCA6390 PMU DT 补丁（**2–4 人日**） | 前移 `cnss2` + `qca_cld3_wlan`（适配 6.0–6.17 `cfg80211` MLO/`radio_idx`、`netif_napi_add`、`timer_delete_sync`、`kCFI` + 修 `s2idle -110`，**25–45 人日**） | `ip link show wlan0` + `iperf3` + 息屏休眠唤醒 10 次无断连 |
| **Bluetooth (QCA6390)** | 上游 `hci_qca` + `qcom_geni_serial`（**2–3 人日**） | 移植 `btpower` + `msm_geni_serial`（FIFO 模式 + 4.19 `TIOCPM*` 兼容 + `/dev/ttyHS0` 权限，**5–8 人日**） | `bluetoothctl scan on` / Android 蓝牙配对传音 |
| **Audio (WCD938x + 双 TFA9874)** | 上游 `q6afe`/`lpass` + `wcd938x` + `tfa9874` + ALSA UCM2（**8–15 人日**） | 前移 30+ `audio-kernel` 模块 + `audio_extend_dlkm` + `tfa98xx_v6_dlkm`（**20–35 人日**） | `aplay`/`arecord` 双扬声器 + 听筒 + 麦克风录放 |
| **SLPI & Sensors** | 上游 `qcom_q6v5_pas` + `qcom_glink_smem` + `iio-sensor-proxy`（基础传感器有限，**5–10 人日**） | 前移 `sensors_ssc` + `oplus_sensor` + `glink-edge` + ramdisk 加载顺序（**10–15 人日**） | `dumpsys sensorservice` 确认加速度/陀螺仪/ALS 实时上报 |
| **Fingerprint (Goodix G3S)** | **无开源路径，放弃**（0 人日） | 移植 `oplus_fp_common` + `goodix_optical_fp` + 查通原厂 HIDL（**8–15 人日，高风险**） | `/proc/fp_id=G_OPTICAL_G3S` + 系统录入并解锁成功 |
| **Charger (MP2650/RK826/BQ28Z610)** | 上游 `qcom-pmi8998-charger` / 基础电量读取（无 SuperVOOC，**5–8 人日**） | 前移 2S 拓扑全套驱动 + 热控保护验证（**15–25 人日，含硬件安全风险**） | `cat /sys/class/power_supply/battery/{capacity,voltage_now,current_now}` + 温度阶梯验证 |
| **5G Modem (SDX55M)** | 上游 `mhi_pci_generic` + `wwan` + ModemManager（仅数据，无稳定 VoLTE，**8–15 人日**） | 前移 `qcom_esoc` + `msm_subsys` + MHI 协同栈（**20–40 人日，极高风险**） | `mmcli -L` / Android 5G 驻网 + 通话 + 短信 |

### 7.6 「最小可启动里程碑」与「日常可用里程碑」差距清单

- **最小可启动里程碑定义：** 6.18 内核解压并完成 MMU/GIC/Timer/GCC/RPMh/TLMM/SMMU/UFS/USB 初始化，进入 **initramfs shell（或最小 Linux rootfs）**，通过 USB gadget SSH 或持久化日志证实 `uname -r` 为 `6.18.x` 且设备可受控重启。**（注意：该里程碑不等同于启动 Android！）**
- **二者之间的 8 项核心鸿沟：**
  1. **图形与显示栈鸿沟：** 从无显示/`simpledrm` 到原生 1440×3216 120Hz DSC CMD + 硬件 GPU 合成（SurfaceFlinger/KGSL 或 Wayland/Turnip）；
  2. **电源与休眠鸿沟：** 从常亮防休眠 wakelock 到稳定 `s2idle` / RPMh 深度休眠（掉电 < 1%/h 且无 WiFi `-110` 睡死）；
  3. **通信基带鸿沟：** 从无调制解调器到 SDX55M 5G 驻网、VoLTE/VoNR 语音与低功耗寻呼；
  4. **音频与通话路由鸿沟：** 从无声到双 TFA9874 功放保护校准、WCD938x 耳机/麦克风及通话回声消除；
  5. **影像系统鸿沟：** 从无相机到多摄对焦、OIS 防抖、ISP 3A 与录像编码；
  6. **充电安全与快充鸿沟：** 从基础 5V/USB 慢充到 2S 双电芯均衡、温控降流、USB PD 与 65W SuperVOOC；
  7. **生物识别与安全域鸿沟：** Goodix 光学指纹 + TEE/Keymaster/Gatekeeper/Widevine L1；
  8. **分区与升级运维鸿沟：** 突破 96 MiB `boot` 限制而不破坏原厂 `super`/AVB 与可回滚性。

---

## 8. 离线验证门禁与回滚机制

延续本仓库在 5.15 `boot-19` 中已建立的 8 门禁离线校验体系（[validation.json](/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot19/validation.json)），任何 6.18 实验镜像在触达真机前必须强制通过以下验证：

1. **镜像尺寸与格式门禁：** Boot Header v2、4 KiB 页对齐、总大小严格 `< 100,663,296` B（建议留 ≥ 2 MiB 安全余量）；
2. **DT / DTBO 离线校验门禁：** 路线 B 强制通过 `make dtbs_check W=1`；路线 A 强制通过 `ufdt_apply_overlay` 零错误且对比 `DT-EFFECTIVE.diff`；
3. **模块 ABI 与 kCFI 门禁：** 全部 `.ko` 对照唯一 `vmlinux.symvers` 校验 `mism=0 miss=0`，核查 `.kcfi_traps` / `__kcfi_typeid_*` 与 `MODULE_IMPORT_NS` 零缺失，并确保 vendor 模块未带非预期签名；
4. **首刷安全协议与回滚点：**
   - 优先使用 `fastboot boot <exp.img>` 临时引导，**不落盘 `boot` 分区**；
   - 任何写入 `boot` 前必须二次校验本地归档的原厂 stock `boot.img`（#155）与 `boot-integrated-19-bringup.img`（SHA-256 `35115e58ca8ca2db98196da2702b7738d759c462d0946ad9e4f10dc566e733d6`）完整可读；
   - 严禁未经明确书面批准修改 `dtbo`、`vbmeta`、`super`、`userdata` 或解锁/回锁 bootloader。

---

## 9. 风险登记表与「不值得做（Kill-Switch）」判定标准

### 9.1 风险登记表

| 编号 | 风险描述 | 关联路线 | 概率 | 影响 | 缓解措施 |
|---|---|---|---|---|---|
| **R1** | 无 `kona` 6.18 BSP，跨 4 代 LTS 前移 `msm_kgsl`/`msm_drm`/`qcacld`/`audio` 陷入无底洞 | A | 极高 | 致命 | 不启动路线 A；若要评估，先以 1 周时间盒做离线编译 POC，不达标即止损 |
| **R2** | 96 MiB `boot` 分区溢出（6.18 `Image` + kCFI/BTF + 200+ 模块 > 100,663,296 B） | A | 极高 | 致命 | 剥离 Late Cohort 到 `/vendor/lib/modules`（需改 `vendor`）或开启更激进压缩（LZ4/ZSTD + strip debuginfo） |
| **R3** | 原厂 ColorOS 闭源 HAL（GPU/Camera/FP/RIL）与 6.18 内核/Rust Binder 静默不兼容 | A | 极高 | 致命 | 不可从内核单侧彻底根治；除非放弃原厂 ColorOS 改刷全开源 AOSP ROM |
| **R4** | 零售机无 UART 导致 6.18 早期启动黑屏死机无法定位 | A / B | 高 | 严重 | 首版关闭 `dispcc`/`gpu`/所有外设，保留 `ramoops` + PMIC PON + USB gadget，并借鉴 `armbian-oneplus-kebab` 已知可启动配置 |
| **R5** | 三星 `S6E3HC3` 1440×3216 DSC CMD 面板在上游 DPU1 出现时序/花屏/TE 同步失败 | B | 中高 | 中等 | 阶段 2 先用 `simpledrm` 保底，参照 `armbian-oneplus-kebab` 逐项比对 ABL DPU/DSI 寄存器 |
| **R6** | 2S 双电芯（MP2650/RK826/BQ28Z610）充电驱动在 6.18 移植失误引发过压/过热硬件损伤 | A / B | 中 | 致命 | 阶段 1–3 禁用高功率快充与无线充，仅允许经验证的低功率 USB 5V/PD 充电并设硬件温控上限 |
| **R7** | 留在 5.15 后上游已 EOL（`5.15.227`），面临新 CVE 暴露 | C | 中 | 中等 | 定期从 `android14-5.15`（维护至 2027-12）与 6.18 LTS 安全提交选择性回移 CVE 修复 |

### 9.2 「不值得做（Stop / No-Go）」量化判定标准

只要命中以下**任意一条**红线，即应正式判定 **“不值得向 Linux 6.18 迁移（日常 Android 目标）”**，并立刻冻结路线 A、将资源全量投入路线 C（5.15 收尾 + 多机型统一）或仅在明确需求下将路线 B 作为纯 Linux 实验分支：

1. **核心闭源栈缺失红线：** 6.18 内核上不存在可与原厂 ColorOS 稳定协同的 **Adreno 650 GPU (`kgsl`) + 相机 + SDX55M 5G 基带** 任一核心闭源栈路径，则**不得将其作为日常手机内核立项**；
2. **分区安全底线红线：** 6.18 方案若必须破坏原厂 `super`/`vendor`/`dtbo` 分区或取消"单刷 `boot` 回退 stock #155"的能力，在无明确重刷全机 ROM 授权前直接判定 **No-Go**；
3. **时间盒止损红线：** 若以实验性质尝试路线 A，投入 **2 人周**仍无法完成 `msm_kgsl` + `msm_drm` 离线编译通过，或投入 **6 人周**仍无法点亮 SurfaceFlinger + WiFi，即强制止损；
4. **机会成本红线：** 在 5.15 已完成 90% 日常可用度且可低成本横向复制到 OnePlus 8T/9R/8/8 Pro 共 5 款机型的当下，任何消耗 > 10 人周却只换来功能退化（丢相机/指纹/快充/5G）的 6.18 Android 移植均属**负 ROI 工程**。

---

## 10. 附录：未核实项与开放问题

### 10.1 明确标注的未核实 / 未找到公开证据项

1. **Qualcomm `KERNEL.PLATFORM.6.0` / 6.18 公开 BSP：** 截至 2026-12-07，在 CodeLinaro 公开仓库中**未找到公开证据**表明 Qualcomm 已释放面向 6.18 的 `KERNEL.PLATFORM.6.0` downstream SoC BSP 或完整 techpack（更不存在 `kona` 支持）。
2. **ColorOS Android 17 原厂 vendor 对 `/dev/ion` 与 `/dev/ashmem` 的残留调用：** 本次研究未接触设备及 vendor 二进制反汇编，原厂 ColorOS 17 中是否存在 4.19 遗留闭源 `.so` 仍硬编码打开 `/dev/ion` 或 `/dev/ashmem` 属于**需验证项**（可在 5.15 真机上通过 `lsof`/SELinux audit 快速实测）。
3. **OPLUS 私有模块对 Rust Binder 的兼容性：** `android17-6.18` 默认提供 Rust Binder，但原厂 ColorOS / `oplus_hans` 冻结机制是否依赖 C Binder 私有 vendor hook 属于**需验证项**。
4. **Find X3 `S6E3HC3` 面板在主线 Linux 6.18 DPU1 上的 DSC 寄存器兼容性：** 社区已验证同平台 OnePlus 8T 的 `AMB655X`（1080×2400），但 Find X3 的 `S6E3HC3`（1440×3216 LTPO DSC CMD）**未找到公开的主线 6.18 实机点亮证据**，属于路线 B 阶段 2 的最大技术未知数。
5. **部分非核心内核 API 的精确首次 commit SHA：** 对于跨 6.0–6.18 多次增量重构的子系统（如 `nvmem_layout`、GenPD `syscore`、ASoC DAPM、`drm_atomic` 多轮重构），已在 `API_BREAKAGE_MATRIX.tsv` 中明确标为 `需验证`，需在真正启动对应子系统编译时以 6.18 头文件为准精确核对。

### 10.2 仍待决策的开放问题

1. **设备最终定位：** OPPO Find X3 是继续作为 **日常可用的 Android 17 / ColorOS 手机**（对应路线 C），还是转向 **纯 Linux（postmarketOS / Armbian）研究终端**（对应路线 B），抑或愿意彻底放弃原厂 ColorOS 改走 **全开源自编 AOSP 17 ROM**（才具备参考 `redwood-6.18` 的前提）？
2. **多机型资源分配：** 是否优先将已验证的 5.15 统一架构推进到 OnePlus 8T (`kebab`) 等 4 款同平台机型（高确定性产出），而不是把数月精力投入到单机 6.18 Android 移植？
3. **分区红线授权：** 未来若尝试路线 B（纯 Linux）或任何突破 96 MiB `boot` 上限的实验，是否允许启用独立 Linux 分区或定制 `dtbo`（当前安全策略禁止未审批改动 `dtbo`/`super`）？

---

*全部引用来源 URL 与访问日期明细见同目录 [`SOURCES.md`](/home/bruce/kernel_build/fx3_device_analysis/kernel-6.18-migration-20261207/SOURCES.md)；逐项 API/ABI 破坏矩阵见 [`API_BREAKAGE_MATRIX.tsv`](/home/bruce/kernel_build/fx3_device_analysis/kernel-6.18-migration-20261207/API_BREAKAGE_MATRIX.tsv)。*
