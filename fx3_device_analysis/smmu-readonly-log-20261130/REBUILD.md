# FX3 arm_smmu 只读日志模块重建说明

日期：2026-11-30  
工作目录：`/home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130/`  
性质：纯离线主机侧构建与审计；不执行 adb/fastboot/su，不刷写、不启动、不读建设备寄存器，不创建 git commit。

## 1. 固定输入

| 输入 | 值 |
|---|---|
| baseline source | `source/baseline/arm-smmu.c` |
| baseline SHA256 | `4d2862af5acbf2d255d250291b56e9ba7e75951c59a12679b01093a099351d5c` |
| patched source | `source/patched/arm-smmu.c` |
| patched SHA256 | `aa9ac76cc01377ec6742884d4ba12147d7e4f3ac0a7aeb5b83fbd3eb558066fd` |
| patch | `patch/arm-smmu-readonly-log.patch` |
| patch SHA256 | `0d2c5526ee30a8c60c28015cfc364767030fdf7e96703083779a940c566cd355` |
| controlled kernel copy | `build/kernel/` |
| kernel release | `5.15.197-o-g5f6c469e916c-dirty` |
| compiler | Android clang r450784e / clang 14.0.7 |
| kernel `Module.symvers` SHA256 | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| peer `Module.symvers` SHA256 | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |
| filtered peer symvers SHA256 | `e44e857e5ab4f6969929b347e9b32d3bd4fc1a2323a645387b7e20c6fcdb098c` |

baseline source 与已实机 S2 skip-init 模块所用源树状态一致；S2 参照模块仍钉住为：

`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`

## 2. 重建步骤

在本交付目录已经完整存在时：

```sh
cd /home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130
./builder/make_readonly_log_patch.py
./build-arm-smmu.sh
./builder/audit_readonly.py
```

`build-arm-smmu.sh` 会：

1. 校验 controlled `Module.symvers`、peer symvers、`.config`、kernel release 和 patched source hash；
2. 将 `source/patched/arm-smmu.c` 复制到 `build/kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c`；
3. 用空 `.scmversion` 隔离外层 workspace git 元数据；
4. 使用如下 Kbuild 命令构建：

```sh
make -C "$KERNEL" \
  M="$ARM_SMMU_DIR" \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS="$OUT/evidence/peer-modules-only.symvers" \
  -j6 V=1 modules
```

5. 输出两个同内容副本：
   - `module/arm_smmu.readonly-log.ko`
   - `module/arm_smmu.ko`

如果 `build/kernel/` 缺失，需要从 breadcrumb controlled 树重新复制一份后再执行上述步骤；不要直接修改原 breadcrumb 树。

## 3. 期望结果

| 项 | 期望值 |
|---|---|
| build rc | 0 |
| module SHA256 | `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548` |
| module size | 2,257,792 bytes |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| depends | `qcom-scm,qcom_iommu_util,iommu-logger` |
| imports | 163 = 148 kernel + 15 peer |
| CRC mismatch | 0 |
| untracked imports | 0 |
| `module_layout` | `0x0222dd63` |
| 与 S2 import 差异 | 仅新增 `vscnprintf 0xaa0c318b`，用于精确 32 KiB FX3 payload 计费 |

审计器还应给出：

- `checks_pass: true`
- patch dry-run rc=0
- apply-check 与 `source/patched/arm-smmu.c` 完全一致
- 13 个日志格式锚点全部嵌入模块
- 写调用计数和写调用顺序与 baseline 完全一致
- pinned assignment、`context_map` bitmap 导入均未新增
- `qcom,skip-init` reset gate 保留

## 4. 注意

- 本模块所谓“只读”只针对**新增逻辑**：新增代码不写 SMR/S2CR/CB，不改 `smrs[]`/`s2crs[]`/`context_map`，不实现 handoff pin。
- baseline 原有的 `arm_smmu_test_smr_masks()` 两次 SMR 写仍被刻意保留；本模块只记录 `SMR_BEFORE/WRITE/SMR_AFTER`，不是 handoff pin 或修复版。
- 若需回到已实机基线，使用 S2 hash `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` 对应模块。
