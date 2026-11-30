# Phase2 SMMU handoff + 只读诊断合并模块与 R3 单变量镜像报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-readonly-20261130/`  
性质：**纯离线源码合并、模块构建、boot image 集成和静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区/寄存器操作；未创建 git commit。所有写入均限制在本任务目录。

---

## 0. 结论（CONFIRMED / HYPOTHESIS / UNKNOWN）

| 结论 | 状态 | 证据 |
|---|---|---|
| handoff scan/pin 与 readonly FX3 诊断已合并到同一 5.15 `arm-smmu.c` | **CONFIRMED** | `source/merged/arm-smmu.c` SHA256 `5757523a2b6e6780ade150ee28dbc15ac5a9ed160baa371072e152c5646949b1`；合并 patch `baa417865fb8616927eaf3c0bb53e2aa8c77b4e6e2e224bde4dc35ffe9c26aff` |
| handoff pin 语义保持：scan 只读硬件、导入 valid SMR、TRANS+合法 CB 置 `count=1/pinned/context_map`，pinned entry allocation 不重写 | **CONFIRMED** | `candidate/evidence/merged-source-static-audit.json`；scan lines 3536-3619，pinned guard line 2188 |
| baseline 硬件写调用静态序列未被新增诊断改变 | **CONFIRMED** | baseline/merged 写调用序列均 56 项且完全一致；新增 post-test 只读 SMR/S2CR，不写硬件 |
| 合并模块 ABI 与目标 kernel 兼容 | **CONFIRMED** | vermagic `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；`module_layout 0x0222dd63`；imports 163=148 kernel+15 peer；0 mismatch/0 untracked |
| 与 S2 相比唯一 ABI delta 是新增 `vscnprintf` | **CONFIRMED** | `candidate/evidence/arm-smmu-compat-audit.json`；added=`['vscnprintf']`，removed=[]，crc_changed=[]；checked imports 从 R3 2039 变为 2040，delta +1 |
| 输出镜像是 R3 严格单变量版本，仅 initramfs `modules/arm_smmu.ko` payload 改变 | **CONFIRMED** | `candidate/evidence/cpio-diff-vs-r3.json`；changed entries 只有 `modules/arm_smmu.ko`；其余 40 个模块字节不变 |
| boot image v2/page4096、三段哈希、41 模块 ABI、确定性重建全部通过 | **CONFIRMED** | `candidate/evidence/static-checks.json`：82/82 通过，`failed=[]`，`deterministic_rebuild=true` |
| 上机后 handoff summary 应为 `valid=5 cb_handoff=5`；mask test 应选 idx4；post-test idx0 应保持 `SMR=0x800004a0`；DWC3 SID0 应分配 idx4/CB4 | **HYPOTHESIS** | 由 handoff 实机 scan、readonly 实机寄存器快照和 merged 代码路径强推导；本任务未上机 |
| ADB/ACM 是否继续正常、是否零 apps-SMMU context fault | **UNKNOWN** | 本任务未运行设备；必须由上机 kmsg/pstore、主机枚举和 ACM echo 证伪 |

---

## 1. 交付产物

| 项 | 结果 |
|---|---|
| 合并 patch | `patch/arm-smmu-handoff-readonly.patch` |
| 合并 patch SHA256 | `baa417865fb8616927eaf3c0bb53e2aa8c77b4e6e2e224bde4dc35ffe9c26aff` |
| 合并源码 | `source/merged/arm-smmu.c` |
| 合并源码 SHA256 | `5757523a2b6e6780ade150ee28dbc15ac5a9ed160baa371072e152c5646949b1` |
| 合并模块 | `module/arm_smmu.ko`（同内容副本 `module/arm_smmu.handoff-readonly.ko`） |
| 合并模块 SHA256 | `44d9364f93449e8ad61c12b0b5e0c6b4961383e0f10d7ff42fa18c79dc78621e` |
| 模块大小 | 2,272,520 B |
| boot image | `candidate/phase2-smmu-handoff-readonly.img` |
| boot image SHA256 | `8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5` |
| boot image 大小 | 77,676,544 B |
| initramfs cpio | SHA256 `3341936fb0aa6a73e1fe80c90e74d667af0f9b5778a51d2380fd3c32bff29eb5`，101,834,900 B |
| initramfs cpio.gz | SHA256 `9a7dab55b9d5e471f182472317c0a3be102724a78de38e271ca3f344e8264311`，35,214,216 B |
| kernel | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 R3 字节相同 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，与 R3 字节相同 |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`，与 R3 字节相同 |
| init ELF | `5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411`，与 R3 字节相同 |
| 模块集合 | 41/41 完整；只有 `arm_smmu.ko` 哈希变化，其余 40 个与 R3 相同 |
| ABI | 总计 2,081 modversion 行；排除 `module_layout` 后 checked=2040；0 mismatch/0 untracked；`module_layout 0x0222dd63` 41/41 |
| 审计 | 82/82 通过，`failed=[]` |

尺寸变化完全来自替换模块：S2/R3 `arm_smmu.ko` 为 2,223,232 B，新模块为 2,272,520 B，增加 49,288 B；uncompressed cpio 从 R3 101,785,612 B 变为 101,834,900 B；gzip ramdisk 从 35,200,315 B 变为 35,214,216 B；boot image 因 4096 B page 对齐从 77,660,160 B 变为 77,676,544 B。

---

## 2. 输入事实与合并目标

已核对输入 pin：

- R3 镜像：`2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
- handoff 模块：`6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`；
- handoff patch：`631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808`；
- readonly 模块：`f601511ce615908bcf8138fc01fb80ca37c07e4537207074116ac57ab9745548`；
- readonly patch：`0d2c5526ee30a8c60c28015cfc364767030fdf7e96703083779a940c566cd355`；
- handoff A/B 镜像：`7662684e426c7c8eaafd222a4849c64d11324d7bd96280ffd41e29b68de42063`。

既有实机证据：

1. handoff A/B 实机 `handoff-scan.txt` 已显示 5 条 valid TRANS handoff：idx0/SID0x4a0/CB0、idx1/SID0xc0/CB1、idx2/SID0x4e0/CB2、idx3/SID0xe0/CB3、idx6/SID0x820 mask0x402/CB5，summary 为 `valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0`；DWC3/ADB 路径正常。
2. readonly 实机 `fx3smr.txt` 显示 idx0 原始值 `SMR=0x800004a0 S2CR=0x00000000 VALID=1 ID=0x04a0 TYPE=0 CBNDX=0x00`；`fx3smrtest.txt` 显示无 pin baseline 的 mask test 选中 idx0 并写入 `0x00007fff`、`0x7fff0000`；`fx3sme.txt` 显示 DWC3 SID0 在无 pin baseline 中使用 idx0/CB0。
3. 因此，合并版要直接证明两个事实：mask test 是否不再碰 idx0，以及 DWC3 是否因为 handoff pin 转而使用首个空闲 idx4/CB4。

---

## 3. 源码合并设计

### 3.1 冲突点与解决

两个输入 patch 都改 `arm_smmu_master_alloc_smes()` 的同一个写回循环：

- handoff 要求：如果 `smmu->s2crs[idx].pinned`，不要通过 `arm_smmu_write_sme()` 重写 live bootloader entry；
- readonly 要求：在 `arm_smmu_write_sme()` 前后读 S2CR 并输出 `ev=alloc_write`。

合并解决方式：

- 对 **unpinned** entry：保留 baseline `arm_smmu_write_sme()`，并保留 readonly `ev=alloc_write`；
- 对 **pinned** entry：执行 handoff 语义，跳过 `arm_smmu_write_sme()`，但仍只读 `S2CR_PRE/POST` 并输出新增 `ev=alloc_skip_pinned`；
- 这不改变 DWC3 预期路径的 readonly 格式，因为 DWC3 SID0 预期分到新的 unpinned idx4，仍会输出 `ev=alloc_write`。

冲突原始 reject 已归档为 `evidence/handoff-h1-conflict.rej`；最终合并 patch 可干净 dry-run/apply，`work/verify-patchtree` 中无 `.rej/.orig`。

### 3.2 handoff pin 语义保持

合并源码中的 scan 逻辑保持 handoff patch 语义：

- `arm_smmu_scan_handoff_hw()` line 3536；
- 只读 `SMR/S2CR`：lines 3549-3550；
- 非 EXIDS valid 解码：line 3557；
- TRANS + `cbndx < num_context_banks` 才作为 context handoff：line 3573；
- `count=1`、`pinned=true`、`bitmap_set(context_map, cbndx)`：lines 3576-3578；
- summary：line 3597；
- 仅在无 `qcom,handoff-smrs` 且有 `qcom,skip-init` 时调用：lines 3618-3619。

调用时序仍是 probe 早期、reset 和 mask test 前；post-merge probe 行号为：`arm_smmu_device_reset()` line 4401，`fx3smu_dump_mapping_state()` line 4404，`arm_smmu_test_smr_masks()` line 4407。

### 3.3 为什么新增 post-test 只读快照

原 readonly patch 的 `FX3SMRTEST` 只记录被 mask test 选中的 idx。在 merged handoff 设计中，idx0 已被导入为 valid，测试应改选 idx4；如果完全不增加日志，就只能看到 idx4 被写，无法直接看到 idx0 在两次写后是否仍是 `0x800004a0`。

因此本合并版增加了一个**只读** helper `fx3smu_dump_smrtest_handoff_state()`：

- 在 mask probe 两次 baseline 写完成之后执行；
- 仅遍历软件模型中已 valid 的 entries（本场景即 handoff 导入的 idx0/1/2/3/6）；
- 只读 `SMR/S2CR`，输出：

```text
FX3SMRTEST: event=post_test idx=<n> SMR=0x........ S2CR=0x........ VALID=<u> ID=0x.... MASK=0x.... TYPE=<u> CBNDX=0x.. PINNED=<u>
FX3SMRTEST: event=post_test_done entries=<n>
```

这不新增、重排或屏蔽任何硬件写。审计提取的 baseline/merged 写调用序列均为 56 项且完全一致；handoff 既有的“pinned entry allocation 不重写”语义是唯一有意的 runtime 写行为差异。

### 3.4 readonly 诊断保留

合并模块保留原有锚点：

- `FX3SMR dump_begin/idx/cb/dump_end`：reset 后、mask test 前全量只读快照；
- `FX3SMRTEST enter/select/id_probe/mask_probe/done`：mask test 选择及两次既有写前后值；
- `FX3SME alloc_match/alloc_write/cb_alloc/attach_reuse/attach_write`：consumer SME/CB/domain attach 跟踪。

`FX3SMU_LOG_BUDGET_BYTES` 仍为 32768，`FX3SMU_LOG_BUF_SIZE` 仍为 192，device name 仍限制为 48 字符。上一轮实机 dump 结束时剩余 budget 为 12,596；本合并版新增 5 条左右 post-test 行，预算远低于该余量，预期不会在 DWC3 前截断。

---

## 4. 模块构建与 ABI 审计

构建使用输出目录内完整受控 kernel 副本 `build/kernel`，编译器为 Android clang r450784e；`kernel.release` 为 `5.15.197-o-g5f6c469e916c-dirty`，`Module.symvers`、`.config`、peer symvers 均按 pin 校验。构建日志：`logs/build-arm-smmu.log`，无 error。

模块结果：

| 项 | 值 |
|---|---|
| SHA256 | `44d9364f93449e8ad61c12b0b5e0c6b4961383e0f10d7ff42fa18c79dc78621e` |
| size | 2,272,520 B |
| vermagic | `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64` |
| depends | `qcom-scm,qcom_iommu_util,iommu-logger` |
| module_layout | `0x0222dd63` |
| imports | 163 = 148 kernel + 15 peer |
| mismatch / untracked | 0 / 0 |

与 S2 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` 相比：

```text
added_symbols=['vscnprintf']
removed_symbols=[]
crc_changed_symbols=[]
S2 modversion lines=162；merged modversion lines=163
R3 全 41 模块 checked imports=2039；本镜像 checked=2040；delta=+1
```

`vscnprintf` 是 readonly exact budget 计费所需符号，CRC 与 controlled kernel 匹配。合并后的 handoff pin 本身没有引入额外 ABI 符号。

---

## 5. R3 单变量 boot image 集成

`tools/build.py` 不重编 kernel、不重编其他模块、不改 DTB、不改 cmdline、不改 init。它以 R3 `initramfs-kcap.cpio` 为 byte-pinned 基座：

1. parse 并无损重序列化 newc cpio；
2. 确认唯一 `modules/arm_smmu.ko` entry 原 payload 是 S2 pin；
3. 仅替换该 entry data bytes 为 merged module；
4. 保持 41 模块集合、顺序、metadata；排除 `dwc3-no-pullup.ko`；
5. gzip level 9 + `mtime=0`；
6. 逐字节复制 kernel/DTB/cmdline/init/modules.dep；
7. 用 boot header v2/page 4096 packer 重打包。

boot 三段回读：

| segment | offset | size | SHA256 | 与 R3 |
|---|---:|---:|---|---|
| kernel | 4096 | 41,875,968 | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4` | 字节相同 |
| ramdisk | 41,881,600 | 35,214,216 | `9a7dab55b9d5e471f182472317c0a3be102724a78de38e271ca3f344e8264311` | 必然不同（仅 arm_smmu） |
| DTB | 77,099,008 | 573,583 | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef` | 字节相同 |

cpio 审计结果：

- entry 名称与顺序与 R3 完全一致；
- 唯一 payload 变化为 `modules/arm_smmu.ko`；
- init 与 `modules/modules.dep` payload 完全一致；
- 除 arm entry file size 合法更新外 metadata/mode 不变；
- 41 个模块集合和顺序一致，40 个 unchanged，`changed_modules=["modules/arm_smmu.ko"]`；
- 两个 qnoc 模块 hash 仍为先前 pin；
- 无 `dwc3-no-pullup.ko`。

---

## 6. 82 项离线审计结果

`tools/audit.py` 最终 **82/82 通过，failed=[]**。覆盖类别包括：

1. boot magic、header v2、page 4096、header 与 R3 除 ramdisk size 外一致；
2. kernel/ramdisk/DTB 三段 offset/size/hash 回读及文件绑定；
3. gzip `mtime=0`；
4. kernel/DTB/cmdline/init/init 源/modules.dep 与 R3 字节相等；
5. cpio entry 顺序、路径、metadata、mode、单变量 payload；
6. 41 模块集合、顺序、40/41 字节不变、qnoc pin、无 no-pullup；
7. S2 reference hash 未覆盖；
8. 全 41 模块 ABI：0 mismatch、0 untracked、`module_layout 0x0222dd63` 41/41；
9. merged arm_smmu imports：163=148+15、唯一新增 `vscnprintf`、focused 0 mismatch/0 untracked；
10. handoff patch 关键行、scan strings、FX3 strings、post_test/alloc_skip_pinned strings 均嵌入模块；
11. baseline/merged/input patch/input module hash pin；
12. combined patch dry-run/apply 无 reject；
13. scan semantic lines、调用顺序、pinned guard、post-test helper；
14. readonly 15 个 anchor format 均在源码和模块二进制中；
15. FX3 32KiB budget、192B buffer、device name bounded；
16. baseline/merged 硬件写调用静态序列均 56 项且一致；
17. readonly helpers 与 handoff scan 不含写调用；
18. 构建日志无 error；
19. 确定性重建：audit 内二次 `tools/build.py` 后 image/cpio/gz/kernel/DTB/cmdline/init/modules.dep 哈希全部不变。

证据文件：

- `candidate/evidence/static-checks.json`：82 项布尔检查及失败列表；
- `candidate/evidence/boot-segment-hashes.json`：boot 三段哈希；
- `candidate/evidence/cpio-diff-vs-r3.json`：cpio 单变量证据；
- `candidate/evidence/module-abi-audit.json`：41 模块 ABI 细节；
- `candidate/evidence/arm-smmu-compat-audit.json`、`arm-smmu-import-audit.tsv`：merged module focused ABI；
- `candidate/evidence/merged-source-static-audit.json`：合并源码语义、写序列、anchor、行号；
- `module-diff-vs-r3.json`：41 个模块逐项 hash/size/mode；
- `candidate/build-provenance.json`：输入/替换/输出 provenance；
- `evidence.json`：任务级机器可读摘要。

---

## 7. 上机预期与判读规程（本任务未执行设备）

### 7.1 handoff-scan

预期延续 handoff A/B 实机结果：

```text
handoff-scan idx=0 smr=0x800004a0 s2cr=0x00000000 id=0x4a0 mask=0x0 type=0 cb=0 pinned=1
handoff-scan idx=1 smr=0x800000c0 s2cr=0x00000001 id=0xc0 mask=0x0 type=0 cb=1 pinned=1
handoff-scan idx=2 smr=0x800004e0 s2cr=0x00000002 id=0x4e0 mask=0x0 type=0 cb=2 pinned=1
handoff-scan idx=3 smr=0x800000e0 s2cr=0x00000003 id=0xe0 mask=0x0 type=0 cb=3 pinned=1
handoff-scan idx=6 smr=0x84020820 s2cr=0x00000005 id=0x820 mask=0x402 type=0 cb=5 pinned=1
handoff-scan summary valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0
```

若不是 `valid=5/cb_handoff=5/bad_trans_cb=0`，后续 FX3 结果不能按本报告预期解释。

### 7.2 reset 后、mask test 前 FX3SMR

应看到：

```text
FX3SMR: dump_begin groups=87 cbs=74 EXIDS=0 skip_init=1 ...
FX3SMR: idx=0 SMR=0x800004a0 S2CR=0x00000000 VALID=1 ... TYPE=0 CBNDX=0x00
FX3SMR: dump_end groups=87 cbs=74 valid=5 trans_valid=5 ...
```

这证明 skip-init 后硬件 live entry 仍在那里。

### 7.3 mask test 应选择 idx4，而不是 idx0

readonly baseline 实机是：

```text
event=select idx=0 SMR_BEFORE=0x800004a0
id_probe WRITE=0x00007fff
mask_probe WRITE=0x7fff0000
```

merged 预期变为：

```text
FX3SMRTEST: event=select idx=4 SMR_BEFORE=0x00000000
FX3SMRTEST: event=id_probe idx=4 WRITE=0x00007fff ...
FX3SMRTEST: event=mask_probe idx=4 WRITE=0x7fff0000 ...
FX3SMRTEST: event=done idx=4 ...
```

原因：idx0/1/2/3/6 已被 scan 标记 valid，第一个 software-invalid entry 是 idx4。

### 7.4 post-test 直接证明 SMR0/SID0x4a0 是否保留

关键判读行：

```text
FX3SMRTEST: event=post_test idx=0 SMR=0x800004a0 S2CR=0x00000000 VALID=1 ID=0x04a0 MASK=0x0000 TYPE=0 CBNDX=0x00 PINNED=1
```

若该行成立，则直接证明 mask test 后 SMR0/SID0x4a0 保留。若 `SMR` 已变为 `0x00007fff/0x7fff0000` 或 VALID 丢失，则 handoff pin 未达到核心目标。`event=post_test_done entries=5` 应覆盖 idx0/1/2/3/6。

### 7.5 DWC3 SID0 应改用 idx4/CB4

重点查找：

```text
FX3SME: ev=alloc_match dev=a600000.ssusb SID=0x0000 MASK=0x0000 IDX=4 RET=4 CONFIG=1
FX3SME: ev=alloc_write dev=a600000.ssusb SID=0x0000 MASK=0x0000 IDX=4 ...
FX3SME: ev=cb_alloc dev=a600000.ssusb CBNDX=4 ...
FX3SME: ev=attach_write dev=a600000.ssusb SID=0x0000 IDX=4 CBNDX=4 ...
```

或 `attach_reuse` 变体。推理：idx0/1/2/3/6 valid 后 idx4 是首个空 SMR；CB0/1/2/3/5 被 pin 后 CB4 是首个空 context bank。idx6 的 `id=0x820 mask=0x402` 不完整覆盖 SID0/mask0，因此不应抢用 pinned idx6。

### 7.6 ADB/ACM 与 faults

- 预期 ADB、ACM、DWC3 bind 与 handoff A/B 一样保持正常，因为 kernel/DTB/cmdline/init/其他 40 模块未变，且 DWC3 仍获得合法新 SMR/CB；
- 预期无新的 apps-SMMU context fault、FSR/FAR/FSYNR、DWC3 endpoint timeout、oops 或 reset；
- 但这些是 **UNKNOWN**，必须实机验证，不能由离线 ABI 推断为已通过。

### 7.7 停止/回退条件

任一成立即停止并回退，不自动重试：

1. 无 `handoff-scan summary`，或不是 `valid=5/cb_handoff=5/bad_trans_cb=0`；
2. `FX3SMR idx=0` pre-test 不是 `SMR=0x800004a0/TYPE=0/CBNDX=0`；
3. mask test 仍 `select idx=0`；
4. post-test idx0 不是 `SMR=0x800004a0 VALID=1 PINNED=1`；
5. DWC3 不是 `IDX=4/CBNDX=4`，或出现 `alloc_skip_pinned` 给 DWC3；
6. ADB 不返回、主机不见 `18d1:4ee7`/预期 gadget、ACM echo 失败；
7. apps-SMMU context fault、FSR/FAR/FSYNR、DWC3 timeout、oops、PS_HOLD/reset；
8. FX3 日志在 DWC3 前出现 budget truncate。

首选回退 R3：`phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`，SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；S2 baseline module pin `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86` 未被覆盖。

---

## 8. 限制与风险

- 本报告未运行设备；所有“预期”不是实机结果。
- post-test 快照是新增只读诊断，不是 handoff 或 readonly 原 patch 的逐字拼接；其目的正是满足“直接证明 mask test 后 SMR0 是否保留”的任务要求。
- `handoff-scan` 使用 direct `dev_info`，不消耗 FX3 32KiB budget；FX3 diagnostic lines 仍受 budget 限制。
- pinned handoff 模型对宽 mask 多 consumer 共享同一 CB 的场景仍有理论风险；当前 DWC3 SID0 是窄 mask0 且预期不匹配 idx6，因此本阶段预期不受影响。
- 离线 ABI/哈希只证明构建与打包一致，不证明硬件行为正确。

---

## 9. 200 字中文总结

已在同一 5.15 arm-smmu 源树合并 handoff scan/pin 与 FX3 只读诊断，并为直接证明 SMR0 保留增加 post-test 只读快照；硬件写调用静态序列保持 56 项一致。新 `arm_smmu.ko` SHA256 `44d9364f…`，vermagic/module_layout 匹配，imports 163=148+15，仅比 S2 多 `vscnprintf`，0 mismatch/0 untracked。R3 镜像只替换 initramfs 的该模块，kernel/DTB/cmdline/init 和其余 40 模块不变，boot v2、三段哈希、41 模块 ABI、确定性重建 82/82 通过。上机预期 scan valid=5/cb_handoff=5，mask test 选 idx4，post-test idx0 仍 `0x800004a0`，DWC3 用 idx4/CB4；ADB/ACM 与 faults 待实机证伪。
