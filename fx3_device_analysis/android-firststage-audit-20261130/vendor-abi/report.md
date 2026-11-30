# Android first-stage vendor ABI/ELF gap matrix（vendor-abi 线）

审计日期：2026-11-30。输出目录：`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-audit-20261130/vendor-abi/`。**本报告只做静态 ABI/ELF 审计；它不是 boot candidate，也不把静态可解析等同于启动验证。**

## 0. 结论摘要（按严重度）

> **配置基线纠正（2026-11-30）：** 下面第 1 条 P0 用的是 GKI-only
> `dist-kernel.config`，不是实际启动配置。实际 merged kona config
> `out/kona-thinlto/msm-kernel/.config`（`1be9c51b...`）已包含
> `SCSI_UFS_QCOM=m`、`PHY_QCOM_UFS=m`、clock/pinctrl/SPMI/MFD/RPMH/SDHCI
> 等平台驱动；因此“UFS host/PHY/clock/pinctrl/PMIC 全缺”对启动基线
> **不成立**。详见 `CONFIG-BASELINE-CORRECTION.md`。第 1 条仅保留为
> GKI-only 诊断，不应作为 UFS P0。真正的 UFS P0 是模块打包/ramdisk。

1. **CONFIRMED / P0（仅 GKI-only 配置）：目标 5.15 dist 配置缺少 Qualcomm 平台启动链路关键驱动**：UFS QCOM glue、QMP/QUSB2 PHY、MSM pinctrl、QCOM clock、RPMh、SPMI PMIC arbiter/MFD/regulator、GENI I2C/SPI、SDHCI MSM 均为 `not set`；stock 启动设备和 fstab 明确依赖 `soc/1d84000.ufshc`。因此即使完全绕过 vendor `.ko` 问题，当前静态配置也不具备可证明的 UFS 启动链。配置证据见第 4 节逐行引用；实际启动后果未经设备验证，故“必然 boot failure”只作 **HYPOTHESIS**。
2. **CONFIRMED / P0：41 个 vendor `.ko` 全部不是 5.15 ABI**：所有模块 `module_layout` import CRC 为 `0xd17e7f2f`，目标为 `0x0222dd63`；所有模块至少有一个版本化 import CRC mismatch；40/41 有目标内核和 vendor 模块都无法解析的缺失符号。唯一无缺失的是 `audio_stub.ko`，但仍有 4 个 CRC mismatch，不能视为二进制兼容。
3. **CONFIRMED：源码树存在 fx3 loader bypass**：`kernel/module.c:1256-1257` 直接 `return 1` 绕过所有 modversion/CRC 检查，`kernel/module.c:1323-1324` 直接接受任意 vermagic。**HYPOTHESIS**：`vmlinux` 中未检出相关错误字符串，符合该 bypass 被 LTO 编译进去的预期；但没有设备运行证据，运行时是否生效为 **UNKNOWN**。该 bypass 只绕过检查，不修复结构体/函数 ABI；误用会造成内核内存损坏或崩溃。
4. **CONFIRMED：符号缺失不会被 fx3 bypass 解决**。高频硬缺口包括 `printk`（39 个模块；5.15 导出名是 `_printk`）、`__stack_chk_guard`（37 个；目标 `CONFIG_STACKPROTECTOR_PER_TASK=y` 不再提供全局 canary）、LL/SC atomics helper（22 个模块；目标启用 LSE）、Qualcomm kmalloc debug 扩展（21 个）以及 Wi-Fi/cfg80211、CNSS/IPA、rmnet/QMI、QSEE/ION/DVB 等 vendor 内核服务。
5. **CONFIRMED：vermagic 结论需要精确表述**。41 个模块完整 vermagic 均为 `4.19.157-perf+ SMP preempt mod_unload modversions aarch64`，与推断目标 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` 不同；但两者空格后的 loader flag 完全相同。未打补丁的 Linux 逻辑在模块带 `__versions` 时忽略第一段内核 release，只比较 flags（`kernel/module.c:1319-1329`），所以 vermagic 本身不是本项目的主要拒绝点；真正的防线是 `module_layout`/符号 CRC 和符号存在性。
6. **CONFIRMED：41 个 `.ko` 均不应标记为 first-stage 必加载**。冻结集合没有 UFS/PHY/PMIC/clock/pinctrl/I2C/SPI/USB/storage/firmware-loader 平台 `.ko`；它们是音频、Wi-Fi、rmnet、DVB/MPQ、诊断/可选外设。first-stage 存储链必须在 kernel built-in/devicetree 层先修复。
7. **UNKNOWN：first-stage init 二进制行为、devicetree runtime binding、固件文件实际内容、fx3 bypass 设备端效果、模块签名/lockdown 组合均未冻结或未验证。**本报告不构成启动证明。

## 1. 输入冻结与目标 ABI 固定

| 项 | 结论 | 证据 |
|---|---|---|
| 输入完整性 | CONFIRMED：`input-sha256.txt` 98 个条目全部 `OK` | `input-freeze-verification.txt`，SHA256 `c90313c1576fdd29abdba2ca407eb59f18194b76f48baf7e29368d01d7e7c82a` |
| 文件计数 | CONFIRMED：`vendor/lib/modules` 共 45 个文件，其中 **41 个 `.ko`** + `modules.alias/dep/load/softdep` 4 个元数据；任务口径“45 个 .ko”与冻结内容不一致，本审计覆盖全部 41 个 `.ko` | `INPUT-FREEZE.md:11-17`；`extraction-summary.json` |
| 设备/构建 | CONFIRMED：PEDM00/OP4E5D，Android 17，stock kernel `4.19.325-perf+ #155` | `provenance.json`；`INPUT-FREEZE.md:19-22` |
| 目标内核 | CONFIRMED：5.15.197，`UTS_RELEASE="5.15.197-o-g5f6c469e916c-dirty"` | `arm_smmu-breadcrumb-20261129/kernel/Makefile:2-5`；`include/generated/utsrelease.h:1` |
| 固定 Module.symvers | CONFIRMED：`/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/kernel/Module.symvers`，8648 行/符号，SHA256 `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` | 本报告所有 CRC/namespace 对比均以它为唯一基准 |
| target module_layout | CONFIRMED：`0x0222dd63` | `Module.symvers` 中 `module_layout` 行 |
| dist config | CONFIRMED：SHA256 `1be3fe4f5035ed8e2aed3d26a5724c1d2312b9dc9472f71944513d8ab20d2177` | `configs/dist-kernel.config` |
| 目标树 .config | CONFIRMED：SHA256 `e06e62fb8721f23e60822d3d1b0a5c5ae9854066ef4bd43fa9ead04b8a027b2c`；与冻结 dist config 有构建环境差异，但本报告引用的关键驱动/loader 项一致 | `arm_smmu.../kernel/.config` |
| 未冻结边界 | CONFIRMED：vendor_boot/first-stage ramdisk binary、逻辑分区镜像、完整 stock dmesg 未冻结 | `INPUT-FREEZE.md:24-30` |

## 2. 方法与判定口径

- 对每个 `.ko` 提取 SHA256、`modinfo` vermagic/license/depends/firmware/signature、`modprobe --dump-modversions` 的版本化 imports/CRC、`nm -u` undefined、`readelf` ELF/sections/symbols，并解析 vendor 模块自身 `__ksymtab`/`__crc_*` 导出。原始证据在 `raw/*.modinfo.txt`、`raw/*.modversions.txt`、`raw/*.nm-u.txt`、`raw/*.symbols.txt`。
- `missing` 的严格含义：**该 undefined symbol 既不在固定的 5.15 `Module.symvers` 中，也不能由冻结集合内另一个 vendor `.ko` 导出**。它不等同于“源码里完全不存在”；有些符号在 5.15 改成 inline wrapper、内部 helper、改名或因 `CONFIG_TRIM_UNUSED_KSYMS=y` 不导出。
- 版本化 import 共 3105 条（含每个模块的 `module_layout`）；undefined symbol 共 3523 条。459 个无 `__versions` 记录的 undefined 均可由 vendor 集合内部导出（跨模块音频/MPQ 依赖），所以未额外增加 missing。
- `CONFIRMED` 只用于静态证据直接支持的事实；`HYPOTHESIS` 用于由静态证据强推但未运行验证的判断；运行时/未采集内容标 `UNKNOWN`。

## 3. 5.15 loader、vermagic、CRC、namespace、签名

### 3.1 目标 loader 配置

证据：`configs/dist-kernel.config:792-817`：

- `CONFIG_MODULES=y`（line 792）
- `# CONFIG_MODULE_FORCE_LOAD is not set`（line 793）
- `CONFIG_MODVERSIONS=y`（line 796）
- `CONFIG_MODULE_SIG=y` 但 `# CONFIG_MODULE_SIG_FORCE is not set`（lines 800-801）
- `# CONFIG_MODULE_ALLOW_MISSING_NAMESPACE_IMPORTS is not set`（line 814）
- `CONFIG_TRIM_UNUSED_KSYMS=y`，whitelist 指向 `abi_symbollist.raw`（lines 816-817）

结论：**CONFIRMED**：目标 ABI 是裁剪后的 GKI/whitelist 导出面，不能由 `System.map` 中存在某符号推断其可被模块解析。

### 3.2 vermagic 精确判定

- CONFIRMED：41/41 完整 vermagic 均为 `4.19.157-perf+ SMP preempt mod_unload modversions aarch64`；完整字符串与目标不同。
- CONFIRMED：41/41 的 loader tail（`SMP preempt mod_unload modversions aarch64`）与目标相同。
- CONFIRMED：未 patch 的逻辑在模块带 CRC 版本表时忽略 release 第一段，只比较 tail；见 `kernel/module.c:1319-1329`。
- UNKNOWN：stock 设备 uname 为 `4.19.325-perf+` 而模块为 `4.19.157-perf+`；冻结输入没有 stock 模块加载日志。由上述规则可知这不构成直接矛盾，但无法据此证明 stock 中每个模块都成功加载。

### 3.3 fx3 patch 与 CRC/module_layout

- CONFIRMED：`kernel/module.c:1256-1257` 在 `check_version()` 开头直接 `return 1`，绕过所有符号 CRC，包括 `module_layout`；`kernel/module.c:1323-1324` 在 `same_magic()` 开头直接 `return 1`。
- CONFIRMED：`module.c` SHA256 `f3062cd8f9843c139e0bd6cd64f632a5b1ca693d5cad0736855399037b65cd32`；`vmlinux` 未检出 `disagrees about version`、`version magic`、`no symbol version` 三个相关字符串。
- HYPOTHESIS：这些字符串被 ThinLTO 死代码消除，符合 bypass 已进入 `vmlinux` 的预期；但静态字符串缺失不是运行时证明，实际设备效果为 UNKNOWN。
- CONFIRMED：即使 bypass 生效，missing symbol 仍在 `find_symbol()` 阶段失败；namespace/GPL 检查也不被这两个 `return 1` 绕过。本次矩阵未发现 namespace block 或 GPL-license block（0 起），主要因为模块 license 均为 GPL 兼容且未引用命名空间符号。

### 3.4 签名

CONFIRMED：vendor 模块均带 stock build-time PKCS#7 签名（例：`raw/lcd.modinfo.txt`），目标配置启用签名但不强制。是否因 lockdown/后续配置变化而变成阻断项为 UNKNOWN；它不是当前矩阵的主缺口。另有静态差异：模块 `sig_hashalgo=sha512`，dist config 选择 `CONFIG_MODULE_SIG_SHA1=y`/`HASH="sha1"`，该差异需在签名策略最终确定后复核。

## 4. first-stage 关键子系统覆盖矩阵

| 序 | 子系统 | 严重度 | 状态 | 判定 | 证据 |
|---:|---|---|---|---|---|
| 1 | UFS host/storage | P0-first-stage-blocking | FAIL_GAP_CONFIRMED | UFS framework 已内置，但 Qualcomm UFS glue 未启用；stock 启动设备是 soc/1d84000.ufshc，且 vendor .ko 集合不提供该驱动。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2029 CONFIG_SCSI_UFSHCD=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2032 CONFIG_SCSI_UFSHCD_PLATFORM=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2035 # CONFIG_SCSI_UFS_QCOM is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:4805 # CONFIG_MMC_SDHCI_MSM is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/fstab.qcom:87`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/stock-getprop.txt:1028` |
| 2 | UFS PHY / QMP PHY | P0-first-stage-blocking | FAIL_GAP_CONFIRMED | 未启用 Qualcomm QMP PHY。devicetree 绑定和运行时 probing 未冻结，故为 UNKNOWN。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5976 # CONFIG_PHY_QCOM_QMP is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5977 # CONFIG_PHY_QCOM_QUSB2 is not set` |
| 3 | clock / pinctrl | P0-first-stage-blocking | FAIL_GAP_CONFIRMED | QCOM clock controller 与 MSM/PMIC pinctrl 均未启用；仅有通用框架/GDSC 片段。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5242 # CONFIG_COMMON_CLK_QCOM is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5241 CONFIG_QCOM_GDSC=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:3015 # CONFIG_PINCTRL_MSM is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:3016 # CONFIG_PINCTRL_QCOM_SPMI_PMIC is not set` |
| 4 | PMIC / regulator / SPMI | P0-first-stage-blocking | FAIL_GAP_CONFIRMED | SPMI PMIC arbiter、SPMI PMIC MFD/regulator 与 RPMh 控制均关闭；静态配置中缺少存储/PHY 电源控制链。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2972 # CONFIG_SPMI_MSM_PMIC_ARB is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:3330 # CONFIG_MFD_SPMI_PMIC is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:3436 # CONFIG_REGULATOR_QCOM_SPMI is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5371 # CONFIG_QCOM_RPMH is not set` |
| 5 | I2C / SPI | P1-platform-peripheral-blocking | FAIL_GAP_CONFIRMED | I2C/SPI core 与 GENI SE core 存在，但 Qualcomm GENI 总线驱动关闭。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2835 CONFIG_I2C=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2889 # CONFIG_I2C_QCOM_GENI is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2923 CONFIG_SPI=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:2946 # CONFIG_SPI_QCOM_GENI is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5366 CONFIG_QCOM_GENI_SE=y` |
| 6 | USB DWC3 / xHCI / PHY | P1-boot-service-gap-not-normal-first-stage-storage | PARTIAL_GAP_CONFIRMED | DWC3/xHCI glue 已内置，但 Qualcomm USB PHY/clock/regulator 依赖缺失；即使 UFS 修复，也可能破坏 adb/recovery USB。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:4540 CONFIG_USB_XHCI_HCD=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:4544 CONFIG_USB_XHCI_PLATFORM=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:4602 CONFIG_USB_DWC3=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:4612 CONFIG_USB_DWC3_QCOM=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5976 # CONFIG_PHY_QCOM_QMP is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:5977 # CONFIG_PHY_QCOM_QUSB2 is not set`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/init.target.rc:204` |
| 7 | firmware loader | P1-userspace-driver-blocking | FRAMEWORK_PRESENT_CONTENT_UNKNOWN | request_firmware 框架存在；firmware 二进制在本冻结中只有清单、未验证内容，目标镜像可用性 UNKNOWN。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:1747 CONFIG_FW_LOADER=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/configs/dist-kernel.config:1750 CONFIG_FW_LOADER_USER_HELPER=y`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/vendor-file-list.txt:46` |
| 8 | vendor .ko set | P2/P4-late-userspace | NO_FIRST_STAGE_VENDOR_KO_CONFIRMED | 全部 41 个 .ko 都是音频/Wi-Fi/rmnet/媒体/诊断外设，不是 UFS/PMIC/clock/pinctrl bootstrap 驱动；本矩阵无一标记为 first-stage 存储必需。 | `/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/vendor/lib/modules/modules.load:1`<br>`/home/bruce/kernel_build/fx3_device_analysis/android-firststage-inputs-20261130/meta/init.target.rc:43` |

补充边界：**CONFIRMED**：`vendor-file-list.txt` 只是文件清单，firmware 二进制未冻结；`fstab.qcom:108-110` 还要求 modem/bluetooth 固件分区挂载。固件是否在目标镜像可用为 UNKNOWN。

## 5. vendor 模块 ABI 总矩阵

### 5.1 聚合结果

| 组 | 模块数 | 缺失符号（按模块去重后累加） | 版本化 CRC mismatch（按 import 次计） | first-stage 判定 |
|---|---:|---:|---:|---|
| audio | 31 | 226 | 1064 | P3，非 first-stage 存储必需 |
| qca Wi-Fi | 2 | 310 | 404 | P2，非 first-stage 存储必需 |
| rmnet | 2 | 53 | 70 | P2，非 first-stage 存储必需 |
| MPQ/DVB | 2 | 43 | 34 | P4，可选 |
| misc（gspca/lcd/llcc/rdbg） | 4 | 17 | 116 | P4，可选/诊断 |
| **合计** | **41** | **649** | **1688** | 无 first-stage 必加载 vendor `.ko` |

关键计数：**CONFIRMED**：唯一缺失符号 278 个；40/41 至少缺 1 个；`audio_stub.ko` 是唯一不缺符号的模块；41/41 有 CRC mismatch；41/41 `module_layout` mismatch；namespace block 0；GPL block 0。

### 5.2 每模块矩阵（按 `modules.load` 顺序）

`缺`为按模块去重后的缺失符号数；`CRC≠`为版本化 import CRC mismatch 数；`vendor解`为可由冻结 vendor 集合解析的符号数（含未版本化跨模块依赖）。

| 序 | 模块 | SHA256前12 | undefined | 缺 | CRC≠ | vendor解 | 缺失样例 | 静态判定 |
|---:|---|---|---:|---:|---:|---:|---|---|
| 1 | `audio_apr.ko` | c82371ce4189… | 51 | 9 | 22 | 5 | `__alloc_workqueue_key`<br>`__ll_sc___cmpxchg_case_mb_4`<br>`__stack_chk_guard`<br>…共9个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 2 | `audio_q6_pdr.ko` | 52aabb654233… | 9 | 4 | 4 | 0 | `get_service_location`<br>`printk`<br>`service_notif_register_notifier`<br>…共4个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 3 | `audio_q6_notifier.ko` | 30d2241dc94e… | 25 | 6 | 10 | 4 | `__stack_chk_guard`<br>`kmalloc_debug_caches`<br>`kmalloc_debug_enable`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 4 | `audio_adsp_loader.ko` | b774b1268a11… | 40 | 6 | 22 | 3 | `__stack_chk_guard`<br>`printk`<br>`subsystem_get`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 5 | `audio_q6.ko` | f76e8968de32… | 148 | 26 | 71 | 9 | `__ll_sc___cmpxchg_case_mb_4`<br>`__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>…共26个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 6 | `audio_usf.ko` | 2b2058f484b9… | 57 | 7 | 28 | 8 | `__ll_sc___cmpxchg_case_mb_4`<br>`__ll_sc_atomic_add`<br>`__ll_sc_atomic_sub`<br>…共7个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 7 | `audio_pinctrl_wcd.ko` | f212106b1c0f… | 21 | 1 | 19 | 0 | `__stack_chk_guard` | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 8 | `audio_pinctrl_lpi.ko` | 8b5b1381eead… | 45 | 4 | 28 | 8 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共4个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 9 | `audio_swr.ko` | 87739c22a143… | 40 | 4 | 31 | 0 | `__stack_chk_guard`<br>`kmalloc_debug_caches`<br>`kmalloc_debug_enable`<br>…共4个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 10 | `audio_wcd_core.ko` | 7a143ca4e55a… | 50 | 5 | 36 | 0 | `__stack_chk_guard`<br>`irq_create_mapping`<br>`irq_find_mapping`<br>…共5个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 11 | `audio_swr_ctrl.ko` | ab6be482ce55… | 84 | 12 | 40 | 14 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共12个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 12 | `audio_wsa881x.ko` | 8dce52a50158… | 65 | 6 | 35 | 12 | `__ll_sc___cmpxchg_case_mb_4`<br>`__stack_chk_guard`<br>`printk`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 13 | `audio_platform.ko` | 8c6ece46ab43… | 386 | 18 | 80 | 263 | `__ll_sc___cmpxchg_case_mb_4`<br>`__ll_sc___cmpxchg_case_mb_8`<br>`__ll_sc_atomic64_andnot`<br>…共18个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 14 | `audio_hdmi.ko` | f3cbf9c2e65d… | 24 | 6 | 15 | 0 | `__stack_chk_guard`<br>`kmalloc_debug_caches`<br>`kmalloc_debug_enable`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 15 | `audio_stub.ko` | 6f4213488d7d… | 4 | 0 | 4 | 0 | — | CONFIRMED 无缺失符号；HYPOTHESIS fx3 bypass 下可解析，但 ABI 高风险 |
| 16 | `audio_wcd9xxx.ko` | aba4adc1a07c… | 75 | 14 | 44 | 3 | `__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>`arch_setup_dma_ops`<br>…共14个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 17 | `audio_mbhc.ko` | 418d68400f32… | 46 | 11 | 26 | 0 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_fetch_andnot`<br>`__ll_sc_atomic64_or`<br>…共11个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 18 | `audio_wcd938x.ko` | 64b02613994b… | 100 | 7 | 50 | 35 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共7个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 19 | `audio_wcd938x_slave.ko` | d4084b050a16… | 12 | 3 | 5 | 4 | `__stack_chk_guard`<br>`printk`<br>`usleep_range` | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 20 | `audio_bolero_cdc.ko` | a8efcf31a820… | 63 | 5 | 41 | 5 | `__stack_chk_guard`<br>`printk`<br>`snd_info_create_subdir`<br>…共5个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 21 | `audio_wsa_macro.ko` | c408645f7b8b… | 84 | 6 | 55 | 15 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 22 | `audio_va_macro.ko` | 0f837be41aef… | 106 | 7 | 62 | 22 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共7个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 23 | `audio_rx_macro.ko` | ec4ff001194d… | 86 | 6 | 56 | 14 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 24 | `audio_tx_macro.ko` | 811d37bae20f… | 95 | 7 | 56 | 18 | `__ll_sc_atomic64_andnot`<br>`__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>…共7个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 25 | `audio_native.ko` | 5c0bc6ba8f89… | 94 | 6 | 17 | 56 | `__ll_sc_atomic_add`<br>`__ll_sc_atomic_sub`<br>`__stack_chk_guard`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 26 | `audio_machine_kona.ko` | 48d6eedb18e2… | 95 | 14 | 47 | 21 | `__ll_sc_atomic64_or`<br>`__ll_sc_atomic_add`<br>`__ll_sc_atomic_sub`<br>…共14个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 27 | `audio_snd_event.ko` | 166115850047… | 12 | 3 | 6 | 0 | `kmalloc_debug_caches`<br>`kmalloc_debug_enable`<br>`printk` | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 28 | `gspca_main.ko` | c448d231edb1… | 73 | 6 | 58 | 0 | `__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>`kmalloc_debug_caches`<br>…共6个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 29 | `lcd.ko` | 0280bcb5b12a… | 26 | 7 | 16 | 0 | `__stack_chk_guard`<br>`devres_alloc_node`<br>`fb_register_client`<br>…共7个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 30 | `llcc_perfmon.ko` | 6d5b8c59b1e6… | 24 | 2 | 19 | 0 | `__stack_chk_guard`<br>`printk` | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 31 | `mpq-adapter.ko` | a6d491f592fd… | 28 | 16 | 9 | 0 | `__stack_chk_guard`<br>`dvb_register_adapter`<br>`dvb_ringbuffer_avail`<br>…共16个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 32 | `mpq-dmx-hw-plugin.ko` | 9c067520fd2a… | 82 | 27 | 25 | 16 | `__stack_chk_guard`<br>`dummy_dma_ops`<br>`dvb_dmx_get_pattern`<br>…共27个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 33 | `audio_extend.ko` | d098147ce226… | 16 | 3 | 11 | 0 | `__stack_chk_guard`<br>`printk`<br>`soc_find_component` | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 34 | `audio_max98937.ko` | e5e0788b8e5f… | 71 | 8 | 47 | 8 | `__ll_sc_atomic64_or`<br>`__stack_chk_guard`<br>`filp_open`<br>…共8个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 35 | `audio_tfa98xx-v6.ko` | a0c42d8fa692… | 110 | 7 | 71 | 5 | `__alloc_workqueue_key`<br>`__stack_chk_guard`<br>`get_boot_mode`<br>…共7个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 36 | `audio_ak4376.ko` | 6a14a1fa1109… | 35 | 5 | 25 | 0 | `__stack_chk_guard`<br>`kmalloc_debug_caches`<br>`kmalloc_debug_enable`<br>…共5个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 37 | `qca_cld3_qca6490.ko` | 42a2b60228f2… | 468 | 155 | 202 | 0 | `__alloc_workqueue_key`<br>`__cfg80211_alloc_event_skb`<br>`__cfg80211_alloc_reply_skb`<br>…共155个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 38 | `qca_cld3_qca6390.ko` | bfc021d505d6… | 467 | 155 | 202 | 0 | `__alloc_workqueue_key`<br>`__cfg80211_alloc_event_skb`<br>`__cfg80211_alloc_reply_skb`<br>…共155个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 39 | `rmnet_shs.ko` | 844060fc5768… | 109 | 26 | 50 | 0 | `__alloc_workqueue_key`<br>`__cpu_isolated_mask`<br>`__ll_sc_atomic64_add`<br>…共26个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 40 | `rmnet_perf.ko` | 38370f385a0b… | 64 | 27 | 20 | 0 | `__ll_sc_atomic_add`<br>`__ll_sc_atomic_sub_return`<br>`__stack_chk_guard`<br>…共27个 | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |
| 41 | `rdbg.ko` | 3d9e458b36a6… | 33 | 2 | 23 | 0 | `printk`<br>`qcom_smem_get` | CONFIRMED 缺符号；即使 fx3 CRC/vermagic bypass 生效也不能静态解析 |

完整逐符号证据请使用 `module-matrix.json` 的 `all_symbol_comparison`、`module-matrix.tsv` 和 `missing-symbols-summary.tsv`。

## 6. 缺失符号族与最小含义

| 符号族/原因 | 唯一符号数 | 按模块出现次数合计 |
|---|---:|---:|
| Qualcomm/OEM connectivity 平台服务缺失 | 80 | 160 |
| 目标配置关闭 CFG80211 | 39 | 78 |
| 未分类缺失导出 | 59 | 74 |
| 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 | 11 | 65 |
| Qualcomm kmalloc debug 扩展缺失 | 2 | 42 |
| API 改名/重写：5.15 导出 _printk | 1 | 39 |
| 目标启用逐任务 stack canary，全局 canary 符号消失 | 1 | 37 |
| Qualcomm rmnet/QMI 内核服务缺失 | 28 | 34 |
| DVB core/API 未启用或未导出 | 23 | 27 |
| Qualcomm TrustZone/ION 安全内存基础设施缺失 | 12 | 18 |
| 旧版 PM QoS vendor API 缺失 | 6 | 17 |
| API wrapper 变化 | 1 | 10 |
| DMA coherent helper 仅在内部存在且未导出 | 2 | 10 |
| ASoC API 移除/改名 | 1 | 9 |
| API 改名/重写：5.15 导出 _find_next_bit | 1 | 8 |
| Qualcomm/OEM SSR/ipc-log 服务缺失 | 4 | 5 |
| workqueue API 重构 | 1 | 5 |
| checked refcount 实现/API 缺失 | 2 | 4 |
| API 改名：5.15 导出 kfree_sensitive | 1 | 3 |
| API 变体：目标导出 iounmap | 1 | 2 |
| 目标配置关闭 FB | 2 | 2 |

高频符号（前 24）：

| 符号 | 模块数 | 版本化出现 | 分类 |
|---|---:|---:|---|
| `printk` | 39 | 39 | API 改名/重写：5.15 导出 _printk |
| `__stack_chk_guard` | 37 | 37 | 目标启用逐任务 stack canary，全局 canary 符号消失 |
| `kmalloc_debug_caches` | 21 | 21 | Qualcomm kmalloc debug 扩展缺失 |
| `kmalloc_debug_enable` | 21 | 21 | Qualcomm kmalloc debug 扩展缺失 |
| `__ll_sc_atomic64_or` | 16 | 16 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `__ll_sc_atomic64_andnot` | 12 | 12 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `usleep_range` | 10 | 10 | API wrapper 变化 |
| `__ll_sc_atomic_add` | 9 | 9 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `snd_soc_component_read32` | 9 | 9 | ASoC API 移除/改名 |
| `find_next_bit` | 8 | 8 | API 改名/重写：5.15 导出 _find_next_bit |
| `__ll_sc___cmpxchg_case_mb_4` | 7 | 7 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `__ll_sc_atomic_sub` | 7 | 7 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `dummy_dma_ops` | 6 | 6 | Qualcomm TrustZone/ION 安全内存基础设施缺失 |
| `__alloc_workqueue_key` | 5 | 5 | workqueue API 重构 |
| `dma_alloc_from_dev_coherent` | 5 | 5 | DMA coherent helper 仅在内部存在且未导出 |
| `dma_release_from_dev_coherent` | 5 | 5 | DMA coherent helper 仅在内部存在且未导出 |
| `pm_qos_remove_request` | 5 | 5 | 旧版 PM QoS vendor API 缺失 |
| `__ll_sc_atomic_sub_return` | 4 | 4 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `pm_qos_add_request` | 4 | 4 | 旧版 PM QoS vendor API 缺失 |
| `snd_info_create_subdir` | 4 | 4 | 未分类缺失导出 |
| `__ll_sc_atomic64_fetch_andnot` | 3 | 3 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `__ll_sc_atomic_add_return` | 3 | 3 | 目标启用 ARM64 LSE 原子指令，旧 LL/SC helper 不存在 |
| `kzfree` | 3 | 3 | API 改名：5.15 导出 kfree_sensitive |
| `pm_qos_update_request` | 3 | 3 | 旧版 PM QoS vendor API 缺失 |

重点解读：

- **CONFIRMED**：`printk` 缺失不是普通 trimming 偶然项；目标导出 `_printk`（`Module.symvers`），而 5.15 头文件/宏层与 4.19 二进制命名不同。源码重建会生成正确引用。
- **CONFIRMED**：`__stack_chk_guard` 在目标 `CONFIG_STACKPROTECTOR_PER_TASK=y` 下不编译/导出全局变量；`arch/arm64/kernel/process.c` 中该导出被 `#if defined(CONFIG_STACKPROTECTOR) && !defined(CONFIG_STACKPROTECTOR_PER_TASK)` 条件包住。二进制 shim 会削弱 per-task canary 语义，不是推荐修复。
- **CONFIRMED**：目标 `CONFIG_ARM64_LSE_ATOMICS=y`/`CONFIG_ARM64_USE_LSE_ATOMICS=y`（dist config lines 472-473）， legacy `__ll_sc_*` helper 不在目标导出面。
- **CONFIRMED**：若干 4.19 API 在 5.15 已重命名/内联/重构，例如 `usleep_range` → inline 调 `usleep_range_state`、`kzfree` → `kfree_sensitive`、`find_next_bit` → `_find_next_bit`、`printk` → `_printk`。这些不是逐个手工补 CRC 能解决的问题。
- **CONFIRMED**：`CONFIG_CFG80211 is not set`（dist config line 1591），因此 qca CLD 模块的 cfg80211/wiphy 系列符号全部无导出；同时还依赖 target 中不存在的 CNSS/IPA/Qcom connectivity 服务。
- **UNKNOWN**：部分 Qualcomm/OEM 符号（如 `ipc_log_context_create`、`subsystem_get`、`qseecom_*`、`ion_*`、`rmnet_*` tracepoints）是否应由尚未移植的 downstream vendor kernel 组件提供，超出本冻结输入；不能凭空指定实现。

## 7. modules.load、依赖与 Android first-stage/userspace 兼容性

- CONFIRMED：`modules.load` 共 41 行，顺序为音频栈开头、Wi-Fi/rmnet/rdbg 结尾；前几行并不是依赖拓扑顺序，例如 `audio_apr.ko` 在第 1 行，但其 `modules.dep` 依赖 `audio_q6_notifier/audio_q6_pdr/audio_snd_event`。
- CONFIRMED：`meta/init.target.rc:36-43` 在 `on early-init` 用 `/vendor/bin/modprobe -a -d /vendor/lib/modules ...` 加载音频模块；`modprobe` 可读 `modules.dep` 并处理依赖，因此不能按 `modules.load` 字面顺序断定音频依赖必然失败。
- CONFIRMED：`meta/init.target.rc:198-206` 配置 USB controller `a600000.dwc3` 并用 modprobe 加载 `qca_cld3_qca6390 qca_cld3_qca6490`。
- CONFIRMED：`meta/init.target.rc:60-63` 和 `fstab.qcom:87` 依赖 `/dev/block/platform/soc/1d84000.ufshc`；`stock-getprop.txt:1028-1029` 证实 stock boot device 是该 UFS 节点。
- UNKNOWN：vendor_boot/first-stage init binary 未冻结，无法确认 first-stage 是否、何时以及如何消费 `modules.load`；也无法确认 `modprobe` 失败是否被 init 视为致命。本报告不将这些非存储模块标记为“必须在本阶段可加载”。

## 8. 严重度、owner task 与最小修复建议

| 严重度 | owner task | 缺口 | 最小修复建议 | 是否必须本阶段解决 |
|---|---|---|---|---|
| P0 | VA-PLAT-001 / kernel-platform | UFS QCOM glue、UFS/QMP PHY、clock、pinctrl、RPMh/SPMI/PMIC/regulator、GENI I2C/SPI、SDHCI MSM缺失 | 在 5.15 devicetree + kernel config/source 层恢复平台启动链；先用文本/构建审计闭环，再单独设备验证。不要从 vendor `.ko` 集合寻找这些驱动。 | **是**。这是任何正常 UFS boot 的前置条件。 |
| P0 | VA-LOAD-002 / kernel-core+security | fx3 bypass 消除 CRC/vermagic 防线 | 明确该 patch 仅限实验镜像；最终 boot candidate 应恢复检查，或以逐模块 allowlist/兼容层替代全局 bypass。 | **是（决策层面）**。否则 ABI 错误会被隐藏并转化为运行时损坏。 |
| P0 | VA-COREABI-003 / kernel-platform | `__stack_chk_guard`、LL/SC、printk、API 重命名等硬 ABI 差异 | 用同一 5.15 配置、头文件、工具链和 pinned `Module.symvers` 从源码重建所有需要保留的模块；不推荐二进制补丁。 | 对需要保留的模块是；对 first-stage 存储不是。 |
| P1 | VA-WLAN-004 / connectivity | qca_cld3 需要 cfg80211 + CNSS/IPA/OEM connectivity 服务；当前两项大模块各 155 个缺失、202 个 CRC mismatch | 选择完整移植 connectivity kernel stack（含 CFG80211、CNSS、IPA、平台服务）并源码重建，或本阶段移除/推迟 qca 模块。 | 否；Wi-Fi 不是 first-stage 存储前置。 |
| P1 | VA-NET-005 / modem-network | rmnet_perf/rmnet_shs 依赖 rmnet/QMI/tracepoint/OEM 网络服务 | 先移植 rmnet core/QMI/tracepoint 提供方，再重建 offload 模块；或在首版 boot 中禁用。 | 否。 |
| P2 | VA-AUDIO-006 / vendor-audio | 31 个音频模块合计 226 个缺失、1064 个 CRC mismatch；大量跨模块依赖本身可由 vendor 集合解析 | 音频栈作为整体源码移植/重建；不要只修单个 codec。优先让 platform/Storage boot 成功，再处理音频。 | 否；但 stock userspace 完整功能需要后续解决。 |
| P2 | VA-USB-007 / kernel-platform | DWC3/xHCI built-in，但 QCOM USB PHY/clock/regulator 缺失 | 与 VA-PLAT-001 一起补齐 QMP/QUSB2 PHY、clock/regulator；再用 adb/recovery 场景验证。 | 若本阶段需要 adb/recovery USB 则是；普通 UFS first-stage 不是。 |
| P3/P4 | VA-MISC-008 / vendor-misc | mpq/DVB/QSEE/ION、lcd/FB、gspca、llcc/rdbg 可选模块缺口 | 非首版必需项建议推迟或裁剪；确需功能时按子系统完整移植。 | 否。 |
| P1 | VA-FW-009 / integration-release | firmware loader 框架存在，但固件内容和 vendor_boot init 未冻结 | 追加冻结 vendor_boot/first-stage ramdisk、必要 firmware 哈希/内容或构建配方；否则不能形成 boot candidate。 | 在进入 boot-candidate 阶段前是。 |

## 9. 不应做的事

1. 不要把全部 41 个 vendor 模块列为 first-stage 必须加载；矩阵中 `required_for_firststage_boot=NO`。
2. 不要通过删除 `.modinfo` vermagic、改 CRC、强制 `modprobe -f` 或扩大 fx3 bypass 来“修复”。这会隐藏 ABI 错误。
3. 不要把 `System.map` 中存在的本地/静态/裁剪符号当成模块可解析符号；判定基准是固定 `Module.symvers`。
4. 不要把静态 `audio_stub.ko` 的“符号可解析”解释为模块功能正常或系统可启动。

## 10. UNKNOWN 清单

- vendor_boot/first-stage init binary 如何消费 `modules.load`、如何处理 modprobe 失败：UNKNOWN（输入未冻结，`INPUT-FREEZE.md:28-29`）。
- fx3 bypass 在实际运行内核中是否启用及其运行时后果：UNKNOWN；源码存在为 CONFIRMED，编译进镜像仅为 HYPOTHESIS。
- 目标 devicetree 是否提供替代 Qualcomm UFS/PHY/clock/pinctrl 绑定：UNKNOWN（本次冻结无 devicetree/runtime 证据）；但当前配置中的相应驱动缺失为 CONFIRMED。
- firmware 二进制是否在目标镜像完整可用：UNKNOWN。
- lockdown/secure boot 是否把模块签名升级为硬阻断：UNKNOWN。
- 4.19.157 模块在 stock 4.19.325 系统中实际加载成功率：UNKNOWN；冻结无 stock lsmod/dmesg。

## 11. 产物

| 文件 | SHA256 |
|---|---|
| `module-matrix.tsv` | `8fe8e3cdedd29f59337ad1c0df5f47acd63bba799c15555e9d64d24658c61b07` |
| `module-matrix.json` | `9a85b0e55702450d2aae03e6a281265b8aa30d21fc430b5c708daa64d80459ed` |
| `missing-symbols-summary.tsv` | `faf6be300d2d9780075c295a12aa7853b4e2a9e3c18bfd1cf715fc26e5c3a8a2` |
| `subsystem-coverage.json` | `8b314728eb2f969ae773b31f7a10ee32e5bb4ee290ea174a3b919250883c8c0d` |
| `vendor-modules-extracted.json` | `cfbea7cc6e1bdb3e44476658b75787e8459525c72dea7be6c366b6483ce7ab95` |
| `input-freeze-verification.txt` | `c90313c1576fdd29abdba2ca407eb59f18194b76f48baf7e29368d01d7e7c82a` |

辅助脚本：`extract_vendor_abi.py`、`finalize_matrix.py`、`render_report.py`；逐模块原始证据在 `raw/`。这些产物只写入本输出目录；未修改输入树，未执行设备操作，未执行 git 提交。

## 12. 200 字中文总结

本次静态审计确认：冻结目录实际是 41 个 `.ko` 加 4 个模块元数据，而非 45 个 `.ko`。全部模块面向 4.19 构建，`module_layout` 与 5.15 不匹配且均有 CRC mismatch；40 个还存在缺失符号。当前内核源码虽含 fx3 vermagic/CRC bypass，但 bypass 不解决缺符号，也不能消除 ABI 风险。更严重的是 5.15 配置缺少 Qualcomm UFS、PHY、clock、pinctrl、PMIC/regulator、GENI 等启动链驱动。建议先修复平台内核并源码重建必要模块；音频、Wi-Fi、rmnet 可后置，严禁把本矩阵当作启动验证。
