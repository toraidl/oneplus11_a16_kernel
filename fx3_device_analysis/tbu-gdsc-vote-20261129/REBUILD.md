# tbu-gdsc-vote 实验模块与 controlled 重建报告

日期：2026-11-29  
交付目录：`/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/`

## 1. 范围声明

本次工作只进行了主机侧源码编写、controlled 源码树副本内的离线外部模块构建、ELF/modinfo/modversions 静态审计。未执行也未尝试 `adb`、`fastboot`、`su`，未读写 `/dev`，未刷写、启动或操作任何设备。未修改既有交付目录或 controlled baseline；所有写入均在上述新交付目录内。

## 2. 交付物

| 项 | 路径 | sha256 |
|---|---|---|
| 模块源码 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/modules/tbu-gdsc-vote.c` | `092b640912c8f23db44db21fbd1ebd0989df1ccfe2199398f974951165c412d1` |
| 模块 Makefile | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/modules/Makefile` | `e2835cd965e3aaad102faba59f85a3112462e702be9046f00c571379c31f92e5` |
| 最终模块 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/tbu-gdsc-vote.ko` | `e4db73fae929328a65d918c47c49ad014d399c44250c6e6dbfe1b55f67198aec` |
| out 副本 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/out/tbu-gdsc-vote.ko` | `e4db73fae929328a65d918c47c49ad014d399c44250c6e6dbfe1b55f67198aec` |
| 构建脚本 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/build-modules.sh` | `4e0df87a224316cf650cf946c2d14648cca60202c91f3ff4af319d4c5cd88a8e` |
| ABI 审计脚本 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/scripts/audit_tbu_vote_abi.py` | `52565e3968ffec6aa0de715acf6d97a72477f7f33c61b3b5ca066e9f8a4f0908` |
| ABI 明细 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/evidence/abi-audit.json` | `20206561dab186f4292ac5ef0cd3700d6f00fe8c330a03a1656b9b45fde42983` |
| 汇总证据 | `/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/evidence.json` | `50d3331edb099de9ce67cdbd16c65942335ab0c368c4f559f1bc7a6196bdade1` |

模块大小：328112 bytes。`out/` 副本、根目录副本和 `modules/` 构建输出 sha256 完全相同。

## 3. 模块语义

模块只使用 regulator consumer API，不包含 MMIO、DT 修改、clock/interconnect 操作或其他驱动改动。四个固定名称为：

- `hlos1_vote_mmnoc_mmu_tbu_hf0_gdsc`
- `hlos1_vote_mmnoc_mmu_tbu_hf1_gdsc`
- `hlos1_vote_mmnoc_mmu_tbu_sf0_gdsc`
- `hlos1_vote_mmnoc_mmu_tbu_sf1_gdsc`

`module_init` 行为：

1. 对四个名称逐个执行 `regulator_get(NULL, name)`。
2. `regulator_get` 成功者继续 `regulator_enable()`。
3. `regulator_get` 失败记录 `get_err=<errno>`；`regulator_enable` 失败记录 `enable_err=<errno>` 并立即 `regulator_put()`。
4. enable 成功者保持引用，并用 `regulator_is_enabled()` 读取 regulator 框架报告的状态；该状态不是本模块直接读 MMIO 得到的。
5. 打印一行结构化日志：

```text
TBU-GDSC-VOTE result=<ok|partial|none> hf0=<state> hf1=<state> sf0=<state> sf1=<state>
```

其中 `<state>` 为 `enabled`、`disabled`、`get_err=<errno>`、`enable_err=<errno>` 或 `state_err=<errno>`。`ok` 表示 4/4 成功 enable；`partial` 表示 1--3 个成功；`none` 表示 0 个成功。为保证语义不误导，0 个成功时 `module_init` 返回 `-ENODEV`；部分成功时模块保持加载并继续持有已成功的 vote。

`module_exit` 行为：按逆序只处理仍持有的 vote，先 `regulator_disable()`，再 `regulator_put()`；disable 错误会打印但不阻止 put。退出时打印一行 `TBU-GDSC-VOTE exit released=<n> disable_errors=<n>`。

## 4. `regulator_get(NULL, name)` 可行性与最终做法

最终做法：**直接使用 `regulator_get(NULL, regulator_name)`，未使用 platform-device/OF fallback**。

controlled kernel 静态证据：

1. `drivers/regulator/core.c` 中 `_regulator_get()` 只在 `get_type` 非法或 `id == NULL` 时返回 `-EINVAL`；没有把 `dev == NULL` 判定为 `-EINVAL`。
2. `regulator_dev_lookup()` 只有在 `dev && dev->of_node` 时才走 DT consumer lookup；非 DT 路径先查 `regulator_map_list`，随后调用 `regulator_lookup_by_name(supply)`。因此传入精确 regulator name 时可以按 regulator 注册名直接命中。
3. `create_regulator()` 对 `dev == NULL` 有专门分支，用 `kstrdup_const()` 保存 supply name，不访问 NULL consumer。
4. `_regulator_get()` 尾部调用 `device_link_add(dev, ...)`；`device_link_add()` 对 NULL consumer 直接返回 NULL，该路径被 regulator core 当作无 link 的非致命情况处理。
5. controlled `Module.symvers` 导出 `regulator_get`，CRC `0x7e5ef82f`，模块实际 import CRC 与其完全一致。

因此该内核中此方案不是“不可用”或必然 `-EINVAL`，不满足启用替代方案的条件。

需要记录的边界：normal `regulator_get()` 在完全找不到 regulator 且系统使用 full constraints 时可能回退到 dummy regulator（`core.c` 中 NORMAL_GET 的 dummy 分支）。本实验目标机的 D0 基线已经确认四个 GDSC regulator 条目存在，因此精确名查找预期不会进入 dummy 分支；但由于本次严格遵守禁止设备操作，未做运行时 insmod 验证。如果未来要在名称可能缺失的内核/DT 上复用该模块，应改用能避免 dummy 歧义的 consumer-of-node/platform-device 方案或等效验证机制；本次没有实现该 fallback，因为 direct-by-name 在目标 controlled kernel 上静态可行。

## 5. controlled 输入与构建方法

controlled baseline：`/home/bruce/kernel_build/fx3_device_analysis/usb-phy-core-private-build-20261129/builds/src-baseline`  
controlled copy：`/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/kernel/`

固定输入哈希全部通过：

| 输入 | sha256 |
|---|---|
| baseline `Module.symvers` | `b728e000817dc26692a2a6f2dd69fbd8104a47e83cbbcd764f29a23dd79ea90f` |
| baseline `.config` | `2fd02f997518680e6bb585bb2f04d22d438e38e14a8dda4abfac7b2225d01a1a` |
| frozen `vmlinux` | `8d05d7468729dbc47466405bed77e94f088495c974ecfc6a5ef17e21c749dfe0` |
| frozen `include_generated_utsrelease.h` | `1d0f4a303c75a79b3a76a8b0150a9969b46d3c2bf2820582d986bac1fb16509e` |
| peer `Module.symvers` | `925ddca2c4bde9d8c9b1e902e74e3119194cc33036a1dfe2164204394b1512ae` |

复制策略：在交付目录内新建 `kernel/`，用 `rsync` 复制 baseline；排除 `.git`、`certs/signing_key.pem` 和 baseline 旧 `vmlinux`，然后复制 frozen `vmlinux`。复制后用 `cmp` 复核 `Module.symvers` 与 `utsrelease`，并确认 signing key 不存在。目标 release 为：

```text
5.15.197-o-g5f6c469e916c-dirty
```

构建命令：

```sh
export PATH=/home/bruce/kernel_build/oneplus11_a16/kernel_platform/prebuilts/clang/host/linux-x86/clang-r450784e/bin:$PATH
make -C /home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/kernel \
  M=/home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/modules \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  -j6 V=1 modules
```

编译器：`Android (8508608, based on r450784e) clang version 14.0.7`。构建返回 0，最终审计提取的编译诊断数为 0。日志：`logs/kbuild.log`，sha256 `cbad0d0e63ac4c5a5a0066c13ed0c4a73457ed799ade2de442ce2d9c2ccd17c5`。

## 6. ABI / CRC / vermagic 审计

审计脚本：`scripts/audit_tbu_vote_abi.py`  
详细 JSON：`evidence/abi-audit.json`  
汇总证据：`evidence.json`

| 检查 | 结果 |
|---|---|
| 模块构建 | 成功 |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`，精确匹配 |
| `module_layout` import CRC | `0x0222dd63`，精确匹配 |
| import 总数 | 9 |
| kernel symvers 命中 | 9 |
| peer-only symvers 命中 | 0 |
| kernel/peer overlap CRC 冲突 | 11 个符号，但均未被本模块 import |
| untracked import | 0 |
| CRC mismatch | 0 |
| 禁用 MMIO import 扫描 | 0 命中 |
| depends | 空 |
| license | `GPL` |

9 个 import 及 CRC：

| symbol | module CRC | target CRC | source |
|---|---:|---:|---|
| `module_layout` | `0x0222dd63` | `0x0222dd63` | kernel/vmlinux |
| `__ubsan_handle_cfi_check_fail_abort` | `0xdf7a4c69` | `0xdf7a4c69` | kernel/vmlinux |
| `regulator_disable` | `0x4eec1779` | `0x4eec1779` | kernel/vmlinux |
| `scnprintf` | `0x96848186` | `0x96848186` | kernel/vmlinux |
| `_printk` | `0x92997ed8` | `0x92997ed8` | kernel/vmlinux |
| `regulator_is_enabled` | `0x261e7f14` | `0x261e7f14` | kernel/vmlinux |
| `regulator_put` | `0x9a45b209` | `0x9a45b209` | kernel/vmlinux |
| `regulator_enable` | `0x0a27d944` | `0x0a27d944` | kernel/vmlinux |
| `regulator_get` | `0x7e5ef82f` | `0x7e5ef82f` | kernel/vmlinux |

`__ubsan_handle_cfi_check_fail_abort` 是 controlled kernel 的 clang CFI/UBSan 编译运行时 import，不是设备或 MMIO 操作。模块没有 peer module dependency，因此未使用 `KBUILD_EXTRA_SYMBOLS`；peer symvers 仍被完整解析并作为审计兜底来源。审计采用“kernel `Module.symvers` 优先、peer 仅兜底非 kernel 符号”的规则。kernel/peer 两份 symvers 在 8638 个重叠符号中有 11 个 vmlinux 符号 CRC 不一致（主要为一组 iommu dma cookie、inode/setattr 与 OF FDT 符号）；本模块 9 个 import 均不在该冲突集合中，因此不影响本模块 ABI 判定。`scmversion=gf91e39215253` 是外部模块构建元数据，不影响 vermagic/CRC 结论。

## 7. 复现

```sh
bash /home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/build-modules.sh
python3 /home/bruce/kernel_build/fx3_device_analysis/tbu-gdsc-vote-20261129/scripts/audit_tbu_vote_abi.py
```

构建脚本只写本交付目录；若 `kernel/` 已存在但没有完成标记，会拒绝复用未知状态。若完成标记存在，会先重新校验 controlled/frozen/peer 输入并复核关键 copy 文件，再增量构建。

## 8. 剩余风险

1. 本报告只证明源码可构建、ABI import CRC 与 controlled 目标完全匹配、vermagic 正确；不证明任何硬件行为。
2. 未加载模块、未加载 `arm_smmu`、未读取设备 regulator 状态；运行时 vote 是否解除 ID0 读取挂起仍需另行授权实验。
3. normal `regulator_get()` 在 regulator 不存在时存在 dummy regulator 理论歧义；见第 4 节。目标 D0 已确认四个 regulator 存在，但该结论不是本次运行时复验所得。
4. `regulator_is_enabled()` 是 gdsc-regulator 驱动通过 regulator 框架上报的状态，不是本模块直接 MMIO 采样。
