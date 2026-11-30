# S1-early3：apps-SMMU 早期加载、`qcom,skip-init` 语义与 S2 风险评估

- 日期：2026-11-30
- 目标：OnePlus Find X3（SM8250 / kona），Linux 5.15.197（模块化 `arm_smmu.ko`）
- 约束：**只读日志与源码；未执行 adb/fastboot/su/刷写/启动；未做 git 提交。** 本报告及同目录文件是唯一写入。
- 输入运行：`exp-boot1/device-logs/usbfix-msm-dwc3-s1-early3-20261130/`
- 输入源码：`arm_smmu-breadcrumb-20261129/kernel/drivers/iommu/arm/arm-smmu/`（实际用于构建的树）、`arm_smmu-breadcrumb-20261129/source/{baseline,patched}/`
- 4.19 对照：`smmu-rootcause-audit-20261130/lineage-4.19-arm-smmu.c`
- 构建/运行器：`msm-dwc3-consumer-stage-d1-20261129/builder/{build_s1_early.py,reviewed_run_s1_early3.py}`

## 0. 结论速览

| 问题 | 结论 | 状态 |
|---|---|---|
| Q1 breadcrumb 全序列与三次 probe | 三次 probe、两次 `-22/-517`、第三次成功，序列完整可复现 | **CONFIRMED** |
| Q1 早加载为何“必要” | 早加载保证 provider 先于 consumer，并由 deferred probe 等待 GCC/GDSC；**成功 probe 实际发生在 GCC 之后**，早加载没有绕开 GCC；ICC 不在依赖链中 | **CONFIRMED（顺序）/ 前提需修正** |
| Q2 5.15 补丁是否精确等价 4.19 | 核心保护目标等价（不写 S2CR/SMR 与 CB），但**非逐指令等价**：sACR/ACTLR 处理位置不同、CB 循环更窄、回调顺序不同 | **CONFIRMED（差异）/ 部分等价** |
| Q3 旧 D1/S1 挂在 reset 的哪个写 | 挂点指令**无法从留存证据确认**；按排除法，最可能是 SME 循环或 CB 循环中的写；CB_SCTLR 写为第一假设 | **UNKNOWN（挂点）/ HYPOTHESIS（具体写）** |
| Q4 S1 后 SMMU 状态 | `apps-smmu` 已 bound；SMR 测试执行但具破坏性；中断自测是空函数；SMR/S2CR/CB 仍为 bootloader 配置，软件模型为空 | **CONFIRMED（bound/空模型）/ UNKNOWN（HW 具体值）** |
| Q5 S2 改动 | DTB 换为带 `ssusb/iommus` 的 v3e（sha `33e261e6…`），init 去掉 `dwc3-no-pullup.ko`，arm_smmu 仍早加载；建议拆 S2a/S2b | **方案（已按此执行，M4 CONFIRMED，见 5.10）** |

---

## 1. Q1：`SMMU-PROBE-BREADCRUMB` 全序列

### 1.1 三次 probe 概览

`ffs-capture.bin`（4 MiB ramoops，sha256 `b170b2389836a24d655f64c2055bcd44c4aa8c34ed9eeaeb6d9a37104f9ec5a5`）中共 **65 条** breadcrumb，分为三段：

| 次数 | 起止时间 | 线程 | 步数 | 最后一步 | 结果 | 触发者 |
|---|---|---|---:|---|---|---|
| 1 | 9.639161 → 9.642153 | T1（init，`finit_module` 同步） | 7 | `probe_exit_impl_init ret=-517` | `-EPROBE_DEFER` | init 加载 `arm_smmu.ko` |
| 2 | 9.643846 → 9.644001 | T123（deferred probe kworker） | 7 | `probe_exit_impl_init ret=-517` | `-EPROBE_DEFER` | `arm_smmu` driver 注册后立即触发的 deferred probe |
| 3 | 9.665748 → 9.668586 | T123 | 51 | `probe_success_exit ret=0` | **成功** | GCC/GDSC provider 注册完成后的 deferred probe |

模块加载日志的时序需要正确解读：`loadrep_params()` 是 `finit_module()` **返回后**才打印 `FX3DIAG: load <path> rc=`。因此 9.639 的 probe 发生在 `finit_module` 内部，9.643371 的 `load /modules/arm_smmu.ko rc=0` 是加载返回；`rc=0` 只代表模块加载成功，设备仍然 deferred。

### 1.2 第一次与第二次（相同 7 步）

```text
9.639161 T1   probe_entry                ret=0
9.639241 T1   tbu_create_entry           ret=0
9.639250 T1   tbu_populate_before        ret=0
9.642120 T1   tbu_populate_after         ret=0
9.642131 T1   tbu_register_before        ret=0
9.642148 T1   tbu_register_after         ret=-22   ← platform 151a1000.anoc_1_pcie_tbu: TBU failed probe
9.642153 T1   probe_exit_impl_init       ret=-517  ← -EPROBE_DEFER
```

第二次（9.643846）逐字相同，说明 deferred probe 被“driver 注册”事件立刻重新触发，但供应商仍未就绪，属于**无进展的快速重试**。

### 1.3 第三次（51 步，完整序列）

```text
 1 9.665748 probe_entry                0
 2 9.665817 tbu_create_entry           0
 3 9.665832 tbu_populate_before        0
 4 9.665854 tbu_populate_after         0
 5 9.665862 tbu_register_before        0
 6 9.665892 tbu_register_after         0
 7 9.665900 tbu_create_exit            0
 8 9.665908 impl_init_after            0
 9 9.666405 power_on_before            0
10 9.666414 power_on_after             0
11 9.666423 cfg_probe_call_before      0
12 9.666430 cfg_probe_entry            0
13 9.666438 cfg_sec_cfg_before         0
14 9.666445 cfg_sec_cfg_after          0
15 9.666468 cfg_id0_before             0
16 9.666493 cfg_id0_after              0
17 9.666539 cfg_id1_after              0
18 9.666560 cfg_id2_after              0
19 9.666570 cfg_impl_before            0
20 9.666578 sacr_cfg_entry             0
21 9.666585 sacr_read_before           0
22 9.666596 sacr_read_after            0
23 9.666611 sacr_write_after           0
24 9.666621 sacr_readback_after        0
25 9.666629 sacr_cfg_exit              0
26 9.666636 cfg_impl_after             0
27 9.666660 cfg_probe_success_exit     0
28 9.666667 cfg_probe_call_after      0
29 9.666676 irq_request_before         0
30 9.666968 irq_request_before         0
31 9.667129 irq_requests_done          0
32 9.667217 iommu_device_register_before 0
33 9.667229 iommu_device_register_after  0
34 9.667238 reset_call_before          0
35 9.667245 reset_entry                0
36 9.667264 reset_sgfsr_after          0
37 9.667272 reset_s2cr_loop_after      0   ← 距 SGFSR 仅 8 µs
38 9.667287 reset_tlbi_after           0
39 9.667294 reset_scr0_read_before     0
40 9.667305 reset_scr0_read_after      0
41 9.667313 reset_tlb_sync_before      0
42 9.667328 reset_tlb_sync_after       0
43 9.667335 reset_scr0_write_before    0
44 9.667348 reset_scr0_write_after     0
45 9.667356 reset_exit                 0
46 9.667364 reset_call_after           0
47 9.667371 smr_mask_test_before       0
48 9.667396 smr_mask_test_after        0
49 9.667404 interrupt_selftest_before  0
50 9.667411 interrupt_selftest_after   0
51 9.668586 probe_success_exit         0
```

解码后的硬件信息（同一次 capture）：

```text
9.666453 arm-smmu 15000000.apps-smmu: probing hardware configuration...
9.666460 arm-smmu 15000000.apps-smmu: SMMUv2 with:
9.666501     stage 1 translation
9.666508     non-coherent table walk
9.666515     (IDR0.CTTW overridden by FW configuration)
9.666524     stream matching with 87 register groups
9.666547     74 context banks (0 stage-2 only)
9.666644     Supported page sizes: 0x61311000
9.666652     Stage-1: 36-bit VA -> 36-bit IPA
```

### 1.4 为什么早加载、以及“早加载”到底做了什么

**证据链（CONFIRMED）：**

1. `qsmmuv500_create()` 在 `of_platform_populate()` 后调用 `device_for_each_child(…, qsmmuv500_tbu_register)`（`arm-smmu-qcom.c:2877-2939`，调用点 2930）。
2. `qsmmuv500_tbu_register()` 的第一道检查是 `if (!dev->driver) { dev_err("TBU failed probe, QSMMUV500 cannot continue!"); return -EINVAL; }`（`arm-smmu-qcom.c:2664-2670`）。本次日志中正是 `151a1000.anoc_1_pcie_tbu` 没有 driver，返回 **-22**。
3. `qsmmuv500_create()` 只要 `device_for_each_child` 非 0，就 `return ERR_PTR(-EPROBE_DEFER)`（2933-2934），于是 probe 打印 **-517**。
4. TBU 为什么没有 driver：`qsmmuv500_tbu_probe()` 首先调用 `arm_smmu_init_power_resources(dev)`（`arm-smmu-qcom.c:1612-1640`）。该函数依次做：
   - `devm_clk_get()`：PCIe TBU 节点有 `clock-names = "gcc_aggre_noc_pcie_tbu_clk"`，而 GCC provider 尚未注册 → `-EPROBE_DEFER`；
   - `devm_regulator_bulk_get()`：`mnoc_hf_*`/`mnoc_sf_*` TBU 的 `vdd-supply` 指向 `hlos1_vote_mmnoc_mmu_tbu_*_gdsc`（DT phandle 0x17c/0x17d/0x17e/0x17f），GDSC regulator 尚未注册 → `-EPROBE_DEFER`。
5. 时间戳完全对应：`gcc-sm8250` 在 **9.659327** 打印 “Registered GCC clocks”；`gdsc-regulator` 在 **9.660123–9.665474** 逐个绑定 GDSC（`mvs0_gdsc`…`titan_top_gdsc`）；第三次 probe 在 **9.665748**，即最后一个 GDSC 之后 **0.27 ms**。

**结论：** 早加载让 `apps-smmu` 在 9.639 就注册为 deferred 设备，由内核在 GCC/GDSC provider 就绪后自动重试；它**没有**让 probe 在 GCC 之前完成。真正让 probe 越过 reset 的是 `qcom,skip-init`，不是“早”。

**必须修正的前提：ICC 不在依赖链中。**

- `arm_smmu_init_interconnect()` 只有在 DT 存在 `interconnects` 时才调用 `devm_of_icc_get()`（`arm-smmu-qcom-pm.c:283-304`）。
- 本 DTB 的 `apps-smmu@15000000` 只有旧的 `qcom,msm-bus` 属性，**没有** `interconnects`；10 个 TBU 子节点也没有。
- 因此 ICC 不会导致 `-EPROBE_DEFER`。本次依赖链是 **GCC（PCIe TBU clock）+ GDSC（HF/SF TBU vdd）**，不是 ICC。

**“早加载在 GCC 前读 ID 成功”不成立。**

- 前两次 probe 都在 `impl_init` 阶段退出，**根本没有执行 `cfg_probe`/ID0 读**。
- 另一次 `s1-smmuread` 运行在 GCC 之前用裸模块读了 `0x15000000`，得到 `id0=0x00240406 id1=0x00000000 id2=0x00000000`（9.676683）。按 5.15 的位域（`ARM_SMMU_ID0_NUMSMRG` 为 bit7:0、`ARM_SMMU_ID1_NUMCB` 为 bit7:0）这对应 6 个 mapping group、0 个 CB，与 GCC 之后驱动的解码（87 groups、74 CB）**矛盾**。
- 因此 GCC 之前的寄存器视图**不可信**；具体原因（TCU/NoC 隐式时钟未开、低功耗状态、未建模的 clock gate）为 **HYPOTHESIS**。这也说明 TBU deferral 反而起了保护作用：它把 `cfg_probe` 推迟到 GCC/GDSC 就绪之后。

---

## 2. Q2：4.19 与 5.15 的 `qcom,skip-init` 语义对比

### 2.1 4.19 的实现

`lineage-4.19-arm-smmu.c:4889-4951`：

```c
static void arm_smmu_device_reset(struct arm_smmu_device *smmu)
{
    /* clear global FSR */
    reg = readl_relaxed(...sGFSR);
    writel_relaxed(reg, ...sGFSR);

    if (!(smmu->options & ARM_SMMU_OPT_SKIP_INIT)) {
        for (i = 0; i < smmu->num_mapping_groups; ++i)
            arm_smmu_write_sme(smmu, i);          // S2CR + SMR
        arm_smmu_context_bank_reset(smmu);        // sACR/ACTLR + 全部 CB
    }

    writel_relaxed(QCOM_DUMMY_VAL, ...TLBIALLH);
    writel_relaxed(QCOM_DUMMY_VAL, ...TLBIALLNSNH);

    reg = readl_relaxed(...sCR0);
    /* fault reporting / VMIDPNE / PTM / clear CLIENTPD / USFCFG / FB / BSU / ... */
    arm_smmu_tlb_sync_global(smmu);
    writel(reg, ...sCR0);

    arm_smmu_arch_device_reset(smmu);             // qsmmuv500_arch_ops 为空 → no-op
}
```

`arm_smmu_context_bank_reset()`（`lineage-4.19-arm-smmu.c:4845-4887`）在 skip 区内还包含：

- 读 ID7、读 sACR、清 `ARM_MMU500_ACR_CACHE_LOCK`、置 `ARM_MMU500_ACR_SMTNMB_TLBEN`、写 sACR；
- 每个 CB：`arm_smmu_write_context_bank(smmu, i, 0)`（CBAR/CBA2R/TCR/TTBR/MAIR/SCTLR）、写 CB_FSR、读改写 CB_ACTLR 清 `CPRE`。

### 2.2 5.15 补丁的精确 diff

`source/patched/` 是“breadcrumb-only”树；`kernel/` 是实际构建树（breadcrumb + skip-init）。两者差异只有 3 处（`diff -u source/patched/arm-smmu.c kernel/.../arm-smmu.c`）：

```diff
@@ -99,6 +99,7 @@ static struct arm_smmu_option_prop arm_smmu_options[] = {
     { ARM_SMMU_OPT_MULTI_MATCH_HANDOFF_SMR, "qcom,multi-match-handoff-smr" },
     { ARM_SMMU_OPT_STATIC_CB, "qcom,enable-static-cb"},
+    { ARM_SMMU_OPT_SKIP_INIT, "qcom,skip-init" },
     { 0, NULL},
 };
@@ -3176,17 +3177,19 @@ static void arm_smmu_device_reset(...)
 #else
-    /*
-     * Reset stream mapping groups: ...
-     */
-    for (i = 0; i < smmu->num_mapping_groups; ++i)
-        arm_smmu_write_sme(smmu, i);
+    if (!(smmu->options & ARM_SMMU_OPT_SKIP_INIT)) {
+        /*
+         * Reset stream mapping groups: ...
+         */
+        for (i = 0; i < smmu->num_mapping_groups; ++i)
+            arm_smmu_write_sme(smmu, i);
 
-    /* Make sure all context banks are disabled and clear CB_FSR  */
-    for (i = 0; i < smmu->num_context_banks; ++i) {
-        arm_smmu_write_context_bank(smmu, i);
-        arm_smmu_cb_write(smmu, i, ARM_SMMU_CB_FSR, ARM_SMMU_FSR_FAULT);
+        /* Make sure all context banks are disabled and clear CB_FSR  */
+        for (i = 0; i < smmu->num_context_banks; ++i) {
+            arm_smmu_write_context_bank(smmu, i);
+            arm_smmu_cb_write(smmu, i, ARM_SMMU_CB_FSR, ARM_SMMU_FSR_FAULT);
+        }
     }
 #endif
```

`arm-smmu.h` 只加了一行：

```diff
+#define ARM_SMMU_OPT_SKIP_INIT        (1 << 1)
```

`arm-smmu-qcom.c` 无改动（`diff` 为空）。补丁规模：`arm-smmu.c` +13/−10（净 +3 行，4436→4439），`arm-smmu.h` +1。

**调用顺序（CONFIRMED）：** `parse_driver_options(smmu)` 在 `arm_smmu_device_probe()` 的 4081 行调用，位于 `arm_smmu_device_cfg_probe()`（4029）之后、`arm_smmu_device_reset()`（4106）之前。因此 `qcom,skip-init` **只影响 reset**；cfg_probe 里的 ID0/ID1/ID2 读与 `qsmmuv500_cfg_probe` 的 sACR 读写在 skip 与非 skip 两种模式下都会执行。这也是为什么 Q3 的嫌疑范围可以收窄到 reset 内的 SME/CB 循环。

注意：4.19 的 `ARM_SMMU_OPT_SKIP_INIT` 是 `(1 << 2)`（`lineage-4.19-arm-smmu.c:264`）；5.15 树里 `(1 << 2)` 已被 `ARM_SMMU_OPT_3LVL_TABLES` 占用，因此改用空闲的 `(1 << 1)`。在本树中 bit1 无其他用户，**无冲突**。

### 2.3 操作级对照

| reset 内操作 | 4.19 无 skip | 4.19 skip | 5.15 无 skip | 5.15 skip（本次） | 本次 capture 证据 |
|---|---|---|---|---|---|
| sGFSR read + W1C write | 执行 | **执行** | 执行 | **执行** | `reset_sgfsr_after` |
| 87× S2CR + 87× SMR（SME 循环） | 执行 | **跳过** | 执行 | **跳过** | 8 µs 内越过 `reset_s2cr_loop_after` |
| 74× CB_SCTLR=0 + CB_FSR（5.15） | — | — | 执行 | **跳过** | 同上 |
| 4.19 CB 全配置（CBAR/TTBR/MAIR/ACTLR） | 执行 | **跳过** | 无此循环 | 无 | — |
| sACR 清 CACHE_LOCK | 在 CB reset 内执行 | **跳过** | 在 `qsmmuv500_cfg_probe` 中**始终执行** | **执行** | `sacr_read/write/readback`，无 WARN |
| sACR 置 SMTNMB_TLBEN | 执行 | 跳过 | 5.15 不设置 | 不设置 | — |
| ACTLR.CPRE 清除 | 执行 | 跳过 | 5.15 reset 不做 | 不做 | — |
| TLBIALLH / TLBIALLNSNH | 执行 | **执行** | 执行 | **执行** | `reset_tlbi_after` |
| sCR0 read + 改位 | 执行 | **执行** | 执行 | **执行** | `reset_scr0_read_*` |
| global TLB sync | 执行 | **执行** | 执行 | **执行** | `reset_tlb_sync_*` |
| sCR0 write（清 CLIENTPD 等） | 执行 | **执行** | 执行 | **执行** | `reset_scr0_write_*` |
| impl/arch reset 回调 | arch（qsmmuv500 空） | 同左 | `impl->reset`（qsmmuv500 未设置） | 同左 | — |

### 2.4 判定

- **核心语义等价（CONFIRMED）：** 两者都保证在 skip 模式下不重写 stream matching（S2CR/SMR）和 context bank 配置，同时仍清 sGFSR、发 TLBI、读改写 sCR0、做 TLB sync。本次 capture 的 8 µs 窗口和后续步骤证明 5.15 走的正是这条路径。
- **不是逐指令等价（CONFIRMED）：**
  1. 4.19 的 skip 会连 sACR 的 CACHE_LOCK 清除和 SMTNMB_TLBEN 一起跳过；5.15 的 sACR 清 CACHE_LOCK 在 `cfg_probe` 中**始终执行**，且不设置 SMTNMB_TLBEN。
  2. 4.19 的 CB reset 写整套 CB 寄存器；5.15 的 CB 循环在 `cfg == NULL` 时只写 `SCTLR=0` 和 `CB_FSR`（`arm-smmu.c:1227-1233`），范围更窄。
  3. 4.19 在写 sCR0 之后调用 `arch_device_reset`；5.15 在写 sCR0 之前调用 `impl->reset`。对 `qsmmuv500_impl` 而言 `.reset` 不存在，所以本次无实际差异。
  4. option 位不同（`1<<2` vs `1<<1`），但各自树内唯一。
- **对本次挂起规避而言，关键等价点成立：** 不写 S2CR/SMR，不写 CB_SCTLR/CB_FSR。

---

## 3. Q3：旧 D1/S1 为什么在 reset 挂，最可能是哪个写？

### 3.1 现有证据能确认什么

**CONFIRMED：**

1. `s1-early2`（2026-11-30 09:20:06 启动，image sha `3e5ed455…`）失败：没有 FFS capture，约 41 s 后回到 stock recovery，`capture_ok=0`。
2. `s1-early3`（09:23:55 启动，image sha `e15ef163…`）成功：同一 init/DTB 包，`probe_success_exit ret=0`，随后 UDC、gadget、kexec 全部完成。
3. 两次之间，构建侧唯一在时间上紧邻的变化是：
   - `kernel/.../arm-smmu.c` mtime **09:23:03**（加入 skip-init hunk）
   - `arm_smmu.ko` mtime **09:23:05**
   - `build_s1_early.py` mtime 09:23:19，`s1-early.img` mtime 09:23:35
   - 旧 `source/patched/`（22:26）**没有** skip-init，只有 breadcrumb；`kernel/` 才有。
4. 更早的 `D1-E0`（`arm_smmu.ko` 无 skip-init、无 breadcrumb，iommus 保留，GCC/GDSC 已就绪）同样失败：60 s 回 stock，`capture_ok=0`。

**因此：** “有 skip-init 的 S1 成功、无 skip-init 的 early2/D1-E0 失败”在**启动结果层面是 CONFIRMED**；唯一变量是 skip-init 这一结论是 **HYPOTHESIS（强）**，因为 early2 的 image 已被覆盖，无法重新解包核对。

**UNKNOWN：**

- early2/D1-E0 的 5.15 dmesg 没有留存（reserve5 全是 4.19 记录，FFS reader 从未启动），所以**无法确认具体挂在哪一条 MMIO**。
- “PS_HOLD 在同一位置”不能作为机制证据：`PM: HARD RESET by PS_HOLD` 这行也出现在成功运行的 stock recovery dmesg 中（`fx3_device_analysis/PROGRESS.md` 的 `GEMINI_PS_HOLD_RECHECK_20261129` 已复核），它可能是 bootloader/上一次开机的残留原因，不是失败签名。**因此“同一位置 PS_HOLD”本身标 UNKNOWN。**

### 3.2 读与写的分类

以本次成功 capture 为准：

| 类别 | 操作 | 结果 | 结论 |
|---|---|---|---|
| 读 | `ID0`/`ID1`/`ID2` | `cfg_id0/1/2_after ret=0` | 读路径正常（GCC 之后） |
| 读 | `sACR` 读 | `sacr_read_after ret=0` | 正常 |
| 读 | `sACR` 写后回读 | `sacr_readback_after ret=0`，无 `WARN_ON(CACHE_LOCK)` | 写生效，CACHE_LOCK 已清 |
| 写 | `sGFSR` W1C | `reset_sgfsr_after ret=0` | 安全 |
| 写 | `TLBIALLH`/`TLBIALLNSNH` | `reset_tlbi_after ret=0` | 安全 |
| 写 | `sCR0`（清 CLIENTPD、开 fault reporting、USFCFG=0） | `reset_scr0_write_after ret=0` | 安全 |
| 写 | SMR mask 测试对 SMR[0] 的两次写 | `smr_mask_test_after ret=0` | 安全（但具破坏性，见 Q4） |
| 写 | 87× S2CR + 87× SMR | **未执行**（skip） | 未验证 |
| 写 | 74× CB_SCTLR + 74× CB_FSR | **未执行**（skip） | 未验证 |

**结论：** 所有“全局寄存器写”和所有“读”在本次启动中都被证明可完成；**唯一没有被本次成功路径覆盖的，就是 SME 循环与 CB 循环中的写**。因此，若旧运行确实进入了 reset（这是 HYPOTHESIS），挂点只能落在这一段；若它死在更早的路径，本节的排除法不适用。

### 3.3 候选写与排序

**H1（第一假设）：`arm_smmu_write_context_bank()` 对某个 firmware/secure context bank 写 `CB_SCTLR=0`（以及 `CB_FSR`）。**

理由：

- 5.15 在 probe 时所有 `smmu->cbs[i].cfg == NULL`，所以该函数只写 `CB_SCTLR=0`（`arm-smmu.c:1227-1233`），随后写 `CB_FSR=FAULT`（`arm-smmu.c:3189-3192`）。
- QCOM 平台常把部分 CB 留给 TZ/固件；非安全侧写 secure CB 可能触发 XPU/TZ violation，表现为立即 hard reset/PS_HOLD。
- 4.19 的 `qcom,skip-init` 正是为了不碰这些 CB；5.15 的 `CONFIG_QTI_QUIN_GVM` 分支也专门用 `if (!smmu->s2crs[i].pinned)` 保护 pinned CB（`arm-smmu.c:3174-3178`）。这两处设计意图都指向“CB 不能盲写”。
- 74 个 CB 中只要有一个 secure CB，循环就会在到达它时死掉；这与“无任何后续日志”的硬复位一致。

**H2（第二假设）：`arm_smmu_write_sme()` 重写某个 live/secure stream 的 `S2CR`/`SMR`。**

理由：

- SME 循环把全部 87 个 group 改成 `S2CR=BYPASS`、`SMR` invalid；如果某个 group 正被固件使用（或属于 secure group），改配置会破坏正在进行的 traffic，或以 XPU violation 形式硬复位。
- `CONFIG_QTI_QUIN_GVM` 分支同样用 `pinned` 跳过 firmware SMR，说明 S2CR 也在保护范围内。
- 但 S2CR 写通常是“配置错误导致后续 DMA 挂”，不如 CB_SCTLR 直接触发硬复位那么立即；因此排第二。

**H3（已排除）：sGFSR/TLBI/sCR0/sACR 写。** 这些在 skip 路径中全部执行且 ret=0，没有 WARN/ fault；若是它们，S1 不可能成功。

**H4（已排除）：TBU/GDSC。** 三次 probe 的第 3 次在 TBU 全部 bind 后才进入 reset；TBU GDSC vote 的 D1-E0 试验也没有解决问题（`d1e0-tbu-vote-result-20261129.md`）。

**H5（已排除，针对 post-GCC 运行）：ID0 读。** D1-E0 在 GCC 之后加载，ID 读正常；S1 的 `cfg_id0_after` 也正常。

### 3.4 如何把 HYPOTHESIS 变成 CONFIRMED

建议下一次诊断运行（不改功能，只加日志）二选一：

1. **分段 breadcrumb：** 在 SME 循环每 8 个 idx 打印 `idx`、`raw_smr/raw_s2cr`；在 CB 循环每 8 个 idx 打印 `idx`、`cb->cfg` 是否为 NULL。最后一条日志就是挂点区间。
2. **二分循环：** 只启用 CB 循环（`skip_sme=1, skip_cb=0`）与只启用 SME 循环（`skip_sme=0, skip_cb=1`）两个构建，单变量区分 H1/H2。前者若死、后者若活，H1 成立；反之 H2。

注意：这两种都需要新模块/新镜像，属于下一次受控实验，不在本报告范围内。

---

## 4. Q4：S1 成功后的 SMMU 状态

### 4.1 `apps-smmu` 是否真正 bound

**CONFIRMED。**

- `iommu_device_register_before/after ret=0`（9.667217/9.667229），`probe_success_exit ret=0`（9.668586）。
- 15.738461 与 15.785854 的 `FX3DIAG: IOMMU-STAGEA-BOUNDARY` 明确打印：
  `apps_smmu_match=1 apps_smmu_driver=../../../../bus/platform/drivers/arm-smmu`
  这是 `/sys/bus/platform/devices/15000000.apps-smmu/driver` 指向 `arm-smmu` 的 symlink，即设备已绑定驱动。
- `module_load_rc/arm_smmu.ko = 0`（`ffs-validation.json`）。
- 从 SMMU 绑定（9.67 s）到 41.7 s kexec 的整个 capture 窗口内，没有 SMMU 相关的 `Unhandled context fault`、`global fault`、`WARN`、`BUG`、`Oops`、`SError`（1.54 s 的 `unable to open an initial console` 与本路径无关）。

### 4.2 SMR mask 测试

- `smr_mask_test_before/after ret=0`（9.667371/9.667396）：函数**执行完毕且未挂**。
- 但该函数是 `void`，没有 pass/fail 返回；它只做：
  - 找第一个软件认为“free”的 SMR（`smmu->smrs[i].valid == false`）；
  - 写 `SMR(i) = ID(streamid_mask)`，读回；
  - 写 `SMR(i) = MASK(streamid_mask)`，读回；
  - 用读回值更新 `streamid_mask` / `smr_mask_mask`（`arm-smmu.c:1845-1887`）。
- **CONFIRMED 的副作用：** 由于 skip-init 没有清 HW SMR，而 `smmu->smrs[]` 是 `devm_kcalloc` 出来的全零数组，`i` 从 0 开始；测试结束后 `SMR(0)` 被写成 `MASK` 值且 **VALID=0**（`arm_smmu_write_smr()` 只在 `smr->valid` 时置 VALID，`arm-smmu.c:1802-1811`）。也就是说，**bootloader 留在 SMR0 的映射被测试破坏**。
- **UNKNOWN：** 测试读回的实际 mask 宽度没有打印，无法从日志确认 36-bit/16-bit 等具体值；也不能据此声称“现有 mapping 的 mask 正确”。

### 4.3 中断自测

**CONFIRMED：没有真正测试。**

- `kernel/.config` 中 `CONFIG_ARM_SMMU_SELFTEST` 未设置；`arm_smmu_interrupt_selftest()` 的 `#else` 是空函数（`arm-smmu.c:333-337`）。
- 日志中也没有 `Interrupt selftest completed...` / `Tested N contexts, received M interrupts`。
- 因此 `interrupt_selftest_before/after ret=0` 只证明“调用了一个空函数”，**不是**中断路径通过。

### 4.4 stream matching / context bank 是否保留 bootloader 配置

**CONFIRMED（按构造）：是。**

skip-init 跳过之后：

| 寄存器/状态 | 当前归属 | 说明 |
|---|---|---|
| `SMR[1..86]` / `S2CR[1..86]` | bootloader | 未被驱动读写 |
| `SMR[0]` | **已被 `test_smr_masks` 破坏** | 写为 MASK 值、VALID=0 |
| `S2CR[0]` | bootloader | 未被写（测试只写 SMR） |
| `CBAR/CBA2R/TCR/TTBR/MAIR/SCTLR/ACTLR` | bootloader | 全部未写 |
| `sCR0` | 内核 | 清 CLIENTPD、开 fault reporting、USFCFG=0（unmatched bypass）、清 FB/BSU、SHCFG=NSH |
| `sGFSR` | 内核 | 读后 W1C |
| TLB | 内核 | TLBIALLH/NSNH + global sync |
| `sACR` | 内核 | 清 CACHE_LOCK（`cfg_probe` 中执行） |

**软件模型却是空的（CONFIRMED）：**

- `arm_smmu_device_cfg_probe()` 分配 `smmu->smrs` 并清零（`arm-smmu.c:3554`），所有 `smrs[i].valid=false`；`s2crs[]` 为默认值；`context_map` 为空。
- `arm_smmu_handoff_cbs()` 在 `CONFIG_MSM_TZ_SMMU` 未定义时只读 DT `qcom,handoff-smrs`（`arm-smmu.c:3315-3342`）。本树没有该 config（`autoconf.h`/`.config` 均无），DT 也没有 `qcom,handoff-smrs`（`grep -c` = 0），所以它**直接返回 0，没有扫描 HW SMR/S2CR**。
- 结论：内核不知道哪些 SMR/CB 仍被固件占用；`context_map` 为空意味着后续 consumer attach 会从 index 0 开始分配。

### 4.5 skip-init 的代价（本次已实际发生/潜在）

1. **SMR0 被自测破坏**（已发生）。本次没有 consumer，所以没有立即后果；但这是“skip-init + 空 handoff + test_smr_masks”组合的真实副作用。
2. **SME/CB 分配可能撞上 bootloader 条目**（潜在，S2 的核心风险）。第一个 attach 的 consumer 会拿到 SMR 0；第一个 S1 domain 会从 `num_s2_context_banks = 0` 开始拿到 CB 0，并写入 CBAR/TTBR/SCTLR。若 CB0/SMR0 仍属于固件，就可能重复 Q3 的硬复位。
3. **没有 firmware stream 的隔离模型**：未匹配 stream 在 `disable_bypass=0` 下走 bypass；这对 bring-up 是安全的，但不能用于 DMA 隔离结论。
4. **调试/故障归属变弱**：由于驱动不知道 live mapping，后续出现 SMMU fault 时无法区分是内核 mapping 错误还是固件遗留。

---

## 5. Q5：S2 的精确改动清单

S2 的目标：恢复 `ssusb@a600000/iommus`，让 USB DMA 真正经过 apps-SMMU，并恢复真实 pullup（不再跳过 `dwc3_gadget_pullup`）。**不以删除 iommus 作为最终方案。**

### 5.1 前置门（必须先满足）

1. `apps-smmu` 必须先在 S1 配置下 bound（本次已满足）。
2. DTB 必须**同时**具备：
   - `apps-smmu@15000000/qcom,skip-init`（保留，否则会回到 Q3 的 reset 写）；
   - `apps-smmu@15000000/#iommu-cells = <2>`；
   - `ssusb@a600000/iommus = <&apps_smmu 0x0 0x0>`；
   - `ssusb@a600000/qcom,iommu-dma = "atomic"` 与 `qcom,iommu-dma-addr-pool = <0x90000000 0x60000000>`（已存在）。
3. `arm_smmu.ko` 仍为 S1 的 skip-init + breadcrumb 版本（sha256 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`）。
4. 建议先决定是否加 **handoff 扫描**（见 5.6）；S2 单消费者运行已证明本次 attach 可通过，但多 consumer/更多 stream 时这是降低结构性风险的关键。

### 5.2 DTB 版本与精确文件

S1 当前 DTB（无 ssusb iommus）：

- `msm-dwc3-consumer-stage-d1-20261129/d2/dtb-v3e.dtb`
- sha256 `44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec`
- 解包后：`s1_d2.dts`，`apps-smmu` 节点在 11469 行，`qcom,skip-init` 在 11474 行，`ssusb@a600000` 在 17166 行，**无** `iommus`。

S2 应使用（与 S1 仅差一行）：

- `msm-dwc3-consumer-stage-d1-20261129/d1e/dtb-v3e.dtb`
- sha256 `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d`
- 572341 bytes（S1 为 572317 bytes，+24 bytes）
- 解包 diff（`s2-iommus-20261130/dtb/decompiled/diff_s1_d2__d1e.diff`）**只有一行**：
  ```diff
  @@ -17167,6 +17167,7 @@
              reg-names = "core_base";
  +           iommus = <0x47 0x00 0x00>;
              qcom,iommu-dma = "atomic";
  ```
- `0x47` 就是 `apps-smmu@15000000` 的 phandle；`#iommu-cells=2`，所以三元组是 `<phandle sid mask>` = SID 0、mask 0，与 stock 4.19 的 USB 配置一致。
- **不要**用 `combined.dts` 对应的 DTB：它与 `d1e` 只差 `dr_mode`（`drd` vs `otg`），会引入额外变量。S1 已验证 `otg` 路径（dwc3 被强制为 gadget）。

离线校验命令（只读）：

```bash
sha256sum d1e/dtb-v3e.dtb
# 期望 33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d

strings -a d1e/dtb-v3e.dtb | grep -c 'qcom,skip-init'   # >=1
# 解包后确认 ssusb 节点含 iommus，apps-smmu 节点含 qcom,skip-init
```

### 5.3 init 的精确改动

以 `msm-dwc3-consumer-stage-d1-20261129/s1_early/init_kexecfull.c` 为基线（sha256 `5cc659a2febf1b5ee1eb4704e3ff872356c6e223b67574d0313e5123958a709a`）：

1. **删除**第 1781 行：
   ```c
   loadrep("/modules/dwc3-no-pullup.ko");
   ```
   这是 S2 恢复真实 pullup 的唯一必需 init 改动。保留 `dwc3-msm.ko` 的加载与 configfs ACM gadget 组合、`write_UDC`、`verify_UDC`。
2. **保留** S1 的早加载块（第 1640-1646 行），顺序不变：
   ```c
   loadrep_params("/modules/qcom-scm.ko", "...");
   loadrep("/modules/secure_buffer.ko");
   loadrep("/modules/iommu-logger.ko");
   loadrep("/modules/qcom_iommu_util.ko");
   loadrep_params("/modules/arm_smmu.ko", "disable_bypass=0");
   klog("FX3S1: early_arm_smmu before_gcc=1");
   loadrep("/modules/gcc-sm8250.ko");
   ```
   - 不要改成“gcc 之后再加载 arm_smmu”：这样会丢掉 deferred-probe 的保护（GCC 前的寄存器视图不可信），也会让 S2 与 S1 产生额外变量。
   - `disable_bypass=0` 保持不变：未匹配 stream 仍走 bypass，避免固件遗留 stream 触发 fault。
3. **修正**第 1861 行的 phase banner（当前是过时字符串）：
   ```c
   // 旧：arm_smmu_load=0 ... dt_ssusb_iommus=removed
   // 新：arm_smmu_load=1 dt_ssusb_iommus=present
   ```
   仅日志，不影响功能，但避免后续证据误读。
4. **建议新增**一个只读验收点（在 dwc3 probe 之后）：
   ```c
   // 在 /sys/kernel/iommu_groups/*/devices/ 中查找 a600000.ssusb
   // 打印 group 号；找不到则打印 IOMMU-GROUP ssusb=absent
   ```
   这比 `dwc3 msm iommu domain not available` 更可靠（后者查的是 dwc3 子设备，可能本来就没有自己的 group）。

### 5.4 模块与参数

- `arm_smmu.ko`：不重建，沿用 S1 构建（skip-init + breadcrumbs）。
- `dwc3-msm.ko`：沿用 S1 包中的版本；**不要**加 `gdsc_only=1`（S1 的 `gdsc_only=0` 已让 PHY init/UDC 正常工作）。
- `dwc3-no-pullup.ko`：从 initramfs 移除或至少不再 `loadrep`；保留文件不会有害，但不加载。
- `disable_bypass=0`：保留。

### 5.5 建议拆成 S2a / S2b

为把“attach/翻译配置”与“真实 pullup/EP0 DMA”分开：

| 阶段 | DTB | `dwc3-no-pullup` | 目的 | 成功判据 |
|---|---|---|---|---|
| **S2a** | d1e（带 iommus） | **仍加载**（跳过 pullup） | 只验证 ssusb 作为 IOMMU consumer 能 attach、SME/CB 分配不炸、UDC 仍可 bind | `apps-smmu` bound；ssusb 出现在 iommu group；DWC3 probe_success；UDC PRESENT；无 SMMU fault/复位；capture_ok=1 |
| **S2b** | d1e | **去掉** | 真实 pullup + 首次 EP0 DMA | 主机枚举 22d9:2767；FFS reader 成功；无 fault/复位 |

如果 S2a 就死，问题在 SMMU attach/CB 分配，不在 pullup；如果 S2a 过、S2b 死，问题在 EP0 DMA 路径（与 Opus/Gemini 的 M3 假设一致）。

### 5.6 最大风险与建议的 handoff 预处理

**S2 预判最大风险（已被本次 S2 实机排除最坏形态，但结构性问题仍在）：** `skip-init` 让 HW 保留 bootloader 的 SMR/S2CR/CB，而驱动 `context_map` 为空、`smrs[]` 全无效。ssusb 一旦带 `iommus`：

1. `arm_smmu_probe_device()` → `arm_smmu_master_alloc_smes()`：`arm_smmu_find_sme()` 返回第一个 free index **0**，随后 `arm_smmu_write_sme(0)` 盲写 `S2CR(0)`/`SMR(0)`。
2. 默认 DMA domain attach → `arm_smmu_alloc_context_bank()` 从 `num_s2_context_banks = 0` 开始拿到 **CB 0**，`arm_smmu_write_context_bank()` 写 CBAR/CBA2R/TCR/TTBR/MAIR/SCTLR。
3. 如果 SMR0/CB0（或分配到的后续 index）仍被固件/secure 使用，就会重复 Q3 的写风险，表现为 **ssusb probe 阶段直接硬复位**（可能连 `DWC3-PROBE step=probe_entry` 都看不到，因为 IOMMU attach 发生在 driver probe 之前）。

**建议的预处理（按优先级）：**

- **P1（推荐，模块级）：** 在 `arm_smmu_device_probe()` 中，当 `ARM_SMMU_OPT_SKIP_INIT` 置位时，执行一次 4.19 风格的 HW 扫描：读所有 `SMR(i)`/`S2CR(i)`，把 valid 项填入 `smmu->smrs[]`/`s2crs[]`，把 `S2CR.CBNDX` 标记到 `context_map`，并设 `pinned=true`。这样 `find_sme`/`alloc_context_bank` 会避开固件条目。这是把 4.19 `CONFIG_MSM_TZ_SMMU` 语义补回来的最小改动。
- **P2（更小但覆盖不足）：** 在 DT 加 `qcom,handoff-smrs`，只 pin 指定 SID；它不能保留全部 CB，仍需 P1 的 CB 扫描。
- **P3（不推荐作为最终方案）：** 继续删 iommus；这会回到无翻译 DMA，不能回答 SMMU 问题。
- **P4（诊断）：** 在 S2 前先加 `SMR/CB` 分配日志（`idx`、`sid`、`cbndx`），确认分配到的不是已知 live 条目。

另外，`arm_smmu_test_smr_masks()` 在 skip-init 下会破坏 SMR0（Q4.2）。如果采用 P1，应同时让该测试在 skip-init 时跳过，或确保它使用一个“HW 也确认无效”的槽位。

> **与实机结果的关系（见 5.10）：** S2 单消费者运行已成功 attach，说明本次 SMR0/CB0 的分配没有触发复位；因此 P1 不再是 S2 的阻塞项，而是后续多 consumer、更多 stream 或分配顺序变化时的结构性保障。若只做当前 USB bring-up，可先不引入 P1；若要恢复更多 `iommus` consumer，建议先做 P1。

### 5.7 S2 验收观察点与证伪

| # | 观察点 | 期望（S2a/S2b） | 证伪/含义 |
|---|---|---|---|
| 1 | `SMMU-PROBE-BREADCRUMB step=probe_success_exit ret=0` | 出现 | 不出现 → 先修 SMMU probe，不要谈 USB |
| 2 | `apps_smmu_driver=../../../../bus/platform/drivers/arm-smmu` | 出现 | `<unbound>` → DTB phandle/#iommu-cells 或加载顺序错误 |
| 3 | `/sys/kernel/iommu_groups/*/devices/a600000.ssusb` | 存在，打印 group 号 | 不存在 → ssusb 未成为 IOMMU consumer（iommus 没生效/解析失败） |
| 4 | `DWC3-PROBE step=probe_entry` / `probe_success` | 出现 | 在 attach 阶段就无 probe_entry → SME/CB 分配撞固件（P1 未做） |
| 5 | `dwc3 msm iommu fault handler registered` | 若出现更好；`not available` 不作为硬失败（子设备可能没有自己的 group） | — |
| 6 | `UDC-STATE a600000=PRESENT`、`write_UDC`、`verify_UDC` | 通过 | 失败 → 复合/UDC 路径问题，不是 SMMU |
| 7 | 无 `DWC3-NO-PULLUP` 日志、无 `dwc3_gadget_pullup` 跳过 | S2b 必须满足 | 仍打印 → init 还在加载 no-pullup 模块 |
| 8 | 主机 `lsusb` 出现 `22d9:2767`；FFS `read bytes 4194304` | S2b 成功 | 无枚举 → EP0 DMA/PHY/角色问题 |
| 9 | 无 `Unhandled context fault` / `global fault` / `SError` / `Oops` | 满足 | 有 fault → SID/mask/IOVA/CB 配置错误 |
| 10 | `capture_ok=1`，kexec rc=0 | 满足 | 失败 → 记录最后一条 5.15 日志 |

**关键证伪逻辑：**

- **死在 ssusb attach（无 DWC3 probe_entry）** → 不是 pullup，是 skip-init 的空 context_map 撞固件；停 S2b，先做 P1。
- **UDC 成功、死在 write_UDC/pullup 之后** → 是首次 EP0 DMA（M3 假设），不是 SMMU probe；下一步查 IOVA/NoC vote/SID 0 的 S2CR 配置。
- **SMMU probe 本身失败/再次 deferred** → 检查 DTB 是否误删 `qcom,skip-init`、`#iommu-cells` 是否仍为 2、arm_smmu 是否仍在 GCC 前加载。
- **枚举成功但数据 stall** → 查 `qcom,iommu-dma-addr-pool`、SID mask、IOVA 是否落在 pool 内。

### 5.8 回退

- 立即回退：重新 boot 已知安全的 **D3-NP** 镜像（无 iommus、不加载 arm_smmu、no-pullup），不写任何分区。
- 次级回退：S1-early3 镜像（有 arm_smmu + skip-init、无 iommus、no-pullup），已验证 `capture_ok=1`。
- S2 任何失败都不需要改分区；boot.img 是临时 fastboot boot。

### 5.9 明确不要做的事

- **不要**把“删除 `ssusb/iommus`”当作最终方案；它只是 D1-D/D3-NP 的实验性 bypass，不能用于 DMA 隔离结论。
- **不要**在 S2 去掉 `qcom,skip-init`；那会回到 Q3 的 reset 写风险。
- **不要**在 S2 把 arm_smmu 改到 GCC 之后加载；这会引入额外变量，并失去 deferred-probe 对 GCC 前不可信寄存器视图的保护。
- **不要**在 S2 同时改 `dr_mode`（otg→drd）、加 `interconnects`、改 IOVA pool；一次只动一个变量。

### 5.10 S2 实机后记（本报告完成后出现的证据）

> 说明：本节不是本报告的预测，而是分析期间父会话已完成的 S2 实机结果的核对记录，供把“计划”与“事实”分开。证据：`s2-iommus-20261130/s2-runtime-20261130.md`、`s2-iommus-20261130/report.md`、`exp-boot1/device-logs/usbfix-msm-dwc3-s2-iommus-20261130/`。

**S2 实际执行（CONFIRMED）：**

- 镜像 `s2_iommus/s2-iommus.img`，sha256 `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`，39 个模块（去掉 `dwc3-no-pullup.ko`）。
- DTB 正是本报告推荐的 `d1e`（sha `33e261e6…`，唯一新增 `ssusb/iommus = <0x47 0x00 0x00>`）。
- init 去掉 no-pullup 加载，保留 early arm_smmu 块与 `disable_bypass=0`。
- capture（sha256 `e06302ee28c2d5f4005c495640880bab166af5aa1bb343a660e9474e848219c2`）：
  - `probe_success_exit ret=0`；`stream matching with 87 register groups`、`74 context banks`；
  - `msm-dwc3 a600000.ssusb: Adding to iommu group 0`（16.493200）；
  - `DWC3-PROBE step=probe_success ret=0`；
  - `GADGET step=write_UDC rc=13`、`verify_UDC rc=0`、`GADGET result=BOUND`（25.563247）；
  - 主机 `usb-watch.log` 连续看到 `1d6b:0104 Linux Foundation Multifunction Composite Gadget`；随后 FFS reader `22d9:2767` 成功抓取；
  - 没有 SMMU context/global fault、没有 reset/oops；`capture_ok=1`、`diagnostic_chain_ok=1`。
- `arm-smmu 15000000.apps-smmu: disabling translation` 出现在 41.730792，晚于 UDC BOUND 与枚举，属于 kexec/shutdown 清理，不是 pullup 前的事件。

**这对本报告结论的影响：**

1. **R1（attach 撞车）的最坏形态没有发生**：S2 的 `ssusb` 确实 attach 到 group 0，并写入 SMR0/S2CR0/CB0（或等价分配），但没有硬复位。说明本次 bootloader 留下的 SMR0/CB0 至少对这一次单消费者分配是安全的。
2. **但这不否证 H1/H2**：S2 只写了一个 consumer 的 SME 与一个 CB；无 skip 的 reset 会写 **87 组 SME + 74 个 CB**，范围大得多。S2 的成功不能外推为“去掉 skip-init 也安全”。
3. **结构性债务仍在**：`context_map` 仍为空、`smrs[]` 仍全无效、`qcom,handoff-smrs` 仍不存在；如果后续有更多 consumer（IPA/GPU/显示等）或分配顺序变化，仍可能撞到 bootloader 的 SMR/CB。S2 是单消费者、单次运行的正面样本，不是通用证明。
4. **当前最大剩余风险转移**：从“attach 撞车”转为 **数据面**——`dwc3 msm iommu domain not available` 仍打印（dwc3 子设备的私有 domain 查询未命中），`No interconnects found` / `Using default bus votes` 仍在（DWC3 的 ICC path 为 NULL）。EP0 枚举已过，但 ACM bulk 传输（M5）可能暴露 IOVA/NoC 问题。这与 5.6 的 R1 是不同层级的风险。

---

## 6. 复现与证据命令（全部只读）

```bash
# 1) breadcrumb 全序列
strings -a -n 6 ffs-capture.bin | grep 'SMMU-PROBE-BREADCRUMB'

# 2) 三次 probe 边界
strings -a -n 6 ffs-capture.bin | grep -E 'probe_entry|probe_exit_impl_init|probe_success_exit'

# 3) 关键时间点
strings -a -n 6 ffs-capture.bin | grep -E 'Registered GCC clocks|_gdsc: supplied|early_arm_smmu'

# 4) 5.15 skip-init 与 breadcrumb-only 的差异
diff -u source/patched/arm-smmu.c kernel/drivers/iommu/arm/arm-smmu/arm-smmu.c
diff -u source/patched/arm-smmu.h kernel/drivers/iommu/arm/arm-smmu/arm-smmu.h

# 5) 4.19 对照
sed -n '4889,4951p' smmu-rootcause-audit-20261130/lineage-4.19-arm-smmu.c
sed -n '4845,4887p' smmu-rootcause-audit-20261130/lineage-4.19-arm-smmu.c

# 6) DTB 差异（S1 vs S2 候选）
diff -u s2-iommus-20261130/dtb/decompiled/s1_d2.dts \
        s2-iommus-20261130/dtb/decompiled/d1e.dts
sha256sum msm-dwc3-consumer-stage-d1-20261129/d1e/dtb-v3e.dtb

# 7) 包内 arm_smmu.ko 与构建树一致
#    initramfs 内 modules/arm_smmu.ko sha256 =
#    926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86
```

### 关键证据哈希

| 对象 | SHA-256 |
|---|---|
| `ffs-capture.bin` | `b170b2389836a24d655f64c2055bcd44c4aa8c34ed9eeaeb6d9a37104f9ec5a5` |
| S1 image | `e15ef163c58763576e43c15229945cdd8233732cdba0ea88a983fc5b99726b55` |
| S1 DTB | `44056c1710b3bcc8bf905ef60fd63dab35306d080f7e4ea4dd8f47de950ea7ec` |
| S2 候选 DTB（d1e） | `33e261e6895cb986a9edaceb751f7eb707c3bfde2d73e063bf57a4e547c1132d` |
| `arm_smmu.ko`（skip-init + breadcrumb） | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` |
| kernel Image | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` |
| init source | `5cc659a2febf1b5ee1eb4704e3ff872356c6e223b67574d0313e5123958a709a` |
| early2 image（已被覆盖） | `3e5ed455cf3817899bc4b712d200f9f5ef7bac860ee7ab658a9f3df5adfd87b2` |

---

## 7. 结论总结（约 200 字）

**S1 已 CONFIRMED**：apps-smmu 于 9.667 s 完成 probe 并 bound，capture 与 kexec 成功。**skip-init 是越过 reset 的关键规避性修复，但非完整根因修复**：SMR/S2CR/CB 保留 bootloader 状态，驱动模型为空，SMR0 还被自测破坏；early2 无留存镜像，故“具体致命写”仍是 HYPOTHESIS。**S2 已实机达成 M4**（iommus + 真实 pullup，主机见 `1d6b:0104`），attach 撞车未发生；**最大剩余风险转为数据面**（dwc3-msm 私有 domain 不可用、ICC 为空）以及 skip-init 对后续 consumer 的结构性撞车。删 iommus 只能作回退，不能作最终方案。
