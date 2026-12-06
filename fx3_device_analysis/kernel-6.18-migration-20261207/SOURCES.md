# 参考来源清单（SOURCES）

- **统一访问与核查日期：** `2026-12-07`
- **来源分级：** 官方来源（kernel.org、LWN、KernelNewbies、AOSP / source.android.com、CodeLinaro、Linux 邮件列表、Freedesktop）优先；社区实践/辅助来源单独分组并明确标注。

---

## 一、Linux 6.18 发布、LTS 状态、架构与工具链（官方及核心社区源）

| # | URL | 访问日期 | 来源类型 | 支撑的具体结论 |
|---|---|---|---|---|
| 1 | https://www.kernel.org/category/releases.html | 2026-12-07 | 官方（kernel.org） | 核实 Linux 6.18 于 2025-11-30 发布、已被确立为 Longterm（LTS）版本，维护者为 Greg KH & Sasha Levin，预计 EOL 为 Dec, 2028。 |
| 2 | https://kernel.org/finger_banner | 2026-12-07 | 官方（kernel.org） | 核实截至 2026-12-07，6.18 最新点版本为 `6.18.67`（6.12.121 / 6.6.164），而 `5.15` 已在 `5.15.227` 进入上游 EOL。 |
| 3 | https://lwn.net/Articles/1048823/ | 2026-12-07 | 核心社区（LWN） | Linus Torvalds 发布 Linux 6.18 正式版公告邮件（2025-11-30）。 |
| 4 | https://lwn.net/Articles/1048703/ | 2026-12-07 | 核心社区（LWN） | 汇总 Linux 6.18 标志性变更：Rust Binder 驱动、Slab Sheaves、命名空间文件句柄、BPF 程序签名等。 |
| 5 | https://lwn.net/Articles/1041004/ | 2026-12-07 | 核心社区（LWN） | 证实 Linux 6.18 合并窗口正式合入 Google 的 Rust Binder 驱动，且 C 实现短期内保留以对比兼容性。 |
| 6 | https://kernelnewbies.org/Linux_6.18 | 2026-12-07 | 核心社区（KernelNewbies） | 佐证 Linux 6.18 发布日期及 slab 内存分配、swap、网络栈与 BPF 签名等主要特性。 |
| 7 | https://kernelnewbies.org/Linux_6.6 | 2026-12-07 | 核心社区（KernelNewbies） | 核实 Linux 6.6 引入 EEVDF 调度器以取代传统 CFS 调度算法。 |
| 8 | https://kernelnewbies.org/Linux_6.12 | 2026-12-07 | 核心社区（KernelNewbies） | 核实 Linux 6.12 完成 EEVDF 全面切换并合入基于 BPF 的 `sched_ext` 可扩展调度类。 |
| 9 | https://docs.kernel.org/6.12/scheduler/sched-eevdf.html | 2026-12-07 | 官方文档（kernel.org） | 说明 EEVDF 调度机制（lag/virtual deadline）及其取代 CFS 后的行为差异。 |
| 10 | https://kernelnewbies.org/Linux_6.8 | 2026-12-07 | 核心社区（KernelNewbies） | 核实 Linux 6.8 正式移除 SLAB 分配器并推进 folio 转换。 |
| 11 | https://docs.kernel.org/6.18/process/changes.html | 2026-12-07 | 官方文档（kernel.org） | 核实 Linux 6.18 最低编译工具链版本：GCC 8.1、Clang/LLVM 15.0.0、Rust 1.78.0（可选）、bindgen 0.65.1（可选）、binutils 2.30、pahole 1.16、make 4.0。 |
| 12 | https://docs.kernel.org/6.18/kbuild/llvm.html | 2026-12-07 | 官方文档（kernel.org） | 核实 `make LLVM=1 ARCH=arm64` 对应的全套 LLVM/LLD 工具变量定义。 |
| 13 | https://docs.kernel.org/6.18/devicetree/bindings/writing-schema.html | 2026-12-07 | 官方文档（kernel.org） | 核实 Linux 6.18 的 `make dtbs_check` 与 `dtschema`/`yamllint` 校验流程。 |
| 14 | https://docs.kernel.org/6.18/process/maintainer-soc-clean-dts.html | 2026-12-07 | 官方文档（kernel.org） | 核实 SoC 平台 `make dtbs_check W=1` 零新增告警的合规要求。 |

---

## 二、Android ACK / GKI 6.18、KMI、DDK 与安全规范（AOSP 官方源）

| # | URL | 访问日期 | 来源类型 | 支撑的具体结论 |
|---|---|---|---|---|
| 15 | https://android.googlesource.com/kernel/common/+log/refs/heads/android17-6.18 | 2026-12-07 | 官方（AOSP Git） | 核实 AOSP `kernel/common` 已存在并活跃维护 `android17-6.18` 分支。 |
| 16 | https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r21/bazel/constants.scl | 2026-12-07 | 官方（AOSP Git） | 核实 `android17-6.18` 锁定 `KMI_GENERATION=5`、`CLANG_VERSION="r584948c"`、`RUSTC_VERSION="1.91.1.p3"`。 |
| 17 | https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18.32_r00 | 2026-12-07 | 官方（AOSP Git） | 核实 `android17-6.18-lts` 同步机制，以及分支内包含 `oplus` 符号表、`sched_ext` vendor hook 与 `rust_binder`。 |
| 18 | https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r17 | 2026-12-07 | 官方（AOSP Git） | 核实 `android17-6.18` 中 `drivers/android/binder/thread.rs`（Rust Binder）已被正式纳入 GKI。 |
| 19 | https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-09_r12 | 2026-12-07 | 官方（AOSP Git） | 核实 `android17-6.18` 季度/月度 GKI 构建发布产物持续更新。 |
| 20 | https://source.android.com/docs/core/architecture/kernel/gki-android17-6_18-release-builds | 2026-12-07 | 官方（AOSP Docs） | 核实 `android17-6.18` 官方 GKI 发布制品清单及 6 个月 respin 规则。 |
| 21 | https://source.android.com/docs/core/architecture/kernel/gki-releases | 2026-12-07 | 官方（AOSP Docs） | 核实 `a17-6.18*` 支持 16 KB 页大小与季度发布节奏，同时证实 `a13-5.15` / `a14-5.15` 仍维护至 2027-12（支撑路线 C）。 |
| 22 | https://source.android.com/docs/core/architecture/kernel/stable-kmi | 2026-12-07 | 官方（AOSP Docs） | 核实 KMI 仅在同一 Android/LTS 分支内冻结稳定，跨分支（5.15→6.18）不提供任何 ABI 兼容，且 vendor 模块只能调用 KMI allowlist 符号。 |
| 23 | https://source.android.com/docs/core/architecture/kernel/abi-monitor | 2026-12-07 | 官方（AOSP Docs） | 核实 Android 16+ 符号列表迁至 `gki/{ARCH}/symbols/*`，采用 STG 替代 `libabigail`，并说明 `ANDROID_KABI_RESERVE` 与 `gendwarfksyms` 协同保持 CRC 稳定。 |
| 24 | https://source.android.com/docs/core/architecture/kernel/howto-abi-monitor | 2026-12-07 | 官方（AOSP Docs） | 核实 Kleaf 命令 `tools/bazel run //common:kernel_aarch64_abi_dist` 与 `gki/aarch64/abi.stg` 比对流程。 |
| 25 | https://android.googlesource.com/kernel/common/+/refs/tags/android17-6.18-2026-06_r78/include/linux/android_kabi.h | 2026-12-07 | 官方（AOSP Git） | 核实 `android17-6.18` 中 `ANDROID_KABI_RESERVE` / `ANDROID_KABI_USE` 宏定义与冻结前后使用规范。 |
| 26 | https://source.android.com/docs/core/architecture/kernel/loadable-kernel-modules | 2026-12-07 | 官方（AOSP Docs） | 核实 GKI vendor 模块不支持单独签名（须 `# CONFIG_MODULE_SIG_ALL is not set`），`CONFIG_MODULE_SIG_ALL=y` 仅用于 Google 的 GKI 模块。 |
| 27 | https://source.android.com/docs/core/architecture/kernel/convert-or-add | 2026-12-07 | 官方（AOSP Docs） | 核实 `android17-6.18` 起 GKI 模块清单移至 `common/bazel/modules_private.bzl`（`android16-6.12` 及更早为 `common/modules.bzl`）。 |
| 28 | https://source.android.com/docs/core/architecture/partitions/gki-partitions | 2026-12-07 | 官方（AOSP Docs） | 核实 Android 13+ GKI 设备要求独立 `system_dlkm` 动态分区（对比 Find X3 缺少 `system_dlkm`/`vendor_boot` 的现实冲突）。 |
| 29 | https://source.android.com/docs/security/test/kcfi | 2026-12-07 | 官方（AOSP Docs） | 核实 Android GKI 在 Linux ≤ 6.0 使用 LTO-based Clang CFI，自 Linux 6.1 起全面转向 Clang KCFI。 |
| 30 | https://android.googlesource.com/kernel/build/+/refs/heads/main-kernel/kleaf/docs/kleaf.md | 2026-12-07 | 官方（AOSP Git） | 核实 Kleaf `kernel_build()` 与 `ddk_module()` 是 Android 内核与外部模块的标准构建规则。 |
| 31 | https://android.googlesource.com/kernel/build/+/main/kleaf/impl/ddk/ddk_module.bzl | 2026-12-07 | 官方（AOSP Git） | 核实 `ddk_module()` 规则定义及参数（含 `crate_root`、`generate_btf`、`kconfig`/`defconfig` 等）。 |
| 32 | https://android.googlesource.com/kernel/build/+/refs/heads/main/kleaf/docs/ddk/common_headers.md | 2026-12-07 | 官方（AOSP Git） | 核实 Android 16+ 的 `ddk_module` 已隐式包含 `//common:all_headers_aarch64`。 |

---

## 三、Qualcomm BSP 生命周期、SM8250 主线与 GPU/KGSL 对立

| # | URL | 访问日期 | 来源类型 | 支撑的具体结论 |
|---|---|---|---|---|
| 33 | https://git.codelinaro.org/clo/kernel-platform-2-0-os/kernel/msm-5.15/-/blob/KERNEL.PLATFORM.2.0.r11-02200-kernel.0/build.config.msm.kona | 2026-12-07 | 官方（CodeLinaro） | 核实 `KERNEL.PLATFORM.2.0` (`msm-5.15`) 包含公开的 `build.config.msm.kona` 目标。 |
| 34 | https://git.codelinaro.org/clo/la/kernel/msm-5.15/-/blob/kernel.lnx.5.15.r26-rel/build.config.msm.kona | 2026-12-07 | 官方（CodeLinaro） | 进一步证实 `kona` 在 Qualcomm 公开 downstream BSP 中的最后支持分支为 `msm-5.15`。 |
| 35 | https://git.codelinaro.org/clo/la/kernel/qcom/-/tags?page=4 | 2026-12-07 | 官方（CodeLinaro） | 核实 `KERNEL.PLATFORM.3.x` 对应 `kernel.lnx.6.1.*`、`KERNEL.PLATFORM.4.x` 对应 `kernel.lnx.6.6.*`，均未见 `kona` 目标。 |
| 36 | https://git.codelinaro.org/clo/la/kernel/common/-/tags | 2026-12-07 | 官方（CodeLinaro） | 核实 `KERNEL.PLATFORM.5.0` 对应 `android16-6.12`；未见公开 `KERNEL.PLATFORM.6.0` 或 6.18 `kona` BSP 标签。 |
| 37 | https://git.codelinaro.org/clo/la/kernel/msm/-/branches | 2026-12-07 | 官方（CodeLinaro） | 核实 CodeLinaro 仅镜像了 `aosp-common/android17-6.18`，未见公开 6.18 Qualcomm downstream SoC 分支。 |
| 38 | https://git.codelinaro.org/clo/la/kernel/qcom/-/commit/3c1f31518edb7b094b9b9285287ba49a5c9196d8 | 2026-12-07 | 官方（CodeLinaro） | 核实 6.6+ 系统休眠恢复 `resume_noirq` 阶段 GDSC 上下电行为变化对 Qualcomm GPU `gx_gdsc` 的影响。 |
| 39 | https://indico.freedesktop.org/event/4/contributions/198/attachments/128/188/XDC_2023_Lucas_Fryzek_Freedreno_on_Android.pdf | 2026-12-07 | 核心社区（XDC/Freedesktop） | 核实 Qualcomm 闭源用户态驱动绑定 KGSL 与私有 Gralloc，与上游 `msm` DRM 存在根本接口分歧。 |
| 40 | https://lkml.iu.edu/2610.1/18194.html | 2026-12-07 | 邮件列表（LKML） | 核实上游 `arch/arm64/boot/dts/qcom/sm8250-oneplus-common.dtsi` 结构（`sm8250.dtsi` + `pm8150/b/l` + `simple-framebuffer` 等）。 |
| 41 | https://www.spinics.net/lists/dri-devel/msg451143.html | 2026-12-07 | 邮件列表（dri-devel） | 核实 OnePlus 8T (`kebab`, SM8250) 主线 DTS 覆盖 USB/UFS/触控/面板/WiFi/BT，为路线 B 提供同平台参考。 |
| 42 | https://repology.org/project/linux-postmarketos-qcom-sm8250/versions | 2026-12-07 | 社区发行版（postmarketOS） | 核实 postmarketOS `linux-postmarketos-qcom-sm8250` 已持续跟进至 6.12/6.17/7.2 主线内核，验证 SM8250 主线生态成熟度。 |

---

## 四、5.15 → 6.18 API / ABI 破坏上游提交与文档

| # | URL | 访问日期 | 来源类型 | 支撑的具体结论 |
|---|---|---|---|---|
| 43 | https://lists.openwall.net/linux-kernel/2024/06/05/623 | 2026-12-07 | 邮件列表（LKML） | 核实 commit `0edb555a65d1`（Linux 6.11）将 `platform_driver::remove()` 返回值改为 `void`。 |
| 44 | https://docs.kernel.org/6.12/driver-api/driver-model/platform.html | 2026-12-07 | 官方文档（kernel.org） | 核实 6.12+ `struct platform_driver` 中 `void (*remove)(struct platform_device *)` 最终原型。 |
| 45 | https://github.com/torvalds/linux/commit/5eb1e6e459cfa025f79c43014f66ff62a55542f1 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 commit `5eb1e6e459cf`（Linux 6.6）彻底移除 `i2c_driver::probe_new()`。 |
| 46 | https://github.com/torvalds/linux/commit/ed5c2f5fd10dda07263f79f338a512c0f49f76f5 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 commit `ed5c2f5fd10d`（Linux 6.1）将 `i2c_driver::remove()` 改为返回 `void`。 |
| 47 | https://git.yoctoproject.org/linux-yocto/log/drivers/iio/potentiometer | 2026-12-07 | 官方上游记录（Yocto Git） | 核实 Linux 5.18 `spi: make remove callback a void function` 变更。 |
| 48 | https://lkml.indiana.edu/hypermail/linux/kernel/2303.1/07656.html | 2026-12-07 | 邮件列表（LKML） | 核实 Linux 6.4 从 `class_create()` 移除 `struct module *owner` 参数。 |
| 49 | https://github.com/torvalds/linux/commit/556eb8b79190151506187bf0b16dda423c34d9a8 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 `driver-core-6.4-rc1` 将 `struct class`/`struct bus_type` 及相关回调参数常量化（`const *`）。 |
| 50 | https://github.com/torvalds/linux/commit/57f22c8dab6b266ae36b89b073a4a33dea71e762 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 `strlcpy-removal-v6.8-rc1`（含 commit `d26270061ae6`）在 Linux 6.8 彻底删除 `strlcpy()`。 |
| 51 | https://github.com/stancheff/linux/commit/40fc56ee608cdb20022c225ac6f1e4b7ba63f8f1 | 2026-12-07 | 上游提交镜像 | 核实 commit `40fc56ee608c`（Linux 6.3）移除 `of_get_gpio[_flags]()` 与 `of_get_named_gpio_flags()`。 |
| 52 | https://kernel.org/doc/html/v6.18/driver-api/gpio/index.html | 2026-12-07 | 官方文档（kernel.org） | 核实 Linux 6.17/6.18 中 `struct gpio_chip::set()` 与 `set_multiple()` 返回类型已改为 `int`。 |
| 53 | https://lwn.net/Articles/1012781/ | 2026-12-07 | 核心社区（LWN） | 核实 2025 年 GPIO `set()` 返回值迁移背景与驱动改造方向。 |
| 54 | https://lists.infradead.org/pipermail/linux-arm-kernel/2022-April/736738.html | 2026-12-07 | 邮件列表（linux-arm-kernel） | 核实 Linux 5.18 引入 `IRQCHIP_IMMUTABLE` 不可变 `irq_chip` 机制。 |
| 55 | https://lkml.iu.edu/hypermail/linux/kernel/2207.0/00230.html | 2026-12-07 | 邮件列表（LKML） | 核实 Linux 6.0 引入 `dev_pm_opp_set_config()` 取代旧 `dev_pm_opp_set_regulators()` 等接口。 |
| 56 | https://github.com/torvalds/linux/blob/master/include/linux/pm_opp.h | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 `struct dev_pm_opp_config` 与 `dev_pm_opp_set_config()` 的完整定义。 |
| 57 | https://lore.jethome.com/lkml/?t=20220705074640 | 2026-12-07 | 邮件列表镜像（LKML） | 核实 Qualcomm interconnect 驱动引入 `icc_sync_state` 机制。 |
| 58 | https://lkml.iu.edu/hypermail/linux/kernel/2201.2/01265.html | 2026-12-07 | 邮件列表（LKML） | 核实 Linux 5.17 引入 `DEFINE_SIMPLE_DEV_PM_OPS` / `DEFINE_RUNTIME_DEV_PM_OPS` 并废弃旧 PM 宏。 |
| 59 | https://lists.freedesktop.org/archives/dri-devel/2025-July/513188.html | 2026-12-07 | 邮件列表（dri-devel） | 核实 Linux 6.17 commit `81112eaac5` 为 `drm_mode_config_funcs::fb_create()` 新增 `const struct drm_format_info *info` 参数。 |
| 60 | https://lists.freedesktop.org/archives/dri-devel/2025-July/517499.html | 2026-12-07 | 邮件列表（dri-devel） | 核实 Linux 6.16/6.17 将 `drm_bridge` 与 `drm_panel` 全面切向引用计数分配（`devm_drm_bridge_alloc()` / `devm_drm_panel_alloc()`）。 |
| 61 | https://lists.freedesktop.org/archives/dri-devel/2025-March/498427.html | 2026-12-07 | 邮件列表（dri-devel） | 核实 `__devm_drm_panel_alloc()` 辅助接口实现细节。 |
| 62 | https://lwn.net/Articles/929424/ | 2026-12-07 | 核心社区（LWN） | 核实 Linux 6.5 从 `get_user_pages()` / `get_user_pages_remote()` 移除 `vmas` 参数（commit `ca5e863233e8`）。 |
| 63 | https://www.kernel.org/pub/linux/kernel/v6.x/ChangeLog-6.7 | 2026-12-07 | 官方（kernel.org） | 核实 Linux 6.7 引入动态 `shrinker_alloc()` 及 per-VMA lock 演进。 |
| 64 | https://docs.kernel.org/6.6/mm/highmem.html | 2026-12-07 | 官方文档（kernel.org） | 核实 `kmap_atomic()` 已废弃，要求统一迁移至 `kmap_local_page()` / `kmap_local_folio()`。 |
| 65 | https://github.com/torvalds/linux/commit/721412ed3d819e767cac2b06646bf03aa158aaec | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 commit `721412ed3d81`（Linux 5.18）彻底移除 `drivers/staging/android/ashmem.c`。 |
| 66 | https://www.spinics.net/lists/linux-driver-devel/msg139178.html | 2026-12-07 | 邮件列表（linux-driver-devel） | 核实 ION 驱动在 Linux 5.11 被彻底移除，由 `dma-buf heaps` 取代。 |
| 67 | https://github.com/archlinux/linux/commit/7938f4218168ae9fc4bdddb15976f9ebbae41999 | 2026-12-07 | 上游提交镜像 | 核实 commit `7938f4218168`（Linux 5.18）将 `struct dma_buf_map` 全局重命名为 `struct iosys_map`。 |
| 68 | https://lwn.net/Articles/888736/ | 2026-12-07 | 核心社区（LWN） | 核实 Linux 5.18 合并窗口彻底删除残余 `set_fs()` 基础设施。 |
| 69 | https://github.com/torvalds/linux/commit/05e6295f7b5e05f09e369a3eb2882ec5b40fff20 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 Linux 6.3 `fs.idmapped.v6.3` 将 VFS/inode 接口参数统一转换为 `struct mnt_idmap *`。 |
| 70 | https://github.com/torvalds/linux/commit/910202f00a435c56cf000bc6d45ecaabac4dd598 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 Linux 6.9 `vfs-6.9.super` 用 `bdev_file_open_by_path()`（返回 `struct file *`）取代 `bdev_open_by_path()` / `blkdev_get_by_path()`。 |
| 71 | https://github.com/xuemanyi/linux-6.1.y/commit/27e32cd23fed1ab88098897897dcb9ec2bdba4de | 2026-12-07 | 上游提交镜像 | 核实 commit `27e32cd23fed`（Linux 6.9）为 `blk_mq_alloc_disk()` 引入 `struct queue_limits` 参数。 |
| 72 | https://lwn.net/Articles/966542/ | 2026-12-07 | 核心社区（LWN） | 核实 Linux 6.9/6.10 SCSI/块层全面向原子化 `queue_limits` 迁移。 |
| 73 | https://www.spinics.net/lists/linux-scsi/msg173103.html | 2026-12-07 | 邮件列表（linux-scsi） | 核实 Linux 5.19 拆分 `ufshcd.h` 并重构 UFS 驱动目录结构。 |
| 74 | https://github.com/torvalds/linux/commit/41cb08555c4164996d67c78b3bf1c658075b75f1 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 commit `41cb08555c41`（Linux 6.16）将 `from_timer()` 全面重命名为 `timer_container_of()`。 |
| 75 | https://lwn.net/Articles/1017426/ | 2026-12-07 | 核心社区（LWN） | 核实 Linux 6.15/6.16 定时器 API 命名空间清理（`timer_delete[_sync]` 取代 `del_timer[_sync]`）。 |
| 76 | https://lkml.iu.edu/hypermail/linux/kernel/2306.3/06542.html | 2026-12-07 | 邮件列表（LKML） | 核实 Linux 6.5 起对 `flush_scheduled_work()` / 刷新全局 workqueue 发出编译与运行时警告。 |
| 77 | https://lists.buildroot.org/pipermail/buildroot/2026-January/793986.html | 2026-12-07 | 邮件列表（Buildroot） | 核实 commit `b74947b4f6ff`（Linux 6.17）为 `cfg80211_ops` 增加 `radio_idx` 参数，以及 `a55893133830` 移除 `devm_gpio_request()`。 |
| 78 | https://github.com/torvalds/linux/blob/master/drivers/net/wireless/marvell/mwifiex/cfg80211.c | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 6.18 中 `set_wiphy_params`/`set_tx_power`/`get_tx_power` 含 `int radio_idx` 与 `unsigned int link_id` 的最新原型。 |
| 79 | https://github.com/torvalds/linux/commit/cdd30ebb1b9f36159d66f088b61aee264e649d7a | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 commit `cdd30ebb1b9f`（Linux 6.13）强制要求 `EXPORT_SYMBOL_NS()` / `MODULE_IMPORT_NS()` 使用字符串字面量。 |
| 80 | https://docs.kernel.org/6.13/core-api/symbol-namespaces.html | 2026-12-07 | 官方文档（kernel.org） | 核实 Linux 6.13+ 符号命名空间字符串语法规范。 |
| 81 | https://github.com/torvalds/linux/commit/865dad2022c52ac6c5c9a87c5cec78a69f633fb6 | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 `kcfi-v6.1-rc1`（Linux 6.1）用 KCFI 取代旧 LTO-based Clang CFI 并移除 `__cficanonical`/`function_nocfi`。 |
| 82 | https://lwn.net/Articles/907639/ | 2026-12-07 | 核心社区（LWN） | 核实 KCFI 设计细节（不依赖 LTO、使用 `__kcfi_typeid_*` 类型标识符）。 |
| 83 | https://docs.kernel.org/6.14/kbuild/gendwarfksyms.html | 2026-12-07 | 官方文档（kernel.org） | 核实 Linux 6.14 引入 `gendwarfksyms` 基于 DWARF 调试信息计算 `CONFIG_MODVERSIONS` CRC 以支持 Rust。 |
| 84 | https://github.com/torvalds/linux/commit/e966ad0edd0056c7491b8f23992c11734ab61ddf | 2026-12-07 | 官方上游镜像（torvalds/linux） | 核实 commit `e966ad0edd00`（Linux 6.15）从 Kbuild 彻底移除 `EXTRA_CFLAGS` / `EXTRA_*FLAGS`。 |

---

## 五、社区实践与辅助参考（非官方，已标注边界）

| # | URL | 访问日期 | 来源类型 | 支撑的具体结论 |
|---|---|---|---|---|
| 85 | https://github.com/suvojeet-sengupta/redwood-6.18-kernel | 2026-12-07 | 社区项目（辅助参考） | 展示 SM7325 (`redwood`) 社区将 6.12 CLO techpack 前移至 `android17-6.18.66` 并在开源 PixelOS 17/AOSPA 上运行的工程规模（注：非 SM8250、非原厂 ColorOS）。 |
| 86 | https://github.com/suvojeet-sengupta/redwood-6.18-modules | 2026-12-07 | 社区项目（辅助参考） | 佐证高通平台在 6.18 上维持 Android 完整闭源 HAL 需移植 73 个 OOT techpack 模块（总计 311 个模块），验证路线 A 的高昂工作量。 |
| 87 | https://github.com/rpmfusion/nvidia-390xx-kmod/blob/f44/nvidia-390xx-kmod.spec | 2026-12-07 | 社区驱动适配（辅助参考） | 佐证外部驱动在 Linux 6.3 (`vm_flags_set`) 与 6.5 (`get_user_pages` 移除 `vmas`) 上的典型编译破坏。 |
| 88 | https://askubuntu.com/questions/1567827/nvidia-390-157-driver-fails-to-compile-on-kernel-6-8-geforce-gt-710 | 2026-12-07 | 社区问答（辅助参考） | 辅助佐证 Linux 6.3+ `vma->vm_flags` 只读化需替换为 `vm_flags_set()` / `vm_flags_clear()`。 |
| 89 | https://wiki.androidperformance.com/part4-system/ch19-oem/02-soc-differences.html | 2026-12-07 | 技术文章（辅助参考） | 辅助说明 `android17-6.18-2026-06_r6` 中 EEVDF + EAS + `trace_android_rvh_select_task_rq_fair` vendor hook 与 `sched_ext` 的并存架构。 |

---

## 六、本地只读核查仓库文件

| 文件路径 | 核查内容 |
|---|---|
| `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/REPORT.md` | Find X3 `boot-19` 实机验证状态、镜像尺寸 `99,954,688` B、余量 `708,608` B 与剩余 6 项收尾清单。 |
| `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/boot19/validation.json` | 8 项离线验证门禁与模块严格 CFI / CRC 校验结果。 |
| `/home/bruce/kernel_build/fx3_device_analysis/DTS_STRATEGY.md` | 下游 `kona*.dtsi` vs 上游 `sm8250.dtsi` 兼容性审计及 187 个 DTBO label 依赖结论。 |
| `/home/bruce/kernel_build/fx3_device_analysis/DTBO_REQUIRED_LABEL_MAP.tsv` | 原厂 `dtbo.0` 187 个 `__fixups__` label 全量清单。 |
| `/home/bruce/kernel_build/fx3_device_analysis/bringup-20261207/SM8250_UNIFIED_PORTING_ARCHITECTURE.md` | 5 款 SM8250 机型硬件矩阵与 5.15 统一三层架构方案。 |
| `/home/bruce/kernel_build/armbian-oneplus-kebab/README.md` | 同平台 OnePlus 8T 在主线 Linux 6.18.43 上已实机跑通 USB/WiFi(`ath11k_pci`)/fbcon/Adreno 650 的实证记录。 |
