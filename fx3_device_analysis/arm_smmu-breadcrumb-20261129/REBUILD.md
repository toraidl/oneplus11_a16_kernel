# arm_smmu probe breadcrumb 补丁与 controlled 重建报告

日期：2026-11-29  
范围：仅主机侧源码复制、诊断补丁生成、controlled 树副本重建、静态覆盖验证和 ELF/modversions ABI 审计。**未执行 adb/fastboot/su，未读写 `/dev`，未刷写或启动任何设备。**所有新增/修改内容均限制在：

`/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/`

## 1. 结论

**成功。** breadcrumb 已落入源码、补丁和最终 `arm_smmu.ko`；模块在 controlled 树副本中重建完成，ABI 审计全部通过。

| 项目 | 结果 |
|---|---|
| 最终模块 | `/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129/arm_smmu.ko` |
| size | 2,222,808 bytes |
| sha256 | `be8265bb6bd37cd27398e8cd62271b74e59e025b65dab1efabeef64914bbdb89` |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| depends | `qcom-scm,qcom_iommu_util,iommu-logger` |
| scmversion | 无（已隔离外层 workspace git 元数据） |
| imports | 162 = 147 kernel + 15 peer |
| CRC mismatch | 0 |
| untracked imports | 0 |
| `module_layout` | `0x0222dd63` |
| 模块内嵌 breadcrumb | 68 个唯一 step / 68 处字符串，必需 step 无缺失 |

dist 对照仍显示已知旧漂移：`iommu_dma_get_resv_regions` dist=`0xdb7faf5b`、新模块/controlled=`0xec17a67f`。新模块的 import 符号集合与 dist 相同，且按 controlled kernel symvers 0 mismatch。

## 2. 交付物

| 项 | 路径 |
|---|---|
| breadcrumb 补丁 | `patch/arm-smmu-probe-breadcrumb.patch` |
| 最终模块 | `arm_smmu.ko` |
| controlled 树副本 | `kernel/` |
| baseline 源码副本 | `source/baseline/` |
| patched 源码副本 | `source/patched/` |
| 重建脚本 | `build-arm-smmu.sh` |
| 补丁生成器 | `builder/make_breadcrumb_patch.py` |
| 覆盖验证器 | `builder/validate_breadcrumbs.py` |
| ABI 审计器 | `audit_rebuild.py` |
| 汇总证据 | `evidence.json` |
| ABI import 明细 | `evidence/import-audit-new.tsv` |
| breadcrumb 覆盖证据 | `evidence/breadcrumb-coverage.json` |
| 最终构建日志 | `logs/07-build-arm_smmu-scm-isolated.log` |
| 审计日志 | `logs/08-audit.log` |

`arm_smmu.ko` 和 `kernel/` 是大文件/构建树，按仓库规则只以哈希和文本证据钉住，不进入 git 文本证据集。

## 3. breadcrumb 设计

统一日志格式：

```text
SMMU-PROBE-BREADCRUMB step=<name> ret=<n>
```

实现方式：只插入 `dev_info()` 诊断语句；不新增、删除或重排任何 `return`、`goto`、条件、循环、锁或 MMIO 操作。为在早期错误返回前埋点，9 个原本单语句的 `if (...) return ...` 被加上等值 brace；predicate、返回值和执行路径不变。补丁统计：

| 文件 | 新增行 | 删除/替换原行 | breadcrumb 数 |
|---|---:|---:|---:|
| `arm-smmu.c` | 115 | 9 个单语句 if 行的等值 brace 化 | 50 |
| `arm-smmu-qcom.c` | 24 | 0 | 12 |
| `arm-smmu-impl.c` | 12 | 0 | 6 |
| 合计 | 151 | 9 | 68 |

补丁可直接应用：`patch -p1` dry-run 和实际应用均通过，应用结果与 `source/patched/` 逐字节一致（见 `logs/03-test-apply-patch.log`）。

### 3.1 probe 主路径

覆盖：

- `probe_entry`
- fastmap defer、分配失败、DT/ACPI probe、ioremap、impl init、IRQ 计数/分配/获取、power resource、power-on 等早期失败出口
- `impl_init_after`
- `power_on_before` / `power_on_after`
- `cfg_probe_call_before` / `cfg_probe_call_after`
- 每次全局 IRQ 请求前以及 `irq_requests_done`
- `iommu_device_register_before` / `iommu_device_register_after`
- `reset_call_before` / `reset_call_after`
- `smr_mask_test_before/after`
- `interrupt_selftest_before/after`
- `probe_success_exit`
- `probe_failure_exit` / `probe_failure_power_off_after`

因此，若加载后在到达 init 前停止，最后一条 breadcrumb 可把范围缩小到两个相邻 probe 阶段之间。

### 3.2 impl init / TBU populate

`qsmmuv500_create()` 内覆盖：

- `tbu_create_entry`
- `tbu_populate_before` / `tbu_populate_after`（`of_platform_populate()`）
- `tbu_register_before` / `tbu_register_after`（`device_for_each_child(..., qsmmuv500_tbu_register)`）
- `tbu_create_exit`

同时 probe 主路径在 `arm_smmu_impl_init()` 返回后记录 `impl_init_after`。如果 hang 在 impl init 内，TBU populate 前后日志可进一步区分是在 populate、child register 还是其它 impl 初始化段。

### 3.3 cfg_probe / ID / sACR

`arm_smmu_device_cfg_probe()` 覆盖：

- `cfg_probe_entry`
- `cfg_sec_cfg_before` / `cfg_sec_cfg_after`
- `cfg_id0_before` / `cfg_id0_after`
- `cfg_id1_after`
- `cfg_id2_after`
- `cfg_impl_before` / `cfg_impl_after`
- `cfg_probe_success_exit`

Qualcomm qsmmuv500 implementation-specific `qsmmuv500_cfg_probe()` 中覆盖真实 sACR MMIO：

- `sacr_cfg_entry`
- `sacr_read_before` / `sacr_read_after`
- `sacr_write_after`
- `sacr_readback_after`
- `sacr_cfg_exit`

另外，`arm_mmu500_reset()` 也埋有其 sACR 路径：

- `arm_mmu500_reset_entry`
- `arm_mmu500_sacr_read_before` / `arm_mmu500_sacr_read_after`
- `arm_mmu500_sacr_write_after`
- `arm_mmu500_actlr_loop_after`
- `arm_mmu500_reset_exit`

### 3.4 reset 精细阶段

`arm_smmu_device_reset()` 覆盖：

- `reset_entry`
- `reset_sgfsr_after`
- `reset_s2cr_loop_after`
- `reset_tlbi_after`
- `reset_scr0_read_before` / `reset_scr0_read_after`
- `reset_tlb_sync_before` / `reset_tlb_sync_after`
- `reset_scr0_write_before` / `reset_scr0_write_after`
- `reset_exit`

注意：当前源码真实顺序是先 `arm_smmu_tlb_sync_global()`，后写 `sCR0`；breadcrumb 按真实代码顺序落点，而不是按猜测顺序重排。

## 4. controlled 输入与配置

本任务未修改任何已有目录。`kernel/` 是从参考任务

`/home/bruce/kernel_build/fx3_device_analysis/arm_smmu-controlled-rebuild-20261129/kernel`

复制出的新 controlled 树副本，然后只 overlay 3 个 patched source：

- `arm-smmu.c`：baseline `68e18bc948af6a1b203507e49afb2bdbf0876aec2cc1e6d68fc3af2536313931` → patched `bc040f25362e31041f66ecf32d741c42695034321f87fd1a917875035455c7db`
- `arm-smmu-impl.c`：baseline `f119e21cbb99c7479086a3149ed0c7b6f6a2fd4d0b10f744b3621e70052c8101` → patched `00e5399f2f09206b63aa54addbcc2fa728634033dc8d33725e3d03c82fb5f99b`
- `arm-smmu-qcom.c`：baseline `981215a5f7db48376678a447acc604572eeafb847dcbd0c2e0c2ca0e8abc2d96` → patched `1c4d5d18fcb5bdafffc9983c93bb7b17cdcf765272bb7132e6a4dcdc931ab391`

关键固定输入审计值：

| 输入 | sha256 / 值 |
|---|---|
| controlled `Module.symvers` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| controlled `vmlinux.symvers` | `88cb4810380895c5a796989f415fb3b92b47ffbbcd042e1326de07ea73d351c3` |
| controlled `vmlinux` | `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0` |
| full peer `Module.symvers` | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |
| filtered peer symvers（modpost 实际使用） | `e44e857e5ab4f6969929b347e9b32d3bd4fc1a2323a645387b7e20c6fcdb098c` |
| final `.config` | `e06e62fb8721f23e60822d3d1b0a5c5ae9854066ef4bd43fa9ead04b8a027b2c` |
| kernel release | `5.15.197-o-g5f6c469e916c-dirty` |

controlled 配置继承参考重建，关键项仍为：

```text
CONFIG_ARM_SMMU=m
CONFIG_ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT=y
CONFIG_ARM_SMMU_QCOM=m
CONFIG_IOMMU_IO_PGTABLE_FAST=y
CONFIG_QTI_IOMMU_SUPPORT=m
CONFIG_QCOM_SCM=m
```

完整历史配置 diff 和 overlay 证据复制在 `evidence/config.controlled.diff`、`evidence/overlay-files.tsv`、`evidence/kconfig-overlay.diff`、`evidence/io-pgtable-overlay.diff`。

## 5. 构建

编译器：

```text
Android (8508608, based on r450784e) clang version 14.0.7
```

最终命令（脚本内使用绝对路径展开）：

```sh
make -C "$KERNEL" \
  M="$KERNEL/drivers/iommu/arm/arm-smmu" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS="$OUT/evidence/peer-modules-only.symvers" \
  -j6 V=1 modules
```

构建脚本在执行前校验 controlled symvers、peer symvers、filtered peer symvers、`.config`、3 个 patched source、kernel release 的哈希/内容，全部 `OK` 后才编译。最终日志：`logs/07-build-arm_smmu-scm-isolated.log`。

### scmversion 环境隔离说明

第一次试构建（保留在 `logs/06-build-arm_smmu.initial-parent-scmversion.log`）发现：当前 `/home/bruce/kernel_build` 已成为外层 git 仓库，内核副本自身无 `.git` 时，`scripts/setlocalversion` 会向上继承外层仓库并给模块加入与本 controlled 源树无关的 `scmversion=g27559cf7bf9f`。

参考 controlled 重建发生在该外层 git 仓库建立之前，参考模块无 scmversion。为避免无关元数据漂移，最终构建在模块目录放置空的 `.scmversion`，使 `setlocalversion` 返回空；这不影响 vermagic、imports、CRC 或任何运行逻辑。最终模块无 scmversion。

## 6. ABI 审计

审计方法：`modprobe --show-modversions` 只读解析最终模块 `__versions`；先查 controlled kernel `Module.symvers`，再查 full peer `Module.symvers`。未加载模块、未访问设备。

| 审计项 | 结果 |
|---|---:|
| total imports | 162 |
| kernel imports | 147 |
| peer imports | 15 |
| mismatch | 0 |
| untracked | 0 |
| `module_layout` | `0x0222dd63` |
| vermagic 匹配 | yes |

逐符号表：`evidence/import-audit-new.tsv`。new-vs-dist CRC 差异表：`evidence/import-crc-comparison.tsv`，唯一差异仍是：

```text
iommu_dma_get_resv_regions  new=0xec17a67f  dist=0xdb7faf5b
```

这正是参考 controlled 重建已确认的修正值，不是 breadcrumb 引入的新漂移。

## 7. breadcrumb 落地验证

三层验证均通过：

1. 源码/补丁：`evidence/patch-generation.json` 记录 68 个 breadcrumb、必需 step 无缺失。
2. 静态覆盖：`evidence/breadcrumb-coverage.json` `pass=true`；格式、顺序和控制流约束均通过。
3. 最终 ELF：`audit_rebuild.py` 直接扫描 `arm_smmu.ko` 字节，发现 68 个唯一 step / 68 处 `SMMU-PROBE-BREADCRUMB` 字符串，`required_steps_missing_in_module=[]`。

## 8. 复现路径

在新 shell 中可复现（均为主机侧操作）：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/arm_smmu-breadcrumb-20261129
./builder/make_breadcrumb_patch.py
./builder/validate_breadcrumbs.py
for f in arm-smmu.c arm-smmu-impl.c arm-smmu-qcom.c; do
  cp -a "source/patched/$f" "kernel/drivers/iommu/arm/arm-smmu/$f"
done
./build-arm-smmu.sh
./audit_rebuild.py
```

注意：交付的 `kernel/` 已经是打好 breadcrumb 的 controlled 副本；上述 `cp` 是为了让重新生成补丁后的源码显式同步进该副本。`build-arm-smmu.sh` 会校验当前 patched source 哈希；若修改补丁设计导致源码哈希变化，需要同步更新脚本中的三个 patched source 哈希。若需强制全量重链，可先清理 `kernel/drivers/iommu/arm/arm-smmu/` 中生成的 `.o/.ko/.cmd/modules.order/Module.symvers` 文件。

## 9. 风险与使用边界

- 本模块只增加诊断日志，不修复 SMMU hang；其用途是定位最后一个已到达阶段。
- `dev_info()` 级别可能受日志级别/采集方式影响；若目标采集只保存 high-priority 日志，需要在加载侧或采集侧确保 info 级平台设备日志可见。
- breadcrumb 会改变 `.text`、`.rodata` 尺寸和模块整体哈希，这是预期诊断差异；ABI import/CRC 面未漂移。
- 本报告不包含也不建议任何设备刷写、加载或启动步骤；后续任何设备操作须由上层任务显式授权并单独记录。
