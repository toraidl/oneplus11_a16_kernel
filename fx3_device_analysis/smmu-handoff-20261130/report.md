# arm-smmu skip-init 硬件 handoff 补丁与离线构建报告

日期：2026-11-30  
目录：`/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/`  
性质：**仅源码分析、离线构建、离线 ABI 审计**；未执行 adb/fastboot/su/刷写/启动/设备寄存器访问；未创建 git commit。

---

## 0. 结论

已交付一个最小 handoff 补丁和新 `arm_smmu.ko`：

| 项 | 值 |
|---|---|
| 补丁 | `patch/arm-smmu-handoff-scan.patch` |
| 补丁 SHA256 | `631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808` |
| 新模块 | `module/arm_smmu.ko`（同内容副本 `module/arm_smmu.handoff.ko`） |
| 新模块 SHA256 | `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423` |
| S2 参照模块 | 仍为 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，未覆盖 |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| module_layout | `0x0222dd63` |
| ABI imports | 162 = 147 kernel + 15 peer；mismatch=0；untracked=0 |
| depends | `qcom-scm,qcom_iommu_util,iommu-logger` |

设计结论：**可以安全做到“probe 期间只读恢复硬件 handoff 状态”**。补丁不在 probe/scan 中写任何 SMR/S2CR/CB；它只在内存中的 `smrs[]/s2crs[]/context_map` 重建事实，避免后续 `arm_smmu_test_smr_masks()` 把 live SMR 当空闲项写坏。是否保持 USB/ACM 功能仍需实机证伪。

---

## 1. 4.19 与 5.15 的实际差异

### 1.1 4.19 对照树

在给出的 `lineage-4.19-arm-smmu.c` 中：

- `struct arm_smmu_s2cr` 有 `cb_handoff` 字段（约 line 175），初始化默认 false（line 180）。
- `arm_smmu_alloc_cb()` 在 line 5003-5032 扫描 fwspec 对应 SME；若 `s2crs[idx].cb_handoff`，直接复用 bootloader 的 `cbndx`，而不是分配新 CB。
- `arm_smmu_handoff_cbs()` 在 line 5035-5073 **无条件读硬件** `SMR/S2CR`：遇到 valid 且 `S2CR_TYPE_TRANS` 的项，填充 `smmu->smrs[i]`、`smmu->s2crs[i]`、`bitmap_set(context_map, cbndx)`，并置 `cb_handoff=true`。
- `qcom,skip-init` 在 4.19 reset 中跳过全量 SME/CB reset（line 4903-4908）。
- `CONFIG_MSM_TZ_SMMU` 在同文件中主要用于 secure pagetable、secure CB 写屏蔽等路径（例如 line 3879、5588、5951 附近）；**这份 4.19 对照文件里的 handoff 扫描本身并不是 `qcom,handoff-smrs` DT allowlist，也没有包在 CONFIG_MSM_TZ_SMMU 里**。

### 1.2 5.15 目标树

5.15 `arm-smmu.c` 实际上已经包含两条 handoff 代码路径：

1. `#ifdef CONFIG_MSM_TZ_SMMU` 分支（breadcrumb 树 line 3277-3313）：直接读硬件 SMR/S2CR，valid 且 TRANS 时填 `smrs[]/s2crs[]/context_map`，置 `pinned=true`、`count=1`。
2. `#else` 分支（line 3315-3413）：实现 `qcom,handoff-smrs` DT allowlist；它先读硬件 valid SMR，再只导入与 DT 中 `<id mask>` 匹配的项。

但当前配置/DT组合使两条都无效：

- `.config` 中 **没有** `CONFIG_MSM_TZ_SMMU`；因此直接硬件扫描分支不编译。
- Find X3 apps-SMMU DT 有 `qcom,skip-init`，但 **没有** `qcom,handoff-smrs`；因此 `#else` 函数在 line 3324-3326 直接返回 0。
- apps-SMMU compatible 是 `qcom,qsmmu-v500`，走 `qsmmuv500_impl_init()`。该 impl 的 `qsmmuv500_cfg_probe()`（`arm-smmu-qcom.c` line 2763-2790）只做 sACR cache-lock 处理，**不会执行** `qcom_smmu_cfg_probe()` line 332-345 那段“扫描 valid SMR 并标记 software smrs[]”的逻辑。因此软件视角确实为空。

### 1.3 当前破坏序列

当前 probe 顺序是：

1. `arm_smmu_handoff_cbs()`：patched tree line 4175（原 breadcrumb 树 line 4082）。无 DT allowlist 且无 TZ config，返回 0。
2. `arm_smmu_device_reset()`：line 4199。由于 S1 补丁识别 `qcom,skip-init`，全量 SMR/S2CR/CB reset 已跳过；这是必须保留的行为。
3. `arm_smmu_test_smr_masks()`：line 4204（原 line 4111）。该函数在 line 1868-1871 找第一个 `!smmu->smrs[i].valid` 的软件项；因为软件表为空，通常选择 SMR0。
4. line 1878-1886 对 SMR0 先写 ID 测试值、再写 MASK 测试值。两次写都不会恢复 bootloader 原值，也不会置 VALID；所以 live `SMR[0]` 被破坏。
5. `interrupt_selftest` 因 `CONFIG_ARM_SMMU_SELFTEST` absent 为空操作；它不是当前破坏源。

所以，真正缺的不是 `qcom,handoff-smrs` 解析器，而是：**在 skip-init 且没有 DT allowlist 时，在 SMR mask test 前把硬件 live state 只读导入软件模型**。

---

## 2. 最小安全补丁设计

补丁文件：`patch/arm-smmu-handoff-scan.patch`。它建立在 S1 breadcrumb+skip-init 源树上，只改 `drivers/iommu/arm/arm-smmu/arm-smmu.c`。

### 2.1 probe 时硬件只读扫描

新增 `arm_smmu_scan_handoff_hw()`，patched tree line 3334-3402：

- 对每个 mapping group 只读 `ARM_SMMU_GR0_SMR(i)` 和 `ARM_SMMU_GR0_S2CR(i)`。
- 同时支持两种 validity 编码：
  - EXIDS：valid 来自 `S2CR.EXIDVALID`，ID/MASK 直接从 SMR 字段取；
  - 非 EXIDS：valid 来自 `SMR.VALID`，提取 MASK 前清除 bit31，避免 VALID 被误认为 mask bit。
- 对所有 valid SMR，先设置 `smmu->smrs[i].valid=true`。这是避免 `arm_smmu_test_smr_masks()` 选择该项写测试值的关键。
- 只有满足以下两个条件的项才作为 context-bank handoff：
  1. `S2CR.TYPE == S2CR_TYPE_TRANS`；
  2. `S2CR.CBNDX < smmu->num_context_banks`。
- 对这类 TRANS+合法 CB 项：置 `s2cr.count=1`、`s2cr.pinned=true`，并 `bitmap_set(context_map, cbndx)`（line 3370-3380）。`count=1` 使第一次 attach 后 detach 不会降回 0，从而避免 `arm_smmu_free_sme()` 把 live entry reset 写回硬件。
- 对 BYPASS/FAULT 或 cbndx 越界的 TRANS 项：仍标记 SMR valid，但不 pin、不占用 `context_map`。这防止 mask test 破坏它们，同时不假定其 CB 可复用。
- `cbndx` 边界检查是必须的防御：否则 `bitmap_set(context_map, 0xff)` 可能越界写内存。

调用点：如果 DT 没有 `qcom,handoff-smrs` 且有 `qcom,skip-init`，在 line 3410-3418 调 `arm_smmu_scan_handoff_hw()`。如果 DT 明确提供 `qcom,handoff-smrs`，仍走原有 allowlist，不改变精确 handoff 语义。

该扫描在 `arm_smmu_device_reset()` 和 `arm_smmu_test_smr_masks()` 之前执行（line 4175 vs 4199/4204），因此满足时序要求。

### 2.2 避免把 pinned handoff SMR/S2CR 重写一遍

`arm_smmu_master_alloc_smes()` 原本分配成功后无条件 `arm_smmu_write_sme()`。补丁在 line 2004-2018 改为：

```c
if (!smmu->s2crs[idx].pinned)
        arm_smmu_write_sme(smmu, idx);
```

原因：pinned 内容刚刚从硬件读出，逻辑上已经相同；通过普通 helper 重写不会保留实现定义/保留位，且违背 skip-init 的“尽量不写 live stream mapping”目标。之后只有在 domain attach 导致 `type/cbndx` 真的变化时，`arm_smmu_domain_add_master()` 才会写对应 S2CR；对 DWC3 复用同一 handoff CB 的预期路径，甚至这次 S2CR 写也会被现有 `type/cbndx相同则 continue` 逻辑跳过。

### 2.3 保留 skip-init

本补丁不修改 S1 的 `qcom,skip-init` 逻辑。reset 中全量 SMR/S2CR/CB 初始化仍被跳过；sGFSR/TLBI/sCR0 的既有行为不变。`patch/skip-init-reference.patch` 仅作为输入参照归档。

---

## 3. 离线构建与 ABI 审计

### 3.1 构建方法

为避免写源工作区，完整受控 kernel tree 被复制到：

`build/kernel/`

然后在该副本内执行：

```sh
make -C build/kernel \
  M=build/kernel/drivers/iommu/arm/arm-smmu \
  ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- \
  KBUILD_EXTRA_SYMBOLS=evidence/peer-modules-only.symvers \
  -j6 V=1 modules
```

脚本：`build-arm-smmu.sh`；日志：`logs/build-arm-smmu.log`。构建退出码 0。模块没有写入或覆盖 S2 位置。

### 3.2 ABI 结果

完整证据在 `evidence.json` 和 `evidence/import-audit.tsv`：

| 检查 | 新模块 | S2 参照 |
|---|---:|---:|
| total imports | 162 | 162 |
| kernel imports | 147 | 147 |
| peer imports | 15 | 15 |
| mismatch | 0 | 0 |
| untracked | 0 | 0 |
| module_layout | `0x0222dd63` | `0x0222dd63` |

`vermagic` 与受控内核一致：`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`。模块内嵌有 `handoff-scan idx=...` 和 `handoff-scan summary...` 字符串，证明新代码进入最终 `.ko`。

---

## 4. 对 DWC3 SID0、ACM bulk DMA、多 consumer 的影响

### 4.1 DWC3 SID0

S2 DT 只给 `/soc/ssusb@a600000` 增加：

```dts
iommus = <0x47 0x00 0x00>;
```

其中 `0x47` 是 apps-SMMU，SID=0、mask=0。预期 bootloader handoff 若真是 USB SID0，运行日志应出现类似：

```text
handoff-scan idx=<n> smr=... s2cr=... id=0x0 mask=0x0 type=0 cb=<valid_cb> pinned=1
```

之后：

1. DWC3 probe 申请 SID0 时，`arm_smmu_find_sme()` 会复用已导入的 matching entry，而不会把另一个“空闲”SMR 分配给它。
2. `__arm_smmu_alloc_cb()` 现有 pinned 逻辑（line 462-464）会返回 handoff `cbndx`。
3. domain attach 时若仍为 TRANS 且 cbndx 相同，现有 line 2053-2054 逻辑会跳过 S2CR 写。
4. context bank 仍会被 HLOS domain 初始化/写入自己的 pagetable；这不是全量 reset，而是单个 consumer 所需的受控迁移。若完全不允许写 CB，则 ACM bulk DMA 无法获得 HLOS DMA pagetable，功能上不成立。

### 4.2 ACM bulk DMA

控制枚举主要走 EP0；ttyACM 数据面依赖 bulk IN/OUT endpoint，DWC3 通常通过 DMA 传递 endpoint TRB/数据缓冲。补丁的直接收益是：

- SID0 stream 不再先被 mask test 写成无效，再在 probe 阶段重新摸索；
- DMA domain 可以复用已有 stream/CB 关联，减少 type/cb 切换窗口；
- HLOS pagetable 建立后，bulk 传输应走同一 SID0 的 TRANS 路径。

但补丁**不能证明** ACM bulk 一定成功。若 bootloader CB 指向的上下文类型/VMID/ASID/PW 配置与 HLOS domain 不兼容，或者 hypervisor 不允许该 CB 被 HLOS 重写，仍会出现 context fault 或传输超时。这些只能由实机日志证伪。

### 4.3 多 consumer 风险

风险最大的是“一个 bootloader SMR 用宽 mask 覆盖多个 SID”：

- `arm_smmu_find_sme()` 允许新 entry 被已有 entry 完整包含而复用同一 SME；
- 多个不同 consumer 因而可能共享同一 pinned cbndx；
- 如果这些 consumer 建立不同 DMA domain，后初始化的 domain 会覆盖同一个 CB，先 attach 的 consumer DMA 会被破坏。

这不是本补丁新引入的硬件事实；补丁只是把事实从“不可见、可能被误写”变成“可见、可审计”。但软件仍沿用 4.19/5.15 pinned-CB 的简单模型，隐含假设是：**同一 handoff CB 最好只被一个 HLOS consumer/domain 接管**。Find X3 当前 USB 场景中，`ssusb@a600000` SID0 是窄 mask 0，`ssusb@a800000` 使用 SID 0x20，静态 DT 上未见第二个 apps-SMMU SID0 consumer；因此该风险对本阶段较低，但不能推广到所有外设。

另一个边界是 `qcom,iommu-defer-smr-config` consumer。pinned entry 的 `count=1` 且 valid=true，若 consumer 要求 deferred invalid SMR，`arm_smmu_master_alloc_smes()` 的 valid/config 一致性检查可能失败。当前 DWC3 没有该属性，不受影响。

---

## 5. 证伪条件

实机测试时，任一条件成立即应认为本补丁未达成目标或需回退：

1. 没有 `handoff-scan summary`，或 summary 为 `valid=0`：硬件扫描没有生效。
2. 没有 `id=0x0 mask=0x0 type=0 cb=<74 内> pinned=1`：DWC3 SID0 并未作为合法 TRANS handoff 被接管；不能说 USB handoff 成功。
3. `bad_trans_cb>0`：存在 TRANS 但 CB 越界项；补丁只防写坏，不会复用这些 CB，必须人工审计硬件状态。
4. probe 后仍出现 PS_HOLD/reset：说明即使不整 reset SMR/S2CR/CB，仍有其他写路径（sCR0、sACR、TLBI、CB 初始化或 impl 写）触发平台问题，需回退到 S2 并二分。
5. `write_UDC`/BOUND/主机 `1d6b:0104` 回退：USB 功能回归，不能接受。
6. ttyACM bulk echo 失败且 kernel 有 apps-SMMU context fault、FSR/FAR/FSYNR 或 DWC3 endpoint timeout：说明 handoff CB 复用或 HLOS CB 迁移不成立。
7. 多个 consumer 抢同一 pinned CB，或第二个 domain 初始化后第一个 consumer DMA 失效：宽 mask 多 consumer 模型不成立，需要改成 per-consumer migration 或 DT 精确 allowlist。

---

## 6. 若实机证明不可安全使用：最小回退诊断

按侵入性从小到大：

1. **只读 handoff 日志模式**：保留扫描函数，但不写 `smmu->smrs[]/s2crs[]/context_map`，只打印 raw SMR/S2CR。它不会改变任何软件分配行为，用于确认 bootloader 到底有没有 SID0/CB。
2. **只跳过 SMR mask test**：在 `ARM_SMMU_OPT_SKIP_INIT` 下直接 return，或先用只读扫描找空闲硬件 SMR 再做测试。该模式不恢复 context handoff，只验证“不写坏 SMR0”是否足以保持稳定。注意要保留合理的 `streamid_mask/smr_mask_mask`，否则非零 mask consumer 可能被误拒绝。
3. **DT `qcom,handoff-smrs` 精确 allowlist**：只加入 `<0x0 0x0>` 这类已确认 SID，让原有 5.15 解析器导入单条 handoff。它避免扫描全部 bootloader entry，但需要改 DT，且现有 count=0 语义不如本补丁保守。
4. **完全回退 S2 模块**：使用 hash `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，恢复 M4 已验证基线，再单独排查 ACM bulk 是否真受 SMR handoff 影响。

---

## 7. 限制

- 本报告没有实机读取 SMR/S2CR；所有“bootloader entry 是 SID0/TRANS/CB x”的判断仍需运行时 `handoff-scan` 日志证实。
- 离线 ABI 只证明符号 CRC/vermagic 与受控构建环境一致，不证明硬件行为正确。
- patch 基于含 breadcrumb 的受控源树；若移到无 breadcrumb 原始树，行号会变，但语义 patch 同样适用。

---

## 8. 200 字中文总结

5.15 并非缺少 `qcom,handoff-smrs` 解析器，而是当前 DT 无该属性且未启用 `CONFIG_MSM_TZ_SMMU`，导致 skip-init 保留的硬件 SMR/S2CR 没进软件模型，随后的 SMR mask test 会误写 SMR0。本补丁在 probe 早期、reset 与 mask test 前只读扫描硬件，导入 valid entry；仅对 TRANS 且 CB 合法的 entry pin 住并复用 CB，同时避免 pinned entry 被重复写回。新模块离线构建成功，module_layout 与全部 ABI CRC 匹配，S2 模块未覆盖。USB/ACM 仍需实机用 handoff-scan 日志和 bulk echo 证伪。
