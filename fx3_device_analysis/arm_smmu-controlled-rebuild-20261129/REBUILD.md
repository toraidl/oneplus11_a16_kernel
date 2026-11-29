# arm_smmu controlled-tree rebuild / ABI 审计报告

日期：2026-11-29（离线主机操作；未访问任何设备）

## 结论

**成功。** 在任务副本的 controlled 树中，使用 frozen controlled kernel 的 `Module.symvers`、clang r450784e、`LLVM=1`、ThinLTO 与 `MODVERSIONS` 重建了 `arm_smmu.ko`。

关键结果：

| 项目 | 结果 |
|---|---|
| 新模块 | `arm_smmu.ko` |
| size | 2,212,456 bytes |
| sha256 | `722aadb679b63cffa2c72b26758153aeb139127c25aa78d4b1763b67236e3ece` |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| imports | 162 = 147 kernel + 15 peer |
| CRC mismatch | 0 |
| untracked imports | 0 |
| `module_layout` | `0x0222dd63` |
| `iommu_dma_get_resv_regions` | 新模块 `0xec17a67f`，与 controlled kernel 完全一致 |

对照 dist 模块：dist 的 162 个 import 中只有 `iommu_dma_get_resv_regions` 不匹配（dist `0xdb7faf5b` vs controlled `0xec17a67f`）；新模块已修正该唯一漂移，其余 import 面保持一致。

## 输入固定事实

- controlled UTS：`5.15.197-o-g5f6c469e916c-dirty`
- controlled `Module.symvers` sha256：`b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f`（8,648 行）
- controlled `vmlinux.symvers` sha256：`88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3`
- peer `Module.symvers` sha256：`925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae`
- controlled `.config` 初始 sha256：`2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a`
- frozen `vmlinux` sha256：`8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0`
- dist `arm_smmu.ko` sha256：`a61f1a041151ad05dffff6bc6c98c4826de280d60b19a6f7973ba2ce43113b32`（2,218,784 bytes）

> 注：peer `Module.symvers` 是完整模块构建输出，含旧 vmlinux CRC。直接传给 modpost 会与 controlled kernel symvers 冲突，因此实际 `KBUILD_EXTRA_SYMBOLS` 使用 `evidence/peer-modules-only.symvers`：保留全部 1,179 个非 vmlinux peer 行；经检查这些行与 controlled kernel 符号无重叠。审计仍使用完整 peer symvers 哈希 `925ddca2...` 作 peer 依据。

## 文件与源码处理

1. 新建任务目录：`/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-controlled-rebuild-20261129/`。
2. 用 `rsync -a --safe-links` 复制 frozen controlled source 到 `kernel/`；未修改原 baseline。`certs/signing_key.pem` 未复制。
3. `--safe-links` 跳过了 controlled 树内 3 个指向外部的绝对 symlink。为能运行 Kconfig，已把其实体化到任务副本：
   - `android/abi_gki_aarch64_oplus_internal`
   - `kernel/oplus_cpu`
   - `drivers/soc/oplus/storage`
4. 将 `msm-kernel/drivers/iommu/arm/arm-smmu/` 的 vendor 源码复制进任务副本同路径。模块对象组成与 dist 相同：
   - `arm-smmu.o`
   - `arm-smmu-impl.o`
   - `arm-smmu-nvidia.o`
   - `arm-smmu-qcom.o`
   - `arm-smmu-qcom-pm.o`
   - `arm-smmu-debug.o`
5. 只复制编译所需 vendor headers，包括：
   - `include/linux/dma-mapping-fast.h`
   - `include/linux/qcom-iommu-util.h`
   - `include/linux/qcom-io-pgtable.h`
   - `include/linux/qcom-dma-mapping.h`
   - `include/linux/io-pgtable-fast.h`
   - `include/linux/adreno-smmu-priv.h`
   - `include/soc/qcom/secure_buffer.h`
   - `include/soc/qcom/msm_tz_smmu.h`
   - `drivers/iommu/iommu-logger.h`
   - `drivers/iommu/qcom-dma-iommu-generic.h`
   - `drivers/iommu/qcom-io-pgtable-alloc.h`
   - 之后为最小编译修复又 overlay 了 `include/linux/io-pgtable.h`

完整清单和逐文件 sha256 在 `evidence/overlay-files.tsv`。

## 配置变更

初始 controlled `.config` 为 `# CONFIG_ARM_SMMU is not set`。手工只设置三项：

```text
CONFIG_ARM_SMMU=m
CONFIG_IOMMU_IO_PGTABLE_FAST=y
CONFIG_QTI_IOMMU_SUPPORT=m
```

后两项不是整包导入 msm defconfig，而是复现 dist 模块 162-import 表面的最小必需项：

- 若无 `QTI_IOMMU_SUPPORT=m`，`iommu_logger_register/unregister` 在 header 中退化为 `static inline`，模块会少 2 个 peer imports；
- 若无 `IOMMU_IO_PGTABLE_FAST=y`，`qcom_dma_iommu_is_ready` 会退化为 `static inline`，模块会少 1 个 peer import，同时 fastmap 语义也与 dist 不同。

`make olddefconfig` 派生出的其余变更为：

```text
CONFIG_QCOM_SCM=m
# CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT is not set
CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y
CONFIG_ARM_SMMU_QCOM=m
```

完整 diff 已保存为 `evidence/config.diff`，内容如下：

```diff
--- controlled.before
+++ config.final
@@ -1812,6 +1812,8 @@
 # CONFIG_ARM_SDE_INTERFACE is not set
 # CONFIG_FIRMWARE_MEMMAP is not set
 # CONFIG_FW_CFG_SYSFS is not set
+CONFIG_QCOM_SCM=m
+# CONFIG_QCOM_SCM_DOWNLOAD_MODE_DEFAULT is not set
 CONFIG_SYSFB=y
 # CONFIG_SYSFB_SIMPLEFB is not set
 # CONFIG_ARM_FFA_TRANSPORT is not set
@@ -5287,6 +5289,7 @@
 CONFIG_IOMMU_IO_PGTABLE=y
 CONFIG_IOMMU_IO_PGTABLE_LPAE=y
 # CONFIG_IOMMU_IO_PGTABLE_LPAE_SELFTEST is not set
+CONFIG_IOMMU_IO_PGTABLE_FAST=y
 CONFIG_IOMMU_IO_PGTABLE_ARMV7S=y
 # CONFIG_IOMMU_IO_PGTABLE_ARMV7S_SELFTEST is not set
 # end of Generic IOMMU Pagetable Support
@@ -5298,7 +5301,10 @@
 CONFIG_OF_IOMMU=y
 CONFIG_IOMMU_DMA=y
 # CONFIG_SUN50I_IOMMU is not set
-# CONFIG_ARM_SMMU is not set
+CONFIG_QTI_IOMMU_SUPPORT=m
+CONFIG_ARM_SMMU=m
+CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y
+CONFIG_ARM_SMMU_QCOM=m
 # CONFIG_ARM_SMMU_V3 is not set
 # CONFIG_QCOM_IOMMU is not set
 # CONFIG_VIRTIO_IOMMU is not set
```

为了识别这两个 vendor 扩展配置，在任务副本的 `drivers/iommu/Kconfig` 中加入了两个最小 Kconfig block；补丁在 `evidence/kconfig-overlay.diff`。

## 失败点与最小修复

### 1. `olddefconfig` 初次失败

确切错误：

```text
init/Kconfig:874: can't open file "kernel/oplus_cpu/sched/Kconfig"
make[1]: *** [scripts/kconfig/Makefile:77: olddefconfig] Error 1
```

原因：`rsync --safe-links` 跳过 controlled 树内指向外部的绝对 symlink。修复：仅把上述 3 个 controlled symlink 目标实体化到任务副本，未修改原树。随后 `olddefconfig`、`syncconfig`、`prepare` 成功。

### 2. `prepare` 重算 kernel release

因为任务副本没有 `.git`，`prepare` 将 release 从 frozen 值重算为 `5.15.197`。这会破坏 vermagic。修复：构建前从 frozen critical artifacts 恢复：

```text
include/config/kernel.release      -> 5.15.197-o-g5f6c469e916c-dirty
include/generated/utsrelease.h     -> #define UTS_RELEASE "5.15.197-o-g5f6c469e916c-dirty"
```

### 3. 第一次编译失败

确切错误（多个对象同一根因）：

```text
arm-smmu.h:450:26: error: field has incomplete type 'enum tz_smmu_device_id'
```

原因：vendor `arm-smmu.h` 依赖 vendor `include/linux/io-pgtable.h` 间接包含 `soc/qcom/msm_tz_smmu.h`。最小修复：overlay vendor `include/linux/io-pgtable.h`。`CONFIG_MSM_TZ_SMMU` 未启用，因此该 header 中 vendor 扩展的 `arm_msm_secure_cfg` union 成员不参与布局；修复只提供枚举定义，不改变本配置的 `struct io_pgtable_cfg` 布局。

## 构建命令

使用 frozen 内核一致的 clang：

```text
Android (8508608, based on r450784e) clang version 14.0.7
```

实际命令（在任务目录变量展开后执行）：

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C kernel \
  M=kernel/drivers/iommu/arm/arm-smmu \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=evidence/peer-modules-only.symvers \
  -j6 V=1 modules
```

完整日志：`logs/07-build-arm_smmu-retry1.log`。

没有生成其它新 `.ko`：`arm_smmu` 是单一复合模块，上述 6 个 object 均链接进同一个 `arm_smmu.ko`。`qcom-scm`、`qcom_iommu_util`、`iommu-logger` 是既有 peer 依赖，本次未重建。

## ABI 审计结果

审计方法：`modprobe --show-modversions` 读取新模块 `__versions`，先查 controlled kernel `Module.symvers`，再查完整 peer `Module.symvers`。完整逐符号表在 `evidence/import-audit-new.tsv`。

| 审计项 | 新模块 |
|---|---:|
| total imports | 162 |
| kernel imports | 147 |
| peer imports | 15 |
| mismatch | 0 |
| untracked | 0 |
| `module_layout` | `0x0222dd63` |
| `iommu_dma_get_resv_regions` | `0xec17a67f` |

dist 对照审计仍显示唯一旧漂移：

```text
iommu_dma_get_resv_regions  dist=0xdb7faf5b  controlled=0xec17a67f
```

新模块与 dist 的 import 符号集合完全相同；new-vs-dist 唯一的 CRC 差异为：

```text
iommu_dma_get_resv_regions  new=0xec17a67f  dist=0xdb7faf5b
```

## section / 符号级对比

完整机器可读结果在 `evidence/section-compare.json` 和 `evidence/symbol-compare.json`。

| section | 新尺寸 | dist 尺寸 | 原始字节对比 | 说明 |
|---|---:|---:|---|---|
| `.text` | 73,908 | 73,908 | **完全相同** | 可执行代码未重写 |
| `.data` | 5,728 | 5,728 | **完全相同** | 数据未重写 |
| `__versions` | 10,368 | 10,368 | 仅 4 字节不同 | 正对应目标 CRC 的 32-bit 值 |
| `.rodata` | 18,472 | 18,568 | 不同 | 差异来自嵌入源码路径字符串 |
| `.modinfo` | 1,378 | 1,416 | 不同 | vermagic、scmversion、intree 元数据不同 |
| `.BTF` | 18,019 | 24,891 | 不同 | BTF base / 构建树类型编码不同 |
| `.symtab` | 43,992 | 44,040 | 不同 | 编译器临时标签和唯一 modinfo 标签编号不同 |

符号表统计：

- 新模块 defined symbols：694
- dist defined symbols：696
- 共同符号名：690
- 过滤 `.Ltmp*`、`__UNIQUE_ID*` 和 `.llvm.<hash>` 后缀后，new-only 与 dist-only 均为 0
- 672/690 个共同符号的类型和尺寸完全一致；其余主要是 `.rodata` 中因字符串布局移动导致地址不同的只读符号

解释：这不是重写驱动。两者源码与对象组成相同，`.text`/`.data` 逐字节一致；ABI 相关差异集中在 `__versions` 的 4 字节 CRC，其余差异为构建路径、vermagic/scmversion/intree 元数据，以及 DWARF/BTF 编码。新模块因采用 `M=` 模块构建路径，不包含 dist 中的 `intree=Y` 和 `scmversion`；这不影响 symbol CRC ABI。

## 产物

- `arm_smmu.ko`：最终模块副本（与构建树内 artifact 相同）
- `evidence.json`：机器可读总证据
- `evidence/import-audit-new.tsv`：新模块逐符号审计
- `evidence/import-crc-comparison.tsv`：new-vs-dist CRC 差异
- `evidence/config.diff`：配置 diff
- `evidence/overlay-files.tsv`：overlay 文件及哈希
- `logs/`：复制、配置、失败、修复、构建、审计日志

## 剩余风险

1. 本审计是离线静态 ABI 证据，不证明运行时 SMMU 行为、私有 hypervisor 交互或设备端 probe/shutdown 语义正确。
2. `depends` 中的 `qcom-scm,qcom_iommu_util,iommu-logger` 必须与 peer symvers 对应模块同时存在；本次没有重建或验证这些依赖模块的运行时版本。
3. BTF/DWARF 与 dist 不完全一致；若依赖 BTF 调试布局而非 ELF symbol CRC，需要另行评估。
4. 未进行任何设备加载或启动测试；这是有意的安全边界。
