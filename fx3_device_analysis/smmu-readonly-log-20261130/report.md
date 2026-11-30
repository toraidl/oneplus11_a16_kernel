# Find X3 SM8250 5.15 arm_smmu 只读日志模块报告

日期：2026-11-30  
目录：`/home/bruce/kernel_build/fx3_device_analysis/smmu-readonly-log-20261130/`  
性质：**仅离线源码修改、构建和静态/ABI 审计**。未执行 adb/fastboot/su，未刷写或启动设备，未访问设备寄存器，未创建 git commit。

---

## 0. 结论

已交付一个基于 S2 breadcrumb+skip-init 源树的只读日志版 `arm_smmu.ko`。它用于首次上机时读出 bootloader 交接的 SMR/S2CR/CB 状态，并追踪 DWC3 在 SME 分配和 domain attach 时实际使用的 `idx/cbndx`。

| 项 | 值 |
|---|---|
| 新模块 | `module/arm_smmu.readonly-log.ko`（同内容副本 `module/arm_smmu.ko`） |
| 新模块 SHA256 | `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548` |
| size | 2,257,792 bytes |
| patch | `patch/arm-smmu-readonly-log.patch` |
| patch SHA256 | `0d2c5526ee30a8c60c28015cfc364767030fdf7e96703083779a940c566cd355` |
| patched source SHA256 | `aa9ac76cc01377ec6742884d4ba12147d7e4f3ac0a7aeb5b83fbd3eb558066fd` |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| depends | `qcom-scm,qcom_iommu_util,iommu-logger` |
| ABI imports | 163 = 148 kernel + 15 peer |
| CRC mismatch / untracked | 0 / 0 |
| module_layout | `0x0222dd63` |
| S2 回退模块 SHA256 | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` |

与 S2 的 import 差异只有一个：`vscnprintf 0xaa0c318b`。这是为了在实际打印前精确计算每行 FX3 payload 长度，避免保守固定计费过早截断 DWC3 前后的 `FX3SME` 日志。该符号 CRC 与 controlled kernel 完全匹配。

---

## 1. 只读边界

本补丁**没有**实现 handoff pin，也**没有**把硬件状态导入软件模型：

- 不新增或改变 `smmu->smrs[]` 内容；
- 不新增或改变 `smmu->s2crs[]` 内容；
- 不新增 `context_map`/`secure_context_map` bitmap 占用；
- 不新增 `.pinned=true`；
- 不改变 CB 分配逻辑；
- 不新增任何 SMR/S2CR/CB 硬件写；
- baseline 中全部硬件写调用计数和源码顺序保持不变（审计提取的 56 个写调用序列完全一致）；
- `qcom,skip-init` reset gate 原样保留。

新增逻辑只做三类事情：

1. `arm_smmu_gr0_read()` / `arm_smmu_gr1_read()` / `arm_smmu_cb_read()` 读寄存器；
2. `vscnprintf` 计算日志 payload 长度；
3. `dev_info()` 输出日志。

重要边界：baseline 原有的 `arm_smmu_test_smr_masks()` 两次 SMR 写仍保留。这是用户要求的“不要改变任何硬件写序列”；因此本模块不是修复版，也不是完整意义上的全驱动无写模块，而是**新增逻辑只读**的诊断版。

---

## 2. 实现的日志点

### 2.1 reset 后、SMR test 前全量只读快照

调用点位于 patched source line 4274 附近：

```text
arm_smmu_device_reset(smmu);
reset_call_after breadcrumb
fx3smu_dump_mapping_state(smmu);
smr_mask_test_before breadcrumb
arm_smmu_test_smr_masks(smmu);
```

锚点：

```text
FX3SMR: dump_begin groups=%u cbs=%u EXIDS=%u skip_init=%u sCR0=0x%08x
FX3SMR: idx=%u SMR=0x%08x S2CR=0x%08x VALID=%u EXIDS=%u EXIDVALID=%u ID=0x%04x MASK=0x%04x TYPE=%u CBNDX=0x%02x SHCFG=0x%x PRIVCFG=0x%x
FX3SMR: cb=%u SCTLR=0x%08x CBAR=0x%08x CBAR_TYPE=%u VMID=0x%02x BPSHCFG=0x%x IRPTNDX=0x%02x M=%u CFRE=%u CFIE=%u
FX3SMR: dump_end groups=%u cbs=%u valid=%u trans_valid=%u budget_remaining=%d
```

解码规则：

- EXIDS 模式下 `VALID` 来自 `S2CR.EXIDVALID`；
- 非 EXIDS 模式下 `VALID` 来自 `SMR.VALID`，且解码 `MASK` 前清除 bit31，避免 VALID 被误认为 mask bit；
- `TYPE` 使用 S2CR type 枚举：0=TRANS、1=BYPASS、2=FAULT；
- `CBAR_TYPE` 使用 CBAR type 枚举：0=S2_TRANS、1=S1_TRANS_S2_BYPASS、2=S1_TRANS_S2_FAULT、3=S1_TRANS_S2_TRANS。

### 2.2 SMR mask test 前后与写入前后

锚点：

```text
FX3SMRTEST: event=enter groups=%u
FX3SMRTEST: event=select idx=%d SMR_BEFORE=0x%08x
FX3SMRTEST: event=id_probe idx=%d WRITE=0x%08x SMR_AFTER=0x%08x streamid_mask=0x%04x
FX3SMRTEST: event=mask_probe idx=%d WRITE=0x%08x SMR_AFTER=0x%08x smr_mask_mask=0x%04x
FX3SMRTEST: event=done idx=%d streamid_mask=0x%04x smr_mask_mask=0x%04x
```

跳过路径也有锚点：`reason=no_smrs`、`reason=static_cb`、`reason=no_free_sme`。

这些日志可精确回答：测试选择了哪个 idx、该 idx 原 bootloader 值是什么、两次既有写分别改成什么。补丁没有阻止或恢复这些写。

### 2.3 SME allocation / CB allocation / attach

锚点：

```text
FX3SME: ev=alloc_match dev=<dev> SID=0x.... MASK=0x.... IDX=<n> RET=<n> CONFIG=<0|1>
FX3SME: ev=alloc_write dev=<dev> SID=0x.... MASK=0x.... IDX=<n> CBNDX=-1 S2CR_PRE=0x........ S2CR_POST=0x........
FX3SME: ev=cb_alloc dev=<dev> CBNDX=<n> STAGE=<n> CBAR=<n> START=<n>
FX3SME: ev=attach_reuse dev=<dev> SID=0x.... IDX=<n> CBNDX=<n> S2CR_PRE=0x........ S2CR_POST=0x........ TYPE=<n>
FX3SME: ev=attach_write dev=<dev> SID=0x.... IDX=<n> CBNDX=<n> S2CR_PRE=0x........ S2CR_POST=0x........ TYPE=<n>
```

说明：

- `alloc_write` 阶段 domain CB 尚未分配，因此固定 `CBNDX=-1`；真实分配值看 `ev=cb_alloc` 和 attach 行。
- `attach_reuse` 表示软件状态已与目标 `TYPE/CBNDX` 相同，baseline 不会写 S2CR；仍打印前后读值用于确认硬件状态。
- `attach_write` 表示 baseline 原有 `arm_smmu_write_s2cr()` 已执行；`S2CR_PRE/POST` 可核对实际写结果。
- consumer device name 在格式中限制为 48 字符。

### 2.4 输出上限

模块全局 FX3 payload 上限为 32 KiB。每行在输出前由 `vscnprintf` 得到实际长度，再按“payload + tag 开销”扣减 budget；`dev_info()` 自动附加的设备名/时间戳等 kernel metadata 不计入该 FX3 payload budget。耗尽后只打印一次：

```text
log truncated at 32KiB budget
```

---

## 3. 上机应看什么

未执行设备测试；以下是离线给出的解读规程。

### 3.1 先确认 apps-SMMU dump 存在

实机基线日志显示 `15000000.apps-smmu` 有 87 个 stream-matching groups。应优先找：

```text
arm-smmu 15000000.apps-smmu: FX3SMR: dump_begin groups=87 ... skip_init=1
```

如果没有该行，说明模块未加载、日志级别未采集到 info，或 probe 未走到 reset 后；结合既有 `SMMU-PROBE-BREADCRUMB` 定位。

### 3.2 找 DWC3 SID0 的 bootloader 交接项

DWC3 DT 为 `iommus = <0x47 0x00 0x00>`，预期 SID=0、mask=0。重点在 apps-SMMU 的 `FX3SMR: idx=` 行中找：

```text
ID=0x0000 MASK=0x0000 TYPE=0
```

其中 `TYPE=0` 是 TRANS。记录该行的：

- `idx`
- `CBNDX`
- `SHCFG`
- raw `SMR/S2CR`

若存在该项，说明 bootloader 确实可能给 USB SID0 留下了 translation handoff。若不存在，则 handoff-pin 假设本身不成立，后续不应上 pin 版。

也要注意宽 mask 项：即使不是 `MASK=0x0000`，只要 mask 覆盖 SID0，也可能被 `arm_smmu_find_sme()` 复用；需要按实际 mask 判断。

### 3.3 对照 SMR test 是否破坏同一 idx

比较：

```text
FX3SMR idx=<handoff_idx> SMR=<before>
FX3SMRTEST event=select idx=<test_idx> SMR_BEFORE=<same_or_not>
```

若 `test_idx == handoff_idx`，再读 `id_probe/mask_probe` 的 `WRITE/SMR_AFTER`。这可直接证明 baseline mask test 是否覆盖 bootloader entry，以及覆盖后的最终值。

若 `test_idx != handoff_idx`，则 handoff entry 至少不是被该测试直接覆盖；后续问题更可能在 CB 迁移、S2CR 写或 impl/TBU 路径。

### 3.4 对照 DWC3 实际分配

查找：

```text
FX3SME: ev=alloc_match dev=a600000.ssusb SID=0x0000 ... IDX=<idx>
FX3SME: ev=cb_alloc dev=a600000.ssusb CBNDX=<cb>
FX3SME: ev=attach_write dev=a600000.ssusb SID=0x0000 IDX=<idx> CBNDX=<cb> ...
```

或 `attach_reuse` 版本。关键判断：

1. DWC3 的 `IDX` 是否等于 bootloader `ID=0x0000` 的 idx；
2. DWC3 分配到的 `CBNDX` 是否等于 handoff `S2CR.CBNDX`；
3. `S2CR_PRE` 是否仍含 bootloader type/cbndx；
4. `S2CR_POST` 是否被改成 HLOS 分配的 cbndx；
5. 若是 `attach_reuse`，硬件值是否真的已经与软件目标一致。

在当前**无 pin** 设计中，通常预期 `cb_alloc` 从 `context_map` 找一个普通空闲 CB，而不会自动复用 bootloader CB；这正是本只读模块要量化的事实。

### 3.5 对照 CB 状态

用 handoff `CBNDX` 查：

```text
FX3SMR: cb=<cbndx> SCTLR=... CBAR=...
```

重点看：

- `CBAR_TYPE`：0 表示 S2_TRANS，非 0 表示不同 S1/S2 组合；
- `VMID`；
- `SCTLR.M`：1 表示 context bank translation 曾启用；
- `CFRE/CFIE` fault 配置。

若 handoff S2CR 指向的 CB 从未启用或 CBAR 不是预期类型，复用该 CB 的 pin 设计需要重新评估。反之若 SCTLR.M=1 且 type/VMID 合理，则是 bootloader 真 handoff 的强证据。

---

## 4. 回退与证伪条件

回退模块：使用已实机 S2 skip-init 模块，SHA256：

`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`

任一情况应按诊断结果停止，不应直接进入 pin 版：

1. apps-SMMU 没有 `FX3SMR: dump_begin groups=87`：日志链路或 probe 位置不符合预期。
2. `valid=0` 或没有任何覆盖 SID0 的 valid SMR：bootloader handoff 假设不成立。
3. SID0 对应项不是 `TYPE=0`：它不是 translation handoff，pin 复用 CB 无意义。
4. `CBNDX` 超出 `cbs` 范围或对应 `cb=` 行异常/不可读：不能安全解释 handoff。
5. `FX3SMRTEST` 选中同一 idx 且 post 值破坏原 entry：确认 handoff-scan/pin 的必要性，但仍需先分析全部 raw 状态再设计 pin。
6. `FX3SME` 中 DWC3 `IDX` 与 raw handoff idx 不同：无 pin baseline 没有复用 bootloader stream entry。
7. `CBNDX` 不同且 `S2CR_POST` 被改写：说明 HLOS 正在迁移到普通分配 CB；ACM 若失败，应结合 context fault 判断是迁移问题还是丢失 handoff 导致。
8. 日志在 DWC3 前被截断：说明 32 KiB FX3 budget 不足，应先提高 budget 或减少非 apps-SMMU dump，而不是做功能修改。

---

## 5. 审计证据

主要证据文件：

- `evidence.json`：完整检查、hash、ABI、源码行号、patch apply 结果；
- `evidence/import-audit.tsv`：163 个 import 的 CRC 对照；
- `evidence/import-diff-vs-s2.tsv`：仅 `vscnprintf` 新增；
- `evidence/patch-generation.json`：写调用计数与禁止项静态检查；
- `evidence/patch-dry-run.txt`：patch dry-run rc=0；
- `logs/build-arm-smmu.log`：完整构建日志；
- `REBUILD.md`：复现步骤。

关键审计结果：

```text
checks_pass=true
imports=163 = 148 kernel + 15 peer
mismatch=0
untracked=0
module_layout=0x0222dd63
write_sequence: baseline_len=56 patched_len=56 identical=true
patch dry-run rc=0
13/13 anchor formats embedded
S2 reference hash unchanged=true
```

---

## 6. 200 字中文总结

新模块 hash 为 `f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`。新增逻辑只读 SMR/S2CR/CBAR/SCTLR 并打印，不 pin、不改 `smrs[]/s2crs[]/context_map`，写调用顺序不变；原始 SMR test 写仍保留。上机先看 `FX3SMR dump_begin` 及覆盖 `ID=0x0/TYPE=0` 的 idx/CBNDX，再对照 `FX3SME` 中 `a600000.ssusb` 的 IDX/CBNDX 和 `S2CR_PRE/POST`，最后用 `FX3SMRTEST` 判断测试是否覆盖同一 idx。
