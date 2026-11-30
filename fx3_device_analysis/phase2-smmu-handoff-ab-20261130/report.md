# Phase2 SMMU handoff A/B 单变量离线集成报告

日期：2026-11-30  
任务目录：`/home/bruce/kernel_build/fx3_device_analysis/phase2-smmu-handoff-ab-20261130/`  
性质：**纯离线集成/静态审计**。未执行 adb、fastboot、su、刷写、启动或任何设备分区操作；未做 git 提交。所有写入均限制在本任务目录。

## 0. 结论（CONFIRMED / HYPOTHESIS / UNKNOWN）

| 结论 | 状态 | 证据 |
|---|---|---|
| 输入 R3 镜像和 handoff 模块哈希与任务 pin 完全一致 | **CONFIRMED** | R3 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；模块 `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`；`tools/build.py:98-113` |
| handoff 模块与目标 kernel `5.15.197-o-g5f6c469e916c-dirty` ABI/vermagic 兼容 | **CONFIRMED** | vermagic=`5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；`module_layout=0x0222dd63`；`candidate/evidence/arm-smmu-compat-audit.json` |
| 与 S2 `92618390...` 相比 versioned imports 无新增、无删除、无 CRC 变化 | **CONFIRMED** | added=[]、removed=[]、crc_changed=[]；`candidate/evidence/arm-smmu-compat-audit.json` 与 `arm-smmu-import-audit.tsv` |
| 本镜像是 R3 的严格单变量 A/B 对照：只有 initramfs `modules/arm_smmu.ko` payload 改变 | **CONFIRMED** | `candidate/evidence/cpio-diff-vs-r3.json`、`module-diff-vs-r3.json`；`tools/build.py:115-149` |
| 41 模块集合、顺序、metadata 保持，其余 40 个模块字节不变；ABI 0 mismatch/0 untracked | **CONFIRMED** | `candidate/evidence/module-abi-audit.json`；audit `56/56` 通过，`failed=[]` |
| handoff-scan 将导入 idx0/1/2/3/6，因而 SMR0/SID0x4a0 不再被 SMR mask test 选中 | **HYPOTHESIS** | 代码顺序和 live readonly 证据强支持；本任务未上机。patch scan `37`、`50`、`51`、gate `117`/`118`；readonly `fx3smr.txt:1-8`、`fx3smrtest.txt:1-5` |
| DWC3 SID0 预期改用首个空闲 idx4/CBNDX4，而不是 readonly baseline 的 idx0/CBNDX0 | **HYPOTHESIS** | 由 idx0/1/2/3/6 valid 且 CB0/1/2/3/5 被 pin 推导；`arm-smmu.c:1899-1928`、`arm-smmu.h:659-670`；readonly `fx3sme.txt:1-4` |
| 实际上机是否保留 SMR0、ADB/ACM 是否继续成功、是否零 SMMU fault | **UNKNOWN** | 本任务明确未运行设备；必须由后续 kmsg/pstore/ACM echo 证伪 |

## 1. 交付产物

A/B 含义：A 侧对照为已验证 R3 image，B 侧处理组为本 image；两者仅 `arm_smmu.ko` 单变量不同。不是 Android slot A/B 分区镜像。

| 项 | 结果 |
|---|---|
| B 侧镜像 | `candidate/phase2-smmu-handoff-ab.img` |
| 镜像 SHA256 | `7662684e426c7c8eaafd222a4849c64d11324d7bd96280ffd41e29b68de42063` |
| 镜像大小 | 77,664,256 B |
| R3/A 侧基线镜像 | `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e` |
| initramfs cpio | `c395243e32a956be9efa171dc17663b6a8d30d67ed513b394e6d386d893494b6`，101,793,372 B |
| initramfs cpio.gz | `25c3e33ba5e387a7709d74e22034dc3dd216cb563b017b8675b86e6fa4721beb`，35,201,794 B |
| kernel | `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`，与 R3 字节相同 |
| DTB | `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`，与 R3 字节相同 |
| cmdline | `91fce6a370f0f8d4cba3a7685c3db05a90fae7554498a9d4e19c3024914b1e27`，与 R3 字节相同 |
| init ELF | `5963ee877c7ea7f50241af452b1ca24313eaac2b466a0e237e18e9f7217ba411`，与 R3 字节相同 |
| handoff arm_smmu.ko | `6d00a28bbb9b45f3c130c4b9c4180adaa286af4b8344e8a47d8a3e7d0ecab423`，2,230,992 B |
| R3/S2 arm_smmu.ko | `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`，2,223,232 B，未覆盖 |
| 模块集合 | 41/41 完整；只有 `arm_smmu.ko` 哈希变化，其余 40 个与 R3 相同 |
| ABI | 0 mismatch，0 untracked，`module_layout 0x0222dd63` 41/41 |
| 确定性 | audit 内二次 build，image/cpio/gz/kernel/DTB/cmdline/init/modules.dep 哈希不变 |

尺寸差完全来自模块： uncompressed payload 增加 7,760 B（2,230,992 - 2,223,232）；gzip ramdisk 从 R3 35,200,315 B 变为 35,201,794 B；boot image 因 4096 B page 对齐从 77,660,160 B 变为 77,664,256 B。

## 2. handoff 模块目标内核兼容性审计

**CONFIRMED**：

- 目标 kernel.Image 内嵌 banner：`Linux version 5.15.197-o-g5f6c469e916c-dirty (bruce@bruce-GEM12) (Android (8508608, based on r450784e) clang version 14.0.7 (https://android.googlesource.com/toolchain/llvm-project 4c603efb0cca074e9238af8b4106c30add4418f6), LLD 14.0.7) #4 SMP PREEMPT Sat Nov 28 11:19:39 CST 2026`；release 在 kernel binary 中出现 5 次；kernel SHA256 `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`。
- handoff 模块 `vermagic` 完全等于 `5.15.197-o-g5f6c469e916c-dirty SMP preempt mod_unload modversions aarch64`；`depends=qcom-scm,qcom_iommu_util,iommu-logger`；`module_layout=0x0222dd63`。
- 模块 versioned import 共 162 行：147 kernel + 15 peer；focused audit 0 mismatch、0 untracked；全 41 模块总计 2,080 modversion 行，排除 `module_layout` 后 checked=2039。
- 与 S2/R3 `arm_smmu.ko` (`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`) 对比：`added_symbols=[]`、`removed_symbols=[]`、`crc_changed_symbols=[]`；因此 R3 baseline 与本 image 的 ABI checked count 都是 2039，delta=0。
- 模块二进制内嵌 `handoff-scan idx=%u ...` 与 `handoff-scan summary ...` 格式串；同时保留 `SMMU-PROBE-BREADCRUMB` probe 顺序日志。`candidate/evidence/arm-smmu-string-audit.json` 还确认本 handoff 模块**不包含** readonly 实验特有的 `FX3SMR/FX3SMRTEST/FX3SME` 诊断 hooks，因此后续上机不能直接期待 FX3SME allocation 行。

补丁行号证据（输入 patch `631e01ca35973d566a592df51d4d795e4c3decb08f837f7178afb49637a81808`，路径 `/home/bruce/kernel_build/fx3_device_analysis/smmu-handoff-20261130/patch/arm-smmu-handoff-scan.patch`）：

- pinned entry 不重写：`lines 17-18`；
- scan 函数入口：line 37；SMR/S2CR 只读：lines 50-51；
- EXIDS/non-EXIDS valid decode：lines 54 与 58；
- TRANS+CB 边界与 `context_map` pin：lines 74-79；
- per-entry 日志与 summary：lines 92-98；
- `qcom,skip-init` gate 与调用：lines 117-118。

## 3. 单变量重建与 boot/cpio/ABI 审计

**CONFIRMED**。构建边界由 `tools/build.py` 强制执行：

1. lines 98-113 校验 R3 image/cpio/kernel/DTB/cmdline/init 与 handoff 模块 hash pin；
2. lines 115-117 parse 并无损重序列化 R3 newc cpio；
3. lines 119-123 定位唯一 `modules/arm_smmu.ko`，确认原 payload 是 S2 pin 后仅替换 data bytes；
4. lines 125-127 强制模块数为 41 且不含 `dwc3-no-pullup.ko`；
5. lines 129-132 用 gzip level 9、`mtime=0` 生成确定性 ramdisk；
6. lines 134-139 逐字节复制 kernel/DTB/cmdline/modules.dep/init，并核对 embedded modules.dep；
7. lines 141-149 用同一 `pack_boot.py` 生成 Android boot image v2。

审计结果：

- boot magic `ANDROID!`、header v2、page 4096；boot header 与 R3 除 `ramdisk_size` 必然更新外逐字节相同；
- boot image 三段回读哈希：kernel `5e97d120678e6f38fb65c334d1e3a7866d92d9263ad7c48401ad4b8c763aebf4`、ramdisk `25c3e33ba5e387a7709d74e22034dc3dd216cb563b017b8675b86e6fa4721beb`、DTB `49a1b51a2cb2b21579fb9fc1d310aef8ec51d82a7b36d77c04d8e60344dc2fef`；三者均等于对应独立文件，kernel/DTB segment 同时等于 R3 segment；
- gzip header mtime 为 0；
- cpio 条目名和顺序与 R3 完全一致；`init` 与 `modules/modules.dep` payload 相同；唯一改变 payload 为 `modules/arm_smmu.ko`；除该 entry file size 合法更新外 metadata/mode 不变；
- 41 个模块集合和顺序相同，`changed_modules=["modules/arm_smmu.ko"]`，unchanged=40；两个 qnoc 模块 hash 仍为先前 pin；
- ABI：`module_layout 0x0222dd63` 41/41，0 mismatch，0 untracked，checked=2039；
- `tools/audit.py` 重新执行 `tools/build.py` 并比较前后哈希，`deterministic_rebuild=true`；总检查 56/56 通过，`failed=[]`。

证据文件：

- `candidate/evidence/static-checks.json`：56 项布尔检查与失败列表；
- `candidate/evidence/boot-segment-hashes.json`：boot kernel/ramdisk/DTB 三段 offset/size/hash/R3 对照；
- `candidate/evidence/cpio-diff-vs-r3.json`：cpio 条目/payload/metadata 对照；
- `candidate/evidence/module-abi-audit.json`：41 模块逐模块 ABI/CRC/import 细节；
- `candidate/evidence/arm-smmu-compat-audit.json` 与 `arm-smmu-import-audit.tsv`：handoff 模块 vermagic/imports/S2 符号 diff；
- `candidate/evidence/arm-smmu-string-audit.json`：handoff/FX3 diagnostic strings 有无；
- `module-diff-vs-r3.json`：41 个模块逐项 R3/new hash、size、mode、changed 标记；
- `candidate/build-provenance.json`：输入 pin、替换源、输出 hash。

## 4. 上机预期（本任务未执行设备）

### 4.1 handoff-scan 日志顺序

**HYPOTHESIS（强静态推断）**：在 `SMMU-PROBE-BREADCRUMB step=reset_call_before` 前应看到每条 valid bootloader SMR 一行，格式：

```text
handoff-scan idx=<n> smr=0x........ s2cr=0x........ id=0x... mask=0x... type=0 cb=<n> pinned=1
handoff-scan summary valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0
```

基于 readonly live readout（`/home/bruce/kernel_build/fx3_device_analysis/exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3smr.txt:1-8`），预期关键行包括：

- `idx=0 ... id=0x4a0 mask=0x0 type=0 cb=0 pinned=1`；
- `idx=1 ... id=0xc0 ... cb=1`、`idx=2 ... id=0x4e0 ... cb=2`、`idx=3 ... id=0xe0 ... cb=3`；
- `idx=6 ... id=0x820 mask=0x402 ... cb=5`。

若 `summary valid=0` 或没有 `idx=0/id=0x4a0/pinned=1`，则 handoff 未生效；若 `bad_trans_cb>0`，不能认为 context handoff 可安全复用。

### 4.2 SMR0/SID0x4a0 是否保留

**HYPOTHESIS**：应保留。理由链：

1. readonly baseline 证实 bootloader SMR0 原本是 `SMR=0x800004a0`、VALID=1、ID=0x4a0、TYPE=0、CBNDX=0（`fx3smr.txt:2`）；
2. 未导入软件模型时，baseline mask test 选中 idx0，并写入 `0x00007fff`/`0x7fff0000`，破坏原 mapping（`fx3smrtest.txt:2-4`）；
3. handoff patch 在 reset/mask test 前只读 scan，并先把 valid SMR 写入 `smmu->smrs[i].valid=true`；TRANS+合法 CB 再 pin/count=1（patch lines 37-98）；
4. 因此 mask test 的“第一个 software-invalid SMR”不应再是 idx0，而应是 idx4；pinned handoff entry 也不会在 consumer alloc 时被重写（patch line 17）。

**UNKNOWN**：这只是代码路径和上一轮 live readout 的推导；本 handoff 模块没有 post-test FX3SMR readout hook，实际硬件保留与否仍需后续运行时证据确认。

### 4.3 DWC3 idx/cbndx

**HYPOTHESIS**：DWC3 SID0 不应再使用 idx0/CBNDX0。若 bootloader 状态与 readonly run 相同，最可能分配是：

```text
dev=a600000.ssusb SID=0x0000 MASK=0x0000 -> IDX=4, CBNDX=4
```

理由：idx0/1/2/3/6 valid 被导入后 idx4 是首个空闲 SMR；CB0/1/2/3/5 被 pin 后 CB4 是首个空闲 context bank。readonly baseline 对照曾分配 idx0/CBNDX0（`fx3sme.txt:1-4`）。注意：本 handoff 模块不含 `FX3SME` hooks，不会直接输出上述 allocation 行；只能用后续插桩、debug 输出或功能/fault 结果间接验证。

### 4.4 ADB/ACM 与 faults

- **HYPOTHESIS**：ADB 和 ACM bulk echo 应继续工作，因为 kernel/DTB/cmdline/init/其余 40 个模块全部不变，且 DWC3 会获得一个新的合法 SMR/CB（预期 idx4/cb4）而非丢失 domain。已有 M5 证据表明当前 apps-SMMU 路径可支持 ACM bulk DMA（`fx3_device_analysis/PROGRESS.md:5386-5390`）。
- **UNKNOWN**：实际 `1d6b:0104` 枚举、ADB 返回、ttyACM bulk echo、apps-SMMU context fault 计数均未在本任务运行。任一 reset/oops/`arm-smmu` context fault/DWC3 不绑定/主机不枚举/ACM echo 失败都构成证伪。

### 4.5 明确停止/回退条件

任一条件成立即停止，不自动重试：

1. 无 `handoff-scan summary`，或 summary 不是预期 `valid=5/cb_handoff=5/bad_trans_cb=0`；
2. `idx=0/id=0x4a0/type=0/cb=0/pinned=1` 缺失；
3. `bad_trans_cb>0`、probe 报错、PS_HOLD/reset/oops；
4. DWC3/UDC 不绑定、ADB 不返回、主机不见 `1d6b:0104`、ACM echo 失败；
5. 出现 apps-SMMU context fault、FSR/FAR/FSYNR 或 DWC3 endpoint timeout。

回退顺序：

1. 首选 R3：`/home/bruce/kernel_build/fx3_device_analysis/phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`，SHA256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`；
2. S2/M4：`/home/bruce/kernel_build/fx3_device_analysis/s2-iommus-20261130/s2_iommus/s2-iommus.img`，SHA256 `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；
3. S2 baseline `arm_smmu.ko` pin：`926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`；本任务未覆盖该文件；
4. 最后回 stock。

## 5. 风险与限制

- scan 会把所有 valid TRANS SMR 都 pin 住；若某个 bootloader entry 被多个宽 mask consumer 共享，后续 per-domain CB 迁移模型可能不成立。本阶段 DWC3 SID0 与已知 idx0/1/2/3/6 不匹配，预期不受影响。
- 保留下来的 CB0/1/2/3/5 在 readonly snapshot 中 `SCTLR.M=0`（`fx3smr.txt:89-95`），所以“保留 mapping 所有权”不等价于证明这些 stream 当前有可用 translation；其真正 owner 仍 UNKNOWN。
- 本 handoff 模块没有 readonly 诊断模块的 post-test SMR/CB dump 和 FX3SME allocation 日志；若需要直接证明 SMR0 post-test 内容和 DWC3 idx/cbndx，需另做诊断 variant 或额外插桩。
- 离线 ABI 只证明符号 CRC/vermagic 与受控 kernel 一致，不证明硬件行为正确。

## 6. 200 字中文总结

已完成 handoff A/B 离线镜像：以 R3 为基线，仅替换 initramfs 的 `arm_smmu.ko`；kernel、DTB、cmdline、init 和其余 40 模块不变。模块 vermagic/`module_layout 0x0222dd63` 匹配目标内核，imports 与 S2 同集，41 模块 ABI 零 mismatch/untracked，boot 三段哈希及确定性重建通过。预期 pin SMR0/SID0x4a0，DWC3 改分 idx4/cb4；ADB/ACM 与 faults 未实机验证，异常回退 R3/S2。
