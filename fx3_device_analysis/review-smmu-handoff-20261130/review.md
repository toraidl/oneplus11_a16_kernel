# arm-smmu handoff + readonly 组合评审

日期：2026-11-30  
范围：只读源码、补丁、既有设备日志和离线候选证据；未操作设备、未构建、未修改输入文件、未提交。

## 结论

- **CONFIRMED：组合候选中的诊断新增路径只读。** `fx3smu_dump_mapping_state()`、`fx3smu_dump_smrtest_handoff_state()` 和 `FX3SME` 钩子增加寄存器读与日志；没有增加硬件写。合并静态审计记录 baseline/merged 56 个写调用点序列一致、`write_sequence_identical=true`、`readonly_helpers_contain_no_write_calls=true`，且 `failed=[]`。这不表示整个驱动无写：既有 SMR mask test 仍会对选中的空闲 SMR 做两次探测写；DWC3 正常分配/attach 仍会写新 SME 和 CB。
- **CONFIRMED：handoff 的硬件语义是软件状态导入和 pin。** scan 只读 SMR/S2CR，然后更新 `smrs[]`、`s2crs[]`、`context_map`；合法 TRANS CB 置 `count=1,pinned=true`，并防止之后 `alloc_smes` 把该 pinned SME 重写。它保留硬件 entry，不等于保证该 CB 的上下文适合 HLOS。
- **HYPOTHESIS（强）：若组合启动时 live map 与两次独立设备记录相同，mask test 选 idx4，DWC3 SID0 用 idx4/CB4。** 5 个 valid 项占 idx0/1/2/3/6 和 CB0/1/2/3/5，均互异；SMR 与 CB 空位的最低编号都是 4，DWC3 既有配置为 SID0/mask0、S1 domain `START=0`。handoff-only 与 readonly 单独实机记录支持输入状态，但组合候选尚无运行日志，故组合结果仍未证实。
- **CONFIRMED（代码边界）：成功路径不会把 pinned bit 清掉；但初始化错误清理存在 pinned CB bitmap 释放风险。** `out_clear_smmu` 无条件清 `context_map[cfg->cbndx]`；如果某个匹配 pinned SME 的 domain 在分配该 CB 后初始化失败，位图会被清，而 `s2crs[].pinned` 仍在。之后非 pinned consumer 可能从已释放位图分到同一 CB。当前预测的 DWC3 使用 CB4，不经过该 pinned-CB 失败路径；UFS 或其他 consumer 命中 pinned SME 时需覆盖。
- **UNKNOWN：** 五个 pinned CB 的真实 master/owner、组合启动后的 SMR0、DWC3 实际 idx/CB、CB4 attach 后 SCTLR.M、并发多 domain 是否共享 pinned CB，以及 detach/runtime PM/重启下的功能表现。

## 1. 组合产物、补丁与只读边界

### 身份与证据

| 对象 | SHA-256 | 证据 |
|---|---|---|
| baseline 源码 | `4d2862af5acbf2d255d250291b56e9ba7e75951c59a12679b01093a099351d5c` | `phase2-smmu-handoff-readonly-20261130/source/baseline/arm-smmu.c` |
| merged / build 源码 | `5757523a2b6e6780ade150ee28dbc15ac5a9ed160baa371072e152c5646949b1` | `source/merged/arm-smmu.c` 与 `build/kernel/.../arm-smmu.c` 字节相同 |
| 组合 patch | `baa417865fb8616927eaf3c0bb53e2aa8c77b4e6e2e224bde4dc35ffe9c26aff` | `patch/arm-smmu-handoff-readonly.patch` |
| 组合模块 | `44d9364f93449e8ad61c12b0b5e0c6b4961383e0f10d7ff42fa18c79dc78621e` | `module/arm_smmu.ko`；provenance 表示仅替换 R3 initramfs 中此模块 |
| 组合候选镜像 | `8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5` | `candidate/phase2-smmu-handoff-readonly.img` |

组合静态审计 `candidate/evidence/merged-source-static-audit.json` 报告源码哈希、patch 哈希、读写审计和关键行号；`candidate/evidence/static-checks.json` 的 `failed=[]`，ABI 为 2040 checked、0 mismatch、0 untracked，`module_layout=0x0222dd63`。新增唯一 versioned import 是 `vscnprintf`。这些是离线构建/静态证据，不是组合设备验收。

### 写入审查

1. scan 读取 SMR/S2CR，设置软件影子状态：`source/merged/arm-smmu.c:3536-3599`；skip-init gate 在 `3611-3620`。它不写 SMR/S2CR/CB 寄存器。
2. pinned allocation guard 位于 `2174-2201`：非 pinned 仍调用 `arm_smmu_write_sme()`；pinned 分支只读 S2CR 并记录 `alloc_skip_pinned`。
3. readonly dump 读取 SMR/S2CR/CBAR/SCTLR 并打印：`1896-1947`；post-test dump 只读：`1949-1977`。mask test 原有两次 SMR 探测写仍在 `2013-2049`；handoff 导入软件 valid 项后，它应挑空位，而不是 SMR0。
4. `arm_smmu_master_free_smes()` 在 `2215-2227` 维持原 detach 逻辑。handoff sentinel count=1 的正常匹配 attach 将其加到 2，detach 减回 1，不触发 SME reset。

### 集成重放注意

`logs/apply-handoff-after-readonly.log:1-4` 记录 handoff 补丁首个 hunk 在 line 2004 冲突，reject 文件为 `evidence/handoff-h1-conflict.rej:1-21`。最终 `patch/arm-smmu-handoff-readonly.patch:247-276` 已把 pinned guard 与 `FX3SME` 前后读合并，且最终 build source 与 merged source 哈希完全相同；因此评审的最终源码包含该 guard。但直接顺序重放两个输入 patch 不是可靠复现流程，应以 pinned 的最终 combined patch 和其哈希为准，不能忽略 reject 后声称原始串行 apply 全通过。

## 2. 五个 SMR、idx/CB 分配和 map 风险

**既有设备基线 CONFIRMED：** readonly 原始捕获 `exp-boot1/device-logs/usbfix-msm-dwc3-smmu-readonly-20261130/fx3smr.txt`（SHA-256 `a07a5bc6dd191183d8eebc1b2c62ebc44aa834b605454f4df43f41eab4c26d62`）第 2-8 行显示：

| SME idx | ID / mask | 类型 | CB | 预期 pin |
|---:|---|---|---:|---|
| 0 | `0x4a0 / 0` | TRANS | 0 | 是 |
| 1 | `0xc0 / 0` | TRANS | 1 | 是 |
| 2 | `0x4e0 / 0` | TRANS | 2 | 是 |
| 3 | `0xe0 / 0` | TRANS | 3 | 是 |
| 6 | `0x820 / 0x402` | TRANS | 5 | 是 |

handoff-only 实机日志 `exp-boot1/device-logs/usbfix-msm-dwc3-smmu-handoff-ab-20261130/handoff-scan.txt`（SHA-256 `529ba2ec59ef58845b2adf6ba690200ce5824e24a4b99ddae990144ded4b8dd4`）第 1-6 行实际记录相同 5 项：`valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0`。这里 CONFIRMED 的是 handoff-only 运行，不是 combined。

由此静态推导：

- **mask test → idx4：HYPOTHESIS（强）。** software valid set 将 idx0/1/2/3/6 占住，首次 `!smrs[i].valid` 是 idx4；真实 readonly baseline 的 `FX3SMRTEST` 曾选 idx0 并把 `0x800004a0` 写成 `0x7fff0000`（`fx3smrtest.txt:1-5`）。
- **DWC3 → idx4/CB4：HYPOTHESIS（强）。** DWC3 `SID=0,MASK=0` 不匹配上述任一精确/带 mask 项，故先取空 SME idx4；已有设备日志 `fx3sme.txt:1-4` 证实 baseline DWC3 是 `SID0, START=0`，CB 分配是首个空闲位。pin CB0/1/2/3/5 后首个空位为 CB4。组合结果须看新 `FX3SME`，不能把推导写成事实。
- **现有五项无 idx/CB 重复：CONFIRMED（对上述捕获）。** 5 个 SME idx 互异，CB 0/1/2/3/5 互异；idx4 与 CB4 均不在 pinned 集合。**未知 handoff 数据或别的消费者**仍可能造成重复 CB/宽 mask 共享。
- **共享风险：CONFIRMED（静态行为）/UNKNOWN（现场是否发生）。** `__arm_smmu_alloc_cb()` 遍历一个 consumer 的 SME 时遇 pinned 项即覆盖局部 `cb`，见 `453-479`；不会检测多个 pinned SME 指向不同 CB，也不会阻止两个独立 domain 复用同一 pinned CB。宽 mask 使多个 SID 命中同一 SME 时也共用其 CB，多个 domain 重写该 CB 可互相覆盖。
- **context_map：** scan 的 CB 上界检查在 `3572-3578`，故此路径不会越界 set；五个有效 CB 被置位是有意 reservation，不是泄漏。正常 destroy 在 `1754-1762` 检查是否仍有 pinned SME，若有则不清位。例外是初始化失败路径 `1703-1712` 无条件 `clear_bit`，可能解除 pin 的 CB reservation；这是多 consumer 诊断的重点。

## 3. 组合模块应当通过的日志门槛

以下均要求同一次 boot 的完整 capture。probe 的 `dump_end` 应显示有效项与 summary；日志必须未截断（readonly helper 的预算为 32 KiB）。

1. **probe/handoff：** `handoff-scan` 五行覆盖 idx0/1/2/3/6，ID/CB 与上表相符；summary 精确为 `valid=5 cb_handoff=5 unpinned=0 bad_trans_cb=0`。任何 missing/extra、CB 超界、重复 CB、`bad_trans_cb>0` 均暂停后续压力。
2. **mask test：** `FX3SMRTEST event=select idx=4`；`event=done idx=4`；post-test 必须包含 `event=post_test idx=0 SMR=0x800004a0 ... VALID=1 ID=0x04a0 ... PINNED=1`，并保留 idx1/2/3/6；`post_test_done entries=5`。此处实际格式在源码 `1960-1976`，日志文案不是字面 `SMR0=`。
3. **DWC3 allocation：** `FX3SME ev=alloc_match dev=a600000.ssusb SID=0x0000 MASK=0x0000 IDX=4 RET=4`；之后 `ev=cb_alloc ... CBNDX=4 ... START=0`；attach 行应为 idx4/cb4。因为 idx4 非 pinned，SME 写/attach 写的 `S2CR_PRE` 与 `S2CR_POST` 应能解释成新 mapping 的正常状态变化。对于 pin 命中的 consumer，应出现 `alloc_skip_pinned` 且 `PRE==POST`；不应有 pinned entry 的 `alloc_write`。
4. **SCTLR.M：** 当前组合钩子只在 probe reset 后、SMR test 前读一次全量 CB（`1927-1940`）。要求当次 snapshot 对 CB0/1/2/3/5 的 `M=0` 与 readonly capture 一致（raw `fx3smr.txt:89-95`；文件中 0-5 均 M=0）。它没有 DWC3 attach 后的 CB4 SCTLR 日志，因此**不能仅凭本模块声称 CB4 的 M 在 attach 后变成 1**；如需该验收，必须由独立同启动寄存器读取证据或后续有界诊断日志补足。
5. **只读边界/完整性：** `FX3SMR dump_end`、`FX3SMRTEST post_test_done`、无 `log truncated`；留存完整 kmsg/pstore 和 `SMMU-PROBE-BREADCRUMB` 顺序。无 apps-SMMU context/global fault、reset/oops；功能面再验 UDC/ADB/ACM。

## 4. 多 consumer 压力矩阵与最小顺序

先完成一次组合启动的日志门槛，再加负载；任何 fault、掉盘、PS_HOLD/reset、日志不完整都停止本轮并封存同一启动的原始证据，不自动重试。压力重点是不同 domain 是否重复拿到 CB0/1/2/3/5，及 detach 或 init failure 后这些位是否被非 owner consumer 复用。

最小顺序建议：

1. 一次组合启动，完成上节所有静态/日志门槛；ADB 和 ACM 分别做一次短 echo。
2. 同时运行 UFS 有界 I/O、ADB shell 流量、ACM bulk echo；推荐只对临时文件做有界读写，保留哈希/校验结果。同步收集 SMMU fault、UFS I/O error、USB endpoint/UDC 状态。先不拔线/不 suspend。
3. 保持 UFS I/O，做 USB gadget/主机 detach→attach 3 次；每次确认枚举、ADB 重连、ACM 双向 bulk 校验，并比较 DWC3 `IDX/CBNDX` 是否稳定且不侵入 pinned 集合。
4. 停止 I/O并 idle，做 3 次可观测的 DWC3 runtime-PM suspend/resume；每轮确认 resume 后 ADB/ACM，再重复短并发一次。不要把 system suspend 与 runtime PM 混为一项。
5. 至少再做 2 次冷启动（合计 3 boot），每次重新确认 scan 五项、mask-test post state、DWC3 idx/CB 与 UFS/ADB/ACM 功能；每次独立封存 boot identity 和单次日志。

UFS 不是在本轮静态证据里确认映射到哪个 pin 的 master；首轮必须靠 UFS fwspec/设备日志或其流量关联证据定位，不能仅因 UFS 正常就宣称某个 CB 属于 UFS。特别的探测：若有可控测试 consumer 命中 pinned SME，触发 domain init 失败后再创建非 pinned domain，观测 `CBNDX` 是否错误复用该 pinned CB；这是当前源码 `out_clear_smmu` 风险，不建议用会损坏生产数据的方式制造失败。

## 5. 失败归因与回退

| 观测 | 优先归因 | 下一步 |
|---|---|---|
| scan 缺项、summary 不符、出现 bad CB 或五项分配与之前不同 | handoff pin/硬件初态 | 先比同启动 `handoff-scan` 原值、`skip_init`、S2CR TYPE/CB；停止压力。不要归咎 FX3 logging。 |
| handoff-only 可用，combined 才出现异常；scan 与 post-test 状态一致但 probe 时序/功能不同，或 32KiB 日志截断 | readonly hook 的额外寄存器读、日志/格式化时序 | 用同一 R3 基线、同一设备/流程对比 handoff-only 与 combined 的 probe breadcrumb、fault、枚举和功能；必要时仅关日志钩子复测。当前 readonly helper 没有新增寄存器写。 |
| scan/post-test 均正确，但 DWC3 `alloc_match` 不是 idx4、`cb_alloc` 不是 CB4，或 attach 的 `S2CR_PRE/POST` 指向异常 idx/CB | SME/CB 分配或消费了其他匹配规则 | 核对 fwspec SID/mask、domain stage/start、是否另一个 consumer 先占 idx4/CB4，检查所有 `FX3SME` 分配序列。 |
| idx4/CB4 正确、SMR0 保留，但发生 context fault、ACM/UFS 传输失败 | pin 后 CB 接管兼容性/页表或隐藏共享 consumer | 保存 FSR/FAR/FSYNR、CBAR/SCTLR.M、SME attach 前后读数；不要继续重复 attach。可与 handoff-only 和 R3 对照。 |
| pinned consumer domain init 报错后，后续非 pin consumer 分配到 CB0/1/2/3/5 | bitmap cleanup 破坏 pin reservation | 这是 `1708-1711` 的失败清理路径；立即停止并恢复基线，之后修复/复审再测。 |

回退顺序采用既有 handoff A/B 记录：

1. R3 已验证镜像 `fx3_device_analysis/phase2-icc-r3-20261130/candidate/phase2-icc-r3.img`，SHA-256 `2c75576bd04ee6a01111e95005c320bb05aae6dc3a827b608ba2fc0c0a58967e`。
2. 若需退回 S2/M4 诊断基线，镜像 `fx3_device_analysis/s2-iommus-20261130/s2_iommus/s2-iommus.img`，SHA-256 `3aacacb2c6323a596da96300d505ba1e3ad4520a82ed44ca138782eade901a6d`；S2 `arm_smmu.ko` SHA-256 `926183900bf8cb83bd56f807644aa60a27546a7086eda1be4b1735241cf04b86`。
3. 任何候选失败先保留 raw capture、identity、日志与 STOP 记录；比较单变量差异后再继续。不要把 handoff-only PASS 当作 combined PASS。

## 6. 证据索引与结论等级

- 只读实机 pass：`phase2-smmu-readonly-20261130/SMMU-READONLY-PASS.md:17-55,64-75`，SHA-256 `135cc6ba20ac103bdd3b649c31d8b38eb7d85368c44470268f444299922d83d6`。
- handoff-only pass：`phase2-smmu-handoff-ab-20261130/HANDOFF-AB-PASS.md:10-39`，SHA-256 `dff406d8d54dbc4ef577ec9194828b6c9188a778237821d28bc514d3588b7b7a`。
- 组合源码：`phase2-smmu-handoff-readonly-20261130/source/merged/arm-smmu.c:1896-2049,2174-2201,3536-3620,4401-4409`，SHA-256 `5757523a2b6e6780ade150ee28dbc15ac5a9ed160baa371072e152c5646949b1`。
- 组合静态审计：`candidate/evidence/merged-source-static-audit.json` 和 `candidate/evidence/static-checks.json`；combined patch SHA-256 `baa417865fb8616927eaf3c0bb53e2aa8c77b4e6e2e224bde4dc35ffe9c26aff`；模块 SHA-256 `44d9364f93449e8ad61c12b0b5e0c6b4961383e0f10d7ff42fa18c79dc78621e`；镜像 SHA-256 `8f1f47a89ab639ac361a85042ef6fff2d16f814be965687f4958d470a47b6cb5`。
- 当前无 combined `HANDOFF-READONLY-PASS` 或组合实机日志；故上述 idx4/CB4 和压力结果应保持 **HYPOTHESIS/UNKNOWN**。

## 7. 200 字中文总结

组合诊断不增加寄存器写；handoff 导入并 pin 软件状态。预期 mask test 选 idx4、DWC3 用 idx4/CB4，组合尚未实测。五个 CB 互异；但 pinned domain 初始化失败可能清 context_map 位，导致 CB 复用。先验日志，再测 UFS+ADB/ACM 并发、detach/attach、runtime PM、三次启动；异常封存后回 R3/S2。
